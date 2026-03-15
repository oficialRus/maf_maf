from __future__ import annotations

"""
Полный VoicePipeline согласно for_voice_robot.md.

Интегрирует все компоненты:
- Wake word detection
- VAD (Voice Activity Detection)  
- STT (Speech-to-Text)
- LLM (Language Model)
- TTS (Text-to-Speech)
- Audio buffers (pre-roll + utterance)
"""

from dataclasses import dataclass, field
from typing import Dict
import os

from backend.audio_buffer import AudioBuffer
from .wakeword import WakeWordDetector
from .vad import VoiceActivityDetector
from .stt import STTService
from .llm import LLMService
from .tts import TTSService


@dataclass
class PipelineResult:
    """Результат обработки одного аудиочанка в pipeline."""
    wake_detected: bool = False
    speech_started: bool = False
    speech_ended: bool = False
    error: str | None = None


@dataclass 
class SessionState:
    """Состояние pipeline для одной сессии."""
    buffer: AudioBuffer = field(default_factory=AudioBuffer)
    wake_detector: WakeWordDetector = field(default_factory=WakeWordDetector)
    vad: VoiceActivityDetector = field(default_factory=VoiceActivityDetector)
    silence_ms: int = 0
    
    # Результаты обработки utterance
    last_transcript: str = ""
    last_answer: str = ""
    last_tts_wav: bytes = b""


class VoicePipeline:
    def __init__(self) -> None:
        # Состояние для каждой сессии
        self._sessions: Dict[str, SessionState] = {}
        
        # Сервисы (общие для всех сессий)
        self.stt_service = STTService()
        self.llm_service = LLMService()
        self.tts_service = TTSService()
        
        # Константы для endpointing (часть вынесена в конфиг)
        # Сколько тишины ждём после фразы, прежде чем считать, что пользователь договорил.
        # Значение можно переопределить через конфиг / переменную окружения SILENCE_THRESHOLD_MS.
        from backend import config as _config  # локальный импорт чтобы избежать циклов
        if getattr(_config, "SILENCE_THRESHOLD_MS", None) is not None:
            # В config.SILENCE_THRESHOLD_MS уже лежит int
            self.SILENCE_THRESHOLD_MS = int(_config.SILENCE_THRESHOLD_MS)  # type: ignore[arg-type]
        else:
            # Фоллбек на переменную окружения или дефолт 800мс
            self.SILENCE_THRESHOLD_MS = int(os.getenv("SILENCE_THRESHOLD_MS", "800"))
        # Примерная длительность одного аудиочанка
        self.CHUNK_DURATION_MS = 20  # Примерно 20ms на чанк (128 samples / 48000 Hz * 1000)

    def _get_session(self, session_id: str) -> SessionState:
        if session_id not in self._sessions:
            self._sessions[session_id] = SessionState()
        return self._sessions[session_id]

    async def feed_audio_chunk(self, session_id: str, pcm_f32_mono_48k: bytes) -> None:
        """
        Обычный feed для совместимости с текущим API gateway.
        """
        session = self._get_session(session_id)
        session.buffer.add_to_preroll(pcm_f32_mono_48k)

    async def process_idle_audio(self, session_id: str, pcm_chunk: bytes) -> PipelineResult:
        """
        Обработка аудио в состоянии IDLE (ищем wake word).
        """
        session = self._get_session(session_id)
        session.buffer.add_to_preroll(pcm_chunk)
        
        # Проверяем wake word
        wake_detected = session.wake_detector.feed(pcm_chunk)
        
        if wake_detected:
            print("[pipeline] Wake word detected!")
            return PipelineResult(wake_detected=True)
        
        return PipelineResult()

    async def process_armed_audio(self, session_id: str, pcm_chunk: bytes) -> PipelineResult:
        """
        Обработка аудио в состоянии ARMED (ждём начало речи).
        """
        session = self._get_session(session_id)
        session.buffer.add_to_preroll(pcm_chunk)
        
        # Проверяем начало речи через VAD
        is_speech = session.vad.is_speech(pcm_chunk)
        
        if is_speech:
            print("[pipeline] Speech started detected by VAD")
            # Переносим pre-roll в utterance
            session.buffer.move_preroll_to_utterance()
            session.buffer.add_to_utterance(pcm_chunk)
            session.silence_ms = 0
            return PipelineResult(speech_started=True)
        
        return PipelineResult()

    async def process_recording_audio(self, session_id: str, pcm_chunk: bytes) -> PipelineResult:
        """
        Обработка аудио в состоянии RECORDING (накапливаем utterance + endpointing).
        """
        session = self._get_session(session_id)
        session.buffer.add_to_utterance(pcm_chunk)
        
        # Проверяем VAD для endpointing
        is_speech = session.vad.is_speech(pcm_chunk)
        
        if is_speech:
            session.silence_ms = 0
        else:
            session.silence_ms += self.CHUNK_DURATION_MS
        
        # Проверяем условие завершения utterance
        if session.silence_ms >= self.SILENCE_THRESHOLD_MS:
            print(f"[pipeline] Speech ended: {session.silence_ms}ms silence")
            return PipelineResult(speech_ended=True)
        
        # Проверяем лимит длительности
        utterance_duration = session.buffer.get_utterance_duration_ms()
        if utterance_duration >= 30000:  # 30 секунд максимум
            print(f"[pipeline] Speech ended: max duration reached ({utterance_duration}ms)")
            return PipelineResult(speech_ended=True)
        
        return PipelineResult()

    async def get_result(self, session_id: str) -> tuple[str, bytes]:
        """
        Выполнить полный цикл STT → LLM → TTS для utterance этой сессии.
        """
        session = self._get_session(session_id)
        
        try:
            # 1. STT: аудио → текст
            utterance_bytes = session.buffer.get_utterance_bytes()
            transcript = await self.stt_service.transcribe(utterance_bytes)
            session.last_transcript = transcript
            print(f"[pipeline] STT result: {transcript}")
            
            # 2. LLM: текст → ответ
            answer = await self.llm_service.generate(transcript, session_id)
            session.last_answer = answer
            print(f"[pipeline] LLM result: {answer}")
            
            # 3. TTS: ответ → аудио
            tts_wav = await self.tts_service.synthesize(answer)
            session.last_tts_wav = tts_wav
            print(f"[pipeline] TTS result: {len(tts_wav)} bytes WAV")
            
            # Очищаем utterance для следующего цикла
            session.buffer.clear_utterance()
            
            return transcript, tts_wav
            
        except Exception as e:
            print(f"[pipeline] Error in get_result: {e}")
            # Очищаем состояние при ошибке
            session.buffer.clear_utterance()
            raise

    async def run_stt_and_llm(self, session_id: str) -> tuple[str, str]:
        """
        Выполнить только STT → LLM, без TTS.
        Возвращает расшифровку и текстовый ответ.
        """
        session = self._get_session(session_id)
        try:
            # Защита от ложных срабатываний: игнорируем слишком короткие/шумовые utterance
            utterance_duration_ms = session.buffer.get_utterance_duration_ms()
            if utterance_duration_ms < 900:
                print(f"[pipeline] Utterance too short ({utterance_duration_ms}ms), skipping STT/LLM")
                session.buffer.clear_utterance()
                session.last_transcript = ""
                session.last_answer = ""
                return "", ""

            utterance_bytes = session.buffer.get_utterance_bytes()
            transcript = await self.stt_service.transcribe(utterance_bytes)
            session.last_transcript = transcript
            print(f"[pipeline] STT result: {transcript}")

            # Дополнительная защита от шума: фильтруем по содержимому текста
            normalized = (transcript or "").strip()
            # Убираем все буквы/цифры и проверяем, что что-то осмысленное осталось
            import re
            has_alnum = bool(re.search(r"[A-Za-zА-Яа-я0-9]", normalized))
            if len(normalized) < 3 or not has_alnum:
                print(f"[pipeline] Transcript looks like noise ('{normalized}'), skipping LLM/TTS")
                session.buffer.clear_utterance()
                session.last_transcript = ""
                session.last_answer = ""
                return "", ""

            answer = await self.llm_service.generate(transcript, session_id)
            session.last_answer = answer
            print(f"[pipeline] LLM result: {answer}")

            return transcript, answer
        except Exception as e:
            print(f"[pipeline] Error in run_stt_and_llm: {e}")
            session.buffer.clear_utterance()
            raise

    async def synthesize_answer(self, session_id: str, answer: str | None = None) -> bytes:
        """
        Выполнить только TTS по уже готовому ответу.
        """
        session = self._get_session(session_id)
        try:
            if answer is None:
                answer = session.last_answer
            tts_wav = await self.tts_service.synthesize(answer)
            session.last_tts_wav = tts_wav
            print(f"[pipeline] TTS result: {len(tts_wav)} bytes WAV")

            # Очищаем utterance для следующего цикла
            session.buffer.clear_utterance()
            return tts_wav
        except Exception as e:
            print(f"[pipeline] Error in synthesize_answer: {e}")
            session.buffer.clear_utterance()
            raise

    async def stream_answer_audio(
        self,
        session_id: str,
        answer: str,
        on_chunk: callable,
    ) -> None:
        """
        Стриминговый TTS: проксируем чанки из TTSService наружу и очищаем буфер utterance.
        """
        session = self._get_session(session_id)
        try:
            await self.tts_service.stream_synthesize(answer, on_chunk)  # type: ignore[arg-type]
            # В stream_synthesize мы не знаем итоговый размер, поэтому тут только лог факта.
            print("[pipeline] Streaming TTS completed")
            session.buffer.clear_utterance()
        except Exception as e:
            print(f"[pipeline] Error in stream_answer_audio: {e}")
            session.buffer.clear_utterance()
            raise

    async def notify_speech_start(self, session_id: str) -> None:
        """Совместимость с текущим API gateway."""
        pass

    async def notify_speech_end(self, session_id: str) -> None:
        """Совместимость с текущим API gateway.""" 
        pass


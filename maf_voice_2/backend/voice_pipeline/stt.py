from __future__ import annotations

"""
Speech-to-Text сервис для voice pipeline.

Интерфейс согласно for_voice_robot.md:
- transcribe(pcm_bytes: bytes) -> str

Для MVP используем заглушку.
Позже можно легко заменить на:
- OpenAI Whisper (локально)
- OpenAI API  
- Google Speech-to-Text
- Azure Speech Services
- и т.д.
"""

import struct
import asyncio
import tempfile
import io
from backend import config

# Импорт OpenAI для Whisper API
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    openai = None


class STTService:
    def __init__(self) -> None:
        self._client = None
        if not OPENAI_AVAILABLE:
            print("[stt] WARNING: OpenAI library not available")
        if not config.OPENAI_API_KEY:
            print("[stt] WARNING: OPENAI_API_KEY not configured")
    
    async def transcribe(self, pcm_bytes: bytes, sample_rate: int = 48000) -> str:
        """
        Распознать речь из аудиоданных через OpenAI Whisper API.
        
        Args:
            pcm_bytes: сырые Float32 LE mono samples  
            sample_rate: частота дискретизации
            
        Returns:
            str: распознанный текст
        """
        
        # Используем OpenAI Whisper API если доступен
        if OPENAI_AVAILABLE and config.OPENAI_API_KEY:
            try:
                return await self._transcribe_with_openai(pcm_bytes, sample_rate)
            except Exception as e:
                print(f"[stt] OpenAI Whisper failed: {e}, falling back to duration-based")
        
        # Fallback: анализируем длительность аудио
        # Небольшая задержка, чтобы не блокировать цикл, но не тормозить UX
        await asyncio.sleep(0.1)
        duration_sec = len(pcm_bytes) / 4 / sample_rate
        
        print(f"[stt] Using fallback duration-based STT: {duration_sec:.1f}s")
        if duration_sec < 1:
            return "короткая команда"
        elif duration_sec < 3:
            return "привет робот"  
        elif duration_sec < 5:
            return "какая сегодня погода"
        else:
            return "длинный вопрос или команда"

    async def _transcribe_with_openai(self, pcm_bytes: bytes, sample_rate: int = 48000) -> str:
        """
        Настоящее распознавание речи через OpenAI Whisper API.
        """
        # Лениво инициализируем клиента, чтобы переиспользовать соединения
        if self._client is None:
            self._client = openai.AsyncOpenAI(**config.get_openai_async_client_kwargs())
        client = self._client
        
        # Конвертируем Float32 PCM в WAV для отправки в Whisper
        wav_data = self._pcm_to_wav(pcm_bytes, sample_rate)
        
        # Создаём временный файл для API (Whisper требует файл)
        with tempfile.NamedTemporaryFile(suffix=".wav") as temp_file:
            temp_file.write(wav_data)
            temp_file.flush()
            
            with open(temp_file.name, "rb") as audio_file:
                transcript = await client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language="ru"  # русский язык
                )
        
        result = transcript.text.strip()
        print(f"[stt] OpenAI Whisper result: {result}")
        return result or "не распознано"

    def _pcm_to_wav(self, pcm_bytes: bytes, sample_rate: int) -> bytes:
        """
        Конвертировать Float32 PCM в WAV для Whisper API.
        """
        import wave
        
        # Конвертируем Float32 в Int16
        samples = []
        for i in range(0, len(pcm_bytes), 4):
            if i + 4 <= len(pcm_bytes):
                float_sample = struct.unpack("<f", pcm_bytes[i:i+4])[0]
                # Clamp и конвертируем в int16
                int_sample = int(max(-1.0, min(1.0, float_sample)) * 32767)
                samples.append(int_sample)
        
        # Создаём WAV в памяти
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)  # mono
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(sample_rate)
            
            # Пакуем samples в bytes
            wav_data = b''.join(struct.pack('<h', sample) for sample in samples)
            wav_file.writeframes(wav_data)
        
        return wav_buffer.getvalue()
    
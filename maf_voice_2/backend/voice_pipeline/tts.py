from __future__ import annotations

"""
Text-to-Speech сервис для voice pipeline.

Интерфейс согласно for_voice_robot.md:
- synthesize(text: str) -> bytes

Использует OpenAI TTS API для генерации настоящей речи.
"""

import asyncio
from typing import Awaitable, Callable

from backend.protocol import build_silent_wav
from backend import config

# Импорт OpenAI
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    openai = None


class TTSService:
    def __init__(self) -> None:
        self._client = None
        if not OPENAI_AVAILABLE:
            print("[tts] WARNING: OpenAI library not available")
        if not config.OPENAI_API_KEY:
            print("[tts] WARNING: OPENAI_API_KEY not configured")
    
    async def synthesize(self, text: str) -> bytes:
        """
        Синтезировать речь из текста через OpenAI TTS API.
        
        Args:
            text: текст для озвучки
            
        Returns:
            bytes: аудиофайл с синтезированной речью (формат зависит от OPENAI_TTS_FORMAT)
        """
        
        # Используем только OpenAI TTS API
        if OPENAI_AVAILABLE and config.OPENAI_API_KEY:
            try:
                return await self._synthesize_with_openai(text)
            except Exception as e:
                print(f"[tts] OpenAI TTS failed: {e}, falling back to tone")
                # Fallback на тон при ошибке
                duration = max(0.5, min(5.0, len(text) * 0.05))
                return build_silent_wav(duration_seconds=duration, sample_rate=24000, channels=1)
        
        # Fallback если нет API ключа
        print("[tts] No OpenAI API key, using fallback tone")
        duration = max(0.5, min(5.0, len(text) * 0.05))
        return build_silent_wav(duration_seconds=duration, sample_rate=24000, channels=1)
    
    async def _synthesize_with_openai(self, text: str) -> bytes:
        """
        Синтез речи через OpenAI TTS API.
        """
        try:
            # Лениво инициализируем клиента, чтобы переиспользовать соединения
            if self._client is None:
                self._client = openai.AsyncOpenAI(**config.get_openai_async_client_kwargs())
            client = self._client
            
            response = await client.audio.speech.create(
                model=config.OPENAI_TTS_MODEL,
                voice=config.OPENAI_TTS_VOICE,  # type: ignore
                input=text,
                response_format=config.OPENAI_TTS_FORMAT,
            )
            
            # Правильный способ получить аудио данные
            audio_data = await response.aread()
            
            print(f"[tts] OpenAI TTS generated {len(audio_data)} bytes ({config.OPENAI_TTS_FORMAT})")
            return audio_data
            
        except Exception as e:
            print(f"[tts] OpenAI TTS failed: {e}")
            raise  # Пробрасываем ошибку наверх для обработки

    async def stream_synthesize(
        self,
        text: str,
        on_chunk: Callable[[bytes], Awaitable[None]],
    ) -> None:
        """
        Стриминговый TTS: по мере генерации OpenAI TTS отдаём чанки через on_chunk.
        При ошибке или отсутствии поддержки стриминга используем synthesize() и шлём одним куском.
        """
        if OPENAI_AVAILABLE and config.OPENAI_API_KEY:
            try:
                if self._client is None:
                    self._client = openai.AsyncOpenAI(**config.get_openai_async_client_kwargs())
                client = self._client

                total_bytes = 0
                async with client.audio.speech.with_streaming_response.create(
                    model=config.OPENAI_TTS_MODEL,
                    voice=config.OPENAI_TTS_VOICE,  # type: ignore
                    input=text,
                    response_format=config.OPENAI_TTS_FORMAT,
                ) as response:
                    async for chunk in response.iter_bytes():
                        if not chunk:
                            continue
                        total_bytes += len(chunk)
                        await on_chunk(chunk)

                print(
                    f"[tts] OpenAI streaming TTS sent {total_bytes} bytes ({config.OPENAI_TTS_FORMAT})"
                )
                return
            except Exception as e:  # noqa: BLE001
                print(f"[tts] OpenAI streaming TTS failed: {e}, falling back to non-stream")

        # Фоллбек: синхронный TTS одним куском
        audio = await self.synthesize(text)
        await on_chunk(audio)

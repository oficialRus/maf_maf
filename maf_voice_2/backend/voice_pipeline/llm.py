from __future__ import annotations

"""
Large Language Model сервис для voice pipeline.

Интерфейс согласно for_voice_robot.md:
- generate(text: str, session_id: str) -> str

Сейчас реализовано через OpenAI Chat Completions, чтобы ассистент
давал нормальные развёрнутые ответы на русском.
"""

import asyncio
from typing import Optional

from backend import config

# Импорт OpenAI
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    openai = None  # type: ignore


class LLMService:
    def __init__(self) -> None:
        self._client = None
        if not OPENAI_AVAILABLE:
            print("[llm] WARNING: OpenAI library not available")
        if not config.OPENAI_API_KEY:
            print("[llm] WARNING: OPENAI_API_KEY not configured")
    
    async def generate(self, text: str, session_id: str) -> str:
        """
        Сгенерировать ответ на текст пользователя.
        
        Args:
            text: распознанный текст пользователя  
            session_id: идентификатор сессии (для контекста)
            
        Returns:
            str: ответ ассистента
        """
        # Пытаемся использовать OpenAI, если он доступен
        if OPENAI_AVAILABLE and config.OPENAI_API_KEY:
            try:
                return await self._generate_with_openai(text, session_id)
            except Exception as e:
                print(f"[llm] OpenAI LLM failed: {e}, falling back to simple rules")
        
        # Fallback: простые ответы по ключевым словам
        await asyncio.sleep(0.1)
        text_lower = text.lower()
        
        if "привет" in text_lower or "hello" in text_lower:
            return "Привет! Я голосовой робот. Чем могу помочь?"
        elif "погода" in text_lower:
            return "Сейчас на улице хорошая погода для разработки!"
        elif "время" in text_lower:
            return "Время заняться машинным обучением!"
        elif "как дела" in text_lower:
            return "У меня всё отлично! Обрабатываю ваши команды."
        elif "спасибо" in text_lower:
            return "Пожалуйста! Обращайтесь ещё."
        else:
            return f"Вы сказали: '{text}'. Это интересно! Что ещё хотите узнать?"
    
    async def _generate_with_openai(self, text: str, session_id: str) -> str:
        """
        Настоящая интеграция с OpenAI Chat Completions.
        """
        # Лениво инициализируем клиента, чтобы переиспользовать соединения
        if self._client is None:
            self._client = openai.AsyncOpenAI(**config.get_openai_async_client_kwargs())
        client = self._client
        
        system_prompt = (
            "Ты голосовой ассистент робота, общаешься на русском языке. "
            "Отвечай КРАТКО и ПО ДЕЛУ: максимум двумя предложениями. "
            "Первое предложение — прямой ответ на вопрос, второе (если нужно) — короткое уточнение или полезный контекст. "
            "Не уходи в длинные рассуждения и не перечисляй внутренние технические детали бэкенда. "
            f'ID голосовой сессии: {session_id}.'
        )
        
        response = await client.chat.completions.create(
            model=config.OPENAI_LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            max_tokens=90,
            temperature=0.4,
        )
        
        choice = response.choices[0]
        content: Optional[str] = getattr(choice.message, "content", None)
        if not content:
            return "Извини, я не смог сгенерировать ответ. Попробуй переформулировать вопрос."
        return content.strip()
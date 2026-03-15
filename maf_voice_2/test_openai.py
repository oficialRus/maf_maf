#!/usr/bin/env python3
"""
Тест OpenAI API подключения и доступности сервисов.
"""

import asyncio
import os
from pathlib import Path

# Загружаем .env
try:
    from dotenv import load_dotenv
    env_file = Path(__file__).parent / "backend" / ".env" 
    if env_file.exists():
        load_dotenv(env_file)
        print(f"✅ Loaded .env from {env_file}")
    else:
        print(f"❌ .env file not found at {env_file}")
except ImportError:
    print("❌ python-dotenv not installed")

# Проверяем API ключ
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("❌ OPENAI_API_KEY not found in environment")
    exit(1)

print(f"✅ API key found: {api_key[:10]}...{api_key[-4:]}")

# Тестируем OpenAI API
try:
    import openai
    print("✅ OpenAI library imported")
except ImportError:
    print("❌ OpenAI library not installed")
    exit(1)

async def test_openai():
    client = openai.AsyncOpenAI(api_key=api_key)
    
    print("\n🔍 Testing Chat Completions...")
    try:
        response = await client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "Скажи 'тест успешен' по-русски"}],
            max_tokens=50
        )
        result = response.choices[0].message.content
        print(f"✅ Chat API works: {result}")
    except Exception as e:
        print(f"❌ Chat API failed: {e}")
    
    print("\n🔍 Testing TTS...")
    try:
        response = await client.audio.speech.create(
            model="tts-1",
            voice="alloy", 
            input="Привет, это тест русской речи!"
        )
        
        # Правильный способ получить аудио данные
        audio_data = await response.aread()
        
        print(f"✅ TTS API works: generated {len(audio_data)} bytes MP3")
        
        # Сохраним тестовый файл для проверки
        with open("test_tts.mp3", "wb") as f:
            f.write(audio_data)
        print("💾 Saved test audio as test_tts.mp3")
        
    except Exception as e:
        print(f"❌ TTS API failed: {e}")
        
        # Проверяем конкретную ошибку региона
        if "unsupported_country_region_territory" in str(e):
            print("💡 TTS недоступен в вашем регионе")
        elif "billing" in str(e).lower():
            print("💡 Проблема с биллингом OpenAI")
        elif "quota" in str(e).lower():
            print("💡 Превышена квота OpenAI API")

if __name__ == "__main__":
    asyncio.run(test_openai())
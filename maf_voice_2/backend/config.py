from __future__ import annotations

"""
Basic configuration for the backend voice gateway.

In early stages we keep it simple and rely on environment variables only
where it is really necessary.
"""

import os
from pathlib import Path

# Загружаем .env файл если существует
try:
    from dotenv import load_dotenv
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        load_dotenv(env_file)
        print(f"[config] Loaded .env from {env_file}")
except ImportError:
    print("[config] python-dotenv not installed, using OS env vars only")


WS_HOST: str = os.getenv("BACKEND_HOST", "0.0.0.0")
WS_PORT: int = int(os.getenv("BACKEND_PORT", "8080"))

# WebSocket path that the frontend should use, e.g. ws://host:port/ws/voice
WS_PATH: str = os.getenv("BACKEND_WS_PATH", "/ws/voice")

# WSS (TLS): путь к сертификату и ключу. Если заданы — сервер поднимается с SSL (wss://).
# Относительные пути разрешаются от директории backend/.
_def_cert = os.getenv("SSL_CERT_FILE", "")
_def_key = os.getenv("SSL_KEY_FILE", "")
if _def_cert and not Path(_def_cert).is_absolute():
    _def_cert = str((Path(__file__).parent / _def_cert).resolve())
if _def_key and not Path(_def_key).is_absolute():
    _def_key = str((Path(__file__).parent / _def_key).resolve())
SSL_CERT_FILE: str = _def_cert
SSL_KEY_FILE: str = _def_key  # можно не задавать, если ключ внутри сертификата

# Duration of echo recording window in milliseconds.
# For the current MVP we simply record this long and then play it back.
ECHO_RECORD_DURATION_MS: int = int(os.getenv("ECHO_RECORD_DURATION_MS", "5000"))

# Test-only 5s echo mode (frontend audio -> backend -> back as WAV).
# Disabled by default; enable explicitly when you want to debug audio path.
ECHO_TEST_MODE: bool = os.getenv("ECHO_TEST_MODE", "0") == "1"

# Whether to log every single audio frame (very noisy).
LOG_AUDIO_FRAMES: bool = os.getenv("LOG_AUDIO_FRAMES", "0") == "1"

# Memory and timeout limits
MAX_UTTERANCE_DURATION_MS: int = int(os.getenv("MAX_UTTERANCE_DURATION_MS", "30000"))  # 30 seconds max
MAX_UTTERANCE_BYTES: int = int(os.getenv("MAX_UTTERANCE_BYTES", "6000000"))  # ~30s * 48000 * 4 bytes
PIPELINE_TIMEOUT_MS: int = int(os.getenv("PIPELINE_TIMEOUT_MS", "20000"))  # 20 seconds for STT+LLM+TTS

# Прокси для исходящих запросов (OpenAI и т.д.). Без Hiddify/VPN запросы могут блокироваться.
# Socks5: PROXY_URL=socks5://127.0.0.1:1080 или SOCKS5_PROXY=... (зависимость: httpx[socks] в requirements.txt)
HTTP_PROXY: str = os.getenv("HTTP_PROXY", "")
HTTPS_PROXY: str = os.getenv("HTTPS_PROXY", "")
SOCKS5_PROXY: str = os.getenv("SOCKS5_PROXY", "")
PROXY_URL: str = (
    os.getenv("PROXY_URL", "") or SOCKS5_PROXY or HTTP_PROXY or HTTPS_PROXY or ""
)

# OpenAI API configuration
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

# Модель для TTS (голос)
OPENAI_TTS_MODEL: str = os.getenv("OPENAI_TTS_MODEL", "tts-1")
OPENAI_TTS_VOICE: str = os.getenv("OPENAI_TTS_VOICE", "alloy")  # alloy, echo, fable, onyx, nova, shimmer
# Формат вывода TTS: mp3, opus, aac, flac, wav, pcm
OPENAI_TTS_FORMAT: str = os.getenv("OPENAI_TTS_FORMAT", "opus")

# Модель для LLM (текстовые ответы)
# По умолчанию ставим быструю и умную модель gpt-4.1-mini.
# Можно переопределить через переменную окружения, если хочешь другой движок.
OPENAI_LLM_MODEL: str = os.getenv("OPENAI_LLM_MODEL", "gpt-4.1-mini")

# VAD / endpointing tuning
# Порог тишины для завершения utterance (мс). Если не задан, значения берутся из кода.
SILENCE_THRESHOLD_MS: int | None
try:
    SILENCE_THRESHOLD_MS = int(os.getenv("SILENCE_THRESHOLD_MS"))  # type: ignore[assignment]
except (TypeError, ValueError):
    SILENCE_THRESHOLD_MS = None

# Прогрев моделей OpenAI при старте (0/1)
OPENAI_WARMUP: bool = os.getenv("OPENAI_WARMUP", "0") == "1"

# Стриминговая отправка аудио чанками (0/1)
STREAMING_AUDIO: bool = os.getenv("STREAMING_AUDIO", "0") == "1"


def get_openai_async_client_kwargs() -> dict:
    """
    Аргументы для openai.AsyncOpenAI(): api_key и при необходимости http_client с прокси.
    Используй: client = openai.AsyncOpenAI(**get_openai_async_client_kwargs())
    """
    kwargs: dict = {"api_key": OPENAI_API_KEY}
    if not PROXY_URL:
        return kwargs
    try:
        from openai import DefaultAsyncHttpxClient
        # Поддержка и proxy= (httpx), и proxies= (старые версии)
        try:
            kwargs["http_client"] = DefaultAsyncHttpxClient(proxy=PROXY_URL)
        except TypeError:
            kwargs["http_client"] = DefaultAsyncHttpxClient(proxies=PROXY_URL)
        print(f"[config] OpenAI client will use proxy: {PROXY_URL}")
        return kwargs
    except ImportError:
        # Старые версии openai без DefaultAsyncHttpxClient — выставляем env для httpx
        os.environ.setdefault("HTTP_PROXY", PROXY_URL)
        os.environ.setdefault("HTTPS_PROXY", PROXY_URL)
        print(f"[config] OpenAI proxy via env HTTP(S)_PROXY: {PROXY_URL}")
        return kwargs
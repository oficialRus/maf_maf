# Установка проекта maf_maf на сервер

Проект состоит из **бэкенда** (голосовой WebSocket-шлюз + пайплайн STT/LLM/TTS) и **фронтенда** (клиент для колонки/браузера).

## 1. Клонирование (уже сделано)

```bash
git clone https://github.com/oficialRus/maf_maf.git
cd maf_maf
```

## 2. Установка бэкенда

```bash
cd maf_voice_2/backend
python3 -m venv .venv
source .venv/bin/activate   # Linux/macOS
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Опционально скопируйте конфиг и задайте переменные (порт, OpenAI, прокси):

```bash
cp .env.example .env
# Отредактируйте .env: OPENAI_API_KEY, BACKEND_PORT и т.д.
```

## 3. Установка фронтенда

```bash
cd maf_speaker_client
npm i
```

Укажите адрес WebSocket-бэкенда (обязательно для работы):

```bash
cp .env.local.example .env.local
# В .env.local задайте NEXT_PUBLIC_WS_URL, например:
# NEXT_PUBLIC_WS_URL=ws://localhost:8082/ws/voice
# Если фронт открывают с другого хоста — подставьте IP или домен сервера:
# NEXT_PUBLIC_WS_URL=ws://ВАШ_СЕРВЕР:8082/ws/voice
```

## 4. Запуск

**Терминал 1 — бэкенд:**

```bash
cd maf_maf
./start-backend.sh
# или вручную:
cd maf_voice_2 && source backend/.venv/bin/activate && BACKEND_PORT=8082 python -m backend.main
```

Бэкенд будет доступен по адресу: `ws://0.0.0.0:8082/ws/voice`.

**Терминал 2 — фронтенд:**

```bash
cd maf_maf
./start-frontend.sh
# или вручную:
cd maf_speaker_client && npm run dev
```

Фронтенд откроется на: `http://localhost:3000`.

## 5. Переменные окружения

| Переменная | Где | Описание |
|------------|-----|----------|
| `BACKEND_PORT` | backend | Порт WebSocket (по умолчанию 8080, в примерах 8082) |
| `OPENAI_API_KEY` | backend | Ключ OpenAI для LLM и TTS |
| `NEXT_PUBLIC_WS_URL` | frontend | URL сокета, например `ws://localhost:8082/ws/voice` |
| `ECHO_TEST_MODE=1` | backend | Режим эхо для проверки звука без OpenAI |

## 6. Docker (только фронтенд)

По желанию фронт можно собрать в образ (в Dockerfile нужно передать `NEXT_PUBLIC_WS_URL` при сборке):

```bash
cd maf_speaker_client
docker build -t maf-speaker-client --build-arg NEXT_PUBLIC_WS_URL=ws://localhost:8082/ws/voice .
docker run -p 3000:3000 maf-speaker-client
```

---

После выполнения шагов 2–4 проект будет стоять на сервере: бэкенд на порту 8082, фронтенд на 3000. Не забудьте указать `NEXT_PUBLIC_WS_URL` с реальным хостом, если заходите с другого устройства.

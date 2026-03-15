from __future__ import annotations

"""
WebSocket server entry points and per-connection handler.

We intentionally keep this layer thin:
- accept connections
- instantiate VoiceSession
- route JSON and binary messages to simple MVP handlers
"""

import asyncio
import json
import time
from typing import Any, Awaitable, Callable

import websockets
from websockets.http11 import Response
from websockets.server import WebSocketServerProtocol

from backend import config
from backend.protocol import DebugPingEvent, PlaybackFinishedEvent, SessionStartEvent, build_wav_from_float32_chunks, parse_audio_frame, AudioFrameHeader
from backend.session import SessionState, VoiceSession
from backend.voice_pipeline import VoicePipeline


JsonHandler = Callable[[VoiceSession, dict[str, Any]], Awaitable[None]]

# Global voice pipeline instance (роль 2 будет расширять его)
voice_pipeline = VoicePipeline()


async def handle_client(websocket: WebSocketServerProtocol) -> None:
    """
    Handle a single WebSocket client (one robot).
    """

    print("[backend] new websocket connection")
    session: VoiceSession | None = None

    try:
        async for message in websocket:
            if isinstance(message, bytes):
                # Binary audio frame
                if session is None:
                    # Ignore stray audio before session.start, but log in future
                    print("[backend] got binary frame before session.start, ignoring")
                    continue

                await handle_audio_frame(session, message)
            else:
                # Text JSON frame
                data = json.loads(message)
                msg_type = data.get("type")

                print("[backend] JSON from client:", data)

                if msg_type == "session.start":
                    session = await handle_session_start(websocket, data)
                elif msg_type == "playback.finished" and session is not None:
                    await handle_playback_finished(session, data)
                elif msg_type == "debug.ping" and session is not None:
                    await handle_debug_ping(session, data)
                else:
                    # Unknown or out-of-order message: ignore for MVP
                    if session is not None:
                        await session.send_error(f"Unknown message type: {msg_type}")
    except websockets.ConnectionClosed:
        # Normal disconnect: nothing special to do in MVP
        return
    except Exception as exc:  # noqa: BLE001
        print(f"[ws] connection closed after handler error: {type(exc).__name__}: {exc}")
        if session is not None:
            await session.send_error(f"Internal server error: {exc}")
        raise


async def handle_session_start(
    websocket: WebSocketServerProtocol, data: dict[str, Any]
) -> VoiceSession:
    event = SessionStartEvent(**data)  # type: ignore[arg-type]
    session = VoiceSession(device_id=event["device_id"], websocket=websocket)
    print(
        "[backend] session.start from device:",
        event["device_id"],
        "format:",
        event["audio_format"],
        "sr:",
        event["sample_rate"],
        "ch:",
        event["channels"],
    )
    return session


async def handle_playback_finished(
    session: VoiceSession, data: dict[str, Any]
) -> None:
    _event = PlaybackFinishedEvent(**data)  # type: ignore[arg-type]
    # Возвращаемся в IDLE после завершения проигрывания
    session.state = SessionState.IDLE
    session.recording_started_at_ms = None
    print("[backend] playback.finished - session returned to idle")


async def handle_debug_ping(session: VoiceSession, data: dict[str, Any]) -> None:
    event = DebugPingEvent(**data)  # type: ignore[arg-type]
    now_ms = int(time.time() * 1000)
    await session.send_debug_pong(sent_at=event["sent_at"], echoed_at=now_ms)


async def handle_audio_frame(session: VoiceSession, raw: bytes) -> None:
    header, payload = parse_audio_frame(raw)
    session.frames_seen += 1

    if config.LOG_AUDIO_FRAMES:
        print(
            "[backend] audio frame:",
            "seq=",
            header.seq,
            "samples=",
            header.sample_count,
            "bytes=",
            len(raw),
            "state=",
            session.state.value,
        )

    # Отладочное логирование для первых аудиофреймов
    if session.frames_seen <= 5:
        print(f"[backend] Got audio frame #{session.frames_seen}, seq={header.seq}, state={session.state.value}")

    # Основная стейт-машина - работает всегда, независимо от ECHO_TEST_MODE
    await handle_voice_pipeline_audio(session, header, payload)


async def handle_voice_pipeline_audio(session: VoiceSession, header: AudioFrameHeader, payload: bytes) -> None:
    """
    Основная логика обработки аудио и стейт-машины.
    Реализует псевдокод из for_voice_robot.md.
    """
    
    # Отладочное логирование для первых фреймов
    if session.frames_seen <= 3:
        print(f"[backend] handle_voice_pipeline_audio called: state={session.state.value}, seq={header.seq}")
    
    try:
        # Обработка согласно текущему состоянию сессии
        if session.state == SessionState.IDLE:
            result = await voice_pipeline.process_idle_audio(session.device_id, payload)
            if result.wake_detected:
                await session.send_wake_detected()
                
        elif session.state == SessionState.ARMED:
            result = await voice_pipeline.process_armed_audio(session.device_id, payload)
            if result.speech_started:
                await session.send_speech_started()
                session.recording_started_at_ms = int(time.time() * 1000)
                
        elif session.state == SessionState.RECORDING:
            # Для echo-режима дополнительно накапливаем в session.utterance_chunks
            if config.ECHO_TEST_MODE:
                session.utterance_chunks.append(payload)
            
            result = await voice_pipeline.process_recording_audio(session.device_id, payload)
            if result.speech_ended:
                await session.send_speech_ended()
                await process_utterance_with_pipeline(session)
                
        # В состояниях PROCESSING, SPEAKING, ERROR аудио игнорируем
        
    except Exception as e:
        print(f"[backend] Error in voice pipeline audio processing: {e}")
        await session.send_error(f"Ошибка обработки аудио: {str(e)}")
        session.state = SessionState.IDLE


async def process_utterance_with_pipeline(session: VoiceSession) -> None:
    """
    Обработка utterance через VoicePipeline с таймаутами и error handling.
    """
    
    try:
        await session.send_assistant_processing()

        t0 = time.time()

        # 1. STT + LLM: получаем текст и ответ (быстрый текстовый отклик)
        transcript, answer = await asyncio.wait_for(
            voice_pipeline.run_stt_and_llm(session.device_id),
            timeout=config.PIPELINE_TIMEOUT_MS / 1000.0,
        )

        t1 = time.time()
        print(f"[latency] STT+LLM: {(t1 - t0)*1000:.0f} ms")

        # Если фильтры посчитали, что это шум (пустые transcript/answer) —
        # не запускаем TTS и не шлём пустой ответ.
        if not transcript and not answer:
            print("[backend] STT/LLM skipped due to noise, not sending assistant.text/audio")
            return

        # Отправляем текст на фронт сразу, не дожидаясь TTS
        await session.send_transcript_and_answer(transcript, answer)

        # 2. TTS: синтезируем аудио
        # В ECHO_TEST_MODE используем записанное аудио, иначе результат от pipeline
        if config.ECHO_TEST_MODE and session.utterance_chunks:
            wav_bytes = build_wav_from_float32_chunks(session.utterance_chunks)
            session.utterance_chunks.clear()
            audio_is_mp3 = False
            audio_is_ogg_opus = False

            t2 = time.time()
            print(f"[latency] TTS (echo): {(t2 - t1)*1000:.0f} ms, total since speech.ended: {(t2 - t0)*1000:.0f} ms")

            # Для echo-режима всегда шлём как WAV одним куском
            await session.send_assistant_audio_meta("wav", "audio/wav")
            print("[backend] Detected WAV format (echo), sending as audio/wav")
            await session.websocket.send(wav_bytes)
        else:
            # Обычный режим: либо полный байтовый ответ, либо настоящий стриминг.
            if not config.STREAMING_AUDIO:
                wav_bytes = await asyncio.wait_for(
                    voice_pipeline.synthesize_answer(session.device_id, answer),
                    timeout=config.PIPELINE_TIMEOUT_MS / 1000.0,
                )
                # Определяем формат по сигнатурам
                audio_is_mp3 = (
                    wav_bytes.startswith(b"ID3")
                    or wav_bytes.startswith(b"\xff\xfb")
                    or wav_bytes.startswith(b"\xff\xf3")
                    or wav_bytes.startswith(b"\xff\xfa")
                )
                audio_is_ogg_opus = wav_bytes.startswith(b"OggS")

                t2 = time.time()
                print(f"[latency] TTS: {(t2 - t1)*1000:.0f} ms, total since speech.ended: {(t2 - t0)*1000:.0f} ms")

                # Определяем mime_type по результату TTS
                if audio_is_mp3:
                    await session.send_assistant_audio_meta("mp3", "audio/mpeg")
                    print("[backend] Detected MP3 format, sending as audio/mpeg")
                elif audio_is_ogg_opus:
                    await session.send_assistant_audio_meta("ogg", "audio/ogg;codecs=opus")
                    print("[backend] Detected Ogg/Opus format, sending as audio/ogg;codecs=opus")
                else:
                    await session.send_assistant_audio_meta("wav", "audio/wav")
                    print("[backend] Detected WAV/unknown format, sending as audio/wav")

                await session.websocket.send(wav_bytes)
            else:
                # Настоящий стриминг: по мере генерации OpenAI TTS шлём чанки на фронт.
                # MIME-тип берём из конфигурации формата.
                if config.OPENAI_TTS_FORMAT == "opus":
                    await session.send_assistant_audio_meta("ogg", "audio/ogg;codecs=opus")
                elif config.OPENAI_TTS_FORMAT == "mp3":
                    await session.send_assistant_audio_meta("mp3", "audio/mpeg")
                elif config.OPENAI_TTS_FORMAT == "wav":
                    await session.send_assistant_audio_meta("wav", "audio/wav")
                else:
                    await session.send_assistant_audio_meta(config.OPENAI_TTS_FORMAT, f"audio/{config.OPENAI_TTS_FORMAT}")

                bytes_sent = 0

                async def _send_chunk(chunk: bytes) -> None:
                    nonlocal bytes_sent
                    if not chunk:
                        return
                    bytes_sent += len(chunk)
                    await session.websocket.send(chunk)

                await asyncio.wait_for(
                    voice_pipeline.stream_answer_audio(session.device_id, answer, _send_chunk),
                    timeout=config.PIPELINE_TIMEOUT_MS / 1000.0,
                )

                t2 = time.time()
                print(
                    f"[latency] TTS streaming: {(t2 - t1)*1000:.0f} ms, "
                    f"total since speech.ended: {(t2 - t0)*1000:.0f} ms, bytes_sent={bytes_sent}"
                )

                await session.send_audio_end()
        
    except asyncio.TimeoutError:
        await session.send_error("Обработка заняла слишком много времени")
        session.state = SessionState.IDLE
    except Exception as e:
        print(f"[backend] Error in process_utterance: {e}")
        await session.send_error(f"Ошибка обработки: {str(e)}")
        session.state = SessionState.IDLE


async def start_server() -> None:
    """
    Start the WebSocket server.

    For simplicity we currently accept all paths; the frontend is expected
    to connect to WS_PATH (e.g. /ws/voice), but we don't enforce it here
    to avoid tight coupling to the websockets.process_request API.
    """
    # Не засорять лог traceback'ами, когда на порт приходят не WebSocket-запросы
    # (health check, обычный HTTP, пустое соединение).
    import logging
    _ws_log = logging.getLogger("websockets.server")
    _ws_log.setLevel(logging.CRITICAL)

    async def handler(websocket: WebSocketServerProtocol) -> None:
        await handle_client(websocket)

    # CORS: разрешаем все источники (через process_response — в новых websockets нет extra_headers)
    cors_headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "*",
        "Access-Control-Max-Age": "86400",
    }

    def process_response(connection: Any, request: Any, response: Response) -> Response:
        new_headers = response.headers.copy()
        new_headers.update(cors_headers)
        return Response(
            response.status_code,
            response.reason_phrase,
            new_headers,
            response.body,
        )

    ssl_ctx = None
    if config.SSL_CERT_FILE:
        import ssl
        from pathlib import Path
        cert = Path(config.SSL_CERT_FILE)
        key = Path(config.SSL_KEY_FILE) if config.SSL_KEY_FILE else None
        if not cert.exists():
            raise FileNotFoundError(f"SSL certificate not found: {cert}")
        if key is not None and not key.exists():
            raise FileNotFoundError(f"SSL key not found: {key}")
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(str(cert), str(key) if key else None)
        scheme, mode = "wss", "TLS"
    else:
        scheme, mode = "ws", "no TLS"
    print(f"[ws] Server started: {scheme}://{config.WS_HOST}:{config.WS_PORT}{config.WS_PATH} ({mode})")

    server = await websockets.serve(
        handler,
        host=config.WS_HOST,
        port=config.WS_PORT,
        process_response=process_response,
        ssl=ssl_ctx,
    )

    # Опциональный прогрев OpenAI моделей при старте
    if config.OPENAI_WARMUP:
        async def _warmup() -> None:
            try:
                print("[warmup] Starting OpenAI warmup...")
                # Небольшой тихий буфер для STT
                import struct
                silence_samples = 4800  # ~0.1s при 48k
                silence_pcm = b"".join(struct.pack("<f", 0.0) for _ in range(silence_samples))
                await voice_pipeline.stt_service.transcribe(silence_pcm)

                # Простой запрос к LLM
                await voice_pipeline.llm_service.generate("привет", "warmup-session")

                # Короткий текст для TTS
                await voice_pipeline.tts_service.synthesize("Привет")
                print("[warmup] OpenAI warmup finished")
            except Exception as e:
                print(f"[warmup] OpenAI warmup failed: {e}")

        asyncio.create_task(_warmup())

    await server.wait_closed()


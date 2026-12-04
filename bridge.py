import asyncio
import json
import logging

import requests
import websockets

log = logging.getLogger("bridge")

LUNA_WS = "ws://127.0.0.1:9001/api/ws/text/origin"
INGEST_URL = "http://127.0.0.1:8000/ingest"

RETRY_MIN = 1      # сек: стартовая пауза между попытками подключения к Luna
RETRY_MAX = 5      # сек: максимальная пауза
POST_TIMEOUT = 5   # сек
POST_RETRIES = 3
QUEUE_SIZE = 1000


def extract_text(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
    except ValueError:
        return raw
    if isinstance(data, dict) and isinstance(data.get("text"), str):
        return data["text"]
    return raw


def post_text(session, text):
    session.post(
        INGEST_URL,
        json={"text": text, "source": "luna"},
        timeout=POST_TIMEOUT,
    ).raise_for_status()


async def sender(queue):
    """Отправляет строки на сервер по очереди, не блокируя приём из Luna."""
    session = requests.Session()
    while True:
        text = await queue.get()
        for attempt in range(1, POST_RETRIES + 1):
            try:
                await asyncio.to_thread(post_text, session, text)
                break
            except requests.RequestException as e:
                log.warning("ingest failed (%d/%d): %s", attempt, POST_RETRIES, e)
                await asyncio.sleep(0.5)
        else:
            log.error("dropped line: %s", text)


async def run():
    queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    sender_task = asyncio.create_task(sender(queue))
    delay = RETRY_MIN

    try:
        while True:
            try:
                log.info("connecting to Luna...")
                async with websockets.connect(
                    LUNA_WS, additional_headers={"User-Agent": "luna-bridge"}
                ) as ws:
                    log.info("connected to Luna")
                    delay = RETRY_MIN

                    async for raw in ws:
                        text = extract_text(raw)
                        if not text.strip():
                            continue
                        log.info("ORIGIN: %s", text)
                        try:
                            queue.put_nowait(text)
                        except asyncio.QueueFull:
                            log.error("queue is full, dropped line")

                log.warning("Luna closed the connection")

            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("Luna not ready, retrying... (%s)", e)

            await asyncio.sleep(delay)
            delay = min(delay * 2, RETRY_MAX)
    finally:
        sender_task.cancel()

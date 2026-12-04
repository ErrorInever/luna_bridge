import asyncio
import json
import logging

import requests
import websockets
from websockets.exceptions import WebSocketException

import config

log = logging.getLogger("bridge")

POST_TIMEOUT = 5   # сек
POST_RETRIES = 3
QUEUE_SIZE = 1000


class LunaState:
    """Текущее состояние подключения к Luna; изменение сразу уходит на сервер."""

    def __init__(self):
        self.connected = False
        self.changed = asyncio.Event()

    def set(self, connected):
        if connected != self.connected:
            self.connected = connected
            self.changed.set()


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
        config.INGEST_URL,
        json={"text": text, "source": "luna"},
        timeout=POST_TIMEOUT,
    ).raise_for_status()


def post_status(session, connected):
    session.post(
        config.STATUS_URL,
        json={"connected": connected},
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


async def status_reporter(state):
    """Сообщает серверу состояние Luna: при изменении и раз в STATUS_INTERVAL секунд."""
    session = requests.Session()
    while True:
        try:
            await asyncio.to_thread(post_status, session, state.connected)
        except requests.RequestException:
            pass  # сервер временно недоступен — попробуем в следующий раз
        try:
            await asyncio.wait_for(state.changed.wait(), config.STATUS_INTERVAL)
        except asyncio.TimeoutError:
            pass
        state.changed.clear()


async def run():
    queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    state = LunaState()
    tasks = [
        asyncio.create_task(sender(queue)),
        asyncio.create_task(status_reporter(state)),
    ]
    delay = config.LUNA_RETRY_MIN
    reported_down = False  # сообщение «Luna не подключена» печатаем один раз за простой

    try:
        while True:
            was_connected = False
            try:
                async with websockets.connect(
                    config.LUNA_WS_URL, additional_headers={"User-Agent": "luna-bridge"}
                ) as ws:
                    was_connected = True
                    reported_down = False
                    delay = config.LUNA_RETRY_MIN
                    state.set(True)
                    log.info("Connected to Luna")

                    async for raw in ws:
                        text = extract_text(raw)
                        if not text.strip():
                            continue
                        log.info("ORIGIN: %s", text)
                        try:
                            queue.put_nowait(text)
                        except asyncio.QueueFull:
                            log.error("queue is full, dropped line")

            except asyncio.CancelledError:
                raise
            except (OSError, WebSocketException):
                pass  # Luna недоступна или закрыла соединение
            except Exception as e:
                log.error("Unexpected bridge error: %r", e)

            state.set(False)
            if was_connected:
                log.warning("Luna disconnected, waiting for it...")
                reported_down = True
            elif not reported_down:
                log.warning("Luna is not connected, waiting for it...")
                reported_down = True

            await asyncio.sleep(delay)
            delay = min(delay * 2, config.LUNA_RETRY_MAX)
    finally:
        for task in tasks:
            task.cancel()

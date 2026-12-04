import asyncio
import json
import logging
import os
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

log = logging.getLogger("vn_reader")

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "app" / "frontend"
HISTORY_FILE = BASE_DIR / "data" / "messages.json"
HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)

MAX_MESSAGES = 100
SEND_TIMEOUT = 5  # сек: медленный клиент не должен блокировать остальных


def load_messages():
    """Читает историю. Битый файл не затираем, а откладываем в сторону."""
    if not HISTORY_FILE.exists():
        return []

    try:
        content = HISTORY_FILE.read_text(encoding="utf-8").strip()
        if not content:
            return []
        data = json.loads(content)
        if not isinstance(data, list):
            raise ValueError("history is not a list")
    except Exception as e:
        log.warning("history file is corrupted (%s), starting empty", e)
        try:
            os.replace(HISTORY_FILE, HISTORY_FILE.with_suffix(".json.corrupt"))
        except OSError:
            pass
        return []

    return [
        {"text": m["text"], "source": str(m.get("source", "unknown"))}
        for m in data
        if isinstance(m, dict) and isinstance(m.get("text"), str)
    ]


def save_messages(items):
    """Атомарная запись: при сбое посреди записи старый файл остаётся целым."""
    tmp = HISTORY_FILE.with_suffix(".json.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(list(items), f, ensure_ascii=False, indent=2)
        os.replace(tmp, HISTORY_FILE)
    except OSError as e:
        # например, файл временно занят антивирусом — приём текста не должен падать
        log.warning("cannot save history: %s", e)


messages = deque(load_messages(), maxlen=MAX_MESSAGES)
for _i, _m in enumerate(messages, start=1):
    _m["id"] = _i
next_id = len(messages) + 1

connections = set()
ingest_lock: Optional[asyncio.Lock] = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global ingest_lock
    ingest_lock = asyncio.Lock()
    yield


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")


class IngestRequest(BaseModel):
    text: str
    source: Optional[str] = "unknown"


async def _send(ws: WebSocket, message: dict):
    try:
        await asyncio.wait_for(ws.send_json(message), SEND_TIMEOUT)
    except Exception:
        return ws
    return None


async def broadcast(message: dict):
    if not connections:
        return
    results = await asyncio.gather(*(_send(ws, message) for ws in list(connections)))
    for dead in results:
        if dead is not None:
            connections.discard(dead)


@app.post("/ingest")
async def ingest(data: IngestRequest):
    global next_id

    if not data.text.strip():
        return {"status": "ignored"}

    # lock сохраняет порядок строк, даже если запросы придут одновременно
    async with ingest_lock:
        msg = {"id": next_id, "text": data.text, "source": data.source}
        next_id += 1
        messages.append(msg)
        save_messages(messages)
        await broadcast(msg)

    log.info("[%s] %s", data.source, data.text)
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()

    try:
        # Отправляем историю и докатываем то, что пришло за время отправки.
        # В ws регистрируемся только когда догнали — без дублей и пропусков.
        last_id = 0
        while True:
            pending = [m for m in messages if m["id"] > last_id]
            if not pending:
                break
            for m in pending:
                await ws.send_json(m)
                last_id = m["id"]

        connections.add(ws)

        while True:  # держим соединение, пока клиент не уйдёт
            event = await ws.receive()
            if event["type"] == "websocket.disconnect":
                break
    except Exception:
        pass  # обрыв соединения — штатная ситуация
    finally:
        connections.discard(ws)


@app.get("/ingest")
def get_messages():
    return list(messages)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def home():
    return FileResponse(
        FRONTEND_DIR / "templates" / "index.html",
        headers={"Cache-Control": "no-cache"},
    )

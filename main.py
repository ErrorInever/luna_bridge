import json
import logging
import os
import tempfile
from collections import deque
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
HISTORY_FILE = DATA_DIR / "messages.json"
DB_PATH = DATA_DIR / "app.db"

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")
logger = logging.getLogger("luna_bridge.server")

app = FastAPI(title="Luna Bridge Server")

connections: set[WebSocket] = set()

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "frontend" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "frontend" / "static")), name="static")


def load_messages() -> list:
    if not HISTORY_FILE.exists():
        return []

    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return []
            return json.loads(content)
    except Exception as e:
        logger.error(f"Error reading history file: {e}")
        return []


def save_messages(messages_seq):
    """Atomic write to prevent file corruption."""
    data_list = list(messages_seq)
    try:
        temp_fd, temp_path = tempfile.mkstemp(dir=DATA_DIR, prefix="messages_", suffix=".tmp")
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(data_list, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, HISTORY_FILE)
    except Exception as e:
        logger.error(f"Error saving history file: {e}")


messages = deque(load_messages(), maxlen=100)


class IngestRequest(BaseModel):
    text: str
    source: Optional[str] = "unknown"


async def broadcast(message: dict):
    dead = []
    for ws in list(connections):
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)

    for ws in dead:
        connections.discard(ws)


@app.post("/ingest")
async def ingest(data: IngestRequest):
    msg = {
        "text": data.text,
        "source": data.source
    }
    messages.append(msg)
    save_messages(messages)
    await broadcast(msg)
    logger.info(f"[{data.source}] {data.text}")
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    connections.add(ws)
    logger.info("New WebSocket client connected")

    try:
        # Send history on connect
        for msg in messages:
            await ws.send_json(msg)

        while True:
            await ws.receive_text()  # Keepalive
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected gracefully")
    except Exception as e:
        logger.warning(f"WebSocket client disconnected with error: {e}")
    finally:
        connections.discard(ws)


@app.get("/ingest")
def get_messages():
    return list(messages)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

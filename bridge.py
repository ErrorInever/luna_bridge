import asyncio
import json
import logging
import websockets
import httpx

LUNA_WS = "ws://127.0.0.1:9001/api/ws/text/origin"
INGEST_URL = "http://127.0.0.1:8000/ingest"

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")
logger = logging.getLogger("luna_bridge.bridge")


async def run():
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            try:
                logger.info("Connecting to Luna WS...")
                async with websockets.connect(
                    LUNA_WS,
                    additional_headers={"User-Agent": "luna-bridge"},
                ) as ws:
                    logger.info("Connected to Luna")

                    while True:
                        msg = await ws.recv()

                        try:
                            data = json.loads(msg)
                            text = data.get("text", msg) if isinstance(data, dict) else msg
                        except Exception:
                            text = str(msg)

                        try:
                            await client.post(
                                INGEST_URL,
                                json={
                                    "text": text,
                                    "source": "luna"
                                }
                            )
                        except Exception as post_err:
                            logger.warning(f"Failed to post ingest message: {post_err}")

                        logger.info(f"ORIGIN: {text}")

            except Exception as e:
                logger.warning(f"Luna not ready or disconnected, retrying in 2s... ({e})")
                await asyncio.sleep(2)

import asyncio
import logging
import multiprocessing
import os
import sys
import time
import webbrowser
from pathlib import Path

import requests
import uvicorn

# main:app импортируется по имени, поэтому работаем из папки проекта
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)

import bridge  # noqa: E402
import config  # noqa: E402


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def run_server():
    setup_logging()
    uvicorn.run("main:app", host=config.SERVER_HOST, port=config.SERVER_PORT, reload=False)


def run_bridge():
    setup_logging()
    try:
        asyncio.run(bridge.run())
    except KeyboardInterrupt:
        pass


def wait_server(timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(config.HEALTH_URL, timeout=1).ok:
                return True
        except requests.RequestException:
            time.sleep(0.5)
    return False


def start(target):
    proc = multiprocessing.Process(target=target, daemon=True)
    proc.start()
    return proc


if __name__ == "__main__":
    setup_logging()
    log = logging.getLogger("run")

    server = start(run_server)

    if not wait_server():
        log.error("server did not start")
        server.terminate()
        sys.exit(1)
    log.info("server ready")

    bridge_proc = start(run_bridge)
    if config.OPEN_BROWSER:
        webbrowser.open(config.SERVER_URL)

    try:
        while server.is_alive():
            if not bridge_proc.is_alive():
                log.warning("bridge stopped, restarting")
                bridge_proc = start(run_bridge)
            time.sleep(1)
        log.error("server stopped")
    except KeyboardInterrupt:
        pass
    finally:
        for proc in (bridge_proc, server):
            if proc.is_alive():
                proc.terminate()

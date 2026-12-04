# Единый файл настроек проекта.

# --- Веб-сервер (страница для браузера) ---
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8000
OPEN_BROWSER = True           # открывать браузер при запуске run.py

# --- LunaTranslator ---
LUNA_WS_URL = "ws://127.0.0.1:9001/api/ws/text/origin"
LUNA_RETRY_MIN = 1            # сек: пауза между попытками подключения к Luna
LUNA_RETRY_MAX = 5            # сек: максимальная пауза (растёт постепенно)

# --- История ---
HISTORY_SIZE = 100            # сколько последних строк хранить и показывать

# --- Служебное ---
STATUS_INTERVAL = 3           # сек: как часто мост сообщает серверу, что Luna подключена

# Производные адреса — обычно менять не нужно
SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"
INGEST_URL = f"{SERVER_URL}/ingest"
STATUS_URL = f"{SERVER_URL}/luna-status"
HEALTH_URL = f"{SERVER_URL}/health"

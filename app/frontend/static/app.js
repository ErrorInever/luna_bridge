// ===== Настройки =====

// Список размеров шрифта (px) — меняйте как угодно.
const FONT_SIZES = [14, 16, 18, 20, 22, 24, 28, 32, 36, 40, 48];
const DEFAULT_FONT_SIZE = 20;

// Список шрифтов: [название в списке, значение font-family].
const FONTS = [
    ["Noto Sans JP", '"Noto Sans JP", sans-serif'],
    ["Noto Serif JP", '"Noto Serif JP", serif'],
    ["BIZ UDPGothic", '"BIZ UDPGothic", "Noto Sans JP", sans-serif'],
    ["Yu Gothic", '"Yu Gothic", "YuGothic", "Noto Sans JP", sans-serif'],
    ["Yu Mincho", '"Yu Mincho", "YuMincho", "Noto Serif JP", serif'],
    ["Meiryo", 'Meiryo, "Noto Sans JP", sans-serif'],
];
const DEFAULT_FONT = FONTS[0][0];

let maxMessages = 100; // сколько строк держим в DOM; сервер присылает своё значение (HISTORY_SIZE в config.py)

const container = document.getElementById("container");
const root = document.documentElement;

// ===== Сохранение настроек =====

function loadSetting(key, fallback) {
    try {
        return localStorage.getItem(key) ?? fallback;
    } catch (e) {
        return fallback;
    }
}

function saveSetting(key, value) {
    try {
        localStorage.setItem(key, value);
    } catch (e) {}
}

// ===== Размер шрифта =====

const fontSizeSelect = document.getElementById("fontSizeSelect");

for (const size of FONT_SIZES) {
    fontSizeSelect.add(new Option(size, size));
}

function applyFontSize(size) {
    root.style.setProperty("--msg-font-size", size + "px");
}

fontSizeSelect.addEventListener("change", (e) => {
    applyFontSize(e.target.value);
    saveSetting("fontSize", e.target.value);
});

let savedSize = Number(loadSetting("fontSize", DEFAULT_FONT_SIZE));
if (!FONT_SIZES.includes(savedSize)) savedSize = FONT_SIZES.includes(DEFAULT_FONT_SIZE) ? DEFAULT_FONT_SIZE : FONT_SIZES[0];
fontSizeSelect.value = savedSize;
applyFontSize(savedSize);

// ===== Шрифт =====

const fontFamilySelect = document.getElementById("fontFamilySelect");

for (const [name] of FONTS) {
    fontFamilySelect.add(new Option(name, name));
}

function applyFont(name) {
    const font = FONTS.find(([n]) => n === name) || FONTS[0];
    root.style.setProperty("--msg-font-family", font[1]);
}

fontFamilySelect.addEventListener("change", (e) => {
    applyFont(e.target.value);
    saveSetting("fontFamily", e.target.value);
});

let savedFont = loadSetting("fontFamily", DEFAULT_FONT);
if (!FONTS.some(([n]) => n === savedFont)) savedFont = DEFAULT_FONT;
fontFamilySelect.value = savedFont;
applyFont(savedFont);

// ===== Тема =====

const themeSelect = document.getElementById("themeSelect");

const themes = {
    dark: {
        "--bg": "#232428",
        "--text": "#c8c8c8",
        "--muted": "#8a8f98",
        "--card": "rgba(255,255,255,0.04)",
        "--border": "rgba(255,255,255,0.06)"
    },

    soft: {
        "--bg": "#1f2227",
        "--text": "#d6d6d6",
        "--muted": "#9aa0a6",
        "--card": "rgba(255,255,255,0.05)",
        "--border": "rgba(255,255,255,0.08)"
    },

    sepia: {
        "--bg": "#2a2420",
        "--text": "#e6d3b3",
        "--muted": "#b8a88f",
        "--card": "rgba(255, 240, 220, 0.05)",
        "--border": "rgba(255, 240, 220, 0.1)"
    }
};

function applyTheme(name) {
    const theme = themes[name] || themes.dark;
    for (const key in theme) {
        root.style.setProperty(key, theme[key]);
    }
}

themeSelect.addEventListener("change", (e) => {
    applyTheme(e.target.value);
    saveSetting("theme", e.target.value);
});

let savedTheme = loadSetting("theme", "dark");
if (!(savedTheme in themes)) savedTheme = "dark";
themeSelect.value = savedTheme;
applyTheme(savedTheme);

// ===== Сообщения =====

function addMessage(msg) {
    const div = document.createElement("div");
    div.className = "msg";
    div.lang = "ja";

    const inner = document.createElement("div");
    inner.textContent = msg.text; // textContent: без интерпретации HTML
    div.appendChild(inner);

    container.appendChild(div);

    while (container.children.length > maxMessages) {
        container.removeChild(container.firstChild);
    }
}

// ===== Индикаторы состояния =====

const statusLamp = document.getElementById("statusLamp");

let serverOnline = false;
let lunaConnected = false;

// Зелёная лампочка — сервер жив и Luna подключена, иначе красная.
function updateLamp() {
    const ok = serverOnline && lunaConnected;
    statusLamp.classList.toggle("ok", ok);
    statusLamp.classList.toggle("off", !ok);

    const server = serverOnline ? "online" : "offline";
    const luna = !serverOnline ? "unknown" : lunaConnected ? "connected" : "not connected";
    statusLamp.title = `Server: ${server}\nLuna: ${luna}`;
}

function showServer(online) {
    serverOnline = online;
    if (!online) lunaConnected = false;
    updateLamp();
}

function showLuna(connected) {
    lunaConnected = connected;
    updateLamp();
}

// ===== WebSocket с автопереподключением =====

const WS_URL = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws";
const RETRY_MIN = 500;
const RETRY_MAX = 5000;
let retryDelay = RETRY_MIN;

function connect() {
    const ws = new WebSocket(WS_URL);

    ws.onopen = () => {
        retryDelay = RETRY_MIN;
        showServer(true);
        // сервер заново присылает всю историю — очищаем, чтобы не было дублей
        container.replaceChildren();
    };

    ws.onmessage = (event) => {
        let msg;
        try {
            msg = JSON.parse(event.data);
        } catch (e) {
            return;
        }
        if (msg.type === "status") {
            showLuna(Boolean(msg.luna));
            if (Number.isInteger(msg.history_size) && msg.history_size > 0) {
                maxMessages = msg.history_size;
            }
        } else if (typeof msg.text === "string") {
            addMessage(msg);
        }
    };

    ws.onclose = () => {
        showServer(false);
        setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 2, RETRY_MAX);
    };

    ws.onerror = () => ws.close();
}

connect();

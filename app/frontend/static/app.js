const fontSelect = document.getElementById("fontSizeSelect");
const themeSelect = document.getElementById("themeSelect");
const statusIndicator = document.getElementById("statusIndicator");
const container = document.getElementById("container");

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

function applyFontSize(size) {
    document.documentElement.style.setProperty("--msg-font-size", size + "px");
    if (fontSelect) fontSelect.value = size;
    localStorage.setItem("vn_reader_font_size", size);
}

function applyTheme(themeKey) {
    const theme = themes[themeKey] || themes.dark;
    for (const key in theme) {
        document.documentElement.style.setProperty(key, theme[key]);
    }
    if (themeSelect) themeSelect.value = themeKey;
    localStorage.setItem("vn_reader_theme", themeKey);
}

// Restore saved settings
const savedFontSize = localStorage.getItem("vn_reader_font_size") || "20";
const savedTheme = localStorage.getItem("vn_reader_theme") || "dark";
applyFontSize(savedFontSize);
applyTheme(savedTheme);

if (fontSelect) {
    fontSelect.addEventListener("change", (e) => applyFontSize(e.target.value));
}

if (themeSelect) {
    themeSelect.addEventListener("change", (e) => applyTheme(e.target.value));
}

let ws = null;
let reconnectTimer = null;

function updateStatus(connected) {
    if (!statusIndicator) return;
    if (connected) {
        statusIndicator.textContent = "Connected";
        statusIndicator.className = "status-badge connected";
    } else {
        statusIndicator.textContent = "Disconnected";
        statusIndicator.className = "status-badge disconnected";
    }
}

function connect() {
    const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${wsProtocol}//${window.location.host}/ws`;

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        updateStatus(true);
        if (reconnectTimer) {
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
        }
    };

    ws.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            const div = document.createElement("div");
            div.className = "msg";
            div.innerHTML = `<div>${msg.text}</div>`;
            container.appendChild(div);
            container.scrollTop = container.scrollHeight;
        } catch (e) {
            console.error("Failed to parse websocket message", e);
        }
    };

    ws.onclose = () => {
        updateStatus(false);
        scheduleReconnect();
    };

    ws.onerror = () => {
        updateStatus(false);
        ws.close();
    };
}

function scheduleReconnect() {
    if (!reconnectTimer) {
        reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            connect();
        }, 2000);
    }
}

connect();
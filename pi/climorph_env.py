"""Loads the private settings from <repo>/.env (never committed - copy .env.example to .env and fill it in).

Values already set in the real environment win over .env. No extra packages needed.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(ROOT, ".env")


def load():
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                os.environ.setdefault(k.strip(), v)


load()
PI_HOST = os.environ.get("CLIMORPH_PI_HOST", "")          # IP or hostname of the Pi
PI_USER = os.environ.get("CLIMORPH_PI_USER", "")
PI_PW = os.environ.get("CLIMORPH_PI_PW", "")
HTTP_PORT = int(os.environ.get("CLIMORPH_HTTP_PORT", "8080") or 8080)
WIFI_SSID = os.environ.get("CLIMORPH_WIFI_SSID", "")      # 2.4 GHz WiFi for node OTA updates
WIFI_PASS = os.environ.get("CLIMORPH_WIFI_PASS", "")


def need(value, name, flag):
    if not value:
        raise SystemExit(f"{name} not set: put it in .env (see .env.example) or pass {flag}")
    return value


def api_host(default_local=True):
    """host:port of the controller API: the Pi from .env, else this machine."""
    if PI_HOST:
        return f"{PI_HOST}:{HTTP_PORT}"
    return f"localhost:{HTTP_PORT}" if default_local else ""

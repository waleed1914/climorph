"""CLIMORPH wall controller.

Runs the motion engine, streams every disk's pose to the master ESP32, and serves
the CLIMORPH web UI (climorph-circle.html) so the Pi touch screen, phones and
laptops can all control the wall.

  Pi :  python3 climorph.py --port /dev/serial0
  PC :  python climorph.py --port COM5          (master ESP32 on USB, for testing)
        python climorph.py                       (no hardware, UI only)

Then open  http://<pi-ip>:8080/        full 3D view (phone / laptop)
           http://<pi-ip>:8080/?lite   2D view for the Pi's own screen
"""
import argparse
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine as E
from link import MasterLink

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PAGE = os.path.join(ROOT, "climorph-circle.html")
VENDOR = os.path.join(HERE, "vendor")
SAVED = os.path.expanduser("~/.climorph-movements.json")
LIMITS = os.path.expanduser("~/.climorph-limits.json")   # angle limits, change with: nodecmd.py limits <lr> <ud>

CDN = {  # served locally so the wall works without internet
    "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js": "/vendor/three.min.js",
    "https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js": "/vendor/OrbitControls.js",
}

eng = E.Engine()
link = None


def page_bytes():
    with open(PAGE, encoding="utf-8") as f:
        html = f.read()
    for url, local in CDN.items():
        if os.path.exists(os.path.join(VENDOR, os.path.basename(local))):
            html = html.replace(url, local)
    return html.encode("utf-8")


def load_limits():
    try:
        with open(LIMITS, encoding="utf-8") as f:
            d = json.load(f)
        eng.set_limits(d["lr"], d["ud"])
    except Exception:
        pass


def push_limits():
    """Send the limits to every node (they save them). Done on change and every 30 s for late boards."""
    if link:
        link.send_cmd(0, "limits %g %g" % (eng.S["limLR"], eng.S["limUD"]))


def load_saved():
    try:
        with open(SAVED, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def store_saved(items):
    tmp = SAVED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f)
    os.replace(tmp, SAVED)


ANY_SCREEN = False   # set from --any-screen in main()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            # the UI runs ONLY on the Pi's own screen (no second screen fighting it);
            # start with --any-screen to allow other devices again
            if not ANY_SCREEN and self.client_address[0] not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
                return self._send(403, b"<!doctype html><meta charset=utf-8><body style='font:20px sans-serif;"
                                  b"background:#000;color:#ccc;padding:40px'>CLIMORPH: the control screen is the wall's "
                                  b"own screen (Raspberry Pi). This device is not allowed.</body>", "text/html; charset=utf-8")
            return self._send(200, page_bytes(), "text/html; charset=utf-8")
        if path.startswith("/vendor/") and re.fullmatch(r"/vendor/[\w.]+\.js", path):
            fp = os.path.join(VENDOR, os.path.basename(path))
            if os.path.exists(fp):
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), "application/javascript")
        if re.fullmatch(r"/fw/[\w.-]+\.bin", path):   # firmware for over-the-air node updates
            fp = os.path.join(HERE, "fw", os.path.basename(path))
            if os.path.exists(fp):
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), "application/octet-stream")
        if path == "/api/state":
            st = eng.state()
            st["link"] = {"ok": bool(link and link.ok), "port": link.port if link else None,
                          "sent": link.sent if link else 0, "reply": link.last_reply if link else "no master",
                          "alive": link.alive if link else {}}
            st["page"] = int(os.path.getmtime(PAGE))   # screens reload when the UI file is updated
            return self._send(200, st)
        if path == "/api/saved":
            return self._send(200, load_saved())
        self._send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            d = self._json()
        except Exception:
            return self._send(400, {"error": "bad json"})
        if path == "/api/settings":
            left = eng.set_settings(d)
            if left:                        # mode changed too fast: refused, tell the screen how long to wait
                return self._send(409, {"ok": False, "locked": round(left, 1), "mode": eng.S["mode"]})
        elif path == "/api/ripple":
            eng.add_ripple(d.get("x", 0), d.get("y", E.CY), d.get("str", 1))
        elif path == "/api/compose":
            eng.set_compose(d)
        elif path == "/api/limits":         # {"lr": deg, "ud": deg} -> engine + every node, saved
            lr, ud = eng.set_limits(d.get("lr", eng.S["limLR"]), d.get("ud", eng.S["limUD"]))
            with open(LIMITS, "w", encoding="utf-8") as f:
                json.dump({"lr": lr, "ud": ud}, f)
            push_limits()
            return self._send(200, {"ok": True, "lr": lr, "ud": ud})
        elif path == "/api/hold":
            eng.hold = bool(d.get("on"))
        elif path == "/api/node":           # calibration command to one node (0 = all)
            if not link:
                return self._send(503, {"error": "no master"})
            link.send_cmd(int(d.get("id", 0)), str(d.get("cmd", "")))
        elif path == "/api/saved":
            if not isinstance(d, list):
                return self._send(400, {"error": "expected list"})
            store_saved(d)
        else:
            return self._send(404, {"error": "not found"})
        self._send(200, {"ok": True, "ver": eng.ver})


def main():
    global link
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="master serial port, e.g. /dev/serial0 or COM5")
    ap.add_argument("--baud", type=int, default=460800)
    ap.add_argument("--http", type=int, default=8080)
    ap.add_argument("--hz", type=int, default=30, help="engine + send rate")
    ap.add_argument("--sun-speed", type=float, default=7.0, help="sun cycle speed, 1 = one day in ~44 s (default 7)")
    ap.add_argument("--any-screen", action="store_true", help="let other devices open the UI too (default: Pi screen only)")
    a = ap.parse_args()
    global ANY_SCREEN
    ANY_SCREEN = a.any_screen
    eng.S["sunSpeed"] = a.sun_speed

    link = MasterLink(a.port, a.baud) if a.port else None
    load_limits()

    last_ping = [0.0]
    last_lim = [0.0]

    def on_tick(e):
        if not link:
            return
        link.send_poses(e.poses())
        now = time.monotonic()
        if now - last_ping[0] > 2:
            last_ping[0] = now
            link.ping()
        if now - last_lim[0] > 30:
            last_lim[0] = now
            push_limits()

    threading.Thread(target=E.run_forever, args=(eng, a.hz, on_tick), daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", a.http), Handler)
    print(f"CLIMORPH running: http://localhost:{a.http}/   master: {a.port or 'none'}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

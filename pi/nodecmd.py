"""Send a calibration/test command to one mechanism through the running controller.

  python nodecmd.py 1 sweep            mechanism 1 tilts, then twists (16 s)
  python nodecmd.py 1 center           both servos to centre for 10 s (fit the horns)
  python nodecmd.py 1 trim a 4         nudge servo A centre by +4 deg (saved on the node)
  python nodecmd.py 1 dir b -1         flip servo B
  python nodecmd.py 1 pose 30 0        hold tilt 30 deg for 10 s
  python nodecmd.py 1 reboot           restart the node
  python nodecmd.py 0 show             0 = every node (each prints on its own USB port)
  python nodecmd.py hold on|off        park the whole wall flat / resume

Firmware update over WiFi (no USB). Put the new build at pi/fw/climorph_node.bin first:
  python nodecmd.py 1 ota                                one node (try this first), WiFi from .env
  python nodecmd.py 0 ota                                every node, started 2 s apart
  python nodecmd.py 1 ota <wifi-name> <wifi-password>    or give the WiFi yourself
The WiFi must be the one this computer is on; nodes download from this computer.

From another computer it talks to CLIMORPH_PI_HOST in .env (or pass --host <PI_IP>:8080).
"""
import argparse
import json
import os
import socket
import urllib.request

import climorph_env as env

HERE = os.path.dirname(os.path.abspath(__file__))


def post(host, path, body):
    req = urllib.request.Request(f"http://{host}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.read().decode()


def lan_ip():
    """This computer's address on the local network (no packet is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=env.api_host())
    ap.add_argument("target", help="mechanism number (0 = all) or 'hold'")
    ap.add_argument("words", nargs="+")
    a = ap.parse_args()
    if a.target == "limits":
        print(post(a.host, "/api/limits", {"lr": float(a.words[0]), "ud": float(a.words[1])}))
        return
    if a.target == "hold":
        print(post(a.host, "/api/hold", {"on": a.words[0] == "on"}))
        return
    if a.words == ["ota"]:
        a.words += [env.need(env.WIFI_SSID, "CLIMORPH_WIFI_SSID", "<wifi-name>"),
                    env.need(env.WIFI_PASS, "CLIMORPH_WIFI_PASS", "<wifi-password>")]
    cmd = " ".join(a.words)
    if a.words[0] == "ota" and len(a.words) >= 3 and not a.words[1].startswith("http"):
        fw = os.path.join(HERE, "fw", "climorph_node.bin")
        if a.host.startswith("localhost") and not os.path.exists(fw):
            raise SystemExit(f"missing {fw} - build the firmware and copy the .bin there first")
        host = a.host if not a.host.startswith("localhost") else f"{lan_ip()}:{a.host.split(':')[1]}"
        url = f"http://{host}/fw/climorph_node.bin"
        cmd = f"ota {url} {a.words[1]} {' '.join(a.words[2:])}"
        print("node will download", url)
    print(post(a.host, "/api/node", {"id": int(a.target), "cmd": cmd}))


if __name__ == "__main__":
    main()

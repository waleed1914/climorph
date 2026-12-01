"""CLIMORPH health check - run from ANY laptop on the same network as the Pi.

  python pi/expo_check.py                         # quick check over HTTP (no password)
  python pi/expo_check.py --host 192.168.x.y      # Pi has a different IP at the venue
  python pi/expo_check.py --ssh                   # + service, logs, temperature, disk, file sync
  python pi/expo_check.py --watch 10              # repeat every 10 s (Ctrl+C to stop)
  python pi/expo_check.py --ssh --logs 200        # show the last 200 log lines

Pi address, user and password come from .env (copy .env.example). --ssh needs: pip install paramiko
"""
import argparse
import getpass
import hashlib
import json
import os
import sys
import time
import urllib.request

import climorph_env as env

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXPECTED_NODES = 60
# Files deploy.py puts on the Pi - used for the "is the Pi running the repo version?" check.
SYNC_FILES = ["climorph-circle.html", "pi/engine.py", "pi/climorph.py", "pi/link.py",
              "pi/nodecmd.py", "pi/deploy.py", "pi/fw/climorph_node.bin"]

OK, BAD, WARN = "[ OK ]", "[FAIL]", "[WARN]"


def http_check(host):
    url = f"http://{host}/api/state"
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            st = json.load(r)
    except Exception as e:
        print(BAD, f"controller not answering at {url}: {e}")
        print("       -> Pi off / wrong IP / different WiFi / service stopped (try --ssh).")
        return False
    print(OK, f"controller answering at {url}")
    link = st.get("link", {})
    print(OK if link.get("ok") else BAD, f"master ESP32 link: port={link.get('port')} "
          f"frames sent={link.get('sent')} last reply='{link.get('reply')}'")
    alive = {int(k): v for k, v in (link.get("alive") or {}).items()}
    missing = [i for i in range(1, EXPECTED_NODES + 1) if i not in alive]
    mark = OK if not missing else (WARN if alive else BAD)
    print(mark, f"nodes online: {len(alive)}/{EXPECTED_NODES}  {sorted(alive) or 'none'}")
    if missing and alive:
        print("       offline:", compact(missing))
    S = st.get("S", {})
    print(OK, f"mode={S.get('mode')} hold={st.get('hold')} limits LR={S.get('limLR')} UD={S.get('limUD')} "
          f"engine ver={st.get('ver')}")
    if st.get("page"):
        print(OK, "UI file on Pi last changed", time.strftime("%Y-%m-%d %H:%M", time.localtime(st["page"])))
    return True


def compact(ids):
    out, start = [], None
    for i, n in enumerate(ids):
        if start is None:
            start = n
        if i + 1 == len(ids) or ids[i + 1] != n + 1:
            out.append(str(start) if start == n else f"{start}-{n}")
            start = None
    return ", ".join(out)


def ssh_check(host, user, logs):
    try:
        import paramiko
    except ImportError:
        print(BAD, "paramiko missing: pip install paramiko"); return
    pw = env.PI_PW or getpass.getpass(f"password for {user}@{host}: ")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(host, username=user, password=pw, timeout=10)
    except Exception as e:
        print(BAD, f"SSH to {user}@{host} failed: {e}"); return

    def run(cmd):
        _, out, _ = ssh.exec_command(cmd, timeout=20)
        return out.read().decode(errors="replace").strip()

    active = run("systemctl is-active climorph")
    print(OK if active == "active" else BAD, f"climorph.service: {active}")
    print(OK, "service command:", run("systemctl show -p ExecStart --value climorph | grep -o 'climorph.py[^;]*' | head -1"))
    print(OK, "uptime:", run("uptime -p"), "| IP:", run("hostname -I"))
    temp = run("vcgencmd measure_temp 2>/dev/null || cat /sys/class/thermal/thermal_zone0/temp")
    print(OK, "CPU temp:", temp, "| throttled:", run("vcgencmd get_throttled 2>/dev/null") or "n/a")
    print(OK, "disk:", run("df -h / | tail -1 | awk '{print $3\" used of \"$2\" (\"$5\")\"}'"))
    usb = run("ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null")
    print(OK if usb else BAD, "master USB serial:", usb or "NOT FOUND (master unplugged?)")
    print(OK, "kiosk browser running:", "yes" if run("pgrep -f 'chromium|firefox' | head -1") else "NO")

    # repo <-> Pi file sync
    home = run("echo $HOME")
    remote = run("cd %s/climorph && md5sum %s 2>/dev/null" % (home, " ".join(f"'{f}'" for f in SYNC_FILES)))
    remote_md5 = {line.split(None, 1)[1].strip(): line.split()[0] for line in remote.splitlines() if line}
    stale = []
    for f in SYNC_FILES:
        with open(os.path.join(ROOT, f), "rb") as fh:
            local = hashlib.md5(fh.read()).hexdigest()
        if remote_md5.get(f) != local:
            stale.append(f)
    if stale:
        print(WARN, "Pi files differ from this laptop's repo:", ", ".join(stale))
        print("       -> git pull here first; if the repo is newer run: python pi/deploy.py --host", host)
    else:
        print(OK, "Pi files match this laptop's repo")

    errs = run("journalctl -u climorph --since '1 hour ago' --no-pager | grep -ciE 'error|traceback|cannot open|failed'")
    print(OK if errs in ("", "0") else WARN, f"errors in the last hour of logs: {errs or 0}")
    print(f"\n----- last {logs} log lines (journalctl -u climorph) -----")
    print(run(f"journalctl -u climorph -n {int(logs)} --no-pager"))
    ssh.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=env.PI_HOST)
    ap.add_argument("--http-port", type=int, default=env.HTTP_PORT)
    ap.add_argument("--user", default=env.PI_USER)
    ap.add_argument("--ssh", action="store_true", help="also check service, logs, temp, disk, file sync")
    ap.add_argument("--logs", type=int, default=40)
    ap.add_argument("--watch", type=float, default=0, help="repeat the HTTP check every N seconds")
    a = ap.parse_args()
    env.need(a.host, "CLIMORPH_PI_HOST", "--host")
    if a.ssh:
        env.need(a.user, "CLIMORPH_PI_USER", "--user")

    print(f"=== CLIMORPH check {time.strftime('%Y-%m-%d %H:%M:%S')}  Pi={a.host} ===")
    ok = http_check(f"{a.host}:{a.http_port}")
    if a.ssh:
        ssh_check(a.host, a.user, a.logs)
    while a.watch:
        time.sleep(a.watch)
        print(f"\n=== {time.strftime('%H:%M:%S')} ===")
        http_check(f"{a.host}:{a.http_port}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

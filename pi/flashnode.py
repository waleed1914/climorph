"""Flash one node ESP32 on USB with the final firmware, give it its wall number, and log it.

  python pi/flashnode.py 2            (finds the CP210x port by itself)
  python pi/flashnode.py 2 --port COM10
  python pi/flashnode.py 2 --build    (recompile first; otherwise uses firmware/build/node)

Afterwards it prints the board's settings and adds a row to firmware/CALIBRATION.md.
Angle limits are NOT baked in per board: change them later for the whole wall with
    python pi/nodecmd.py --host 192.168.1.31:8080 limits <lr> <ud>
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
import time

import serial
from serial.tools import list_ports

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CLI = r"C:/Program Files/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
SKETCH = os.path.join(ROOT, "firmware", "climorph_node")
BUILD = os.path.join(ROOT, "firmware", "build", "node")
CAL = os.path.join(ROOT, "firmware", "CALIBRATION.md")
SUNSPEED = 7          # same as the Pi default (climorph.py --sun-speed)


def find_port():
    ports = [p.device for p in list_ports.comports() if p.vid == 0x10C4 or "CP210" in (p.description or "")]
    if len(ports) != 1:
        sys.exit(f"plug in exactly ONE ESP32 (found CP210x ports: {ports or 'none'}) or pass --port")
    return ports[0]


def console(port):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout, s.dtr, s.rts = port, 115200, 0.3, False, False
    s.open()
    return s


def ask(s, cmd, wait=1.0):
    s.reset_input_buffer()
    s.write((cmd + "\n").encode())
    time.sleep(wait)
    lines = [l for l in s.read(8000).decode(errors="replace").splitlines() if l.startswith("# node fw=")]
    return lines[-1] if lines else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id", type=int)
    ap.add_argument("--port")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--no-flash", action="store_true", help="board already flashed (firmware/flash.py): only set id + log")
    a = ap.parse_args()
    if not 1 <= a.id <= 60:
        sys.exit("id must be 1..60")
    port = a.port or find_port()

    if a.no_flash:
        pass
    elif not os.path.exists(CLI):   # no Arduino IDE on this laptop: use the committed binaries
        r = subprocess.run([sys.executable, os.path.join(ROOT, "firmware", "flash.py"), "node", "--keep-id", "--port", port])
        if r.returncode:
            sys.exit(r.returncode)
    else:
        if a.build or not os.path.exists(os.path.join(BUILD, "climorph_node.ino.bin")):
            subprocess.run([CLI, "compile", "--fqbn", "esp32:esp32:esp32", "--output-dir", BUILD, SKETCH], check=True)
        print(f"flashing node {a.id} on {port} ...", flush=True)
        r = subprocess.run([CLI, "upload", "--fqbn", "esp32:esp32:esp32:UploadSpeed=115200", "-p", port,
                            "--input-dir", BUILD, SKETCH], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-1500:], r.stderr[-1500:])
            sys.exit("upload FAILED - hold BOOT while it connects, or try another cable")

    time.sleep(2.5)
    s = console(port)
    line = ""
    for _ in range(3):
        line = ask(s, f"id {a.id}")
        if f" id={a.id} " in line:
            break
    if f" id={a.id} " in line:
        # old boards keep settings from earlier firmware: force the current wall-wide values
        line = ask(s, f"sunspeed {SUNSPEED}") or line
        line = ask(s, "slack a 0") or line          # old boards had slack b 4 = jerk at every up/down reversal
        line = ask(s, "slack b 0") or line
    s.close()
    if f" id={a.id} " not in line:
        sys.exit(f"board did not confirm id {a.id}: {line or 'no answer'}")
    print(line)

    v = dict(re.findall(r"(\w+)=(\S+)", line))
    row = (f"| {a.id} | {datetime.date.today()} | {v.get('fw')} | {v.get('trimA')} | {v.get('trimB')} | {v.get('dirA')} | "
           f"{v.get('dirB')} | {v.get('gain')} | {v.get('yawgain')} | {v.get('mix')} | {v.get('swap')} | "
           f"{v.get('limits')} | {v.get('slackA')} | {v.get('slackB')} | {v.get('sunspeed')} | "
           f"flashed by flashnode.py, not checked yet. MAC {v.get('mac')} |\n")
    with open(CAL, encoding="utf-8") as f:
        text = f.read()
    marker = "\n\n## Servo roles"            # the table ends right before this heading
    text = text.replace(marker, "\n" + row.rstrip("\n") + marker, 1) if marker in text else text + row
    with open(CAL, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"OK node {a.id}  MAC {v.get('mac')}  limits {v.get('limits')}  -> row added to CALIBRATION.md")
    print("unplug it, plug in the next board and run:  python pi/flashnode.py", a.id + 1)


if __name__ == "__main__":
    main()

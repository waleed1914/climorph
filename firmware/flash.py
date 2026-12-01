"""Flash CLIMORPH ESP32s from any laptop - no Arduino IDE needed, only:  pip install esptool pyserial

  python firmware/flash.py master                  # flash the master ESP32 (auto-finds the USB port)
  python firmware/flash.py node 7                  # flash a node, give it id 7, log it in CALIBRATION.md
  python firmware/flash.py node 7 --port COM10     # pick the port yourself
  python firmware/flash.py node 7 --keep-id        # update firmware only, keep the board's id/calibration
  python firmware/flash.py build                   # recompile both from source (needs Arduino IDE / arduino-cli)
                                                   # and refresh firmware/bin + pi/fw - then commit and push

Ready-made binaries live in firmware/bin/<master|node>/ and are committed to git, so a fresh clone can flash
straight away. Only the app parts are written (not the whole 4 MB flash), so a node's saved id and calibration
survive a re-flash.
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BIN = os.path.join(HERE, "bin")
CLI_DEFAULT = r"C:/Program Files/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
FQBN = "esp32:esp32:esp32"
# same offsets the Arduino IDE uses for a plain ESP32 with the default partition table
PARTS = [("0x1000", "bootloader.bin"), ("0x8000", "partitions.bin"), ("0xe000", "boot_app0.bin"), ("0x10000", "app.bin")]


def find_port():
    from serial.tools import list_ports
    ports = [p.device for p in list_ports.comports() if p.vid == 0x10C4 or "CP210" in (p.description or "")]
    if len(ports) != 1:
        sys.exit(f"plug in exactly ONE ESP32 (found CP210x ports: {ports or 'none'}) or pass --port COMx")
    return ports[0]


def flash(target, port):
    d = os.path.join(BIN, target)
    args = []
    for off, name in PARTS:
        p = os.path.join(d, name)
        if not os.path.exists(p):
            sys.exit(f"missing {p} - run: python firmware/flash.py build")
        args += [off, p]
    with open(os.path.join(d, "VERSION.txt"), encoding="utf-8") as f:
        print(f"flashing {target} on {port}:", f.read().strip(), flush=True)
    cmd = [sys.executable, "-m", "esptool", "--chip", "esp32", "--port", port, "--baud", "115200",
           "--before", "default-reset", "--after", "hard-reset", "write-flash", "-z",
           "--flash-mode", "keep", "--flash-freq", "keep", "--flash-size", "keep"] + args
    if subprocess.run(cmd).returncode:
        sys.exit("upload FAILED - hold the BOOT button while it says 'Connecting...', or try another USB cable")
    print(f"OK {target} flashed")


def build(cli):
    if not os.path.exists(cli):
        sys.exit(f"arduino-cli not found at {cli} - install Arduino IDE + ESP32 core 3.3.12, or pass --cli")
    import re
    boot_app0 = None
    for base in [os.path.expandvars(r"%LOCALAPPDATA%\Arduino15"), os.path.expanduser("~/.arduino15"),
                 os.path.expanduser("~/Library/Arduino15")]:
        cand = os.path.join(base, "packages", "esp32", "hardware", "esp32")
        if os.path.isdir(cand):
            for ver in sorted(os.listdir(cand), reverse=True):
                p = os.path.join(cand, ver, "tools", "partitions", "boot_app0.bin")
                if os.path.exists(p):
                    boot_app0 = p
                    break
        if boot_app0:
            break
    if not boot_app0:
        sys.exit("ESP32 core not found (boot_app0.bin) - install esp32 core 3.3.12 in Arduino IDE")
    for target in ("master", "node"):
        sketch = os.path.join(HERE, f"climorph_{target}")
        out = os.path.join(HERE, "build", target)
        print(f"== compiling {target}", flush=True)
        subprocess.run([cli, "compile", "--fqbn", FQBN, "--output-dir", out, sketch], check=True)
        dst = os.path.join(BIN, target)
        os.makedirs(dst, exist_ok=True)
        shutil.copy(os.path.join(out, f"climorph_{target}.ino.bootloader.bin"), os.path.join(dst, "bootloader.bin"))
        shutil.copy(os.path.join(out, f"climorph_{target}.ino.partitions.bin"), os.path.join(dst, "partitions.bin"))
        shutil.copy(os.path.join(out, f"climorph_{target}.ino.bin"), os.path.join(dst, "app.bin"))
        shutil.copy(boot_app0, os.path.join(dst, "boot_app0.bin"))
        with open(os.path.join(sketch, f"climorph_{target}.ino"), encoding="utf-8") as f:
            m = re.search(r'#define\s+FW_VERSION\s+"([^"]+)"', f.read())
        ver = m.group(1) if m else "(no FW_VERSION in sketch)"
        git = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        with open(os.path.join(dst, "VERSION.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(f"{target} fw {ver}, built from commit {git or '?'} (+ any uncommitted changes), core esp32 3.3.12\n")
        if target == "node":     # the Pi serves this one for over-the-air node updates
            shutil.copy(os.path.join(dst, "app.bin"), os.path.join(ROOT, "pi", "fw", "climorph_node.bin"))
    print("\nOK. Now: git add -A && git commit -m \"rebuild firmware\" && git push")
    print("and, to give the Pi the new node OTA file: python pi/deploy.py --host <PI_IP>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["master", "node", "build"])
    ap.add_argument("id", nargs="?", type=int, help="node number 1..60 (node only)")
    ap.add_argument("--port")
    ap.add_argument("--keep-id", action="store_true", help="node: flash only, don't set the id")
    ap.add_argument("--cli", default=CLI_DEFAULT, help="path to arduino-cli (build only)")
    a = ap.parse_args()

    if a.what == "build":
        return build(a.cli)
    if a.what == "node" and not a.keep_id and not (a.id and 1 <= a.id <= 60):
        sys.exit("give the node number 1..60, e.g.  python firmware/flash.py node 7   (or --keep-id)")
    port = a.port or find_port()
    flash(a.what, port)
    if a.what == "master":
        print("Plug the master back into the Pi's USB, then on the Pi: sudo systemctl restart climorph")
    elif a.keep_id:
        print("Node keeps its old id and calibration.")
    else:
        # set id + wall-wide defaults and add the CALIBRATION.md row (shared with pi/flashnode.py)
        sys.exit(subprocess.run([sys.executable, os.path.join(ROOT, "pi", "flashnode.py"), str(a.id),
                                 "--port", port, "--no-flash"]).returncode)


if __name__ == "__main__":
    main()

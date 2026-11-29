"""Serial link Pi -> master ESP32 (frames described in climorph_master.ino)."""
import math
import re
import struct
import threading
import time

try:
    import serial          # pyserial
except ImportError:        # still lets the UI run without hardware
    serial = None

T_POSE, T_CMD, T_PING = 0x01, 0x02, 0x03


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def frame(ftype, payload):
    body = bytes([ftype, len(payload)]) + payload
    return b"\xA5\x5A" + body + bytes([crc8(body)])


class MasterLink:
    def __init__(self, port, baud=460800):
        self.port, self.baud = port, baud
        self.ser = None
        self.seq = 0
        self.sent = 0
        self.errors = 0
        self.last_reply = ""
        self.lock = threading.Lock()
        self._next_try = 0.0
        self.alive = {}            # node id -> state letter, from the master's pong
        self.alive_at = 0.0
        if port:
            threading.Thread(target=self._reader, daemon=True).start()

    @property
    def ok(self):
        return self.ser is not None

    def _open(self):
        if self.ser or not self.port or serial is None or time.monotonic() < self._next_try:
            return self.ser is not None
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.2, write_timeout=0.2)
            self.last_reply = "port open"
        except Exception as e:  # not plugged in yet: retry every 3 s
            self.last_reply = f"cannot open {self.port}: {e}"
            self._next_try = time.monotonic() + 3
        return self.ser is not None

    def _write(self, data):
        with self.lock:
            if not self._open():
                return False
            try:
                self.ser.write(data)
                self.sent += 1
                return True
            except Exception as e:
                self.errors += 1
                self.last_reply = f"write failed: {e}"
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
                return False

    def _reader(self):
        buf = b""
        while True:
            s = self.ser
            if s is None:
                time.sleep(0.5)
                continue
            try:
                buf += s.read(256)
            except Exception:
                time.sleep(0.5)
                continue
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.decode("utf-8", "replace").strip()
                if line.startswith("#"):
                    self.last_reply = line[1:].strip()
                    m = re.search(r"alive=(\S+)", line)
                    if m:
                        new = {} if m.group(1) == "-" else {
                            int(x[:-1]): x[-1] for x in m.group(1).split(",") if x[:-1].isdigit()}
                        if set(new) != set(self.alive):
                            gone = sorted(set(self.alive) - set(new))
                            came = sorted(set(new) - set(self.alive))
                            print(time.strftime("%H:%M:%S"), "nodes online:", sorted(new) or "none",
                                  (f" +{came}" if came else "") + (f" lost {gone}" if gone else ""), flush=True)
                        self.alive, self.alive_at = new, time.time()
            buf = buf[-512:]

    # ---- frames ----
    def send_poses(self, poses):
        """poses: [(yaw, pitch)] radians in HTML disk order; sent in mechanism-number order."""
        from engine import node_id, NC
        slots = [(0, 0)] * NC
        for i, (yaw, pitch) in enumerate(poses):
            slots[node_id(i) - 1] = (pitch, yaw)
        payload = bytearray([self.seq & 0xFF, 1, NC])
        for pitch, yaw in slots:
            payload += struct.pack("<hh", int(round(math.degrees(pitch) * 10)), int(round(math.degrees(yaw) * 10)))
        self.seq += 1
        return self._write(frame(T_POSE, bytes(payload)))

    def send_cmd(self, node, text, repeats=5, gap=0.08):
        """ESP-NOW broadcast has no retries and shares the air with 30 pose frames/s,
        so a single command can be lost: send it a few times (commands are idempotent)."""
        f = frame(T_CMD, bytes([node & 0xFF]) + text.encode()[:200])
        if repeats <= 1:
            return self._write(f)

        def burst():
            for k in range(repeats):
                self._write(f)
                if k < repeats - 1:
                    time.sleep(gap)
        threading.Thread(target=burst, daemon=True).start()
        return True

    def ping(self):
        return self._write(frame(T_PING, b""))

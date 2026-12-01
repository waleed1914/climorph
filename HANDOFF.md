# CLIMORPH – Project Handoff

**Last updated: 2026-12-02.** Read this file first. **For the expo (access, health check, logs, sync) read `EXPO.md`.** Then read `README.md` (architecture, wiring, protocol) and
`firmware/CALIBRATION.md` (servo calibration values).

---

## 1. What the project is

CLIMORPH is a **kinetic wall** of **60 mechanisms** in a 10 × 6 grid. Each mechanism has a round disk ("circle")
on the front that tilts **up/down** and **left/right**, driven by 2 MG996R servos and its own ESP32.

The wall acts out climate "modes":

| Mode | Motion |
|---|---|
| **sun** (default) | Since 2026-11-27: the **real sun** for Oakville, ON on the chosen date (NOAA equations, wall faces south). **Day** = east → west, i.e. right → left on screen, with the height changing by season. **Night** = a straight line along the bottom (pitch about 0) from the sunset bearing back to the sunrise bearing. Play day / Play year (4 days/s) / Pause; the year is fixed to 2025 and loops. Each position has a small deliberate lag. In summer the target goes past the node limits (yaw up to ±90°, up to −50°), so the engine clamps it to ±52° and the nodes to `limit 40`. |
| **wind** | Gusts from a direction (yaw ±52°, pitch −43..+23) |
| **rain** | Drops hit disks, which tip down (+16..+40) |
| **heat** | Heat shimmer (pitch −51..+10) |
| visitor / compose / ripple / hold | Interaction, custom saved movements, ripple on touch, **hold** = park the whole wall flat |

### System overview

```
 phone / laptop ──WiFi──┐
                        ▼
 Pi touch screen ── Raspberry Pi 4 (pi/climorph.py: engine + web UI on :8080)
                        │ USB serial 460800 (/dev/ttyUSB0)
                        ▼
                   master ESP32 ──ESP-NOW broadcast, 30 Hz──▶ 60 × node ESP32 ──▶ servo A + servo B
```

- The Pi runs the motion engine and sends 60 poses 30 times a second to the **master** ESP32.
- The master broadcasts them over **ESP-NOW** (no router needed) to every **node**.
- Each node picks out its own pose (by its saved `id`), applies its calibration and drives its servos.
- If the master goes silent for 2 s, a node plays the **sun on its own** (`idle sun`) so the wall never just stops.

---

## 2. Files

| Path | What |
|---|---|
| `climorph-circle.html` | The UI (new design from 2026-11-27: wall pane, preferences, live data; the old one is `climorph-circle.old.html`) (3D wall view plus controls). Opened as a plain file on a PC it runs on its own as a **demo / simulation** (no hardware). The Pi serves this same file. `?lite` = 2D view for the Pi screen. |
| `pi/climorph.py` | Wall controller: engine, link to the master, web server and HTTP API on port 8080. |
| `pi/engine.py` | Python port of the HTML motion (sun, wind, rain, heat, visitor, compose). **Keep it in sync with the HTML.** |
| `pi/link.py` | Serial framing to the master (`A5 5A type len payload crc8`). |
| `pi/nodecmd.py` | Sends a test or calibration command to one node (or all) through the running controller. |
| `firmware/flash.py` | Flash master/node from any laptop with only `esptool` (prebuilt bins in `firmware/bin/`); `build` recompiles both and refreshes the bins. |
| `firmware/bin/` | Committed ready-to-flash binaries for master and node (see `VERSION.txt`). |
| `pi/expo_check.py` | Health check from any laptop: controller, master link, nodes online; `--ssh` adds service, logs, temp, disk, repo-vs-Pi file sync. |
| `pi/deploy.py` | Copies the UI and Python files to the Pi and restarts `climorph.service` (`python pi/deploy.py`, asks for the password). Screens reload by themselves when the UI file changes. |
| `pi/setup_pi.sh` | One-time Pi setup (packages, UART, systemd service, kiosk autostart). |
| `pi/run_screen.sh` | Opens the UI full-screen (Chromium kiosk) on the Pi. |
| `pi/fw/climorph_node.bin` | Node firmware build served for OTA updates. |
| `pi/vendor/` | three.js and OrbitControls, served locally so the UI works offline. |
| `firmware/climorph_node/climorph_node.ino` | Node sketch (the same for all 60). Current version `FW_VERSION "2026-11-25a"`. |
| `firmware/climorph_master/climorph_master.ino` | Master ESP32 sketch. |
| `firmware/CALIBRATION.md` | Calibration table and the 2-minute check for each new mechanism. |
| `README.md` | Wiring, flashing, protocol. **Note:** it still says "Pi Zero W" and UART pins; the real setup is a **Pi 4 with the master on USB** (see section 3). |

---

## 3. Hardware and setup facts (current, real)

### Raspberry Pi
- **Raspberry Pi 4, 4 GB**, Pi OS 13 (trixie), labwc desktop, autologin.
- IP, SSH user and password are in **`.env`** (not in git – copy `.env.example`). The IP changes per network.
- Project folder on the Pi: `~/climorph`.
- `climorph.service` (systemd) starts the controller at boot.
  **It was edited on the Pi to `--port /dev/ttyUSB0`** because the master is plugged into the Pi's USB (CP2102).
  Since 2026-12-02 `setup_pi.sh` also uses `/dev/ttyUSB0` (override with `MASTER_PORT=/dev/serial0`).
- Chromium kiosk autostarts with `http://localhost:8080/?lite` (`--password-store=basic` added to stop a keyring prompt).
- Reboot it with `sudo reboot` **in the foreground** over SSH; a backgrounded one dies when SSH closes.
- Useful: `systemctl status climorph`, `journalctl -u climorph -f`, `curl localhost:8080/api/state`
  (`link.alive` lists the nodes online).
- **After a reboot the wall always starts in sun mode.** "Hold" is not saved across a restart.
- On 2026-11-26 the Pi answered ping, but port 8080 did not respond. Check the service on the next session.

### Master ESP32
- MAC 20:9B:A9:89:9D:4C. Serial 460800.
- It was once overwritten by mistake and reflashed from `firmware/climorph_master`.
- The Pi ↔ master link was tested OK (bad=0, fail=0).

### Nodes (mechanisms)
- Servo **A = GPIO 26 = left/right**, servo **B = GPIO 27 = up/down** (with `swap 1`, `mix direct`).
- Pose convention: `pose <pitch> <yaw>`: **up = negative pitch**, **left = negative yaw**.
- Servos on a separate 6 V supply, all grounds joined (see README).

| id | MAC | Status |
|---|---|---|
| 1 | 20:9B:A9:89:A7:B8 (original), also 70:4B:CA:04:31:7C was given `id 1` on 2026-11-25 | #1 fully calibrated (values = firmware defaults) |
| 2 | 20:50:0D:76:CF:C4 | flashed, online, **not calibrated** (uses #1 defaults) |
| 3 | 20:9B:A9:8A:1B:E8 | flashed, online, circle fitted and range-tested (see below) |
| 4 | 20:9B:A9:9D:9D:14 | flashed, online, not calibrated |
| 5 | 20:9B:A9:98:E3:14 | flashed, online, not calibrated |
| 6 | 70:4B:CA:02:E7:EC | flashed, online, not calibrated |
| 7 | B0:3F:D3:58:C4:34 | flashed, online, not calibrated |
| 8 | 4C:C3:82:EE:33:74 | flashed, online, not calibrated |
| 9–60 | – | **not flashed yet** |

> Check the two MACs listed for id 1: only one board should have `id 1`. Run `show` on each to confirm.

Nodes 1–8 run firmware **2026-11-24g**. The newer **2026-11-25a** (fixed sun path for the node's own idle sun) is
built and in `pi/fw/` but **not yet on the nodes**. It only matters when the master is silent.

### Numbering (panel-wise, from 2026-11-27)
Seen from the white side. There are 5 panels (bays) of 2 columns × 6 rows. Panel 1 = ids 1–12 (left) … panel 5 = 49–60 (right).
```
  1  2 | 13 14 | 25 26 | 37 38 | 49 50
  3  4 | 15 16 | 27 28 | 39 40 | 51 52
  5  6 | 17 18 | 29 30 | 41 42 | 53 54
  7  8 | 19 20 | 31 32 | 43 44 | 55 56
  9 10 | 21 22 | 33 34 | 45 46 | 57 58
 11 12 | 23 24 | 35 36 | 47 48 | 59 60
```
Set in `engine.node_id()` / `disk_of()`, in the node firmware's `sunPose()` (fw 2026-11-27f), and in the UI's 2D labels.

### Range limits (decided by the owner, 2026-11-25)
Tested on node 3 with the circle mounted: down 25 OK, up 25 OK (not tested higher), right 40 OK, left 30 OK,
left 40 "too much".
→ **`limit 40` was sent to all nodes (id 0).** `limit` also caps up/down, which was tested only to 25.

---

## 4. Tools on the development machine

- **arduino-cli** (from Arduino IDE): `"C:/Program Files/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"`, ESP32 core **3.3.12**.
  - Build node: `compile --fqbn esp32:esp32:esp32 --output-dir firmware/build/node firmware/climorph_node`,
    then copy `firmware/build/node/climorph_node.ino.bin` → `pi/fw/climorph_node.bin`.
  - Upload: `--fqbn esp32:esp32:esp32:UploadSpeed=115200` (921600 gave checksum errors).
- On the old PC: one ESP32 alone = **COM10**; with two plugged in, master = COM9 and node = COM10. COM3–6 were Bluetooth.
  **On the laptop the COM numbers will be different.** Check Device Manager (CP210x).
- Stop `climorph.py` before flashing: it holds the serial port.
- Node USB console: **115200, Newline**. Open with DTR/RTS off (pulse RTS to reset).
- Python: `pip install pyserial` (plus `paramiko` if you script SSH to the Pi).
- Gotcha: `esp_now_deinit()` crashes if ESP-NOW never started (core 3.x); the firmware guards it with `nowUp`.
- Gotcha: when editing the .ino from a bash heredoc, `"\\n"` gets mangled. Use a Python edit script.

### Run the controller from a laptop (no Pi)
```
cd pi
python climorph.py --port COMx        # master ESP32 on USB
python climorph.py                    # no hardware, UI only
# open http://localhost:8080   (or http://<PI_IP>:8080 when the Pi is running)
```

### Talk to nodes
```
python pi/nodecmd.py 3 pose 20 0          # hold down 20 for 10 s
python pi/nodecmd.py 0 limit 40           # 0 = all nodes
python pi/nodecmd.py hold on|off          # park the wall flat / resume
python pi/nodecmd.py 1 ota                # OTA firmware update, WiFi from .env (try one node first)
python pi/nodecmd.py 3 show               # uses CLIMORPH_PI_HOST from .env
```
Or HTTP: `POST /api/node {"id":3,"cmd":"pose 20 0"}`.
Node commands: `id, show, pose, pitch, yaw, center, sweep, trim, dir, gain, yawgain, mix, swap, axis, limit, rate,
smooth, slack, idle (sun|still), sunspeed, stop, reset, oldcal, reboot, ota`.

### HTTP API (climorph.py)
`GET /api/state`, `GET/POST /api/saved`, `POST /api/settings` (mode, sliders), `/api/ripple`, `/api/compose`,
`/api/hold`, `/api/node`.

---

## 5. Done so far

**Firmware and comms**
- [x] Node and master firmware written. ESP-NOW broadcast at 30 Hz. CRC framing tested PC ↔ master (0 bad frames).
- [x] Node heartbeats: every node sends `alive` every 2 s; the controller prints `nodes online:`.
- [x] Node robustness: loop watchdog, radio restart after 20 s of silence, full reboot after 10 min, plays sun on its own when the master is silent for 2 s.
- [x] OTA update over WiFi implemented (`ota` command; the controller serves `pi/fw/climorph_node.bin`). **Not yet field-tested.**
- [x] Per-node settings saved on the board: trim, dir, gain, yawgain, slack, limit, swap, mix, idle, sunspeed.

**Motion**
- [x] Sun, wind, rain, heat, visitor, compose, ripple, hold in both the HTML and `engine.py`.
- [x] Controller sun speed defaults to 5× (`--sun-speed`); 1× was too slow.
- [x] Sun path approved by the owner: arc over the top by day, straight line right → left along the bottom by night. No fast snap at sunrise or sunset.
- [x] Static range checked on node 1 (down 20/30/40, down 30 + left/right 40 OK).

**Pi**
- [x] Pi 4 set up: service, kiosk, master on USB, link OK.
- [x] Removed claude.ai links from the HTML (the kiosk was opening a sign-in page).

**Mechanisms**
- [x] #1 calibrated and mounted on the frame.
- [x] 1–8 flashed with ids and seen online.
- [x] Front circles bought; circle fitted on mechanism 3; `limit 40` set for all.

---

## 6. Remaining, in order

1. **Pi health check.** Port 8080 did not answer on 2026-11-26. SSH in and run `systemctl status climorph` / `journalctl -u climorph`.
2. **Fit circles on all mechanisms**, then run **wind mode** and watch which node goes "out of range".
   The owner reported that non-sun modes overshoot. Possible causes: nodes 2–8 are uncalibrated, wind moves fast, or neighbouring disks collide.
3. Test **up beyond 25 and down beyond 25** with the circles on. `limit 40` may be too much for up/down. If so, add a separate pitch limit in the firmware.
4. **Calibrate nodes 2–8** (`firmware/CALIBRATION.md` quick check) and add a row for each to the table.
5. **Flash and calibrate nodes 9–60** (`id n`, 2-minute check, table row each).
6. Put firmware **2026-11-25a** on all nodes: **OTA test** on one node first (needs the 2.4 GHz WiFi), then `0 ota`.
7. ~~Update `setup_pi.sh` to `--port /dev/ttyUSB0`~~ (done 2026-12-02). Fix the README (Pi 4, master on USB).
8. Optional: save "hold" across a restart. A **SYNC** test mode (all disks identical, no per-position lag) was offered and is undecided.
9. Final: full 60-node run of every mode, check power supply and heat, and a long soak test.

---

## 7. Moving to the laptop

1. Copy the whole `climorph` folder, keeping `firmware/build` if you want the builds.
2. Install Arduino IDE and the ESP32 core **3.3.12**, Python 3 and `pip install pyserial`.
3. Install the CP210x USB driver if Windows doesn't see the ESP32s.
4. Laptop on the same WiFi as the Pi → open `http://<PI_IP>:8080`.
5. To show the wall without hardware: open `climorph-circle.html` in a browser (it runs its own simulation).

## 8. Working style with the owner

Hands-on bench testing with short commands ("MOVE AGAIN", "MORE LEFT", "STOP", "GOOD"). Act on the hardware right
away and report briefly what changed. **"Stop" means stop the movement immediately.** On the bench, a mechanism lying
flat can make up/down look like left/right. Confirm by motor pin (D26 = left/right, D27 = up/down).

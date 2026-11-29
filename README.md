# CLIMORPH wall

60 mechanisms, each an ESP32 driving 2 MG996R servos. A Raspberry Pi Zero W runs
the same motion as `climorph-circle.html` and sends it to a master ESP32, which
broadcasts it to every mechanism over ESP-NOW (no WiFi router needed).

```
 phone / laptop ──WiFi──┐
                        ▼
 Pi touch screen ── Pi Zero W (climorph.py: engine + web UI)
                        │ UART 460800
                        ▼
                   master ESP32 ──ESP-NOW broadcast, 30 Hz──▶ 60 × node ESP32 ──▶ servo A + servo B
```

## Folder

| Path | What |
|---|---|
| `climorph-circle.html` | The UI. Edit this file; the Pi serves it as-is. Opened as a plain file it still runs on its own. |
| `firmware/climorph_node/` | Same sketch for all 60 mechanisms. |
| `firmware/climorph_master/` | Master ESP32 next to the Pi. |
| `pi/climorph.py` | Wall controller: motion engine, link to the master, web server on port 8080. |
| `pi/engine.py` | Python port of the HTML's motion (sun, wind, rain, heat, visitor, compose). |
| `pi/nodecmd.py` | Calibrate / test a single mechanism. |
| `pi/setup_pi.sh`, `pi/run_screen.sh` | One-time Pi setup and the touch-screen launcher. |

## Mechanism numbers

Numbered **panel-wise** (5 panels of 2 columns × 6 rows), seen from the **white** side.
Panel 1 = ids 1–12 (left) … panel 5 = 49–60 (right); inside a panel: left, right, row by row from the top.

```
  1  2 | 13 14 | 25 26 | 37 38 | 49 50
  3  4 | 15 16 | 27 28 | 39 40 | 51 52
  5  6 | 17 18 | 29 30 | 41 42 | 53 54
  7  8 | 19 20 | 31 32 | 43 44 | 55 56
  9 10 | 21 22 | 33 34 | 45 46 | 57 58
 11 12 | 23 24 | 35 36 | 47 48 | 59 60
```
The lite screen view shows these numbers on every disk.

## Wiring

**Node (each mechanism)**
- Servo A signal → GPIO 26, Servo B signal → GPIO 27
- Servos powered from a separate **6 V** supply (not the ESP32). MG996R can pull ~2.5 A each at stall,
  so allow ~5 A per mechanism at peak; put a 1000 µF capacitor across the servo supply on each node.
- ESP32 powered from 5 V (buck from the same supply is fine). **All grounds joined.**

**Master ↔ Pi (UART)**
| Pi Zero W | Master ESP32 |
|---|---|
| pin 8 (GPIO14, TX) | GPIO 16 (RX2) |
| pin 10 (GPIO15, RX) | GPIO 17 (TX2) |
| pin 6 (GND) | GND |

Both are 3.3 V, so wire directly. Power the master from the Pi's 5 V (pin 2) or USB.

## Flashing

Arduino IDE, board **ESP32 Dev Module**.
1. Flash `climorph_master` to the master.
2. Flash `climorph_node` to each mechanism. Then open Serial Monitor (115200, Newline) and type
   `id 1` (2, 3 …). The number is saved on the board. LED: solid = no id yet, blinking = receiving.

## Step 1 — move mechanism #1 (from the PC, before the Pi is ready)

1. Master ESP32 on USB to the PC, mechanism 1 powered.
2. `cd pi` then `pip install pyserial` then `python climorph.py --port COM5` (your master's COM port).
3. Open http://localhost:8080 — the full 3D UI. The badge top-right shows **WALL LINKED**.
   Change modes and sliders; mechanism 1 follows its disk (top-left).
4. Test and calibrate:
   ```
   python nodecmd.py 1 center        # both servos centred 10 s -> fit the horns/rods here
   python nodecmd.py 1 sweep         # 8 s tilt, then 8 s twist
   python nodecmd.py 1 trim a 3      # fine-tune centre of servo A (deg)
   python nodecmd.py 1 dir b -1      # flip a servo if it moves the wrong way
   python nodecmd.py 1 gain 1.4      # servo degrees per disk degree (linkage ratio)
   python nodecmd.py 1 mix direct    # A = tilt, B = twist  (default "diff": together = tilt, opposite = twist)
   ```
   Settings are saved on the node. `show` prints them on the node's USB serial.

## Step 2 — on the Pi

1. Copy this whole `climorph` folder to `/home/pi/climorph`.
2. `sh /home/pi/climorph/pi/setup_pi.sh`, then `sudo reboot`.
3. The controller starts at boot (`systemctl status climorph`). The touch screen opens
   `http://localhost:8080/?lite` (2D view, no 3D — the Pi Zero is too slow for WebGL).
   Phones / laptops on the same WiFi: `http://<pi-ip>:8080/` for the full 3D view.

## Protocol (if you change anything)

- Pi → master frame: `A5 5A type len payload crc8` (poly 0x07).
  - `0x01 POSE`: `seq, first_id=1, n=60`, then 60 × (`int16 pitch`, `int16 yaw`) in 0.1°, little-endian, in mechanism-number order.
  - `0x02 CMD`: `node_id (0 = all)` + ASCII command (same commands as the node's serial console).
  - `0x03 PING`: master replies `# pong …`.
- Master → nodes (ESP-NOW broadcast, channel 1): `'C' 'M' 1 type payload`.
- If a node hears nothing for 2 s it eases back to neutral.

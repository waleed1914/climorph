# Mechanism calibration

**Final run, from 2026-11-27:** all 60 boards are reflashed with fw 2026-11-27a, numbered 1 to 60 again (`python pi/flashnode.py <id>`).
Angle limits are the same for the whole wall and for every mode: **24° left/right, 25° up/down**, a soft limit on the Pi plus a hard clamp on each node.
To change them later for every board at once, without reflashing: `python pi/nodecmd.py --host 192.168.1.31:8080 limits <lr> <ud>`.
The Pi saves them and resends them every 30 s. A board saves them only when they change. Each board also has a servo-travel guard (`limit`, default 50).

The node firmware's defaults are mechanism #1's calibration, so a freshly flashed board starts here.
Each board saves its own values; check one with `show` (USB serial, 115200, Newline) or
`python pi/nodecmd.py <id> show`.

| # | Date | fw | trimA | trimB | dirA | dirB | gain | yawgain | mix | swap | limits lr/ud (deg) | slackA | slackB | sunspeed | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (old 1) | 2026-11-24 | 2026-11-24g | -3 | -4 | -1 | -1 | 1.0 | 1.69 | direct | 1 | servo 55 | 0 | 4 | 5 | Prototype whose values became the defaults. MAC 20:9B:A9:89:A7:B8. Reflashed 2026-11-28 as #36 (see row 36). |
| 1 | 2026-11-27 | 2026-11-27a | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0 (set by radio) | 5.00 | First board of the final 60-board run. Jerk on the mechanism -> slack b 4 -> 0. MAC 70:4B:CA:03:A3:60 |
| 2 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | old board (was id 1, fw 25a), reflashed; not checked on a mechanism yet. MAC 20:9B:A9:98:19:C8 |
| 3 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:ED:0C:48 |
| 4 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EE:33:88 |
| 5 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:8A:13:30 |
| 6 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:C4:38 |
| 7 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:04:00:C4 |
| 8 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:3D:FC |
| 9 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:74:D4 |
| 10 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:CC:8C |
| 11 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:ED:13:58 |
| 12 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:8B:B4:E4 |
| 13 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:03:F5:E8 |
| 14 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 48:9D:31:2F:91:18 |
| 15 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:9D:BE:74 |
| 16 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:ED:2A:04 |
| 17 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:D7:10 |
| 18 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:9D:85:AC |
| 19 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | needs BOOT held to flash (no auto-reset); flashed by hand. MAC B0:3F:D3:6F:44:9C |
| 20 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:97:A9:F0 |
| 21 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:9D:BB:F8 |
| 22 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:98:1A:F8 |
| 23 | 2026-11-27 | 2026-11-27f | 0.0 | 0.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | arms refitted at raw 90 (trim 0, 2026-11-28), back in sync. MAC 20:9B:A9:99:87:A8 |
| 24 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:97:B3:18 |
| 25 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:97:BE:C0 |
| 26 | 2026-11-27 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:02:E7:EC |
| 27 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:04:31:7C |
| 28 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC B0:3F:D3:58:C4:34 |
| 29 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:04:BD:1C |
| 30 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:68:AC |
| 31 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:8A:1B:E8 |
| 32 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:89:6D:6C |
| 33 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:02:A5:3C |
| 34 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:98:0F:E4 |
| 35 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:B2:70 |
| 36 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:89:A7:B8 |
| 37 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:50:0D:79:AC:30 |
| 38 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:B2:08 |
| 39 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:97:B7:B4 |
| 40 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EE:33:74 |
| 41 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:02:CC:C0 |
| 42 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 4C:C3:82:EC:B1:64 |
| 43 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 48:9D:31:2F:B3:1C |
| 44 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:3B:9C |
| 45 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:98:DD:F8 |
| 46 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC B0:3F:D3:6F:51:88 |
| 47 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:04:2D:6C |
| 48 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:97:A3:50 |
| 49 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:50:0D:76:CF:C4 |
| 50 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:02:A3:E0 |
| 51 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:98:E3:14 |
| 52 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:03:B6:40 |
| 53 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:1D:9C |
| 54 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 70:4B:CA:03:C5:D8 |
| 56 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:41:8C |
| 57 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:74:A4 |
| 58 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:99:7F:C8 |
| 60 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 20:9B:A9:9D:9D:14 |
| 55 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC 8C:8C:29:EE:8C:E4 |
| 59 | 2026-11-28 | 2026-11-27f | -3.0 | -4.0 | -1 | -1 | 1.00 | 1.69 | direct | 1 | 24/25 | 0.0 | 0.0 | 7.00 | flashed by flashnode.py, not checked yet. MAC B0:3F:D3:6F:A2:94 |

## Servo roles (with swap = 1, mix = direct)

- **Servo A, GPIO 26**: left / right. Right = servo angle goes down.
- **Servo B, GPIO 27**: up / down. Up = pose with negative pitch.

## Quick check for a new mechanism

1. Flash `climorph_node`, then type `id <n>` on USB serial.
2. Check it shows up: the controller prints `nodes online: [...]` and `/api/state` -> link.alive.
3. `pose 0 0`: flat? If not, adjust `trim a` (left/right) or `trim b` (up/down).
4. `pose -20 0` up, `pose 20 0` down, `pose 0 -20` left, `pose 0 20` right.
   Reach too small or too large: `gain` (both axes) or `yawgain` (left/right only).
5. Plate stops short when coming back to centre from one side: linkage play, set `slack a|b <deg>`
   (positive = the play shows when the servo angle goes down, negative = when it goes up).
6. Add the board's row to the table above.

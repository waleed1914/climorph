# CLIMORPH – Expo runbook (check everything from any laptop)

**Last updated: 2026-12-02.** For full project history and node details read `HANDOFF.md`.

---

## 1. Access details → `.env` (never committed)

All passwords, the Pi's IP and the SSH user live in a **`.env`** file in the repo folder. It is in `.gitignore`,
so it never goes to GitHub. On each laptop:

```
copy .env.example .env        (Windows)   |   cp .env.example .env   (Mac/Linux)
```
then fill in `.env`:

| Key | What |
|---|---|
| `CLIMORPH_PI_HOST` | Pi IP on the current network – **changes at the expo** |
| `CLIMORPH_PI_USER` / `CLIMORPH_PI_PW` | Pi SSH login |
| `CLIMORPH_WIFI_SSID` / `CLIMORPH_WIFI_PASS` | 2.4 GHz WiFi for node OTA updates |
| `EXPO_WIFI_*`, `HOTSPOT_*`, `PI_TAILSCALE_IP` | Notes for you (not used by the tools) |

All `pi/*.py` tools read `.env` automatically, so `--host` / passwords are not needed on the command line.

**Find the Pi's new IP:** on the Pi touch screen open a terminal and run `hostname -I`, or check the router's
client list, or try `ping climorph.local` / `ping raspberrypi.local` from the laptop.

> The node firmware OTA (`nodecmd.py <id> ota`) also needs a **2.4 GHz** WiFi. Many expo networks are 5 GHz-only or
> have a login page – bring a phone hotspot set to 2.4 GHz as a backup.

---

## 2. One-time setup on a new laptop

```
git clone https://github.com/waleed1914/climorph.git
cd climorph
pip install pyserial paramiko esptool
```
Then create `.env` (section 1).

Optional, only for flashing ESP32s: Arduino IDE + ESP32 core **3.3.12** + CP210x USB driver (see `HANDOFF.md` §4).

---

## 3. Health check (one command)

Laptop on the **same WiFi as the Pi**:

```
python pi/expo_check.py              # quick: controller, master link, nodes online, mode
python pi/expo_check.py --ssh        # full: + service, logs, CPU temp, disk, USB, file sync
python pi/expo_check.py --watch 10   # keep watching every 10 s
```
(Pi address and login come from `.env`; `--host <PI_IP>` overrides it.)

What the output means:

| Line | Good | If not |
|---|---|---|
| controller answering | `[ OK ]` | Pi off, wrong IP, laptop on another WiFi, or service down → run with `--ssh` |
| master ESP32 link | `ok`, frames sent rising | Master USB cable unplugged / wrong port → `sudo systemctl restart climorph` |
| nodes online | `60/60` | The list of offline ids shows which mechanism to check (power, 6 V supply, reboot it) |
| climorph.service | `active` | `sudo systemctl restart climorph`, then read the logs |
| CPU temp / throttled | < 75 °C, `throttled=0x0` | Pi overheating or weak power supply – ventilate / use the official PSU |
| master USB serial | `/dev/ttyUSB0` | Master not plugged in |
| Pi files match repo | `[ OK ]` | See section 5 |

The main UI page only opens on the **Pi's own screen** (by design). Other laptops get a "not allowed" page – use
`expo_check.py` or `/api/state` instead. To let a laptop show the UI too, start the controller with `--any-screen`.

---

## 4. Logs

From the laptop (`ssh <PI_USER>@<PI_IP>`, values from `.env`), or a terminal on the Pi screen:

```
journalctl -u climorph -f                     # live log (Ctrl+C to stop)
journalctl -u climorph -n 200 --no-pager      # last 200 lines
journalctl -u climorph --since "1 hour ago"
journalctl -u climorph -b                     # since the last boot
systemctl status climorph                     # running? since when?
curl localhost:8080/api/state                 # raw state (link.alive = nodes online)
```
Look for: `nodes online: [...]  +[x]` / `lost [x]` (node came / went), `cannot open /dev/ttyUSB0` (master missing),
`write failed`, `Traceback` (controller crashed – systemd restarts it after 2 s).

Single node detail: `python pi/nodecmd.py <id> show` (firmware version, calibration, limits).

---

## 5. Keeping everything in sync

**Rule: the GitHub repo is the master copy.** Never edit files only on the Pi.

```
git pull                                   # 1. laptop gets the latest
python pi/expo_check.py --ssh                 # 2. "Pi files match this laptop's repo"?
python pi/deploy.py                        # 3. if not: copy repo files to the Pi + restart
```
After changing anything:
```
git add -A
git commit -m "what changed"
git push
```
Other sync points to watch:
- `pi/engine.py` ↔ motion code in `climorph-circle.html` – edit both together.
- `firmware/climorph_node` → rebuild → copy the `.bin` to `pi/fw/climorph_node.bin` → deploy → `ota`.
- Node firmware version on each node (`show`) ↔ `FW_VERSION` in `firmware/climorph_node/climorph_node.ino`.
- Calibration done on the bench → add the row to `firmware/CALIBRATION.md` and push.

---

## 6. Expo-day checklist

**Setup day**
- [ ] Pi on the expo WiFi (or hotspot); IP written in section 1 and pushed
- [ ] `expo_check.py --ssh` all `[ OK ]`, **60/60 nodes**
- [ ] Every mode shown once on the screen: sun, wind, rain, heat, visitor, ripple, hold
- [ ] Servo 6 V supply and Pi PSU checked; nothing hot after 30 min
- [ ] Soak test: leave it running ≥ 1 h, re-check (no lost nodes, temp OK)

**Each morning**
- [ ] Power on → wait 1 min → `expo_check.py` → all nodes online
- [ ] Glance at `journalctl -u climorph --since today` for errors

**Each evening**
- [ ] Hold (parks the wall flat) → power off servos → `sudo poweroff` on the Pi (in the foreground)

**If something goes wrong**
- One disk stuck/twitching → `nodecmd.py <id> show`, then `<id> reboot`; still bad → unplug that node (wall keeps running)
- Whole wall frozen → `sudo systemctl restart climorph`; still frozen → replug master USB → `sudo reboot`
- After a reboot the wall always starts in **sun** mode (hold is not saved)
- **"Stop" = Hold button on screen, or `python pi/nodecmd.py hold on`**

---

## 7. Something failed – reflash from the laptop

Everything needed is in the repo; no Arduino IDE required. One-time: `pip install esptool pyserial`.
Install the **CP210x USB driver** if Windows shows no COM port. Plug in **one** ESP32 at a time.

| What failed | Do this |
|---|---|
| **Node (slave)** – replacing a board | `python firmware/flash.py node <id>` → flashes, sets the id, adds a row to `firmware/CALIBRATION.md` (push it) |
| **Node** – same board, just bad firmware | `python firmware/flash.py node <id> --keep-id` → keeps its saved id + calibration |
| **All nodes** – firmware update without unplugging | Pi on a **2.4 GHz** WiFi: `python pi/nodecmd.py 1 ota` (test one), then `python pi/nodecmd.py 0 ota` – WiFi from `.env` |
| **Master** | Unplug from the Pi → laptop → `python firmware/flash.py master` → back to the Pi → `sudo systemctl restart climorph` |
| **UI / Pi software** | `git pull` then `python pi/deploy.py` (copies `climorph-circle.html` + Python, restarts) |
| **Pi SD card dead** | New SD with Pi OS → `git clone` the repo to `~/climorph` → `bash pi/setup_pi.sh` → reboot |

If flashing says *Connecting...* and fails: hold the **BOOT** button on the ESP32 until it starts writing, or try another USB cable (charge-only cables don't work).

Committed binaries: `firmware/bin/master/` and `firmware/bin/node/` (`VERSION.txt` says which firmware and commit).
The live UI file is **`climorph-circle.html`** (the other `.html` files are older designs / references).

**After changing firmware source:** `python firmware/flash.py build` (needs Arduino IDE + ESP32 core 3.3.12)
→ updates `firmware/bin/` and `pi/fw/climorph_node.bin` → commit + push → `pi/deploy.py`.

---

## 8. Optional: check it over the internet (not on the expo WiFi)

The steps above need the laptop on the same network as the Pi. To check from anywhere, install **Tailscale**
(free) on the Pi and the laptop, logged into the same account:

```
# on the Pi (needs internet once)
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale ip -4          # put this IP in .env (PI_TAILSCALE_IP)
```
Then from any laptop with Tailscale: `python pi/expo_check.py --host <tailscale-ip> --ssh`.
Works through expo WiFi and phone hotspots without router settings. Do this **before** the expo while you have the Pi on hand.

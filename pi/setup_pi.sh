#!/bin/sh
# One-time setup of the CLIMORPH Pi Zero W (Raspberry Pi OS with desktop).
# Copy the whole climorph folder to ~/climorph, then:   sh ~/climorph/pi/setup_pi.sh
# Reboot afterwards. Works for any username (uses the account that runs it).
set -e
USER_NAME=$(whoami)
DIR=$(cd "$(dirname "$0")/.." && pwd)     # the climorph folder

echo "== packages"
sudo apt-get update
sudo apt-get install -y python3-serial chromium

echo "== UART for the master ESP32 (GPIO14/15, pins 8/10); Bluetooth off so the good UART is free"
CFG=/boot/firmware/config.txt; [ -f "$CFG" ] || CFG=/boot/config.txt
CMD=/boot/firmware/cmdline.txt; [ -f "$CMD" ] || CMD=/boot/cmdline.txt
sudo cp -n "$CFG" "$CFG.bak-climorph" || true
sudo cp -n "$CMD" "$CMD.bak-climorph" || true
grep -q '^enable_uart=1' "$CFG" || echo 'enable_uart=1' | sudo tee -a "$CFG" >/dev/null
grep -q '^dtoverlay=disable-bt' "$CFG" || echo 'dtoverlay=disable-bt' | sudo tee -a "$CFG" >/dev/null
sudo sed -i 's/console=serial0,[0-9]* *//; s/console=ttyAMA0,[0-9]* *//' "$CMD"
sudo systemctl disable --now hciuart 2>/dev/null || true
sudo systemctl disable --now serial-getty@ttyAMA0.service serial-getty@serial0.service 2>/dev/null || true
sudo usermod -aG dialout "$USER_NAME"

echo "== wall controller service (starts at boot, restarts if it crashes)"
sudo tee /etc/systemd/system/climorph.service >/dev/null <<EOF
[Unit]
Description=CLIMORPH wall controller
After=network.target

[Service]
User=$USER_NAME
WorkingDirectory=$DIR/pi
ExecStart=/usr/bin/python3 $DIR/pi/climorph.py --port ${MASTER_PORT:-/dev/ttyUSB0}
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable climorph.service

echo "== touch screen shows the UI after login"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/climorph-screen.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CLIMORPH screen
Exec=sh $DIR/pi/run_screen.sh
EOF
chmod +x "$DIR/pi/run_screen.sh"

echo "Done. Reboot now:  sudo reboot"

#!/bin/sh
# Opens the CLIMORPH UI full-screen on the Pi's touch screen (2D "lite" view).
# Uses whichever browser this Pi has. The wall itself is driven by climorph.service,
# so the disks keep moving even if this browser is closed or slow.
URL="http://localhost:8080/?lite"
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0

# wait for the controller to answer
i=0; while [ $i -lt 60 ]; do
  python3 -c "import urllib.request;urllib.request.urlopen('http://localhost:8080/api/state',timeout=2)" 2>/dev/null && break
  sleep 1; i=$((i+1))
done

# Chromium needs NEON; the Pi Zero W (ARMv6) has none and Chromium only shows an error there.
B=""
if grep -qiw -e neon -e asimd /proc/cpuinfo; then
  if command -v chromium >/dev/null; then B=chromium
  elif command -v chromium-browser >/dev/null; then B=chromium-browser
  fi
fi
FF=""
for f in firefox-esr firefox; do command -v $f >/dev/null && { FF=$f; break; }; done

if [ -n "$B" ]; then
  exec $B --kiosk --password-store=basic --noerrdialogs --disable-infobars --no-first-run --disable-features=Translate \
       --disable-pinch --overscroll-history-navigation=0 --check-for-update-interval=31536000 "$URL"
elif command -v surf >/dev/null; then
  # WebKit; runs on the Pi Zero W (ARMv6) where Chromium and Firefox ESR don't
  exec surf -F "$URL"
elif [ -n "$FF" ] && "$FF" --version >/dev/null 2>&1; then
  # own profile: no first-run pages, no "restore session" bar after a power cut
  P="$HOME/.climorph-firefox"
  mkdir -p "$P"
  cat > "$P/user.js" <<'EOF'
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("startup.homepage_welcome_url", "");
user_pref("startup.homepage_welcome_url.additional", "");
user_pref("browser.aboutwelcome.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("app.update.enabled", false);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.gesture.swipe.left", "");
user_pref("browser.gesture.swipe.right", "");
user_pref("apz.overscroll.enabled", false);
EOF
  rm -f "$P/lock" "$P/.parentlock"
  export MOZ_ENABLE_WAYLAND=1
  exec $FF --kiosk --profile "$P" --no-remote "$URL"
elif command -v epiphany-browser >/dev/null; then
  exec epiphany-browser --application-mode "$URL"
else
  echo "No browser found on this Pi - install one, or open $URL from a phone/laptop." >&2
fi

// CLIMORPH node — one per mechanism (ESP32 WROOM, 2x MG996R).
//
// Same firmware on all 60 boards. After flashing, give each board its number
// once over USB (Serial Monitor, 115200, "Newline"):   id 1
// The number, trims and directions are saved in flash and survive power cuts.
//
// Numbering is PANEL-WISE (5 panels of 2 columns x 6 rows), seen from the WHITE side:
//     1  2 | 13 14 | 25 26 | 37 38 | 49 50
//     3  4 | 15 16 | 27 28 | 39 40 | 51 52
//     5  6 | 17 18 | 29 30 | 41 42 | 53 54
//     7  8 | 19 20 | 31 32 | 43 44 | 55 56
//     9 10 | 21 22 | 33 34 | 45 46 | 57 58
//    11 12 | 23 24 | 35 36 | 47 48 | 59 60
//   panel 1 = ids 1-12 (left) ... panel 5 = 49-60 (right); inside a panel left/right, row by row from the top.
//
// The master ESP32 broadcasts one ESP-NOW packet ~25x a second holding the
// tilt (pitch) and turn (yaw) of every disk. This board picks out its own
// slot and drives its two servos (rod A, rod B).
//
// Servo mix (changeable with "mix"):
//   diff   : A = pitch + yaw,  B = pitch - yaw   (both rods together = tilt, opposite = twist)
//   direct : A = pitch,        B = yaw
//
// Console commands (USB serial, or sent from the Pi through the master):
//   show                     print settings
//   rx                       radio check: poses/s received and longest gap since the last rx
//   id <1..60>               set this board's number
//   trim a|b <deg>           centre offset of a servo
//   dir a|b 1|-1             flip a servo's direction
//   gain <x>                 servo degrees per disk degree (linkage ratio), default 1.0
//   yawgain <x>              extra gain on left/right only (up/down untouched), default 1.69
//   mix diff|direct
//   axis pitch|yaw 1|-1      flip up/down or left/right only
//   swap 0|1                 1 = servo A does left/right, B up/down
//   limits <lr> <ud>         FINAL disk angle limits (deg), symmetric, for EVERY pose source
//                            (master, own sun, test pose, sweep). Default 24 left/right, 25 up/down
//   limit <deg>              servo-travel guard from centre (after gains), default 50
//   rate <deg/s>             max servo speed, default 240
//   pose <pitch> <yaw>       hold a test pose (degrees) for 10 s
//   smooth <s>               glide time constant, default 0.15 (not saved)
//   sweep                    slow test: tilt then twist
//   center                   hold both servos at centre for 10 s (for fitting horns)
//   reset                    factory settings (keeps id)
//   idle sun|still           what to do with no master: sun movement (default) or stay flat
//   sunspeed <x>             speed of the on-its-own sun, 1 = same as the Pi (0.2..20), default 5
//   oldcal                   print the calibration left by the old CLIMORPH_Test sketch
//   slack a|b <deg>          take up loose play in a linkage. Positive: the play shows when the
//                            servo angle goes DOWN (e.g. servo A turning right), negative: when
//                            it goes UP. The servo then travels that much extra whenever it
//                            moves that way, so the plate (and centre) lands where it should.
//   ota <url> <ssid> <pass>  update this firmware over WiFi (see below), no USB needed
//   reboot                   restart the board
//
// On its own: when the master has been silent for 2 s the node plays the SUN movement by
// itself (same maths as the Pi's engine, using its id to know where it sits on the wall).
// As soon as the master sends poses again it follows the master.
//
// Self-recovery (so the board never needs a USB cable again):
//   - master silent 20 s   -> radio restarted (servos keep moving), repeated every 20 s
//   - master silent 10 min -> full reboot (sun carries on where it was), repeats every 10 min
//   - code stuck > 5 s     -> watchdog reboot
//   - brown-out from servo current -> chip resets and comes back on its own
//
// Over-the-air update: the Pi serves the new firmware at http://<pi>:8080/fw/climorph_node.bin.
//   python nodecmd.py 1 ota <wifi-name> <wifi-password>     (one node; test this first)
//   python nodecmd.py 0 ota <wifi-name> <wifi-password>     (all nodes, staggered by id)
// The node joins that WiFi, downloads, checks the image, flashes and reboots. If anything
// fails it reboots into the old firmware, so a failed update never bricks a node.
// Do NOT update over the air to a firmware that lacks this "ota" command.

#define FW_VERSION "2026-11-27f"

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <Preferences.h>
#include <HTTPUpdate.h>

// ---------------- hardware ----------------
const int PIN_A = 26;          // servo for rod A
const int PIN_B = 27;          // servo for rod B
const int PIN_LED = 2;         // on-board LED, blinks when packets arrive
const int SERVO_MIN_US = 500;  // MG996R: ~500..2500 us over ~180 deg
const int SERVO_MAX_US = 2500;
const float US_PER_DEG = (SERVO_MAX_US - SERVO_MIN_US) / 180.0f;
const int WIFI_CH = 1;         // must match the master

// ---------------- protocol (keep in sync with master + Pi) ----------------
const uint8_t MAGIC0 = 'C', MAGIC1 = 'M', PROTO_VER = 1;
const uint8_t T_POSE = 0x01;   // payload: seq, first_id, n, n x (int16 pitch, int16 yaw) in 0.1 deg
const uint8_t T_CMD  = 0x02;   // payload: id (0 = all), ascii command
const uint8_t T_STAT = 0x10;   // node -> master heartbeat: id, state (m = following master, s = own sun, i = still, t = test)
uint8_t BCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

// ---------------- settings (saved) ----------------
Preferences prefs;
// Defaults = calibration of mechanism #1 (2026-11-24). A new board (or "reset") starts here;
// fine-tune each mechanism afterwards with trim/slack and it is saved on that board.
struct Cfg {
  int id = 0;                  // 0 = not set yet
  float trimA = -3, trimB = -4; // centre offsets (deg)
  int dirA = -1, dirB = -1;
  float gain = 1.0f;            // servo degrees per disk degree (up/down)
  bool mixDiff = false;         // direct: one servo per axis
  float limit = 50;             // servo guard (deg from centre), saved as "limitS"
  float limLR = 24, limUD = 25; // FINAL disk limits (deg), the same for every movement
  float rate = 240;
  int sgnP = 1, sgnY = 1;       // flip up/down or left/right on their own
  bool swapAB = true;           // servo A (D26) does left/right, B (D27) does up/down
  bool idleSun = true;          // no master -> play the sun movement on our own
  float sunSpeed = 7.0f;        // on-its-own sun speed multiplier (same as the Pi default)
  float slackA = 0, slackB = 0; // linkage play compensation (deg), see "slack". 0 = off (was 4 for the old
                                // prototype; on a tight linkage 4 showed as a jerk at every up/down reversal)
  float yawGain = 1.69f;        // extra gain on left/right only (left/right total = 1.69)
} cfg;

void loadCfg() {
  const Cfg d;                   // defaults for anything never saved on this board
  prefs.begin("climorph", true);
  cfg.id = prefs.getInt("id", d.id);
  cfg.trimA = prefs.getFloat("trimA", d.trimA);
  cfg.trimB = prefs.getFloat("trimB", d.trimB);
  cfg.dirA = prefs.getInt("dirA", d.dirA);
  cfg.dirB = prefs.getInt("dirB", d.dirB);
  cfg.gain = prefs.getFloat("gain", d.gain);
  cfg.mixDiff = prefs.getBool("mixDiff", d.mixDiff);
  cfg.limit = prefs.getFloat("limitS", d.limit);   // new key: old boards' "limit 40" is ignored
  cfg.limLR = prefs.getFloat("limLR", d.limLR);
  cfg.limUD = prefs.getFloat("limUD", d.limUD);
  cfg.rate = prefs.getFloat("rate", d.rate);
  cfg.sgnP = prefs.getInt("sgnP", d.sgnP);
  cfg.sgnY = prefs.getInt("sgnY", d.sgnY);
  cfg.swapAB = prefs.getBool("swapAB", d.swapAB);
  cfg.idleSun = prefs.getBool("idleSun", d.idleSun);
  cfg.sunSpeed = prefs.getFloat("sunSpeed", d.sunSpeed);
  cfg.slackA = prefs.getFloat("slackA", d.slackA);
  cfg.slackB = prefs.getFloat("slackB", d.slackB);
  cfg.yawGain = prefs.getFloat("yawGain", d.yawGain);
  prefs.end();
}

void saveCfg() {
  prefs.begin("climorph", false);
  prefs.putInt("id", cfg.id);
  prefs.putFloat("trimA", cfg.trimA);
  prefs.putFloat("trimB", cfg.trimB);
  prefs.putInt("dirA", cfg.dirA);
  prefs.putInt("dirB", cfg.dirB);
  prefs.putFloat("gain", cfg.gain);
  prefs.putBool("mixDiff", cfg.mixDiff);
  prefs.putFloat("limitS", cfg.limit);
  prefs.putFloat("limLR", cfg.limLR);
  prefs.putFloat("limUD", cfg.limUD);
  prefs.putFloat("rate", cfg.rate);
  prefs.putInt("sgnP", cfg.sgnP);
  prefs.putInt("sgnY", cfg.sgnY);
  prefs.putBool("swapAB", cfg.swapAB);
  prefs.putBool("idleSun", cfg.idleSun);
  prefs.putFloat("sunSpeed", cfg.sunSpeed);
  prefs.putFloat("slackA", cfg.slackA);
  prefs.putFloat("slackB", cfg.slackB);
  prefs.putFloat("yawGain", cfg.yawGain);
  prefs.end();
}

// ---------------- servo output (LEDC, works on Arduino-ESP32 core 2.x and 3.x) ----------------
const int LEDC_BITS = 16;
const int LEDC_FREQ = 50;
const int CH_A = 0, CH_B = 1;

void servoBegin() {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_A, LEDC_FREQ, LEDC_BITS);
  ledcAttach(PIN_B, LEDC_FREQ, LEDC_BITS);
#else
  ledcSetup(CH_A, LEDC_FREQ, LEDC_BITS); ledcAttachPin(PIN_A, CH_A);
  ledcSetup(CH_B, LEDC_FREQ, LEDC_BITS); ledcAttachPin(PIN_B, CH_B);
#endif
}

void servoWriteUs(int which, float us) {
  us = constrain(us, SERVO_MIN_US, SERVO_MAX_US);
  uint32_t duty = (uint32_t)(us * ((1 << LEDC_BITS) - 1) / 20000.0f);  // 20 ms period
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(which == 0 ? PIN_A : PIN_B, duty);
#else
  ledcWrite(which == 0 ? CH_A : CH_B, duty);
#endif
}

// servo angle relative to centre (deg) -> pulse
void servoWriteDeg(int which, float deg) {
  servoWriteUs(which, 1500 + deg * US_PER_DEG);
}

// ---------------- motion state ----------------
volatile float tgtPitch = 0, tgtYaw = 0;   // from the master, degrees (latest pose)
// Glide between poses: the master sends ~30 poses/s, the servos update at 100 Hz. Following each
// pose as a step made the MG996Rs stick-slip (a visible shudder). Instead the node plays the stream
// ONE pose late and slides in a straight line from the previous pose to the latest one over the
// measured interval - same smoothness as the built-in sweep, only ~33 ms of delay.
portMUX_TYPE poseMux = portMUX_INITIALIZER_UNLOCKED;
float prvPitch = 0, prvYaw = 0;            // pose before the latest
uint32_t poseAtMs = 0;                     // when the latest pose arrived
float poseGapMs = 33;                      // smoothed time between poses
volatile uint32_t lastPoseMs = 0;
volatile uint32_t packets = 0;
volatile uint32_t rxMaxGap = 0;            // longest gap between poses since the last "rx" (ms)
uint32_t rxLastPackets = 0, rxLastMs = 0;
uint32_t lastSerialMs = 0;
float curA = 0, curB = 0;                  // current servo angles (deg from centre)
float fltA = 0, fltB = 0;                  // smoothed targets
float smoothTau = 0.06f;                   // extra low-pass (s) on top of the glide; command: smooth <s>

enum Override { NONE, POSE, SWEEP, CENTER };
Override ovr = NONE;
uint32_t ovrUntil = 0, ovrStart = 0;
float ovrPitch = 0, ovrYaw = 0;

// ---------------- sun movement on our own (port of engine.py "sun") ----------------
const int COLS = 10, ROWS = 6;
const float MAXA_DEG = 51.6f;            // engine MAXA = 0.9 rad
const float SUN_HOURS_PER_S = 0.55f;     // same speed as the Pi: one day in ~44 s
// survives a software reboot, so the sun doesn't jump back to morning
RTC_NOINIT_ATTR uint32_t sunMagic;
RTC_NOINIT_ATTR float sunHour;

// Real sun (NOAA equations, same as pi/engine.py) for Oakville ON, wall facing south, +x = east.
// The node has no calendar, so it uses a fixed date: 20 March 2025 (equinox, the average path).
const double SUN_LAT = 43.45, SUN_LON = -79.69, SUN_TZ = -4;   // EDT on 20 Mar 2025
const double SUN_JD0 = 2460754.5;                              // Julian day of 2025-03-20 00:00 UTC
void sunAt(double h, double &el, double &az) {
  const double R = PI / 180, D = 180 / PI;
  double jd = SUN_JD0 + (h - SUN_TZ) / 24, T = (jd - 2451545) / 36525;
  double L0 = fmod(280.46646 + T * (36000.76983 + T * 0.0003032), 360);
  double M = 357.52911 + T * (35999.05029 - 0.0001537 * T);
  double e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T);
  double C = sin(M * R) * (1.914602 - T * (0.004817 + 0.000014 * T)) + sin(2 * M * R) * (0.019993 - 0.000101 * T) + sin(3 * M * R) * 0.000289;
  double om = 125.04 - 1934.136 * T, lam = L0 + C - 0.00569 - 0.00478 * sin(om * R);
  double eps = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60 + 0.00256 * cos(om * R);
  double decl = asin(sin(eps * R) * sin(lam * R)), yv = pow(tan(eps * R / 2), 2);
  double eot = 4 * D * (yv * sin(2 * L0 * R) - 2 * e * sin(M * R) + 4 * e * yv * sin(M * R) * cos(2 * L0 * R) - 0.5 * yv * yv * sin(4 * L0 * R) - 1.25 * e * e * sin(2 * M * R));
  double lat = SUN_LAT * R, ha = ((h * 60 + eot + 4 * SUN_LON - 60 * SUN_TZ) / 4 - 180) * R;
  double cz = constrain(sin(lat) * sin(decl) + cos(lat) * cos(decl) * cos(ha), -1.0, 1.0);
  el = PI / 2 - acos(cz);
  az = fmod(atan2(sin(ha), cos(ha) * sin(lat) - tan(decl) * cos(lat)) * D + 540, 360);
}
// sunrise/sunset of the fixed date (local hours) and their bearings, worked out once
double sunRise = -1, sunSet, riseAz, setAz, sunPeak = 0.84;
void sunDayInit() {
  const double R = PI / 180;
  double el;
  // find the el = -0.833 deg crossings by bisection (same as the engine's sunrise/sunset)
  auto cross = [&](double a, double b) { for (int i = 0; i < 40; i++) { double m = (a + b) / 2, az; sunAt(m, el, az); if ((el / R > -0.833) == (a < 12)) b = m; else a = m; } return (a + b) / 2; };
  sunRise = cross(0, 12); sunSet = cross(24, 12);
  sunAt(sunRise, el, riseAz); sunAt(sunSet, el, setAz);
  double az; sunAt((sunRise + sunSet) / 2, el, az);
  sunPeak = 0.75 + 0.25 * min(el * 180 / PI / 70, 1.0);
}
void celestial(float h, float &x, float &y, float &z, bool &day) {
  if (sunRise < 0) sunDayInit();
  double hh = fmod(fmod((double)h, 24) + 24, 24), el, az;
  day = hh >= sunRise && hh <= sunSet;
  if (day) sunAt(hh, el, az);
  else {   // night: straight line along the bottom, from the sunset bearing back to the sunrise bearing
    double f = (hh > sunSet ? hh - sunSet : hh + 24 - sunSet) / (sunRise + 24 - sunSet);
    az = setAz + (riseAz - setAz) * f; el = 0;
  }
  x = sin(az * PI / 180) * cos(el); y = max(el, 0.02); z = -cos(az * PI / 180) * cos(el);
  float n = sqrtf(x * x + y * y + z * z); x /= n; y /= n; z /= n;
}

// this disk's sun pose in degrees (pitch, yaw), same as the engine's target()
void sunPose(float &pitch, float &yaw) {
  int k = (cfg.id > 0 ? cfg.id : 1) - 1;
  int panel = k / 12, pk = k % 12;                       // panel-wise numbering (2 x 6 per panel)
  int c = panel * 2 + pk % 2, r = (ROWS - 1) - pk / 2;   // r = 0 is the bottom row
  float u = c / float(COLS - 1) * 2 - 1, v = r / float(ROWS - 1) * 2 - 1;
  float lag = (u + 1) * 0.55f + (v + 1) * 0.15f;
  float x, y, z; bool day;
  float h = sunHour - lag;
  celestial(h, x, y, z, day);
  // left/right: real sun bearing, soft limit (reach 25 deg) - same as the engine
  yaw = cfg.limLR * tanhf(atan2f(x, z + 0.55f) * RAD_TO_DEG / 25.0f);
  // up/down: smooth sin^2 arc sunrise -> sunset, zero speed at both ends, flat at night
  double hh = fmod(fmod((double)h, 24) + 24, 24);
  float lift = (hh >= sunRise && hh <= sunSet) ? sunPeak * pow(sin(PI * (hh - sunRise) / (sunSet - sunRise)), 2) : 0;
  pitch = -cfg.limUD * lift;
}

// ---------------- commands ----------------
// One-slot mailbox filled by the ESP-NOW callback, emptied by loop(). Fixed buffer, no
// heap use inside the radio callback. The callback only writes while cmdReady is false.
char cmdBuf[248];
volatile bool cmdReady = false;
volatile bool cmdQueueAll = false;   // queued command was addressed to every node (id 0)
bool cmdForAll = false;              // the command now running was addressed to every node

void printCfg(Stream &o) {
  o.printf("# node fw=" FW_VERSION " id=%d trimA=%.1f trimB=%.1f dirA=%d dirB=%d gain=%.2f yawgain=%.2f mix=%s limit=%.0f limits=%.0f/%.0f rate=%.0f axisP=%d axisY=%d swap=%d idle=%s sunspeed=%.2f slackA=%.1f slackB=%.1f mac=%s\n",
           cfg.id, cfg.trimA, cfg.trimB, cfg.dirA, cfg.dirB, cfg.gain, cfg.yawGain, cfg.mixDiff ? "diff" : "direct",
           cfg.limit, cfg.limLR, cfg.limUD, cfg.rate, cfg.sgnP, cfg.sgnY, (int)cfg.swapAB, cfg.idleSun ? "sun" : "still", cfg.sunSpeed, cfg.slackA, cfg.slackB, WiFi.macAddress().c_str());
}

// ---------------- over-the-air update ----------------
String otaUrl, otaSsid, otaPass;
uint32_t otaAt = 0;              // millis() when to start; 0 = none pending

void radioStop();

void doOta(Stream &o) {
  disableLoopWDT();              // download takes longer than the 5 s watchdog
  o.printf("# OTA: joining WiFi '%s'\n", otaSsid.c_str());
  radioStop();
  WiFi.disconnect();
  WiFi.begin(otaSsid.c_str(), otaPass.c_str());
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {   // LED: slow blink
    digitalWrite(PIN_LED, (millis() / 500) % 2); delay(50);
  }
  if (WiFi.status() != WL_CONNECTED) { o.println("# OTA: WiFi failed -> reboot"); delay(200); ESP.restart(); }
  o.printf("# OTA: got %s, downloading %s\n", WiFi.localIP().toString().c_str(), otaUrl.c_str());
  digitalWrite(PIN_LED, HIGH);
  WiFiClient client;
  httpUpdate.rebootOnUpdate(false);
  t_httpUpdate_return r = httpUpdate.update(client, otaUrl);
  if (r == HTTP_UPDATE_OK) o.println("# OTA: done -> reboot into new firmware");
  else o.printf("# OTA: failed (%d %s) -> reboot, old firmware kept\n",
                httpUpdate.getLastError(), httpUpdate.getLastErrorString().c_str());
  delay(300);
  ESP.restart();
}

void runCommand(String line, Stream &o) {
  line.trim();
  if (!line.length()) return;
  if (line.startsWith("ota ")) {   // ota <url> <ssid> <pass...>  (password may contain spaces)
    int a = line.indexOf(' ', 4), b = a < 0 ? -1 : line.indexOf(' ', a + 1);
    if (a < 0 || b < 0) { o.println("# usage: ota <url> <ssid> <pass>"); return; }
    otaUrl = line.substring(4, a); otaSsid = line.substring(a + 1, b); otaPass = line.substring(b + 1);
    otaPass.trim();
    if (otaAt == 0) {
      // when all nodes update at once, start them 2 s apart so the Pi isn't swamped
      otaAt = millis() + (cmdForAll ? 2000UL * (cfg.id > 0 ? cfg.id - 1 : 0) : 0) + 1;
      o.printf("# OTA scheduled in %lu ms\n", (unsigned long)(otaAt - millis()));
    }
    return;
  }
  String w[4]; int n = 0;
  int i = 0;
  while (n < 4 && i < (int)line.length()) {
    while (i < (int)line.length() && line[i] == ' ') i++;
    int j = i;
    while (j < (int)line.length() && line[j] != ' ') j++;
    if (j > i) w[n++] = line.substring(i, j);
    i = j;
  }
  String c = w[0]; c.toLowerCase();
  bool changed = false;
  if (c == "show") { printCfg(o); return; }
  else if (c == "rx") {                      // radio check: poses per second and the longest gap
    uint32_t now = millis(), n = packets - rxLastPackets;
    float secs = rxLastMs ? (now - rxLastMs) / 1000.0f : 0;
    o.printf("# rx poses=%lu in %.1f s (%.1f/s) maxgap=%lu ms smooth=%.2f\n", (unsigned long)n, secs, secs > 0 ? n / secs : 0.0f, (unsigned long)rxMaxGap, smoothTau);
    rxLastPackets = packets; rxLastMs = now; rxMaxGap = 0;
    return;
  }
  else if (c == "id" && n >= 2) { int v = w[1].toInt(); if (v >= 1 && v <= 60) { cfg.id = v; changed = true; } }
  else if (c == "trim" && n >= 3) { float v = w[2].toFloat(); if (w[1] == "a") cfg.trimA = v; else cfg.trimB = v; changed = true; }
  else if (c == "dir" && n >= 3) { int v = w[2].toInt() < 0 ? -1 : 1; if (w[1] == "a") cfg.dirA = v; else cfg.dirB = v; changed = true; }
  else if (c == "axis" && n >= 3) { int v = w[2].toInt() < 0 ? -1 : 1; if (w[1] == "pitch") cfg.sgnP = v; else if (w[1] == "yaw") cfg.sgnY = v; changed = true; }
  else if (c == "yawgain" && n >= 2) { cfg.yawGain = constrain(w[1].toFloat(), 0.1f, 5.0f); changed = true; }
  else if (c == "slack" && n >= 3) { float v = constrain(w[2].toFloat(), -20.0f, 20.0f); if (w[1] == "a") cfg.slackA = v; else cfg.slackB = v; changed = true; }
  else if (c == "sunspeed" && n >= 2) { cfg.sunSpeed = constrain(w[1].toFloat(), 0.2f, 20.0f); changed = true; }
  else if (c == "oldcal") {
    Preferences old;
    if (!old.begin("panel", true)) { o.println("# oldcal: nothing saved by the old sketch"); return; }
    o.printf("# oldcal: motor1 (pin27) left=%.1f centre=%.1f right=%.1f | motor2 (pin26) down=%.1f centre=%.1f up=%.1f | seconds=%.1f count=%d\n",
             old.getFloat("left", NAN), old.getFloat("c1", NAN), old.getFloat("right", NAN),
             old.getFloat("down", NAN), old.getFloat("c2", NAN), old.getFloat("up", NAN),
             old.getFloat("seconds", NAN), old.getInt("count", -1));
    old.end();
    return;
  }
  else if (c == "idle" && n >= 2) { cfg.idleSun = (w[1] != "still"); changed = true; }
  else if (c == "swap" && n >= 2) { cfg.swapAB = w[1].toInt() != 0; changed = true; }
  else if (c == "gain" && n >= 2) { cfg.gain = constrain(w[1].toFloat(), 0.1f, 5.0f); changed = true; }
  else if (c == "mix" && n >= 2) { cfg.mixDiff = (w[1] != "direct"); changed = true; }
  else if (c == "limits" && n >= 3) {   // the Pi repeats this every 30 s: only save (flash write) when it really changed
    float lr = constrain(w[1].toFloat(), 2.0f, 60.0f), ud = constrain(w[2].toFloat(), 2.0f, 60.0f);
    if (lr == cfg.limLR && ud == cfg.limUD) return;
    cfg.limLR = lr; cfg.limUD = ud; changed = true;
  }
  else if (c == "limit" && n >= 2) { cfg.limit = constrain(w[1].toFloat(), 5.0f, 90.0f); changed = true; }
  else if (c == "rate" && n >= 2) { cfg.rate = constrain(w[1].toFloat(), 20.0f, 1000.0f); changed = true; }
  else if (c == "pose" && n >= 3) { ovr = POSE; ovrPitch = w[1].toFloat(); ovrYaw = w[2].toFloat(); ovrUntil = millis() + 10000; }
  else if (c == "smooth" && n >= 2) { smoothTau = constrain(w[1].toFloat(), 0.01f, 2.0f); }
  else if (c == "sweep") { ovr = SWEEP; ovrStart = millis(); ovrUntil = millis() + 16000; }
  else if (c == "center") { ovr = CENTER; ovrUntil = millis() + 10000; }
  else if (c == "stop") { ovr = NONE; }
  else if (c == "reboot") { o.println("# reboot"); delay(200); ESP.restart(); }
  else if (c == "reset") { int keep = cfg.id; cfg = Cfg(); cfg.id = keep; changed = true; }
  else { o.println("# unknown command: " + line); return; }
  if (changed) saveCfg();
  printCfg(o);
}

// ---------------- ESP-NOW receive ----------------
void handlePacket(const uint8_t *d, int len) {
  if (len < 4 || d[0] != MAGIC0 || d[1] != MAGIC1 || d[2] != PROTO_VER) return;
  uint8_t type = d[3];
  const uint8_t *p = d + 4; int plen = len - 4;
  if (type == T_POSE && plen >= 3 && cfg.id > 0) {
    uint8_t first = p[1], cnt = p[2];
    int slot = cfg.id - first;
    if (slot < 0 || slot >= cnt || plen < 3 + (slot + 1) * 4) return;
    const uint8_t *q = p + 3 + slot * 4;
    int16_t pi = (int16_t)(q[0] | (q[1] << 8));
    int16_t ya = (int16_t)(q[2] | (q[3] << 8));
    uint32_t nowMs = millis(), gap = nowMs - lastPoseMs;
    portENTER_CRITICAL(&poseMux);
    // start the new segment from where the glide is right now, so a late pose never makes a jump
    float a = poseGapMs > 1 ? constrain((int32_t)(nowMs - poseAtMs) / poseGapMs, 0.0f, 1.0f) : 1.0f;
    prvPitch += (tgtPitch - prvPitch) * a; prvYaw += (tgtYaw - prvYaw) * a;
    tgtPitch = pi / 10.0f; tgtYaw = ya / 10.0f;
    if (gap > 10 && gap < 200) poseGapMs += (gap - poseGapMs) * 0.1f;
    poseAtMs = nowMs;
    portEXIT_CRITICAL(&poseMux);
    if (gap > rxMaxGap && packets) rxMaxGap = gap;
    lastPoseMs = nowMs;
    packets++;
  } else if (type == T_CMD && plen >= 2) {
    uint8_t to = p[0];
    if (to != 0 && to != cfg.id) return;
    if (cmdReady) return;                       // previous one not taken yet (repeats will follow)
    int n = min(plen - 1, (int)sizeof(cmdBuf) - 1);
    memcpy(cmdBuf, p + 1, n); cmdBuf[n] = 0;
    cmdQueueAll = (to == 0);
    cmdReady = true;
  }
}

#if ESP_ARDUINO_VERSION_MAJOR >= 3
void onRecv(const esp_now_recv_info_t *info, const uint8_t *d, int len) { handlePacket(d, len); }
#else
void onRecv(const uint8_t *mac, const uint8_t *d, int len) { handlePacket(d, len); }
#endif

// ---------------- linkage play ----------------
// slack > 0: the play shows when the servo angle goes down. Track which way the servo is
// moving (0.5 deg hysteresis so tiny wobbles don't count); while it goes down, add -slack so the
// loose bit is taken up and the plate really follows. The offset glides in at ~300 deg/s.
// slack < 0: same for moves where the angle goes up.
struct Play { bool init = false; bool down = false; float ref = 0, off = 0; } play[2];

float takeUpSlack(int k, float x, float slack) {
  Play &p = play[k];
  if (!p.init) { p.init = true; p.ref = x; p.down = false; }
  const float H = 0.5f;
  if (p.down) { if (x < p.ref) p.ref = x; else if (x > p.ref + H) { p.down = false; p.ref = x; } }
  else        { if (x > p.ref) p.ref = x; else if (x < p.ref - H) { p.down = true;  p.ref = x; } }
  float want = 0;
  if (slack > 0 && p.down) want = -slack;
  if (slack < 0 && !p.down) want = -slack;          // = +|slack| while going up
  p.off += constrain(want - p.off, -0.4f, 0.4f);    // called every 10 ms -> 40 deg/s: eases in, no snap
  return x + p.off;
}

// ---------------- radio ----------------
bool nowUp = false;              // esp_now_deinit() crashes if ESP-NOW was never started

void radioStop() {
  if (nowUp) { esp_now_deinit(); nowUp = false; }
}

bool radioStart() {
  for (int tries = 0; tries < 5; tries++) {
    radioStop();
    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    WiFi.setSleep(false);                      // no modem sleep: poses arrive evenly, not in bursts
    esp_wifi_set_ps(WIFI_PS_NONE);
    esp_wifi_set_channel(WIFI_CH, WIFI_SECOND_CHAN_NONE);
    if (esp_now_init() == ESP_OK) {
      nowUp = true;
      esp_now_peer_info_t peer = {};
      memcpy(peer.peer_addr, BCAST, 6);
      peer.channel = WIFI_CH; peer.encrypt = false;
      esp_now_add_peer(&peer);               // for the heartbeat
      if (esp_now_register_recv_cb(onRecv) == ESP_OK) return true;
    }
    Serial.println("# ESP-NOW init failed, retrying");
    radioStop(); WiFi.mode(WIFI_OFF); delay(500);
  }
  return false;
}

// ---------------- setup / loop ----------------
String serialLine;
uint32_t lastRadioFixMs = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  loadCfg();
  delay(300);                                  // let the supply settle after power-on

  // Radio first, servos after: the WiFi start-up current + the servos' power-on kick
  // together can sag the supply and leave the radio dead (needed a manual reset).
  if (!radioStart()) { Serial.println("# radio dead -> restart"); delay(200); ESP.restart(); }
  delay(200);

  servoBegin();
  servoWriteDeg(0, cfg.trimA);
  servoWriteDeg(1, cfg.trimB);

  Serial.println();
  Serial.println("# CLIMORPH node ready");
  printCfg(Serial);
  if (cfg.id == 0) Serial.println("# No id yet: type   id <1..60>");
  if (sunMagic != 0x53554E31 || !(sunHour >= 0 && sunHour < 24)) { sunMagic = 0x53554E31; sunHour = 9.5f; }   // cold start: morning
  lastPoseMs = millis();         // count silence from boot
  lastRadioFixMs = millis();
  enableLoopWDT();               // reboot if loop() ever stalls > 5 s
}

void loop() {
  // USB console
  while (Serial.available()) {
    char ch = Serial.read();
    lastSerialMs = millis();
    if (ch == '\n' || ch == '\r') { if (serialLine.length()) runCommand(serialLine, Serial); serialLine = ""; }
    else if (serialLine.length() < 240) serialLine += ch;
  }
  // command from the Pi (via master)
  if (cmdReady) {
    String s(cmdBuf); cmdForAll = cmdQueueAll;
    cmdReady = false;
    runCommand(s, Serial);
    cmdForAll = false;
  }
  if (otaAt && (int32_t)(millis() - otaAt) >= 0) doOta(Serial);

  // heartbeat to the master every 2 s, spread by id so 60 nodes don't talk at once
  static uint32_t lastBeat = 0;
  if (cfg.id > 0 && nowUp && (int32_t)(millis() - lastBeat) > 2000 + cfg.id * 7) {
    lastBeat = millis();
    char st = ovr != NONE ? 't' : (int32_t)(millis() - lastPoseMs) < 2000 ? 'm' : cfg.idleSun ? 's' : 'i';
    uint8_t pkt[6] = {MAGIC0, MAGIC1, PROTO_VER, T_STAT, (uint8_t)cfg.id, (uint8_t)st};
    esp_now_send(BCAST, pkt, sizeof(pkt));
  }

  static uint32_t lastTick = 0;
  uint32_t now = millis();
  if (now - lastTick < 10) return;             // 100 Hz servo update
  float dt = (now - lastTick) / 1000.0f;
  if (dt > 0.1f) dt = 0.1f;
  lastTick = now;

  // what pose do we want?
  float pitch, yaw;
  if (ovr != NONE && now > ovrUntil) ovr = NONE;
  if (ovr == POSE) { pitch = ovrPitch; yaw = ovrYaw; }
  else if (ovr == CENTER) { pitch = 0; yaw = 0; }
  else if (ovr == SWEEP) {
    float t = (now - ovrStart) / 1000.0f;
    pitch = t < 8 ? cfg.limUD * sinf(t * 2 * PI / 4) : 0;    // full safe range, nothing more
    yaw   = t < 8 ? 0 : cfg.limLR * sinf((t - 8) * 2 * PI / 4);
  } else if ((int32_t)(millis() - lastPoseMs) < 2000) {   // following the master: glide
    portENTER_CRITICAL(&poseMux);
    float a = poseGapMs > 1 ? constrain((int32_t)(millis() - poseAtMs) / poseGapMs, 0.0f, 1.0f) : 1.0f;
    pitch = prvPitch + (tgtPitch - prvPitch) * a;
    yaw = prvYaw + (tgtYaw - prvYaw) * a;
    portEXIT_CRITICAL(&poseMux);
  }
  else if (cfg.idleSun) {                      // no master: sun movement on our own
    sunHour = fmodf(sunHour + dt * SUN_HOURS_PER_S * cfg.sunSpeed, 24);
    sunPose(pitch, yaw);
  }
  else { pitch = 0; yaw = 0; }                 // no master, idle still: ease back to neutral

  // FINAL limits: every pose source ends up inside the same symmetric box
  pitch = constrain(pitch, -cfg.limUD, cfg.limUD);
  yaw = constrain(yaw, -cfg.limLR, cfg.limLR);
  pitch *= cfg.sgnP; yaw *= cfg.sgnY * cfg.yawGain;
  if (cfg.swapAB) { float t = pitch; pitch = yaw; yaw = t; }

  // mix to the two rods
  float a, b;
  if (cfg.mixDiff) { a = pitch + yaw; b = pitch - yaw; }
  else { a = pitch; b = yaw; }
  a = constrain(a * cfg.gain, -cfg.limit, cfg.limit);
  b = constrain(b * cfg.gain, -cfg.limit, cfg.limit);

  // speed limit so the MG996Rs don't slam
  // glide: low-pass the target first (poses arrive ~30/s and unevenly over the air,
  // following each one at full speed looks steppy), then cap the speed
  float k = 1.0f - expf(-dt / smoothTau);
  fltA += (a - fltA) * k;
  fltB += (b - fltB) * k;
  float step = cfg.rate * dt;
  curA += constrain(fltA - curA, -step, step);
  curB += constrain(fltB - curB, -step, step);
  servoWriteDeg(0, takeUpSlack(0, cfg.dirA * curA + cfg.trimA, cfg.slackA));
  servoWriteDeg(1, takeUpSlack(1, cfg.dirB * curB + cfg.trimB, cfg.slackB));

  // LED: solid = no id, fast blink = following master, short flash every 2 s = on its own
  if (cfg.id == 0) digitalWrite(PIN_LED, HIGH);
  else if ((int32_t)(millis() - lastPoseMs) < 300) digitalWrite(PIN_LED, (now / 100) % 2);
  else digitalWrite(PIN_LED, (now % 2000) < 60);   // short flash every 2 s = alive, waiting

  // Recovery when the master goes quiet (id set, no test pose, nobody typing on USB):
  //   every 20 s of silence -> restart the radio only (servos keep their pulses, no twitch)
  //   10 min of silence     -> full reboot, same as pressing EN (repeats every 10 min)
  // Signed difference with a fresh millis(): a packet can land (and bump lastPoseMs past
  // 'now') between reading the clock and this check - unsigned math then wraps to ~49 days
  // and the node restarted itself about once a second (seen as servo vibration).
  int32_t quietMs = (int32_t)(millis() - lastPoseMs);
  bool idle = cfg.id > 0 && ovr == NONE && otaAt == 0 && (lastSerialMs == 0 || now - lastSerialMs > 60000);
  if (idle && quietMs > 600000) {
    Serial.println("# no master for 10 min -> reboot");
    delay(100);
    ESP.restart();
  }
  if (idle && quietMs > 20000 && (int32_t)(millis() - lastRadioFixMs) > 20000) {
    lastRadioFixMs = millis();
    Serial.println("# no master for 20 s -> restarting radio");
    if (!radioStart()) { Serial.println("# radio dead -> reboot"); delay(100); ESP.restart(); }
  }
  feedLoopWDT();
}

// CLIMORPH master — ESP32 WROOM wired to the Raspberry Pi.
//
// Pi UART (GPIO14 TX, pin 8 / GPIO15 RX, pin 10)  <->  ESP32 UART2 (RX2 = GPIO16, TX2 = GPIO17), GND to GND.
// The same frames are also accepted on the USB port, so a PC can drive the wall
// for testing (python pc_test.py COM5).
//
// Frame from the Pi / PC (binary):
//   0xA5 0x5A  type  len  payload[len]  crc8(type, len, payload)
//     type 0x01 POSE : seq, first_id, n, n x (int16 pitch, int16 yaw), 0.1 deg, little-endian
//     type 0x02 CMD  : node_id (0 = all), ascii command, e.g. "trim a 4"
//     type 0x03 PING : nothing -> master answers "# pong ... alive=1m,2s" line
//                      (alive = nodes heard in the last 6 s + their state: m = following the
//                       master, s = own sun, i = still, t = test pose)
// Every POSE/CMD frame is re-broadcast over ESP-NOW as  'C' 'M' ver type payload.
// Text replies to the Pi are lines starting with '#'.

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

const int UART_RX = 16, UART_TX = 17;
const long UART_BAUD = 460800;
const int WIFI_CH = 1;           // must match the nodes
const int PIN_LED = 2;

const uint8_t MAGIC0 = 'C', MAGIC1 = 'M', PROTO_VER = 1;
const uint8_t T_POSE = 0x01, T_CMD = 0x02, T_PING = 0x03, T_STAT = 0x10;
volatile uint32_t nodeSeen[61];  // millis() of each node's last heartbeat
volatile char nodeState[61];

void onStat(const uint8_t *d, int len) {
  if (len >= 6 && d[0] == MAGIC0 && d[1] == MAGIC1 && d[3] == T_STAT && d[4] >= 1 && d[4] <= 60) {
    nodeSeen[d[4]] = millis() | 1;   // never 0 (0 = never heard)
    nodeState[d[4]] = (char)d[5];
  }
}
#if ESP_ARDUINO_VERSION_MAJOR >= 3
void onRecv(const esp_now_recv_info_t *info, const uint8_t *d, int len) { onStat(d, len); }
#else
void onRecv(const uint8_t *mac, const uint8_t *d, int len) { onStat(d, len); }
#endif
uint8_t BCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

uint32_t framesIn = 0, framesBad = 0, sentOk = 0, sentFail = 0, lastFrameMs = 0;

uint8_t crc8(const uint8_t *d, int n) {
  uint8_t c = 0;
  for (int i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 0x80) ? (c << 1) ^ 0x07 : (c << 1);
  }
  return c;
}

void broadcast(uint8_t type, const uint8_t *p, int n) {
  static uint8_t pkt[250];
  if (n > 246) return;
  pkt[0] = MAGIC0; pkt[1] = MAGIC1; pkt[2] = PROTO_VER; pkt[3] = type;
  memcpy(pkt + 4, p, n);
  if (esp_now_send(BCAST, pkt, n + 4) == ESP_OK) sentOk++; else sentFail++;
}

// one parser per input port
struct Parser {
  Stream *io;
  uint8_t buf[260];
  int st = 0, len = 0, got = 0;
  void feed(uint8_t b) {
    switch (st) {
      case 0: st = (b == 0xA5) ? 1 : 0; break;
      case 1: st = (b == 0x5A) ? 2 : (b == 0xA5 ? 1 : 0); break;
      case 2: buf[0] = b; st = 3; break;                       // type
      case 3: buf[1] = b; len = b; got = 0; st = len ? 4 : 5; break;
      case 4: buf[2 + got++] = b; if (got >= len) st = 5; break;
      case 5:
        st = 0;
        if (crc8(buf, 2 + len) != b) { framesBad++; return; }
        handle(buf[0], buf + 2, len);
        break;
    }
  }
  void handle(uint8_t type, const uint8_t *p, int n) {
    framesIn++; lastFrameMs = millis();
    if (type == T_POSE || type == T_CMD) broadcast(type, p, n);
    else if (type == T_PING) {
      String alive;
      for (int i = 1; i <= 60; i++)
        if (nodeSeen[i] && millis() - nodeSeen[i] < 6000) {
          if (alive.length()) alive += ',';
          alive += String(i) + nodeState[i];
        }
      io->printf("# pong frames=%lu bad=%lu sent=%lu fail=%lu mac=%s ch=%d alive=%s\n",
                 (unsigned long)framesIn, (unsigned long)framesBad, (unsigned long)sentOk,
                 (unsigned long)sentFail, WiFi.macAddress().c_str(), WIFI_CH,
                 alive.length() ? alive.c_str() : "-");
    }
  }
};
Parser fromPi, fromUsb;

void setup() {
  Serial.begin(UART_BAUD);                                 // USB (PC testing)
  Serial2.setRxBufferSize(1024);
  Serial2.begin(UART_BAUD, SERIAL_8N1, UART_RX, UART_TX);  // Pi
  fromPi.io = &Serial2; fromUsb.io = &Serial;
  pinMode(PIN_LED, OUTPUT);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  WiFi.setSleep(false);                    // no modem sleep: steady 30 Hz broadcasts
  esp_wifi_set_ps(WIFI_PS_NONE);
  esp_wifi_set_channel(WIFI_CH, WIFI_SECOND_CHAN_NONE);
  if (esp_now_init() != ESP_OK) Serial.println("# ESP-NOW init failed");
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, BCAST, 6);
  peer.channel = WIFI_CH;
  peer.encrypt = false;
  esp_now_add_peer(&peer);
  esp_now_register_recv_cb(onRecv);        // node heartbeats
  Serial.println("# CLIMORPH master ready");
}

void loop() {
  while (Serial2.available()) fromPi.feed(Serial2.read());
  while (Serial.available()) fromUsb.feed(Serial.read());
  digitalWrite(PIN_LED, (millis() - lastFrameMs < 300) && ((millis() / 80) % 2));
}

#include <Arduino.h>

// config
constexpr uint8_t  PIN_RELAY_DOWN   = 4;
constexpr uint8_t  PIN_RELAY_UP     = 5;
constexpr bool     RELAY_ACTIVE_LOW = true;
constexpr uint32_t PULSE_MS         = 200;
constexpr uint32_t SERIAL_BAUD      = 115200;

struct Pulse {
  uint8_t  pin;
  bool     active = false;
  uint32_t endMs  = 0;
  explicit Pulse(uint8_t relayPin) : pin(relayPin) {}
};

static Pulse pulseDown(PIN_RELAY_DOWN);
static Pulse pulseUp(PIN_RELAY_UP);

static inline void relayWrite(uint8_t pin, bool energized) {
  const bool level = RELAY_ACTIVE_LOW ? !energized : energized;
  digitalWrite(pin, level ? HIGH : LOW);
}

static void startPulse(Pulse &p) {
  if (p.active) return;
  p.active = true;
  p.endMs  = millis() + PULSE_MS;
  relayWrite(p.pin, true);
}

static void servicePulse(Pulse &p) {
  if (p.active && (int32_t)(millis() - p.endMs) >= 0) {
    relayWrite(p.pin, false);
    p.active = false;
  }
}

static char    rxBuf[32];
static uint8_t rxLen = 0;

static void handleLine(const char *line) {
  if      (strcmp(line, "UP")   == 0) { startPulse(pulseUp);   Serial.print("OK UP\n"); }
  else if (strcmp(line, "DOWN") == 0) { startPulse(pulseDown); Serial.print("OK DOWN\n"); }
  else if (strcmp(line, "PING") == 0) { Serial.print("PONG RPPT\n"); }
}

void setup() {
  relayWrite(PIN_RELAY_DOWN, false);
  pinMode(PIN_RELAY_DOWN, OUTPUT);
  relayWrite(PIN_RELAY_UP, false);
  pinMode(PIN_RELAY_UP, OUTPUT);

  Serial.begin(SERIAL_BAUD);
  Serial.print("RPPT READY v1\n");
}

void loop() {
  servicePulse(pulseDown);
  servicePulse(pulseUp);

  while (Serial.available()) {
    const char c = (char)Serial.read();
    if (c == '\n') {
      rxBuf[rxLen] = '\0';
      if (rxLen > 0) handleLine(rxBuf);
      rxLen = 0;
    } else if (c != '\r' && rxLen < sizeof(rxBuf) - 1) {
      rxBuf[rxLen++] = c;
    }
  }
}

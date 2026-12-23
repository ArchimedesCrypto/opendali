// One request at a time. See docs/serial.md. No bus activity on boot.
#include <OpenDALI.h>
opendali::ArduinoBus<3, 2> bus;
char line[7];
uint8_t used = 0;

void setup() {
  Serial.begin(115200);
  bus.begin();
}

void processLine() {
  if (used == 1 && line[0] == '?') {
    Serial.println(F("OpenDALI/1"));
    return;
  }
  if ((used != 5 && used != 7) ||
      (line[0] != 'W' && line[0] != 'R' && line[0] != 'Q')) {
    Serial.println(F("ERR INPUT"));
    return;
  }
  uint32_t value = 0;
  for (unsigned i = 1; i < used; ++i) {
    char ch = line[i];
    value <<= 4;
    if (ch >= '0' && ch <= '9') value |= ch - '0';
    else if (ch >= 'A' && ch <= 'F') value |= ch - 'A' + 10;
    else {
      Serial.println(F("ERR INPUT"));
      return;
    }
  }
  dali_action action = line[0] == 'Q' ? DALI_QUERY :
                       line[0] == 'R' ? DALI_TWICE : DALI_SEND;
  uint8_t reply = 0;
  dali_result status = bus.transfer(dali_raw(4 * (used - 1), value), action, &reply);
  switch (status) {
    case DALI_OK:
      if (action == DALI_QUERY) {
        if (reply < 16) Serial.print('0');
        Serial.println(reply, HEX);
      } else Serial.println(F("OK"));
      break;
    case DALI_TIMEOUT: Serial.println(F("NONE")); break;
    case DALI_BUSY: Serial.println(F("ERR BUSY")); break;
    case DALI_TIMING: Serial.println(F("ERR TIMING")); break;
    case DALI_FRAMING: Serial.println(F("ERR FRAME")); break;
    default: Serial.println(F("ERR INPUT"));
  }
}

void loop() {
  if (!Serial.available()) return;
  char ch = Serial.read();
  if (ch == '\n') {
    processLine();
    used = 0;
  } else if (used < sizeof line) line[used++] = ch;
  else used = sizeof line + 1; // reject the whole overlong line
}

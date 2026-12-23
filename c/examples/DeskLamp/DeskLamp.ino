// Use an isolated transceiver. Verify the polarities before powering the bus.
#include <OpenDALI.h>
using namespace opendali;
ArduinoBus<3, 2> bus;
const Target lamp = Target::gear(0);

void setup() {
  Serial.begin(115200);
  bus.begin();
  Serial.println(F("Enter + for level 160, - for off, ? to query lamp 0"));
}

void loop() {
  if (!Serial.available()) return;
  int key = Serial.read();
  uint8_t reply = 0;
  dali_result result;
  if (key == '?') {
    result = bus.query(lamp.command(DALI_QUERY_ACTUAL), reply);
    if (result == DALI_OK) {
      Serial.println(reply);
      return;
    }
  } else if (key == '+' || key == '-') {
    result = bus.send(key == '+' ? lamp.level(160) : lamp.command(DALI_OFF));
  } else return;
  Serial.print(F("Result (0 = success) "));
  Serial.println((int)result);
}

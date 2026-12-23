// Execute the unmodified sketch with a clock and a simulated lamp at short:0.
#include "../../c/examples/SerialBridge/SerialBridge.ino"
#include <cassert>

SerialPort Serial;
static uint32_t now, reply_at;
static uint8_t wave[56], answer[24], level;
static unsigned count;
static bool responding;

uint32_t micros() { return now += 4; }

void digitalWrite(int, int high) {
    if (!count && high)
        return;
    wave[count++] = high;
    if (count == 40 || count == 56) {
        auto frame = dali_decode(wave, count);
        if (!frame.bits && count == 40)
            return;
        assert(frame.bits);
        count = 0;
        if (frame.data < 255)
            level = frame.data;
        if (frame.data == 0x0100)
            level = 0;
        if (frame.data == 0x0105)
            level = 254;
        if (frame.data == 0x01A0) {
            dali_encode(dali_raw(8, level), answer, 24);
            reply_at = now + 8417;
            responding = true;
        }
    }
}
int digitalRead(int) {
    if (!responding || now < reply_at)
        return HIGH;
    unsigned i = (now - reply_at) / 417;
    if (i < 24)
        return answer[i];
    responding = false;
    return HIGH;
}
int main() {
    setup();
    while (Serial.available())
        loop();
}

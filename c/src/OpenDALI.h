#ifndef OPENDALI_CPP_H
#define OPENDALI_CPP_H
#include "dali.h"
#ifdef ARDUINO
#include <Arduino.h>
#endif

namespace opendali {
class Target {
    dali_target value_;
    Target(dali_kind kind, int index) : value_{kind, index} {}

  public:
    static Target gear(int n) { return Target(DALI_SHORT, n); }
    static Target group(int n) { return Target(DALI_GROUP, n); }
    static Target all() { return Target(DALI_BROADCAST, 0); }
    static Target unaddressed() { return Target(DALI_UNADDRESSED, 0); }
    dali_frame level(int n) const { return dali_level(value_, n); }
    dali_frame command(int op) const { return dali_command(value_, op); }
    dali_frame scene(int n) const { return dali_scene(value_, n); }
    dali_frame device(int instance, int op) const { return dali_device(value_, instance, op); }
};

class Bus {
    dali_io io_;

  public:
    explicit Bus(dali_io io) : io_(io) {}
    dali_result send(dali_frame frame) const {
        return transfer(frame, dali_repeat_required(frame) ? DALI_TWICE : DALI_SEND);
    }
    dali_result query(dali_frame frame, uint8_t &reply) const {
        return transfer(frame, DALI_QUERY, &reply);
    }
    dali_result transfer(dali_frame frame, dali_action action, uint8_t *reply = nullptr) const {
        return dali_transfer(&io_, frame, action, reply);
    }
};

#ifdef ARDUINO
/* TX and RX are logic-side signals on an isolated DALI transceiver.
 * With defaults HIGH releases TX and HIGH indicates idle on RX. */
template <uint8_t Tx, uint8_t Rx, bool InvertTx = false, bool InvertRx = false>
class ArduinoBus : public Bus {
    static uint32_t clockUs(void *) { return ::micros(); }
    static void drive(void *, bool release) {
        digitalWrite(Tx, release != InvertTx ? HIGH : LOW);
    }
    static bool readBus(void *) { return (digitalRead(Rx) == HIGH) != InvertRx; }

  public:
    ArduinoBus() : Bus(dali_io{nullptr, clockUs, drive, readBus}) {
        static_assert(Tx != Rx, "Choose separate TX and RX pins");
    }
    void begin() {
        drive(nullptr, true);
        pinMode(Tx, OUTPUT);
        pinMode(Rx, INPUT);
    }
};
#endif
} // namespace opendali
#endif

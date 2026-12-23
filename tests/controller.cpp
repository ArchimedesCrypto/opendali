#ifdef NDEBUG
#undef NDEBUG
#endif
#include "OpenDALI.h"
#include <cassert>
using namespace opendali;

struct Mock {
    uint32_t now;
    int writes;
    static uint32_t clockUs(void *p) { return ++static_cast<Mock *>(p)->now; }
    static void drive(void *p, bool) { ++static_cast<Mock *>(p)->writes; }
    static bool readBus(void *) { return true; }
};
int main() {
    Mock m = {};
    Bus bus({&m, Mock::clockUs, Mock::drive, Mock::readBus});
    assert(bus.send(Target::group(16).level(10)) == DALI_INVALID && m.writes == 0);
    assert(bus.send(Target::gear(1).command(DALI_SET_MAX)) == DALI_OK && m.writes == 81);
    assert(Target::all().scene(0).data == 0xff10);
    assert(Target::unaddressed().command(0).data == 0xfd00);
    assert(!Target::gear(-1).command(1).bits);
    assert(!Target::gear(64).level(10).bits);
    assert(!Target::all().scene(16).bits);
    assert(Target::group(31).device(0xfe, 0x90).data == 0xbffe90);
    assert(dali_repeat_required(dali_special(DALI_INITIALISE, 255)));
    assert(dali_repeat_required(Target::gear(63).command(DALI_IDENTIFY)));
    assert(dali_repeat_required(Target::all().command(DALI_RESET_MEMORY_BANK)));
    assert(!dali_repeat_required(Target::gear(0).level(0x40)));
    uint8_t reply = 12;
    assert(bus.query(Target::gear(2).command(DALI_QUERY_ACTUAL), reply) == DALI_TIMEOUT);
    assert(reply == 12);
}

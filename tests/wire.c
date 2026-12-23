#ifdef NDEBUG
#undef NDEBUG
#endif
#include "dali.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void shared_vectors(const char *path) {
    FILE *file = fopen(path, "r");
    assert(file);
    char op[16], kind[16], hex[7], wave[57];
    int index, a, b, count = 0;
    while (fscanf(file, "%15s %15s %d %d %d %6s %56s", op, kind, &index, &a, &b, hex, wave) ==
           7) {
        dali_target t = {DALI_SHORT, index};
        if (!strcmp(kind, "group"))
            t.kind = DALI_GROUP;
        if (!strcmp(kind, "broadcast"))
            t.kind = DALI_BROADCAST;
        if (!strcmp(kind, "unaddressed"))
            t.kind = DALI_UNADDRESSED;
        dali_frame f;
        if (!strcmp(op, "level"))
            f = dali_level(t, a);
        else if (!strcmp(op, "command"))
            f = dali_command(t, a);
        else if (!strcmp(op, "scene"))
            f = dali_scene(t, a);
        else if (!strcmp(op, "special"))
            f = dali_special(a, b);
        else if (!strcmp(op, "device"))
            f = dali_device(t, a, b);
        else {
            assert(!strcmp(op, "reply"));
            f = dali_raw(8, a);
        }
        unsigned long expected;
        assert(sscanf(hex, "%lx", &expected) == 1);
        assert(f.data == expected && f.bits == 4 * strlen(hex));
        uint8_t samples[DALI_MAX_SAMPLES];
        size_t n = dali_encode(f, samples, sizeof samples);
        assert(n == strlen(wave));
        for (size_t i = 0; i < n; ++i)
            assert(samples[i] == wave[i] - '0');
        ++count;
    }
    assert(count >= 20 && feof(file));
    fclose(file);
}

typedef struct {
    uint32_t now, start, last, first, tx[115];
    int response, te, delay;
    unsigned calls;
    bool busy, stall, high, corrupt;
    uint8_t bits[24];
} fake;
static uint32_t clock_us(void *ctx) {
    fake *s = ctx;
    s->now += s->stall && s->calls == 3 ? 600 : 4;
    return s->now;
}
static void drive(void *ctx, bool high) {
    fake *s = ctx;
    s->high = high;
    assert(s->calls < 115);
    s->tx[s->calls++] = s->now;
    if (!high && s->calls == 2)
        s->start = s->now;
    s->last = s->now;
}
static bool read_bus(void *ctx) {
    fake *s = ctx;
    if (s->busy)
        return false;
    if (s->calls < 41 || s->response < 0)
        return true;
    int32_t delta = (int32_t)(s->now - s->start) - 16667 - s->delay;
    if (delta < 0 || delta >= 24 * s->te)
        return true;
    if (s->corrupt && delta > 100)
        return true;
    return s->bits[delta / s->te];
}
static void transfers(void) {
    fake s = {0};
    dali_io io = {&s, clock_us, drive, read_bus};
    dali_frame f = dali_command((dali_target){DALI_SHORT, 3}, DALI_QUERY_ACTUAL);
    uint8_t reply = 0;
    for (int te = 375; te <= 459; te += 42) {
        for (int value = 0; value < 256; ++value) {
            s = (fake){.now = UINT32_MAX - 30000,
                       .response = value,
                       .te = te,
                       .delay = value % 2 ? 2200 : 10500};
            assert(dali_encode(dali_raw(8, value), s.bits, 24) == 24);
            assert(dali_transfer(&io, f, DALI_QUERY, &reply) == DALI_OK && reply == value);
            assert(s.high && s.calls == 41);
            for (unsigned i = 1; i < 41; ++i) {
                uint32_t dt = s.tx[i] - s.start;
                assert(dt + 4 >= dali_offset_us(i - 1) && dt <= dali_offset_us(i - 1) + 4);
            }
        }
    }
    s.calls = 0;
    s.corrupt = true;
    assert(dali_transfer(&io, f, DALI_QUERY, &reply) == DALI_FRAMING);
    s = (fake){.response = -1};
    assert(dali_transfer(&io, f, DALI_QUERY, &reply) == DALI_TIMEOUT);
    s.calls = 0;
    assert(dali_transfer(&io, f, DALI_TWICE, NULL) == DALI_OK);
    assert(s.calls == 81 && s.tx[41] - s.start < 100000 && s.tx[41] - s.start >= 36660);
    s.calls = 0;
    s.busy = true;
    assert(dali_transfer(&io, f, DALI_SEND, NULL) == DALI_BUSY && s.high);
    s.calls = 0;
    s.busy = false;
    s.stall = true;
    assert(dali_transfer(&io, f, DALI_SEND, NULL) == DALI_TIMING && s.high);
    assert(dali_transfer(&io, f, DALI_QUERY, NULL) == DALI_INVALID);
    assert(dali_transfer(&io, dali_raw(8, 1), DALI_SEND, NULL) == DALI_INVALID);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    shared_vectors(argv[1]);
    for (uint32_t v = 0; v <= 65535; ++v) {
        uint8_t out[40];
        assert(dali_encode(dali_raw(16, v), out, 40) == 40);
        dali_frame f = dali_decode(out, 40);
        assert(f.bits == 16 && f.data == v);
        out[v % 40] ^= 1;
        assert(!dali_decode(out, 40).bits);
    }
    assert(!dali_raw(8, 256).bits && !dali_raw(32, 0).bits);
    assert(!dali_special(0xaf, 0).bits);
    assert(!dali_level((dali_target){DALI_SHORT, 0}, 255).bits);
    assert(!dali_command((dali_target){DALI_GROUP, 16}, 0).bits);
    transfers();
    return 0;
}

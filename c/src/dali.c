#include "dali.h"

static const dali_frame invalid = {0, 0};

dali_frame dali_raw(int bits, uint32_t data) {
    if ((bits != 8 && bits != 16 && bits != 24) || (data >> bits))
        return invalid;
    dali_frame f = {data, (uint8_t)bits};
    return f;
}

static int address(dali_target t, bool device) {
    if (t.index < 0)
        return -1;
    switch (t.kind) {
    case DALI_SHORT:
        return t.index < 64 ? 2 * t.index : -1;
    case DALI_GROUP:
        return t.index < (device ? 32 : 16) ? 128 + 2 * t.index : -1;
    case DALI_UNADDRESSED:
        return t.index == 0 ? 252 : -1;
    case DALI_BROADCAST:
        return t.index == 0 ? 254 : -1;
    default:
        return -1;
    }
}

static dali_frame pair(int high, int low) {
    if (high < 0 || high > 255 || low < 0 || low > 255)
        return invalid;
    return dali_raw(16, ((uint32_t)high << 8) | low);
}

dali_frame dali_level(dali_target t, int level) {
    return level == 255 ? invalid : pair(address(t, false), level);
}

dali_frame dali_command(dali_target t, int opcode) {
    int a = address(t, false);
    return a < 0 ? invalid : pair(a + 1, opcode);
}

dali_frame dali_scene(dali_target t, int scene) {
    return scene < 0 || scene > 15 ? invalid : dali_command(t, DALI_SCENE_0 + scene);
}

dali_frame dali_special(int code, int parameter) {
    if (!(code & 1) || code < 0xa1 || code > 0xc9 || (code > 0xad && code < 0xb1) ||
        (code > 0xbb && code < 0xc1))
        return invalid;
    return pair(code, parameter);
}

dali_frame dali_device(dali_target t, int instance, int opcode) {
    int a = address(t, true);
    dali_frame tail = pair(instance, opcode);
    if (a < 0 || !tail.bits)
        return invalid;
    return dali_raw(24, ((uint32_t)(a + 1) << 16) | tail.data);
}

bool dali_repeat_required(dali_frame f) {
    if (f.bits != 16 || f.data > 65535)
        return false;
    uint8_t a = f.data >> 8, op = (uint8_t)f.data;
    if (a == DALI_INITIALISE || a == DALI_RANDOMISE)
        return true;
    if (!(a & 1) || (a >= 0xa0 && a < 0xfc))
        return false;
    return (op >= 0x20 && op <= 0x25) || (op >= 0x2a && op <= 0x30) ||
           (op >= 0x40 && op <= 0x81);
}

size_t dali_encode(dali_frame f, uint8_t *out, size_t capacity) {
    if (!out || !dali_raw(f.bits, f.data).bits || capacity < 2u * f.bits + 8u)
        return 0;
    size_t n = 0;
    for (int bit = f.bits; bit >= 0; --bit) {
        bool one = bit == f.bits || ((f.data >> bit) & 1);
        out[n++] = !one;
        out[n++] = one;
    }
    for (int i = 0; i < 6; ++i)
        out[n++] = 1;
    return n;
}

dali_frame dali_decode(const uint8_t *in, size_t count) {
    if (!in || (count != 24 && count != 40 && count != 56) || in[0] != 0 || in[1] != 1)
        return invalid;
    uint32_t data = 0;
    for (size_t i = 2; i < count - 6; i += 2) {
        if (in[i] > 1 || in[i + 1] > 1 || in[i] == in[i + 1])
            return invalid;
        data = (data << 1) | in[i + 1];
    }
    for (size_t i = count - 6; i < count; ++i)
        if (in[i] != 1)
            return invalid;
    return dali_raw((int)(count - 8) / 2, data);
}

uint32_t dali_offset_us(unsigned n) { return (1250UL * n + 1) / 3; }

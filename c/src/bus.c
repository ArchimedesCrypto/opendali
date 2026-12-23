#include "dali.h"

/* Unsigned elapsed times continue to work across a micros() wrap. */
static uint32_t elapsed(const dali_io *io, uint32_t start) {
    return io->micros(io->context) - start;
}

static dali_result transmit(const dali_io *io, const uint8_t *samples, size_t n,
                            uint32_t *origin, bool second) {
    uint32_t idle = io->micros(io->context);
    while (elapsed(io, idle) < 20000) {
        if (!io->read(io->context))
            return DALI_BUSY;
    }
    uint32_t start = io->micros(io->context);
    if (second && start - *origin >= 100000)
        return DALI_TIMING;
    *origin = start;
    /* Avoid 32-bit division before the first edge on 8-bit boards. The
     * rounded half-bit increments repeat every 1,250 microseconds. */
    uint32_t target = 0;
    uint8_t phase = 0;
    for (size_t i = 0; i <= n; ++i) {
        uint32_t actual;
        do {
            actual = elapsed(io, start);
        } while (actual < target);
        if (actual - target > 40) {
            io->drive(io->context, true);
            return DALI_TIMING;
        }
        if (i < n)
            io->drive(io->context, samples[i] != 0);
        target += phase == 1 ? 416 : 417;
        if (++phase == 3)
            phase = 0;
    }
    return DALI_OK;
}

/* Recover 1 or 2 half-bits per edge. Resynchronising on every edge avoids
 * accumulating phase error over the entire backward frame. */
static dali_result receive(const dali_io *io, uint8_t *reply) {
    uint32_t wait = io->micros(io->context);
    while (io->read(io->context)) {
        if (elapsed(io, wait) > 12000)
            return DALI_TIMEOUT;
    }
    uint32_t edge = io->micros(io->context);
    if (edge - wait < 1500)
        return DALI_FRAMING;
    bool high = false;
    uint8_t samples[24];
    size_t n = 0;
    for (;;) {
        bool level = io->read(io->context);
        uint32_t now = io->micros(io->context);
        uint32_t width = now - edge;
        if (level == high) {
            if (high && (n == 17 || n == 18)) {
                if (width >= (n == 17 ? 2867u : 2450u))
                    break;
            } else if (width > 1050)
                return DALI_FRAMING;
            continue;
        }
        if (n >= 18 || width < 280 || width > 1050 || (width > 570 && width < 660))
            return DALI_FRAMING;
        samples[n++] = high;
        if (width >= 660)
            samples[n++] = high;
        if (n > 18 || (n == 18 && !level))
            return DALI_FRAMING;
        high = level;
        edge = now;
    }
    while (n < sizeof samples)
        samples[n++] = 1;
    dali_frame decoded = dali_decode(samples, sizeof samples);
    if (!decoded.bits)
        return DALI_FRAMING;
    *reply = (uint8_t)decoded.data;
    return DALI_OK;
}

dali_result dali_transfer(const dali_io *io, dali_frame frame, dali_action action,
                          uint8_t *reply) {
    if (!io || !io->micros || !io->read || !io->drive || frame.bits == 8 ||
        (action != DALI_SEND && action != DALI_TWICE && action != DALI_QUERY) ||
        (action == DALI_QUERY && !reply))
        return DALI_INVALID;
    uint8_t samples[DALI_MAX_SAMPLES];
    size_t n = dali_encode(frame, samples, sizeof samples);
    if (!n)
        return DALI_INVALID;
    io->drive(io->context, true);
    uint32_t origin = 0;
    dali_result status = transmit(io, samples, n, &origin, false);
    if (status != DALI_OK)
        return status;
    if (action == DALI_TWICE)
        return transmit(io, samples, n, &origin, true);
    if (action == DALI_QUERY)
        return receive(io, reply);
    return DALI_OK;
}

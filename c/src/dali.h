#ifndef OPENDALI_DALI_H
#define OPENDALI_DALI_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* bits == 0 denotes a rejected construction. Always check before sending. */
typedef struct {
    uint32_t data;
    uint8_t bits;
} dali_frame;

typedef enum { DALI_SHORT, DALI_GROUP, DALI_UNADDRESSED, DALI_BROADCAST } dali_kind;
typedef struct {
    dali_kind kind;
    int index; /* zero for either broadcast */
} dali_target;

typedef enum {
    DALI_OFF = 0,
    DALI_UP,
    DALI_DOWN,
    DALI_STEP_UP,
    DALI_STEP_DOWN,
    DALI_RECALL_MAX,
    DALI_RECALL_MIN,
    DALI_STEP_DOWN_OFF,
    DALI_ON_STEP_UP,
    DALI_ENABLE_DAPC,
    DALI_LAST_ACTIVE,
    DALI_SCENE_0 = 0x10,
    DALI_RESET = 0x20,
    DALI_STORE_ACTUAL,
    DALI_SAVE,
    DALI_SET_MODE,
    DALI_RESET_MEMORY_BANK,
    DALI_IDENTIFY,
    DALI_SET_MAX = 0x2a,
    DALI_SET_MIN,
    DALI_SET_FAILURE,
    DALI_SET_POWER_ON,
    DALI_SET_FADE_TIME,
    DALI_SET_FADE_RATE,
    DALI_SET_EXTENDED_FADE,
    DALI_SET_SCENE_0 = 0x40,
    DALI_REMOVE_SCENE_0 = 0x50,
    DALI_ADD_GROUP_0 = 0x60,
    DALI_REMOVE_GROUP_0 = 0x70,
    DALI_SET_SHORT = 0x80,
    DALI_ENABLE_WRITE,
    DALI_QUERY_STATUS = 0x90,
    DALI_QUERY_PRESENT,
    DALI_QUERY_LAMP_FAILURE,
    DALI_QUERY_LAMP_ON,
    DALI_QUERY_LIMIT,
    DALI_QUERY_RESET,
    DALI_QUERY_MISSING,
    DALI_QUERY_VERSION,
    DALI_QUERY_DTR0,
    DALI_QUERY_TYPE,
    DALI_QUERY_MIN_PHYSICAL,
    DALI_QUERY_POWER_FAILURE,
    DALI_QUERY_DTR1,
    DALI_QUERY_DTR2,
    DALI_QUERY_MODE,
    DALI_QUERY_SOURCE_TYPE,
    DALI_QUERY_ACTUAL = 0xa0,
    DALI_QUERY_MAX,
    DALI_QUERY_MIN,
    DALI_QUERY_POWER_ON,
    DALI_QUERY_FAILURE,
    DALI_QUERY_FADE,
    DALI_QUERY_MANUFACTURER_MODE,
    DALI_QUERY_NEXT_TYPE,
    DALI_QUERY_EXTENDED_FADE = 0xa8,
    DALI_QUERY_GEAR_FAILURE = 0xaa,
    DALI_QUERY_SCENE_0 = 0xb0,
    DALI_QUERY_GROUPS_LOW = 0xc0,
    DALI_QUERY_GROUPS_HIGH,
    DALI_QUERY_RANDOM_H,
    DALI_QUERY_RANDOM_M,
    DALI_QUERY_RANDOM_L,
    DALI_READ_MEMORY,
    DALI_QUERY_EXTENDED_VERSION = 0xff
} dali_opcode;

typedef enum {
    DALI_TERMINATE = 0xa1,
    DALI_DTR0 = 0xa3,
    DALI_INITIALISE = 0xa5,
    DALI_RANDOMISE = 0xa7,
    DALI_COMPARE = 0xa9,
    DALI_WITHDRAW = 0xab,
    DALI_PING = 0xad,
    DALI_SEARCH_H = 0xb1,
    DALI_SEARCH_M = 0xb3,
    DALI_SEARCH_L = 0xb5,
    DALI_PROGRAM_SHORT = 0xb7,
    DALI_VERIFY_SHORT = 0xb9,
    DALI_QUERY_SHORT = 0xbb,
    DALI_ENABLE_TYPE = 0xc1,
    DALI_DTR1 = 0xc3,
    DALI_DTR2 = 0xc5,
    DALI_WRITE_MEMORY = 0xc7,
    DALI_WRITE_NO_REPLY = 0xc9
} dali_special_code;

#define DALI_MAX_SAMPLES 56
dali_frame dali_raw(int bits, uint32_t data);
dali_frame dali_level(dali_target target, int level);
dali_frame dali_command(dali_target target, int opcode);
dali_frame dali_scene(dali_target target, int scene);
dali_frame dali_special(int code, int parameter);
dali_frame dali_device(dali_target target, int instance, int opcode);
bool dali_repeat_required(dali_frame frame);
/* One sample per half-bit, 1 = released. Returns 0 on error. */
size_t dali_encode(dali_frame frame, uint8_t *samples, size_t capacity);
dali_frame dali_decode(const uint8_t *samples, size_t count);
uint32_t dali_offset_us(unsigned half_bits);

typedef struct {
    void *context;
    uint32_t (*micros)(void *);
    void (*drive)(void *, bool release);
    bool (*read)(void *); /* true when bus is high */
} dali_io;
typedef enum {
    DALI_OK,
    DALI_INVALID,
    DALI_BUSY,
    DALI_TIMING,
    DALI_TIMEOUT,
    DALI_FRAMING
} dali_result;
typedef enum { DALI_SEND, DALI_TWICE, DALI_QUERY } dali_action;
/* Blocking, single-controller only. TWICE sends a matched pair locally. */
dali_result dali_transfer(const dali_io *io, dali_frame frame, dali_action action,
                          uint8_t *reply);
#ifdef __cplusplus
}
#endif
#endif

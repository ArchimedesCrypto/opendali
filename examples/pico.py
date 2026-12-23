"""Standalone MicroPython for Raspberry Pi Pico. Call set_level(0, 160) at the REPL.

GP3 HIGH releases a dedicated isolated DALI transmitter, GP2 HIGH means idle.
"""

import time
from array import array


def words(short, level):
    if not isinstance(short, int) or not 0 <= short < 64:
        raise ValueError("expected short address 0..63")
    if not isinstance(level, int) or not 0 <= level <= 254:
        raise ValueError("expected arc level 0..254")
    # Start and 16 bits, followed by six released halves, left-aligned
    # in two FIFO words. Each pull supplies exactly 20 half-bits.
    packet = 1 << 16 | short << 9 | level
    encoded = 0
    for i in range(16, -1, -1):
        encoded = (encoded << 2) | (1 if packet >> i & 1 else 2)
    encoded = encoded << 6 | 63
    return array("I", [(encoded >> 20) << 12, (encoded & 0xFFFFF) << 12])


def init():
    import rp2
    from machine import Pin

    @rp2.asm_pio(
        out_init=rp2.PIO.OUT_HIGH,
        out_shiftdir=rp2.PIO.SHIFT_LEFT,
        autopull=True,
        pull_thresh=20,
    )
    def transmit():
        out(pins, 1)[9]  # noqa: F821  # 10 PIO clocks per half-bit

    sm = rp2.StateMachine(0, transmit, freq=24000, out_base=Pin(3))
    return sm, Pin(2, Pin.IN)


_hardware = None


def set_level(short, level):
    global _hardware
    wave = words(short, level)
    if _hardware is None:
        _hardware = init()
    sm, rx = _hardware
    start = time.ticks_us()
    while time.ticks_diff(time.ticks_us(), start) < 20000:
        if not rx.value():
            raise OSError("bus busy")
    # Preload the entire waveform before the state machine starts.
    sm.active(0)
    sm.put(wave)
    sm.active(1)
    time.sleep_ms(20)

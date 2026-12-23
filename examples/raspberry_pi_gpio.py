"""Write-only Pi GPIO example, for supported pigpio boards with a dedicated daemon.

BCM17 HIGH releases the isolated TX input, BCM27 HIGH means bus idle.
Use the USB example for replies, commissioning, KNX and Raspberry Pi 5.
"""

import argparse
import time

from opendali import Frame, Target

TX, RX = 17, 27


def pulses(frame: Frame, pin: int):
    """Return (set mask, clear mask, microseconds) for one hardware waveform."""
    if frame.bits not in (16, 24):
        raise ValueError("expected a forward frame")
    samples = frame.samples()
    if frame.twice:
        samples += bytes([1]) * 48 + samples
    mask = 1 << pin
    previous = 0
    for i, high in enumerate(samples, 1):
        deadline = (1250 * i + 1) // 3
        yield (mask, 0, deadline - previous) if high else (0, mask, deadline - previous)
        previous = deadline


def send(pi, pigpio, frame: Frame):
    if not pi.connected:
        raise OSError("pigpiod unavailable")
    if pi.wave_tx_busy():
        raise OSError("waveform engine in use")
    pi.write(TX, 1)
    pi.set_mode(RX, pigpio.INPUT)
    pi.wave_add_new()
    pi.wave_add_generic([pigpio.pulse(*p) for p in pulses(frame, TX)])
    wid = pi.wave_create()
    if wid < 0:
        raise OSError("wave creation failed")
    started = False
    try:
        start = time.monotonic()
        while time.monotonic() - start < 0.020:
            if pi.read(RX) != 1:
                raise OSError("bus busy")
        if pi.wave_send_once(wid) < 0:
            raise OSError("wave transmission failed")
        started = True
        while pi.wave_tx_busy():
            time.sleep(0.001)
        started = False
    finally:
        if started:
            pi.wave_tx_stop()
        pi.write(TX, 1)
        pi.wave_delete(wid)


def main():
    import pigpio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("short", type=int)
    parser.add_argument("level", type=int)
    args = parser.parse_args()
    frame = Target("short", args.short).level(args.level)
    pi = pigpio.pi("localhost")
    try:
        send(pi, pigpio, frame)
    finally:
        pi.stop()


if __name__ == "__main__":
    main()

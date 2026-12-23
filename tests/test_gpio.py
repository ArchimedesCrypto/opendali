import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest
from opendali import Target

EXAMPLES = Path(__file__).parents[1] / "examples"
pico = runpy.run_path(str(EXAMPLES / "pico.py"))
pi = runpy.run_path(str(EXAMPLES / "raspberry_pi_gpio.py"))


def test_pico_words():
    for n in range(64):
        for level in range(255):
            words = pico["words"](n, level)
            samples = bytes(
                (word >> bit) & 1 for word in words for bit in range(31, 11, -1)
            )
            assert samples == Target("short", n).level(level).samples()
    with pytest.raises(ValueError):
        pico["words"](0, 255)


def test_pigpio_timing():
    for f in (
        Target("group", 4).scene(6),
        Target("short", 1).command(0x25),
        Target("group", 31).device(0xFE, 0x90),
    ):
        pulses = list(pi["pulses"](f, 17))
        samples = bytes(int(bool(on)) for on, _, _ in pulses)
        want = f.samples()
        if f.twice:
            want += b"\x01" * 48 + want
        assert samples == want
        assert sum(p[2] for p in pulses) == round(len(want) * 1250 / 3)
        assert all(on ^ off == 1 << 17 and dt in (416, 417) for on, off, dt in pulses)


def test_gpio_busy():
    daemon = Mock()
    daemon.wave_tx_busy.return_value = False
    daemon.wave_create.return_value = 2
    daemon.read.return_value = 0
    with pytest.raises(OSError, match="busy"):
        pi["send"](daemon, Mock(), Target("short", 0).level(13))
    daemon.wave_send_once.assert_not_called()
    daemon.wave_delete.assert_called_with(2)

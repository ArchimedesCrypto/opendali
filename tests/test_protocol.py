from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from opendali import (
    BusError,
    Command,
    Controller,
    Event,
    Frame,
    SerialBus,
    Special,
    Target,
    special,
)
from opendali.sim import Gear, SimBus


def test_vectors():
    rows = Path(__file__).with_name("vectors.txt").read_text().splitlines()
    for row in rows:
        op, kind, index, a, b, word, wave = row.split()
        a, b = int(a), int(b)
        if op == "reply":
            frame = Frame(8, a)
        elif op == "special":
            frame = special(a, b)
        else:
            target = Target(kind, int(index))
            frame = target.device(a, b) if op == "device" else getattr(target, op)(a)
        assert str(frame) == word
        assert frame.samples() == bytes(map(int, wave))
        assert Frame.decode(frame.samples()) == frame
        for i in range(len(wave)):
            corrupt = bytearray(frame.samples())
            corrupt[i] ^= 1
            with pytest.raises(ValueError):
                Frame.decode(bytes(corrupt))


@pytest.mark.parametrize(
    "bad",
    [
        lambda: Frame(8, 256),
        lambda: Frame(16, -1),
        lambda: Frame(17, 1),
        lambda: Frame(8, 1).request(),
        lambda: Frame.decode(b""),
        lambda: Target.parse("group:16").level(0),
        lambda: Target.parse("short:64"),
        lambda: Target.parse("short:-1"),
        lambda: Target("broadcast", 1),
        lambda: Target("short", True),
        lambda: Target("group", 32),
        lambda: Target("short", 0).scene(16),
        lambda: Target("short", 0).level(255),
        lambda: Target("short", 0).device(256, 1),
        lambda: special(0xAF),
        lambda: special(Special.INITIALISE).request(True),
        lambda: Event.decode(Frame(24, 0xC08000)),
        lambda: Event.decode(Frame(24, 0x010000)),
    ],
)
def test_reject(bad):
    with pytest.raises(ValueError):
        bad()


def test_event_schemes():
    for scheme, upper in enumerate([31, 63, 63, 31, 31]):
        for source in (0, upper):
            event = Event(scheme, source, 31, 1023)
            assert Event.decode(event.frame()) == event
    assert Event(2, 3, 4, 5).frame() == Frame(24, 0x069005)


def test_repeated_configuration_ranges():
    for op in range(256):
        expected = 0x20 <= op <= 0x25 or 0x2A <= op <= 0x30 or 0x40 <= op <= 0x81
        for target in (
            Target("short", 63),
            Target("group", 15),
            Target("broadcast"),
            Target("unaddressed"),
        ):
            assert target.command(op).twice == expected
            assert not Frame(16, target.address() << 8 | op).twice
    assert not special(Special.PING).twice


def test_configuration():
    lamp = Target.parse("short:1")
    gear = Gear(1)
    bus = SimBus(gear)
    ctl = Controller(bus)
    ctl.membership(lamp, 15, add=True)
    ctl.store_scene(lamp, 8, 171)
    ctl.send(Target("group", 15).scene(8))
    assert ctl.query(lamp.command(Command.QUERY_ACTUAL)) == 171
    assert ctl.query(lamp.command(Command.QUERY_GROUPS_HIGH)) == 128
    assert bus.requests[:4] == [b"R036F\n", b"WA3AB\n", b"R0348\n", b"W9F18\n"]
    ctl.membership(lamp, 15, add=False)
    assert gear.groups == set()
    assert ctl.scan() == [1]
    assert ctl.query(Target("short", 2).command(Command.QUERY_ACTUAL)) is None
    with pytest.raises(BusError):
        Controller(SimBus(gear, Gear(3))).query(
            Target("broadcast").command(Command.QUERY_ACTUAL)
        )


def test_dt8():
    bus = Mock()
    Controller(bus).colour_temperature(Target("group", 1), 4000)
    assert [str(c.args[0]) for c in bus.exchange.call_args_list] == [
        "A3FA",
        "C300",
        "C108",
        "83E7",
        "C108",
        "83E2",
    ]


def test_dt8_xy_and_validation():
    bus = Mock()
    ctl = Controller(bus)
    lamp = Target("short", 0)
    with pytest.raises(ValueError):
        ctl.xy(lamp, 0, 65535)
    with pytest.raises(ValueError):
        ctl.rgb(lamp, 0, 255, 0)
    bus.exchange.assert_not_called()
    ctl.xy(lamp, 0x1234, 0x4000)
    assert [str(c.args[0]) for c in bus.exchange.call_args_list] == [
        "A334",
        "C312",
        "C108",
        "01E0",
        "A300",
        "C340",
        "C108",
        "01E1",
        "C108",
        "01E2",
    ]


def test_read_memory_and_groups():
    bus = SimBus(Gear(0, groups={0, 4, 15}, memory={(2, 254): 0, (2, 255): 255}))
    ctl = Controller(bus)
    lamp = Target("short")
    assert ctl.groups(lamp) == {0, 4, 15}
    assert ctl.read_memory(lamp, 2, 254, 2) == bytes([0, 255])
    assert bus.requests[-5:] == [
        b"WC302\n",
        b"WA3FE\n",
        b"Q01C5\n",
        b"WA3FF\n",
        b"Q01C5\n",
    ]
    with pytest.raises(ValueError):
        ctl.read_memory(lamp, 2, 255, 2)
    with pytest.raises(BusError):
        ctl.read_memory(lamp, 3, 0)
    with pytest.raises(BusError):
        ctl.groups(Target("short", 1))


def test_commission_preserves_existing():
    bus = SimBus(
        Gear(None, 0xFFFFFF), Gear(4, 0x000001), Gear(None, 0xFF01), Gear(None, 0)
    )
    ctl = Controller(bus)
    delay = Mock()
    assert ctl.commission([0, 63, 5, 6], sleep=delay) == {0: 0, 63: 0xFF01, 5: 0xFFFFFF}
    delay.assert_called_once_with(0.12)
    assert [g.short for g in bus.gear] == [5, 4, 63, 0]
    assert not any(g.active for g in bus.gear)
    assert bus.requests[4:7] == [b"WA100\n", b"RA5FF\n", b"RA700\n"]
    assert bus.requests[-1] == b"WA100\n"
    with pytest.raises(BusError):
        ctl.commission([4])
    with pytest.raises(ValueError):
        ctl.commission([1, 1])


def test_terminate_on_failure():
    class Broken(SimBus):
        def exchange(self, frame, query=False):
            if frame.data >> 8 == Special.VERIFY_SHORT:
                return None
            return super().exchange(frame, query)

    bus = Broken(Gear(None, 0xABC123))
    with pytest.raises(BusError, match="verify"):
        Controller(bus).commission([1], sleep=lambda _: None)
    assert bus.requests[-1] == b"WA100\n"
    assert not bus.gear[0].active


@pytest.mark.parametrize("response", [b"\n", b"NONE\n", b"OK", b"", b"ERR BUSY\r\n"])
def test_serial_rejects_bad_write(response):
    with patch("serial.Serial") as serial:
        port = serial.return_value
        port.write.side_effect = len
        port.read_until.side_effect = [b"OpenDALI/1\r\n", response]
        with SerialBus("fake", 0) as bus:
            with pytest.raises(BusError):
                bus.exchange(Target("short").level(1))
        port.close.assert_called()

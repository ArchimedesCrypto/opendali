import asyncio
from pathlib import Path

import pytest
from opendali import Controller, Target
from opendali.knx import SCALING, Gateway, Mapping, load_mappings
from opendali.sim import Gear, SimBus
from xknx import XKNX
from xknx.dpt import DPTArray, DPTBinary
from xknx.telegram import GroupAddress, Telegram, TelegramDirection
from xknx.telegram.apci import GroupValueRead, GroupValueResponse, GroupValueWrite


def gateway(bus):
    return Gateway(
        Controller(bus), load_mappings(Path(__file__).parents[1] / "examples/knx.json")
    )


def incoming(address, payload):
    return Telegram(
        destination_address=GroupAddress(address),
        direction=TelegramDirection.INCOMING,
        payload=payload,
    )


async def exercise(bus):
    gw = gateway(bus)
    knx = XKNX()
    for address, raw, expected in [
        ("1/1/1", b"\x00\x81", DPTBinary(1)),
        ("1/1/1", b"\x00\x80", DPTBinary(0)),
        ("1/1/2", b"\x00\x80\xff", DPTArray([255])),
        ("1/1/2", b"\x00\x80\x40", DPTArray([64])),
    ]:
        gw.receive(incoming(address, GroupValueWrite.from_knx(raw)))
        gw.receive(incoming(address, GroupValueRead()))
        await asyncio.wait_for(gw.step(knx), 2)
        await asyncio.wait_for(gw.step(knx), 2)
        response = knx.telegrams.get_nowait()
        assert str(response.destination_address) == address
        assert isinstance(response.payload, GroupValueResponse)
        assert response.payload.value == expected
        gw.receive(response)
        assert gw.queue.empty()


def test_knx_reads_writes():
    bus = SimBus(Gear(0))
    asyncio.run(exercise(bus))
    assert bus.requests[::2] == [b"W0105\n", b"W0100\n", b"W00FE\n", b"W0040\n"]


def test_scene_and_invalid_telegrams():
    gw = gateway(SimBus(Gear(0)))
    gw.receive(incoming("1/2/2", GroupValueWrite(DPTArray([15]))))
    assert str(gw.queue.get_nowait()[1]) == "871F"
    for addr, payload in [
        ("1/2/2", GroupValueWrite(DPTArray([16]))),
        ("1/2/1", GroupValueRead()),
        ("1/1/2", GroupValueWrite(DPTBinary(1))),
        ("1/1/2", GroupValueWrite(DPTArray([1, 2]))),
        ("1/1/1", GroupValueWrite(DPTBinary(2))),
        ("1/1/1", GroupValueResponse(DPTBinary(1))),
        ("1/7/7", GroupValueWrite(DPTBinary(1))),
    ]:
        gw.receive(incoming(addr, payload))
    gw.receive(
        Telegram(
            destination_address=GroupAddress("1/1/1"),
            payload=GroupValueWrite(DPTBinary(1)),
        )
    )
    assert gw.queue.empty()


def test_relative():
    async def run():
        bus = SimBus(Gear(0, level=100))
        gw = gateway(bus)
        knx = XKNX()
        for raw, expected in [
            (10, 227),
            (3, 163),
            (1, 0),
            (9, 254),
            (8, 254),
            (0, 254),
        ]:
            gw.receive(incoming("1/1/3", GroupValueWrite(DPTBinary(raw))))
            await asyncio.wait_for(gw.step(knx), 1)
            assert bus.gear[0].level == expected
        assert bus.requests[-2:] == [b"W00FF\n", b"W00FF\n"]
        gw.receive(incoming("1/1/3", GroupValueRead()))
        gw.receive(incoming("1/1/3", GroupValueWrite(DPTBinary(16))))
        assert gw.queue.empty()

    asyncio.run(run())


def test_colour_writes():
    async def run():
        from unittest.mock import Mock

        bus = Mock()
        gw = gateway(bus)
        knx = XKNX()
        for address, raw in [("1/1/4", "00800FA0"), ("1/1/5", "0080FF8000")]:
            gw.receive(incoming(address, GroupValueWrite.from_knx(bytes.fromhex(raw))))
            await asyncio.wait_for(gw.step(knx), 1)
        assert [str(c.args[0]) for c in bus.exchange.call_args_list] == [
            "A3FA",
            "C300",
            "C108",
            "03E7",
            "C108",
            "03E2",
            "A3FE",
            "C37F",
            "C500",
            "C108",
            "05EB",
            "C108",
            "05E2",
        ]
        for address, raw in [("1/1/4", [0, 0]), ("1/1/5", [255]), ("1/1/4", [1])]:
            gw.receive(incoming(address, GroupValueWrite(DPTArray(raw))))
        assert gw.queue.empty()

    asyncio.run(run())


def test_scaling():
    mapping = Mapping(Target("short"), SCALING)
    codes = [mapping.write(DPTArray([i])).data for i in range(256)]
    assert sorted(codes) == codes and set(codes) == set(range(255))
    for i in range(255):
        assert mapping.write(DPTArray(mapping.feedback(i))).data == i


@pytest.mark.parametrize(
    "bad",
    [
        "{}",
        '{"1/1/1":1,"1/1/1":2}',
        '{"32/0/0":{"target":"short:0","dpt":"1.001"}}',
        '{"1/1/1":{"target":"group:16","dpt":"1.001"}}',
        '{"1/1/1":{"target":"broadcast","dpt":"3.007"}}',
    ],
)
def test_mapping_validation(tmp_path, bad):
    path = tmp_path / "map.json"
    path.write_text(bad)
    with pytest.raises(ValueError):
        load_mappings(path)

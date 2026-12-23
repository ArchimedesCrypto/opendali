"""KNXnet/IP to DALI gateway. Run with the 'knx' optional dependencies."""

import argparse
import asyncio
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from xknx import XKNX
from xknx.dpt import DPTArray, DPTBinary
from xknx.io import ConnectionConfig, ConnectionType
from xknx.telegram import GroupAddress, Telegram, TelegramDirection
from xknx.telegram.apci import GroupValueRead, GroupValueWrite
from xknx.tools import group_value_response

from .controller import Controller, SerialBus
from .frames import Command, Frame, Target, checked

LOG = logging.getLogger(__name__)
SWITCH = "1.001"
RELATIVE = "3.007"
SCALING = "5.001"
SCENE = "17.001"
TEMPERATURE = "7.600"
RGB = "232.600"


@dataclass(frozen=True)
class Relative:
    delta: int


@dataclass(frozen=True)
class Temperature:
    kelvin: int


@dataclass(frozen=True)
class Colour:
    channels: tuple[int, int, int]


Write = Frame | Relative | Temperature | Colour


def scale(raw: int) -> int:
    """KNX 255 corresponds to the highest DALI code 254, never MASK."""
    return (checked(raw) * 254 + 127) // 255


@dataclass(frozen=True)
class Mapping:
    target: Target
    dpt: str

    def __post_init__(self):
        self.target.address()
        if self.dpt == RELATIVE and self.target.kind != "short":
            raise ValueError("relative dimming requires a short address")
        if self.dpt not in (SWITCH, RELATIVE, SCALING, SCENE, TEMPERATURE, RGB):
            raise ValueError(f"unsupported DPT {self.dpt}")

    def write(self, value: DPTBinary | DPTArray) -> Write:
        if self.dpt == TEMPERATURE:
            if not isinstance(value, DPTArray) or len(value.value) != 2:
                raise ValueError("expected two colour temperature bytes")
            kelvin = int.from_bytes(value.value, "big")
            if kelvin < 16:
                raise ValueError("unencodable colour temperature")
            return Temperature(kelvin)
        if self.dpt == RGB:
            if not isinstance(value, DPTArray) or len(value.value) != 3:
                raise ValueError("expected three RGB bytes")
            red, green, blue = value.value
            return Colour((scale(red), scale(green), scale(blue)))
        if self.dpt == RELATIVE:
            if not isinstance(value, DPTBinary) or not 0 <= value.value <= 15:
                raise ValueError("expected a four-bit relative dimming command")
            step = value.value & 7
            if step == 0:
                return Relative(0)
            divisor = 1 << (step - 1)
            delta = (254 + divisor // 2) // divisor
            return Relative(delta if value.value & 8 else -delta)
        if self.dpt == SWITCH:
            if not isinstance(value, DPTBinary) or value.value not in (0, 1):
                raise ValueError("expected a one-bit switch")
            return self.target.command(
                Command.RECALL_MAX if value.value else Command.OFF
            )
        if not isinstance(value, DPTArray) or len(value.value) != 1:
            raise ValueError("expected one data byte")
        raw = checked(value.value[0])
        if self.dpt == SCENE:
            return self.target.scene(raw)
        return self.target.level(scale(raw))

    def feedback(self, level: int) -> bool | list[int]:
        checked(level, 254)
        if self.dpt == SWITCH:
            return bool(level)
        if self.dpt == SCALING:
            return [(level * 255 + 127) // 254]
        raise ValueError("DPT has no actual level representation")


def load_mappings(path: Path) -> dict[str, Mapping]:
    def unique(pairs):
        obj = {}
        for key, val in pairs:
            if key in obj:
                raise ValueError(f"duplicate key {key}")
            obj[key] = val
        return obj

    items = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(items, dict) or not items:
        raise ValueError("expected a non-empty group address object")
    result = {}
    for address, item in items.items():
        if not re.fullmatch(r"[0-9]{1,2}/[0-7]/[0-9]{1,3}", address):
            raise ValueError(f"expected a three-level KNX group address, got {address}")
        main, middle, sub = map(int, address.split("/"))
        if (
            main > 31
            or sub > 255
            or address == "0/0/0"
            or address != f"{main}/{middle}/{sub}"
        ):
            raise ValueError(f"invalid or non-canonical group address {address}")
        if (
            not isinstance(item, dict)
            or set(item) != {"target", "dpt"}
            or not isinstance(item["target"], str)
        ):
            raise ValueError(f"invalid mapping for {address}")
        result[address] = Mapping(Target.parse(item["target"]), item["dpt"])
    return result


class Gateway:
    """Keep blocking DALI I/O off XKNX's event loop. Order telegrams on one queue."""

    def __init__(self, controller: Controller, mappings: dict[str, Mapping]):
        self.controller = controller
        self.mappings = mappings
        self.queue: asyncio.Queue[tuple[str, Write | None]] = asyncio.Queue(maxsize=64)

    def receive(self, telegram: Telegram) -> None:
        if telegram.direction != TelegramDirection.INCOMING or not isinstance(
            telegram.destination_address, GroupAddress
        ):
            return
        address = str(telegram.destination_address)
        mapping = self.mappings.get(address)
        if mapping is None:
            return
        try:
            if isinstance(telegram.payload, GroupValueWrite):
                frame = mapping.write(telegram.payload.value)
            elif (
                isinstance(telegram.payload, GroupValueRead)
                and mapping.target.kind == "short"
                and mapping.dpt in (SWITCH, SCALING)
            ):
                frame = None
            else:
                return
            self.queue.put_nowait((address, frame))
        except ValueError as error:
            LOG.warning("Ignored write to %s (%s)", address, error)
        except asyncio.QueueFull:
            LOG.warning("DALI queue full, dropped telegram to %s", address)

    async def step(self, knx: XKNX) -> None:
        address, frame = await self.queue.get()
        try:
            mapping = self.mappings[address]
            if isinstance(frame, Temperature):
                await asyncio.to_thread(
                    self.controller.colour_temperature, mapping.target, frame.kelvin
                )
            elif isinstance(frame, Colour):
                await asyncio.to_thread(
                    self.controller.rgb, mapping.target, *frame.channels
                )
            elif isinstance(frame, Relative):
                await asyncio.to_thread(
                    self.controller.relative, mapping.target, frame.delta
                )
            elif frame is not None:
                await asyncio.to_thread(self.controller.send, frame)
            else:
                level = await asyncio.to_thread(
                    self.controller.query, mapping.target.command(Command.QUERY_ACTUAL)
                )
                if level is not None and level != 255:
                    group_value_response(knx, address, mapping.feedback(level))
        except (OSError, ValueError) as error:
            LOG.error("Failed DALI transaction for %s (%s)", address, error)
        finally:
            self.queue.task_done()

    async def run(self, connection: ConnectionConfig) -> None:
        async with XKNX(
            connection_config=connection, telegram_received_cb=self.receive
        ) as knx:
            while True:
                await self.step(knx)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mappings", type=Path)
    parser.add_argument("--port", required=True, help="OpenDALI serial port")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--gateway", help="KNXnet/IP tunneling gateway IP")
    mode.add_argument(
        "--routing", metavar="INDIVIDUAL_ADDRESS", help="KNX routing source address"
    )
    parser.add_argument("--local-ip", help="local interface for KNXnet/IP")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        mappings = load_mappings(args.mappings)
        conn = ConnectionConfig(
            connection_type=ConnectionType.TUNNELING
            if args.gateway
            else ConnectionType.ROUTING,
            gateway_ip=args.gateway,
            individual_address=args.routing,
            local_ip=args.local_ip,
        )
        with SerialBus(args.port) as bus:
            asyncio.run(Gateway(Controller(bus), mappings).run(conn))
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

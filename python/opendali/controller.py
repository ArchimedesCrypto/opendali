"""Serialize controller operations, including DTR sequences and commissioning."""

from __future__ import annotations

import re
import time
from threading import RLock
from typing import Callable, Iterable, Protocol

from .frames import Command, Frame, Special, Target, checked, special


class BusError(OSError):
    """Bus, bridge or transaction failure. A missing DALI reply instead returns None."""


class Transport(Protocol):
    def exchange(self, frame: Frame, query: bool = False) -> int | None:
        """Emit a frame or matched pair. Return an optional backward byte."""
        ...


class SerialBus:
    """Use the SerialBridge sketch with a single owner of the port."""

    def __init__(self, port: str, boot_delay: float = 2.0):
        try:
            import serial
        except ModuleNotFoundError as exc:
            raise BusError(
                "install the serial extra with pip install '.[serial]'"
            ) from exc

        self._port = serial.Serial(port, 115200, timeout=1, write_timeout=1)
        self._lock = RLock()
        try:
            time.sleep(boot_delay)
            self._port.reset_input_buffer()
            if self._line(b"?\n") != b"OpenDALI/1":
                raise BusError("expected OpenDALI/1 serial bridge")
        except BaseException:
            self.close()
            raise

    def close(self):
        self._port.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _line(self, request: bytes) -> bytes:
        try:
            if self._port.write(request) != len(request):
                raise BusError("short serial write")
            response = self._port.read_until(b"\n", 32)
            if not response.endswith(b"\n"):
                raise BusError("incomplete serial reply, reopen bridge")
            return response.removesuffix(b"\n").removesuffix(b"\r")
        except OSError:
            self.close()
            raise

    def exchange(self, frame: Frame, query: bool = False) -> int | None:
        with self._lock:
            response = self._line(frame.request(query))
            if response.startswith(b"ERR "):
                raise BusError(response.decode("ascii", "replace"))
            if not query and response == b"OK" or query and response == b"NONE":
                return None
            if query and re.fullmatch(rb"[0-9A-F]{2}", response):
                return int(response, 16)
            self.close()
            raise BusError(f"unexpected serial reply {response!r}, reopen bridge")


class Controller:
    """Keep one Controller per transport to protect multi-frame sequences."""

    def __init__(self, bus: Transport):
        self.bus = bus
        self._lock = RLock()

    def send(self, frame: Frame) -> None:
        with self._lock:
            self.bus.exchange(frame)

    def query(self, frame: Frame) -> int | None:
        with self._lock:
            return self.bus.exchange(frame, query=True)

    def scan(self) -> list[int]:
        with self._lock:
            return [
                i
                for i in range(64)
                if self.query(Target("short", i).command(Command.QUERY_PRESENT)) == 255
            ]

    def relative(self, target: Target, delta: int) -> None:
        """Adjust one gear by a signed arc-code delta, or stop a fade at zero."""
        if target.kind != "short" or type(delta) is not int or abs(delta) > 254:
            raise ValueError("expected a short address and delta in -254..254")
        with self._lock:
            if not delta:
                self.send(target.stop_fade())
                return
            level = self.query(target.command(Command.QUERY_ACTUAL))
            if level is None or level == 255:
                raise BusError("no actual level for relative dimming")
            self.send(target.level(max(0, min(254, level + delta))))

    def configure(self, target: Target, opcode: int, value: int) -> None:
        """Load DTR0 and send a configuration using it."""
        frame = target.command(opcode)
        if opcode != Command.SET_MODE and not (
            0x2A <= opcode <= 0x30 or 0x40 <= opcode <= 0x4F
        ):
            raise ValueError("expected a DTR0-based configuration command")
        with self._lock:
            self.send(special(Special.DTR0, value))
            self.send(frame)

    def store_scene(self, target: Target, scene: int, level: int) -> None:
        self.configure(
            target, Command.SET_SCENE_0 + checked(scene, 15), checked(level, 254)
        )

    def membership(self, target: Target, group: int, *, add: bool) -> None:
        op = Command.ADD_GROUP_0 if add else Command.REMOVE_GROUP_0
        self.send(target.command(op + checked(group, 15)))

    def groups(self, target: Target) -> set[int]:
        """Read both group membership bytes from an individual fixture."""
        if target.kind != "short":
            raise ValueError("group discovery requires a short address")
        with self._lock:
            lo = self.query(target.command(Command.QUERY_GROUPS_LOW))
            hi = self.query(target.command(Command.QUERY_GROUPS_HIGH))
        if lo is None or hi is None:
            raise BusError("incomplete group membership reply")
        mask = lo | (hi << 8)
        return {group for group in range(16) if mask & (1 << group)}

    def read_memory(
        self, target: Target, bank: int, offset: int, count: int = 1
    ) -> bytes:
        """Read a contiguous region of one memory bank. Require a reply at each location."""
        if (
            target.kind != "short"
            or not checked(count, 256)
            or checked(offset) + count > 256
        ):
            raise ValueError(
                "expected one short address and a nonempty range in one bank"
            )
        data = bytearray()
        with self._lock:
            self.send(special(Special.DTR1, bank))
            for location in range(offset, offset + count):
                self.send(special(Special.DTR0, location))
                value = self.query(target.command(Command.READ_MEMORY))
                if value is None:
                    raise BusError(
                        f"no memory reply at bank {bank} location {location}"
                    )
                data.append(value)
        return bytes(data)

    def _dt8(self, target: Target, *commands: tuple[int, bytes]) -> None:
        registers = (Special.DTR0, Special.DTR1, Special.DTR2)
        sequence = []
        for op, values in (*commands, (0xE2, b"")):
            sequence.extend(special(reg, v) for reg, v in zip(registers, values))
            sequence.extend((special(Special.ENABLE_TYPE, 8), target.command(op)))
        with self._lock:
            for frame in sequence:
                self.send(frame)

    def rgb(self, target: Target, red: int, green: int, blue: int) -> None:
        """DT8 RGB channel levels, 0..254. Leaves WAF channels unchanged."""
        channels = bytes(checked(c, 254) for c in (red, green, blue))
        self._dt8(target, (0xEB, channels))

    def xy(self, target: Target, x: int, y: int) -> None:
        """DT8 x and y in raw 16-bit coordinate units, excluding MASK."""
        self._dt8(
            target,
            (0xE0, checked(x, 65534).to_bytes(2, "little")),
            (0xE1, checked(y, 65534).to_bytes(2, "little")),
        )

    def colour_temperature(self, target: Target, kelvin: int) -> None:
        """Set a DT8 Tc fixture's temporary colour temperature and activate it."""
        checked(kelvin, 1_000_000)
        if kelvin < 16:
            raise ValueError("kelvin outside encodable mirek range")
        mirek = (1_000_000 + kelvin // 2) // kelvin
        self._dt8(target, (0xE7, mirek.to_bytes(2, "little")))

    def _search(self, address: int) -> bool:
        for code, shift in (
            (Special.SEARCH_H, 16),
            (Special.SEARCH_M, 8),
            (Special.SEARCH_L, 0),
        ):
            self.send(special(code, (address >> shift) & 255))
        response = self.query(special(Special.COMPARE))
        if response not in (None, 255):
            raise BusError("unexpected COMPARE reply")
        return response == 255

    def commission(
        self, available: Iterable[int], *, sleep: Callable[[float], None] = time.sleep
    ) -> dict[int, int]:
        """Assign only unaddressed gear to explicitly reserved free addresses.

        Returns {short: random_address}. Failures can leave earlier assignments in
        effect. Re-scan before restarting. Use on an isolated line.
        """
        slots = [checked(i, 63) for i in available]
        if not slots or len(set(slots)) != len(slots):
            raise ValueError("provide distinct reserved short addresses")
        assigned = {}
        with self._lock:
            for slot in slots:
                if (
                    self.query(Target("short", slot).command(Command.QUERY_PRESENT))
                    is not None
                ):
                    raise BusError(f"short address {slot} already occupied")
            self.send(special(Special.TERMINATE))
            try:
                self.send(special(Special.INITIALISE, 255))
                self.send(special(Special.RANDOMISE))
                sleep(0.12)
                for slot in slots:
                    low, high = 0, 0xFFFFFF
                    if not self._search(high):
                        break
                    while low < high:
                        mid = (low + high) // 2
                        if self._search(mid):
                            high = mid
                        else:
                            low = mid + 1
                    # The last midpoint need not equal the selected address.
                    if not self._search(low):
                        raise BusError("gear disappeared during selection")
                    encoded = slot * 2 + 1
                    self.send(special(Special.PROGRAM_SHORT, encoded))
                    if self.query(special(Special.VERIFY_SHORT, encoded)) != 255:
                        raise BusError(f"could not verify short address {slot}")
                    assigned[slot] = low
                    self.send(special(Special.WITHDRAW))
            finally:
                self.send(special(Special.TERMINATE))
        return assigned

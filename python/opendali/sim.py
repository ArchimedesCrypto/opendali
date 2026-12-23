"""Deterministic, transaction-level gear model for offline tests."""

from dataclasses import dataclass, field

from .controller import BusError
from .frames import Command, Frame, Special, checked


@dataclass
class Gear:
    short: int | None
    random_address: int = 0
    level: int = 0
    groups: set[int] = field(default_factory=set)
    scenes: dict[int, int] = field(default_factory=dict)
    active: bool = False
    maximum: int = 254
    minimum: int = 1
    dtr0: int = 0
    dtr1: int = 0
    memory: dict[tuple[int, int], int] = field(default_factory=dict)

    def __post_init__(self):
        if self.short is not None:
            checked(self.short, 63)
        checked(self.random_address, 0xFFFFFF)
        checked(self.level, 254)
        for group in self.groups:
            checked(group, 15)

    def matches(self, address: int) -> bool:
        if address < 128:
            return self.short == address >> 1
        if address < 160:
            return address >> 1 & 15 in self.groups
        return address >= 254 or (address >= 252 and self.short is None)

    def apply(self, address: int, op: int) -> int | None:
        if not address & 1:
            if op != 255:
                self.level = min(max(op, self.minimum), self.maximum) if op else 0
        elif op == Command.OFF:
            self.level = 0
        elif op == Command.RECALL_MAX:
            self.level = self.maximum
        elif op == Command.RECALL_MIN:
            self.level = self.minimum
        elif 0x10 <= op <= 0x1F:
            self.level = self.scenes.get(op & 15, self.level)
        elif op == Command.SET_MAX:
            self.maximum = self.dtr0
        elif op == Command.SET_MIN:
            self.minimum = self.dtr0
        elif 0x40 <= op <= 0x4F:
            self.scenes[op & 15] = self.dtr0
        elif 0x50 <= op <= 0x5F:
            self.scenes.pop(op & 15, None)
        elif 0x60 <= op <= 0x6F:
            self.groups.add(op & 15)
        elif 0x70 <= op <= 0x7F:
            self.groups.discard(op & 15)
        elif op == Command.QUERY_PRESENT:
            return 255
        elif op == Command.QUERY_STATUS:
            return 4 if self.level else 0
        elif op == Command.QUERY_ACTUAL:
            return self.level
        elif op == Command.QUERY_MAX:
            return self.maximum
        elif op == Command.QUERY_MIN:
            return self.minimum
        elif op == Command.QUERY_DTR0:
            return self.dtr0
        elif op == Command.QUERY_DTR1:
            return self.dtr1
        elif op == Command.READ_MEMORY:
            data = self.memory.get((self.dtr1, self.dtr0))
            self.dtr0 = min(255, self.dtr0 + 1)
            return data
        elif 0xB0 <= op <= 0xBF:
            return self.scenes.get(op & 15, 255)
        elif op in (Command.QUERY_GROUPS_LOW, Command.QUERY_GROUPS_HIGH):
            return sum(1 << i for i in self.groups) >> (8 * (op - 0xC0)) & 255
        else:
            raise NotImplementedError(f"simulated command {op:02X}")
        return None


class SimBus:
    def __init__(self, *gear: Gear):
        self.gear = gear
        self.search = 0xFFFFFF
        self.requests: list[bytes] = []

    def exchange(self, frame: Frame, query: bool = False) -> int | None:
        self.requests.append(frame.request(query))
        if frame.bits != 16:
            raise NotImplementedError("simulator models 16-bit gear commands")
        address, op = divmod(frame.data, 256)
        if 0xA0 <= address < 0xFC:
            result = self._special(address, op)
        else:
            replies = {g.apply(address, op) for g in self.gear if g.matches(address)}
            replies.discard(None)
            if len(replies) > 1:
                raise BusError("conflicting backward frames")
            result = replies.pop() if replies else None
        return result if query else None

    def _special(self, code: int, param: int) -> int | None:
        if code == Special.DTR0:
            for g in self.gear:
                g.dtr0 = param
        elif code == Special.DTR1:
            for g in self.gear:
                g.dtr1 = param
        elif code in (Special.TERMINATE, Special.INITIALISE):
            for g in self.gear:
                g.active = code == Special.INITIALISE and (
                    param == 0
                    or (g.short is None and param == 255)
                    or (g.short is not None and param == g.short * 2 + 1)
                )
        elif code == Special.RANDOMISE:
            pass  # preassigned random addresses make tests reproducible
        elif code in (Special.SEARCH_H, Special.SEARCH_M, Special.SEARCH_L):
            shift = (Special.SEARCH_L - code) * 4
            self.search = (self.search & ~(255 << shift)) | (param << shift)
        elif code == Special.COMPARE:
            if any(g.active and g.random_address <= self.search for g in self.gear):
                return 255
        elif code in (Special.PROGRAM_SHORT, Special.WITHDRAW, Special.VERIFY_SHORT):
            for g in self.gear:
                if g.active and g.random_address == self.search:
                    if code == Special.PROGRAM_SHORT:
                        g.short = param >> 1
                    elif code == Special.WITHDRAW:
                        g.active = False
                    elif g.short == param >> 1:
                        return 255
        else:
            raise NotImplementedError(f"simulated special {code:02X}")
        return None

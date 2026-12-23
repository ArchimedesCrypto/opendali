"""DALI frame construction and normalized Manchester encoding."""

from dataclasses import dataclass
from enum import IntEnum


def checked(value: int, maximum: int = 255) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 <= value <= maximum
    ):
        raise ValueError(f"expected integer in 0..{maximum}, got {value!r}")
    return value


class Command(IntEnum):
    OFF = 0
    UP = 1
    DOWN = 2
    STEP_UP = 3
    STEP_DOWN = 4
    RECALL_MAX = 5
    RECALL_MIN = 6
    STEP_DOWN_OFF = 7
    ON_STEP_UP = 8
    ENABLE_DAPC = 9
    LAST_ACTIVE = 10
    GO_TO_SCENE_0 = 0x10
    RESET = 0x20
    STORE_ACTUAL = 0x21
    SAVE = 0x22
    SET_MODE = 0x23
    RESET_MEMORY_BANK = 0x24
    IDENTIFY = 0x25
    SET_MAX = 0x2A
    SET_MIN = 0x2B
    SET_FAILURE = 0x2C
    SET_POWER_ON = 0x2D
    SET_FADE_TIME = 0x2E
    SET_FADE_RATE = 0x2F
    SET_EXTENDED_FADE = 0x30
    SET_SCENE_0 = 0x40
    REMOVE_SCENE_0 = 0x50
    ADD_GROUP_0 = 0x60
    REMOVE_GROUP_0 = 0x70
    SET_SHORT = 0x80
    ENABLE_WRITE = 0x81
    QUERY_STATUS = 0x90
    QUERY_PRESENT = 0x91
    QUERY_LAMP_FAILURE = 0x92
    QUERY_LAMP_ON = 0x93
    QUERY_LIMIT = 0x94
    QUERY_RESET = 0x95
    QUERY_MISSING = 0x96
    QUERY_VERSION = 0x97
    QUERY_DTR0 = 0x98
    QUERY_TYPE = 0x99
    QUERY_PHYSICAL_MIN = 0x9A
    QUERY_POWER_FAILURE = 0x9B
    QUERY_DTR1 = 0x9C
    QUERY_DTR2 = 0x9D
    QUERY_MODE = 0x9E
    QUERY_SOURCE_TYPE = 0x9F
    QUERY_ACTUAL = 0xA0
    QUERY_MAX = 0xA1
    QUERY_MIN = 0xA2
    QUERY_POWER_ON = 0xA3
    QUERY_FAILURE = 0xA4
    QUERY_FADE = 0xA5
    QUERY_MANUFACTURER_MODE = 0xA6
    QUERY_NEXT_TYPE = 0xA7
    QUERY_EXTENDED_FADE = 0xA8
    QUERY_GEAR_FAILURE = 0xAA
    QUERY_SCENE_0 = 0xB0
    QUERY_GROUPS_LOW = 0xC0
    QUERY_GROUPS_HIGH = 0xC1
    QUERY_RANDOM_H = 0xC2
    QUERY_RANDOM_M = 0xC3
    QUERY_RANDOM_L = 0xC4
    READ_MEMORY = 0xC5
    QUERY_EXTENDED_VERSION = 0xFF


class Special(IntEnum):
    TERMINATE = 0xA1
    DTR0 = 0xA3
    INITIALISE = 0xA5
    RANDOMISE = 0xA7
    COMPARE = 0xA9
    WITHDRAW = 0xAB
    PING = 0xAD
    SEARCH_H = 0xB1
    SEARCH_M = 0xB3
    SEARCH_L = 0xB5
    PROGRAM_SHORT = 0xB7
    VERIFY_SHORT = 0xB9
    QUERY_SHORT = 0xBB
    ENABLE_TYPE = 0xC1
    DTR1 = 0xC3
    DTR2 = 0xC5
    WRITE_MEMORY = 0xC7
    WRITE_NO_REPLY = 0xC9


@dataclass(frozen=True, slots=True)
class Frame:
    bits: int
    data: int

    def __post_init__(self):
        if type(self.bits) is not int or self.bits not in (8, 16, 24):
            raise ValueError("DALI frames use 8, 16 or 24 bits")
        checked(self.data, (1 << self.bits) - 1)

    def __str__(self) -> str:
        return f"{self.data:0{self.bits // 4}X}"

    @property
    def twice(self) -> bool:
        if self.bits != 16:
            return False
        address, op = divmod(self.data, 256)
        if address in (Special.INITIALISE, Special.RANDOMISE):
            return True
        if not address & 1 or 0xA0 <= address < 0xFC:
            return False
        return 0x20 <= op <= 0x25 or 0x2A <= op <= 0x30 or 0x40 <= op <= 0x81

    def samples(self) -> bytes:
        """One byte per half-bit. 1 means released, 0 means active."""
        return (
            b"".join(
                b"\x00\x01" if bit == "1" else b"\x01\x00"
                for bit in f"1{self.data:0{self.bits}b}"
            )
            + b"\x01" * 6
        )

    @classmethod
    def decode(cls, samples: bytes) -> "Frame":
        if (
            len(samples) not in (24, 40, 56)
            or samples[:2] != b"\x00\x01"
            or samples[-6:] != b"\x01" * 6
        ):
            raise ValueError("invalid length, start or stop")
        data = 0
        for pos in range(2, len(samples) - 6, 2):
            if samples[pos : pos + 2] not in (b"\x00\x01", b"\x01\x00"):
                raise ValueError("invalid Manchester symbol")
            data = (data << 1) | samples[pos + 1]
        return cls((len(samples) - 8) // 2, data)

    def request(self, query: bool = False) -> bytes:
        if self.bits == 8:
            raise ValueError("cannot send a backward frame as a controller")
        if query and self.twice:
            raise ValueError("configuration requires a repeated write")
        mode = "Q" if query else "R" if self.twice else "W"
        return f"{mode}{self}\n".encode("ascii")


def special(code: int, parameter: int = 0) -> Frame:
    return Frame(16, (Special(checked(code)) << 8) | checked(parameter))


@dataclass(frozen=True, slots=True)
class Target:
    kind: str
    index: int = 0

    def __post_init__(self):
        limits = {"short": 63, "group": 31, "broadcast": 0, "unaddressed": 0}
        if self.kind not in limits:
            raise ValueError("invalid target type")
        checked(self.index, limits[self.kind])

    @classmethod
    def parse(cls, text: str) -> "Target":
        if text in ("broadcast", "unaddressed"):
            return cls(text)
        kind, sep, n = text.partition(":")
        if (
            kind not in ("short", "group")
            or not sep
            or not n.isascii()
            or not n.isdecimal()
        ):
            raise ValueError("use short:N, group:N, broadcast or unaddressed")
        return cls(kind, int(n))

    def address(self, device: bool = False) -> int:
        if self.kind == "short":
            return self.index << 1
        if self.kind == "group":
            return 0x80 | (checked(self.index, 31 if device else 15) << 1)
        return 0xFE if self.kind == "broadcast" else 0xFC

    def level(self, level: int) -> Frame:
        return Frame(16, self.address() << 8 | checked(level, 254))

    def stop_fade(self) -> Frame:
        """Direct arc MASK freezes a running fade at the current level."""
        return Frame(16, self.address() << 8 | 255)

    def command(self, opcode: int) -> Frame:
        return Frame(16, (self.address() | 1) << 8 | checked(opcode))

    def scene(self, scene: int) -> Frame:
        return self.command(Command.GO_TO_SCENE_0 + checked(scene, 15))

    def device(self, instance: int, opcode: int) -> Frame:
        return Frame(
            24,
            (self.address(True) | 1) << 16 | checked(instance) << 8 | checked(opcode),
        )


@dataclass(frozen=True, slots=True)
class Event:
    """A 24-bit input event, with scheme-dependent source and instance fields."""

    scheme: int
    source: int
    instance: int
    value: int

    def frame(self) -> Frame:
        scheme = checked(self.scheme, 4)
        source = checked(self.source, 63 if scheme in (1, 2) else 31)
        prefix = {0: 0x80, 1: 0, 2: 0, 3: 0x80, 4: 0xC0}[scheme]
        return Frame(
            24,
            (prefix | source << 1) << 16
            | int(scheme in (0, 2)) << 15
            | checked(self.instance, 31) << 10
            | checked(self.value, 1023),
        )

    @classmethod
    def decode(cls, frame: Frame) -> "Event":
        if frame.bits != 24 or frame.data & 0x10000:
            raise ValueError("expected an event frame")
        address = frame.data >> 16
        numbered = bool(frame.data & 0x8000)
        if address < 0x80:
            scheme = 2 if numbered else 1
        elif address < 0xC0:
            scheme = 0 if numbered else 3
        elif not numbered:
            scheme = 4
        else:
            raise ValueError("reserved event source")
        return cls(
            scheme,
            address >> 1 & (63 if scheme in (1, 2) else 31),
            frame.data >> 10 & 31,
            frame.data & 1023,
        )

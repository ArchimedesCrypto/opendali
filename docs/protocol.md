# Protocol coverage

OpenDALI implements a single application controller, plus a limited offline model of control gear. The C, Python, Rust, Go and Lean implementations build their own frames. C++ adds a typed interface to the C implementation. The languages share test data and can use the same serial firmware.

## Wire representation

* An 8-bit backward byte, 16-bit gear command or 24-bit device frame is represented by a width and an unsigned payload. Width preserves leading zeroes.
* The start bit is one. Payload bits run most significant first. At 1,200 bits/s the nominal half-bit is 416⅔ µs. Logical one is low then high, zero is high then low. A high sample means released, independent of logic-side inversion.
* The normalized codecs use six released half-bits for the stop condition (2.5 ms). They accept exactly 24, 40 or 56 samples. Codecs reject malformed start, pairs, stop or length. They expect aligned samples, not raw logic analyzer edges.
* The blocking transmitters check for 20 ms idle before each frame. They use absolute deadlines rounded from `1250 × half_bits / 3` µs. The software deadline guard cannot measure transceiver rise time, fall time or actual GPIO latency.
* C and Rust receive a reply by recovering one or two half-bits at each transition. They listen for up to 12 ms after the forward stop and reject starts earlier than 1.5 ms. This broad receive window accommodates different timing generations. It is not a conformance measurement. Silence and a data byte of zero are separate results.
* The matched-pair action transmits two copies with bus idle between them. The second starts within 100 ms of the first. Basic gear commands 0x20…0x25, 0x2A…0x30 and 0x40…0x81, plus INITIALISE and RANDOMISE, use this path. C callers explicitly select `DALI_TWICE`. For 24-bit and device-type-specific configuration check the command's actual requirements and supply the appropriate sequence yourself.

The [Beckhoff timing overview](https://download.beckhoff.com/download/Document/io/bus-terminals/kl6821en.pdf#page=14) describes DALI-2 timing. [Microchip AN1465](https://www.microchip.com/content/dam/mchp/documents/OTH/ApplicationNotes/ApplicationNotes/01465A.pdf#page=5) describes earlier timing. The code deliberately uses one normalized stop format. It does not implement priority selection, collision recovery or multi-master behavior.

## Address and data bytes

For gear, the first byte is the base below plus 1 for a command or plus 0 for direct arc power. The second byte is the opcode or level. For a 24-bit device command, the first byte uses the command selector and is followed by the instance and opcode bytes.

| Target | Base | Allowed indices |
| --- | --- | --- |
| Short | `2 × index` | 0…63 |
| Group | `0x80 + 2 × index` | Gear 0…15, control devices 0…31 |
| Broadcast unaddressed | `0xFC` | No index |
| Broadcast | `0xFE` | No index |

Arc code 0 turns off. Codes 1…254 select levels subject to gear limits and the dimming curve. Normal level helpers reject 255. The explicit MASK operation stops a fade. Scene and group numbers in this API start at zero. Special commands have a separate first byte and parameter. Constructors validate field widths and known special codes. Raw opcodes and parameters still require knowledge of the target device.

Examples: short 3 actual level query is `07A0`. Group 4 scene 15 is `891F`. Broadcast OFF is `FF00`. Broadcast level 200 is `FEC8`. For opcode references see [Microchip TB3200](https://www.microchip.com/content/dam/mchp/documents/OTH/ApplicationNotes/ApplicationNotes/90003200A.pdf#page=12) and the [KM-DALI integration guide](https://www.techsterowniki.pl/%21uploads/manuals/dokumentacja-techniczna-km-dali-en.pdf#page=10).

## Python controller

Keep one `Controller` per bus. Its lock prevents other operations on that instance from interrupting register sequences. Do not mix clients. Loading a DTR affects the bus even when the subsequent command targets one lamp.

```python
from opendali import Command, Controller, SerialBus, Target

with SerialBus("/dev/ttyACM0") as bus:
    ctl = Controller(bus)
    lamp = Target("short", 3)
    print(ctl.scan())
    print(ctl.query(lamp.command(Command.QUERY_STATUS)))
    print(ctl.groups(lamp))
    print(ctl.read_memory(lamp, bank=0, offset=0))
    ctl.membership(lamp, 4, add=True)
    ctl.store_scene(lamp, 2, 180)
    ctl.send(Target("group", 4).scene(2))
    # For DT8 gear that implements Tc and supports this temperature
    ctl.colour_temperature(lamp, 4000)
```

`configure` loads DTR0 and sends a supported configuration twice. `colour_temperature` converts kelvin to rounded mirek, places the low byte in DTR0 and high byte in DTR1, enables device type 8 before each extended command, sets temporary Tc and activates it. Use the fixture's supported temperature range. For a luminaire already configured for RGB channel control, `ctl.rgb(lamp, 254, 127, 0)` writes the three raw channel levels. It leaves WAF channels alone. For fixtures supporting xy, `ctl.xy(lamp, x, y)` accepts raw DALI coordinate codes 0…65534 and activates both coordinates together. These commands do not discover capabilities, set the colour control mode or turn on a lamp that is off.

`groups(lamp)` reads the low and high membership bytes. `read_memory(lamp, bank, offset, count)` sets DTR1 once and reloads DTR0 per byte. It refuses reads spanning two banks and raises a bus error on missing data. Both helpers require a short address.

### Commissioning unaddressed gear

Commissioning changes persistent device settings. Use an isolated line with known wiring and a verified receive path. Keep an inventory. A silent device might already have an address. A scan cannot prove that a slot is unused. Reserve slots independently and never run this concurrently with the KNX gateway.

```python
from opendali import Controller, SerialBus

# Only after confirming 12 and 13 are free and reserved for these new fixtures
with SerialBus("/dev/ttyACM0") as bus:
    ctl = Controller(bus)
    assigned = ctl.commission([12, 13])
    print(assigned)  # short address -> selected 24-bit random address
    print(ctl.scan())
```

The API checks each reserved address, terminates any prior session, initializes only unaddressed gear, randomizes, then uses SEARCHADDR and COMPARE to binary-search the lowest responding address. It selects the exact address, programs and verifies the short address, withdraws the selected gear, and repeats until the list is exhausted or the bus is silent. It attempts TERMINATE on exit. See [Microchip AN1487](https://ww1.microchip.com/downloads/en/Appnotes/01487A.pdf#page=3).

A failed operation may leave some addresses programmed. Re-scan before continuing. Conflicting replies may fail the operation. Identical random addresses or aligned replies can make multiple fixtures look like one. Verify assignments physically and separate problematic gear before retrying. There is no erase-all or automatic renumbering step.

### Input events and simulation

`Event.decode(Frame(24, payload))` and `Event(...).frame()` support five source schemes. The fields after the scheme are the source, a five-bit instance field and ten-bit event data.

| Scheme | Source | Instance field |
| --- | --- | --- |
| 0 | Instance type | Instance number |
| 1 | Device short address | Instance type |
| 2 | Device short address | Instance number |
| 3 | Device group | Instance type |
| 4 | Instance group | Instance type |

See the [Part 103 frame overview](https://standards.iteh.ai/catalog/standards/clc/a33dc528-568d-4b2f-9636-6629cee513a1/en-iec-62386-103-2022). This is a codec for supplied events. The bridge listens for backward replies only. It cannot receive unsolicited events.

`SimBus` models selected immediate gear state changes, queries, DTR0, DTR1, sparse memory reads, groups, scenes and commissioning with preassigned random addresses. Unsupported operations can raise `NotImplementedError`. It does not model fade kinetics, electrical timing, lamp failures, all status bits, memory side effects, DT8 or arbitrary device types.

## Validation boundary

The [vectors](../tests/vectors.txt) contain operation, target kind, index, arguments A and B, hex payload and normalized waveform. For special frames A is the code and B the parameter. For device frames A is the instance and B the opcode. The Lean theorem proves `decode f.width (encode f) = some f.data` for every valid model frame. Neither a round-trip proof nor agreement between implementations establishes compliance with an external specification.

This release does not implement the complete IEC 62386 family, a production gear stack, bus power management, emergency lighting, multi-controller arbitration, certification test suites or safety functions. Refer to applicable standards when designing a product.

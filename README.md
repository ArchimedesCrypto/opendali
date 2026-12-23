<img src="assets/icon.svg" width="64" height="64" alt="">

# OpenDALI

OpenDALI is an MIT-licensed toolkit for controlling lighting on a single-controller DALI line. Send commands from a microcontroller, control an Arduino bridge from a Raspberry Pi, or map KNX group telegrams to lights and scenes. You can also try the controller on a simulated bus without any hardware.

**Status: experimental 0.1.0.** The codecs, simulated timing, serial firmware and KNXnet/IP tunnel have automated tests, including compiled Uno firmware running in simavr. Electrical behavior and interoperability with physical products still need bench testing. This is an independent implementation of selected IEC 62386 functionality. It carries no DALI or KNX certification.

## Try it in a minute

From a checkout with Python 3.11 or later, use a virtual environment. The simulator and codec need no runtime dependencies.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
opendali --simulate scan
opendali --simulate level short:0 160
opendali --simulate scene group:3 0
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. Each CLI simulation starts fresh. For a persistent session, run this Python example.

```python
from opendali import Command, Controller, Target
from opendali.sim import Gear, SimBus

bus = SimBus(Gear(0))
controller = Controller(bus)
desk = Target("short", 0)
controller.store_scene(desk, 3, 160)
controller.send(desk.scene(3))
assert controller.query(desk.command(Command.QUERY_ACTUAL)) == 160
```

## Choose an implementation

| Platform | What you can use |
| --- | --- |
| [C99 and C++11](c/README.md) | Portable C codec and blocking GPIO transmit/receive driver. C++ typed targets and Arduino pin adapter. |
| [Python](python/opendali) | Native codec, serial client, commands, scan, groups, scenes, commissioning, memory reads, DT8 colour commands, input event codec, simulator and KNX gateway. |
| [Rust](rust/README.md) | Dependency-free `no_std` codec, GPIO transmit and receive, serial request and reply codecs. |
| [Go](go/README.md) | Codec, timed GPIO transmission and bidirectional serial client using the standard library. |
| [MicroPython](examples/pico.py) | Raspberry Pi Pico PIO example for direct arc levels. |
| [Lean 4](lean/OpenDALI.lean) | Executable frame model and proof of Manchester encode/decode round trips. |

The implementations share [wire examples](tests/vectors.txt). See [protocol coverage](docs/protocol.md) for address formats, repeated sends, timing, limitations and references.

## Use hardware

**Never attach a DALI pair to GPIO.** Use a properly rated isolated DALI transceiver and a dedicated bus power supply. Treat field wiring as potentially mains-referenced. Read the [hardware guide](docs/hardware.md) before connecting anything.

1. Upload [SerialBridge](c/examples/SerialBridge/SerialBridge.ino) to an Arduino, or use [DeskLamp](c/examples/DeskLamp/DeskLamp.ino) for standalone control.
2. On the Pi or another host, connect the Arduino via USB and install the serial extra. Replace the example port and address with yours.
3. Query a known lamp before sending a level.

```sh
python -m pip install ".[serial]"
opendali --port /dev/ttyACM0 actual short:0
opendali --port /dev/ttyACM0 level short:0 160
```

The [Raspberry Pi host example](examples/raspberry_pi.py) uses the same serial API. A separate [Pi GPIO example](examples/raspberry_pi_gpio.py) uses pigpio on supported boards. Other languages can use the [line protocol](docs/serial.md).

## Connect KNX

The optional Python gateway uses [XKNX](https://xknx.io/) for KNXnet/IP tunneling or routing. It supports switching, absolute brightness, relative dimming, colour temperature, RGB and scene recall. Reads can return the actual state of an individually addressed lamp. Configure group addresses in a copy of [the example mapping](examples/knx.json). See the [KNX guide](docs/knx.md) for datapoint types, limitations and setup.

## Build, test and contribute

See [CONTRIBUTING.md](CONTRIBUTING.md) for reproducible builds, tests and release checks. The project uses the [MIT License](LICENSE). Independent packages include a copy. No standards documents or proprietary SDKs are bundled. DALI and KNX are marks of their respective owners. This project is unaffiliated with the DALI Alliance and KNX Association.

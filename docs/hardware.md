# Hardware and first light

## Before connecting a board

DALI uses a powered two-wire bus, commonly around 16 V. Bus power supplies together must stay within the 250 mA limit, and the supply must cover the load. Some controllers already include a supply. See the [DALI Alliance quick start guide](https://www.dali-alliance.org/data/downloadables/3/4/8/dali-quick-start-guide_public-v1_1_april-2023.pdf).

**Never connect the lighting pair, its return or a mains-referenced circuit to a GPIO, USB ground, logic analyzer ground or board supply.** Use a purpose-built, galvanically isolated DALI transceiver rated for your installation. Use the correct logic voltage for your board. Have a qualified installer handle the field wiring and isolation requirements. DALI wiring can require the same precautions as mains wiring, as illustrated in [Tridonic's installation instructions](https://resources.tridonic.com/PDB/Ressource/GroupPdf/en/DALI_Interface_RS232_PS_S_17721.pdf).

The examples assume an isolated **logic-level** transceiver with separate TX and RX, not a module with its own UART command protocol. Connect only on the isolated logic side according to the transceiver documentation. Ensure an external bias keeps TX released while the MCU is resetting. For these examples the physical line is idle high. The TX input must release the line at logic HIGH and assert it at LOW. RX must read HIGH at idle. Adjust polarity for your hardware.

| Logic signal | Arduino Uno | Raspberry Pi with pigpio | Raspberry Pi Pico |
| --- | --- | --- | --- |
| Board output to transceiver TX | D3 | BCM17 | GP3 |
| Board input from transceiver RX | D2 | BCM27 | GP2 |
| Logic voltage | 5 V on classic Uno | 3.3 V | 3.3 V |

Use one application controller per line. Do not connect a second controller or unsolicited event source. The idle check cannot arbitrate concurrent transmitters. Test on an isolated, noncritical bench line. Avoid safety or emergency lighting applications.

## Arduino

With Arduino IDE, install the Arduino ZIP built by `python tools/arduino_zip.py`, or copy `c/` to your sketchbook's `libraries/OpenDALI/` directory. Open either example from the library. With Arduino CLI, run from the repository root.

```sh
arduino-cli core update-index
arduino-cli core install arduino:avr
arduino-cli board list
arduino-cli compile --fqbn arduino:avr:uno --library ./c c/examples/DeskLamp
arduino-cli compile --fqbn arduino:avr:uno --library ./c c/examples/SerialBridge
```

Choose **one** sketch. Once you have confirmed the intended board and port, upload it through the IDE or CLI. Uploading replaces the board's firmware.

```sh
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno c/examples/SerialBridge
```

Both sketches keep the bus idle on boot. To invert TX or RX, change the template arguments before compiling. For instance, `ArduinoBus<3, 2, true, false>` inverts TX only. Check the reset bias too.

* **DeskLamp** uses a 115200-baud serial monitor. `?` queries gear 0, `+` sets level 160, and `-` sends OFF.
* **SerialBridge** implements the [host protocol](serial.md). Test the version handshake with `?` followed by LF. Close the serial monitor before using a host client.

## Raspberry Pi over USB

Use the Arduino bridge for full bidirectional operation. The board controls edge timing while Linux handles commands, queries and KNX. On Raspberry Pi OS, install Python 3.11+ with venv support. Run in a checkout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ".[serial]"
python examples/raspberry_pi.py /dev/ttyACM0 --short 0
opendali --port /dev/ttyACM0 scan
python examples/raspberry_pi.py /dev/ttyACM0 --short 0 --level 160
```

Opening a serial port may reset the Uno. The host waits two seconds for boot. The port may have another name, such as `/dev/ttyUSB0` or `COM4`. Use the operating system's normal serial-device permissions. Each physical bridge needs one owner.

## Direct GPIO options

**Pi running Linux.** [raspberry_pi_gpio.py](../examples/raspberry_pi_gpio.py) uses a single hardware-timed pigpio waveform. Use a supported Pi such as a Pi 3 or 4, a local pigpiod instance dedicated to this program, and its Python bindings in the active environment. See [Raspberry Pi's GPIO guidance](https://pip.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-006553-WP/A-history-of-GPIO-usage-on-Raspberry-Pi-devices-and-current-best-practices.pdf) for pigpio limitations on Pi 5. When the isolated side and idle polarity are verified, `python examples/raspberry_pi_gpio.py 0 160` sends one level. The sampled idle check assumes exclusive use. This example does not decode replies.

**Pico running MicroPython.** Copy [pico.py](../examples/pico.py) onto the Pico. At the REPL run `import pico`, then `pico.set_level(0, 160)`. It reserves state machine 0, loads two words, and clocks the isolated output at 2,400 half-bits per second. It supports short-address level writes only. See [MicroPython's RP2 state machine documentation](https://docs.micropython.org/en/latest/library/rp2.StateMachine.html).

**Other microcontrollers.** Adapt the C `dali_io`, Rust `gpio::Pins`, or Go `Pins` interfaces. Provide a monotonic, wrapping 32-bit microsecond clock, bus-level input and release/drive output. Keep the timer running, use fast callbacks, and avoid preemption. The blocking drivers report a missed deadline when software is more than 40 µs late. This guard cannot guarantee electrical timing. Prefer timer or DMA output when interrupts or scheduling introduce jitter.

## Bench checklist

1. With field wiring disconnected, inspect the isolated logic signals. Verify idle polarity across reset and confirm the logic levels are within the MCU's ratings.
2. Capture the logic-side TX output. For `W00A0`, verify a low/high start, the 16 data bits MSB first, then released idle. Expect approximately 417 µs per half-bit. Compare against [the wire format](protocol.md).
3. Have an installer connect one known addressed lamp on the test line. Check `Q01A0`, adjust the level, allow any fade to settle, and read again. `00` is a valid reply. `NONE` means silence.
4. Confirm that disconnection, an occupied line, and invalid requests are handled without unintended output. Verify repeated configuration timing on a spare fixture before commissioning.
5. Test a known KNX group address last. Record board, transceiver, firmware, physical readings and failures when reporting compatibility.

Software simulation and successful compilation cannot establish electrical compatibility. No physical pass is claimed.

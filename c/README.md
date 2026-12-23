# OpenDALI for Arduino and C/C++

Use **one** controller on a powered DALI line with a suitably rated, galvanically isolated transceiver. Never wire a GPIO, USB ground or logic supply directly to the lighting pair. Treat field wiring as potentially hazardous. Have a qualified installer handle the field side.

Install this directory as the Arduino library `OpenDALI`. Under **File → Examples → OpenDALI**, choose **DeskLamp** for interactive control of short address 0 or **SerialBridge** for the host API. Both use 115200 baud. Default logic-side wiring is D3 to TX input and D2 from RX output. Check voltage compatibility and supply an external idle bias during reset. The default HIGH output releases the line, and a HIGH input means idle. For inverted TX only, use `opendali::ArduinoBus<3, 2, true, false>`.

In DeskLamp, enter `?` to read the level, `+` for arc code 160 or `-` for off. In SerialBridge, use LF line endings. Send `?` for the bridge version, `Q01A0` for the actual level or `W00A0` to set arc code 160.

For other boards compile both C files under `src/` as C99. Supply a free-running microsecond clock, a release/drive callback and a bus-level callback in `dali_io`. Call `dali_transfer` with `DALI_QUERY` and a byte pointer for a reply. For writes, choose `DALI_TWICE` when `dali_repeat_required(frame)` is true. The C++11 `Bus::send` wrapper selects the mode automatically. Calls block. Keep callbacks fast and allow the clock to advance while the driver is running.

The driver is experimental. It has no multi-controller arbitration, continuous event monitoring or certification. Test the logic signals before using a live line. See the [project documentation](https://github.com/ArchimedesCrypto/opendali) for transaction details and limitations.

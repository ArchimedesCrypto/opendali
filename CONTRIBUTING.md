# Contributing to OpenDALI

Use original code and public references. Do not submit proprietary SDK files, copied standards, credentials, customer group maps or identifying bus captures. Contributions are under the repository's MIT license.

## Local checks

Run these commands from the repository root. Python needs 3.11+, C needs C99 and C++11, CMake needs 3.15+, Rust needs 1.63+, Go needs 1.19+, and Lean uses the toolchain pinned in `lean/lean-toolchain`. The complete Python integration tests use POSIX PTYs and host C/C++ compilers. They do not contact a live installation.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[test]" build
python -m pytest -q
cmake -S . -B build/native
cmake --build build/native
ctest --test-dir build/native --output-on-failure
(cd rust && cargo test --offline)
(cd go && go test -race ./... && go vet ./...)
(cd lean && lake build && lake exe checkVectors)
```

After installing the prerequisites, `python tools/verify.py` runs these checks together on a Linux development or CI host. Add `--uno` for both Arduino builds and the simavr test below. It never uploads firmware.

For embedded C-only builds pass `-DBUILD_TESTING=OFF`. To install the C library, run `cmake --install build/native --prefix "$PWD/build/install"`. Consumers can use `find_package(OpenDALI CONFIG REQUIRED)` and `OpenDALI::opendali`. Include `dali.h` for C or `OpenDALI.h` for C++11.

Run both Arduino builds in the [hardware guide](docs/hardware.md). Building requires no board. For GPIO changes include simulated tests of idle, clock rollover, late writes, response timing and invalid input. Report electrical checks separately from host tests. If reporting a hardware issue, include the board and toolchain, transceiver polarity, anonymized request and expected vs. observed reply.

When changing framing or addressing, update [the canonical fixtures](tests/vectors.txt) and copy them to `rust/tests/vectors.txt` and `go/testdata/vectors.txt` so each distribution can be tested independently. Keep the license copies in sync. Run the full suite before submitting. Use clang-format for the C family, rustfmt, gofmt, and Ruff formatting for Python.

## Compiled firmware timing

On Linux with Arduino CLI, the Arduino AVR core, a host C compiler and libsimavr development files, run the following after creating `build/`. The emulator loads the real Uno image. It checks the UART handshake, the timing of D3 edges, repeated writes, 24-bit transmission, every reply byte on D2, busy-line reporting and silence.

```sh
arduino-cli compile --fqbn arduino:avr:uno --library ./c --output-dir build/uno c/examples/SerialBridge
cc -Ic/src tests/uno.c c/src/dali.c -lsimavr -o build/test-uno
build/test-uno build/uno/SerialBridge.ino.elf
```

## Build local release artifacts

```sh
python -m build
python tools/arduino_zip.py
(cd rust && cargo package --offline)
```

Python source and wheel archives and the Arduino ZIP go in `dist/`. Cargo writes a crate under `rust/target/package/` unless configured otherwise. The source distribution includes the language implementations, tests and documentation. Test an extracted distribution, run the CLI in a clean virtual environment, compile both sketches using the extracted library, and verify licenses and version metadata. These commands do not upload packages.

Before publishing, check package-name availability and branding, review the release contents, and distinguish bench results from software tests. Consult [DALI Alliance trademark information](https://www.dali-alliance.org/trademarks) and [KNX certification information](https://media.knx.org/feed/file/1542). Do not imply endorsement or certification.

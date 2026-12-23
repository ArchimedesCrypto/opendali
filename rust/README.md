# OpenDALI for Rust

Allocation-free, dependency-free `no_std` DALI frames, normalized Manchester samples, blocking GPIO and a serial bridge codec.

```rust
use opendali::{Target, command};
let query = Target::Short(3).command(command::QUERY_ACTUAL).unwrap();
assert_eq!(query.request(true, &mut [0; 8]).unwrap(), b"Q07A0\n");
assert_eq!(opendali::response(b"FE\r\n", true), Ok(Some(254)));
```

Implement `gpio::Pins` for a board's free-running microsecond clock, transmit release and receive level. Wrap it in `gpio::Bus(pins)`. Use `frame.send(&mut bus)` for writes or `bus.query(frame)` for a backward byte. Queries return `Ok(None)` on silence. See `tests/gpio.rs` for a clocked example. For a DMA backend implement `Transmitter` instead.

Only use a single controller and a rated galvanically isolated DALI transceiver. Never connect the lighting pair directly to GPIO. This code has been tested with simulated I/O. Verify hardware timing and polarity before use. No certification or multi-controller arbitration.

Run `cargo test --offline` and `cargo run --example lamp` in this directory. The example prints a serial request without touching a device.

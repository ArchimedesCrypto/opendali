//! Print a bridge request, or pipe it to a configured 115200-baud UART.
use opendali::Target;
use std::io::{self, Write};

fn main() -> io::Result<()> {
    let frame = Target::Short(0).level(160).unwrap();
    io::stdout().write_all(frame.request(false, &mut [0; 8]).unwrap())
}

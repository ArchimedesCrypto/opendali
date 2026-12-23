//! Allocation-free DALI codec. All levels are bus levels (true = released).
//! Supply a timer/DMA backend via [Transmitter], or send [Frame::request] over UART.
#![no_std]
#![forbid(unsafe_code)]

pub mod gpio;

pub mod command {
    pub const OFF: u8 = 0;
    pub const UP: u8 = 1;
    pub const DOWN: u8 = 2;
    pub const STEP_UP: u8 = 3;
    pub const STEP_DOWN: u8 = 4;
    pub const RECALL_MAX: u8 = 5;
    pub const RECALL_MIN: u8 = 6;
    pub const QUERY_STATUS: u8 = 0x90;
    pub const QUERY_PRESENT: u8 = 0x91;
    pub const QUERY_ACTUAL: u8 = 0xa0;
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Range,
    Encoding,
    Direction,
    Bridge,
    Response,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Target {
    Short(u8),
    Group(u8),
    Broadcast,
    Unaddressed,
}

impl Target {
    fn address(self, device: bool) -> Result<u8, Error> {
        match self {
            Self::Short(n) if n < 64 => Ok(n << 1),
            Self::Group(n) if n < (if device { 32 } else { 16 }) => Ok(128 | (n << 1)),
            Self::Broadcast => Ok(254),
            Self::Unaddressed => Ok(252),
            _ => Err(Error::Range),
        }
    }
    pub fn level(self, value: u8) -> Result<Frame, Error> {
        if value == 255 {
            return Err(Error::Range);
        }
        Ok(Frame::pair(self.address(false)?, value))
    }
    pub fn command(self, opcode: u8) -> Result<Frame, Error> {
        Ok(Frame::pair(self.address(false)? | 1, opcode))
    }
    pub fn scene(self, index: u8) -> Result<Frame, Error> {
        if index >= 16 {
            return Err(Error::Range);
        }
        self.command(0x10 + index)
    }
    pub fn device(self, instance: u8, opcode: u8) -> Result<Frame, Error> {
        let a = self.address(true)? | 1;
        Frame::raw(24, u32::from_be_bytes([0, a, instance, opcode]))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frame {
    bits: u8,
    data: u32,
}

impl Frame {
    pub fn raw(bits: u8, data: u32) -> Result<Self, Error> {
        if !matches!(bits, 8 | 16 | 24) || data >> bits != 0 {
            return Err(Error::Range);
        }
        Ok(Self { bits, data })
    }

    fn pair(hi: u8, lo: u8) -> Self {
        Self {
            bits: 16,
            data: u16::from_be_bytes([hi, lo]) as u32,
        }
    }

    pub fn special(code: u8, parameter: u8) -> Result<Self, Error> {
        if code & 1 == 0 || !matches!(code,0xa1..=0xad|0xb1..=0xbb|0xc1..=0xc9) {
            return Err(Error::Range);
        }
        Ok(Self::pair(code, parameter))
    }

    pub fn bits(self) -> u8 {
        self.bits
    }
    pub fn data(self) -> u32 {
        self.data
    }
    pub fn twice(self) -> bool {
        let address = (self.data >> 8) as u8;
        self.bits == 16
            && (matches!(address, 0xa5 | 0xa7)
                || (address & 1 != 0
                    && !(0xa0..0xfc).contains(&address)
                    && matches!(self.data as u8,0x20..=0x25|0x2a..=0x30|0x40..=0x81)))
    }

    /// Start, MSB-first data and six released half-bits.
    pub fn samples(self, out: &mut [u8; 56]) -> &[u8] {
        let n = usize::from(self.bits) * 2 + 8;
        out[..n].fill(1);
        out[0] = 0;
        for bit in 0..self.bits {
            let i = usize::from(self.bits - bit) * 2;
            let value = (self.data >> bit) as u8 & 1;
            out[i] = 1 - value;
            out[i + 1] = value;
        }
        &out[..n]
    }

    pub fn decode(samples: &[u8]) -> Result<Self, Error> {
        if !matches!(samples.len(), 24 | 40 | 56)
            || !samples.starts_with(&[0, 1])
            || !samples.ends_with(&[1; 6])
        {
            return Err(Error::Encoding);
        }
        let mut data = 0;
        for pair in samples[2..samples.len() - 6].chunks_exact(2) {
            data = (data << 1)
                | match pair {
                    [1, 0] => 0,
                    [0, 1] => 1,
                    _ => return Err(Error::Encoding),
                };
        }
        Self::raw(((samples.len() - 8) / 2) as u8, data)
    }

    /// Build a complete SerialBridge request including the line feed.
    pub fn request(self, query: bool, out: &mut [u8; 8]) -> Result<&[u8], Error> {
        if self.bits == 8 || query && self.twice() {
            return Err(Error::Direction);
        }
        out[0] = if query {
            b'Q'
        } else if self.twice() {
            b'R'
        } else {
            b'W'
        };
        let digits = usize::from(self.bits) / 4;
        for i in 0..digits {
            out[digits - i] = b"0123456789ABCDEF"[(self.data >> (4 * i)) as usize & 15];
        }
        out[digits + 1] = b'\n';
        Ok(&out[..digits + 2])
    }

    /// Submit one complete transaction to the physical layer.
    pub fn send<T: Transmitter>(self, tx: &mut T) -> Result<(), SendError<T::Error>> {
        if self.bits == 8 {
            return Err(SendError::Backward);
        }
        let mut out = [0; 56];
        tx.transmit(self.samples(&mut out), self.twice())
            .map_err(SendError::Transport)
    }
}

/// Backends must wait for idle, clock at 2400 samples/s, release on error,
/// and send any required second copy within 100 ms including the idle gap.
pub trait Transmitter {
    type Error;
    fn transmit(&mut self, samples: &[u8], twice: bool) -> Result<(), Self::Error>;
}

#[derive(Debug, PartialEq, Eq)]
pub enum SendError<E> {
    Backward,
    Transport(E),
}

/// Parse one LF- or CRLF-terminated reply. None means write success or query silence.
pub fn response(line: &[u8], query: bool) -> Result<Option<u8>, Error> {
    let line = line.strip_suffix(b"\n").ok_or(Error::Response)?;
    let line = line.strip_suffix(b"\r").unwrap_or(line);
    if line.starts_with(b"ERR ") {
        return Err(Error::Bridge);
    }
    match (query, line) {
        (false, b"OK") | (true, b"NONE") => Ok(None),
        (true, [a, b]) => {
            let digit = |d: u8| match d {
                b'0'..=b'9' => Ok(d - b'0'),
                b'A'..=b'F' => Ok(d - b'A' + 10),
                _ => Err(Error::Response),
            };
            Ok(Some(digit(*a)? * 16 + digit(*b)?))
        }
        _ => Err(Error::Response),
    }
}

//! Blocking single-controller GPIO driver. Use a microcontroller with a fast,
//! monotonic microsecond counter. Keep interrupt latency below 40 µs.
use crate::{Frame, Transmitter};

/// Adapt these three methods to the logic side of an isolated transceiver.
pub trait Pins {
    fn micros(&mut self) -> u32;
    fn release(&mut self, high: bool);
    fn read(&mut self) -> bool;
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Fault {
    Invalid,
    Busy,
    Late,
    Framing,
}

pub struct Bus<P>(pub P);

impl<P: Pins> Bus<P> {
    fn elapsed(&mut self, start: u32) -> u32 {
        self.0.micros().wrapping_sub(start)
    }

    fn emit(&mut self, samples: &[u8], previous: Option<u32>) -> Result<u32, Fault> {
        let idle = self.0.micros();
        while self.elapsed(idle) < 20_000 {
            if !self.0.read() {
                return Err(Fault::Busy);
            }
        }
        let start = self.0.micros();
        if let Some(first) = previous {
            if start.wrapping_sub(first) >= 100_000 {
                return Err(Fault::Late);
            }
        }
        let mut deadline = 0;
        let mut phase = 0;
        for i in 0..=samples.len() {
            loop {
                let dt = self.elapsed(start);
                if dt > deadline + 40 {
                    self.0.release(true);
                    return Err(Fault::Late);
                }
                if dt >= deadline {
                    break;
                }
            }
            if let Some(sample) = samples.get(i) {
                self.0.release(*sample == 1);
            }
            // Avoid division on the critical path of slow microcontrollers.
            deadline += if phase == 1 { 416 } else { 417 };
            phase = if phase == 2 { 0 } else { phase + 1 };
        }
        Ok(start)
    }

    /// A silent reply window returns Ok(None). Malformed signals are errors.
    pub fn query(&mut self, frame: Frame) -> Result<Option<u8>, Fault> {
        if frame.bits() == 8 || frame.twice() {
            return Err(Fault::Invalid);
        }
        self.transmit(frame.samples(&mut [0; 56]), false)?;
        let wait = self.0.micros();
        while self.0.read() {
            if self.elapsed(wait) > 12_000 {
                return Ok(None);
            }
        }
        let mut edge = self.0.micros();
        if edge.wrapping_sub(wait) < 1500 {
            return Err(Fault::Framing);
        }
        let mut high = false;
        let mut wave = [1u8; 24];
        let mut n = 0;
        loop {
            let next = self.0.read();
            let now = self.0.micros();
            let dt = now.wrapping_sub(edge);
            if next == high {
                if high && n >= 17 {
                    if dt >= if n == 17 { 2867 } else { 2450 } {
                        break;
                    }
                } else if dt > 1050 {
                    return Err(Fault::Framing);
                }
                continue;
            }
            let width = match dt {
                280..=570 => 1,
                660..=1050 => 2,
                _ => return Err(Fault::Framing),
            };
            if n + width > 18 || n + width == 18 && !next {
                return Err(Fault::Framing);
            }
            wave[n..n + width].fill(high as u8);
            n += width;
            high = next;
            edge = now;
        }
        Frame::decode(&wave)
            .map(|f| Some(f.data() as u8))
            .map_err(|_| Fault::Framing)
    }
}

impl<P: Pins> Transmitter for Bus<P> {
    type Error = Fault;
    fn transmit(&mut self, samples: &[u8], twice: bool) -> Result<(), Fault> {
        if samples.len() == 24 || Frame::decode(samples).is_err() {
            return Err(Fault::Invalid);
        }
        self.0.release(true);
        let start = self.emit(samples, None)?;
        if twice {
            self.emit(samples, Some(start))?;
        }
        Ok(())
    }
}

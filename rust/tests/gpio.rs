use opendali::gpio::{Bus, Fault, Pins};
use opendali::{Frame, SendError, Target};

struct Port {
    now: u32,
    start: u32,
    samples: [u8; 56],
    writes: u32,
    busy: bool,
    stall: bool,
    silence: bool,
}

impl Pins for Port {
    fn micros(&mut self) -> u32 {
        self.now = self.now.wrapping_add(if self.stall && self.writes == 3 {
            600
        } else {
            5
        });
        self.now
    }
    fn release(&mut self, high: bool) {
        if !high && self.writes == 1 {
            self.start = self.now
        }
        self.writes += 1;
    }
    fn read(&mut self) -> bool {
        if self.busy {
            return false;
        }
        if self.writes < 41 || self.silence {
            return true;
        }
        let elapsed = self.now.wrapping_sub(self.start);
        if elapsed < 24_667 {
            return true;
        }
        let i = ((elapsed - 24_667) / 417) as usize;
        i >= 24 || self.samples[i] != 0
    }
}

#[test]
fn timed_gpio() {
    let mut bus = Bus(Port {
        now: u32::MAX - 22000,
        start: 0,
        samples: [0; 56],
        writes: 0,
        busy: false,
        stall: false,
        silence: false,
    });
    let query = Target::Short(0).command(0xa0).unwrap();
    for v in 0..256 {
        bus.0.writes = 0;
        Frame::raw(8, v).unwrap().samples(&mut bus.0.samples);
        assert_eq!(bus.query(query), Ok(Some(v as u8)));
    }
    bus.0.silence = true;
    assert_eq!(bus.query(query), Ok(None));
    bus.0.writes = 0;
    let f = Target::Broadcast.command(0x25).unwrap();
    f.send(&mut bus).unwrap();
    assert_eq!(bus.0.writes, 81);
    bus.0.busy = true;
    assert_eq!(f.send(&mut bus), Err(SendError::Transport(Fault::Busy)));
    bus.0.writes = 0;
    bus.0.busy = false;
    bus.0.stall = true;
    assert_eq!(bus.query(query), Err(Fault::Late));
}

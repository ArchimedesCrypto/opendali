use opendali::{response, Error, Frame, Target, Transmitter};

#[test]
fn vectors() {
    let rows = std::fs::read_to_string("tests/vectors.txt").unwrap();
    for row in rows.lines() {
        let v: Vec<_> = row.split_whitespace().collect();
        let n = v[2].parse().unwrap();
        let a = v[3].parse().unwrap();
        let b = v[4].parse().unwrap();
        let target = match v[1] {
            "short" => Target::Short(n),
            "group" => Target::Group(n),
            "broadcast" | "none" => Target::Broadcast,
            "unaddressed" => Target::Unaddressed,
            _ => panic!(),
        };
        let f = match v[0] {
            "level" => target.level(a),
            "command" => target.command(a),
            "scene" => target.scene(a),
            "special" => Frame::special(a, b),
            "device" => target.device(a, b),
            "reply" => Frame::raw(8, a.into()),
            _ => panic!(),
        }
        .unwrap();
        assert_eq!(f.data(), u32::from_str_radix(v[5], 16).unwrap());
        assert_eq!(f.bits() as usize, v[5].len() * 4);
        let wave: Vec<_> = v[6].bytes().map(|b| b - b'0').collect();
        assert_eq!(f.samples(&mut [0; 56]), wave.as_slice());
        assert_eq!(Frame::decode(&wave), Ok(f));
    }
}

#[test]
fn exhaustive() {
    for i in 0..=65535 {
        let f = Frame::raw(16, i).unwrap();
        let mut out = [0; 56];
        assert_eq!(Frame::decode(f.samples(&mut out)), Ok(f));
        out[i as usize % 40] ^= 1;
        assert_eq!(Frame::decode(&out[..40]), Err(Error::Encoding));
    }
}

#[test]
fn transactions() {
    struct Mock;
    impl Transmitter for Mock {
        type Error = ();
        fn transmit(&mut self, s: &[u8], twice: bool) -> Result<(), ()> {
            assert!(twice);
            assert_eq!(Frame::decode(s).unwrap().data(), 0xa5ff);
            Ok(())
        }
    }
    assert!(Target::Broadcast.command(0x25).unwrap().twice());
    let init = Frame::special(0xa5, 255).unwrap();
    init.send(&mut Mock).unwrap();
    assert_eq!(init.request(false, &mut [0; 8]).unwrap(), b"RA5FF\n");
    assert!(init.request(true, &mut [0; 8]).is_err());
    assert_eq!(response(b"00\r\n", true), Ok(Some(0)));
    assert_eq!(response(b"FF\n", true), Ok(Some(255)));
    assert_eq!(response(b"NONE\n", true), Ok(None));
    assert_eq!(response(b"ERR BUSY\n", true), Err(Error::Bridge));
    assert!(response(b"OK", false).is_err());
    assert!(Frame::raw(32, 1).is_err());
    assert!(Target::Short(64).command(0).is_err());
    assert!(Target::Group(16).level(0).is_err());
    assert!(Target::Broadcast.level(255).is_err());
    assert!(Target::Broadcast.scene(16).is_err());
}

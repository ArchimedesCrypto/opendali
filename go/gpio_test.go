package dali

import "testing"

type pins struct {
	now        uint32
	busy, late bool
	times      []uint32
	wave       []byte
}

func (p *pins) Micros() uint32 {
	p.now += 4
	if p.late && len(p.times) == 2 {
		p.now += 512
	}
	return p.now
}
func (p *pins) Release(high bool) {
	p.times = append(p.times, p.now)
	var value byte
	if high {
		value = 1
	}
	p.wave = append(p.wave, value)
}
func (p *pins) Read() bool { return !p.busy }

func TestGPIO(t *testing.T) {
	f, _ := (Target{Short, 3}).Command(0x42)
	p := &pins{now: ^uint32(0) - 23000}
	if err := f.Send(GPIO{p}); err != nil {
		t.Fatal(err)
	}
	if len(p.wave) != 81 || p.times[41]-p.times[1] < 36660 || p.times[41]-p.times[1] > 36700 {
		t.Fatal(p)
	}
	for _, start := range []int{1, 41} {
		if got, err := Decode(p.wave[start : start+40]); err != nil || got != f {
			t.Fatal(got, err)
		}
	}
	if err := f.Send(GPIO{&pins{busy: true}}); err != ErrBusy {
		t.Fatal(err)
	}
	if err := f.Send(GPIO{&pins{late: true}}); err != ErrTiming {
		t.Fatal(err)
	}
}

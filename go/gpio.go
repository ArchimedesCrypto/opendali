package dali

import "errors"

// Pins is the logic side of an isolated transceiver and a free-running
// microsecond timer. Use on a microcontroller with bounded interrupt latency.
type Pins interface {
	Micros() uint32
	Release(high bool)
	Read() bool
}

var ErrBusy = errors.New("dali: line busy")
var ErrTiming = errors.New("dali: missed GPIO deadline")

// GPIO implements Transmitter with absolute, rollover-safe deadlines.
type GPIO struct{ Pins }

func (g GPIO) Transmit(samples []byte, twice bool) error {
	if _, err := Decode(samples); err != nil {
		return err
	}
	if len(samples) == 24 {
		return ErrDirection
	}
	g.Release(true)
	var first uint32
	for copyIndex := 0; copyIndex < 2; copyIndex++ {
		idle := g.Micros()
		for g.Micros()-idle < 20000 {
			if !g.Read() {
				return ErrBusy
			}
		}
		start := g.Micros()
		if copyIndex == 1 && start-first >= 100000 {
			return ErrTiming
		}
		first = start
		var due uint32
		phase := 0
		for i := 0; i <= len(samples); i++ {
			for {
				elapsed := g.Micros() - start
				if elapsed > due+40 {
					g.Release(true)
					return ErrTiming
				}
				if elapsed >= due {
					break
				}
			}
			if i < len(samples) {
				g.Release(samples[i] == 1)
			}
			// The fractional period repeats every three half-bits.
			due += 417
			if phase == 1 {
				due--
			}
			phase++
			if phase == 3 {
				phase = 0
			}
		}
		if !twice {
			break
		}
	}
	return nil
}

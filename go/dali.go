// Package dali constructs DALI frames, encodes bus samples and drives SerialBridge.
package dali

import (
	"errors"
	"fmt"
)

const (
	Off          = 0
	Up           = 1
	Down         = 2
	StepUp       = 3
	StepDown     = 4
	RecallMax    = 5
	RecallMin    = 6
	QueryStatus  = 0x90
	QueryPresent = 0x91
	QueryActual  = 0xA0
)

var ErrRange = errors.New("dali: parameter out of range")
var ErrWave = errors.New("dali: invalid Manchester waveform")
var ErrDirection = errors.New("dali: invalid controller operation")

type Kind int

const (
	Short Kind = iota
	Group
	Broadcast
	Unaddressed
)

type Target struct {
	Kind  Kind
	Index int
}

func (t Target) address(device bool) (int, error) {
	if t.Index < 0 {
		return 0, ErrRange
	}
	switch {
	case t.Kind == Short && t.Index < 64:
		return t.Index * 2, nil
	case t.Kind == Group && (t.Index < 16 || device && t.Index < 32):
		return 128 + t.Index*2, nil
	case t.Kind == Broadcast && t.Index == 0:
		return 254, nil
	case t.Kind == Unaddressed && t.Index == 0:
		return 252, nil
	}
	return 0, ErrRange
}

// Frame has a private representation. Its zero value is invalid.
type Frame struct {
	bits int
	data uint32
}

func Raw(bits int, data uint32) (Frame, error) {
	if (bits != 8 && bits != 16 && bits != 24) || data>>bits != 0 {
		return Frame{}, ErrRange
	}
	return Frame{bits, data}, nil
}
func (f Frame) Bits() int      { return f.bits }
func (f Frame) Data() uint32   { return f.data }
func (f Frame) String() string { return fmt.Sprintf("%0*X", f.bits/4, f.data) }

func (t Target) Level(value int) (Frame, error) {
	a, err := t.address(false)
	if err != nil || value < 0 || value > 254 {
		return Frame{}, ErrRange
	}
	return Raw(16, uint32(a<<8|value))
}

func (t Target) Command(op int) (Frame, error) {
	a, err := t.address(false)
	if err != nil || op < 0 || op > 255 {
		return Frame{}, ErrRange
	}
	return Raw(16, uint32((a+1)<<8|op))
}

func (t Target) Scene(index int) (Frame, error) {
	if index < 0 || index > 15 {
		return Frame{}, ErrRange
	}
	return t.Command(0x10 + index)
}

func (t Target) Device(instance, op int) (Frame, error) {
	a, err := t.address(true)
	if err != nil || instance < 0 || instance > 255 || op < 0 || op > 255 {
		return Frame{}, ErrRange
	}
	return Raw(24, uint32((a+1)<<16|instance<<8|op))
}

func Special(code, parameter int) (Frame, error) {
	if code&1 == 0 || parameter < 0 || parameter > 255 || !(code >= 0xa1 && code <= 0xad ||
		code >= 0xb1 && code <= 0xbb || code >= 0xc1 && code <= 0xc9) {
		return Frame{}, ErrRange
	}
	return Raw(16, uint32(code<<8|parameter))
}

func (f Frame) Twice() bool {
	a, op := f.data>>8, f.data&255
	if f.bits != 16 {
		return false
	}
	if a == 0xa5 || a == 0xa7 {
		return true
	}
	if a&1 == 0 || a >= 0xa0 && a < 0xfc {
		return false
	}
	return op >= 0x20 && op <= 0x25 || op >= 0x2a && op <= 0x30 || op >= 0x40 && op <= 0x81
}

// Samples returns one byte per half-bit at 2400 samples/s, 1 for released.
func (f Frame) Samples() []byte {
	if f.bits == 0 {
		return nil
	}
	out := make([]byte, 0, 2*f.bits+8)
	out = append(out, 0, 1)
	for i := f.bits - 1; i >= 0; i-- {
		b := byte(f.data>>i) & 1
		out = append(out, 1-b, b)
	}
	return append(out, 1, 1, 1, 1, 1, 1)
}

func Decode(samples []byte) (Frame, error) {
	n := len(samples)
	if (n != 24 && n != 40 && n != 56) || samples[0] != 0 || samples[1] != 1 {
		return Frame{}, ErrWave
	}
	for _, b := range samples[n-6:] {
		if b != 1 {
			return Frame{}, ErrWave
		}
	}
	var data uint32
	for i := 2; i < n-6; i += 2 {
		a, b := samples[i], samples[i+1]
		if a > 1 || b > 1 || a == b {
			return Frame{}, ErrWave
		}
		data = data<<1 | uint32(b)
	}
	return Raw((n-8)/2, data)
}

// Transmitter schedules a complete transaction on a board's hardware timer or DMA.
type Transmitter interface {
	Transmit(samples []byte, twice bool) error
}

func (f Frame) Send(tx Transmitter) error {
	if f.bits < 16 {
		return ErrDirection
	}
	return tx.Transmit(f.Samples(), f.Twice())
}

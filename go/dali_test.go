package dali

import (
	"bytes"
	"fmt"
	"io"
	"os"
	"strings"
	"testing"
)

func TestVectors(t *testing.T) {
	data, err := os.ReadFile("testdata/vectors.txt")
	if err != nil {
		t.Fatal(err)
	}
	for _, row := range strings.Split(strings.TrimSpace(string(data)), "\n") {
		var op, kind, word, wave string
		var index, a, b int
		if _, err = fmt.Sscan(row, &op, &kind, &index, &a, &b, &word, &wave); err != nil {
			t.Fatal(err)
		}
		target := Target{map[string]Kind{"short": Short, "group": Group, "broadcast": Broadcast, "unaddressed": Unaddressed}[kind], index}
		var f Frame
		switch op {
		case "level":
			f, err = target.Level(a)
		case "command":
			f, err = target.Command(a)
		case "scene":
			f, err = target.Scene(a)
		case "special":
			f, err = Special(a, b)
		case "device":
			f, err = target.Device(a, b)
		case "reply":
			f, err = Raw(8, uint32(a))
		default:
			t.Fatal(row)
		}
		if err != nil || f.String() != word {
			t.Fatal(row, f, err)
		}
		samples := f.Samples()
		if len(samples) != len(wave) {
			t.Fatal(row)
		}
		for i, v := range samples {
			if v != wave[i]-'0' {
				t.Fatal(row, i)
			}
		}
		if v, err := Decode(samples); err != nil || v != f {
			t.Fatal(row, v, err)
		}
	}
}

func TestRoundTrip(t *testing.T) {
	for i := 0; i < 65536; i++ {
		f, _ := Raw(16, uint32(i))
		wave := f.Samples()
		if v, err := Decode(wave); err != nil || v != f {
			t.Fatal(i)
		}
		wave[i%len(wave)] ^= 1
		if _, err := Decode(wave); err == nil {
			t.Fatal(i)
		}
	}
}

func TestBridge(t *testing.T) {
	var requests bytes.Buffer
	port := struct {
		io.Reader
		io.Writer
	}{strings.NewReader("OpenDALI/1\r\nOK\n00\nNONE\nFF\nERR BUSY\n"), &requests}
	bridge, err := Connect(port)
	if err != nil {
		t.Fatal(err)
	}
	identify, _ := (Target{Short, 1}).Command(0x25)
	if !identify.Twice() {
		t.Fatal("identify requires repeat")
	}
	init, _ := Special(0xa5, 255)
	if _, _, err := bridge.Transfer(init, false); err != nil {
		t.Fatal(err)
	}
	q, _ := Target{Short, 0}.Command(QueryActual)
	for _, expected := range []int{0, -1, 255} {
		v, ok, err := bridge.Transfer(q, true)
		if err != nil || ok != (expected >= 0) || ok && int(v) != expected {
			t.Fatal(v, ok, err)
		}
	}
	if _, _, err := bridge.Transfer(q, true); err == nil {
		t.Fatal("missing bridge error")
	}
	if requests.String() != "?\nRA5FF\n"+strings.Repeat("Q01A0\n", 4) {
		t.Fatal(requests.String())
	}
}

func TestInvalid(t *testing.T) {
	if _, err := (Target{Short, 64}).Command(0); err == nil {
		t.Fatal("short")
	}
	if _, err := (Target{Group, 16}).Level(0); err == nil {
		t.Fatal("group")
	}
	if _, err := (Target{Broadcast, 0}).Level(255); err == nil {
		t.Fatal("mask")
	}
	if _, err := (Frame{}).Request(false); err == nil {
		t.Fatal("zero")
	}
}

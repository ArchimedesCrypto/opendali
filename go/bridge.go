package dali

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"strconv"
	"strings"
	"sync"
)

var ErrProtocol = errors.New("dali: invalid serial response, reopen bridge")

// Bridge serializes complete requests. The caller owns port configuration,
// deadlines and shutdown. Reopen after I/O or framing errors.
type Bridge struct {
	mu     sync.Mutex
	port   io.Writer
	reader *bufio.Reader
	failed bool
}

// Connect performs the version handshake after the board has booted.
func Connect(port io.ReadWriter) (*Bridge, error) {
	b := &Bridge{port: port, reader: bufio.NewReaderSize(port, 32)}
	line, err := b.exchange("?\n")
	if err != nil {
		return nil, err
	}
	if line != "OpenDALI/1" {
		return nil, ErrProtocol
	}
	return b, nil
}

func (b *Bridge) exchange(request string) (string, error) {
	if b.failed {
		return "", ErrProtocol
	}
	b.failed = true
	n, err := io.WriteString(b.port, request)
	if err != nil {
		return "", err
	}
	if n != len(request) {
		return "", io.ErrShortWrite
	}
	data, err := b.reader.ReadSlice('\n')
	if err != nil {
		return "", err
	}
	b.failed = false
	line := strings.TrimSuffix(string(data[:len(data)-1]), "\r")
	if strings.HasPrefix(line, "ERR ") {
		return "", fmt.Errorf("dali: %s", line)
	}
	return line, nil
}

func (f Frame) Request(query bool) (string, error) {
	if f.bits < 16 || query && f.Twice() {
		return "", ErrDirection
	}
	mode := "W"
	if query {
		mode = "Q"
	} else if f.Twice() {
		mode = "R"
	}
	return mode + f.String() + "\n", nil
}

// Transfer returns the reply byte and a flag indicating whether gear responded.
func (b *Bridge) Transfer(f Frame, query bool) (byte, bool, error) {
	req, err := f.Request(query)
	if err != nil {
		return 0, false, err
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	line, err := b.exchange(req)
	if err != nil {
		return 0, false, err
	}
	if (!query && line == "OK") || (query && line == "NONE") {
		return 0, false, nil
	}
	if query && len(line) == 2 && line == strings.ToUpper(line) {
		v, err := strconv.ParseUint(line, 16, 8)
		if err == nil {
			return byte(v), true, nil
		}
	}
	b.failed = true
	return 0, false, ErrProtocol
}

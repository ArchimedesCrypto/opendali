# OpenDALI for Go

The package name is `dali`. Build a frame with `(dali.Target{Kind: dali.Short, Index: 0}).Level(160)` and check its error. Use `frame.Samples()` for a DMA driver or `frame.Send(dali.GPIO{Pins: pins})` for a small controller with deterministic microsecond timing. The GPIO implementation only transmits. Provide the three board callbacks in `gpio.go`.

On a host, supply an already configured 115200 8N1 `io.ReadWriter` with timeouts. Wait for the Arduino SerialBridge sketch to boot, call `bridge, err := dali.Connect(port)`, then `value, replied, err := bridge.Transfer(frame, true)` for a query or pass `false` for a write. The caller closes the port. Run `go test ./...` and `go run ./cmd/lamp` from this directory.

Use one controller on the line and a rated galvanically isolated transceiver. Never attach GPIO directly to the DALI pair. Test timing on the intended hardware. General-purpose OS scheduling can interrupt software GPIO transmission.

# OpenDALI/1 serial protocol

Use 115200 baud, 8 data bits, no parity, one stop bit, no flow control. Open one connection per bridge. After board reset, allow the bootloader to finish, discard boot noise and send `?\n`. Require the exact version response before issuing commands.

Requests use **uppercase ASCII** followed by LF only. Responses end in CRLF. Send one request and consume its entire response before writing another. The sketch rejects malformed or overlong lines. A partial line persists until LF or reset.

| Request | Meaning | Successful reply |
| --- | --- | --- |
| `?` | Identify sketch, no bus access | `OpenDALI/1` |
| `W00A0` | Write one 16-bit frame, gear 0 to arc level 160 | `OK` |
| `R0163` | Send the same command twice, add gear 0 to group 3 | `OK` |
| `Q01A0` | Send once, await an 8-bit reply from gear 0 | Two hex digits or `NONE` |
| `W030001` | Raw 24-bit forward frame, shown for framing only | `OK` |

Each of W, R and Q accepts exactly four or six hex digits including leading zeros. R completes the matched pair locally so host scheduling cannot separate the copies. The bridge does no opcode or addressing validation beyond framing. Raw commands may alter settings or addresses. Use Q for a command that expects a reply. An OK indicates local transmission only.

* `ERR INPUT` means invalid line or operation.
* `ERR BUSY` means the line went active during the idle check.
* `ERR TIMING` means a transmit deadline was missed. A partial frame or first copy may already have gone out.
* `ERR FRAME` means the return signal was malformed, too early or conflicted. Identical simultaneous responses can be indistinguishable.
* `NONE` is a valid query outcome, distinct from a missing serial response, `00`, and `FF`.

Use a finite serial timeout such as one second. After a short write, timeout or unexpected response, close and resynchronize the connection before continuing. Check actual device state before retrying any state change. The host APIs do not automatically replay failed writes.

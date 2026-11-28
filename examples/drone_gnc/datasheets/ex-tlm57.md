# EX-TLM57: telemetry radio modem

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VCC | power | 5 V supply |
| 2 | GND | power | ground |
| 3 | TXD | out | UART data from the radio (received over the air), 3.3 V |
| 4 | RXD | in | UART data to the radio (to send), 3.3 V, 5 V tolerant |
| 5 | CTS_N | out | Clear to send, active low (optional) |
| 6 | RTS_N | in | Request to send, active low (optional; internal pull-down) |

## UART

- **57 600 baud** (factory default), 8 data bits, no parity, 1 stop bit.
- A transparent link: bytes written to RXD come out of the radio at the
  ground station, and the other way round.
- Flow control is optional. Without it, keep the average sent rate below
  **5 KiB/s**; the radio buffers up to 2 KiB and drops bytes beyond that.

# EX-GNSS10: GNSS receiver module, 10 Hz

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VCC | power | 3.3 V supply |
| 2 | GND | power | ground |
| 3 | TXD | out | UART data from the module |
| 4 | RXD | in | UART data to the module |
| 5 | PPS | out | Pulse per second, push-pull |
| 6 | RESET_N | in | Module reset, active low, internal pull-up (may be left open) |

## UART

- **115 200 baud** (factory default), 8 data bits, no parity, 1 stop bit;
  idle high. No flow control.
- The module sends NMEA 0183 sentences and the vendor's binary messages;
  the protocols are described in the module's protocol manual, not here.
- At 10 Hz the module sends about 100 bytes per solution.

## PPS

- One pulse every second, once the module has a fix. No pulses before.
- The **rising edge** marks the start of the GNSS second, to within
  ±50 ns.
- The pulse is high for **100 ms**.
- PPS is not related to any clock on the board.

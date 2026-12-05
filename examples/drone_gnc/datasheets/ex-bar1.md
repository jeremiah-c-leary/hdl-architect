# EX-BAR1: barometric pressure sensor

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VDD | power | 3.3 V supply |
| 2 | GND | power | ground |
| 3 | SCL | in | I²C clock |
| 4 | SDA | in/out | I²C data, open drain |

## I²C

- 7-bit address **0x58**.
- Fast mode, up to **400 kHz**. No clock stretching.
- Commands are single bytes: START, address + W, command, STOP.
- Results are read without a register address: START, address + R, the
  data bytes, NACK on the last, STOP.

## Measurement

1. Send the command **0x48** (convert pressure and temperature).
2. Wait for the conversion: **10 ms** maximum. While converting, the part
   NACKs its address.
3. Read **6 bytes**: pressure (24-bit unsigned, high byte first), then
   temperature (24-bit two's complement, high byte first).

The pressure is measured during the first half of the conversion.

| Command | Value | Description |
|---|---|---|
| CONVERT | 0x48 | Start one pressure and temperature conversion |
| RESET | 0x1E | Reset; ready again after 3 ms |

# EX-MAG3: 3-axis magnetometer

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VDD | power | 3.3 V supply |
| 2 | GND | power | ground |
| 3 | SCL | in | I²C clock |
| 4 | SDA | in/out | I²C data, open drain |

Pull-up resistors on SCL and SDA are on the board (2.2 kΩ to 3.3 V,
shared with the barometer).

## I²C

- 7-bit address **0x3C**.
- Standard mode (100 kHz) and fast mode (**400 kHz**). No clock stretching.
- Register write: START, address + W, register, data, STOP.
- Register read: START, address + W, register, repeated START, address + R,
  then the data bytes (the register address increments after each byte),
  NACK on the last byte, STOP.

## Measurement

- In continuous mode the magnetometer measures on its own internal timer,
  at the rate set in CTRL. It has no data-ready output; the STATUS
  register says when a new sample is ready.
- A read of the six data bytes always returns one consistent sample.

## Registers the FPGA uses

| Address | Name | Access | Description |
|---|---|---|---|
| 0x00 | ID | read | Always 0x4D |
| 0x01 | CTRL | read/write | 0x00 = standby (reset value), 0x13 = continuous at 100 Hz |
| 0x02 | STATUS | read | bit 0: 1 = a new sample since the last read of DATA |
| 0x03..0x08 | DATA | read | X, Y, Z: each 16-bit two's complement, low byte first |

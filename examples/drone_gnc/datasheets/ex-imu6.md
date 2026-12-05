# EX-IMU6: 6-axis IMU (accelerometer and gyroscope)

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VDD | power | 3.3 V supply |
| 2 | GND | power | ground |
| 3 | SCLK | in | SPI clock |
| 4 | SDI | in | SPI data in (from the controller: MOSI) |
| 5 | SDO | out | SPI data out (to the controller: MISO); high-impedance while CS_N is high |
| 6 | CS_N | in | SPI chip select, active low |
| 7 | DRDY | out | Data ready, push-pull, active high |
| 8 | NC | | not connected |

## Electrical

| Parameter | Min | Typ | Max | Unit |
|---|---|---|---|---|
| VDD | 3.0 | 3.3 | 3.6 | V |
| Input high, VIH | 2.3 | | | V |
| Input low, VIL | | | 0.8 | V |
| Output high, VOH (2 mA) | 2.9 | | | V |
| Output low, VOL (2 mA) | | | 0.4 | V |

## SPI

- **4-wire**, SPI **mode 3** (clock idles high; data is sampled on the
  rising edge of SCLK).
- SCLK up to **10 MHz** for every access.
- Each access starts with one address byte, most significant bit first:
  - bit 7: 1 = read, 0 = write;
  - bits 6..0: the register address.
- A read continues for as many bytes as SCLK runs; the address increments
  after each byte (a burst read).
- A write is the address byte, then one data byte.

| Timing | Symbol | Min | Unit |
|---|---|---|---|
| CS_N low to the first SCLK edge | tCSS | 20 | ns |
| Last SCLK edge to CS_N high | tCSH | 20 | ns |
| CS_N high between accesses | tCSW | 100 | ns |
| Data in setup to SCLK rising | tSU | 10 | ns |
| Data in hold after SCLK rising | tH | 10 | ns |
| SCLK falling to data out valid | tV | | 35 ns max |

## DRDY

- DRDY rises when a new sample is ready and falls when the first data
  register (0x1D) is read, or after 20 µs, whichever is first.
- The sample is taken internally within **0.5 µs before** DRDY rises.

## Registers the FPGA uses

| Address | Name | Access | Description |
|---|---|---|---|
| 0x0F | WHO_AM_I | read | Always 0x6C |
| 0x10 | ODR_CFG | read/write | Output data rate: 0x00 = off (reset value), 0x07 = 1 kHz, 0x09 = 4 kHz, 0x0A = 8 kHz |
| 0x11 | RANGE_CFG | read/write | Accelerometer and gyro full-scale ranges (see the full datasheet) |
| 0x12 | INT_CFG | read/write | bit 0: 1 = DRDY enabled (reset value 0) |
| 0x1D..0x2A | DATA | read | One sample, 14 bytes, in this order: ACCEL_X, ACCEL_Y, ACCEL_Z, TEMP, GYRO_X, GYRO_Y, GYRO_Z. Each is a 16-bit two's-complement value, high byte first. |

At power-up the IMU is off: the software sets ODR_CFG and INT_CFG before
any DRDY pulse appears. Ready 30 ms after VDD is valid.

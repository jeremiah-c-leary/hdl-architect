# EX-ESC30: 30 A electronic speed controller, DShot input

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins (signal connector)

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | SIG | in | DShot input, 3.3 V or 5 V logic, 10 kΩ pull-down |
| 2 | GND | power | signal ground |

The motor and battery connections are not the FPGA's concern.

## DShot600 input

- One frame is **16 bits**, most significant bit first:
  - bits 15..5: the 11-bit value;
  - bit 4: telemetry request (always 0 on this board: the ESC has no
    telemetry wire);
  - bits 3..0: the checksum.
- **Checksum:** take the 12 bits (value and telemetry bit) as `v`;
  checksum = `(v ^ (v >> 4) ^ (v >> 8)) & 0xF`.
- **Bit timing:** each bit lasts **1.67 µs** (600 kbit/s) and starts with
  SIG going high:

  | Bit | High for | Tolerance |
  |---|---|---|
  | 1 | 1.25 µs (75%) | ±0.1 µs |
  | 0 | 0.625 µs (37.5%) | ±0.1 µs |

- A frame takes about **26.7 µs**. SIG stays low for at least **2 µs**
  between frames.
- Frames may be sent at any rate up to **8 kHz**.

## Values

| Value | Meaning |
|---|---|
| 0 | Motor stopped (disarm) |
| 1..47 | Commands (not used on this board) |
| 48..2047 | Throttle, from minimum to maximum |

## Arming and signal loss

- The ESC arms after it receives value 0 continuously for **300 ms**.
- Once armed, if no valid frame arrives for **250 ms**, it stops the motor
  and disarms.

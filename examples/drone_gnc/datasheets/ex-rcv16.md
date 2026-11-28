# EX-RCV16: 16-channel RC receiver, SBUS output

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

## Pins

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VCC | power | 5 V supply (the receiver regulates its own logic) |
| 2 | GND | power | ground |
| 3 | SBUS | out | SBUS serial output, **3.3 V** logic, push-pull |

## SBUS output

- A UART at **100 000 baud**, 8 data bits, **even parity**, **2 stop
  bits**, with the logic **inverted**: idle is low, a start bit is high.
- One **25-byte** frame every **14 ms** (or 7 ms in fast mode, set in the
  receiver's binding menu).

| Byte | Contents |
|---|---|
| 0 | Header, 0x0F |
| 1..22 | 16 channels × 11 bits, packed least significant bit first: channel 1's bit 0 is byte 1's bit 0 |
| 23 | Flags: bit 0 = channel 17 (digital), bit 1 = channel 18 (digital), bit 2 = frame lost, bit 3 = failsafe |
| 24 | Footer, 0x00 |

- Channel values run from 172 (stick low) through 992 (centre) to 1811
  (stick high).
- **Frame lost:** set when the receiver missed a frame from the
  transmitter and repeated its last values.
- **Failsafe:** set when the radio link has been lost for more than 1 s;
  the channels then hold the failsafe values set at binding.

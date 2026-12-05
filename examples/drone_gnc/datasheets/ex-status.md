# Status indicators: EX-LED-G, EX-LED-R, EX-LED-B and EX-BZ3K

*Example Devices. Fictional parts, for the HDL Architect worked example.
Interface information only.*

## LEDs

Three LEDs, each driven directly by one FPGA pin through a resistor on the
board.

| LED | Part | Use on this board | Pin drive |
|---|---|---|---|
| Green | EX-LED-G | Armed | high = on, 2 mA |
| Blue | EX-LED-B | GNSS fix | high = on, 2 mA |
| Red | EX-LED-R | Fault | high = on, 2 mA |

## Buzzer (EX-BZ3K)

An active buzzer: it makes its own 3 kHz tone.

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | IN | in | Logic input, 3.3 V: high = sound, low = silent. 1 mA. |
| 2 | GND | power | ground |

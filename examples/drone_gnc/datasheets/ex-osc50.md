# EX-OSC50: 50 MHz oscillator

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | OE | in | Output enable, active high (tied high on this board) |
| 2 | GND | power | ground |
| 3 | OUT | out | Clock output, 3.3 V LVCMOS |
| 4 | VDD | power | 3.3 V supply |

| Parameter | Value |
|---|---|
| Frequency | 50.000 MHz |
| Stability | ±25 ppm, over temperature and ageing |
| Duty cycle | 45% to 55% |
| Period jitter | 3 ps rms |
| Start-up time | 5 ms maximum after VDD is valid |

On this board the one output feeds both the FPGA's programmable logic and
the processor's reference clock input.

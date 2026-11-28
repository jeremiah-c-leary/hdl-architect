# EX-RST200: reset supervisor, 200 ms

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

| Pin | Name | Direction | Description |
|---|---|---|---|
| 1 | VDD | power | the monitored 3.3 V supply |
| 2 | GND | power | ground |
| 3 | MR_N | in | Manual reset, active low, internal pull-up (a button on this board) |
| 4 | RESET_N | out | Reset output, active low, push-pull |

- RESET_N is low while VDD is below **2.93 V**, and stays low for
  **200 ms** minimum (280 ms maximum) after VDD rises above it.
- Pressing MR_N holds RESET_N low, and for 200 ms after release.
- RESET_N is not related to any clock.

On this board RESET_N goes to the processor's power-on reset and to a
programmable-logic pin.

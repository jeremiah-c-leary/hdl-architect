# Step 4: what the actions cover, and what is open

The FPGA's 36 performed actions (2026-11-28, 14:46) against the design
package's requirements (section 5) and its parts (section 3). Tick an item
when it is settled.

## Requirements

| Req | What it asks | Action(s) now | Status |
|---|---|---|---|
| FC-01 | One time base: 1 µs, 40+ bits, never wraps | none | **Open**: the counter itself is not an action, but does the software read the time (to relate timestamps to its own clock)? If so, an action such as `software_reads_the_time` |
| FC-02 | Timestamps within 1 µs of data-ready and PPS edges | `PPS_asserts` | **Gap**: the IMU data-ready edge has no action (see FC-03) |
| FC-03 | No IMU sample lost at 8 kHz | none | **Gap**: the flow the IMU starts: data-ready → the FPGA reads 14 bytes → timestamps → buffers. `Reading_IMU_Sample` was deleted; its action def is still there to reuse |
| FC-04 | Interrupt within 5 µs of the 8th sample | none | **Gap**: part of the same flow, or its own action (`IMU_interrupt`) |
| FC-05 | IMU sample to motor frames within 500 µs | none | **Gap**: the control loop end to end (IMU sample ready → software → ESC frames) |
| FC-06 | All four motor frames start within 5 µs of one request | `Software_Commands_ESC_1` to `_4` | **Ambiguous**: four actions read as four requests; one action for the four fits FC-06 |
| FC-10 | Motors stopped unless armed | `Start_the_motors` | **Gap**: disarming (by the software) has no action |
| FC-11 | Arming is a deliberate two-step sequence | `Start_the_motors`? | **Ambiguous**: is `Start_the_motors` the arming sequence, or throttle once armed? |
| FC-12 | Software signals the watchdog every loop; 10 ms silence disarms | `Software_starts_watchdog`, `Watchdog_expires` | **Gap**: the recurring "software signals the watchdog" |
| FC-13 | From reset, motors stopped until first armed | `Startup_sequence` | **Ambiguous**: does Startup_sequence cover the motor outputs? |
| FC-14 | Report RC lost | `Receiver_Communications_Lost` | Covered |
| FC-20 | (An assumption: those inputs are asynchronous) | none | Not an action: a note on the actions that read PPS, RC and GNSS (they synchronise first) |

## Parts

| Part | Action(s) now | Status |
|---|---|---|
| IMU | `software_writes_to_an_IMU_register`, `software_reads_from_IMU_register`, `software_writes_to_IMU`, `software_reads_from_IMU`, `software_commands_scheduled_IMU_reads` | **Ambiguous**: two pairs that may be the same (register access vs reading the buffered samples?); the data-ready flow is missing (FC-03) |
| Magnetometer | `Software_writes_to_magnetometer_register`, `software_reads_from_magnetometer_register`, `software_commands_scheduled_magnetometer_reads` | **Ambiguous**: does "reads from register" mean the device's register, or the latest sample the FPGA keeps? |
| Barometer | `software_writes_to_barometer`, `Software_reads_from_barometer`, `software_commands_scheduled_barometer_reads` | **Ambiguous**: as the magnetometer |
| GNSS | `Software_commands_the_gnss`, `message_received_from_gnss`, `PPS_asserts`, `software_commands_reset_of_gnss`, `software_commands_removal_of_reset_to_gnss` | Covered |
| RC receiver | `Data_from_RC_receiver_received`, `Receiver_Communications_Lost` | Covered (frames with parity or framing errors are dropped: part of "received"?) |
| Telemetry radio | `Software_transmits_on_telemetry_radio`, `Data_received_on_telemetry_radio` | **Ambiguous**: flow control (CTS pauses sending, RTS when the receive buffer is full): part of these two, or its own? |
| ESCs | `Software_Commands_ESC_1` to `_4` | See FC-06 |
| LEDs and buzzer | 8 set/clear actions | Covered |
| Clock and reset | `Startup_sequence` | Covered (see FC-13) |
| DDR, QSPI | none | Left out on purpose: the PS's own |

## Housekeeping

- [ ] The FC numbers in each action's description (no action has one yet).
- [ ] Five action defs nothing performs (left by Delete): `Reading_IMU_Sample`,
      `Software_Enables_FPGA_IMU_sampling`,
      `software_enables_FPGA_sampling_magnetometer`,
      `software_enables_FPGA_Sampling_of_barometer`,
      `software_command_FPGA_to_monitor_IMU`. Reuse, or remove outside HA 2.

## In short

Gaps: the IMU data-ready flow (FC-02 to 04), the control loop end to end
(FC-05), disarming (FC-10), the watchdog signal (FC-12). Ambiguous: the
ESC actions as one request (FC-06), what `Start_the_motors` and
`Startup_sequence` cover (FC-11, 13), the IMU and sensor read/write pairs,
the time base (FC-01), and telemetry flow control.

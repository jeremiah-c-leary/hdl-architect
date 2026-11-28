# Step 4: what the actions cover, and what is open

The FPGA's 36 performed actions (2026-11-28, 14:46) against the design
package's requirements (revision B) (section 5) and its parts (section 3). Tick an item
when it is settled.

## Requirements

| Req | What it asks | Action(s) now | Status |
|---|---|---|---|
| FC-01 | One time base: 1 µs, 40+ bits, never wraps | `software_enables_timestamp_counter` | **Covered**: the software starts it; the timestamps come with the data |
| FC-02 | Timestamps within 1 µs of data-ready and PPS edges | `PPS_asserts`, `software_commands_scheduled_read_of_IMU` | **Decided**: the IMU's part is in the scheduled read; to confirm in the breakdown (step 6) |
| FC-03 | No IMU sample lost at 8 kHz | `software_commands_scheduled_read_of_IMU` | **Decided**: part of the scheduled read; to confirm in step 6 |
| FC-04 | (Rev B) Interrupt within 5 µs of storing every eighth sample | `software_commands_scheduled_read_of_IMU` | **Decided**: part of the scheduled read; to confirm in step 6 |
| FC-05 | (Rev B) Store an IMU sample within 15 µs of its data-ready edge | `software_commands_scheduled_read_of_IMU` | **Decided**: part of the scheduled read, with FC-02 to 04; the end-to-end budget is the loop's, not an FPGA action |
| FC-06 | All four motor frames start within 5 µs of one request | `software_commands_ESC_1_through_4` | **Covered**: one action for the four (the individual ones removed) |
| FC-10 | Motors stopped unless armed | `software_arms_motors`, `software_disarms_motors` | **Covered** |
| FC-11 | Arming is a deliberate two-step sequence | `software_arms_motors` | **Covered** (the two steps are inside it; step 6) |
| FC-12 | Software signals the watchdog every loop; 10 ms silence disarms | `Software_starts_watchdog`, `software_updates_watchdog`, `software_lets_watchdog_expire` | **Covered**: start, the everyday signal, and the failure case |
| FC-13 | From reset, motors stopped until first armed | `system_releases_reset_to_fpga` | **Covered**: the FPGA coming out of reset (motor outputs send "stopped"; the ESCs arm on it) |
| FC-14 | (Rev B) Flag "RC lost" and interrupt the software after 100 ms with no good frame | `Receiver_Communications_Lost` | **Covered** |
| FC-20 | (Rev B) Synchronise every input no FPGA clock times: IMU data-ready, GNSS PPS and RX, RC SBUS, telemetry RX and CTS_N | (inside the actions that read them) | **Covered** by those actions; shows in step 6 as a synchroniser in each path |

## Parts

| Part | Action(s) now | Status |
|---|---|---|
| IMU | `software_writes_to_an_IMU_register`, `software_reads_from_IMU_register`, `software_writes_to_IMU`, `software_reads_from_IMU`, `software_commands_scheduled_IMU_reads` | **Resolved** (pattern, as the magnetometer). **Done**: one direct-access pair, `software_reads_schedule_IMU_data`. the data-ready flow is part of `software_commands_scheduled_read_of_IMU` (FC-02 to 04) |
| Magnetometer | `Software_writes_to_magnetometer_register`, `software_reads_from_magnetometer_register`, `software_commands_scheduled_magnetometer_reads` | **Resolved** (pattern): direct access is `software_reads/writes_…`; `software_commands_scheduled_…` hands reading to the FPGA. **Done**: `software_reads_scheduled_magnetometer_data` |
| Barometer | `software_writes_to_barometer`, `Software_reads_from_barometer`, `software_commands_scheduled_barometer_reads` | **Resolved** (pattern, as the magnetometer). **Done**: `software_read_scheduled_barometer_data` |
| GNSS | `Software_commands_the_gnss`, `message_received_from_gnss`, `PPS_asserts`, `software_commands_reset_of_gnss`, `software_commands_removal_of_reset_to_gnss` | Covered |
| RC receiver | `Data_from_RC_receiver_received`, `Receiver_Communications_Lost` | Covered (frames with parity or framing errors are dropped: part of "received"?) |
| Telemetry radio | `Software_transmits_on_telemetry_radio`, `Data_received_on_telemetry_radio` | **Decided**: flow control (CTS pauses sending, RTS when the receive buffer is full) is part of these two |
| ESCs | `software_commands_ESC_1_through_4` | Covered (FC-06) |
| LEDs and buzzer | 8 set/clear actions | Covered |
| Clock and reset | `system_releases_reset_to_fpga` | Covered (FC-13) |
| DDR, QSPI | none | Left out on purpose: the PS's own |

## Housekeeping

- [x] The FC numbers: kept in this catalogue's requirements table for now
      (decided 2026-11-28); into each action's description once actions
      have Properties… (with the step 6 work).
- [ ] Seventeen action defs nothing performs (the nine below, `Software_Commands_ESC_1` to `_4`,
      `Start_the_motors`, `Watchdog_expires`, `Startup_sequence`, `software_commands_scheduled_IMU_reads`) (left by Delete): `Reading_IMU_Sample`,
      `software_writes_to_an_IMU_register`, `software_reads_from_IMU_register`,
      `Software_Enables_FPGA_IMU_sampling`,
      `software_enables_FPGA_sampling_magnetometer`,
      `software_enables_FPGA_Sampling_of_barometer`, `software_writes_to_IMU`,
      `software_reads_from_IMU`, `software_command_FPGA_to_monitor_IMU`.
      Reuse, or remove outside HA 2.

## Decisions

- Configuration of the sensors is the software's job, through direct
  access (no gates for a once-only job). The magnetometer's CTRL = 0x13
  write is the software's.
- The barometer keeps direct access: not needed in operation, useful in
  integration.

## In short

Every requirement (FC-01 to FC-20, revision B) and every part has an
action: 37 actions. FC-02 to FC-05 are decided to sit inside
`software_commands_scheduled_read_of_IMU`, and FC-11's two steps inside
`software_arms_motors`: both to confirm when broken down in step 6. The
mapping stays in this file until actions have descriptions in HA 2. Left:
17 unused action defs (housekeeping).

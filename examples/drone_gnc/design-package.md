# Drone flight controller: FPGA design package

| | |
|---|---|
| Document | DGNC-SYS-001, revision B |
| From | Systems engineering |
| To | FPGA design |
| Status | Released for FPGA architecture |

> **This is a made-up system**, written for the HDL Architect worked
> example. Its figures are typical of a small quadcopter, but they are
> not taken from any real part's datasheet. Check each protocol's details
> (SBUS, DShot) against its own specification before implementing it.

## 1. The system

The drone is a small quadcopter. Its flight controller board holds one
FPGA with a hard processor (a SoC). The FPGA *is* the flight controller:

- it reads the sensors that tell the drone where it is and how it is
  moving (navigation);
- its software decides where the drone should go (guidance) and how
  hard to drive each motor to get there (control);
- it drives four motors through their ESCs (electronic speed
  controllers);
- it listens to the pilot's commands and reports to a ground station.

This package describes everything outside the FPGA and what the FPGA must
do with it. How the FPGA is organised inside is the FPGA designer's
decision.

![System diagram: the FPGA in the middle, sensors on the left, radios at the top, motors on the right, memory, clock and reset below](system-diagram.svg)

## 2. Software and programmable logic

| The processor's software does | The programmable logic does |
|---|---|
| Sensor fusion: estimating attitude, velocity and position | Talk to every part around the FPGA, at that part's own timing |
| Guidance: the flight plan and the pilot's commands | Timestamp every sensor sample with one shared time base |
| The control loop, once every 1 ms (1 kHz) | Buffer samples, so the software never misses one |
| Mission logic, arming decisions and the telemetry protocol | Send the four motor commands together, on the software's request |
| Configuring each sensor at start-up | Stop the motors by itself if the software stops responding (section 5) |

The software reaches the programmable logic through memory-mapped
registers, and the programmable logic signals the software with
interrupts. The register layout is the FPGA designer's to choose.

## 3. The parts around the FPGA

Each part's datasheet (pins, levels, interface timing) is in
[`datasheets/`](datasheets/README.md). Where this section and a datasheet
disagree, ask systems engineering.

| Part | Part number |
|---|---|
| IMU | EX-IMU6 |
| Magnetometer | EX-MAG3 |
| Barometer | EX-BAR1 |
| GNSS receiver | EX-GNSS10 |
| RC receiver | EX-RCV16 |
| Telemetry radio | EX-TLM57 |
| ESCs (four) | EX-ESC30 |
| Status LEDs and buzzer | EX-LED-G, EX-LED-B, EX-LED-R, EX-BZ3K |
| Oscillator | EX-OSC50 |
| Reset supervisor | EX-RST200 |
| DDR memory | EX-DDR4-8G16 |
| Boot flash | EX-QSPI256 |

### 3.1 IMU (accelerometer and gyroscope)

The IMU is the most important sensor: the control loop runs on its data.

- **Interface:** SPI, mode 3, up to 10 MHz, plus a *data-ready* output.
- **Rate:** the IMU produces a new sample 8000 times a second (8 kHz).
  It raises data-ready for each one.
- **What the FPGA does:**
  - on each data-ready edge, reads the sample: 14 bytes (three
    accelerations, a temperature and three rotation rates, each 16 bits);
  - timestamps the data-ready edge;
  - keeps at least 16 samples in a buffer;
  - interrupts the software once every 8 samples (1 kHz), to start the
    control loop.
- **At start-up:** the software configures the IMU by reading and
  writing its registers over the same SPI bus, before the FPGA starts
  streaming.

A sample read takes about 12 µs at 10 MHz (15 bytes, counting the address
byte), so the bus is busy about 10% of the time.

### 3.2 Magnetometer

- **Interface:** I²C at 400 kHz, sharing the bus with the barometer.
- **Rate:** read 100 times a second (every 10 ms), 6 bytes each time.
- **What the FPGA does:** reads it on that schedule without the
  software's help, timestamps each reading, and keeps the latest one for
  the software.

### 3.3 Barometer

- **Interface:** the same I²C bus as the magnetometer.
- **Rate:** 50 times a second (every 20 ms). Each reading has two steps:
  1. send a "convert" command;
  2. at least 10 ms later, read 6 bytes (pressure and temperature).
- **What the FPGA does:** runs that sequence on its own schedule,
  timestamps each reading, and keeps the latest one for the software.

Both devices together use well under 10% of the I²C bus.

### 3.4 GNSS receiver

- **Interface:** a UART at 115 200 baud (8 data bits, no parity, 1 stop
  bit) in both directions, plus a **PPS** (pulse-per-second) output.
- **Rate:** 10 position solutions a second, about 100 bytes each.
- **What the FPGA does:**
  - receives bytes into a buffer of at least 512 bytes, and interrupts
    the software when a message has arrived or the buffer is half full;
  - sends configuration bytes that the software writes;
  - timestamps the rising edge of PPS, using the same time base as the
    sensors, so the software can line the sensor times up with GNSS
    time.

The GNSS protocol itself is decoded in software.

### 3.5 RC receiver (the pilot's commands)

- **Interface:** SBUS: a UART at 100 000 baud, 8 data bits, even parity,
  2 stop bits, with the logic levels inverted.
- **Rate:** one 25-byte frame every 14 ms (7 ms in the receiver's fast
  mode).
- **What the FPGA does:**
  - decodes each frame into 16 channel values (11 bits each) and the
    frame's two status flags (frame lost and failsafe);
  - rejects frames with parity or framing errors;
  - timestamps each good frame and interrupts the software;
  - flags "RC lost" and interrupts the software if no good frame
    arrives for 100 ms.

### 3.6 Telemetry radio (the ground-station link)

- **Interface:** a UART at 57 600 baud (8 data bits, no parity, 1 stop
  bit) in both directions.
- **What the FPGA does:** moves bytes between the radio and the
  software, with a buffer of at least 1 KiB each way. The telemetry
  protocol is in software.

### 3.7 ESCs and motors

- **Interface:** one DShot600 output per ESC (four outputs). DShot600
  sends a 16-bit frame at 600 kbit/s:
  - an 11-bit throttle value;
  - one telemetry-request bit;
  - a 4-bit checksum.

  A frame takes about 27 µs. A throttle value of 0 means "motor
  stopped"; 48 to 2047 is the throttle range.
- **Rate:** once per control loop (1 kHz).
- **What the FPGA does:**
  - holds the four throttle values the software writes;
  - adds each checksum;
  - starts all four frames together, within 5 µs of the software's
    request.

### 3.8 Status LEDs and buzzer

Three LEDs (armed, GNSS fix, fault) and a buzzer, each simple on/off
outputs set by the software.

### 3.9 Processor memory, clock and reset

- **DDR memory and boot flash (QSPI)** belong to the processor. The FPGA
  designer configures the processor for them; the programmable logic
  does not use them.
- **Oscillator:** a 50 MHz clock into the programmable logic. The
  processor has its own clock from the same board.
- **Reset supervisor:** an active-low power-on reset, held low for at
  least 200 ms after power is good.
- **JTAG:** a header for programming and debugging.

## 4. Rates at a glance

| Part | Interface | How often | Data each time | Interrupt to software |
|---|---|---|---|---|
| IMU | SPI 10 MHz + data-ready | 8 kHz | 14 bytes | every 8 samples (1 kHz) |
| Magnetometer | I²C 400 kHz (shared) | 100 Hz | 6 bytes | no (latest value kept) |
| Barometer | I²C 400 kHz (shared) | 50 Hz | 6 bytes | no (latest value kept) |
| GNSS | UART 115 200 | 10 Hz | ~100 bytes | per message or half-full buffer |
| GNSS PPS | one input | 1 Hz | timestamp | yes |
| RC receiver | SBUS (UART 100 000) | every 14 ms | 25 bytes | per frame, and on RC lost |
| Telemetry | UART 57 600 | as needed | bytes | per message or half-full buffer |
| ESCs (×4) | DShot600 | 1 kHz | 16 bits each | no |
| LEDs, buzzer | on/off outputs | as needed | 1 bit each | no |

## 5. Requirements

| ID | Requirement |
|---|---|
| FC-01 | All timestamps come from one free-running counter with 1 µs resolution, at least 40 bits wide, so it never wraps while the drone is powered. |
| FC-02 | A sensor's timestamp is within 1 µs of the event it marks (a data-ready or PPS edge). |
| FC-03 | No IMU sample is lost at 8 kHz, provided the software services each interrupt within 1 ms. |
| FC-04 | The FPGA shall interrupt the software within 5 µs of storing every eighth IMU sample. |
| FC-05 | The FPGA shall store an IMU sample within 15 µs of its data-ready edge. Together with FC-04 and FC-06, this keeps the FPGA's share of the control loop under 25 µs. (The loop's budget, from the last IMU sample used to the start of the motor frames, is 500 µs; the rest, at least 475 µs, is the software's: a software requirement, not the FPGA's.) |
| FC-06 | All four motor frames start within 5 µs of the software's request. |
| FC-10 | The motor outputs send "stopped" (0) unless the system is armed. |
| FC-11 | Arming needs a deliberate two-step sequence from the software, so a single stray register write cannot arm the motors. |
| FC-12 | The software must signal a safety watchdog every control loop. If it does not for 10 ms, the FPGA disarms on its own: it sends "stopped" to all four ESCs and keeps doing so until the software re-arms. |
| FC-13 | From reset until the software first arms, the motor outputs send "stopped". |
| FC-14 | The FPGA shall flag "RC lost" and interrupt the software when no good RC frame has arrived for 100 ms (section 3.5). (What the drone then does, such as landing, is a software requirement.) |
| FC-20 | The FPGA shall synchronise every input that no FPGA clock times before using it: the IMU's data-ready, the GNSS PPS and UART receive line, the RC receiver's SBUS line, and the telemetry radio's receive line and CTS_N. (These come from parts with their own clocks; the SPI and I²C inputs are timed by the FPGA's own clocks.) |

## 6. Not in this revision

These may come in a later revision. They are listed so the FPGA design
can leave room for them:

- an optical-flow sensor and a rangefinder (SPI or UART), for holding
  position indoors;
- a second IMU, for redundancy;
- ESC telemetry (bidirectional DShot);
- a battery voltage and current monitor (likely on the I²C bus).

## 7. Questions back to systems engineering

The FPGA designer should answer or raise these during architecture:

- the clock frequency of the programmable logic (derived from the 50 MHz
  oscillator);
- whether the processor needs a debug path to the registers that does
  not go through software;
- how much margin each buffer needs beyond the minimums above.

## Revision history

| Revision | Date | Change |
|---|---|---|
| A | 2026-11-27 | First release, for FPGA architecture. |
| B | 2026-11-28 | Parts list and datasheets added (section 3). FC-04, FC-05, FC-14 and FC-20 rewritten as things the FPGA shall do (questions from FPGA design): FC-05 stated the loop's end-to-end budget, which the FPGA cannot meet alone; FC-14 gave the software a job; FC-20 stated a fact about the board, and now also names the IMU's data-ready and the telemetry radio's lines, which it had missed. |

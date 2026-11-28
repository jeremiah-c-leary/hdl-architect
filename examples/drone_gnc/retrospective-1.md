# Retrospective 1: steps 1 and 2

The drone trial's first phase (2026-11-27 and 28): setting up the project,
and the FPGA's ports for every part around it. The details, with times and
the user's words, are in [log.md](log.md).

## The numbers

| Step | Elapsed | Pauses | Work | Result |
|---|---|---|---|---|
| 1. Set up the project (first try) | 22:03 to 22:17 | | 14 min | Blocked: HA 2 could not start a design from an empty folder |
| 1. Set up the project (redo) | 22:35 to 22:41 | | 6 min | New design from the Start box |
| 2. The FPGA's ports | 08:03 to 11:42 | 126 min | 93 min | 24 ports, 2 new interfaces, 4 ports excluded from the HDL |

Port by port in step 2:

| Port | Time | Where the time went |
|---|---|---|
| IMU_SPI (the first) | 11 min | Finding out how to give a port an interface |
| IMU_DRDY | 4 min | Choosing BitIn from a flat list with no descriptions |
| MB_I2C (first with the new menu) | about 1 min | "I can't think of something with less friction" |
| UartTX/UartRX (first new interface) | about 15 min | A cancelled attempt, a typo, the Boolean default field |
| DShot600Out/In (second new interface) | about 4 min | Reading the datasheet |
| The rest | 1 to 2 min each | Mostly reading datasheets |

## What went well

- **The quick start, once it existed.** The redo of step 1 went README →
  quick start → Start box → an FPGA sheet in 6 minutes, and the quick start
  was where the user went back to the next morning.
- **Interface-first ports.** "The selection through the expanding
  submenus. The attributes of the port in the window. That was excellent
  actually." Ports went from 11 minutes to about 1.
- **New interface… covered every interface the library lacked.** SBUS
  needed none: a UartRX with settings (100 000 baud, even parity, 2 stop
  bits, inverted).
- **Exclude from the HDL** let the processor's dedicated pins (DDR, QSPI,
  its reference clock and reset) be drawn without being HDL ports.
- **Datasheets.** Reading them found what the package left out: the GNSS
  module's reset, the radio's flow-control pins, the IMU's 4-wire SPI.
- **Fixing blockers mid-trial** (twice) kept the trial moving, and the
  pauses keep the step times honest.

## What the trial changed

Built during the phase, each on its own branch, merged into the trial
branch, not yet in a PR:

- `new-design`: the Start box, `ha new`, the standard library shipped with
  HA and copied into each design, `docs/quick-start.md`.
- `interface-menu`: interface families, Add a port ▸ family ▸ interface,
  the New port window with settings, Set interface ▸, Properties…, New
  interface…, `@ExcludeFromHdl` (schema 0.11, checked in SysON), submenus,
  dragging an interface onto a port removed.
- The example: datasheets for every part, and a parts list in the design
  package.

## What is still in the way

Grouped by theme. Each was logged as a candidate fix.

### A. Bugs in what was just built

1. A port with no interface and **Exclude from the HDL** stops `ha gen
   vhdl` ("the port has no port def yet"). DDR and BOOT_FLASH_QSPI are
   such ports, so step 9 will hit it.
2. The IR's instance name splits "FPGA" into `drone_control_f_p_g_a`.
3. New interface…: a setting's default is a narrow free-text box; a
   Boolean must be typed exactly `true` or `false`.
4. New interface…: **+ Add** leaves the focus on the button, not in the
   new row.
5. Cancel and Create look the same; the first interface was cancelled by
   mistake.
6. `ha check` does not notice a port redefining a setting its interface
   does not have (`buad` would have stayed a silent typo).

### B. Finding things out

7. A **menu bar** (File, Edit, View, Check, Help), with the help shown
   inside HA 2. Right-click only helps when you know what to right-click.
8. The hint line under the sheet: drop the default text; a status strip
   at the bottom of the window, under every dock, for gesture hints and
   failure messages.
9. Nothing explains the dashed outline of an excluded port.
10. The quick start has no "open your design again" section.
11. The launcher's restart message assumes a tab is open.

### C. Editing

12. **Edit interface… and Delete interface** (a typo in a setting needed a
    scripted edit: the trial's only edit outside HA 2). The sidebar's
    Interfaces list could become their home; otherwise it goes.
13. **Properties… as the one place for a port**: the name editable there;
    the menu's Name…, Description… and Rename… go.
14. Windows you can move, so a window does not hide what you need to see.
15. A series name: after ESC_1_COM, suggest ESC_2_COM.
16. The browser's `prompt()` and `alert()` are still used elsewhere (names
    of parts, definitions).

### D. Values

17. **Enumerations** for settings with a fixed set of values (parity,
    active): the model now has `none`/`None` and `high`/`High`/`Low`.
18. **Units**: type 50 MHz or 50 %, see them back that way. A duty cycle
    of 50.0 went in where the library means 0.5.
19. On an input, say that frequency and duty cycle are what the port
    requires of the clock it receives.
20. Edge vs level sensitivity has no setting ("rising edge" went into
    `active`).

### E. The library

21. Replace UartDte/UartDce (RS-232 jargon) with a UartTx/UartRx pair with
    settings, as the user defined for the design.

### F. The model

22. **A system level**: a sheet above the FPGA with the parts on the
    board, each with ports from its datasheet, connected to the FPGA. HA 2
    cannot make one; the original task list assumed it could (Claude's
    mistake). It is also where the GNSS ports' grouping belongs.
23. A clock or reset going to a chip is both a wire and a net: show it on
    the drawing as well as in the reset tree.
24. The generated entity could group its ports by the board part they
    connect to (needs 22).

### G. The example

25. Datasheet files named for their part numbers (`ex-status.md` was
    missed).
26. Questions back to systems engineering: what an I²C reading's
    timestamp marks (FC-02); the GNSS reset pin; the oscillator's and
    reset supervisor's PL pins, unused now that the PS clocks and resets
    the PL.

## How the trial itself went

- **Thinking aloud produced design.** Interface-first ports, Exclude from
  the HDL, the UART Tx/Rx pair and the system level all came from the user
  describing what they expected while working.
- **Two blockers, both found in the first minutes of a step**, both fixed
  in a pause. Without them, step 2's work would have been well under an
  hour.
- **Claude's mistakes:** the task list assumed a system level HA 2 cannot
  build; a few times in chat were guessed rather than read from the clock
  (the log's are right); the Boolean default field and the + Add focus
  were not tried with the keyboard before handing over.
- **Open decision:** the name `@ExcludeFromHdl` is a working name.

## The user's view (after reading this)

- "The usage steps I wrote for the cascading submenus seemed to
  communicate the intent well. The grouping of the interfaces worked
  well." (The prose walkthrough before building, as with earlier
  features.)
- "93 minutes seems like a long time. The only way it would be quicker is
  if there were library [part defs] for the external parts we are using.
  Then it would have been just connecting ports to the FPGA." This joins
  F.22: with a hardware part library (each part's ports from its
  datasheet, written once) and a system level, the FPGA's ports could come
  from connecting the parts, not from reading datasheets port by port.

## Before step 3

Group A is small, in code written this week, and step 9 will hit the
first item. The rest can wait for the end of the trial, when the log is
complete and the fixes can be ordered together. The user agreed: group A
is fixed before step 3.

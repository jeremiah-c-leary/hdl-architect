# Drone flight controller: trial log

A trial of HDL Architect on a new design, from the systems engineer's
design package (`design-package.md`) to a model and its generated files.
The aims are to:

- find the friction points;
- record how long each task takes;
- if it goes well, become the worked example's walkthrough.

How the log is kept:

- Claude keeps it during the sessions. Entries are timestamped and give
  the user's own words in quotes.
- Fixes are noted as *candidate fixes* and are not made during the trial,
  unless something blocks it. The log should show the tool as it was.
- The rule is HA 2 and the generators only, with no hand-editing of the
  model JSON. Being tempted to hand-edit is itself a finding.
- Locations use `[Sheet]<Element>`.

## Starting state (2026-11-27)

- **HDL Architect:** `main` at 43ffd0e (PR #46 merged, the memory map
  view). The user guide is `docs/ha2.md`.
- **Input:** `design-package.md` and `system-diagram.svg`, revision A. The
  user has read them and has not used SBUS or DShot600 before.
- **Model:** nothing yet. The design's files will go in this folder.
- **Not available:** Vivado. Anything that needs it stops there.

## Tasks

Rough order, so that times can be compared between tasks. The user may
take them in any order; each task gets a heading below when it starts.

1. Read the design package and decide the FPGA's subsystems.
2. Set up the project (`ha.toml`, library, an empty top).
3. The parts around the FPGA (IMU, GNSS, ESCs, ...) and the FPGA's ports.
4. The subsystems and their blocks.
5. Connections.
6. Clocks and resets.
7. The memory map: the root, crossbars and windows.
8. Actions (the IMU-to-motor sequence).
9. Checks, reports and generated files.

## Template

    ## HH:MM <Task>
    - Time: start, end, minutes
    - Did: what was made, and where
    - "The user's words"
    - Stuck on / looked up:
    - Candidate fix:

## Log

## The user's plan (2026-11-27, before starting)

The user's own order, which differs from the rough task list above:

1. Set up the project.
2. Add the FPGA ports for the interfaces to the external devices.
3. Add the PS ("assuming this is a Zynq").
4. Create Gherkin scenario titles and map them to the requirements:
   "This helps me get feedback from the system engineer to know if I
   understand the overall behavior."
5. Create the subsystems and connections.
6. Actions to match the Gherkin scenario titles: "This helps me
   communicate to the system engineer that I have covered every Gherkin
   Scenario."
7. Clocks and resets.
8. Memory map.
9. And so on: "we will see if the plan holds."

Notes before starting:

- The user plans scenarios *before* the subsystems, as a way to check
  their reading of the package with systems engineering. The rough task
  list had no such step.
- **HA has no scenarios yet.** The roadmap lists "scenarios (Gherkin)"
  under Features (F), in `.feature` files, as not started, and
  requirement IDs and tags under RQ, also not started. Step 4 will
  happen outside HA, and how it is done is a finding in itself.
- The package names no FPGA vendor. "Assuming Zynq" is the user's
  choice.

## 22:03 Step 1: set up the project

- Start 22:03.
- 22:04 Opened a new terminal; going to the hdl-architect directory.
- 22:04 Sees `README.md` and `docs/`; checking which one says how to start HA 2.
- 22:06 README: "had some interesting commands around line 25, but
  nothing concrete on how to start a new project." (Getting started covers
  `scripts/ha2` on the Wi-Fi example and commands on existing examples;
  there is no "new design" path.) Checking `docs/` next.
  - Candidate fix: a "Start a new design" section in the README (folder,
    `ha.toml`, library, empty top, `ha serve`).
- 22:06 `docs/`: ignores `ha1/` and `history/`.
- 22:06 Skips `roadmap.md` ("I don't care about"); that leaves `ha2.md`.
- 22:07 Opens `docs/ha2.md`.
- 22:10 `ha2.md` line 13 (`scripts/ha2 --path DIR`) "looks promising...
  nothing in the text tells me it will work with an empty directory, but
  that is all I have to go by". Runs `scripts/ha2 --path examples/drone_gnc`.
- 22:12 Output:

      Restarting HA 2: stopping the server already on port 8765 (pid 32229).
      HA 2 restarted on http://127.0.0.1:8765: reload your HA 2 tab.  (Ctrl+C to stop)
      HA 2: http://127.0.0.1:8765  (0 model files)

  Ctrl-Z, then `bg`. No Chrome window opened: "like I would expect
  because I have used it before". Opening 127.0.0.1:8765 by hand "even
  though the script did not tell me to".
  - Why: an earlier HA 2 server was still running, so the launcher took its
    restart path, which assumes a tab is already open and only says
    "reload your HA 2 tab". A browser opens only on a fresh start.
  - "0 model files" passes without comment: nothing says the folder is
    empty or what to do next.
  - Candidate fixes: on a restart, open the browser too, or say "open (or
    reload)"; when the paths hold no model files, say how to start one.
- 22:16 The page shows the sidebar, the utilization banner ("No FPGA
  sheet: nothing to roll up"), the top banner, "No sheet: pick one on the
  left" where the drawing goes, and at the bottom "no SysML-shaped JSON
  files found on (path)". "I am looking for anything that tells me what to
  do next... nothing to tell me how to get past this issue."
  - **Blocker.** HA 2 cannot start a design from nothing. Every way to add
    something works on an open sheet, and a sheet needs a model file. The
    library the kinds come from (FpgaLib) isn't in the folder either. The
    earlier designs were all started by hand-writing JSON (spike8) or by
    copying an example.
  - Candidate fix: a "Start a new design" path. Either HA 2's empty page
    offers it, or an `ha new` command does, or both. It would write
    `ha.toml`, bring in the standard library, and create an empty top
    (the FPGA part def) to open.
- 22:17 **Paused** to build a "Start a new design" path (user chose to fix the blocker first). Step 1 will be redone from the empty folder once it is built.
- 22:18 Reviewing the "Start a new design" mockup, the user asks
  for a quick-start file in `docs/`: "I think I would have gravitated
  towards it." (Finding: the user looked in `docs/` for a starting point
  and found only the full guide, the roadmap, and old material.)
- 22:23 Decided: the Start box creates the files (a `POST /api/new-design` route calling the same core function as `ha new`); the design gets a copy of the standard library.
- 22:30 Built and merged into this branch: the Start box, `ha new`, the shipped standard library, `docs/quick-start.md` (branch `new-design`, aa1b554; 198 pytest, 101 HA 2 tests pass). Ready to redo step 1.

## 22:35 Step 1 (redo): set up the project

- Start 22:35. Closed the HA 2 tab; starting over in a new shell.
- 22:35 In the hdl-architect folder; sees `README.md` and `docs/`; opens the README.
- 22:36 Sees the quick-start link in the README; follows it. (Before the fix: no starting point found here.)
- 22:37 Quick start: skips 1. Install (already installed).
- 22:37 Quick start: reading 2. Start a new design.
- 22:38 Runs `scripts/ha2 --path examples/drone_gnc` (the design package's folder, instead of the quick start's `mkdir designs/...`).
- 22:40 A Chrome window opened this time (a fresh start, not a
  restart). "I guess if chrome is not open then I would have to open it and
  then go to the server address." The page shows the **Start a new
  design** box; entering the name and so on.
- 22:41 Device: "I don't know the device", so leaves it at "set it later". (The package names no device; the Zynq is the user's assumption.)
- 22:41 Named it `DroneControlFPGA`, pressed Create: "I now have an FPGA sheet." Created `ha.toml`, `library/` (4 files), `drone_control_fpga.json`; `ha check` says model ok.
- End of step 1: 22:35 to 22:41, about 6 minutes (from opening the README).

## 22:55 End of session 1 (2026-11-27)

Stopped after step 1. Next: step 2, the FPGA ports for the external devices.

## 07:47 Session 2 (2026-11-28)

- 07:47 Back. Starting a new shell, and opening the browser to bring up the documentation.
- 07:52 Reviewing `design-package.md` again, the user raises a question
  for systems engineering about sections 3.2 and 3.3 against the timestamp
  requirement: "It would be a better design to have two individual I2C
  interfaces to the magnetometer and barometer [so they] could be sampled
  at the same time. That would provide better accuracy. Maybe that accuracy
  is not required, but wanted to provide that feedback."
  - Finding (package): FC-02 defines a timestamp only for edges (data-ready,
    PPS). It never says what an I²C reading's timestamp marks, or how far
    apart two readings may be.
- 07:52 Opened a new terminal.
- 07:54 The user decides to carry on with revision A: the shared I²C bus stays, and the timestamp gap stays an open question (FC-02 says nothing on I²C readings; a possible revision B is noted).
- 07:56 Restarting: "after sleeping...I need to remember the commands. I remember there is a quick start guide." Opens `docs/quick-start.md`. (The quick start is now how the user gets back in, as well as how they started.)
- 07:58 Quick start: "section 1, but that doesn't apply... section 2,
  but that doesn't apply. I do see the command in section 2 I can use"
  (`scripts/ha2 --path`, with the design's folder).
  - Finding: the quick start has no "open an existing design again"
    section. The user finds the command by adapting the new-design step.
  - Candidate fix: a short "Open your design again" section (the same
    command; the page opens the top sheet).
- 08:00 Chrome was already open; HA 2 loaded in it. The FPGA sheet is empty. A warning says no device is chosen yet: "which is fine".
- 08:00 "We can get rid of the help 'Filled port: ...' at the bottom of
  the block diagram window." (The default hint under the sheet.)
  - Candidate fix: drop the default text. Keep the hint area for the
    context hints it shows during a gesture (e.g. "Wiring ...: click
    another port ... Esc cancels").
- 08:02 On keeping the hint area for gesture hints: "it seems it should
  be its own dock and always be at the bottom. Even when the other docks
  are opened."
  - Candidate fix (refined): a status strip, always the bottom row of the
    window under every dock (sequence view, memory map, ...). It shows
    the gesture hints only, with no default text.

## 08:03 Step 2: the FPGA ports for the external devices

- Start 08:03. Adding the FPGA part def's ports ("interfaces"), working from `system-diagram.svg`, starting with the interfaces the user is familiar with.
- 08:05 Plan: start at the IMU and go counter-clockwise round the diagram, skipping interfaces that need more information.
- 08:07 IMU: "has a SPI and a discrete interface. Section 3.1 doesn't
  say whether it is a 3 or 4 wire interface. If I had a datasheet I would
  reference it."
  - Finding (package): section 3.1 gives the SPI mode and clock but not 3- or
    4-wire. The package names no real parts and has no datasheets, so the
    designer cannot look it up. (The library has `Spi3WireController` and
    `Spi4WireController`.)
- 08:07 Systems engineering answer: the IMU SPI is 4-wire (SCLK, MOSI, MISO, CS) → `Spi4WireController`; data-ready → `BitIn`. Then the user pauses.
- 08:09 Paused: the user asks for dummy datasheets for each part, with just the interface definitions, "that would simulate looking for the datasheet and extracting information from it." (Finding: a real package comes with a parts list and datasheets; this one had neither.)
- 08:10 Added `datasheets/` (12 made-up datasheets plus an index, interface information only) and a parts list in section 3 of the design package. The IMU sheet answers the 3- or 4-wire question (4-wire: SCLK, SDI, SDO, CS_N). Resuming step 2.
- 08:12 Resumed step 2 (paused 08:09 to now for the datasheets).
- 08:12 Opens `datasheets/ex-imu6.md` for the SPI details.
- 08:13 From the datasheet: "the SPI is a four wire."
- 08:14 Adding the IMU SPI port on the FPGA sheet's left edge ("arbitrarily").
- 08:14 Right-click on the left edge: four items (Add a port to DroneControlFPGA (left edge); Add a clock input…; Add a reset input…; Add a SYSREF input…). "The first is the only one that applies", so picks it.
- 08:15 Names the port `IMU_SPI`.
- 08:17 "So now I need to make it a SPI somehow. It isn't obvious what I
  need to do next. I know because of previous experience, but it should be
  obvious. Or maybe I don't care at this point... but I think at bid time I
  do care and it should be simple to assign if only I knew how."
  - Finding: the new port is drawn hollow (no interface yet), but nothing
    says how to give it one. The ways (right-click → Set interface…, or
    drag from the Interfaces panel) are only in the guide and the quick
    start.
  - Candidate fixes: the "New port" dialog asks for the interface as well
    as the name (a picker, with "none yet" as its default); or the hint
    after adding a port says how to set one.
- 08:21 Three points from the user:
  - "When adding a port can we bring up a window that gives the option to
    set the interface type." (The same as the candidate fix above: one
    New-port window with the name and the interface.)
  - "From an aesthetic point of view, it is jarring to have the name be in
    a different style than the rest of the app." The name is asked with the
    browser's own `prompt()` (`dialogs.askName`), and a bad name gets an
    `alert()`. The newer dialogs (memory map, Start box) are HA 2's own.
    Candidate fix: replace `prompt`/`alert` everywhere with one HA 2
    dialog style (name, live check, Enter = OK).
  - "I think we can remove the dragging feature. The right clicking is the
    better option." Candidate fix: drop drag-an-interface-onto-a-port; keep
    right-click → Set interface….
- 08:21 Pretending not to know about right-clicking: looking for the
  answer in the documentation.
- 08:21 Looks in `docs/quick-start.md`.
- 08:21 Finds quick start section 3, "A first drawing" (step 2 there: give a port an interface).
- 08:22 Quick start section 3, step 2 "tells me how to set the interface". Found in under a minute.
- 08:22 Reads quick start section 3, steps 3 to 5, "while I am here".
- 08:22 Paused.
- 09:01 (During the pause) "Why don't we have a menu bar at the top? I was
  thinking we could put the help up there instead of in an md file in the
  install directory."
  - Finding: help lives only in Markdown files in the repo; nothing in
    HA 2 points to it. The top bar has buttons but no menus.
  - Candidate fix: a menu bar, including Help (Quick start, Guide,
    Shortcuts) that shows the docs inside HA 2.
- 09:02 Resumed step 2 (paused 08:22 to now).
- 09:03 Right-click on `IMU_SPI` to set its interface (SPI).
- 09:05 In the Set interface… menu: "I wonder if it would be useful to
  group the interfaces based on type. For example: SPI 3 wire and SPI 4
  wire would be a group under SPI. Then I don't need to search through an
  entire list that will end up growing over time."
  - Why it is long: the menu groups port defs by package, and the whole
    standard library is one package (`PortDefs`), so the result is one flat
    list of 29.
  - Candidate fix: families as nested packages in the library
    (`PortDefs::Spi`, `PortDefs::I2c`, `PortDefs::Uart`, clocks and
    resets, discrete, AXI, ...), each shown as a submenu. Nested packages
    are SysML's own grouping; the menu already groups by package.
- 09:05 `IMU_SPI` typed `Spi4WireController` (first port done: 08:14 to 09:05, minus the 08:22 to 09:02 pause, about 11 minutes, most of it on discovering how to set an interface).
- 09:05 Next: the IMU's data-ready, "a discrete coming back" (into the FPGA).
- 09:06 Creating the IMU data-ready port.
- 09:09 "Is there anything that guides me to use BitIn? I don't know if
  there is something not defined or if I should use something already in
  the list. I know I need to use BitIn... maybe the grouping would help
  with the BitIn (mirror of BitOut) so we wouldn't need the (mirror of
  BitOut). At the moment I'm not sure what to do as it is not obvious."
  - Finding: the menu shows only names, plus "(mirror of X)" for a
    conjugate role. Nothing says what an interface is for, which way the
    data goes from this block's side, or whether the right one is missing.
  - Candidate fixes: group each pair under its family, with the direction
    in words ("Discrete: BitIn, a bit into this block / BitOut, a bit out
    of it") in place of "(mirror of ...)"; show each port def's doc in the
    menu or as a tooltip; and an "it's not here" hint (how to add a port
    def).
  - Note: the port defs do have docs ("BitIn: Receives one signal.", "BitOut: Drives one signal (interrupts, alerts).") but the menu does not show them.
- 09:10 `IMU_DRDY` added and typed `BitIn` (09:06 to 09:10).
- 09:10 Next: the magnetometer and barometer I²C (one shared bus in the package).
- 09:10 "They share an I2C bus, so I will create an I2C port" (one port for both devices).
- 09:11 Paused.
- 09:20 (Paused) The user proposes, as prose, interface-first port creation: right-click the edge → "Add a port ▸" → family ▸ (SPI, Discrete, I2C, ...) → role (I2C Controller / I2C Target) → a window for the new port's properties (the name; for some interfaces more, e.g. a discrete's active level). Also: drop "to DroneControlFPGA (left edge)" from the label, since the user already knows the context. "This feels more natural instead of create and then assign."
- 09:25 (Paused) The user predicts a blocker: DDR, QSPI, DShot600 and SBUS have no port def in the library, and HA 2 has no way to define one (confirmed: no op or menu creates a port def). Asks whether to fix it now with the interface-first port menu, or wait until hitting it.
- 09:34 (Paused) DDR and QSPI: "for Vivado you do not set the DDR and QSPI
  at the top level. For several Altera parts I did have to put the DDR
  ports on the top level entity and wire it up. Depending on the part, AMD
  allows you to use the STARTUPE3 primitive to read and write the QSPI the
  FPGA uses to boot from. So being able to show these exceptions is
  important. Plus we will need a way to indicate not to include them in
  the VHDL entity when it is built."
  - Decision: fix the blocker now (defining port defs in HA 2), together
    with the interface-first port menu. Mockups first.
- 09:43 Decided: families by specialization; working name `@ExcludeFromHdl` (user unsure of the name; "Entity is a VHDL construct... would end up being @ExcludeFromModule"); a divider between library interfaces and the design's own. Building.
- 10:07 Built and merged (branch `interface-menu`, 5367e81; 223 pytest, 109 HA 2 tests pass): interface families, Add a port ▸ family ▸ interface with the New port window, Set interface ▸, Properties…, New interface…, `@ExcludeFromHdl`, drag-to-set-interface removed. The design's `library/` copy updated to the new standard library (port_defs.json, part_metadata.json) as part of the fix. Ready to resume step 2.
- 10:23 SysON check of schema 0.11 (user started SysON): the new families, a new interface and an excluded port load and resolve. Recorded in the schema notes.
- 10:27 Restarted HA 2 on the new code. "Is there a reason to keep the
  Interfaces list in the side bar?" (With dragging gone, the list only
  shows names, with a tooltip of each one's signals. The menus now do the
  choosing, with descriptions.)
  - Candidate fix: remove the Interfaces list after the trial, unless
    editing or deleting the design's own interfaces needs a home (then a
    "This design's interfaces" list with Edit… and Delete…).
- 10:28 Resumed step 2 (paused 09:11 to now: the interface menu, the
  New port window, New interface…, @ExcludeFromHdl, and the SysON check).
  Next: the magnetometer and barometer I²C port.
- 10:28 Adding the I²C port for the magnetometer and barometer (first port with the new menu).
- 10:30 I²C port added (10:28 to 10:30). "That felt good. The
  selection through the expanding submenus. The attributes of the port in
  the window. That was excellent actually. I can't think of something with
  less friction, at least for the I2C bus."
  - Compare: the first port (IMU_SPI) took about 11 minutes, most of it
    finding out how to set an interface.
- 10:31 Next: the GNSS receiver. Opens `datasheets/ex-gnss10.md` first.
- 10:33 From the datasheet: TXD and RXD, the PPS output, and "a reset
  port that was not in the design-package diagram. I will add them all."
  - Finding (package): the GNSS module's RESET_N is on its datasheet
    ("may be left open") but not in the package or its diagram. The
    designer decides to connect it; in a real project that is a question
    back to systems engineering.
- 10:35 "Would I use UartDte? I'm not sure what DTE means. UartDce says
  the DCE side of a USB-UART bridge, but I don't know what that is. I
  almost want a simple UART interface... although we could have a UART TX
  only or a UART RX only interface, so I think having them individual
  would be good."
  - Finding (library): UartDte/UartDce use RS-232 jargon (DTE: data
    terminal equipment, the computer; DCE: data circuit-terminating
    equipment, the modem); the descriptions do not explain it. An FPGA
    designer thinks in transmit and receive lines.
  - Candidate fix (library): replace UartDte/UartDce with a UartTx/UartRx
    pair (one line each way), with settings for baud, parity, stop bits
    and inversion, so SBUS is a UartRx with settings.
- 10:37 Decides to define UartTx/UartRx with New interface… (first real
  use of it).
- 10:41 New interface…, setting `inverted` (Boolean): "when I try to set
  the inverted boolean default value I get a warning. I can't read the
  default value in the field. I just see 'default (' so I don't know what
  is allowed in the field."
  - Bug (new feature): the default box is too narrow for its placeholder
    ("default (optional)"), and a Boolean default is free text that must be
    exactly `true` or `false` (lowercase); nothing says so.
  - Candidate fix: the default field follows the type: a true/false/none
    picker for a Boolean, a number box for Integer/Real, text for String;
    wider columns, and column headings over the rows.
- 10:44 "I created the interface, but I do not see it in the Add a port
  list." No interfaces file was written: the request failed. The same
  request works from `ha op`, through a server, and in a headless browser
  on a copy of the design, so the cause is something in this session.
  Asking the user for the hint line's message and what was typed.
- 10:47 Keyboard use in New interface…: "I was using the keyboard to add
  the settings, using the tab key to move between them. When I needed to
  add a new setting I hit return when the [+ Add] button was highlighted.
  After the new attribute row was added I would like the new field setting
  name to be highlighted. That would let me keep moving without taking my
  fingers off the keyboard."
  - Candidate fix: + Add moves the focus to the new row's name field
    (the usual practice for added rows; it breaks no guideline).
- 10:48 Tried again: "now after I hit create I get a new port window...
  maybe I hit cancel instead of create?" The first attempt was most likely
  cancelled. (Finding: Cancel and Create sit side by side with the same
  look; nothing marks Create as the main button.)
- 10:50 Typo in the new interface: the setting `buad` (for `baud`). HA 2
  cannot edit an interface after New interface… (no operation renames a
  port def's attribute). At the user's request Claude renamed it with a
  scripted edit of `drone_control_fpga_interfaces.json` (written in
  canonical form; `ha check`: model ok). First edit outside HA 2 in the
  trial.
  - Candidate fix: Edit interface… (rename, add or remove signals and
    settings, change defaults) and Delete interface, with the operations
    behind them; a home for them could be the sidebar's Interfaces list.
  - The port `GNSS_UART_TX` (already added) redefined `buad` = 115200;
    renamed there too. `ha check` had not flagged the mismatch.
  - Finding: `ha check` does not check that a port's redefined setting
    exists on its interface (`buad` would have stayed a silent typo).
- 10:52 GNSS UART TX and RX ports in. Next: PPS.
  - Finding: parity is free text, so GNSS_UART_TX has `none` and
    GNSS_UART_RX `None`. Candidate fix: settings with a fixed set of
    values (parity, active) as enumerations (SysML `enum def`), shown as
    a picker.
- 10:55 Added PPS and GNSS_RESET_N. Renaming PPS to GNSS_PPS, and making
  the parity consistent (Properties…).
- 10:56 "It seems we could remove the rename menu option and allow me to
  rename it in the properties." (The Properties… window shows the name
  but greys it out; renaming is a separate menu item.)
  - Candidate fix: the name is editable in Properties… (Save renames the
    port with its wires and clock pairings, as rename_port does), and the
    port menu's rename items go.
    The port menu also has "Name…" (the readable name) and "Description…",
    which Properties… already shows or could: all three fold into it.
- 10:57 Paused.
- 10:58 (Paused) "Why do I feel the need to group the GNSS signals together
  into a single interface? That seems wrong though because PPS and reset
  are different functions than UART TX and RX. But I still feel the need
  to group them somehow."
- 11:01 (Paused) "Maybe I didn't understand the 'parts around the FPGA'
  step. I can't create those parts... or can I? ... and I can't add them to
  a sheet. Did I misunderstand that step?"
  - No: the step is not possible in HA 2. A column's menu can add a part of
    kind HwPart, but only inside the open sheet, and the only sheet is the
    FPGA; there is no way to make a sheet above the FPGA (a SystemPart
    holding the FPGA and the parts on the board). The Wi-Fi example's
    hardware parts were written by hand (spike8). The rough task list in
    this log assumed HA 2 could do it: Claude's mistake.
  - Candidate fix: a system level. Either the Start box makes a system
    (SystemPart) with the FPGA in it, or a "Put this FPGA in a system…"
    action adds the sheet above; then hardware parts (HwPart) are added on
    it, each with ports from its datasheet, and connected to the FPGA.
- 11:03 (Paused) "When the entity is created I want to group the GNSS ports
  together as a single 'Interface'. So almost like a 'part' grouping. Not
  sure how that would work yet, but we can log it and move on."
  - Candidate (generated HDL): group the FPGA entity's ports by the board
    part they connect to, e.g. a comment block "-- GNSS receiver
    (EX-GNSS10)" over its four ports. It needs the system level above
    (which part each FPGA port connects to). A VHDL-2019 record with a
    mode view could bundle them as one port, but tool support varies.
- 11:03 Resumed step 2 (paused 10:57 to now). Renaming PPS to GNSS_PPS and fixing the parity.
- 11:03 GNSS_PPS renamed, parity made consistent. GNSS ports done.
  - More free-text settings: GNSS_PPS `active` = "rising edge",
    GNSS_RESET_N `active` = "Low" (the library's doc says "low" or
    "high"). Edge vs level is a real distinction the interface has no
    setting for. Adds to the enumeration candidate fix.
- 11:05 Next: the DDR. "I don't care about the individual signals because in this case they only go to the PS and I do not need to have them added to the VHDL entity, but I do want to include it."
  - Checked on a scratch copy: a port with no interface and Exclude from
    the HDL passes `ha check`, but `ha gen vhdl` stops: "DDR: the port
    has no port def yet (fine while exploring; HDL needs one)". Bug: an
    excluded port should not need an interface, since the HDL leaves it out.
  - Also seen: the instance name is `drone_control_f_p_g_a` (the name rule
    splits every capital of "FPGA"). Minor bug in the IR's default instance
    name.
- 11:06 DDR port added.
- 11:06 Adding the QSPI boot flash port the same way (no interface, excluded from the HDL).
- 11:07 BOOT_FLASH_QSPI added (no interface, excluded).
- 11:07 Next: the clock (the 50 MHz oscillator).
- 11:07 Finds the ClocksAndResets family in Add a port.
- 11:11 Clock settings in the New port window: "For the frequency and duty
  cycle, the window should state that these are requirements. Also, I had
  to type 50000000 to get 50 MHz which is a pain. Any options to make this
  easier to input."
  - Candidate fixes: (1) say what the values mean on an input: what the
    port requires of the clock it receives (they feed the timing
    constraints), e.g. a "Required of the incoming clock" heading; (2)
    numbers with units: accept 50 MHz, 50M, 50e6 (SI prefixes, the unit
    from the setting: frequency_hz is in Hz), and 50 % for a duty cycle
    stored as 0.5; show them back the same way (50 MHz).
- 11:12 Clock port added (ps_ref_clk). Next: the reset.
  - ps_ref_clk: ClockIn, 50 MHz, excluded from the HDL (the PS's dedicated
    reference pin). Its duty_cycle is 50.0: the library means 0.5 for 50 %
    (said only in the setting's tooltip), so the value is 100x off. Adds to
    the units candidate fix (50 % typed, 0.5 stored).
- 11:13 "Why does the ps_ref_clk port have a dashed line around it?" (It is excluded from the HDL. Finding: nothing on the sheet says what the dashed outline means; only the tooltip does.)
- 11:14 "Oh yeah, that's right." Adding the reset the same way (excluded from the HDL).
- 11:14 ps_rst_n added.
- 11:14 Next: the status LEDs and buzzer.
- 11:15 Reads `datasheets/ex-status.md`.
- 11:18 "I do not see a datasheet for those parts. I know LEDs are active
  high, not sure on the buzzer though, and 3.8 doesn't tell me." Plans to
  drive them from the PL "so I can test the memory map, but they would
  probably go to dedicated PS pins in a real design if the PS was the only
  thing driving it."
  - Finding (example): the sheet exists as `datasheets/ex-status.md`, one
    file for four parts; its name matches none of the part numbers
    (EX-LED-G/B/R, EX-BZ3K), so it was missed. Candidate fix: one file per
    part number, or the index's link text naming the parts.
- 11:21 LEDs and buzzer added.
- 11:22 Next: the ESCs. "I see they are a DShot600. No idea what that is, so I will check the datasheet." Opens `datasheets/ex-esc30.md`.
- 11:26 New interface created for DShot600.
  - DShot600 family (new), DShot600Out (signal SIG, out) and DShot600In.
    About 3 minutes from opening the datasheet, with no help (the UART
    interface, the first, took about 15 minutes with a cancelled attempt
    and a typo).
- 11:28 Adding the second ESC port: "I can't move the New port window and
  it is covering up what I named the first ESC port."
  - Finding: HA 2's windows are fixed in the middle of the page and block
    the sheet behind them (modal), so the designer cannot check a name or
    copy a pattern while filling one in.
  - Candidate fixes: windows that can be dragged by their title; and,
    for repeated ports, Properties… on the previous port showing its
    name, or the New port window suggesting the next name in a series
    (ESC_1 -> ESC_2).
- 11:30 ESC ports in. "I had a copy paste error in the descriptions so I
  went back and fixed them. I think the description menu option in the
  right click menu is not needed anymore since we can just use the
  properties menu option." (Agrees with the earlier candidate fix: fold
  Name…, Description… and Rename into Properties….) Next: the telemetry
  radio.
- 11:31 Telemetry radio: "says it is a uart, but I want to check its datasheet." Opens `datasheets/ex-tlm57.md`.
- 11:32 "I see the UART pins, a discrete and a reset pin. I will add them
  all." (The sheet's extra pins are CTS_N, out of the radio, and RTS_N,
  into it: the two flow-control lines. Neither is a reset; RTS_N was read
  as one.)
- 11:35 "I added the TLM RST as a reset port this time. I am going to redo
  the GNSS_RESET_N port to be the same." (A reset port: ResetOut, in the
  clock and reset nets, rather than BitOut.)
- 11:37 GNSS_RESET_N rebuilt as a reset port. On TLM_RST_N vs RTS_N:
  "possibly... it really is a discrete to an external device which would
  be nice to see on the block diagram. It would also be nice to see in
  the reset tree. Is there an option to allow for both?"
  - Finding: a port is either a drawn wire (an interface like BitOut) or a
    global net (ClockIn/ResetOut...: a coloured tag, in the clock/reset
    trees). A reset to an external chip is both a discrete wire and a
    reset.
  - Candidate fix: draw a global net's ports with a wire as well when they
    leave the sheet (or at the system level, once it exists), so a reset
    to a chip shows on the drawing and in the reset tree.
- 11:38 "Oh I thought that was a reset. I will correct it." (TLM_RST_N to become RTS_N, a BitOut.)
- 11:39 TLM_RST_N deleted, TLM_RTS_N added (BitOut). Next: the RC receiver.
- 11:40 Opens `datasheets/ex-rcv16.md`.
- 11:41 "SBUS is a UART RX": adding it as a UartRX port with settings (no SBUS interface needed).
- 11:43 RCVR_UART_RX added (UartRX: 100000 baud, even parity, 2 stop
  bits, inverted). "I am done with the ports."
- End of step 2: 08:03 to 11:42, about 93 minutes of work (219 minutes less
  126 minutes of pauses: datasheets 3, the menu discussion 40, the
  interface-menu build and SysON check 77, the grouping discussion 6).
  24 ports: 20 with an interface from the library or the design's own (2
  new interfaces: UartTX/UartRX, DShot600Out/In), 4 excluded from the HDL
  (DDR, BOOT_FLASH_QSPI, ps_ref_clk, ps_rst_n). `ha check`: model ok.
  - Before the new menu (3 ports): about 11, 4 and (I²C, with it) 1
    minute each. With it, most ports took a minute or two; the time went
    to datasheets and to defining the two interfaces.
  - Open: the PL-side clock and reset (the oscillator and the reset
    supervisor also feed PL pins); not added.
- 11:45 Decision on the PL clock and reset: "I plan to use the clock and
  reset outputs of the PS to drive the PL logic so I do not need an
  external clock and reset for the PL on the top level of the FPGA."
  (The PS's fabric clock and reset outputs feed the PL. The oscillator's
  and reset supervisor's PL pins go unused: a point to tell systems
  engineering, since the board connects them.)
- 12:32 Retrospective 1 written (`retrospective-1.md`). User: the prose walkthrough of the submenus "communicated the intent well"; "93 minutes seems like a long time... the only way it would be quicker is if there were library part defs for the external parts... then it would have been just connecting ports to the FPGA." Fixing group A (6 bugs) before step 3.
- 12:33 Found while fixing group A: `ha gen vhdl` on the drone design exits 0 and writes nothing, silently (the FPGA has no output location: no @HdlSource). For step 9.
- 12:38 Group A fixed and merged (branch `trial-fixes-a`; 230 pytest, 110 HA 2 tests pass): excluded ports need no interface, instance names keep acronyms whole, `ha check` refuses unknown settings, New interface… default fields by type, + Add focus, a main OK button, the New family fields hidden when not needed (a bug found while fixing). Ready for step 3.
- 12:44 HA 2 restarted on the group A fixes.

## 12:48 Step 3: add the PS

- Start 12:48. The PS (the Zynq processor) as a part inside the FPGA; its fabric clock and reset outputs will drive the PL.
- 12:48 "The PS is a hard macro, so I use the HardMacro kind."
- 12:49 Naming the new HardMacro: "It would be nice to use HA2's windows
  instead of the browser's window for assigning the name of the hard
  macro. That is true everywhere." (Retrospective C.16: prompt()/alert()
  for names of parts and definitions; now asked for everywhere.)
- 12:50 Adding ports to the PS: "the Add a port menus are working well" (on a block, as on the sheet edge).
- 12:54 PS added (part PS : PS, HardMacro) with 8 ports: ref_clk
  (ClockIn, excluded), reset_n (ResetIn, excluded), sys_clk_100mhz and
  sys_clk_50mhz (ClockOut), FPD_CSR_1 and FPD_CSR_2 (Axi4LiteManager), DDR
  and BOOT_SPI_QSPI (no interface, not excluded). `ha check`: model ok.
  - Noticed: no reset output for the PL yet (the plan: the PS's clock and
    reset outputs drive the PL); the PS's DDR and BOOT_SPI_QSPI are not
    excluded from the HDL, so with no interface they would stop
    `ha gen vhdl` as the edge ports did before the fix.
- 12:56 "I need some way to assign a clock to FPD_CSR_1 and FPD_CSR_2...
  I need two more clock inputs too." (The PS's AXI ports each run on a
  clock the PL gives them.)
  - Finding: HA 2 can say which clock samples a port ("Sampled by…") only
    for SYSREF and reset ports: the port menu offers it where the
    interface has a `clock_port` setting and the port is in the sysref or
    reset category. The AXI4-Lite port defs have no `clock_port`, and
    the menu would not offer it anyway. Adding the two clock inputs works
    today (Add a port ▸ ClocksAndResets ▸ ClockIn); saying which bus each
    one clocks does not.
  - Candidate fix: a `clock_port` setting on every synchronous interface
    in the library (AXI4-Lite, AXI4-Stream, ...), and "Sampled by…" on any
    port whose interface has one. It also gives the clock-domain checks
    what they need (which clock each bus is on).
- 12:58 PS ports done (clock-to-bus pairing left as a gap). Next: assign clocks and resets, then connect the PS to the FPGA's edge ports.
  - PS now has 11 ports: DDR and BOOT_SPI_QSPI excluded, sys_rst_n (ResetOut) added, FPD_CSR_1_CLK and FPD_CSR_2_CLK (ClockIn) added; ref_clk duty cycle corrected to 0.5. Noticed: sys_rst_n is set active "high" while its name says active low (_n).
- 13:00 Renamed sys_rst_n to sys_rst (active high): "UltraScale+ likes active high resets."
- 13:01 Assigning clocks: "I'm looking around for how to assign the clocks and it is not obvious. I feel like I am looking for a button to press. I see Clock tree... let me press it."
- 13:01 "The clock tree doesn't let me do anything." (It is read-only by
  design; clocks are put on nets in the sidebar's Clocks & resets panel,
  by clicking a net and then ports. Nothing in the clock tree says so.)
  - Finding: the natural place to look (the Clock tree button) is a
    view only, and the way to assign clocks (the sidebar panel) is not
    discovered.
- 13:02 "Maybe the help will work?" Looking for help (HA 2 has no Help; the docs are the Markdown files).
- 13:03 Finds the "Clocks, resets and SYSREF" link in the quick start's Next section; follows it into ha2.md.
- 13:04 "The section is kind of confusing. I don't need the add
  clock/reset ports." (ha2.md's "Clocks, resets and SYSREF" opens with how
  nets are modelled, then "Add clock/reset ports"; the answer, "Put ports
  on a net", is the second bullet of a dense list.)
  - Candidate fix (docs): lead with the task ("To put a port on a clock or
    reset: ..."), short steps; the model details and the checks after.
- 13:04 Reading ha2.md as a plain text file; opening it in the browser instead (rendered Markdown). Another point for help inside HA 2.
- 13:05 Installed a Markdown viewer in the browser: "it is easier to read when it is rendered."
- 13:06 "Put ports on a net is not what I would name that section. It should be something like 'assigning clocks'." (The docs use the tool's model word, net; the designer's task is assigning a clock, or a reset, to a port.) Adds to the docs candidate fix: name sections for the task.
- 13:07 "I do wonder if doing this in the clock tree would be better, or in
  its own window so it has space to 'breathe'. The side panel seems a
  little cramped."
  - Candidate fix: assign clocks and resets where they are seen: the clock
    and reset trees become editable (each clock input listed under its
    clock, unassigned ones under "No clock", a picker on each), in the
    dock like the memory map's Define tab.
- 13:09 Assigning clocks in the side panel. "The description should use clock instead of net. The Clocks & resets panel shows clocks." (The panel's text says net; the user sees clocks.) Adds to the wording fix.
- 13:10 Clocks and resets assigned. "Once I understood what needed to be done, it was fairly easy." (Time 13:01 to 13:10, most of it finding where to do it.)
- 13:11 Moved DDR and BOOT_FLASH_QSPI to the other side of the sheet and connected them to the PS. "It was quick, but probably only because I knew what to do." (Click a port, then the other: from earlier HA 2 use.)
- End of step 3: 12:48 to 13:12, about 24 minutes, no pauses. The PS (HardMacro, 11
  ports: two clock outputs, a reset output, two AXI4-Lite managers with
  their two clock inputs, the reference clock and reset in, DDR and QSPI),
  its clocks assigned, and its dedicated pins bound to the FPGA's edge.
  Most of the time went to finding where clocks are assigned (Clock tree
  first, then the docs). `ha check`: model ok.
- 13:20 Paused since 13:12 (the end of step 3), per the user.
- 13:37 (Paused) "If I had the system level view I would have created the
  actions at that level. Is there something equivalent I can do at the FPGA
  level? Unfortunately no connections exist."
  - Finding: the system level (retrospective F.22) is also where the
    user would start behaviour: actions between the FPGA and the parts on
    the board.
- 13:40 Step 4 approach: "let me try the performs. It saves me from writing something else." Asks: "can the names have spaces in them?"
  - Finding: action def names must be identifiers; SysML allows a readable
    name ('Run the control loop') with a short name, and HA supports that
    for ports but not for action defs. Candidate fix: readable names on
    action defs, shown in the sequence view and reports.

## 13:50 Step 4: scenarios as performed actions

- Start 13:50 (paused 13:12 to now). Plan changed: instead of Gherkin titles
  outside HA, the FPGA performs one action def per scenario ("it saves me
  from writing something else"), to be broken down in step 6. Reviewing
  the requirements (design package section 5) first.
- 13:53 "Some of the requirements are not really requirements. Like FC-20.
  Those are more statements than a requirement the FPGA must do
  something."
  - Finding (package): FC-20 ("the PPS input and the RC and GNSS UART
    inputs are not synchronous to any FPGA clock") states a fact about the
    board, an assumption; FC-14's second sentence assigns a job to the
    software. As requirements they would read: "the FPGA shall synchronise
    the PPS, RC and GNSS inputs before use" (FC-20); FC-14 keeps its first
    sentence. In SysML terms: an assumption (`assume constraint`) vs what
    the FPGA must do (`require constraint`).
- 13:57 "What does arming the motors mean?" (Finding, package: FC-10 to FC-13 use "armed" without defining it; the ESC datasheet uses it too, for the ESC's own arming.)
- 14:13 32 performed actions added (DDR and QSPI left out on purpose). `ha check`: model ok. User asks for a review; reviewed for coverage and dataflow (exploration phase), against the package and the datasheets.
- 14:16 "Is there a way to delete an action?"
- 14:21 Review requested after addressing review points 1 to 4.
  - 36 performed actions now. Added: message_received_from_gnss,
    software_writes_to_IMU, software_reads_from_IMU,
    software_commands_scheduled_IMU/barometer/magnetometer_reads,
    software_commands_reset_of_gnss and ..._removal_of_reset_to_gnss.
    Deleted: Reading_IMU_Sample, the three "enables FPGA sampling", and
    software_command_FPGA_to_monitor_IMU.
  - Finding: the 5 deleted performs left 5 action defs nothing performs;
    HA 2 cannot delete an action def (as with interfaces: create, but not
    delete). Candidate fix: Delete also offers to delete the action def
    when nothing else performs or uses it.
- 14:23 "Can I rename an action?" No: the Performs menu has Sequence view,
  Edit actions, Footprint and Delete. `ha rename-def` renames the action
  def everywhere from the command line, but the perform's own name (e.g.
  start_the_motors) has no rename operation.
  - Candidate fix: Rename… in the Performs menu (the action def and its
    perform together), or Properties… for an action as for a port (name,
    readable name, description: where the FC mapping would go).
- 14:24 "There are so many actions they do not display well." (36 rows in
  the sidebar's Performs panel.)
  - Candidate fix: group the performed actions, as interfaces are grouped
    by family: e.g. by the part they concern (IMU, GNSS, ESCs, indicators),
    collapsible, with a filter; or list them in the dock, where there is
    room (like the memory map and the Actions tab).
- 14:24 Paused.
- 14:40 (Paused) "Part of the problem is the [action def] and the [action
  usage] are displayed. We probably only need to show the [action def] or
  [action usage]. Some of the names are long so they get cut off. I can't
  get a good overview of the names and the coverage because I can't see
  them all, or at least a good portion, or a way to see the groups."
  - Candidate fixes: show one name per action (the usage's, or a
    readable name); room for long names (the dock); groups; and a coverage
    view: the FPGA's ports against its actions, marking which ports no
    action uses yet (and, once mapped, which requirements no action
    covers). That is the overview the user wants for systems engineering.
- 14:45 Decision: the actions display and the coverage view wait for step 6
  (the actions have no steps or ports yet, so a coverage view would be
  empty). Resumed step 4 (paused 14:24 to now). The user asks for a
  catalogue of what is still to cover or ambiguous.
- 14:46 Catalogue written: `step4-coverage.md` (requirements and parts against the 36 actions: 6 gaps, 7 ambiguities, 2 housekeeping items).
- 14:47 Paused.
- 14:53 Resumed step 4 (paused 14:47 to now): working through `step4-coverage.md`.
- 14:54 Resolves the sensor read ambiguity: "software_reads_<external
  interface> is the option for software to access the external parts
  directly... then software_commands_scheduled_monitoring_of_<external
  interface> is meant for the FPGA to take over reading. I should have
  added another action which is software_reads_scheduled_data_of_<external
  interface>." (Three actions per sensor: direct access, start scheduled
  reads, read the scheduled data.)
- 14:59 "Does software need direct access to the IMU, magnetometer and barometer?"
  - Answer from the sources: the IMU yes (package 3.1: the software
    configures it at start-up over the SPI). The magnetometer: the package
    is silent, but its datasheet starts it in standby, so someone must
    write CTRL = 0x13 once: the software (direct access) or the FPGA (when
    scheduled reading starts). The barometer: no configuration; the FPGA
    sends CONVERT each time, so direct access is only for checks (ID,
    reset). A question back to systems engineering, or the designer's
    choice.
- 15:01 Decisions: "I prefer software to perform any configurations,
  otherwise I waste gates on something that happens once during
  operation." So the magnetometer is configured by the software (direct
  access stays). "I will leave the access for the barometer. It could help
  during integration."
- 15:05 Review requested: IMU actions updated, "reads scheduled data" actions added.
  - 38 actions. IMU direct access is one pair now; the three
    "reads scheduled data" actions are in. New duplicate:
    software_commands_scheduled_IMU_reads and
    software_commands_scheduled_read_of_IMU. Unperformed action defs left
    behind: 9 (up from 5): renaming by delete-and-re-add leaves one each
    time. More weight for Rename and for deleting action defs.
- 15:08 Duplicate removed. Decision: FC-02 to FC-04 (the IMU data-ready
  flow) are part of software_commands_scheduled_read_of_IMU: "I guess we
  will see when I break it down."
- 15:10 Decision: telemetry flow control (CTS, RTS) is part of the transmit and receive actions.
- 15:12 Merged the four ESC actions into one (FC-06). Asks whether to remove the four individual ESC actions.
- 15:13 "How do I set the descriptions?" (of the actions, for the FC mapping)
  - Not possible in HA 2: no action view edits a description (the Performs
    menu, the Actions tab and the sequence view have none). From the
    command line, `ha op set_doc def=<ActionDef> text="..."` sets one.
    Same candidate fix as Rename: Properties… for an action.
- 15:15 Decision: the FC mapping stays in `step4-coverage.md` until actions have Properties… (step 6 work).
- 15:15 Removed the four individual ESC actions (FC-06: one request for all four).
- 15:18 Review requested after several updates.
  - 35 actions. Removed: Start_the_motors, Watchdog_expires,
    Startup_sequence. Added: software_arms_motors, software_disarms_motors,
    software_lets_watchdog_expire, software_enables_timestamp_counter.
    Unperformed action defs: 17. `ha check`: model ok.
- 15:24 "FC-05 is ambiguous on what I need to do. It is more of a
  statement. Can you rewrite it?" As systems engineering, Claude issued
  revision B of the package: FC-05 now says what the FPGA shall do (store
  an IMU sample within 15 µs of its data-ready edge); the end-to-end
  500 µs budget is explained as the loop's, with the software's share a
  software requirement. FC-04 tightened to "within 5 µs of storing every
  eighth sample". Revision history added (B also records the parts list
  and datasheets).
- 15:25 Revision B also rewrites FC-14 (a "shall"; the software's job moved to a note) and FC-20 (the FPGA shall synchronise every input no FPGA clock times; the list now includes the IMU data-ready and the telemetry radio's RX and CTS_N, which revision A had missed).
- 15:25 Review requested: watchdog and reset actions added.
  - 37 actions: software_updates_watchdog (FC-12's everyday signal) and
    system_releases_reset_to_fpga (FC-13) added. Every requirement and
    part now has an action. `ha check`: model ok.
- 15:27 At the user's request, Claude removed the 17 unused action defs
  (left by deleting performs) with a scripted edit of
  drone_control_fpga.json, after checking nothing referred to them;
  `ha check`: model ok. Second edit outside HA 2 in the trial.
- End of step 4: 13:50 to 15:27, about 70 minutes of work (97 less 27
  of pauses). 37 performed actions, one or more for every requirement
  (FC-01 to FC-20, revision B) and every part; the mapping in
  `step4-coverage.md`. Along the way: the design package went to revision
  B (FC-04, 05, 14, 20 rewritten as "shall"s; FC-20 found two missed
  inputs), 17 unused action defs were removed outside HA 2, and the
  actions display and coverage view were left for step 6.
  - Most time went to deciding what each scenario covers (with the
    review), not to HA 2. HA 2 friction: no rename or description for an
    action, Delete leaving action defs, and a crowded Performs panel.
- 15:30 Break. "That was exhausting. I want to believe they provided good
  feedback to ensure I understood what the FPGA had to do. They are not
  full Gherkin scenarios, but at least I have titles. 37 performed actions
  is a lot for this example."

## Step 5: subsystems and connections

- 18:50 Step 5 started: "starting step 5, subsystems and connections".
- 18:51 Adding a subsystem opens the browser's own name prompt, not an HA 2
  window. "Maybe when calling up HA2's window we could also add clocks and
  resets to a subsystem or rtl or vendor etc..."
  - Finding: the same as C.16 (`prompt()` still used for part names).
  - Candidate fix: a New part window (HA 2's own, keyboard-first) that
    takes the name and kind, and offers the part's clock and reset ports
    (ClockIn/ResetIn by default), so every new Subsystem, Rtl or vendor
    part starts with them instead of needing two Add a port steps.
- 18:52 "I can't seem to add an RTL block...is the server running?" The
  server was running (pid from ss, answering on :8765) and the model's
  library has Rtl. "Add Rtl…" is only in a sheet column's right-click
  menu, next to "Add Subsystem…". No new part in the file yet.
  - Finding: where to add a part isn't discoverable, and a missing menu
    entry looks like a dead server (B.7, the menu bar).
- 18:53 "I can't seem to add anything." (Adding the PS hard macro in step 3
  worked.) Cause: Claude's scripted edit at 15:27 (removing the 17
  action defs) changed drone_control_fpga.json on disk while HA 2 had it
  open. The server now refuses every edit from that page as stale, as it
  should, but the page shows this only as a small status word
  ("changed on disk: reload"), so it looks as if nothing happens.
  Remedy: reload the page.
  - Claude's mistake: no "reload HA 2" after the edit outside it.
  - Candidate fix: when an edit is refused as stale, say so in a window
    or banner with a Reload button, not just the status word; or the
    server notices the change and offers the reload itself.
- 18:54 Reloaded the page: "I hit refresh in the browser and it worked."
- 18:55 "If there was an option to add clocks and reset at the time of
  creation...maybe even the rest of the ports..."
  - Candidate fix (extends 18:51): the New part window lists the part's
    ports as rows, like New interface…'s settings (name, side, interface
    from the family menu), with clock and reset rows already filled in;
    one window makes the part and all its ports.
- 18:56 "If we allow adding of a bunch of ports at creation then the fast
  connection creation by clicking existing ports would be
  compromised...something to think about."
  - Note for the candidate fix: ports typed into the New part window
    would then have to be connected one by one, where clicking a port
    and then the part makes the matching port and the connection in one
    step. The window would hold only ports nothing on the sheet already
    gives (clock, reset); a part's other ports come from clicking. Open.
- 18:56 "But adding clock and resets could be helpful." The New part window's clock and reset rows stand; the rest of the ports stay with click-to-connect.
- 18:58 "Discretes block added."
- 18:58 Claude's look at the file: DISCRETES is an Rtl part (part def
  DISCRETES) with BitOut BUZZER, ARMED, GNSS_FIX and FAULT, each
  connected to the FPGA's edge port; ClockIn clk, ResetIn rst and an
  Axi4LiteSubordinate csr, not yet connected or on a net. `ha check`:
  model ok. Also a part def Rtl2 (kind Rtl) that no part uses: likely left
  by a first try. Finding: a part def left behind when its part goes, as
  with the action defs in step 4.
- 19:00 "When assigning the clock for the reset, it should look up the
  clocks on the [part def]." The reset's `clock_port` setting is a
  free-text String (rst on DISCRETES: clock_port "clk", typed).
  - Candidate fix: `clock_port` as a picker of the part def's clock
    ports (ClockIn/ClockOut), as the Boolean picker; and `ha check`
    refuses a clock_port that names no clock port of the part. Joins
    D.17 (enumerations) and the step 3 "Sampled by" idea for AXI.
- 19:03 "Is there another way to represent clk and resets than as ports on
  a block since they are not connected? I had tried to think of something
  but was unable to find something that was satisfactory. Any thoughts?"
  Claude's options: keep them as ports in the model and change only the
  drawing (a clock-domain badge on the block, or clock-domain colouring
  showing crossings); against dropping the ports for a part attribute.
  Open, for after the trial.
- 19:04 "Motor CTRL part usage created." MOTOR_CTRL : MOTORCTRL (Rtl): clk,
  rst (clock_port clk), DShot600Out ESC_1_COM to ESC_4_COM connected to
  the edge, csr (Axi4LiteSubordinate) not yet connected. `ha check`:
  model ok. Part defs IMUCTRL (Rtl, no ports) and IMUCTRLSUBSYSTEM
  (Subsystem) also present: the IMU in progress.
  - Finding: MOTOR_CTRL's rst has no `active`; DISCRETES's says high.
    Nothing asks for it (the window's settings are all optional).
- 19:05 "The active options of a reset should be a pick list, I'm probably
  mixing High with high." Joins D.17 (enumerations). The values in the
  model now: "High" 4, "high" 3, "Low" 3, "low" 2, "rising edge" 1.
  The library's doc says "low" or "high"; nothing enforces it. Raises
  D.17 (enumerations) to the top of group D.
- 19:07 "Do I have a way to put something into a subsystem? I just created
  the IMU_CTRL_SUBSYSTEM and I want to create a SENSOR_SUBSYSTEM and put
  the IMU_CTRL_SUBSYSTEM into it. Kind of like a push down." HA 2 has no
  such command (checked the part menu: Open its sheet, Change
  definition…, Delete, no move). Workaround in HA 2: new subsystem, add
  an instance of IMUCTRLSUBSYSTEM on its sheet, delete the one on the
  top sheet, redo the two connections (IMU_SPI, IMU_DRDY) through the new
  level.
  - Candidate fix: "Push down into a new subsystem…" on one or more
    selected parts: makes the subsystem, moves the parts onto its sheet,
    and for each connection that now crosses its boundary adds a port on
    it, a connection outside and a binding inside. And the reverse, "Pull
    up". (Hierarchical schematic editors have both.)
- 19:10 "On the [part usages] we just need to show the [part usage] name. We
  do not need to show the [part def]. That could come up as part of a
  hover. So the PS should just say \"PS\" instead of \"PS  PS * HardMacro\".
  It will be cleaner. Some of the names do not fit into the [part usage]."
  - Candidate fix: a part's box shows its name only (the kind still in
    its colour); the part def and kind in a hover tooltip. Long names
    (IMU_CTRL_SUBSYSTEM) then fit, or the box widens to its name.
- 19:11 "Selecting a wire and hitting delete should delete the wire." A wire
  can't be selected in HA 2: only its right-click menu has Delete wire.
  Claude found a hazard in the code: clicking a wire leaves the selected
  part selected, so Delete then deletes that part (interaction.js, the
  Delete key acts on editor.sel; a wire has no click handler). All four
  parts were still in the file when checked.
  - Candidate fix: a click selects a wire (highlighted); Delete deletes
    the selection, whatever it is; clicking anything that isn't the
    selected part clears it.
- 19:13 What went well: "I like how there is a minimum vertical distance
  between ports on a [part def]. I can squish them together and they
  always go to a set distance apart."
- 19:15 What went well: "Moving an entire [part def] and having all the
  wires and connected ports move is nice." (The box moved is the [part
  usage]; Claude noted the term.)
- 19:18 "Accidentally added TLM to the EXTERNAL_SENSOR_SUBSYSTEM." (Click to
  connect from the edge port onto the wrong part.) When Claude looked,
  the file had no TLM port on it: undone or not yet saved. Parts now:
  EXTERNAL_SENSOR_SUBSYSTEM (GNSS, MB_I2C, IMU ports, clk, rst, csr) and
  EXTERNAL_COMMUNICATION_SUBSYSTEM (no ports yet).
- 19:19 "Adding clocks and resets is a pain because they are on every [part
  def]." Repeats 18:51/18:56 with use: each part needs Add a port ▸
  ClocksAndResets twice, then the reset's clock_port and active typed,
  then both assigned in the Clocks & resets panel. Raises the New part
  window's clock and reset rows (and the clock badge, 19:03) in the
  triage.
  - Claude's addition: a sheet's default clock and reset (e.g. the PS's
    sys_clk_100mhz and sys_rst): a new part gets clk and rst already on
    them, rst's clock_port set to clk. One choice per sheet, not four
    steps per part.
- 19:21 "Double clicking does not open the subsystem sheet." Only the part
  menu's Open its sheet works. Claude found double-click is meant to
  work: render.js sets it and the part's tooltip says "Double-click to
  open its sheet." So a bug, not a missing feature. Likely cause (not
  yet confirmed): the first click selects the part and redraws the
  sheet, replacing the box, so the browser never sees a double-click on
  one element. Candidate fix (group A kind: code that promises it).
- 19:24 "I want to add a crossbar, how do I indicate it is a crossbar?" Not in Add ▸ kinds (Crossbar is not a kind): it is the part menu's "Crossbar (def, every instance)" tick, on a part of any kind. Finding: undiscoverable; the Add menu is where the user looked.
- 19:31 What went well: connecting an AXI4 manager to another manager was refused with an error. "HA2 gave an error...nice"
- 19:33 Two parts of AXI4LITEXBARS1M2 (AXI4LITE_XBAR_S1_M2 and
  axi4_litexbar_s1_m2). "When I swapped ports on one it swapped on the
  other. They should be independent. The appearance can change but not
  the underlying data." Cause: the layout file keeps a port's side and
  offset per [part def] ("ports": {def: ...}), not per [part usage]. The
  model was not changed; both drawings share one placement.
  - Candidate fix: port placement per part on its sheet, falling back to
    the def's when a part has none; Flip and Move to the other side
    change only that part.
  - Finding: the two instance names differ only in style
    (AXI4LITE_XBAR_S1_M2 vs axi4_litexbar_s1_m2): the series-name idea
    (C.15) would help.
- 19:35 "Problem with 'add a port' submenu: when it is all the way to the
  right I can't select anything but clocks and resets." Cause (menus.js,
  placeInWindow): a submenu that would stick out of the window's right
  side is pushed left, on top of its own parent menu. Moving the pointer
  into it crosses the parent's other rows, which close it and open their
  own; only the last family (ClocksAndResets), below the submenu, can be
  reached.
  - Candidate fix: a submenu that doesn't fit on the right opens on the
    parent's left instead (as desktop menus do).
  - Workaround: right-click further left (scroll the sheet, or Ctrl+-).
- 19:36 "Well...I can, but I have to play around with the pixels I am on." Workable, not a blocker: left for after the trial.
- 19:36 "Hmmm...maybe it is always that way." A second cause, anywhere on
  the sheet: a submenu opens and closes on hover with no delay, so a
  pointer moving diagonally from a family's row towards an interface
  further down the submenu crosses the next family's row, which swaps
  the submenu. Only a straight move right, then down, works; the last
  family has no row below it, so it always works.
  - Candidate fix: keep the open submenu while the pointer is heading
    into it (a short delay, or the "menu aim" triangle desktop menus
    use), as well as the open-on-the-left fix.
- 19:38 "Okay...I just have to stay to the right side of the submenu and it works better." Confirms the hover cause.
- 19:39 "Unless the subsubmenu is large enough to cover the right side of the submenu, because the subsubmenu does not go beyond the right side of the window." Both causes together: a wide third-level menu is pushed back over the second level's right side, where the user steers. The open-on-the-left fix is needed for deep menus anywhere near the right.
- 19:44 "When opening the subsystem sheet, the ports on the subsystem should
  match the sides on the subsystem." Seen: EXTERNAL_SENSOR_SUBSYSTEM's
  box has csr on the right; its own sheet put every edge port, csr too,
  on the left. Cause (layout.js): a new sheet places each edge port on
  the side of the child part it binds to, else left; it never looks at
  the def's box (layout "ports"), which is a separate record.
  - Candidate fix: an edge port with no place yet takes its side and
    order from the part's box; then (to decide) moving it on one moves
    it on the other, so the two never drift apart.
- 19:49 What went well: "Making a connection to a port on the wrong side moves the port to the correct side."
- 19:57 "A lot of the context menu items for [part usages] could go into a
  properties window." Extends C.13 (Properties… for a port) to parts.
  Claude's split: the window holds facts (name, definition, kind,
  Crossbar, description, the def's name); the menu keeps actions (Open
  its sheet, Add a port, Flip, Move a column, Memory map windows…,
  Delete).
- 20:06 "Okay, I believe I have it all broken down." `ha check`: model ok.
  Top: PS, DISCRETES, MOTOR_CTRL, watchdog, two crossbars
  (AXI4LITE_XBAR_S1_M2 on FPD_CSR_1: sensors and communication;
  Control_XBAR on FPD_CSR_2: discretes, motors, watchdog);
  EXTERNAL_SENSOR_SUBSYSTEM (IMU_CONTROL_SUBSYSTEM [SPI_MASTER, REG_FILE,
  IMU_SEQUENCER], MB_CTRL, GNSS_CTRL, TIME_STAMP, SENSOR_XBAR);
  EXTERNAL_COMMUNICATION_SUBSYSTEM (RCVR_CTRL, TLM_CTRL, comm_xbar). 3
  levels, 22 part defs. Claude's dataflow review follows in the reply.
- 20:06 Claude's review: missing (1) interrupts (none in the design, no
  interrupt port def in the library), (2) watchdog to MOTOR_CTRL and its
  clk/rst, (3) the RC receiver's timestamp across subsystems, (4) a
  driver for GNSS_RESET_N. Questions: IMU_SEQUENCER without clk/rst; six
  untyped internal ports. Housekeeping: Rtl2 and IMUCTRL unused;
  comm_xbar and SENSOR_XBAR not ticked Crossbar.
- 20:08 Pause.
- 20:22 (During the pause.) "The timestamp and interrupts are like global
  signals because they go everywhere and my planar diagram gets messed
  up." Today only six port defs are global nets (ops.py GLOBAL_DEFS:
  clock, reset, SYSREF in and out), hard-coded; a new interface can't be
  one. Claude: the timestamp is a fan-out like a clock (one source, many
  readers): a global net. Interrupts are a fan-in (many sources, one
  reader): a global net whose drivers are collected into a vector at
  the PS, or one interrupt wire per subsystem. Candidate fix: global
  nets by family (a GlobalNets family any interface can join), plus a
  collecting kind for interrupts.
- 20:41 (Pause.) "It almost seems I should have some exceptions, but that is
  going against my hypothesis that I need a better architecture."
  Claude: a test for an exception: a signal every block takes the same
  way (a service: clock, reset, time base) is a net; a signal that is
  part of one action's dataflow is a wire, and its mess is architecture
  feedback. The timestamp passes as a service; interrupts could follow
  the csr crossbar tree (one per subsystem), which keeps the hypothesis.
- 20:43 Resumed (pause 20:08 to 20:43, with discussion). "I think the
  interrupts are wired up. The watchdog is fixed and the timestamps are
  almost all done."
- 20:44 Claude's look: `ha check`: model ok. timestamp (TIMESTAMP, Rtl) on
  the top sheet with a TimeStampSource for each subsystem (new interface
  TimeStampSource/Sink); watchdog has clk, rst and disable to MOTOR_CTRL;
  five interrupt wires to the PS (IMU, GNSS message, PPS, RC, telemetry),
  each its own wire.
  - Finding: click-to-connect named the PS's new ports after the other
    part (EXTERNAL_SENSOR_SUBSYSTEM, ..._2, ..._3); the user then used
    Name… (Interrupt_0 to 4), which changes the readable name, not the
    VHDL name (shortName). The same on the crossbar (M2, VHDL timestamp)
    and TLM_CTRL (Interrupt, VHDL TLM_INT). The C.13 confusion, now
    with consequences for the generated entity.
  - Candidate fix: a click-made port is named after the port it
    connects to (Interrupt, Interrupt_2), not the part.
  - Open: the edge port is now GNS_RESET_N (BitOut, was GNSS_RESET_N,
    ResetOut) and driven by MOTOR_CTRL.
- 20:45 "It feels like the left side of my diagram should be its own
  subsystem." Left side now: EXTERNAL_COMMUNICATION_SUBSYSTEM,
  EXTERNAL_SENSOR_SUBSYSTEM, timestamp, AXI4LITE_XBAR_S1_M2 (all on
  FPD_CSR_1); right: Control_XBAR, DISCRETES, MOTOR_CTRL, watchdog (FPD_CSR_2).
  Without push down, moving them is by hand: every edge binding,
  interrupt and timestamp connection redone. Push down candidate fix
  (19:07) wanted again.
- 20:49 "I can fix the timestamps by allowing multiple instances of the
  timestamp input port. This is something I was allowing in HA1."
  Claude checked: a port usage has no multiplicity in schema 0.11 (part
  usages do: part mon : X[4]); SysML allows one (port ts :
  TimeStampSink[3]), so it would be a schema change. But connect (ops.py)
  does not limit a port to one wire: one sheet port can already bind to
  several parts (a fan-out), as a sink here needs.
- 20:49 Pause.
- 20:56 Resumed: "start logging again".
- 20:57 "So I can do a fanout of greater than one? And the lines will draw vertical?" Claude, from the code (not yet tried): yes; each wire is drawn on its own as across, down or up, across, turning just in front of the port it ends at, so wires to parts in one column share one vertical run.
- 20:58 "Look at the external communication subsystem, I just tied timestamp to RCVR_CTRL and TLM_CTRL." Fan-out worked: two bindings from the one timestamp edge port (TLM_CTRL.timestamp, RCVR_CTRL.timestamp), both parts in column 1. `ha check`: model ok.
- 21:00 "It does" (two wires share one vertical run). Timestamp fanned out in EXTERNAL_SENSOR_SUBSYSTEM too.
  Claude's check: timestamp now reaches every reader: GNSS_CTRL, MB_CTRL, IMU_CONTROL_SUBSYSTEM (and inside it IMU_SEQUENCER), RCVR_CTRL, TLM_CTRL, from the one counter (FC-01). `ha check`: model ok.
- 21:00 "I fixed #2, that was an error. Could you delete the Rtl2 and
  IMUCTRL. Could you fix #1."
- 21:02 At the user's request, Claude, outside HA 2 (third such edit):
  the seven VHDL names set to the names the user gave (PS Interrupt_0 to
  4, the crossbar's M2, TLM_CTRL's Interrupt) with HA 2's own operations
  through `ha op` (set_port_name to drop the readable name, then
  rename_port, which updates every wire); the unused part defs Rtl2 and
  IMUCTRL removed by a script, and the renamed ports' layout entries
  moved. Tried first on a scratch copy; the real result is identical.
  `ha check`: model ok. User told to reload HA 2.
- 21:02 "Of course a problem with multiple fanouts could be timing
  issues."
- 21:05 "Another option for the timestamps is to have the timestamp block
  send multiple timestamps. Then the decision on routing could be made
  at the source in one place instead of in the sinks. If one sink
  decides to register the timestamp, but the others do not, then the
  time stamps could be off." Claude: agreed; one source port per reader
  (5) gives every reader its own wire with the same, source-owned
  delay. Costs wires on the drawing (each subsystem gets one port per
  reader inside it); a port multiplicity (TimeStampSource[5]) would
  draw it as one. A delay setting on TimeStampSource (cycles) would
  state the delay in the model either way.
- 21:07 "I will change it to one source per reader now."
- 21:10 "I wonder if that enforces my assertion about improving the
  architecture by not allowing vertical lines: it showed a possible
  fanout issue and we decided to make the owner of the fanout timing
  issue the block that sources the timestamp." Claude: evidence for it;
  the rule it suggests is "every fan-out has an owner" (a clock's is its
  clock buffer, the interrupts' fan-in is the PS's, the timestamp's is
  TIMESTAMP). Candidate check: HA 2 / `ha check` lists ports with more
  than one wire (fan-outs) as review items, not errors.
- 21:13 "Timestamps have been updated." Claude's check: five source ports on
  timestamp, one path each, no fan-out left anywhere in the model:
  timestamp0 to GNSS_CTRL, timestamp1 to TLM_CTRL, timestamp_2 to
  RCVR_CTRL, timestamp_3 to MB_CTRL, timestamp_4 to IMU_SEQUENCER (through
  IMU_CONTROL_SUBSYSTEM). `ha check`: model ok. The names mix two series
  (timestamp0/1 typed, _2 to _4 from HA 2's taken-name suffix): C.15.
- 21:18 "I think I am done. I do not want to go through the effort of
  putting the hierarchy on the left into a subsystem on my own. I think
  the number of columns could be an architecture smell also. I also
  moved watchdog to reduce the height of Control_XBAR. I just traded a
  column for height though. The right side could become a subsystem
  also. The crossbars entangle the design like a clock or reset."
  - Finding: without push down (19:07), the user chose not to restructure
    a design they thought should be restructured. The missing command
    shaped the architecture.
  - Top sheet now 7 columns; subsystem sheets 2, 2 and 3.
- End of step 5: 18:50 to 21:18, 148 minutes, about 106 of work (42 of
  pauses: 20:08 to 20:43 and 20:49 to 20:56). 3 levels; 19 part defs
  besides the top and its interfaces: PS, 2 subsystems on the top with
  DISCRETES, MOTOR_CTRL, watchdog, timestamp and 2 crossbars; 2 more
  crossbars and an IMU subsystem inside. New interface
  TimeStampSource/Sink; 5 interrupts; 5 timestamp paths, one per reader.
  `ha check`: model ok. Clocks and resets not yet assigned (step 7).
  - HA 2 friction, by weight: no push down; clocks and resets on every
    part; the stale page after an outside edit; submenus near the right
    edge and on hover; Name… vs Rename (VHDL name)…; port sides shared
    between instances and between a box and its sheet; double-click not
    opening a sheet; no wire selection (and Delete deleting the part).
  - Design found by the drawing: interrupts follow the csr tree;
    the time base moved to the top; one timestamp source per reader
    ("every fan-out has an owner").
- 21:23 (After step 5, not step time.) "In previous block diagrams in Visio
  I have removed the CSR routing because it is not the interesting part
  of the design. I don't know how you set crossbars if they are not
  [part usages] in the design. Clocks and reset are ubiquitous and they
  transcend hierarchy. That is different than a xbar." Claude agrees:
  crossbars stay parts. Candidate fix: a view choice, "Show register
  wires" off, hiding csr wires (and optionally the crossbar parts) on the
  sheet, with each csr port tagged by the crossbar port it hangs off; the
  model unchanged; the tree in the Memory map panel.
- 21:26 "I think we need to add an estimation step before step 6, or would
  it be after step 8?" Claude: before step 6 (estimates are per leaf
  block, and the leaves are known now; the result picks the device,
  which the clocks step and generation need); refresh in generation. Plan
  change pending the user's decision.
- 21:29 The user: "Yes, record it." The plan, from here:
  6. Estimates and the device (new)
  7. Actions matching the scenarios (was 6)
  8. Clocks and resets (was 7)
  9. Memory map (was 8)
  10. Generation (was 9)
- 21:29 Retrospective on step 5 requested; written as
  `retrospective-2.md` (candidate fixes 27 to 48).
- 21:33 The user's view of retrospective 2: went well overall, "a lot better than my Visio diagramming"; clocks and resets "very monotonous"; with one clock on a part, HA 2 could assign it to every port of the part. Added to retrospective-2.md.

## Step 6: estimates and the device

- 21:36 "We might be at a blocking state. I do not see a way to set the
  target device and I can't apply any estimates without a target device.
  Is there a way in HA2 to set the target device?" Confirmed blocker:
  with no device the resource banner shows only the error ("has no
  target device: add `attribute device : <device>`") and no Devices…
  button; Devices… compares devices of the target's own family, so it
  needs a target to start from. The device can be set only in the Start
  box (the user left it empty in step 1) or by `ha op set_device`.
  Estimate… on a block says "no target device".
- (21:36 to 21:42, time not taken) The user chose option 1: a small fix in HA 2 (blocker).
- 21:42 Fix built on branch `choose-device` (from `trial-fixes-a`, in a
  separate worktree) and merged into the trial branch: with no device,
  the banner says "No target device." with **Choose a device…**, which
  opens the device view on every device of the library's family, the
  first Use focused; Use sets the device, undo takes it back. The core's
  device comparison works without a target. Tests: 232 Python, 114
  browser (a new one drives it from the keyboard), all pass. The user
  to restart the server (Python changed) and reload.
- 21:47 "That worked. I was able to select the XCZU5EG and now the estimate option works in a right click popup." The model file has `attribute device : XCZU5EG`. Blocker cleared.
- 21:49 What went well: "The hierarchy shows which blocks are not estimated also."
- 21:57 Before estimating, the user's walkthrough of a wanted feature:
  "One thing that I crave is having a series of examples with resource
  estimates. I need to estimate the MB_CTRL block. I have never written
  one before so I have no idea how big it could be. I have read what it
  needs to do. I click on a [relative estimates] button. <A window comes
  up and a series of blocks are shown along with their resources (1 GbE
  MAC, 10 GbE MAC, 40 GbE MAC, QDMA IP, AXI4 crossbar, AXI4 FIFO, SPI
  controller, UART, I2C master, etc.)> I review the list and look to see
  what matches best. The 40G MAC (35k LUTs) is too big, so is the 10 GbE
  MAC (5k LUTs). The AXI4 crossbar doesn't really fit the function I am
  estimating. The SPI controller is close and so is the UART. There is
  some coordination between the four motor controllers and there are
  four of them. So maybe 4 UARTs and half a SPI controller, then round up
  to the nearest 1000 LUTs and FFs."
  - Candidate feature: estimating by comparison with reference blocks.
    Claude's design in the reply. (The example describes MOTOR_CTRL; the
    user named MB_CTRL.)
- 22:06 "After the trial. I will just make up numbers here from my
  experience. The source of the estimates I get from building Vivado code
  out of context and from past resource estimate reports. But having them
  all in one place and the ability to filter against what I have done
  before would be invaluable. Especially if I can compare against like
  functions."
  - Decided: estimate by comparison after the trial; references from
    out-of-context Vivado builds and past resource estimate reports.
- 22:06 "I wonder if there should be a resource estimate view that shows
  you all the unique blocks that need estimating. I could instantiate
  multiple SPI masters, but I only need a single estimate for all of
  them. Same with crossbars. If I have five 1-subordinate 4-manager
  crossbars, I only need to estimate one of them. That would be based on
  the [part def] and the hierarchy probably doesn't matter. I just need
  the list of things to estimate."
  - Claude: estimates already belong to the part def (one Estimate… for
    every instance), and the core already totals by definition
    (/api/resources "definitions"); the view would be a list of leaf part
    defs, each with its instance count and status, unestimated first.
    Candidate fix.
- 22:10 "Maybe there is a button to the right of [Hierarchy] called
  [estimate], or the button that says '16 not estimated' could go to that
  view. The list would also help because I don't need to navigate
  through the hierarchy searching for [part usages] that are not
  estimated." Candidate fix updated: the banner's "⚠ N not estimated"
  (today it opens Hierarchy…) opens the To estimate list.
- 22:11 Estimates started: "starting the estimates now".
- 22:16 "I just got lost on what I had estimated and what I didn't, so I
  had already backtracked." The To estimate list (22:06) needed within
  five minutes. Claude listed the leaf part defs from the file: 13 of 16
  estimated; left: CommXbar, RCVRCTRL, TLMCTRL (all in
  EXTERNAL_COMMUNICATION_SUBSYSTEM).
- 22:18 "I am done." `ha report resources`: 10,250 LUT, 17,300 FF, 10
  BRAM36 (RCVR_CTRL 5, TLM_CTRL 5), no DSP: 9% / 7% / 7% of the XCZU5EG.
  `ha report devices`: fits every device; smallest XCZU1CG (27% LUT). No
  margins set (budget = whole device). `ha check`: model ok.
- End of step 6: 21:36 to 22:18, 42 minutes elapsed. In it: the
  no-device blocker and its fix (21:36 to 21:47, the user waiting), the
  estimate-by-comparison and To estimate list discussion (21:57 to
  22:11), and the estimating itself (about 7 minutes: 22:11 to 22:18,
  16 leaf part defs, with one backtrack for lost track).
  - HA 2 friction: no way to choose a first device (fixed); no list of
    what is left to estimate (the user lost track within five minutes).
  - Wanted: estimating by comparison with reference blocks (after the
    trial); a To estimate list by part def, opened from the banner's
    "⚠ N not estimated".
- 22:19 (After step 6.) The PS's estimate (1000 LUT, 1500 FF) is the AXI4
  to AXI4-Lite converter: "I usually put the AXI4 to AXI4 Lite converter
  in the PS block diagram. I should make it a separate entry."
- 22:23 Noted, not done: the AXI4 to AXI4-Lite converter(s) as their own
  VendorIp part(s) between the PS's FPD_CSR ports and the crossbars, with
  the PS's estimate moved to them. Library gap: no full AXI4 interface
  (only AXI4-Lite and AXI4-Stream); candidate fix (group E).
- 22:23 What went well: "This was one of the quickest steps. In my process
  this takes a while. I have to run a Visual Basic macro to generate the
  resources table in Excel. I can literally watch each row being
  generated so it takes a while." (The roll-up and device fit follow
  every edit.)
- 22:26 Break. "At this point I would have enough to do the bid. The rest
  could be done if the bid is won. The architecture could change between
  the bid and being awarded, that has happened more than once."
  - Finding: steps 1 to 6 are the bid: ports, PS, scenario titles,
    breakdown, estimates and device. A milestone the tool could mark.
  - Candidate: keep the bid's model as a baseline (a git tag, or a saved
    copy) and show what changed since it (a model compare), for when the
    architecture changes before award.
- 22:35 Tagged `bid` at the user's request (the model as bid: end of step
  6). "Being able to compare what was bid against what will be executed
  would be helpful." Candidate: a bid-vs-now compare (parts, connections,
  estimates, device), against the tag.
- 2026-11-29 08:23 Totals to the bid (from this log): about 355 minutes of work (5.9
  h; about 5.3 h without the blockers and step 6's discussion), 568
  elapsed. The user: "It is definitely easier than the Visio/Excel method
  I have used."
- 09:10 (Before step 7, designing HA 2's actions view.) The user: an
  actions banner under the resource banner ("looks good"); "Actions…"
  opens a window like Devices… ("we will need a lot of real estate");
  "we should use the SysML term for what the collection of [actions] are
  and I keep forgetting what it is." A user-made behavioural hierarchy of
  the actions, numbered (1.0 Status and Control: 1.1 External
  indicators, 1.2 External control, 1.3 External device configuration
  by device, 1.4 Communication status; 2.0 PPS; 3.0 Operational; 4.0
  Communication links: 4.1 Receiver, 4.2 Telemetry), with status and
  statistics per action: "a single list of actions is not enough for a
  person to understand what the device does." The Performs side panel
  and the footprint banner would go. "Is this too much for HA2 to
  manage? Does it belong somewhere else? ... Honestly, as I wrote out
  the example above it seems like an overwhelming amount of work for
  this example."
  - The outline also changed the design: telemetry transmit split by CTS
    asserted/deasserted; "Software checks telemetry can be sent" added;
    "what GNSS_FIX actually means" asked.
- 09:15 "I want to understand the taxonomy of performed actions and actions etc... It doesn't sound like my numbered tree is an [action decomposition]. It is a functional breakdown in MBSE terms, but is it an [action decomposition]? Can you educate me on this so I can assess if this is the way forward?" Claude explains (from knowledge of SysML v2, no source opened): composition vs specialization vs package membership; the tree is partly each.
- 09:45 The user worked "Software enables IMU scheduled reads" bottom up:
  read/response/write action defs for PS (FPD_CSR_1), the top crossbar
  (S1 to M1), the sensor crossbar (S0 to M0), and "enable IMU scheduled
  reads from CSR" for the sensor subsystem, the IMU subsystem and
  REG_FILE; the path PS.AD3, xbar.AD3, sensor_xbar.AD3, reg_file.AD1;
  "AD2 = ??? Do I take this into the IMU_SEQUENCER". Asked whether each
  step is an action def, whether the four together are an action def or
  usage, whether perform action adds them to a part def, and: "I don't
  see how 3.0 Operational is an [action def] though. It is a collection
  of [action defs] that describe how software interacts with the FPGA
  code. Software can do any of these in any order."
  - Claude agrees on 3.0: nobody performs it as a whole, so it is filing
    (a package), not an action; the decomposition is the walk below each
    scenario. Recommendation changed from decomposition to packages for
    the tree.
- 09:59 Claude wrote SENSORXBAR as SysML text (general action defs
  ForwardWrite, ForwardReadRequest, ReturnReadResponse; port items;
  perform action usages per manager port; flows) and, with SysON started
  by the user, checked it in SysON project `sensor-xbar-example`: the
  part def specializes VendorIp and Crossbar; 5 ports with their items;
  4 perform action usages typed by the 3 defs (ForwardWrite twice); all 8
  flows resolved at both levels (S0 to forwardWriteToM0, writeCommand to
  command). Not an HA 2 file; nothing in the drone model changed.
- 10:29 Learning SysML actions with the user (multiple ins/outs; waiting for a second input). Claude checked a DacConfigure example in SysON (`sensor-xbar-example`): an AcceptActionUsage (`action waitForGo accept go : GoSignal;`) and five successions from start to done all resolved. HA 2's schema has succession flows but no accept action: a candidate if scenarios that wait mid-way are wanted.
- 10:31 "Framing action defs in terms of Gherkin is helping me align with the SysML definition. I think I got the action def down."
- 10:48 The user asked whether DacConfigure needs an in for the discrete. Claude: yes; checked in SysON a DacConfigure2 (in item go; inner flows from each writeRegN.spiFrame to the def's spiFrames, which the first version lacked) and a DacController part def performing it with flows from its ports: all names resolved. Open, not verified in the spec: how an accept with no `via` is tied to the def's `go` input.
- 10:58 How a step ties to its performer: HA 2's convention (core/actions.py) is an [allocation] in the part def that performs the scenario (`allocate readTemperature.readSensor to temp_if;`), the part's def performing the step's action def. Claude checked a drone-shaped example in SysON: two AllocationUsages (enableImuReads.forward to SENSOR_XBAR, enableImuReads.enable to IMU_CONTROL_SUBSYSTEM) resolved.
- 11:21 The user: "Wouldn't SysML need to know which [action usage] to use
  since SENSOR_XBAR is a crossbar?" (SENSORXBAR performs ForwardWrite
  once per manager port.) Claude: yes; allocating to the part is
  ambiguous. SysML can allocate the step to the part's performed usage:
  `allocate enableImuReads.forward to SENSOR_XBAR.forwardWriteToM0;`,
  checked in SysON (the end resolves to the PerformActionUsage).
  - Finding (HA 2 bug, likely a step 7 blocker): HA 2 allocates a step to
    the part only, and core/actions.py performance_of takes the part
    def's FIRST perform of the step's action def. A part performing one
    def several times (a crossbar, once per manager port) always resolves
    to the first, so its ports and hops would be wrong for M1 to M3.
  - Candidate fix: allocate to the perform usage (part.perform), and the
    walk records which one (the exit picked).
- 12:xx to 13:33 (times not taken before 13:04) Design of the step 7
  blockers with the user: the actions banner and the Actions… window
  (walkthrough and mockup approved; the user said yes to empty groups, an
  action next to groups, and Ctrl+Enter to open). Claude built them on
  branch `actions-window` (from choose-device), 13:04 to 13:33:
  - the allocation names the perform usage (`part.perform`); the walk
    menu names each perform usage when a part performs a def more than
    once; New action… with a def the part already performs makes another
    perform usage (forwardWriteToM1);
  - schema 0.12: packages inside packages, a group's name readable text;
    the generated SysML qualifies references into them; checked in SysON;
  - the banner (open action, status, "N of M walked", Sequence, Steps,
    Footprint, ✕) and the window (groups, keyboard outliner, Properties…);
    the Performs panel and the footprint bar removed.
  Tried on a scratch copy of the drone model (37 actions, grouped from the
  keyboard, `ha check` ok). Deviations from the walkthrough, reported: Tab
  on an action files it into the first group below it (a group's own
  actions come before its groups); readable action names are shown from
  the identifier (`Software_arms_motors`), not stored.
- 13:35 The user: merge it in ("I will restart the server and play with
  it before starting step 7"), and the drone file may move to schema 0.12
  when the first group is made. Merged into the trial branch (e1b3774);
  245 Python tests pass there, `ha check` on the drone model ok.
- 13:40 Trying the Actions window before step 7 (server restarted). The user
  asked what ✕ on the actions banner does (closes the action; Esc or the
  pressed view button only closes the dock). Possible candidate: the ✕
  reads ambiguously; the user wants to try the rest first. "I do kind of
  like these banners. The resource banner keeps the resource front and
  center. We will see how the actions banner works out."
- 13:42 Opened Actions…. "The [+group] should open an HA2 window and not a
  browser window to get the group name." Candidate (joins C.16 and 32:
  HA 2's own windows, not prompt()): + Group, Enter, Rename and + Action
  ask by the browser's prompt today; Properties… is already an HA 2
  window. Not a blocker.
- 13:48 Asked how to make a group under a group (Claude: Enter, then Tab;
  no "New group inside" yet: possible candidate). Then: "creating the
  hierarchy is very keyboard friendly. I appreciate that"
- 13:52 Filing actions: Tab did not reach 1.3.3 Barometer (it files into
  the first group below); the user found the key tips at the bottom and
  used Alt+arrows (one place per press). "can I select more than one
  action and move them?" Not yet: candidate (Shift+click / Shift+arrows
  to select several, then Move to group or Alt+arrows for all; the
  walkthrough had promised Shift+click and drag of several).
- 13:5x Right-click Move to group "is working well". 13:59 All 37
  actions filed (5 top groups, 1.3 with four device groups); the user
  will add more groups and asked for Claude's view.
- 14:20 The user reorganized (3 top groups: status and control,
  Operational, Initialization; pairs grouped together; 39 actions, two
  new: "Software checks if telemetry can be sent", "software sends
  message to GNSS") and asked for a review.
- 14:26 The user merged the two GNSS actions; done making action defs for
  now ("There are enough here to test out the process"). Interrupts:
  "they will be part of the [action defs]" (each walk shows the
  interrupt it uses). End of the Actions-window tryout, before step 7.
- 14:3x Before step 7 the user asked whether an action def's first step
  can come from inside the FPGA (a register read starts at the PS's
  FPD_CSR_1). Claude: in SysML yes (a step on PS); in HA 2 no, a blocker:
  the walk starts only at a sheet port, and PS is IP (HardMacro), which
  "brings its own actions" (decision 13) but performs none, and HA 2 has
  no way to give it any. Proposed: start the walk at a part's port, and
  let New action… make actions on IP defined in the design's own files.
- 14:38 The user: "the AXI4LITE_XBARs are IP also. I'm not sure we have a
  strategy for handling the creation of IP at the moment. Maybe we
  address that now...having IP for the xbars would have helped with
  building the block diagram. I would have had all the ports and the
  behaviors, etc... Same with the PS. It puts step 7 on pause."
  Step 7 paused (not started). Facts: the design's four crossbar defs
  (AXI4LITEXBARS1M2, ControlXBAR, CommXbar, SENSORXBAR) and PS were made
  by hand in the design's file, ports only, no behaviours; HA's shipped
  library has kinds and port defs but no IP; examples/fpga_one has one
  package per IP (ip/axi_crossbar: ports, @IpConfig, @Provenance, no
  performs).
- 14:42 The user, on IP and beyond: "It seems we need something to define the
  actions of [part defs] like timestamp. It would be the same thing we
  would use for IP, but I think we need something. I believe we would need
  to define the [part defs] actions before they can be used in a....forgot
  the name, but when you chain the [part usages] together. I think before
  I said we could just create them on the fly, but now I am not so sure.
  Now it feels like we need to define them first and then we can use
  them." (A turn from decision 13's top-down "a step on a part makes it
  perform the action" toward define-first.)
- 14:51 Decided (the user): "I don't think the walkthrough should create new
  actions on [part defs]." One window to define a part def's actions,
  for any part def ("so we can work with timestamp"); IP later
  ("Anything we decide will apply to IP because each IP is also a [part
  def]"). Claude to write the walkthrough and mockup before building.
- 15:05 On the walkthrough of the part def's Actions window: no shortcut key
  ("Keyboard shortcuts should be thought of holistically": right-click
  only); starting the walk at a part's port left for later ("focus on
  creating the actions first"). Asked: "Where does RegisterWrite get
  defined?"
- 15:09 Decided (the user): item defs for standard protocols go in HA 2's
  interface library, "so IP and a project can use the same [item defs] so
  everything will connect"; a project's own (TimeStamp) with its own
  interfaces. (The library's PortDefs has 11 families, no item defs yet.)
- 15:12 Decided (the user): items declared on the interface (port def), the
  port picked first in the Actions window; a design's own interfaces get
  an Items section (New interface…, Properties…); AXI4-Lite gets a
  RegisterWriteResponse item. Interrupt as Level or its own item def: not
  answered yet.
- 15:18 Interrupt: no item def of its own (nothing needs to tell it apart;
  the meaning is in the usage's name, like irq : std_logic). The user:
  update the drone's library port_defs.json; "the walkthrough is good
  enough to build and then I can provide feedback." Claude builds branch
  part-actions (from actions-window).
- 15:18 to 15:43 Claude built branch part-actions (from actions-window):
  interface items in the library (17 item defs; AXI4-Lite write,
  writeResponse, readRequest, readData), core/port_items.py (what a port
  carries, its interface's included; the mirror swaps them), the part's
  Actions… window (port first, then an item it carries), Items of … on a
  port, set_interface_items; define first in the core (a step on a part
  that does not perform its action def is refused; the walk's New action…
  became "Define actions of …"); decision 13 revised in HANDOFF.md.
  Checked in SysON: flows to csr.write on an Axi4LiteSubordinate (the
  mirror's items written out) and to fpd.write on an Axi4LiteManager (the
  item inherited from MemoryMappedManager) resolve. Tried on a scratch copy
  of the drone model: TIMESTAMP's enableCounter (in csr · write, out csr ·
  writeResponse), ha check ok. Deviation: New interface… does not open the
  Items window afterwards (it collided with the New port window that
  follows); use Items of … on the new port.
- 15:43 Merged into the trial branch. Edit outside HA 2, at the user's request
  (14:5x, "Go ahead an update the port_defs.json file"): the drone's
  library/port_defs.json replaced by the new library's (it was identical to
  the old one). `ha check` on the drone model: ok.
- 16:54 Trying the part's Actions… window, + Action. The user: "i'm not
  sure the a list of all the existing action defs is useful". The action
  def field lists every [action def] in the model, the 39 scenarios
  included, which no part performs. Candidate fix (not a blocker).
- 17:12 The user added enableTimeStamp on TIMESTAMP (an in line, csr ·
  write). Friction: "the "csr - write : RegisterWrite" is too confusing."
  Wants a table (Direction, Port, Item), the [port usage] picked first and
  then one of the [items] it carries, two clicks, + new. "Part of me wants
  to follow SysML in this... I just added enableTimeStamp, but that is a
  [perform action ???] and an [action def]? Maybe that is where I am
  confused." Claude explains the two elements and mocks up the table.
- 17:14 to 17:28 The user: "yeah, please build the table...I feel we are in
  the phase where I'm not sure exactly what I want so we will be
  prototyping for a bit." Claude built it on part-actions (c2512ef, merged
  aa71227): a table per action (Direction, Port, Item, Item def), + Item
  (direction, then port, then the port's item, picked when only one),
  + Action asks only the action def's name (the list of all action defs
  dropped: the 16:54 candidate fix), Perform again…, and a note naming the
  ports that carry no items yet (TIMESTAMP's five timestamp ports:
  TimeStampSource has none). Tried by keyboard on a copy of the drone
  model; browser tests 123/123.
- 17:36 The user: "that feels better. How do I set the types on the
  timestamp [port def]? I thought I did create the timestamp item."
  TimeStampSource has the signal `out time : LogicVector` (width 64),
  from step 2, and no items: a signal (a wire) and an item (what travels)
  look alike in the windows. Claude points to Items of TimeStampSource….
- 17:44 The user added out time : TimeStamp with Items of TimeStampSource…
  and saw it offered. Friction: closing the Actions window to find the
  right-click menu. Idea (the user): "a [package] window with tabs for the
  parts of the package: [Item] [action def] [part def]", with a tab
  flagged when something is incomplete (TimeStampSource had no item).
  Claude mocks it up; nothing built.
- 17:49 Edit outside HA 2, at the user's request ("could you delete the
  TimeStamp item I created? I would like to see what it feels like if it
  is not there and I have to add it"), made with HA's own operations:
  set_item_port (enableTimeStamp.TimeStamp no longer by timestamp1) and
  set_interface_items (TimeStampSource: no items). Kept: EnableTimeStamp's
  out item TimeStamp, now with no port. The user had named the item
  TimeStamp with no item def (name and item def look alike in Items of …).
  ha check: ok. Backup in the scratchpad. The user asked for the package
  window (tabs) to try; Claude builds it.
- 17:5x The user, mid-build: "it feels as if we arranged the tabs from left
  to right in the order in which information is defined in the package
  based on dependencies, then I would know I could work on a tab if
  everything to the left of it was good." Tabs: Items [item def],
  Interfaces [port def], Actions [action def], Parts [part def].
- 17:50 to 17:54 Claude built the package window on package-window (b3b4e8e,
  merged 4189891): top bar Package; a tab per kind, ✓ or ⚠N, opens on the
  first tab with a ⚠; To do says why; Items… and Actions… fix a row from
  there (the Actions window opens over it). Ports no action uses are
  listed on Parts but not flagged (Claude's default; the user did not
  answer). On the drone model: Items ✓, Interfaces ⚠3 (UartTX,
  DShot600Out, TimeStampSource carry no items), Actions ⚠1
  (EnableTimeStamp's TimeStamp has no item def), Parts ⚠1
  (enableTimeStamp.TimeStamp travels by no port). Browser tests 126/126.
- 18:01 The user: "how do I open the package of timestamp?" TIMESTAMP has no
  package of its own: it is one of the 21 part defs in DroneControlFPGASys,
  which the Package window shows whole. Expectation noted: a part def
  (like an IP) has its own package (ties in with the deferred IP strategy).
- 18:10 The user: "this is not turning out how I thought it would. Wouldn't
  each part def be in its own package? Maybe it doesn't need to be, but I
  am looking for a way to collect all the information about timestamp so I
  can set it's [action defs]." The package window is design-wide; the user
  wanted one part def's view. Claude proposes a part def window (tabs
  Ports, Actions, in dependency order) in place of the Actions window.
- to 18:15 The user: "yes, build the part def window". Claude built it on
  part-def-window (6e55cce, merged ae4ecbb): the part's Actions window
  became the part def window (right-click a part ▸ Open TIMESTAMP…; Open…
  on the package window's Parts), tabs Ports then Actions, ✓ or ⚠N, opening
  on the first with a ⚠. Ports: each port's interface and the items it
  carries, ⚠ when none, Items… on the row. On a copy of the drone model:
  Ports ⚠5 (the five timestamp ports), Actions ⚠1; Items… on timestamp0
  with out time : TimeStamp made Ports ✓ and offered the timestamp ports
  for out rows. Browser tests 126/126.
- 18:37 The user stopped for the day ("I need a break. I will pick this up
  tomorrow."). Not yet tried: the part def window. Open: Items… on a
  library interface (csr) edits the library (read-only?); Items ✓ on an
  empty tab; signal vs item look alike; per-part-def packages (IP).
- 20:24 (after the break) The user: "I added TimeStamp as an item but the to do still says
  "TimeStamp has no item def", how do I set the item def for it?" Again
  the item is named TimeStamp with the item def left blank (the second
  time: the Items window's name and item def boxes are not told apart).
  And the action def's item copied the port item's (missing) item def
  when its row was made; nothing sets it later except ✕ and + Item again.
  Candidate fixes: column headings in the Items window; an action item
  with no item def takes its port item's when it gets one.
- 20:26 The user: "oh, the box on the right is really small and I didn't
  know what to do with it" (the item def box in the Items window).
- 20:25 to 20:28 Blocker fix (it caused the same wrong model twice):
  the Items window's item def box sat in the 2em column of the signal
  rows' grid. Own columns with headings Direction, Item, Item def, wider
  boxes, examples as placeholders (items-window-fix, merged). Meanwhile
  the user set the item def: TimeStamp : timestamp (item def made).
  EnableTimeStamp's TimeStamp item still has no item def (the row copied
  none): ✕ and + Item again, or the candidate fix.
- 20:33 The user: "could you add an item tab to the left of Ports and
  that is where the item will be defined. Then on the ports I just select
  the items it carries and the direction?" Claude mocks it up first.
- 20:3x to 20:40 The user: "go ahead, keep Items… for now,
  description is enough". Claude built branch items-tab (merged): the part
  def window's tabs Items, Ports, Actions; + Item def (core add_item_def,
  in the design's interfaces package); on Ports, + picks a direction and
  an item def for the port's interface (named after it, every port of the
  interface, swapped for a mirror port); library interfaces read-only
  there; an action item with no item def shows ⚠ none. Tried by keyboard
  on a copy of the drone model (TimeStamp made, picked on timestamp0, all
  five ports and RCVRCTRL's TimeStampSink port carry it). Python 249,
  browser 127 tests pass.
- 20:43 The user: "I would like the ability to add or delete items on
  the items tab that do not come from the library. I want to be able to
  move from left to right filling out what I need."
- to 20:46 Claude built branch delete-item-def (merged): ✕ on the
  design's item defs on the Items tab (core delete_item_def: refused for
  the library's, and while something is typed by it, naming what); + Item
  def under the table. Python 250, browser 127 tests pass.
- 20:58 The user: "I can't delete the timestamp item def or the existing
  assignment of timestamp on the timestamp1 port usages. I would like
  another tab after items called port defs... add or remove port defs.
  Then the Ports tab make Port Usage, and that is where we will assign
  port defs to port usages. I feel like I need to see every step going
  left to right and maybe I will combine them later, but this way the
  method will get ingrained in my head the more I do it."
- to 21:05 The user: "okay, I see that and it makes sense on why I
  couldn't delete them. Yes, please build it." Claude built branch
  port-defs-tab (merged): tabs Items, Port defs, Port usages, Actions.
  Port defs: interfaces with their items (picked there), + Port def (New
  interface…), ✕ both roles (core delete_interface). Port usages: each
  port's port def picked in a list, + Port usage, ✕; ⚠ for no port def.
  Meanwhile the user had removed the TimeStamp item and the timestamp item
  def (TimeStampSource carries nothing now). Python 251, browser 127 tests.
- 21:19 Server restarted. The user: "That felt pretty good going left to
  right. Port defs indicates 2 issues but those are unrelated to
  timestamp...hmmm...I added another action def called UpdateTimeStamp.
  Please review." Made with the tabs: item def TimeStamp, TimeStampSource
  carries out timeStamp, EnableTimeStamp (in write by csr),
  UpdateTimeStamp (five out items, one per timestamp port). Claude reviews
  dataflow: no write response, one action with five outputs vs Perform
  again per port, the ⚠2 counting other parts' port defs.
- 21:28 The user: "If you could filter the port defs to only those this
  part def uses that would be good. Any new port def added would obviously
  apply to the part def since every part usage uses the same part def. I
  added readTimeStamp and it was pretty easy. I also added the
  writeResponse back to EnableTimeStamp. I would like to try working on
  the crossbar next to see how it feels."
- to 21:30 Claude built port-defs-filter (merged): Port defs lists this
  part def's port defs, and the design's no port uses yet (new ones);
  either role picks items from its side. TIMESTAMP: Port defs ✓ (was ⚠2).
  Browser 127 tests pass. Next: the user tries a crossbar's actions.
- 21:54 The user added ForwardWrite and ForwardReadRequest to
  AXI4LITEXBARS1M2 (three performs each, s1 to M0/M1/M2, by Perform
  again…) and asked for a review. Idea (the user): group the actions by
  [action def]; + Action makes the action def, + Perform Action makes a
  [perform action usage] under it; the first perform defines the items
  (+ Item), the rest only choose ports; "the [flow] is being wrapped up in
  this also but the user doesn't need to know about that." Claude reviews
  and mocks it up; nothing built.
- to 22:02 The user: "yes, please build it." Claude built branch
  action-groups-by-def (merged): the Actions tab grouped by action def;
  + Action makes the group (no perform until + Perform action, so nothing
  is written yet), + Perform action under it (suggests forwardWrite, then
  _2); + Item and item ✕ on the first perform only; ✕ on a group (core
  delete_part_action_def, one undo step). Also fixed: a saved row offered
  port items of another item def (writeResponse could travel as
  readData); now only items of its item def, so a further perform needs
  only its ports. Python 252, browser 127 tests pass.
- 22:16 The user: "I was able to create the first forwardReadResponse_M0
  without having to delete and recreate. This is working really well. I
  was able to create six [perform action] really easily."
- 22:20 The user added ForwardWriteResponse; review asked. AXI4LITEXBARS1M2
  now has 4 action defs x 3 managers = 12 performs, all connected:
  requests s1 -> Mn, responses Mn -> s1. No gaps found. The other three
  crossbars would need 12 + 8 + 16 more performs by hand (IP evidence).
- 22:24 The user added an action to PS "to start the write sequence":
  FpdCsr1RegisterWrite (out write by FPD_CSR_1). Review: path PS.FPD_CSR_1
  -> xbar s1 -> forwardWrite_M2 -> timestamp.csr complete one way; no in
  writeResponse on the PS action; action def named after its port (a
  second for FPD_CSR_2 vs Perform action). This also answers the deferred
  "walk starting at a part's port" question with a PS action.
- 22:29 The user (Steps tab of a scenario): "We need to remove the Action
  def from the steps page and do the lookup under Action so it pulls the
  [perform action] name. Right now I get three forwardWrite options and I
  can't tell them apart."
- 22:3x The user: "I was able to build the steps, but I could not walk the
  sequence. I'm assuming because HA2 doesn't support starting on a [part
  usage]" ... "so the sequence doesn't draw and the footprint doesn't
  work." Confirmed: the walk starts only at a sheet port; the scenario
  (software enables the timestamp counter) starts at the PS. Blocker for
  step 7: Claude adds starting the walk at a part (the deferred item).
- to 22:37 Claude built branch steps-perform-column (merged):
  Steps tab Action column lists the part's perform actions (Action def
  column gone; core set_step_perform); the walk can start at a part before
  its first action; steps are named after the perform picked. Found and
  fixed the actual blocker: a step in a scenario filed in a group was
  refused on save ("'imports' was unexpected" on the nested package), so
  no step could be added to any filed scenario. Imports now go on the
  file's package. Tried on a copy of the drone model: PS ▸ xbar
  forwardWrite_M2 ▸ timestamp enableTimeStamp ▸ xbar
  forwardWriteResponse_M2 ▸ PS, which stops: no PS action takes
  writeResponse in. Python 255, browser 127 tests pass. Not checked in
  SysON: a nested scenario's step naming an action def of its file's
  package unqualified.
- 22:41 The user (Steps tab of "software enables timestamp counter", two
  steps added by hand): "could we filter the part usage to match what is
  possible... the only part usage is timestamp. Maybe that could be filled
  in automatically?" Also seen: rows added by hand are not linked to the
  step before (no hop). Claude makes + Action follow the walk.
- to 22:48 Claude built branch steps-follow-walk (merged): + Action in
  the Steps tab follows the walk (next part filled in, the only choice;
  its actions that take the arriving item; the pick is a walk step,
  linked). The walk's menu narrows to the arriving item too: at the
  crossbar after enableTimeStamp, only forwardWriteResponse_M2 (before:
  forwardReadResponse_M2 first). Browser 127, Python 255 tests pass. Only
  browser code changed: reload.
- 22:53 The user: "I think I will stay with clicking the part for now,
  although clicking the port would allow us to narrow the options to what
  is defined since we are now forcing the user to define all the actions
  of a part def when before we were not." Candidate (not built): the walk
  by clicking the exit port; with define first, a port click picks the
  one action (or few) that leaves by it.
- 22:55 The user added FpdCsr1WriteResponse (a second PS action def: in
  writeResponse by FPD_CSR_1) and walked it; review asked. "software
  enables timestamp counter" is a complete round trip: 5 steps, each
  allocated to its perform, the 4 hops linked (succession flows). First
  scenario of step 7 walked end to end.
- 23:00 SysON check (at the user's request), project drone-step7-check:
  the generated text for the scenario and what it uses (PS, the crossbar,
  TIMESTAMP, their action defs and flows, the top's perform and
  allocations; signals and other parts left out), copied from
  `ha gen sysml`. Resolved: the 5 steps of the nested scenario to the
  action defs of the file's package (unqualified names, no import in the
  group), the 4 succession flows to the steps, and the 5 allocations to
  scenario.step and part.perform (e.g. AXI4LITE_XBAR_S1_M2.forwardWrite_M2).
- 23:01 At the user's request: deleted the SysON project
  drone-step7-check and the test packages ActionsTreeCheck,
  WifiPacketRouterFpgaSys and InterfaceItemsCheck in sensor-xbar-example
  (the project's other elements kept).
- 23:06 End of day. The user: "Things seemed a little out of hand
  getting the actions down. It started with at least an hour learning how
  actions are defined in SysML. That was valuable time spent though, and I
  am still trying to get my terminology correct. Then a lot of time trying
  to get a handle on how to display all the information we need in a form
  that can be comprehended. The final form of the actions tab is what
  really helped. We might have to go back over the other tabs. We should
  also consider moving some right-click options into the window also. Then
  we would have a single window that has all the information about the
  [part usage] separated by tabs. Overall I think we did a good job, it was
  just hard in the middle and I was getting a little discouraged. but now
  I am hopeful again."
  Next candidates: revisit Items / Port defs / Port usages in the Actions
  tab's form (grouped, the defining row first); move the part's
  right-click entries into the part def window.

## 2026-11-30

- 20:50 The user is back: "let's mock up the other tabs like the actions
  tab". Claude mocks up Items, Port defs and Port usages grouped by
  definition (nothing built).
- 21:16 The user: "Is there a way to edit the attributes of the
  TimeStampSource port def? Can I add or remove attributes currently in
  HA2?" No: an interface's signals and settings are set once, in New
  interface…; afterwards HA 2 edits only its items and each port's setting
  values (Properties…). Candidate: edit signals and settings on the Port
  defs tab.
- 21:18 The user: "yes, mock up the whole Port defs tab". Claude mocks
  it up (Items, Signals, Settings per port def; nothing built).
- 21:49 Discussion (where definitions live vs what is shown). The user:
  "I am concerned about providing extraneous information to the user that
  does not apply to what they are doing... I don't think I care where it
  lives in the SysML model. Under the [Package] button we could list all
  the [items] and [port defs] defined." Decided: the part def window's
  Items and Port defs tabs show only the non-library definitions this part
  def uses, plus new unused ones; the library is left out; the Package
  window keeps the design-wide lists. Claude updates the mockup.
- 20:5x to 22:03 The user: "All the information I need about the port
  def is now in one place... Yeah, I want to see how that mockup feels."
  Claude built branch port-defs-tables (merged): Port defs groups (only
  the design's own port defs this part uses, and new ones), each with
  description, Rename…, ✕, and Items / Signals / Settings tables edited in
  place (core set_interface_attributes); Items tab: only the design's item
  defs this part uses, and new ones, descriptions editable. Tried on a copy
  of the drone model: time 64 -> 48 bits, + Signal valid, + Setting
  rate_hz. Python 256, browser 128 tests pass. Not done: the Package
  window's Interfaces tab in the same form.
- 22:12 The user: "yeah, it feels like actions now. Actions has
  everything I need to create an action. Now Port Defs has everything I
  need to define a port. For items, it is really just an identifier,
  right? could you add a rename button or the [item]? Then I wouldn't have
  to delete it if I mispelled something. This also supports the get
  something in quick for a bid and then come back and define it later."
- to 22:14 Claude built rename-item-def (merged): Rename… on each row
  of the Items tab (rename_def; every item typed by it follows, the items
  keep their names). Browser 128 tests pass. Reload is enough.
- 22:20 For the IP discussion (the user, logged at their request): the
  crossbar needs no Items or Port defs of its own (all library), so
  defining it is only ports and actions. If TIMESTAMP became IP, its
  package would hold the TimeStamp item def, the Time family,
  TimeStampSource and TimeStampSink, its action defs and the TIMESTAMP part
  def ("the source of time and brings it wherever it goes"); consumers
  import the IP package for TimeStampSink (IP imports only the library,
  subsystems import IP). Open: if time could come from elsewhere (another
  time source), the item def and port defs go in a shared interfaces
  package or the library instead.
- 22:25 Port usages tab, the user: a Rename button ("I was inconsistent
  with the output timestamp names"); grouped by port def "seems odd";
  remove the Carries column (it is on Port defs); "Do we make clk, rst,
  and csr so the user can't change it's Port def? You click the selector
  and there are a lot of options. Maybe too many." Claude mocks it up.
- 22:30 The user: "yes, build it, keep the order on the part. I like
  the order of the part and then package and then the library. I probably
  wouldn't be changing the clk, rst, and csr port def anyway so I would
  want the port defs from the Port defs tab easily available."
- to 22:35 Claude built port-usages-flat (merged): Port usages flat in
  the part's order (no Carries), port def as text, Rename… (the sheet's
  rename: wires, flows, clock pairings, layout follow), Change… (a short
  list narrowed by typing: this part's port defs, the design's, the
  library's by family, none). Tried on a copy: timestamp1 -> timestamp_1
  (its flow and its wire on the top sheet followed). Browser 128 tests
  pass. Reload is enough.
- 22:37 The user on the Port usages tab: "yeah, i think that works."
  All four tabs of the part def window now reworked.
- 22:39 The user: "that took a bit, but I think we got there. How
  about a retrospective?" Claude wrote retrospective-3.md (step 7 so far;
  candidate fixes 49 to 64).
- 22:47 The user's takeaways (in retrospective-3.md): scope the
  choices to the level being worked on; all the information for the work
  in one place; grouping is critical. "I think now I can move forward with
  step 7."
- 22:58 The user: a contact with Cameo (reads SysML v2) asked whether it
  can read the model. Claude generated the SysML text (ha gen sysml: 6
  files, zipped with a README, in the scratchpad) and, at the user's
  request, loaded it whole into SysON (project drone-full-check; docs
  stripped, FpgaDevices cut to the device used). All resolved: 30 part
  defs, 49 port defs, 170 ports (162 typed, 8 untyped by design), 19
  parts, 55 performs (incl. the quoted nested packages), 47 action defs,
  61 items typed, 47 of 47 specializations, 124 connectors with both ends
  (28 connections, 52 bindings, 39 flows, 5 allocations), 8
  @ExcludeFromHdl; no unresolved typing or redefinition. Noticed:
  TimeStampSource's time is width 2 in the model (file saved 22:10).
- 23:04 The user: "did something happen to all my actions in the
  banner? I just see the groups." Each group said 0 of 0 walked: the user
  was on a subsystem's sheet, which performs no scenarios (all 39 are the
  top sheet's). "that was it, I was on the subsystem sheet." Candidate fix
  (65): on a sheet that performs none, say so and name the sheet that does,
  instead of empty groups.
- 23:10 The user fixed TimeStampSource's width on the Port defs tab:
  "Not sure how that happened. But you can see how quickly I can fix it."
  Cause unknown; candidate 66 stays as a suspicion (Type to LogicVector
  sets width 2).
- 23:11 End of day. The zip goes to the Cameo contact as generated
  (with the 2-bit width; "We just need to see what happens when it is
  uploaded into Cameo"). Next: step 7, walking more scenarios; the Cameo
  result when it comes.

## 2026-12-01

- 07:21 The user: "On the 'New item def' window, the Description text box
  should be larger. You can stretch it from the 'Description' text to the
  end of the window." Done (wide-dialog-fields, merged): the part def
  window's small dialogs (New item def, + Action, + Perform action,
  Rename…) are wider, each field to the window's edge. Reload is enough.
- 07:24 The user made item def ReceiverMessage and gave UartRX (the
  mirror) an item, from EXTERNAL_COMMUNICATION_SUBSYSTEM's window: "it
  worked really well." Saved as out receiverMessage on UartTX, so every
  UART port carries it, the GNSS and telemetry links too (dataflow
  review point; options given to the user).
- 07:27 The user: "Is there a way to [specialize]? I don't want to have
  to redefine the settings for each link." SysML: yes (port def :> port
  def inherits signals, settings, items). HA 2: no way to make one, and
  only items are inherited today (the VHDL generator and the settings
  read a role's own attributes). Claude mocks up Specialize….
- 07:32 The user (mid-build): "I think I understand something now...I
  want to change the [item] for Interrupt [port def] to 'interrupt'. Can I
  do that in HA2?" Interrupt is a port usage; its port def is the
  library's BitOut/BitIn, item level : Level from the Discrete family (read
  only here). The way: Specialize… BitOut (InterruptOut/In) with its own
  item. Candidate: redefinition (out item interrupt :>> level), so the
  specialized one does not also carry level.
- to 07:34 Claude built specialize-port-def (merged): Specialize… on a
  port def group (core specialize_interface: X :> general, and its
  mirror); signals and settings now inherited through specialization in
  the IR (VHDL), port settings and the settings check; the SysML mirror
  specializes the general's mirror; inherited rows greyed "(from UartTX)".
  Tried on a copy: ReceiverUartTX :> UartTX from the communication
  subsystem's window. Python 257, browser 129 tests pass. Restart needed.
- 07:38 The user walked "Data from RC receiver received": "It went really
  well. The filtering of options on PS to just what is defined on the
  Interrupt_1 pin was amazing. I didn't have to wade through actions that
  did not apply." Two steps: EXTERNAL_COMMUNICATION_SUBSYSTEM
  rxMessageOnReceiver (in receiverMessage by RCVR_UART_RX, out level by
  Interrupt), PS interrupt1Asserts. Review: started at the part, so the
  message coming in by the sheet's RCVR_UART_RX is not linked; PS's
  interrupt3Asserts and interrupt4Asserts have no port yet. "It took me maybe
  10 min."
- 07:43 The user: "I thought I started the action on the RCVR_UART_RX
  port. That was the first port I added. Maybe I am misunderstanding
  something." (The subsystem's action gets receiverMessage by its
  RCVR_UART_RX port; the walk itself started at the part, not at the top
  sheet's RCVR_UART_RX edge port: two port usages of the same name.)
  Fixed interrupt3Asserts and interrupt4Asserts. A missing scenario:
  "Software reads message from receiver" (or part of the existing one).
  Asked whether actions go on subsystems first, refined inside them later.
- 07:47 Re-walked from the top sheet's RCVR_UART_RX edge port (the
  click-by-click above). Checked: the scenario has its own in
  receiverMessage; the top sheet flows RCVR_UART_RX.receiverMessage into
  it; step 1's receiverMessage is bound to it; step 1's level feeds step
  2 (succession flow); both steps allocated to their performs; PS's five
  interrupt actions all say their port now. ha check: ok.
- 07:53 On the subsystem's sheet the user could not find
  rxMessageOnReceiver ("I do see there are 0 of 1 walked"). It is the
  first row, shown by its action def's name, RxMessageOnReceiver, above 30
  empty groups (all "0 of 0": the top sheet's scenarios). Same cause as
  candidate 65: empty groups on a sheet are noise (scope the choices).
- 07:55 The user broke down RxMessageOnReceiver on the subsystem's sheet;
  checked: one step messageReceived (MessageReceived: in receiverMessage
  by RCVR_UART_RX, out level by Interrupt), allocated to
  RCVR_CTRL.messageReceived, bound to the subsystem action's own in and
  out. ha check: ok. Review: RCVR_CTRL's TimestampMessage takes the
  message and the time but gives nothing, and no step uses it; the UART
  ports are still UartRX (every UART link carries receiverMessage).
- 07:57 The user: "I struggled with adding it into the
  MessageReceived. I don't think we have the order set for an action. We
  have the items, but not the order." An action def's items have no
  order; order inside an action is its breakdown (sub-actions and
  successions). HA 2 breaks down only on a sheet (a subsystem), not inside
  a leaf part's action. Candidate (67): steps inside a leaf's action
  (capture time, stamp, raise interrupt), with successions.
- 08:02 The user: log the action-order gap (67) and move on. "I see the
  hierarchical sequence diagram is working. That is very nice." Not sure
  whether to call step 7 done; some sequence diagram changes wanted,
  mostly cosmetic. Asked whether deleting a group on the subsystem's
  Actions window deletes it on the parent sheet.
- 08:11 The user's sequence diagram list (candidates 68 to 73 in
  retrospective-3.md): lifeline head without the part def; an expanded
  lifeline keeps its box over its inner lifelines; a lifeline per boundary
  port; action boxes one line; arrow labels without ": ItemDef" ("maybe I
  just need to name the action better"); short names for part usages
  (ECS), full name on hover.
- 08:12 The user: "log them for now and we can decide later." (68 to 73
  logged, not built.)
- 08:13 The user: "I think I want to do a couple of more scenarios. I
  want to push down into the IMU_CONTROL_SUBSYSTEM so I can see what
  happens when I have to go down multiple subsystems."
- 08:14 Break (the user to work). Next: "Software commands scheduled
  read of IMU" through three levels (top, ESS, IMU control), defining
  actions on the way.

### Scenario: Software commands scheduled read of IMU (three levels)

- 21:03 Started. The user: "okay, I am ready to start this scenario."
  Plan: top sheet (PS, AXI4LITE_XBAR_S1_M2 forwardWrite_M1 and
  forwardWriteResponse_M1, EXTERNAL_SENSOR_SUBSYSTEM), then inside ESS
  (csr, SENSOR_XBAR M0, IMU_CONTROL_SUBSYSTEM), then inside IMU control
  (csr, REG_FILE). No part on the way below the top has actions yet.
- 21:04 Clicked Actions… in the banner.
- 21:04 Opened "software commands scheduled read of IMU" (double-click).
- 21:05 Clicked PS. The user: "interrupt*Asserts is show even though
  their are inputs only. Same with FpdCsr1WriteResponse." The Start: menu
  lists every action of the part; one that takes an input cannot start a
  walk. Candidate (74): offer to start with only actions that take
  nothing in (scope the choices).
- 21:06 Started at PS (FpdCsr1RegisterWrite → FPD_CSR_1); clicked
  AXI4LITE_XBAR_S1_M2.
- 21:06 Picked forwardWrite_M1 (s1 → M1).
- 21:07 Clicked EXTERNAL_SENSOR_SUBSYSTEM: nothing defined; chose
  Define actions of EXTERNAL_SENSOR_SUBSYSTEM….
- 21:09 The user: "window has covered the name of the action I am
  building...and I have no visual reference of what I am looking at
  because it covers the entire block diagram." Candidate (75): the part
  def window opened from the walk keeps its context in sight: the
  scenario's name and "in by csr" in its header, and the sheet visible
  (a side panel, not a full overlay).
- 21:11 The user: "my names are not going to be 'good' for this
  example, but they will be good enough to get through the process."
- 21:12 The user made WriteImuRegister on EXTERNAL_SENSOR_SUBSYSTEM and
  added it to the walk.
- 21:12 Sequence: "it looks good. I see it going from the PS through
  the xbar to the ESS." (Three steps; WriteImuRegister has no
  writeResponse yet, so no return path.)
- 21:12 Opened the ESS sheet (level 2).
- 21:13 Clicked Actions… on the ESS sheet.
- 21:13 Opened WriteImuRegister on the ESS sheet (double-click).
- 21:15 The user: "I can't tell if the csr port is highlighted already.
  It seems like it should be and then the xbar should be highlighted also
  because that is the only option. I click the csr port and the xbar
  highlights." Candidate (76): a breakdown starts by itself at the edge
  port its input comes in by (the subsystem's flow csr.write ->
  writeImuRegister.write says so), with ▶ on the part that wire reaches.
- 21:15 Clicked SENSOR_XBAR: no actions. The user: "If this were a
  library part they would already exist." (IP input: the second crossbar
  needing the same actions by hand.) Chose Define actions of SENSOR_XBAR….
- 21:16 SENSOR_XBAR's window: no items or port defs ("to be
  expected"); Port usages shows S0 and M0 to M3. "I can't figure out which
  M I need so I will close and check the block diagram again." Candidate
  (77): Port usages (and the Actions tab's port lists) say where each port
  is wired on the sheet ("M0 → IMU_CONTROL_SUBSYSTEM.csr").
- 21:17 Checked the diagram: M0.
- 21:18 Added ForwardWrite and a perform for M0 on SENSOR_XBAR.
- 21:18 Closed the window; clicked SENSOR_XBAR.
- 21:19 Picked ForwardWrite → M0; IMU_CONTROL_SUBSYSTEM got ▶;
  clicked it.
- 21:19 IMU_CONTROL_SUBSYSTEM: no actions; Define actions of ….
- 21:20 In IMU_CONTROL_SUBSYSTEM's window the user walks through the
  tabs "to get my bearings" (the window covers the context: 75).
- 21:21 The user made + Action WriteImuRegister on IMU_CONTROL_SUBSYSTEM,
  "I figure it should be a more generic name and the specific task will be
  on the reg file. Maybe I keep the name generic on the regfile also?"
  The name was ESS's action def's: both subsystems now perform the same
  WriteImuRegister, which ESS has broken down (forwardWriteM0). Walking it
  at ICS would put the action inside itself. HA 2 gave no warning.
  Candidate (78): + Action warns when the name is an existing action def
  (with who performs it, and whether it is broken down); the core refuses
  an action def that contains itself.
- 21:22 The user (messages crossed) closed the window, clicked
  IMU_CONTROL_SUBSYSTEM and picked WriteImuRegister: the model now has
  WriteImuRegister containing writeImuRegister : WriteImuRegister (itself).
  Claude: undo it (one ↶), then the fix above.
- 21:24 Recovered (undo, ✕ the group, + Action WriteImuControlRegister).
  Checked: no action def contains itself; WriteImuRegister (ESS) has its
  one step forwardWriteM0; IMU_CONTROL_SUBSYSTEM performs
  writeImuControlRegister (in write by csr). ha check: ok.
- 21:24 Closed the window; clicked IMU_CONTROL_SUBSYSTEM.
- 21:24 Picked WriteImuControlRegister at IMU_CONTROL_SUBSYSTEM: level 2
  (ESS) walked.
- 21:25 The user checked the ESS sequence: "it looks correct".
- 21:25 Moving to the IMU control subsystem's sheet (level 3).
- 21:25 Clicked Actions… on the IMU control sheet.
- 21:26 Opened WriteImuControlRegister (double-click).
- 21:26 Clicked the csr edge port; REG_FILE got ▶.
- 21:27 REG_FILE: no actions; Define actions of REG_FILE….
- 21:27 REG_FILE's window: its IMU_SEQUENCER port has no port def (⚠
  on Port usages); "that is not part of this walk so I am going to leave
  it."
- 21:29 Made EnableImuScheduleReads on REG_FILE (in write by csr; no
  writeResponse: "not important for this exercise").
- 21:29 Picked EnableImuScheduleReads: three levels walked. Checked: top
  (PS → AXI4LITE_XBAR_S1_M2 forwardWrite_M1 → ESS writeImuRegister),
  ESS (forwardWriteM0 on SENSOR_XBAR → IMU_CONTROL_SUBSYSTEM
  writeImuControlRegister), IMU control (REG_FILE enableImuScheduleReads),
  each level's steps allocated on its own part def, the input bound into
  the first step at each level; no action def contains itself; ha check
  ok. 21:03 to 21:29: 26 min with defining the actions at three levels
  (and the self-containing detour).
- 21:30 The user: "sequence looks correct" (three levels).
- 21:30 Back to the top sheet to check the hierarchical sequence.
- 21:31 Asked what ◀ does (Back: the previous sheet in history; the
  path goes up by structure). On the top sheet, clicked Actions….
- 21:32 Opened the scenario's sequence on the top sheet.
- 21:32 Clicked Sequence.
- 21:32 Sees ▶ on the ESS lifeline.
- 21:32 Expanded the ESS lifeline.
- 21:33 ESS expanded: "I see the sensor xbar and the ICS...I see the
  write go through the sensor xbar and into the ICS."
- 21:33 Expanded the ICS lifeline (level 3).
- 21:34 ICS expanded: "I now see the reg file." The top sheet's
  sequence shows all three levels (PS → xbar → ESS[SENSOR_XBAR →
  ICS[REG_FILE]]).
- 21:34 The user: "we can stop logging." End of this scenario's log.

- 23:29 Step 7 (actions) called done by the user: "I think I good to call
  step 7 done." Open in the model: AXI4LITE_XBAR_S1_M2's actions deleted
  (to be rebuilt), and the scenario links that went with ForwardWrite's
  write_2. Candidates 49 to 84 in retrospective-3.md.

## Step 8: clocks and resets (2026-12-02)

- 07:24 Step 8 started: "it seems we talked about changing how clocks and
  resets are assigned." Talked it through before the trial work: click a
  source, then the clocks it feeds ("That doesn't introduce any new
  mechanics"). The user's design: modes chosen in the top bar (Scenarios,
  Clocks & resets; Memory map lit while open), each with its banner under
  the always-on resource banner; Assign sinks on a source's right-click;
  the sheet dimmed like the footprint, a halo on the ports that can join,
  unassigned counts in the banner; a subsystem with one clock input takes
  its inside along. Candidates 85 to 87 (part defs born clocked) logged,
  not built. Built as branch `clocks-mode` (merged).
- The user: "A little too much dimming. I can't read the names of the part
  usages ... the halo is based on the clock color. very nice." Names made
  dark and bold.
- The user: "the halo says I can override it." A click moves a port to
  this net; kept as it is (the user's choice).
- The user: "When I go to a subsystem, the shading is not applied." Fixed:
  the net follows into a subsystem's sheet and back up. "Since I was on the
  clock net at the top, it is kept as I traverse the hierarchy."
- The user added a reset synchronizer part while in the mode (editing is
  not blocked by a mode).
- The user put a reset in sys_clk_100mhz's domain on a reset port sampled
  by a clock on sys_clk_50mhz, and HA 2 took it: candidate 88 (refuse
  across clock domains; implementation to think through).
- The user: "the statistics helped, because I thought I was done assigning
  my resets, but the statistic said there was 1 left. So I looked around
  and found it."
- 09:11 Step 8 done: all clocks and resets assigned. Retrospective (the
  user): "It was easy and very natural. Being able to just point and click
  is nice. The dimming and haloing is nice. It just guides you to what you
  need to do without going to a completely new page and something new to
  learn."
- 2026-12-03 21:20 Clock and reset trees reworked (subsystems open in place,
  lines from the frame edge). Step 8 closed: "Every clock and reset has
  been assigned. I can view the topology. I might want to change some
  things, but for now I think it is good." Clock-domain groups and
  clock-domain crossings left for later (candidates 90, 92).

## Step 9: memory map (2026-12-03)

- 21:24 Step 9 started. Found: no root marked yet; four crossbars, all
  already Crossbar (AXI4LITE_XBAR_S1_M2 and Control_XBAR at the top,
  SENSOR_XBAR in EXTERNAL_SENSOR_SUBSYSTEM, comm_xbar in
  EXTERNAL_COMMUNICATION_SUBSYSTEM); two PS managers (FPD_CSR_1 to
  AXI4LITE_XBAR_S1_M2, FPD_CSR_2 to Control_XBAR), so two maps; 11 blocks
  with a csr port; SENSOR_XBAR.M3 reaches nothing.
- 22:30 Roots by port def (decided by the user): a root's port def
  specializes MemoryMapRoot as well as its bus (Axi4LiteManagerRoot :>
  Axi4LiteManager, MemoryMapRoot), so an IP comes with its roots; the
  port gives the base and map name. Built in the core; FpgaOne migrated.
  How the drone gets the new port def: the user chose to copy HA 2's
  new library over the design's ("We are still building this thing");
  libraries and IP to be worked out after the drone (candidate 94).
- 22:47 The user made FPD_CSR_1 and FPD_CSR_2 Axi4LiteManagerRoots (Set
  interface, in place) and set their bases (one slipped digit,
  0x0B00_0000, caught by reading the report and fixed). Memory map built
  as a mode with its banner (roots list, counts that go to the first
  case, Map/Define). Found on the way: HA 2's wire check called the
  root port against Axi4LiteSubordinate a mismatch; fixed (a root's
  port def wires as its bus).
- 23:11 Step 9 done: every window set, from the Map tab's right-click
  menus. `ha report addresses`: two maps, no problems, no warnings.
  PS_FPD_CSR_1 at 0xA000_0000 (comm_xbar, SENSOR_XBAR 64 KiB each, 4 KiB
  per block inside; timestamp 64 KiB), PS_FPD_CSR_2 at 0xB000_0000
  (DISCRETES, MOTOR_CTRL, watchdog, 64 KiB each). The user wondered if
  the Define tab is needed, then: "I think we will keep the define tab
  for now."
- 23:15 Retrospective on step 9 (the user):
  1. Roots by port def: "Having a defined root is the way to go. The
     architect should know where they are. Forcing him/her to
     positively identify them is a reasonable ask."
  2. Banner counts: "I like the banner counts. Anything to communicate
     completeness. Not sure I noticed the links that jump to the first
     missing window though." (The links are underlined text in the
     banner; not seen, so not yet a way in.)
  3. Windows on the Map tab: "I liked setting the windows on the Map
     tab. The map is what I am used to. The define tab is something
     new. It is nice to look at, but I'm not sure if we should keep it
     yet. I think it might grow on me." Define stays for now.
  Candidate 95 logged (wire check, buses with no named roles; older
  than this step).

## Step 10: generation (2026-12-03)

- 23:20 Generation is not HA 2's: `ha scaffold` (the user's choice over
  `ha gen vhdl`, which needs @HdlSource in the model: "I would prefer a
  configuration file that gets consumed. Then the configuration file can
  be kept under configuration control."). The user added `[scaffold]` to
  ha.toml (workspace ../../ws/drone, git-ignored).
- 23:25 Dry run on a copy: stopped at four ports inside
  IMUCTRLSUBSYSTEM with no port def. With stand-in types: 13 Rtl
  skeletons, 5 containers, 24 skeleton files analyse with GHDL,
  CLKRSTCTRL2 compiles; six blocks need a core from a vendor or by hand
  (PS, REG_FILE, four crossbars), exit 1. Found: the scaffolder's
  fpga_part is the template's default (xczu19eg-ffvc1760-2-e), not the
  model's XCZU5EG; vendor `acme`; snake names of ALL-CAPS defs
  (rstsync50_m, axi4_litexbars1_m2). The user: HA should say what is
  missing for a goal, `ha check scaffold` (candidate 96).
- 23:41 The user typed the four ports in HA 2 (IMU_SEQUENCER.SPI_MASTER
  Axi4LiteManager to SPI_MASTER's Axi4LiteSubordinate; ControlOut /
  ControlIn between REG_FILE and IMU_SEQUENCER) and ran `ha scaffold`:
  the workspace was built (12 components, 4 subsystems, the FPGA; 29 VHDL
  files, 17 cores). The new AXI-Lite link gives one warning in `ha report
  addresses`: SPI_MASTER is reached by IMU_SEQUENCER's own manager port,
  not by a map.
- 23:48 The user reviewed the generated files: "everything seemed fine.
  the fact I didn't have to write all the VHDL code is nice." Step 10
  done as far as the model goes; not done: cores for PS, REG_FILE and
  the four crossbars (vendor or by hand; candidate 94), the generated
  .rdl from the memory map (decision 14, not built), the device in the
  scaffolder's answers.

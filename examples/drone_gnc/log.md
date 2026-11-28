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

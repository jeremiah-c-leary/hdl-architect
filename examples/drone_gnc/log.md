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

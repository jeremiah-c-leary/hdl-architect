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

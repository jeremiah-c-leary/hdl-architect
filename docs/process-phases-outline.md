# Process phases: build outline (agreed 2026-12-27)

The plan for building `process-phases.md` (Decided 1-10). Each slice is one PR, merged before the next starts.

**Built** (2026-12-27): slices 1-4 merged as PRs #220 (BPMN terms), #221 (phases in the core, `ha check --phase`/`--phases`), #222 (the phase list on the PROCESS pane) and #223 (the [Phases…] window). Two changes from the plan: the pane is too narrow for the status and [Phases…] on its title line, so both start the line under it; and an activity's window in a phase lists the rules a later phase counts under Later phases. This file is the design record. Slice 5: the sensor hub trial briefs (outside the repository) were changed to `--activity` and `--phase` on 2026-12-27.

## Decided (P1-P4 agreed by the owner, 2026-12-27)

- P1. **Phases live in HA, in one file:** `core/process/phases.py`, beside `steps.py`. A phase is its name, its slug (`bid`, `architecture`, `preliminary-design`, `simulation`, `build`, `documentation`) and what it adds to the phase before it: whole activities, or only some of an activity's rules (Architecture's Define Behaviour: scenario_003, 005, 006; scenario_001 moved to Preliminary design 2026-12-29). Each phase includes everything before it.
- P2. **The PROCESS pane and the table come from the server.** `GET /api/process` also answers with the phases (which rules each one counts). HA 2 reads the core's answer and never works phases out for itself, as with the badges today (Decided 13 of the process outline: one place for the rules).
- P3. **The JSON follows BPMN terms (Decided 8):**
  - `"step"` becomes `"activity"`;
  - each activity gets `"kind": "task"` or `"kind": "sub-process"`;
  - `"steps"` becomes `"activities"`.

  This is not backward compatible for agents reading `--json`. Only HA 2 and the trial briefs read it today, and both are updated in slice 1.
- P4. **Code names stay for now.** The Python `Step` class and each rule's `step=` keep their names: renaming 42 rules is a sweep. Each file is renamed when a feature touches it (tidy first). Only what you and agents read changes: the CLI, its text, the JSON, HA 2's words and the docs.
- P5. **The selector starts on "All"** each time HA 2 opens: today's view, nothing dimmed, every rule counted, no "to go" line.

## Slices

### Slice 1: BPMN terms

- `ha check --activity [NAME]`: today's `--step`, renamed.
- `--step` is deprecated: it still works, is hidden from `--help`, and prints `ha: --step is deprecated, use --activity` on stderr. The exit code is unchanged (Decided 9).
- Text output says what each activity is, for example `Detail Architecture (sub-process)`. `--explain` says "Activity: Define Resets (task)".
- JSON as P3.
- HA 2: the pane's and window's words say "task" and "sub-process", and the step window becomes the activity window. Its look does not change.
- Docs: `docs/rules.md` (regenerated), `quick-start.md`, `ha2.md`, `roadmap.md`.
- Tests: the Python process tests and `processpane`/`stepwindow`/`processagree`, plus a test that `--step` still works and warns.
- Outside the repository: the pair trial brief's `ha check --step` lines (agent-trials). I will change those when you say so.

### Slice 2: phases in the core and on the command line

- `core/process/phases.py` (P1), with a test that each phase includes the one before it.
- `ha check --phase architecture`: that phase's activities and rules only. Exit 1 until it is green.
- `ha check --phases`: the table, as text, indented by sub-process. `--json` gives the same table for agents.
- A phase that needs an activity HA has no rules for (◌: Scaffold Design, Implement, Build, SDD) says "needs checks HA does not have yet". It never shows as green.
- `docs/rules.md` gains a "Phases" section listing each phase's activities and rules.

### Slice 3: the phase selector on the PROCESS pane

- The title line becomes `PROCESS    Phase [▾]  …    Architecture: 10 to go`.
- The list holds "All" (today's view, the default) and the six phases.
- In a phase, activities outside it are dimmed: dashed outline, grey name, no badge, still clickable (Decided 1). A sub-process's badge counts only the phase's rules.
- An activity that counts only some of its rules in this phase says so in its window: "In Architecture: scenario_003, 005, 006".
- The pick is not saved in the design (Decided 5). It lasts until you change it or reload.
- Tests: dimming, badge counts and the heading count, checked against `ha check --phase` (agreement test).

### Slice 4: the [Phases…] table window

- [Phases…] on the pane's title line (Decided 10) opens the window.
- Rows are activities, indented by sub-process; columns are phases; cells as in the mockup (✓, a number, ·, ◌).
- A column turns green when all its cells are ✓ or ·.
- Clicking a cell opens that activity's window, showing that phase's rules.
- Keyboard: the arrow keys move between cells, Enter opens one, Escape closes the window. It is tested by keyboard as well as by mouse.
- Tests: the cells agree with `ha check --phases --json`.

### Slice 5 (maybe): the trial briefs

- The briefs' "Done when" lines become `ha check --phase …`. This is outside the repository, so it is only done if you want it.

## Not planned (candidates)

- Generating a BPMN 2.0 XML file of the process (Visio and other BPMN tools can open it).
- Signing a phase off, and recording when it went green.
- Phases a team defines for itself.

> Question 1: agree P1-P4?
> Answer 1 (owner): agreed.
> Question 2: should the selector start on "All" (as today), or on the earliest phase that is not green yet?
> Answer 2 (owner): start on "All" (P5).

# Process phases: mockup (round 2, 2026-12-27)

**Built** (2026-12-27): slices 1-4 merged as PRs #220 (BPMN terms), #221 (phases in the core, `ha check --phase`/`--phases`), #222 (the phase list on the PROCESS pane) and #223 (the [Phases…] window). Two changes from the plan: the pane is too narrow for the status and [Phases…] on its title line, so both start the line under it; and an activity's window in a phase lists the rules a later phase counts under Later phases. This file is the design record.

## Decided (from round 1)

1. Steps outside the phase are dimmed, not hidden (Answer 1).
2. The steps × phases table is the view: it shows everything HA can check and what is left to do.
3. Both the selector and the table are indented as the process diagram is (sub-processes and the steps inside them).
4. The phases and their order stand as in section 3.
5. HA does not keep track of which phase a design is in: no ha.toml setting; the selector just shows the phase picked.
6. BPMN terms (round 2): an activity with activities inside is a *sub-process* (Create Quote, Develop, Detail Architecture, Document); the others are *tasks*. HA's text stops saying "step".
7. "Phase" stays (option A): BPMN has no word for it.
8. The CLI follows BPMN terms too (round 3): `--step` and "step" in `ha check`'s output change.
9. One option, `ha check --activity NAME`, for a task or a sub-process; the output says which (`Detail Architecture (sub-process)`). `--step` is deprecated: it keeps working, is hidden from `--help`, and prints `ha: --step is deprecated, use --activity` on stderr (the exit code is unchanged, so old CI scripts still pass; the JSON from `--json` stays clean). Two options (`--task`, `--sub-process`) were rejected: a task broken down later would break every command naming it.
10. [Phases…] (the table) and the phase selector are on the PROCESS pane's title line, not the top bar (round 5).

The owner's idea, made concrete for comment: the PROCESS pane shows where the design stands in a phase (Bid, Architecture, ...), and a table shows every phase at once. See `process-phases-outline.md` for what was built.

## The idea in one line

A **phase** is a gate: the steps (and sometimes only some of a step's rules) that must be green before the design moves on. The selector and the table read the same list, so they can never disagree. The pair trial's "Done when" lines are such lists written by hand; this writes them down once, in HA.

## 1. The selector (the PROCESS pane)

```
PROCESS    Phase [Architecture ▾]  [Phases…]        Architecture: 10 to go
 ( )                                   start event
  │
 ┌ Create Quote ─────────────── ✓ ┐   sub-process (frame, folds)
 │ ┌───────────────────────┐      │
 │ │ Create System Model   │ ✓    │   task
 │ └───────────────────────┘      │
 │   ...                          │
 └────────────────────────────────┘
  │
 ┌ Develop ─────────────────── 10 ┐
 │ ┌───────────────────────┐      │
 │ │ Import Requirements   │ 3    │
 │ └───────────────────────┘      │
 │ ┌ Detail Architecture ──── 5 ┐ │   a sub-process inside a sub-process
 │ │ ┌ Define Clocks ┐ ✓        │ │
 │ │ ┌ Define Resets ┐ 2        │ │
 │ │   ...                      │ │
 │ └────────────────────────────┘ │
 │ ┌───────────────────────┐      │
 │ │ Define Behaviour      │ 2    │   counts only the phase's rules
 │ └───────────────────────┘      │
 │ ┌┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┐      │
 │ ┆ Trace Requirements    ┆      │   dimmed: not in this phase
 │ └┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┘      │   (no badge; still clickable)
 │   ... (Scaffold Design, Implement, Build, Document: dimmed)
 └────────────────────────────────┘
  │
 (●)                                   end event
```

The pane already draws the process this way (processpane.js: start event, tasks, sub-process frames that fold, end event); the phase only dims shapes and changes which badges count. Its frames are the indent (Decided 3).
> comment:  the process steps should be indented per the process diagram.
> comment:  should we use the bnmp terms here so we do not make up our own?

> Reply (round 2): indented above (Decided 3). On BPMN terms: what HA calls a "step" is a BPMN *activity*: a *task* (Define Clocks) or a *sub-process* (Detail Architecture, which folds). BPMN has no "phase". Two ways:
> - A. Keep "phase" (a project term: bid, architecture...) and say *task* / *sub-process* for the steps in the pane and the table. `ha check --step` would stay as it is (or gain `--task` as another name).
> - B. Also draw each phase's end as a BPMN *milestone* on the process diagram (an intermediate event after the last task the phase needs).
> I lean to A; B only if you want the phases on your Visio diagram too.
> Question 5: A or B? And should the pane and the table say task / sub-process instead of step?

> comment:  I would really like to keep the BPMN terms.  So anything that has a process is a `sub-process`?  That would mean `Create Quote` isa  `sub-process` and `Create System Model` is a `task`.  `Develop` and `Detail Architecture` are `sub-process`es and `Define Clocks` is a task.  Do I have the correct?
> Comment:  eventually it would be nice to be able to generate a BPMN diagram.
> Comment:  I think we keep "phase"

> Reply (round 3): yes, you have it right. In BPMN a *task* is an activity that is not broken down further, and a *sub-process* is an activity with activities inside it. So the *sub-processes* are Create Quote, Develop, Detail Architecture and Document; every other step is a *task*, including SDD, the only task inside Document. "Step" goes from the pane, the table and `ha check`'s text (Decided 6), and "phase" stays (Decided 7). A generated BPMN diagram is recorded as a candidate: BPMN 2.0 has a standard XML file format that diagram tools can open, so HA would write that file rather than draw the picture itself.
> Question 6: `ha check --step define-clocks` is in briefs, docs and tests. Should it become `--task` / `--sub-process`, or one `--activity` (BPMN's word for both), keeping `--step` as an old name that still works?

> Comment:  If I understand your question, you are asking if we should change some CLI options to match BPMN nomenclature.  If that is correct, then I would want them to change to match BPMN terms.

> Reply (round 4): yes, that was the question (Decided 8). My proposal: one option, `ha check --activity define-clocks`, which takes a task or a sub-process (as `--step` does today; BPMN's *activity* covers both). `--step` keeps working for the old briefs but is no longer shown in `--help`. Same for `--explain`'s text and the JSON (`"step"` → `"activity"`).
> Question 7: one `--activity`, or two options `--task` and `--sub-process`? And keep `--step` as a hidden old name, or drop it?

> Answer 7 (owner, round 4): one `--activity`; keep `--step` hidden, and deprecated (Decided 9).


- The list is the phase's: steps outside it are dimmed (still there, still clickable), not hidden, so the whole process stays in view.
- A step that counts only some rules in this phase says which, in grey.
- The pane's heading counts the phase: `Architecture: 10 to go`.

> Question 1: dim the other steps, or hide them?

> Answer 1:  i think i would dim them

## 2. The table (a window: [Phases…] on the PROCESS pane's title line)

Rows are the steps, columns the phases. A cell: ✓ done, a number of findings, · not needed in that phase, ◌ HA has no rules yet (greyed step).

```
                               Bid   Architecture  Prelim design  Simulation  Build  Documentation
Create Quote
  Create System Model           ✓        ✓              ✓             ✓         ✓         ✓
  Decompose FPGA                ✓        ✓              ✓             ✓         ✓         ✓
  Estimate                      ✓        ✓              ✓             ✓         ✓         ✓
  Select FPGA Device            ✓        ✓              ✓             ✓         ✓         ✓
Develop
  Import Requirements           ·        3              3             3         3         3
  Detail Architecture
    Define Clocks               ·        ✓              ✓             ✓         ✓         ✓
    Define Resets               ·        2              2             2         2         2
    Clock Domain Crossing       ·        3              3             3         3         3
    Memory Map                  ·        ✓              ✓             ✓         ✓         ✓
  Define Behaviour              ·        2 (3 rules)    7             7         7         7
  Trace Requirements            ·        ·              4             4         4         4
  Scaffold Design               ·        ·              ·             ◌         ◌         ◌
  Implement                     ·        ·              ·             ◌         ◌         ◌
  Build                         ·        ·              ·             ·         ◌         ◌
  Document
    SDD                         ·        ·              ·             ·         ·         ◌
                             ───────  ───────────   ────────────   ─────────   ─────   ─────────────
                              DONE    10 to go       24 to go       ...
```

- A sub-process's row (Create Quote, Develop, Detail Architecture, Document) has no cells of its own; its tasks have them. (Or it could sum them, as the pane's badge does: say if you want that.)

- A phase's column goes green when every cell in it is ✓ or ·.
- Clicking a cell opens that step's window (as the PROCESS pane does), filtered to the phase's rules.
- ◌ cells never go green until HA has rules for those steps: a phase that needs them says "needs checks HA does not have yet".

> Question 2: is a step-by-phase table what you pictured, or one row per phase with a progress bar?
>  comment:  i think the table works.  it shows everything that ha can do and whether the user needs to complete something.
> comment:  i think this would benfit from an indent by process also.

## 3. First guess at the phases

| Phase | Adds to the one before | Reads as |
|---|---|---|
| Bid | Create System Model, Decompose FPGA, Estimate, Select FPGA Device (today's Create Quote) | enough to price it |
| Architecture | Import Requirements; Detail Architecture (clocks, resets, CDC, memory map); Define Behaviour's scenario_003, 005, 006 (scenarios with Gherkin; scenario_001 moved to Preliminary design 2026-12-29) | the structure and the intent |
| Preliminary design | the rest of Define Behaviour (walked: scenario_002, 004, item_001); Trace Requirements | how each scenario is done, traced |
| Simulation | Scaffold Design, Implement | RTL written and simulated |
| Build | Build | a bitstream |
| Documentation | SDD | the documents |

- Each phase includes everything before it (a column never needs less than the one to its left).
- The phases would live in one place in HA (beside the steps, `core/process/steps.py`), not in each design: every design goes through the same gates. The design does not record its phase (Decided 5).

> Question 3: are these the phases and the order? (Documentation may run beside the others rather than last.)
> comment:  i believe these are in order.
> Question 4: should the design say its current phase (ha.toml), or does the selector just remember what you last picked?
> comment:  I'm not sure we need to keep track off which phase we are currently in.

## 4. On the command line (agents)

```
ha check --phase architecture        # that phase's steps and rules; exit 1 until it is green
ha check --phases                    # the table above, as text; --json for agents
```

A trial brief's "Done when" then becomes `ha check --phase architecture` instead of a list of rule ids.

## Not in this mockup

- Who signs a phase off (a review), and keeping a record of when each phase went green.
- Phases a team defines for itself.

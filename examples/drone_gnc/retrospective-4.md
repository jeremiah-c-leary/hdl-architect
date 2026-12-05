# Retrospective 4: the whole trial

The drone trial, 2026-11-27 to 2026-12-03: a new FPGA design built in HA 2
from a made-up design package, from an empty folder to a generated
workspace. Retrospectives [1](retrospective-1.md) (steps 1 and 2),
[2](retrospective-2.md) (step 5) and [3](retrospective-3.md) (step 7) cover
their stretches; this one looks at the whole. The details, with times and
the user's words, are in [log.md](log.md).

## The numbers

| Step | When | Time | Result |
|---|---|---|---|
| 1. Set up | 11-27 | 6 min (redo) | Blocked first: no way to start from an empty folder |
| 2. The FPGA's ports | 11-28 | 93 min of work | 24 ports, 2 new interfaces |
| 3. The PS | 11-28 12:48 to 13:50 | about 1 h | The Zynq PS as a HardMacro, its PL clocks and resets |
| 4. Scenario titles | 11-28 13:50 to about 15:30 | about 1.5 h | 39 scenarios, mapped to the FC requirements |
| 5. Subsystems | 11-28 | 106 min of work | 3 levels, 19 part defs, 4 crossbars |
| 6. Estimates, device | 11-28 21:36 to 22:18 | 42 min (7 of estimating) | 10,250 LUT on an XCZU5EG (9%); tagged `bid` |
| 7. Actions | 11-29 to 12-01 | about 10 h of design work, then 10 to 26 min a scenario | Part actions, scenarios walked through three levels |
| 8. Clocks, resets | 12-02 07:24 to 09:11 | 107 min, building included | Every sink assigned |
| 9. Memory map | 12-03 21:24 to 23:11 | 107 min, building included | 2 maps, 11 windows, no problems |
| 10. Generation | 12-03 23:20 to 23:45 | 25 min | `ha scaffold`: 12 components, 4 subsystems, the FPGA; 29 VHDL files, 17 cores |

| Over the trial | |
|---|---|
| Model | 24 part defs; schema 0.12 from step 7 |
| HA 2 branches built | about 35, all merged into the trial branch; none pushed |
| Trial branch vs main | 315 commits, 160 files, +27,240 / −2,141 lines |
| Candidate fixes | 96 (retrospectives 1 to 3) |
| Blockers fixed mid-trial | 6 (no new design from an empty folder; no way to set an interface; no first device; in step 7, the filed-scenario import, the walk from a part, the Items window's item def box) |
| Edits outside HA 2 | 5, each at the user's request (one library copy among them) |

## Three phases

1. **Steps 1 to 6, the bid: using a tool.** Blockers in the first minutes
   of steps 1, 2 and 6, each fixed in a pause; then the work was mostly
   reading datasheets and thinking. The user's milestone: "At this point I
   would have enough to do the bid."
2. **Step 7, actions: designing a tool.** The trial's rule (blockers only)
   was set aside: "we are in the phase where I'm not sure exactly what I
   want so we will be prototyping." Two days, fifteen branches, and a
   learning curve in SysML actions; then scenarios took minutes.
3. **Steps 8 to 10, modes: a pattern found.** Each step got a mode with a
   banner of counts on the drawing it already showed. Built and used in
   under two hours each, with little friction: "It just guides you to what
   you need to do without going to a completely new page and something new
   to learn."

## What went well

- **Work on the drawing.** Click-to-connect, the halo and dimming for
  clocks, the footprint for walking, the right-click windows on the map:
  the steps that went fastest kept the user on the block diagram.
- **Counts that say what is left.** The resource banner's ⚠ not estimated,
  the unassigned clocks and resets ("the statistic said there was 1 left.
  So I looked around and found it."), the missing windows, the tabs' ✓ and
  ⚠N in dependency order. "Anything to communicate completeness."
- **Refusals that caught design errors**: manager to manager, an action
  inside itself, a root with no base.
- **The drawing as a design review.** A messy sheet pointed at the
  architecture (the time base moved to the top; one timestamp source per
  reader; the column count as a smell), and Claude's reviews found missing
  connections tied to requirements.
- **Speed against the user's current process**: estimates "one of the
  quickest steps" (Excel macro today); "a lot better than my Visio
  diagramming"; "the fact I didn't have to write all the VHDL code is
  nice."
- **SysML underneath, checked.** The whole model loaded and resolved in
  SysON, the new constructs (nested packages, allocations to performs,
  root port defs) each checked there before use.

## What was hard

- **Learning SysML actions** (about two hours) and showing them: action
  def, perform, item, port, flow, allocation together were "too
  confusing" until each layer got its own place.
- **Monotony**: clocks and resets on every part ("a pain", "very
  monotonous"), the crossbars' performs by hand, ports read one by one from
  datasheets.
- **Missing structure-level commands** shaped the design: no push down
  (the left half stayed as it was), no copy of a part def, no library of
  parts.
- **Where things live vs what is shown**: library vs design definitions,
  a view vs the model; settled only for port defs and actions.
- **The library is a copy**: the drone needed a new port def mid-trial,
  and the only way was copying HA 2's library over the design's.

## Decisions taken during the trial

| When | Decision |
|---|---|
| 11-27 | A design starts from the Start box / `ha new`; the standard library is copied in |
| 11-28 | Ports are chosen interface first (family ▸ role); `@ExcludeFromHdl` for pins that are not HDL (name not final) |
| 11-28 | Steps 1 to 6 are the bid; tag it, compare later |
| 11-29 | Define first: a part def's actions are defined on it; the walk only picks |
| 11-29 | Standard protocols' items live in HA 2's interface library |
| 11-29 | Tabs in dependency order, each with ✓ / ⚠N |
| 12-01 | An action def is one block's behaviour, not shared; copy the part def instead |
| 12-02 | Modes in the top bar, each with a banner under the resource banner |
| 12-03 | A memory map root is said by its port def (`Axi4LiteManagerRoot`); decision 14 changed |
| 12-03 | Generation is configured in `ha.toml` (under configuration control), not in the model |

And the user's three rules for HA 2's windows (retrospective 3): scope the
choices to the level worked on; all the information for a task in one
place; grouping is critical.

## The candidates, by theme

96 candidates, many already folded into later ones. Grouped here by what
they would change, with the trial's weight (how often it came up, what it
cost). The order is a proposal; the user decides.

1. **Completeness, for a person and an agent** (the strongest repeated
   signal): `ha check <goal>` (96), counts that look like ways in (step 9),
   a To estimate list (step 6), "nothing there" vs "nothing to fix" (60),
   say what else an edit changes (83), the bid as a baseline to compare
   against (step 6).
2. **Less repetition**: part defs born clocked, sampled by the only clock
   (33, 85 to 87); push down / pull up (31); a New part window (32); copy
   a part def (81); port multiplicity (41).
3. **Libraries and IP** (deferred to after the trial by the user): a
   system level and part defs for board parts (22, step 2's lesson), IP
   packages and crossbars as IP (63, 64), updating a design's library and
   more buses (94), a full AXI4 interface.
4. **Generation, to the end of the flow**: the `.rdl` from the memory map
   (decision 14), cores for vendor and hard-macro blocks, the device
   reaching the scaffolder, `@HdlSource` moved into cores, names from
   ALL-CAPS defs.
5. **Clock domains**: refuse or mark crossings (88, 92), synchronous clock
   groups (90), stacks in the clock tree (93).
6. **Correctness**: the wire check without named roles (95), an action def
   used at two levels (78), allocations to deleted performs (83).
7. **HA 2's own windows and polish**: no browser `prompt()` (16, 52),
   Properties… as the one place (13, 34, 36), menus near the edge (28), a
   resizable dock (80), the sequence diagram (68 to 73).

## How the trial ran

- **The log earned its place.** Times and the user's words made each
  retrospective quick to write and hard to argue with; the step 7 numbers
  show the cost of designing while using.
- **Fixing blockers in a pause kept it moving**, and step 7 showed the
  limit: when the tool's form is unknown, prototyping is the work.
- **The user's walkthroughs before building** (prose, click by click) were
  the fastest route to a feature that fit: the interface menu, the modes,
  the roots list.
- **Claude's mistakes, over the trial:** a task list that assumed a system
  level HA 2 cannot build; the stale page after an outside edit (cost the
  start of step 5); crossbars compared to clocks; mockups that copied a
  grouping without its reason; two bugs shipped with passing tests; a few
  times guessed rather than read from the clock; one `git commit -a`
  (it committed only a lint config).
- **Not yet shown:** the drone has no `.rdl`, no cores for six blocks, no
  synthesis (Vivado is not installed), so the flow past the scaffold is
  untried.

## Open after the trial

- About 35 branches, none in a PR (the user's call when).
- Whether the drone replaces FpgaOne as the worked example and regression
  design.
- AXI4LITE_XBAR_S1_M2's actions, deleted in step 7, to rebuild.
- The Cameo result (awaiting); the SysON project drone-full-check (to
  delete when the user says).

## The user's view (after reading this)

"It looks like you got everything down." The biggest takeaway: **a common
understanding of what to build**, before building it:

1. "Discovering we should use mockups."
2. "The prose that walked through what the user did and the desired
   responses."
3. "Not trying to do too much at once. The last part with the
   Axi4LiteMRoot issue. I had to stop to understand what you were
   proposing." (Step 9: the root port def, the library copy and the
   right-click conversion came in one proposal; the user took them one
   at a time.)

"Once we get this working well, I can see it saving a lot of time. There
are quite a few issues to resolve and some things we have not touched
(like building the library)."

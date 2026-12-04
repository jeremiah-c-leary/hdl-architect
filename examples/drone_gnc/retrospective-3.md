# Retrospective 3: step 7, so far (actions)

The drone trial's step 7, the actions, from 2026-11-29 09:10 to
2026-11-30 22:37. The details, with times and the user's words, are in
[log.md](log.md). Candidate fixes continue the numbering of
[retrospective 2](retrospective-2.md) (27 to 48).

Step 7 did not go as steps 1 to 6 did. It turned into a design session for
how HA 2 shows a part's actions, with HA 2 rebuilt between tries. So the
trial's rule, "fix only blockers; the log shows the tool as it was", was
set aside (the user's call, 2026-11-29 17:14: "I feel we are in the phase
where I'm not sure exactly what I want so we will be prototyping for a
bit"). The times below measure that design work, not a user using a
finished tool.

## The numbers

| | |
|---|---|
| Elapsed (the user present) | about 620 min (10 h 20 min) over two days |
| Result in the model | 39 scenarios filed in 3 top groups; part actions on 3 part defs (TIMESTAMP 3, the S1_M2 crossbar 4 action defs × 3 managers = 12 performs, the PS 2); 1 scenario walked end to end, of 39 |
| HA 2 branches built | 15, all merged into the trial branch (none pushed) |
| Schema | 0.12 (nested packages for the groups) |
| Blockers fixed | 3 (see "Bugs found") |
| Edits outside HA 2 | 2, at the user's request: the library's port_defs.json; the TimeStamp item removed so the user could add it again |
| `ha check` | model ok; the first scenario checked in SysON |

Where the time went, roughly:

| When | Time | What |
|---|---|---|
| 11-29 09:10 to 11:21 | 130 min | Learning SysML actions: action def, perform, steps, allocation; Gherkin as the bridge ("Framing action defs in terms of Gherkin is helping me") |
| 11-29 12:xx to 14:26 | 45 min of the user's | The Actions window (scenarios as an outline, groups); filing the 39 scenarios |
| 11-29 14:30 to 15:43 | 75 min | IP and "define first"; interface items in the library; the part's Actions window built |
| 11-29 16:54 to 18:37 | 100 min | The part's actions: list, table, package window, part def window |
| 11-29 20:24 to 23:06 | 160 min | Items, ports and port defs as tabs; actions grouped by action def; the crossbar (12 performs); the PS; the first walk, after two blockers |
| 11-30 20:50 to 22:37 | 105 min | Port defs and Port usages reworked like Actions; where definitions live versus what is shown |

## What went well

- **The grouped Actions tab.** "The final form of the actions tab is what
  really helped." An action def is a group, its perform actions under it;
  the first perform defines the items, the rest only pick ports. Six
  performs of the crossbar "really easily".
- **Tabs in the order things depend on each other.** The user's idea:
  Items, Port defs, Port usages, Actions, each ✓ or ⚠N, "then I would know
  I could work on a tab if everything to the left of it was good". "That
  felt pretty good going left to right."
- **Define first.** A part's actions are defined on its part def before a
  scenario uses them (decision 13 revised). It made the walk's choices
  small and certain, and showed what a part needs.
- **The library's interfaces carry items.** The crossbar needed no item
  defs or port defs of its own: defining it was ports and actions only.
- **Port defs in one place.** "All the information I need about the port
  def is now in one place": description, items, signals, settings, and 64
  to 48 bits by typing.
- **The first scenario walked** from the PS through the crossbar to
  TIMESTAMP and back, each step allocated to its perform action, and SysON
  resolved all of it.

## What was hard

The user, at the end of 11-29: "Things seemed a little out of hand getting
the actions down. It started with at least an hour learning how actions
are defined in SysML. That was valuable time spent though... Then a lot of
time trying to get a handle on how to display all the information we need
in a form that can be comprehended... it was just hard in the middle and I
was getting a little discouraged, but now I am hopeful again."

- **Several layers at once.** Action def, perform, item, port, port def,
  item def, flow: the early windows showed them together
  (`csr · write : RegisterWrite`, "too confusing"). They became readable
  once each layer had its own place.
- **Signals and items look alike.** `out attribute time` (a wire) and
  `out item timeStamp` (what travels) were confused twice; and an item's
  name and its item def were confused twice (the Items window's item def
  box was 2em wide: a bug).
- **Deleting goes right to left.** A TimeStamp item could not be removed
  while an action used it; each refusal named the blocker, but the order
  was not obvious until the tabs showed it.
- **A view versus where things live.** "For some reason I want to only have
  the non-library [port defs] that are on the timestamp [part def]... I'm
  trying to figure out why that bothers me. Maybe the actual implementation
  doesn't matter where it lives, maybe just the 'view' matters." Settled:
  definitions stay global; each part's window shows only what it uses (and
  new ones); the Package window lists them all.

## What the design work produced

Rules for HA 2's windows, from what worked and what did not:

1. **A uniform table of choices for each tab's own job.** Every row the
   same columns, every row filled by picking (the Actions tab), not a
   mixture of kinds of line.
2. **Group by a definition only where the group is where you edit it**
   (an action def's items; a port def's items, signals and settings), or
   where it has several usages here to edit one by one (an action def's
   performs). Otherwise a flat list in the part's order (Port usages).
   Copying the grouping without the reason did not feel right (11-30
   21:0x).
3. **Tabs in dependency order, each with its own ⚠.** A ⚠ sits on the tab
   of the thing that is incomplete.
4. **Show only what applies.** The library's definitions and other parts'
   are left out of a part's window; changing the library happens in the
   library.
5. **Choices in plain sight, long lists narrowed by typing** (the port def
   chooser), and nothing changed by accident.

And for the model: an [action def] with an `out` and a later `in` is a
loop with succession flows; the user's split (issue the write, complete
the write) fits HA 2's walk.

## Bugs found (fixed)

- **No step could be added to a filed scenario.** A step added an import
  to the group (a nested package, which has none), and the save was
  refused. Present since the groups (schema 0.12); the sequence and the
  footprint showed nothing. Found 11-29 22:3x, when the user could not
  walk.
- **The walk could not start at a part** (the PS starts a register write).
  Logged as "later" at 14:3x; it blocked the first walk.
- **The Items window's item def box** was squeezed into a 2em column (the
  signal rows' grid); it caused the same wrong model twice.

## What is still in the way

New candidate fixes, numbered on from retrospective 2.

### A. Bugs

49. **An action's item with no item def does not take its port item's**
    when that gets one: ✕ and + Item again.
50. **No browser test starts a walk at a part**, and none adds a step to a
    filed scenario (the bug above would have been caught).

### C. Editing

51. **Rename a perform action** (and an action def): today, delete and add
    again.
52. **HA 2's own windows instead of prompt() and confirm()** (+ Group, the
    deletes): still open from 11-29.
53. **The Actions window (scenarios):** "New group inside", and moving
    several actions at once.
54. **The part's right-click entries into the part def window**: its
    description, kind, Crossbar, and the rest, so the window has
    everything about the part def.
55. **+ Port def as names only** (family, driver, mirror), the tables
    filled after, left to right; today it is still the New interface…
    window with its signals.

### E. The walk

56. **Walk by clicking the exit port** (the user, 11-29 22:53: with define
    first, a port click narrows to the one action that leaves by it).
57. **Another path starting at a part** in a scenario that has steps
    already (only the first can today).
58. **One action that sends and later receives** (a plain flow, not a
    succession): a bus manager's write as a call and its return.

### F. The model

59. **The Package window's Interfaces tab** in the Port defs tab's form:
    all the design's port defs, each a group.
60. **An empty tab shows ✓**: "nothing to fix" and "nothing there" look
    the same.
61. **An item def's attributes** (`item def TimeStamp { attribute
    seconds; }`): today a name and a description only.
62. **`write` and `write_2`**: an action def with an in and an out of the
    same item def gets a numbered second name.

### J. Found after the retrospective

65. **Empty groups on another sheet**: the Actions window on a sheet that
    performs no scenarios shows every group as "0 of 0 walked"; say so and
    name the sheet that performs them (the user thought the scenarios were
    lost, 11-30).
66. **A signal's Type to LogicVector sets width 2** (if that is how
    TimeStampSource's time became 2 bits): ask for the width, or keep the
    last one.

67. **Order inside a leaf part's action**: an action def has its items but
    not their order; SysML gives the order by breaking the action down
    (sub-actions and successions), which HA 2 does only on a sheet
    (11-30 / 12-01: "We have the items, but not the order").

### K. The sequence diagram (12-01, the user's list)

68. **A lifeline's head shows the part's name only** ("PS", not "PS / PS").
69. **An expanded lifeline keeps its box**, stretched over the lifelines
    of the parts inside (the dashed bracket stays for now).
70. **A lifeline per boundary port** (RCVR_UART_RX, Interrupt, ...), not one
    for the sheet; one port used both ways (a csr's request and response)
    stays one lifeline.
71. **An action's box shows one line** ("1.1 messageReceived"), without
    its action def.
72. **An arrow's label without ": ItemDef"**; "it feels like I need a verb
    there instead of the action. Maybe I just need to name the action
    better."
73. **Short names for part usages**: `part <ECS> EXTERNAL_COMMUNICATION_SUBSYSTEM`
    (SysML's short name), shown on the lifeline, the full name on hover;
    long one-word names do not wrap.

### I. IP (for the deferred discussion)

63. **Crossbars as IP**: the other three crossbars need 12 + 8 + 16
    performs by hand, the same pattern each time.
64. **An IP package** carries its own item defs, both roles of the port
    defs it introduces, its action defs and its part def; an interface
    shared with other sources goes in a shared package or the library
    (logged 11-30 22:20).

## Notes

- **Claude's mistakes:**
  - advice to add `in writeResponse` to the PS's write action: with
    succession flows that is a loop; the user's two action defs were
    better;
  - a design-wide Package window when the user wanted one part's;
  - the Port defs and Port usages mockup that copied the Actions tab's
    grouping without its reason;
  - the filed-scenario import bug and the 2em item def box, both shipped
    with passing tests;
  - a duplicated log entry (removed).
- **Not measured:** how long a user takes to walk a scenario with the
  finished windows. 38 scenarios are left: the next part of step 7 will
  give that.

## The user's view (after reading this)

Three takeaways from the two days (the user's words):

1. "We need to ensure we are scoping the choices to the user at the
   appropriate level (this is the filtering of port defs to the part usage
   being worked on and the ordering of port defs)."
2. "We need to ensure we include all the information in one place for the
   user to perform the work (this is all the tab work we did bringing all
   the information for port defs and actions together in one place)."
3. "Grouping is critical. Flat lists do not help in understanding what is
   going on. The grouping of the actions at the package level via the
   banner, the grouping of the perform actions under the action def."

(Port usages stayed a flat list in the part's order, the user's choice for
that tab: its rows are the part's own ports, whose order is the grouping
there.)

"I think now I can move forward with step 7."

## Addendum: three scenarios after the rework (12-01)

With the reworked windows, step 7 went quickly:

| Scenario | Time | What it tested |
|---|---|---|
| Data from RC receiver received | "maybe 10 min" | an interrupt to the PS; re-walked from the sheet's edge port |
| RxMessageOnReceiver, inside the communication subsystem | a few min | the first breakdown, then ▶ in the top sheet's sequence |
| Software commands scheduled read of IMU | 26 min (21:03 to 21:29) | a register write through three levels: top, the external sensor subsystem, the IMU control subsystem, REG_FILE; actions defined on the way at each level |

The user's view (12-01, after the three-level scenario):

> "I knew what I had to do so it was quick and painless. Walking through
> the tabs from left to right seemed to help for some reason. Having the
> sequence as a visual feedback was helpful. Having the define option on
> part usages was very helpful. I didn't have to mouse around and find a
> menu option somewhere else. Defining the actions was easy, but we also
> know they are not complete. Maybe that is also a 'feature' where we can
> partially define an action def? I like how defining an action on a
> subsystem that it then shows up in the actions in the subsystems sheet.
> Overall the navigation was quick. The footprint helps because it focuses
> me on what is next. Not sure if there is a better way to do it. A
> progressive method where we start somewhere and then add blocks as paths
> are selected doesn't seem like it would be as helpful as seeing the
> entire block diagram. I had no real problems and it felt quick with very
> little friction."

What it found (logged in log.md, numbered on from K):

74. **Start: offers actions that take an input** (the PS's interrupt and
    write-response actions); only those that take nothing in can start.
75. **The part def window, opened from the walk, covers its context**: the
    scenario's name, the diagram, the ▶ ("I have no visual reference").
76. **A breakdown could start by itself** at the edge port its input comes
    in by: one start, one next part.
77. **Ports don't say where they are wired** (which M of SENSOR_XBAR reaches
    the IMU control subsystem): Port usages and the port lists could.
78. **An action def reused at another level was not warned about, and an
    action containing itself was not refused** (WriteImuRegister on both
    subsystems; recovered with one undo). The one that can damage the
    model.
79. **Partly defined action defs as a feature** (the user's question): the
    write actions have no writeResponse yet, on purpose. ⚠ already marks an
    item with no port; what is missing on purpose could be said too (a
    "to be completed" mark on the action def, in its description or as
    metadata), so it is neither forgotten nor flagged as an error.

80. **A resizable dock**: "I spend 90% of my time in the block diagram
    clicking and adding actions. I go to the steps to fix things. I go to
    the sequence to double check things are working well." A drag handle
    on the dock's top edge, the height remembered, and a way to shrink it
    to its tab bar while walking.

81. **Copy part def…** (the user, 12-01: "I would prefer to just make a
    copy of the whole part def", a 1-in 2-out crossbar made 1-in 3-out):
    its whole body (ports and settings, kind, estimates, performs and
    flows; a subsystem's parts and wires), its own action defs copied
    under names of their own (ForwardWrite_S1M3), and optionally the part
    switched to the copy, its scenario steps' action defs following.
82. **An action def belongs to one part def** (the user: "If one decides to
    change how it performs its action then it also affects the other
    block"): item defs and port defs are contracts and are shared; action
    defs are one block's behavior. Remove + Existing action def…
    ("too clunky"; Copy part def covers it), and ha check warns of an
    action def two part defs perform (today: ForwardWrite, on
    AXI4LITEXBARS1M2 and SENSORXBAR).
83. **Say what else an edit changes** before a ✕ on something shared or
    used by scenarios (deleting ForwardWrite's write_2 on one crossbar
    changed SENSOR_XBAR and three scenario links, 12-01); and ha check
    flags allocations to perform actions that no longer exist (it said
    "model ok" with three).
84. **On this part, or not**: the Action defs and Perform actions tabs in
    two sections, "On this part" and "Not on any part yet" (greyed,
    dashed), not only the header's words.

85. **A new part def is born clocked** (refines 33, the user, 12-02):
    Rtl, RegisterFile, VendorIp and Subsystem part defs get `clk` and `rst`
    when made, `rst` sampled by `clk`; not HwPart or HardMacro.
86. **A new port is sampled by the only clock**: while a part def has
    exactly one clock, every port added to it gets "Sampled by: clk"; with
    two or more, ⚠ and the user chooses (with 39).
87. **One-time "Sample every port by the only clock"** for the part defs
    made before 86 (a button in the Clock tree; one undo step).

88. **Refuse a connection across clock domains** (the user, 12-02, "a
    candidate: we need to think through the implementation"): a reset in
    sys_clk_100mhz's domain was put on a reset port sampled by a clock on
    sys_clk_50mhz, and HA 2 took it (only the problems list warns). The
    user thinks it applies to all ports. Proposal so far: a port's domain is
    the net its "Sampled by" clock is on; refuse when both ends have clocks
    on different nets; allow an end with no clock (asynchronous, as a
    synchronizer's input) or a clock on no net yet; in the core. Open:
    moving a clock afterwards (warn, not refuse?), ordinary wires too.

89. **The source list as a hierarchy** (the user, 12-02): in the Clocks &
    resets banner, sources grouped by kind, then by the part usage that
    drives them (the sheet's own ports under "boundary"; "sheet edge
    ports", HA 2's term, would also do: the user), showing the port name
    only:

        Clocks
           PS
              clk_100mhz
              clk_50mhz
           boundary
              ps_ref_clk
        Resets
           PS
              sys_rst
           CLK_RST_CTRL
              rst_100m
              rst_50m
           boundary
              ps_rst_n

    A <select> has only one level of groups, so this wants a small
    tree picker of its own (keyboard-first).

90. **Synchronous clock groups** (the user, 12-02): "a 100 MHz and 50 MHz
    clock are different clock domains, but they could be synchronous to
    each other." Clocks are assigned to a group; clocks in one group are
    related (a crossing between them is a timed path, not a CDC). Changes
    88: refuse only across groups, not across nets. Options for the model
    (to decide; must be SysML, no ad hoc field):
    a. an explicit group: a setting on the clock source (ClockOut, or a
       sheet's own clock input), e.g. `clock_group = "ps_pll"`; the user
       says which clocks are related.
    b. derived clocks: a ClockOut names the clock it is derived from (like
       SDC's create_generated_clock -source); a group is everything
       derived from one root. Gives the ratio too, but the PS's PL clocks
       come from PLLs the model cannot see, so a still needed there.
    Output: the clock groups an XDC needs (set_clock_groups -asynchronous
    between groups). Internal clock constraints have no owning tool yet
    (stacv owns the external interfaces): raise before building.
    In HA 2: the group in the Clocks & resets banner (source list grouped
    by clock group, with 89) and in the Clock tree.

91. **The clock tree's purpose** (decided by the user, 12-03): the
    topology, for understanding it and communicating it to others: who
    drives each clock. "Maybe that is enough for this diagram." Built:
    subsystems open in place (▶/▼), flatten hierarchy removed. Polish for a
    communication diagram: the PS's in and out port names overlap; a
    frame's entry could be a tab on its edge, not a full box.
92. **Clock domains on the sheet** (from the same talk): what the clock
    tree cannot show, crossings. Each part usage banded in its clock's
    colour (with 45) and wires between parts on different clocks marked,
    so which part runs on which clock, and where data crosses, are seen on
    the drawing itself. With 88 and 90.

93. **Stack the parts of one clock domain** in the clock tree (the user,
    12-03): the parts that only use the same clock are drawn as one stack,
    a box with the edges of the others behind it, and one line into it:

         +-------------+
         |             |+
    ---->|   part      ||+
         |             |||
         +-------------+||
          +-------------+|
           +-------------+

    A quick way to see everything in the stack: clicking cycles through the
    names, or hovering lists them all. Which one is not decided. Keeps the
    tree to its purpose (91, who drives each clock) when a clock has many
    parts. With 90 (one stack per clock group?).

94. **Libraries and IP** (the user, 12-03, step 9: "Once everything is
    settled, we can figure out how to handle libraries and IP"). Found
    when the drone needed a root port def: the design's library is a copy
    made when the project started, and HA 2 has no way to update it (the
    new library was copied over by hand, the user's call: "We are still
    building this thing"). Still to work out, after the drone example:
    a. updating a design's library from HA 2's;
    b. more memory-mapped buses and their roots (Avalon-MM, AXI4,
       Wishbone, ...);
    c. a pared-down port def (an Axi4LiteManagerRoot without the optional
       signals) kept in a library for others;
    d. part def libraries, and IP that can be put in a library (a
       processor that comes with its root ports and bases);
    e. making a port def built on a library one from HA 2 (Specialize…
       is offered only for the design's own port defs, and makes a mirror
       a root does not need); "Root of a memory map" and "Memory-mapped
       bus" as switches on a port def.

95. **The wire check passes two unconjugated ports of a bus with no
    named mirror role** (found 12-03 while building step 9's root
    wiring; older than it). A port def with no `conjugateOf` partner is
    its own counterpart, so `connect a.csr to b.csr` with both typed
    `AxiLite` (FpgaOne's bus, which uses `~AxiLite` for the other side)
    fits in `core/ops.py` (interfaces_fit) and HA 2's wire check
    (problems.js), though both ends drive the same signals. The VHDL
    generator does catch it ("signals have the same direction on both
    ends"). The drone is not affected: its buses have named roles
    (Axi4LiteManager / Axi4LiteSubordinate). Fix: with no named roles,
    a connect needs one end conjugated.

96. **Readiness checks by goal** (the user, 12-03, step 10: "It seems
    like HA (on the CLI) should be able to tell us what is missing based
    on what we want to do ... I would like an agent would want something
    like that too"). `ha check scaffold` lists what scaffolding needs,
    each item done or not, with what is missing:

        clocks assigned: done
        resets assigned: done
        memory map assigned: done
        port defs created: Error
           port def x is not defined

    Found by the step 10 dry run: four ports inside IMUCTRLSUBSYSTEM with
    no port def stop `ha scaffold` at the first one; the device chosen in
    step 6 does not reach the scaffolder's answers (xczu19eg, the
    template's default); six blocks need a core from a vendor or by hand.
    Output for an agent and CI as well as a person (JSON; non-zero exit;
    JUnit XML, the project's CI convention).

Not a candidate: building the diagram up as paths are chosen. The user
prefers the whole block diagram with the footprint lighting the next part.


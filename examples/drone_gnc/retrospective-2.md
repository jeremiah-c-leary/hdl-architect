# Retrospective 2: step 5

The drone trial's step 5 (2026-11-28): the FPGA broken down into
subsystems and blocks, and connected. The details, with times and the
user's words, are in [log.md](log.md). Candidate fixes continue the
numbering of [retrospective 1](retrospective-1.md) (1 to 26).

## The numbers

| | |
|---|---|
| Elapsed | 18:50 to 21:18, 148 min |
| Pauses | 42 min (20:08 to 20:43, 20:49 to 20:56), mostly design discussion |
| Work | about 106 min |
| Result | 3 levels, 19 part defs besides the top; 4 crossbars; 5 interrupts; 5 timestamp paths; a new interface (TimeStampSource/Sink) |
| Edits outside HA 2 | 1 (at the user's request: 7 VHDL names, 2 unused part defs) |
| `ha check` | model ok throughout |

Where the time went, roughly:

| Stretch | Time | What |
|---|---|---|
| 18:50 to 18:54 | 4 min | Blocked: nothing could be added (a stale page, Claude's fault) |
| 18:54 to 19:31 | 37 min | DISCRETES, MOTOR_CTRL, the IMU subsystem, the sensor and communication subsystems, the first crossbars |
| 19:31 to 20:06 | 35 min | The rest of the breakdown, with menu and layout friction |
| 20:06 to 21:18 | 30 min of work | Claude's review; interrupts, the watchdog, timestamps (fan-out, then one source per reader) |

## What went well

- **Connecting by clicking.** Making a matching port and its wire in one
  click, the port turning to face what it is connected to ("making a
  connection to a port on the wrong side moves the port to the correct
  side"), and parts dragging their wires with them.
- **Port spacing.** "I can squish them together and they always go to a
  set distance apart."
- **Interfaces checked on connect.** A manager wired to a manager was
  refused ("HA2 gave an error...nice").
- **Fan-out worked** when it was wanted: one sheet port bound to several
  parts, drawn as one vertical run.
- **New interface… again covered a gap**: TimeStampSource/Sink.
- **The review found what the drawing left out.** Interrupts (none at
  20:06), the watchdog's path to the motors, the RC receiver's timestamp,
  the GNSS reset's driver: all added within 40 minutes.

## Design the drawing produced

The user's hypothesis going in: a messy diagram means the architecture
needs work. Step 5 gave it three pieces of evidence and one rule.

1. **The time base moved to the top.** It started inside the sensor
   subsystem; the RC receiver in the other subsystem needed it too (FC-01:
   one counter).
2. **One timestamp source per reader.** The fan-out left each reader to
   decide its own delay; "if one sink decides to register the timestamp,
   but the others do not, then the time stamps could be off." TIMESTAMP
   now owns all five paths and their delay.
3. **The sheet's width.** Seven columns on the top sheet, two or three on
   the others; the user sees the left half (FPD_CSR_1: sensing and
   communication) and the right half (FPD_CSR_2: control and safety) as
   subsystems. "The number of columns could be an architecture smell."
4. **The rule: every fan-out has an owner.** A clock's is its source and
   buffer, the interrupts' fan-in is the PS's, `csr` is the crossbars'
   job, the timestamp is TIMESTAMP's. A shared vertical line means "find
   the owner", not "forbidden".

And one distinction, the user's: **clocks and resets are ubiquitous and
transcend hierarchy; a crossbar does not.** A crossbar is a part at one
place in the hierarchy. Its wiring is still the dull part of a block
diagram ("in Visio I have removed the CSR routing"), so it wants hiding in
a view, not removing from the model. (Claude had compared crossbars to
clocks; that was wrong.)

Interrupts ended as five wires straight to the PS, not one per subsystem
along the `csr` tree as discussed: workable at five, worth revisiting if
the left side becomes a subsystem.

## What is still in the way

New candidate fixes, numbered on from retrospective 1, in the same
groups. Weight is the trial's: how much it cost or how often it came up.

### A. Bugs

27. **A stale page fails silently.** After an edit outside HA 2, the
    server refuses every edit, as it should, but says so only in the
    small status word; adding anything "did nothing". Show a window or
    banner with a Reload button.
28. **Submenus near the right edge** are pushed back over their parent
    menu, and a deep one over the menu before it; open them on the left
    instead. Also, **hover has no grace**: a diagonal move to a submenu
    crosses the next row and swaps the submenu. Keep it open while the
    pointer heads into it ("menu aim").
29. **Double-click does not open a part's sheet**, though the tooltip says
    it does (likely: the first click's redraw replaces the box).
30. **Clicking a wire leaves the last part selected**, so Delete deletes
    the part, not the wire. Wires can't be selected at all.

### C. Editing

31. **Push down into a new subsystem…, and Pull up.** The step's weightiest
    finding: the user wanted it twice (the IMU at 19:07, the left half at
    20:45) and, without it, left the design as it was. The missing
    command shaped the architecture.
32. **A New part window** (HA 2's own, not `prompt()`: C.16): name and
    kind, and the part's clock and reset ports already filled in. Other
    ports stay with click-to-connect, which a list of ports would undo
    (the user's point).
33. **Clocks and resets on every part** ("a pain"): about four steps per
    part. With 32, or a sheet's default clock and reset that each new
    part joins.
34. **Name… vs Rename (VHDL name)…** (C.13, now with consequences): the
    user named seven ports with Name…, leaving the VHDL names the
    click had made. Properties… with one name field, for ports and
    parts.
35. **A click-made port is named after the other part**
    (`EXTERNAL_SENSOR_SUBSYSTEM_2` on the PS); name it after the port it
    connects to. With series names (C.15): `timestamp0`, `timestamp1`,
    then `_2`, `_3`, `_4`.
36. **Properties… for a part**: name, definition, kind, Crossbar,
    description; the menu keeps the actions (Open its sheet, Add a port,
    Flip, Move, Memory map windows…, Delete). About thirteen entries down
    to six.
37. **Crossbar is hard to find**: a tick in the part menu, where the user
    looked in Add. Offer it in the New part window (32).
38. **Deleting a part leaves its part def** (Rtl2, IMUCTRL), as deleting a
    perform left action defs in step 4. HA 2 has no way to delete an
    unused part def.

### D. Values

39. **`clock_port` is free text**: pick from the part's clock ports, and
    `ha check` refuses one that names none.
40. **`active` as a pick list** (D.17 promoted): the model now has High 4,
    high 3, Low 3, low 2, "rising edge" 1.

### F. The model

41. **Port multiplicity** (`port ts : TimeStampSource[5]`): SysML has it,
    schema 0.11 does not, HA 1 did. Five timestamp ports would draw as
    one.
42. **A delay setting on TimeStampSource**, so the delay TIMESTAMP owns is
    stated in the model.

### H. The drawing (new group)

43. **A part's box shows its name only**; the part def and kind on hover.
    Long names now don't fit.
44. **Port sides per part, not per part def**: flipping one crossbar
    flipped the other. And a subsystem's own sheet should start with its
    edge ports on the sides its box shows (csr was right on the box, left
    on the sheet).
45. **Clock and reset as a badge**, not pins (option, for after the trial):
    one label on the block, clock-domain colour showing crossings.
    *Retired 2026-12-07* (the user): "When you go into a subsystem, you
    need the clock and reset ports in the ports column in order to assign
    them." Clocks and resets stay ports. (Colouring parts by clock domain
    is a separate roadmap row, "Clock domains on the sheet", and keeps
    the ports.)
46. **"Show register wires" off**: hide `csr` wires (and optionally the
    crossbars) on the sheet, each `csr` port tagged with the crossbar port
    it hangs off; the tree in the Memory map panel.
47. **Interfaces that join the global nets**: the six global port defs
    are hard-coded. The timestamp, before it became one source per
    reader, wanted to be a net like a clock; a design's own fan-outs may
    still.
48. **Fan-outs as review items**: list every port with more than one wire
    and ask for its owner (the rule above). Also a sheet's column count.

## How the trial itself went

- **The pause was where the design happened.** Most of 20:08 to 20:43 was
  the global-signals question, the exceptions question and the test that
  came out of it. Pausing kept that out of the step's time, but it was
  step 5's best work.
- **Claude's review at 20:06 earned its place**: four missing
  connections, each tied to a requirement (FC-04, FC-12, FC-01, the GNSS
  reset).
- **Claude's mistakes:**
  - the stale page: no "reload HA 2" after the 15:27 edit outside HA 2,
    which blocked the step's first minutes;
  - crossbars compared to clocks and resets, which the user corrected;
  - interrupts first offered as a global net, before the `csr` tree.
- **Edits outside HA 2**: one, at the user's request, done with HA 2's own
  operations where they existed (`ha op`), tried on a scratch copy, and
  followed this time by "reload".

## Before step 6

The plan changes (the user's decision, 21:26): a new step 6, **estimates
and the device**, before the actions; the rest move down one. Nothing here
blocks it. Push down (31) is the one fix that would change the design
itself: with it, the user would make the left and right halves into
subsystems. Whether to build it before going on is the user's call.

## The user's view (after reading this)

- "Even though there were 22 candidate fixes, I think it went well
  overall. It is a lot better than my Visio diagramming. The catch of the
  manager-to-manager refusal was good."
- "Adding all the clocks and resets was very monotonous. One thing that
  could happen: if a [part usage] has only one clock, then HA 2 could
  auto-assign that clock to every [port usage] on the [part usage]."
  This joins 33 and 39: with one clock port, the reset's `clock_port` and
  every synchronous port's clock ("Sampled by") need no question at all;
  HA 2 sets them, and asks only when a part has two or more clocks (the
  PS, a clock-domain crossing).

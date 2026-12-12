# Retrospective 6: every crossing decided before the code

2026-12-07 to 2026-12-11, after [retrospective 5](retrospective-5.md). It
ended with a milestone of its own. The drone design has its whole hierarchy,
its clocks and resets defined and routed, and every clock domain crossing
identified, reviewed and mitigated, before a line of leaf RTL is written.
In the user's words:

> So at this point in the design cycle, I have a complete hierarchy, the
> clocks and resets have been defined and routed.  All clock domain
> crossings have been identified and mitigated.   All of this before I have
> started any coding.  I can scaffold up the design and any new IP I may
> need.  I can pull IP from a library.  The skeleton of the design is
> automatically created so I just have to care about the leaves.  We have
> structured the scaffolding to allow for mixing the generated and user
> controlled data.  I want to believe we have built something interesting
> here.
>
> Part of the goal of HA is to help ensure the design is correct.  That all
> the little things that can cause issues are resolved before you start
> coding the leaves.  We are getting there.

And on the way: "All the CDC crossings have been mitigated. I had to add
several 2DFF syncs, but that is the purpose of this exercise."

## The numbers

| | |
|---|---|
| PRs merged | 30, numbered #80 to #109, each through CI into `main` |
| `main` since retrospective 5 | 157 files, +12,637 / −1,567 lines |
| Retrospective 5's "What to change" | all four done by #84 (2026-12-07) |
| The CDC effort | #93 to #109: Synchronous to on every port, clock arcs, the [CDC] window, [Clock groups], [Crossings], mitigations, CDC parts, the drawing |
| Schema changes for CDC | one: `enum def`s (0.15, #98). Clock groups, reviews and mitigations are attribute and metadata usages of library defs, each checked in SysON first |
| The drone's crossings | all reviewed; several 2DFF synchronizers added |

## What went well: the user's view

In the user's words:

> 1)  the preview server worked well.  All I had to do was point my browser
> to the correct port and I could try out the updates.
> 2)  Mocking is still critical to our success.
> 3)  I started asking for more clarifications
> 4)  Keeping focused on just the CDC effort even though I ran into other
> updates I want to make
> 5)  Taking a break from the effort to think about the CDC friction we were
> experiencing

## What could have gone better: the user's view

> 1)  We got side tracked on CDC and tried to do too much.  Specifically the
> types of CDC crossings, etc...  We needed to be at a higher level, and we
> eventually got there.
> 2)  We should have asked if the CDC should have been in HA.  I think the
> answer is yes, but still.

On the second point, Claude's view is also yes, for the reason the user gave
above: HA's job is to resolve the little things before the leaves are coded.
The CDC work reads only what the model already says (port clocks, clock
arcs, groups) and records the architect's decisions in SysML. Checking the
RTL stays with a CDC tool (Questa CDC, the last step). What should have
been asked earlier is where the line between them falls. It ended up there
anyway: HA ships no CDC VHDL and no library of methods.

## What went well: Claude's view

- **SysON first, then the schema.** `ClockGroup`, `CdcReview` and
  `CdcMitigation` were each written as SysML, loaded in SysON and read back
  before anything was built. None needed a new schema construct.
- **The drawing was designed in the preview.** The crossing drawing got its
  final form from the user's changes there, one at a time: capture on the
  right, clock ports at the bottom, the synchronizer's readers, lines
  entering boxes only from the side and staying inside, `part usage` names
  only.
- **The architect decides.** "The architect should always be forced to say
  a crossing is valid" made the model simpler. A claim (a CDC part, a port
  mitigation) only fills in the justification; it never accepts a crossing.
- **One place for a fact.** A crossing shows a part's claim but links to
  where it is set ("a crossing should not change the part"). A CDC part's
  claim is its description, so its ports no longer carry a second one
  (option A).
- **Tested as the user works.** Gestures through the real page (clicks,
  keys, selects), and a test that every crossing's drawing keeps its lines
  out of box tops and bottoms.

## What was hard

- **Too much detail too early** (the user's point 1). Claude researched CDC
  method names and libraries (AMD XPM, Open Logic, PoC, SLAC surf,
  OpenTitan) and proposed a library of CDC part defs. The user's questions
  led back up: "Who knows what a user actually has for a synchronizer?"
  The answer was one role, `ClockDomainCrossing`, and the part's
  description as its method.
- **A claim taken for a decision.** #107 marked crossings into a mitigated
  port as accepted automatically; #108 reversed that.
- **Two places for one claim.** A port mitigation and the
  `ClockDomainCrossing` role could both say how a part copes, and the user
  could not see why the 2DFF drawing did not appear. Option A removed the
  second place.
- **Ideas explained in the abstract.** "Rows inside a CDC part" did not
  land ("where are these rows located? Does the user see them?") until the
  user built a `vendor_ip` with two clocks and saw it on their own design.
- **HA said nothing when the model claimed nothing.** UART_SYNC1 was a
  `ClockDomainCrossing` part whose input was synchronous to its own clock,
  so it claimed no crossing; its path was not drawn and HA gave no reason.
  Likewise the [Action defs] tab hides item names, so a second `UartData`
  item's name prompt looked like an error.
- **Claude's own slips**, caught in preview or CI: a claim shown on a reset
  into a synchronizer's data port, and a wired-port rule that broke a
  test.

## Decisions in this stretch

| When | Decision |
|---|---|
| 12-07 | One name per port (#83); clocks and resets stay ports (#87); registers derived from the bus port (#89) |
| 12-08 | Decision 19: all generated files in `gen/`, committed |
| 12-09 | Wrapped IP: VendorIp and UserIp share one layout (#91) |
| 12-10 | Decision 20: the model in `sysml/`, the drawings in `ha/` |
| 12-10 | Decision 21: every port says the clock it is synchronous to (#93) |
| 12-10 | CDC is a window, not a sheet mode, over the whole hierarchy; clock arcs required on every leaf ClockOut; clock groups are `attribute : ClockGroup` usages with one justification each |
| 12-11 | Crossings include async to async; reviews are `attribute : CdcReview` usages on the FPGA's part def |
| 12-11 | HA ships no CDC VHDL and no CDC library: a part def specializing `ClockDomainCrossing` is the claim, its description the method |
| 12-11 | Every crossing starts To review; claims only fill in the justification |
| 12-11 | `ha report cdc` becomes a candidate: probably a CDC section of the Software Design Document |

## What to change

1. **Start a new effort at the architect's level.** First settle what the
   architect must decide and see; kinds, names and libraries come later, if
   at all (the user's point 1).
2. **Ask "does this belong in HA?" first**, and where the line falls
   between HA and the tools around it (the user's point 2).
3. **Show a new idea on the user's design**, with a mockup built from it,
   before describing it in general terms.
4. **When the model claims nothing, say so.** A CDC part with no
   asynchronous input, and a name prompt with no explanation, both left the
   user guessing.

## Open

- CDC candidates: stale reviews ("No longer a crossing" with [Delete]); the
  ALERT reset-level check (synchronizer flops reset to the de-asserted
  level); FPGA pins without a clock counted in the CDC header; a ⚠ for a
  CDC part whose ports are all on one clock; the CDC section of the SDD
  (with the crossing finder ported to Python).
- The Questa CDC Tcl: the last step of the CDC effort.
- Others met on the way: item names in their own column on [Action defs];
  the [Port usages] candidates (hide the reset's `synchronous`,
  Description and In HDL columns, `duty_cycle`).
- Still open from retrospective 5: empty architectures, PeakRDL output in
  a generated core, a RegisterFile outside a ComponentSubsystem.

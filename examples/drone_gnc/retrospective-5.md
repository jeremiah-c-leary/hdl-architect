# Retrospective 5: from the model to the simulator

2026-12-04 to 2026-12-06, after the drone trial ([retrospective 4](retrospective-4.md)).
It ended with the milestone the whole project was aiming at. The drone
design, drawn in HA 2, was scaffolded into a workspace, compiled by FuseSoC
and loaded whole into Questa's GUI: "The entire architecture is there. All
the components. that tells me everything compiled and was loaded
correctly."

## The numbers

| | |
|---|---|
| PRs merged | 28, numbered #47 to #78, each through CI into `main` |
| `main` since retrospective 4 | 160 files, +14,342 / −1,391 lines |
| New kinds | `HardMacro :> VendorIp` (a hard macro is a vendor IP in hard silicon); `ComponentSubsystem :> Subsystem` |
| IPs drawn in IP mode | 4: `SPI_MASTER_3WIRE`, `SPI_MASTER_4WIRE`, `axi4lite_crossbar_s1_m2`, `axi4lite_crossbar_s1_m3` |
| The build | `ha scaffold-ip`, then `ha scaffold`; FuseSoC; GHDL (`sim`) and Questa (`questa`): 0 errors |
| Questa warnings | 13, every one an output with no driver: the architectures are still empty |

## What went well: the user's view

In the user's words, after loading the design into vsim:

> From the SysML spike we kept focus on the goal of modeling in SysML.  We
> also focused on separation of concerns.  That is what led to the final
> part window (still can't remember what this is called) that has all the
> tabs in the order from left to right.  It seemed every confusing aspect
> was when we combined concerns.  When we split `action defs` from `perform
> actions`, it became clearer.  When we split `port defs` from `port
> usages` it became clearer.  When we split `part defs` from `part usages`
> it became clearer.  We are trully modeling an FPGA in SysML, and by using
> SysML terms I want to believe I am getting a better understanding of how
> SysML models.  It will also force others to learn the language and
> concepts to.
>
> We spent a lot of time solving friction points:  Clock and resets,
> utilizations, the memory map, IP etc...  If something felt hard, and we
> hit times when I was discouraged, we worked through it.
>
> Realizing that we should try to stay in the block diagram as much as
> possible led to the assigning of clocks and resets by "painting" the
> ports.  Realizing we should dim elements that are not germaine to the
> current task was critical.  In fact, that was another theme running
> through the development.  Only show the user what is relavent to the
> current task.  That led to filters everywhere and reduced the choices.
> Before the filters, things were overwhelming because the user didn't know
> what was relavent.
>
> The realization that we had "modes" was important.  Again, because it
> allowed us to focus the user on what was important.  The clock and reset
> allowed the user to assign clocks and resets.  The memory map focused the
> user on creating the memory map.  IP allowed the user to create and
> update IP.
>
> The separation of concerns was applied everywhere (so far).  IP can only
> be changed in the IP mode.  HA2 is an editor and viewer.  Building the
> design is outside it's pervue.  That allows the user to use any tool they
> want to build the design.
>
> The focus on incremental data and not forcing the user to have all the
> information for the entire design is critical.  We add information
> depending on the task we want to perform.  Only doing the bid, then
> create the diagram and add the estimates.  I believe we do not even need
> to connect anything together.  Want to build the design, then add
> connections and types.  Want to build the memory map, then add the memory
> map information.
>
> It was a struggle to get to where we are, but I think I learned a lot
> about SysML.  More than once we had to stop and educate me on SysML.
> Things are still a bit fuzzy, but I think I am getting it.
>
> We have built a discipline centric editor/viewer that understands SysML.
> I don't know if something like this exists out there somewhere, but I
> think we are proving my assertion that SysML can be used as a database to
> model and build FPGA/ASIC designs.

And:

> oh yeah, I forgot about the mockups.  They were critical to our
> communication.  Also the conventions in our texts where I highlight SysML
> terms in left ticks and buttons in square brackets.
>
> And the key is to think of FPGA implementation in SysML terms.  We didn't
> need to create our own language or concepts, and SysML was able to
> support everything we threw at it.

(The window is the **part def window**.)

### The themes

1. **Think of FPGA implementation in SysML terms.** No language or
   concepts of our own: SysML supported everything the design needed.
2. **Separation of concerns.** Each confusion came from two concerns in
   one place. Splitting `action def` from `perform action`, `port def` from
   `port usage`, and `part def` from `part usage` made each clearer. That
   split is SysML v2's own definition and usage pattern: the clarity came
   from following the language. The same rule put IP changes in IP mode
   only, and kept HA 2 an editor and viewer, with building outside it.
3. **Show only what is relevant to the task.** Staying on the block
   diagram (painting clocks and resets onto ports), dimming what is not
   part of the task, filters everywhere, fewer choices, and modes (Clocks &
   Resets, Memory Map, IP), each focused on one job.
4. **Incremental information.** The design never has to be complete. Each
   task adds what it needs: the bid needs the diagram and estimates, not
   the wiring; the build needs connections and types; the memory map needs
   its own data. The build in this stretch asked only for what a build
   needs (ports, wires, kinds, cores).
5. **How we talked.** Mockups before building; SysML terms in `backticks`
   and buttons in [square brackets], so it is always clear which words are
   SysML's and which are HA 2's.

These join the three rules for HA 2's windows from
[retrospective 3](retrospective-3.md): scope the choices to the level
worked on, all the information for a task in one place, grouping is
critical.

## What went well: Claude's view

- **HA 2 stayed an editor.** The user decided on 2026-12-06 that
  generation belongs in a separate tool, because it holds business logic.
  That held through the rest of the stretch: vendor wrappers,
  ComponentSubsystem and Questa were all changes to the scaffolder, with
  nothing in the editor but a new kind.
- **One decision at a time, recorded before building.** Decisions 16
  (registers) and 17 (scoped names), the kinds, where files go and their
  suffixes: each was settled in conversation, written into HANDOFF.md and
  CLAUDE.md, then built.
- **Mockups caught the details.** For ComponentSubsystem, the user changed
  three things in the mockup (the `_rtl.vhd` suffix, `components/`, and a
  flag in HA for a part def used in two places) before any code existed.
- **Checked, not assumed.** Every scaffolder change was tried on a scratch
  copy of the drone workspace and compiled with GHDL, and later Questa.
- **The build followed the model.** Nothing in the drone's build was
  written by hand: the structural VHDL, the entities, the cores and the
  libraries all came from the model.

## What was hard

- **A preview mistaken for the real thing.** Claude's preview server for
  #74 ran on a scratch copy that looked exactly like the user's HA. The
  crossbars' estimates were entered there, not in the user's files, and
  this was found only hours later ("4 not estimated blocks").
- **Names that misled.** A copied IP kept the original's port name
  (`spi3wire` on a 4-wire SPI). The library's SPI item `transfer` reads
  badly. In the port menu, "Name…" sets a readable label, and the rename
  is "Rename (VHDL name)…", last before Delete.
- **Cleanup by hand after a kind change.** Making IMUCTRLSUBSYSTEM a
  ComponentSubsystem left old folders to delete. The scaffolder said which
  and why, but never deletes them itself.
- **Tool gaps.** Edalize's flow API has no Questa tool, so the `questa`
  target uses its older tool API: the one recorded exception to the
  flow-API rule.
- **SysML was still being learned along the way**: "More than once we had
  to stop and educate me on SysML. Things are still a bit fuzzy, but I
  think I am getting it."

## Decisions in this stretch

| When | Decision |
|---|---|
| 12-04 | The IP method is viable; IP mode in HA 2 (Create IP, Load IP, Copy IP) |
| 12-05 | Decision 16: registers live inside their block, or in a RegisterFile part anywhere; its HDL is owned like Rtl |
| 12-05 | Decision 17: scoped names |
| 12-06 | Decision 16 confirmed: the register file conforms to the design; the designer owns the `.rdl` and the mapping |
| 12-06 | A part usage's window cannot change its part def; IP estimates are changed only in IP mode |
| 12-06 | HA 2 is an editor and viewer; scaffolding is a command-line step (`ha scaffold-ip`), not a button (a candidate only) |
| 12-06 | An IP always gets a core, an entity (from the model, every run) and an architecture (once, then the designer's) |
| 12-06 | `HardMacro :> VendorIp`; vendor IP wrappers go in `vendor_ip/` |
| 12-06 | `ComponentSubsystem :> Subsystem`: one folder under `components/`, one core, one library; a part def used in one and elsewhere is flagged in HA 2 |
| 12-06 | Questa as the simulator to show (the tool used at work); GHDL stays for CI |

## What to change

1. **Label every preview server.** For example, a banner reading
   "PREVIEW: a scratch copy, not your files". Claude's first proposal.
2. **The SPI item's name.** Proposed: `transfer` → `transaction`
   (`SpiTransfer` → `SpiTransaction`). Not yet decided.
3. **The port menu** (a candidate): "Rename…" first, and "Readable name…"
   in place of "Name…".
4. **Tidy `scaffold.py`'s `main()`** before the next scaffolder feature: it
   is still one long function from the spike.

## Open

- **The architectures are empty.** The design compiles and loads but does
  nothing yet. Next: a testbench, or a first leaf filled in.
- **Hand-written files in a generated core.** PeakRDL's output for REGFILE
  has nowhere to go yet.
- **A RegisterFile outside a ComponentSubsystem** has no scaffold path.
- **Candidates:**
  - [Scaffold] in IP mode;
  - revisiting UserIp and its HDL map;
  - the action checks for Rtl IPs.
- Whether anything like HA 2 exists elsewhere: not yet searched.

# HA 2: the drawing editor

A re-imagined hdl-architect: a drawing tool over the model's SysML-shaped
JSON (`src/hdl_architect/core/schema/sysml-json.schema.json`), with HA 1's planar
column / gutter layout. The JSON files are the source of truth; HA 2 edits
them, like SysON edits its model. Box positions live in a separate layout
file next to each model file (`<file>.layout.json`), never in the model.

## Run

    scripts/ha2                     # the Wi-Fi packet router; first run sets everything up;
                                    # if HA 2 is already running, it restarts it (reload your tab)
    scripts/ha2 --path DIR ...      # another model; PORT=8800 scripts/ha2 for another port

or, with the venv active:

    ha serve --path examples/wifi_router
    # or FpgaOne
    cd examples/fpga_one && ha serve --path lib --path ip --path subsystems --path fpgas

Then open http://127.0.0.1:8765 (add `#SheetName` to open a sheet). Every
edit saves within half a second; the status at the top right says when.

**A new design:** run HA 2 on an empty folder (`scripts/ha2 --path DIR`) and
the sheet area shows **Start a new design**: the FPGA's name and its device
(or "set it later"). Create writes `ha.toml`, `library/` (a copy of the
standard library: part kinds, port defs, devices; the design owns it) and
the FPGA's empty part def, then opens its sheet. It works only in a folder
with no model files, so it never overwrites anything. From a terminal:
`ha new DIR --top NAME [--device D]`. Step by step: [quick-start.md](quick-start.md).

## The model behind the picture

| On the canvas | In the model JSON |
|---|---|
| a sheet | a part def with parts |
| a component | a part usage; its ports are its part def's ports (so a new port appears on every instance) |
| a sheet's edge ports | the sheet's part def's own ports |
| a solid wire between components | `connect a.p to b.q` |
| a dashed wire from an edge port | `bind p = a.q` |
| a component's kind (its colour, HA 1's: grey Subsystem, green Rtl, orange VendorIp, blue HardMacro, yellow RegisterFile, purple HwPart, light purple HwAssembly, red FPGA) | what its part def specializes; change it on the part def itself: the Package window (select it), or IP mode for an IP |
| an interface (port def) on a port | the port's `type`; a port may have none while exploring (drawn hollow; filled = has one) |

## Doing things

- **Add a component:** right-click a column, then pick a kind (it gets its
  own new part def) or "Add an instance of a library part".
- **Open a sheet:** click it in the Sheets tree on the left. Each sheet sits
  under the sheets that have it as a part; ▾ folds a branch, and the
  Sheets heading folds the whole section. Port defs are in the Package
  window.
- **See what to do next:** the Process section, under Sheets, draws the
  process in BPMN: a start event, tasks, sub-processes (frames with tasks
  inside) and an end event. Each task's badge is its number of findings, ✓ when there are none, ?
  when a rule cannot check yet, or NA when none of its rules apply to the
  design (Memory Map with no part that has registers; its window lists them
  under Not applicable, each with why); greyed tasks have no rules yet. Click a
  sub-process's name to fold it: it shows ⊞ and the sum of its findings.
  The badges follow every change. Click a task or sub-process to open its
  window (titled with its name and kind, e.g. "Define Resets (task)"): what
  it is for, its coverage (how many of its checks pass), To do (each
  failing rule with "n of m", why and how to fix, and its findings, each
  with [Go] to where it is fixed) and Done. A port's Properties… opens on
  top of the activity window: Save brings you back to it, the finding gone and
  the next [Go] focused, so Enter, fix, Save works down the list. A
  window (part def, Package, CDC, Memory map, Actions) sets the activity window
  aside; closing it brings the activity window back, up to date. A sheet or
  the Requirements mode closes it; a clock or reset port on no net opens
  its sheet with the port's net menu. `ha check --activity` prints the
  same, and `ha check --activity <name> --json` gives agents each finding's
  place (`docs/rules.md`).
- **See one phase:** the list on the Process title line starts on All (the
  whole process, as above). Pick a phase (Bid, Architecture, Preliminary
  design, Simulation, Build, Documentation) and the activities outside it
  are dimmed (dashed, grey, no badge, still clickable); the badges count
  only the phase's rules, and the line under the title says what is left
  ("Architecture: 10 to go"; ◌ when the phase needs checks HA does not
  have yet, ? when a rule cannot check yet). An activity's window then
  counts only the phase's rules, says when the phase takes only some
  ("In Architecture: scenario_003, ...") or none, and lists the others
  under Later phases. The pick is not saved; `ha check --phase
  architecture` prints the same.
- **See every phase at once:** [Phases…], under the Process title, opens
  a table: the activities (indented by sub-process) by the phases. A cell
  is ✓, a number of findings, ?, NA, · (not in the phase) or ◌ (HA has no
  rules yet); "(4 of 7 rules)" when the phase counts only some. A column
  goes green when every cell is ✓, NA or ·; its foot says what is left.
  The focus starts on the picked phase's first cell to do; the arrow keys
  move it, Enter (or a click) opens the activity window on that phase's
  rules, and closing it brings the table back on the same cell. Escape
  closes the table. `ha check --phases` prints the same.
- **Connect two components:** click one, Ctrl+click the other. Each gets a
  new port named after the other, facing it, and a wire joins them.
- **Wire two existing ports:** click one port (it turns orange), then click
  the other. Two component ports get a connect; a sheet port and a component
  port get a bind. The interfaces must fit (a connect joins the two roles of
  one interface, e.g. Axi4LiteManager and Axi4LiteSubordinate; a bind the same
  one); if one end has no interface yet it takes the matching one. Refused,
  with a reason: two ports on one component, two components in one column,
  two sheet ports, a wire that already exists, clocks/resets/SYSREF (those are
  nets). A port with no other wire is turned to face the wire.
- **Wire an existing port to a new one:** click the port, then click a
  component (a new port there, of the mirror interface if the port has one)
  or a sheet edge (a new sheet port, bound to it). Esc cancels.
- **Add a port:** right-click an edge band (a port of the sheet) or a
  block (a port of its part def), then **Add a port ▸ family ▸
  interface**, and fill in the **New port** window (see
  [Interfaces](#interfaces)). Click an edge port, then a component, to bind
  it.
- **Interfaces:** right-click a port, **Set interface ▸ family ▸
  interface** (or **No interface (untyped)**). An untyped port at the
  other end of its wire is typed too: the mirror role across a connect
  (Axi4StreamTransmitter -> Axi4StreamReceiver), the same interface across a
  bind. A wire whose two ends do not match is flagged.
- **Columns:** right-click a gutter to add a column there; right-click a
  column to add one on either side or remove it (if empty).
- **Resize:** drag a component's bottom edge, or its top edge (it never gets
  shorter than its ports need). Dragging the top down past a port pushes the
  port down, and the wire's other end follows it.
- **Move:** drag components up and down and between columns (or select one
  and press Ctrl+← / Ctrl+→); drag a port
  along its side (it stays inside its block: resize the block to make room); right-click a port, "Move to the other side".
- **Flip a component:** select it and press F (or right-click, Flip): all
  its ports swap sides.
- **Move several ports to the other side:** Shift+click each port (or
  Shift+drag along a sheet edge to pick every edge port in that range), then
  press F or right-click one of them.
- **Each part usage has its own port layout** (the user, 2026-12-06: "Each
  part usage needs to be independent"): flipping a part, moving a port to
  the other side or dragging it along its side changes that part only. The
  sides and positions are kept with the part in its sheet's layout file
  (`sheets.<sheet>.parts.<part>.ports`). The part def's own layout
  (`ports.<part def>`, an IP's in its own folder) is the default a new part
  usage starts from; changing it later, e.g. in the IP's drawing, leaves
  existing part usages alone. A part def's own sheet edge has its own
  sides too.
- **Open:** double-click a subsystem (anything drawn as a sheet) to open
  its sheet; double-click any other component for its Properties window.
- **Rename / delete:** right-click a component, port or wire. Delete
  removes the selected component. A component's menu has only
  Properties…, Flip, Memory map windows… (a crossbar's) and Delete (the
  user, 2026-12-07); rename a part, or change which part def it is
  (Change definition…), on its Part usage tab. Its window (Properties…) has a tab per element: the part def's
  tabs first, then **Part usage** with the part's own name, definition and
  description (the user, 2026-12-06: "the rule is you can change the part
  def if it is within your scope").
- **Navigate:** double-click a component to open its sheet; the breadcrumb
  shows where you are; ◀ (or Alt+Left) goes back.
- **Undo / redo:** Ctrl+Z, Ctrl+Shift+Z (or the arrows at the top).

The canvas keeps every wire horizontal where it can: between components the
part you drag leads and the other end follows, whichever side it is on
(otherwise the left end sets the height and the right end follows); an edge
port follows the component port it is bound to. A partner blocked by the part
below it in its column cannot follow all the way. Two components in the same column cannot be
wired ("maybe a level of hierarchy is missing", as HA 1 says).

## Interfaces

An interface is a pair of port defs, one per role: the side that drives the
signals (`Spi4WireController`) and its mirror (`Spi4WireTarget`,
`conjugateOf` the first). Each belongs to a **family**: an abstract port def
its driving role specializes (`Spi4WireController :> SPI`). The menus list
interfaces by family; each interface shows its description. The SPI family
has four kinds: 4-wire, 3-wire (a bidirectional SDIO), read only (SCLK, CSB
and SDO: an ADC that only sends) and write only (SCLK, CSB and SDI: a DAC
that only takes); each carries only the transfers it can make (a read-only
SPI has `read` and `readData`, no `write`). The UART family has `UartDte`/`UartDce`
(both lines) and two one-way kinds: `UartTransmitter` (txd only, the sender)
and its mirror `UartReceiver` (the receiver). A design that only sends or only receives
uses one of them; one that does both has a TX and an RX port, so each line
says its own clock.

A HW part's port names its interface's **protocol standard** in its
Properties… (`@ProtocolStandard`, named `InterfaceStandard` before
2026-12-28): one defined in the Package window's **protocol standards**, or
**Unknown** when it is not found out yet. Unknown passes `standard_001`
(something was picked); an empty pick fails it. The electrical side
(LVCMOS33) is not a protocol standard: it is the pins' I/O standard.
The library brings two standards every design can pick: `SpiSboa621`
(SPI, TI's SBOA621 *Understanding the SPI Bus*) and `I2cUm10204` (NXP's
UM10204 *I2C-bus specification and user manual*, Rev. 7.0). They are picked,
not edited or deleted; a design wanting other values defines its own. A
discrete's standard is usually an internal document (the board's ICD),
defined in the design.

## Sheets and HW assemblies

Each sheet holds only the part defs of its level (the user, 2026-12-28):
the system sheet the FPGA, HW parts and HW assemblies; a HW assembly's sheet
HW parts and assemblies; the FPGA's and each subsystem's what goes inside
the FPGA. The column menu and **Add an instance of a library part…** list
only those; `ha add-part-usage` refuses the rest, and `part_002` finds parts
placed before.

A **HW assembly** (`HwAssembly`) is a group of HW parts on the board: a
board or module, or only a grouping (alarm inputs, enables). It is a
subsystem for the board: double-click it to open its sheet, where its edge
ports are bound to the HW parts inside. HA generates nothing from it: no
HDL, no estimate, no clocks. The system rules follow a wire through its edge
ports (`system_003` names a HW part inside as `SYSTEM.ASSEMBLY.PART`).

**Move into ▸** on a part's menu moves it into a HW assembly or subsystem
on the same sheet (one used once, that may hold it); **Move out to SHEET**
on a container's own sheet moves it back up. One undo step each. A move
deletes the moving parts' wires (followed through the container's edge
ports to the real far ends) and edge ports nothing uses any more, then
wires each pair again for where the parts are now: direct on one sheet,
through an edge port across the edge. An outside end already wired to an
edge port reuses it (a bus, a clock or a reset stays one port), so the
order of the moves does not matter; a new edge port is named
`<part>_<port>` (rename it after). Requirement allocations go with the
part. **Shift+click** parts to select several (Shift+click again takes one out);
the menu of a selected part then moves them all. `ha op move_into
sheet=S parts=A,B into=C` and `ha op move_out sheet=C parts=A` do the same. Not yet: a part a scenario step is
allocated to, or a clock group path goes through (refused, with the
reason).

- **Add a port ▸ family ▸ interface** opens the **New port** window: the
  name (a suggestion is filled in), the interface's **settings** (its
  undirected attributes, e.g. a discrete's `active` and `differential`;
  blank keeps the default), **Exclude from the HDL**, and a description.
  **Add port** (or Enter) adds it all as one step (`new_port`).
- **Properties…** on a port opens the same window, to change them later
  (`set_port_properties`).
- **Exclude from the HDL** (`@ExcludeFromHdl` on the port): the port is
  drawn (dashed) and documented, but the generated HDL leaves it out of the
  entity: for pins the device dedicates to a hard block, such as a Zynq
  processor's DDR and boot flash. A block bound to it inside (a STARTUPE3,
  say) meets an internal signal instead.
- **New interface…** (at the bottom of the families) defines one: the
  family (a library family, one of the design's, or a new one), the two
  sides' names (the other side is suggested: Out/In, Tx/Rx,
  Controller/Target), a description, the signals (name, direction from the
  driving side, width) and optional settings (name, type, default). It goes
  in the design's own package, `<Top>Interfaces` in
  `<top>_interfaces.json`, created the first time; the standard library
  copy is never changed. Its families are listed after the library's, under
  "This design".

## Clocks, resets and SYSREF: global nets

A port typed `ClockIn`/`ClockOut`, `ResetIn`/`ResetOut` or
`SysrefIn`/`SysrefOut` is global: it is drawn as a tag in its net's colour
(◂ name: fed by that net; ▸ name: drives it), never as a wire. In the model a
net is still plain SysML: a sheet port bound to the block ports it feeds
(`bind sys_clock = ethernet.clk;`), or a block's clock output connected to
them. FpgaOne's `clk` and the Wi-Fi router's `sys_clock`, `jesd_refclk`,
`sys_reset_f` show up as nets with no change to the model.

- **Add clock/reset ports:** right-click a sheet edge, **Add a port ▸
  ClocksAndResets ▸** ClockIn, ClockOut, ResetIn, ... (a block's: + Port
  usage on the Port usages tab of its window) They are
  typed with the model's ClockIn/ResetIn... (or `~ClockIn` where only
  ClockIn exists, as in FpgaLib).
- **Put ports on a net: the Clocks & resets mode** (top bar; decided with
  the user 2026-12-02, replacing the side panel's list). Its banner:

      Assign sinks of [■ PS.sys_clk_100mhz · 100 MHz ▾]  3 on it
        Unassigned on this sheet: 6 clock · 8 reset (+ 13 inside subsystems)
                                            [Clock tree] [Reset tree] [✕]

  Pick a source (grouped Clocks, Resets, SYSREF), or right-click a source
  port ▸ **Assign sinks**: the sheet dims, the net's ports stay lit, and
  every port that can join it glows in the net's colour. Click one to put
  it on the net, again to take it off; Esc stops assigning (the mode stays
  open, also from sheet to sheet, and the net follows: inside a subsystem
  it is the net of the subsystem's own port on it, back up the net that
  port is on); ✕ or the top bar button closes the mode.
  A click on a clock port outside the mode still offers its nets in a menu.
  A net takes ports of its own kind; a port of another kind (a clock port
  on the SYSREF net) is offered a type change to fit.
- **Subsystems follow their only clock** (the user, 2026-12-02): when a
  subsystem's clock input joins a net and it is the subsystem's only clock
  input, every clock port inside it on no net yet goes on it too, and on
  down through subsystems inside with one clock input (`core.ops
  into_subsystem`; one undo step; the hint says how many followed where).
  Resets and SYSREF the same. With two or more inputs nothing inside
  changes: open its sheet and assign them there. What is already assigned
  inside stays.
- **Frequency:** right-click its source port ▸ Frequency…; it is the source
  port's `frequency_hz`.
- **SYSREF and resets are paired with a clock** (`clock_port`, as spike8's
  ResetIn already had): a SYSREF is a signal sampled by its device clock, a
  synchronous reset is synchronous to one. A new SYSREF input on a block with
  one clock is paired with it; a reset is never paired by default (whether it
  is synchronous is a design decision). Otherwise choose its clock in the
  **Synchronous to** column of the Port usages tab of the block's window (or
  click the port); on a sheet's own edge port, right-click it, "Sampled
  by…" (e.g. jesd_sysref with jesd_refclk). The pair is drawn as a bracket on the
  block's edge and written `port sysref : SysrefIn { attribute :>> clock_port
  = "ref_clk"; }`.
- **Reset style** (synchronous or asynchronous) is said by each leaf's reset
  input, the logic that uses the reset: its Port usages row has a list,
  (not set) / synchronous / asynchronous, and a ⚠ until it says one. The
  leaves a reset feeds may differ. A pin, a subsystem's reset input and a
  reset output take none: their Reset style cell shows what their leaves
  say (synchronous, asynchronous, mixed or not set yet), read only.
- **Checks:** clock/reset ports on no net; a SYSREF (or a leaf's synchronous
  reset input) with no sampling clock; a pairing that names a missing or non-clock port;
  a SYSREF net sampled by clocks from different nets (JESD204B subclass 1
  needs one device-clock source); an asynchronous reset feeding synchronous
  reset inputs (needs a synchroniser); a synchronous reset feeding inputs on
  another clock. A reset net is labelled by its source: `@sys_clock` or
  `async`. Pairing a reset makes it synchronous (`synchronous = true`);
  "no clock (asynchronous)" makes it asynchronous; sources that feed nothing;
  a net with two sources; and, for a wire between two blocks that each run on
  one clock, a clock-domain crossing when the clocks differ.

## Clock tree and reset tree

**Clock tree** (in the Clocks & resets banner) draws the open sheet's clocks as HA 1's Chain
diagram did: input clocks on the left; generators (any block with a clock
output, e.g. a PLL fed by sys_clock) ranked by depth in the middle; the blocks
they drive on the right, all consumers in the last column. One colour per
clock source; hover a line for its net and frequency. Toggle: SYSREF
(dotted).

**A subsystem opens in place** (the user, 2026-12-02, in place of "flatten
hierarchy"): click a subsystem (▶ before its name) and it becomes a frame
holding its own clock tree: the line coming in carries on from the frame's
edge to the parts inside, in the same colour, the edge port's name above
it and its frequency under (the user, 2026-12-03: no box); a clock made
inside leaves the same way on the frame's right. Subsystems inside open the same way, as deep as you go.
Click the frame's title (▼) to close it, and those inside it. What is open is
kept per sheet while HA 2 runs.

**Reset tree** is the same view for resets alone (dashed lines): the reset
inputs, the blocks that synchronise or generate resets (e.g. CLK_RST_CTRL),
the blocks they reset, and resets that leave the sheet. Unlike the clock tree,
every block stays at its depth, so all the blocks one synchroniser resets
share a column.

Both are read-only: clocks and resets are assigned on the sheets. A
generated clock: give the PLL block a clock output (+ Port usage on the
Port usages tab of its window, ClockOut), set its frequency (right-click ▸
Frequency…), then right-click ▸ Assign sinks and click the ports it drives.

## Resource estimates

The FPGA names its target device (`attribute device : XCZU9EG;`; devices are
in a device library such as `fpga_devices.json`). Only leaf blocks (Rtl,
VendorIp, HardMacro, RegisterFile) have estimates; a roll-up block (one with
parts, or a Subsystem, FPGA, ...) is the sum of its parts and is broken down,
never estimated.

- **Enter an estimate:** the Attributes tab of a leaf block's window
  (right-click, Open …): every device family the model has, grouped by
  vendor (a family's resources specialize an abstract vendor attribute def,
  e.g. `ZynqUltraScalePlusResources :> AMDResources :> FpgaResources`), ★
  on the target's family, with the target's capacity beside each count.
  Type a count and leave the field to save it; all zeros removes the
  family's estimate. A family with no estimate starts folded. On a roll-up
  block the tab shows the sum of its parts in each family, read only.
- **The resource banner** (under the toolbar) shows the target device and
  one bar per resource. A bar is green within the budget, amber once it
  eats into the margin, red past the device; a line marks where the margin
  starts. Margins are per resource, on the FPGA
  (`attribute resourceMargins : ZynqUltraScalePlusMargins { :>> bram36 = 20; }`;
  a resource it does not give keeps the family's default, 30% of the logic
  for Zynq UltraScale+). Choosing a target device (Start, Use, or
  `ha op set_device`) adds the attribute with the defaults if the FPGA has
  none; an FPGA without it keeps no margin. "⚠ 5 to break down" warns that
  the bars leave blocks out. Hover a bar for the numbers.
- **No device yet** (a new design may leave it empty): the banner says "No
  target device." and offers **Choose a device…**, the same view as
  Devices… below, on every device of the library's family, with no target
  marked and the first **Use** focused (Tab to the next, Enter to use it).
- **Devices…** (left of the device name) shows the design on every device
  of the family, smallest first, with the same bars and the FPGA's own
  margins: **Use**, the fit, the device, then its bars; the smallest device
  that fits is marked. **Use** makes a device the target (undo takes it
  back). A resource a device does not have is a grey bar, here and in the
  banner. `ha report devices` prints the same.
  Devices come from the device library (`fpga_devices.json`: every Zynq
  UltraScale+ MPSoC, from AMD DS891 v1.11.1); transceiver counts are each
  device's maximum, and a package may bond out fewer.
- **Hierarchy…** opens the utilization view: the whole hierarchy as a
  table, like Vivado's hierarchical utilization report, each row in its
  block's kind colour. ▼/▶ fold a level; "Show percent" switches to percent
  of the device; clicking a row opens its sheet (a leaf's: the sheet it is
  on). Esc closes it.
- Both follow every change. The numbers come from the core, the same as
  `ha report resources`.

## Memory map

A memory map starts at a **root**: the manager port of whatever addresses the
design (a processor, a PCIe bridge). A design may have several. A **crossbar**
divides its address space into one **window** (base and size) per manager
port. A window's base is an offset from the crossbar's own base, so a
crossbar inside a subsystem is placed by the window above it. The rest of the
model (`MemoryMappedManager`, `MemoryMapRoot`, `Crossbar`, `AddressWindow`)
is described in `core/addresses.py` and in decision 14 in `../HANDOFF.md`.

Setting up a map, click by click:

1. Give the root's port a root's port def: one that specializes the
   abstract port def `MemoryMapRoot` as well as its bus (`port def
   Axi4LiteManagerRoot :> Axi4LiteManager, MemoryMapRoot`; the library has
   it, and an IP such as a processor comes with it). Being a root is the
   port def's to say, not marked on the port (decision 14, changed
   2026-12-03). It still connects to the bus's other end.
2. Right-click the root's port on its part and choose **Memory map
   root…** (offered only on a root's port). Type the base address the
   manager sees the map at and, if you like, the map's name (it becomes
   the SystemRDL addrmap name; empty, the map is named after the part and
   port: `PS_FPD_CSR_1`), then **Save**. The values are on the part def's
   port, so every instance of the part def has them.
3. Click **Memory map** in the top bar. It is a mode, like Scenarios and
   Clocks & resets (opening it closes them), and it opens the memory map
   view under the sheet. Its banner:

       [Roots ▾] ● PS_FPD_CSR_1 @ 0xA000_0000   11 windows missing · 0 overlaps
                 · 0 blocks no map reaches                  [Map] [Define] [✕]

   **Roots ▾** lists every root under the parts it is on (type to narrow,
   ↑↓, Enter shows that map), with ⚠ for a root with no base or that goes
   nowhere, and at its foot the root port defs and the memory-mapped buses
   of the model. The counts are over every map; click one to go to its
   first case (a missing window opens its crossbar's windows; a block no
   map reaches opens its sheet). **Map** and **Define** open the view on
   that tab, and close it when pressed again; **✕** (or Memory map again)
   leaves the mode. On the **Define** tab, the tree runs from the root,
   through each crossbar, to each block. Each line carries its window's
   absolute address and size.
4. Click a line's label (or right-click a crossbar box and choose
   **Memory map windows…**) to open the crossbar's windows. There is one row
   per manager port: what it reaches, the base (an offset from the
   crossbar's base), the size, and the resulting absolute span. Type numbers
   as `0x1000`, `4096`, `4K` or `4 KiB`. Overlaps, a size of 0 and a window
   outside the crossbar's own are shown as you type, and **Save** waits
   until there are none. Clear both fields to remove a window.
5. Repeat for each crossbar. A line with no window yet is dashed and
   labelled "(no window: click to set)".

The **Map** tab shows the same map as it is read: every block in address
order, the blocks behind a crossbar indented under it, and the space between
them marked "(unused)". Click a block to go to it on its sheet. Right-click
a block for **Window (crossbar.port: base, size)…**, its crossbar's
windows with the cursor on its row; a crossbar also has **Memory map
windows…** (all of its own); the heading has **Memory map root…**. So the
windows can be set from the Map tab alone. Both tabs list
the problems (overlapping windows, a missing window, a window outside its
crossbar's, two maps with one name, a root with no base, ...) and warnings (a
base that is not a multiple of its size; a block with a subordinate port
that no map reaches, which is often a wire missing). These are the same as `ha report addresses` prints.
The picker in the view's bar chooses the root too.

**Crossbar** is a box beside a design part def's Kind in the Package
window, and on the Part def tab of its window (ticked when its part def specializes `Crossbar`; every instance; an IP's
is changed in IP mode). A crossbar's
right-click menu has **Memory map windows…** (the windows are on that part's
connections, so on its menu, not its part def's). FpgaLib's crossbar IP is already marked.

## Performed actions

What a part def does is a SysML `perform action`; a composed action def has
actions, each performed by a part of the sheet; an item an action gets or
gives travels "via a port" (HANDOFF decision 13). (The core and `ha op`
call the actions of a composed action def "steps": `add_step`, ...)

- **The scenarios banner** (the Scenarios mode's, from the top bar; not
  always on since 2026-12-02; opening a scenario's dock opens the mode;
  "Actions" until
  2026-12-01, renamed once a part def had actions of its own: a scenario is
  in SysML an action def the sheet performs) shows the open
  scenario: its group's number, its name, how far it is walked (○ not walked,
  ◐ walking, ● walked, ⚠ and a count for steps no part performs and items
  with no wire), and the same over all the sheet's actions ("9 of 37
  walked · ⚠ 4"). **Sequence** and **Steps** open the dock under the sheet
  on that view (pressed again, they close it); **Footprint** lights the
  action up on the sheet; **✕** closes the action.
- **Scenarios…** (on the banner) opens the window of the sheet's
  scenarios, filed in **groups** you make: 1.0 Status and control,
  1.1 External indicators, ... A group is a SysML package inside the file's
  package (schema 0.12); filing an action moves its action def there, the
  perform stays on the sheet's part def. The numbers come from the order.
  In a group its own actions come first, then its groups. All from the
  keyboard: ↑↓ select, ←→ fold, **Ctrl+Enter** (or double-click) opens an
  action (the window closes; the banner shows it, its Steps and footprint
  open), **Enter** makes a group (after the selected one, or first in the
  selected action's group), **Tab** / **Shift+Tab** move in and out a
  level (an action: into the first group below it, or out), **Alt+↑↓**
  move (a group among its neighbours; an action through the outline, into
  and out of groups), **F2** renames a group or opens an action's
  **Properties…** (its name, from which the core makes its action def's
  identifier: "Software arms motors" is `Software_arms_motors`; its group;
  its description, the Gherkin), **Delete** deletes (a group's contents
  move up a level; an action's def goes too unless something else uses
  it). Dragging works too, and right-click has **Move to group**.
  **+ Action** makes the sheet perform a new action, named in plain words,
  in the selected group; **+ Group** is Enter. An action whose def is in
  another file is listed but not filed ("another file"). Every change is
  one undo step.
- **The Steps view** (the dock's table, Steps on the banner) is the
  table that edits the action, like timing arcs. It docks under the sheet,
  which stays in sight (the Footprint, on by default, lights it). It has
  two kinds of row:
  - **an action**: **#** with ↑ ↓ to move it and ✕ to delete it; **Part
    usage** that performs it; **Action**: which of the part's perform
    actions it is (`forwardWrite_M2`; its action def follows, and a new
    row's step is named after it), or **Define actions of …**. **+ Action**
    follows the walk: after the last action's open exit, the part its wire
    leads to is filled in and the list offers only what that part does
    with the item that arrives (a write response, not a read response,
    though both come in by M2); picking one links it to the action before.
    Before the first action, any part and its actions to start with; after
    the walk, any part and any of its perform actions. Then the
    **Ingress** and **Egress ports** it uses (right-click one
    for No port, to remove its item from the action def, or to remove the
    port's items nothing uses); Status;
  - **a hop** (↳, between the actions): one item going from one action to
    the next over a wire, `1 ethernet.Interrupt ──▶ 2 Control.eth_int`, and
    the item it carries, chosen once for both ends (in SysML a succession
    flow over the connection between the two ports). The list offers the
    items either port already carries that way, or **New item…** (a name
    and an item def): both ports carry it from now on, and both action
    defs get an item of that name. An IP end's items are fixed: the list
    offers only those. Another item def on a saved hop replaces the item at
    both ends, after asking. A hop from or to the sheet's own port binds
    the action's own item. "nobody yet" and ⚠ mark an egress nothing takes
    and an ingress nothing feeds; ⚠ also marks a hop with no wire.
  - **Building it: walk the sheet.** With the dock open (Ctrl+Enter in
    the Scenarios window opens it, with the Footprint on), click the
    sheet's own port the request comes in by: its wire and the part it
    reaches light up, marked **▶ next**. Click that part: a menu of the
    action defs it performs that come in by that port, one entry per exit
    (`ReceiveFrame → Interrupt`; IP the same, with its own action defs).
    A part that performs one action def more than once (a crossbar
    forwarding to each manager) lists each perform usage by name
    (`forwardWriteToM1 → M1`): the step is allocated to that perform usage
    (`allocate enableImuReads.forward to xbar.forwardWriteToM1;`), not just
    to the part.
    Picking one adds the action, fed by what came before (one undo step);
    its exit's wire leads to the next part, ▶ moves there, and the sequence
    diagram grows. The walk is done when an exit leads back to a sheet port.
    A walk can also start at a part (the PS starts a register write):
    before the first action, click the part; its menu offers each of its
    actions (`Start: FpdCsr1RegisterWrite → FPD_CSR_1`). A step is named
    after the perform action picked (`forwardWrite_M2`).
    The walk makes no actions: a part that needs one gets it in its own
    Actions window first (**Define actions of …**, last in the menu; see
    below), and the walk offers it then.
    Where the walk is comes from the model (the last action's exit nothing
    takes yet), so it survives undo and a reload. A part the walk is not at,
    and any port of a part, click as before.
  - **+ Action** adds an action by hand: choose its part usage, then its
    action def (one that part performs; or **Define actions of …**), which makes the action,
    named after it (`ReadFrame`: `readFrame`). Right-click an action to
    move or delete it, or open the performer's sheet to break it down;
  - under the table, the action's own items (what it gets and gives as a
    whole, by the sheet's own ports), with ✕ on those nothing uses.
  Every edit is one undo step.
- **The sequence view**: a lifeline per part that performs an action (the
  sheet's own ports on the left), the steps down the page in each part's
  kind colour, and an arrow per item: solid where a wire carries it, red
  and dashed where none does, grey and dotted where a port is not said.
  Hover an arrow for the wires it travels on. **▶** on a lifeline expands
  a part whose steps are broken down: its parts' lifelines in a bracket,
  its steps as their sub-steps (1.1, 1.2), the items going on to the
  sub-step that takes them. **▼** folds it; **Expand all** / **Collapse
  all**. Esc closes it.
- **The part def window: Open TIMESTAMP…** (right-click a part; or Open…
  on a part def in the Package window) gathers a part def and, opened on a
  part, that part usage: **Part def** (name, description, kind, Crossbar,
  package), **Attributes** (its estimate in each device family), Items,
  Port defs, Port usages, Action defs, Perform actions, then **Part usage**
  (only on a part: its own name, Rename… for this part only, its own
  description). A part def's tabs are editable when it is in scope (the
  design's; an IP's in IP mode) and read only otherwise, saying where it
  is changed ("is an IP: change it in IP mode"); the part usage's is
  always editable. The tabs are ✓ or ⚠N, in the order they depend on each other (the user: "I need to see
  every step going left to right"). Items and Port defs show every
  definition this part def uses, the library's too (read only), each with
  where it belongs (Library, IP, Design), and the design's that nothing
  uses yet (a new one, assumed for this part).
  **Items** [item def]: each with its description (edited in place); **+
  Item def** makes one, **Rename…** renames one (everything typed by it
  follows: a misspelling fixed, a bid's quick name made right), ✕ deletes one (refused, saying what, while
  something is typed by it); ⚠ for one nothing carries yet. **Port defs**
  [port def]: everything about each port def in one group: its
  description, **Specialize…** (a new pair, `ReceiverUartTX :> UartTX`
  and its mirror `ReceiverUartRX`, with everything the general one has:
  its signals, settings and items show greyed "(from UartTX)", and it
  adds its own), **Rename…**, ✕ (both roles; refused while a port uses
  one, or a port def specializes it), and three tables edited in place, each change saved as one undo
  step: **Items** (direction, name, item def; **+ Item** picks a direction
  and an item def, named after it: `TimeStamp`: `timeStamp`; the family's
  greyed), **Signals** (direction in/out/inout, name, Logic or LogicVector
  and its width; **+ Signal** adds `signal`, selected to rename) and
  **Settings** (name, type, default, and the ports that set a value; **+
  Setting**). A port typed by the mirror role shows that role, from its
  side; everything is kept on the driving role. **+ Port def** is the New
  interface… window. ⚠ for a port def that carries no items. **Port
  usages** [port usage]: each port, in the part's order, and its port def
  (what it carries is on Port defs). **Rename…** renames it (its wires,
  flows and clock pairings follow); **Change…** picks its port def from a
  short list narrowed by typing (↑ ↓, Enter): this part's port defs
  first, then the design's, then the library's by family, then "(no port
  def)"; **+ Port usage** picks a port def the same way, then the New port
  window; ✕ deletes a port and its wires; ⚠ for a port with no port def. Deleting goes right to
  left: an item an action uses, then the port def's item, then the item
  def. The library's are read-only here. **Action defs** [action def] (2026-12-01: "an action def and a perform
  action tab"): what the part def can do, with no ports: the action defs
  it performs, and the design's that nothing performs or uses yet (a new
  one). Each a group: its header says where it is performed here, who
  else performs it, and whether it is broken down on a sheet (an action
  def has one breakdown wherever it is performed: give each level its
  own); Description, **Rename…**, ✕; its Items (direction, name, item def:
  **+ Item** picks a direction and an item def, named after it); **+
  Action def**. **+ Existing action def…** performs one the design has
  already (another part's, or one nothing performs; not a scenario) under
  a name of its own (a second crossbar's ForwardWrite). **Perform actions** [perform action usage]: each action
  def with this part's performs of it; **+ Perform action** (each item's
  only fitting port set with it); a row per item, its Port and the port's
  Item chosen from what carries its item def that way; ✕ on a perform or
  on the group. The core refuses a step that would put an action inside
  itself. "Define actions of …" in the walk opens Action defs. Clocks and
  resets are not offered: they are nets, not data.
- **What a port carries** comes from its interface: the library's
  interfaces declare the standard protocols' items (AXI4-Lite: `write`,
  `writeResponse`, `readRequest`, `readData`; SPI, I2C, UART, MDIO, RGMII,
  JESD204, AXI4-Stream, Discrete's `level`, ...), and the mirror role
  carries them with in and out swapped. A design's own interface gets its
  items with **Items of …** (right-click one of its ports): direction,
  name, item def (a new name makes it next to the interface).
- **Footprint** (the banner's button) shows the action on the sheet: the
  parts that perform its steps with their step numbers, the wires its items
  travel on thicker, the rest dimmed, and a red dashed line for each item
  with no wire. Pressed again, it hides it.
- All three follow every change; the data is the core's, as
  `ha report actions` prints it.

## The Package window: where every definition is

**Package** (top bar) opens a tree of every definition: Library (ships
with HA), Shared (a team's library: not set up yet), IP, Design; then
packages, kinds and definitions, a specialization under its general, a
port def's other role under its driving role (ClockIn under ClockOut, under
the family ClocksAndResets), an action def a part def owns under it. It opens on the first one with a ⚠:

- also in another package (a bare name two packages define);
- used by an IP, though it is the design's (other designs using the IP
  won't have it);
- used by nothing (a pair of port def roles counts as one);
- the to-dos of the old tabs (an interface that carries no items, ...).

Click a definition, or ↑↓ (←→ close and open a folder), to see it on the
right: who uses it, its ⚠, a part def's **Kind** and **Crossbar** (a
design's changed here, for every part usage; an IP's read only, changed in
IP mode), and **Move to…**, **Rename…**, **Items…** (an interface's) or
**Open…** (a design part def's: the window on the part def itself), and
**Delete**. **Problems only**,
**Unused only** and **Filter** narrow the tree.

**Delete** (the user, 2026-12-06) is on only when nothing uses the
definition; while something does, it is off and its tip says what. It is
not offered for the library's, an action def a part def owns (it goes with
its part def), the FPGA (the part def that specializes `FpgaPart`) or an
IP's part defs (used from outside the model). Deleting a part def
(`delete_part_def`) takes the action defs it owns, its performs and its
drawing in the layout file; what it performed may then be unused. HDL
files on disk are never touched. **Unused only** lists exactly what
Delete is on for, so unused part defs show there, though an unused part
def is not a ⚠ (one drawn but not placed yet is normal).

Moving is its own dialog, never a drag (the user: moving and selecting are
different tasks). **Move to…** lists only the packages it may go to: a
definition an IP uses only into that IP's packages (an IP never imports a
design, nor another IP; used by two IPs, nowhere until a shared library
exists); one that uses a design's definition not into an IP. A port def
moves with its other role. The library's, a part def (it stays with its
HDL and layout) and an owned action def do not move. Every reference that
means it follows, and each file that uses it imports its new package
(`move_def`). **Rename…** changes only the references that mean it, so
another package's definition of the same name is left alone; a reference
the new name makes ambiguous is qualified (`rename_def`; both in
`core/def_refs.py`).

## Checks

The footer lists, for the open sheet: edge ports not wired inside,
unconnected component ports, wires inside one column, wire ends that name
nothing, and how many ports have no interface yet. After each save the
server checks the whole model with `fpga_ir.py`'s loader (schema, names,
imports); its errors appear there too. A save that breaks the schema is
refused and says why.

## Port names and descriptions

A port has one name, which is also its VHDL name (the user, 2026-12-07):
right-click a port, then **Rename…**; its wires, flows and clock pairings
follow. HA 2 no longer gives a port a readable name beside it. A model that
already has one (SysML's name and short name: `"name": "Processing CSR",
"shortName": "processing"`, as the wifi router example has) still loads:
the short name is the identifier, connections refer to it, and the
generated VHDL heads the port's signals with the readable name.

**Description…** (on a port, a component, or an empty spot in a column for
the sheet) is SysML's `doc`: free text for readers outside FPGA design, shown
under the name in the VHDL and, later, in the documents. On a component it
describes the definition, so every instance shares it.

Hover shows both. Ctrl+Enter saves a description; an empty box removes it.

## Export for documentation

**Export** (top bar) saves the current sheet as SVG or PNG (twice the screen
resolution); the clock and reset tree windows have their own **SVG** / **PNG**
buttons. Exports are always in the light theme, without editing marks
(selection, armed or picked ports, resize grips), and are standalone files:
the styles are inside the SVG, so it renders the same in a browser, Inkscape,
Word or a documentation build.

## Saving

The server writes a model file only when its content changed, in canonical
form (keys in schema order, 2-space indent): opening and saving without an
edit leaves every file byte-identical (tested on FpgaOne and the Wi-Fi
router). Numbers keep their float form (`100000000.0` stays a Real).

A save is refused if the file (or its layout) changed on disk since the page
loaded it, e.g. another program or browser tab wrote it: the status shows
"changed on disk: reload" and the problems list names the file. Reload the
page to pick up the change; edits made since the last good save are lost.

## Not yet (see the task list in ../HANDOFF.md)

- a CSR bus as a global net;
- importing HA 1 drawings (`fpga-hierarchy (*.json)`);
- protocol (port def) and HW part editors;
- effort estimates; a new package (file) from the tool; a device from the tool.

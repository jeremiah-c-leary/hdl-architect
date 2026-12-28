# Quick start

From nothing to a first drawing in HA 2, the drawing editor. The full guide
is [ha2.md](ha2.md).

## 1. Install

You need Python 3.11 or newer and a browser.

    git clone https://github.com/jeremiah-c-leary/hdl-architect
    cd hdl-architect
    scripts/ha2

The first run creates `.venv` and installs everything, then opens HA 2 on
the Wi-Fi example. Press Ctrl+C to stop it.

## 2. Start a new design

Make a folder for the design and open HA 2 on it, from the hdl-architect
folder (the launcher reads `--path` from there):

    mkdir -p designs/my_design
    scripts/ha2 --path designs/my_design

HA 2 opens in your browser at http://127.0.0.1:8765. If a browser does not
open, open that address yourself. The folder has no model yet, so HA 2
shows **Start a new design**:

1. Type the **FPGA name**, such as `MyDesignFpga`. It becomes the top-level
   part def.
2. Pick the **Device**, or leave it at "set it later". The resource bar
   uses it.
3. Press **Create**.

Create writes these into the folder:

| File | What it is |
|---|---|
| `ha.toml` | The settings the `ha` commands read, every section ready: where the model is (`sysml/`) and its top; `[scaffold]` (the workspace `ws`, the project's name; the templates are HA's own unless you name your team's); `[requirements]` (the ReqIF export `requirements.reqif` and its ID and text attributes) |
| `sysml/my_design_fpga.json` | Your FPGA, empty, and the system it sits in (`MyDesignFpgaSystem`, a `SystemPart` holding the FPGA as part usage `FPGA`): the sheet above the FPGA's (first in the breadcrumb), where the board's other parts go |
| `ha/my_design_fpga.layout.json` | The drawings: so far the system sheet, with the FPGA in the middle column |
| `sysml/library/` | Your copy of the standard library: part kinds, interfaces (port defs), devices. After updating HA, `ha update-library` refreshes it (old copies kept as `.json.old`) |

HA 2 keeps every drawing in `ha/`, beside `sysml/`.

Then the FPGA's sheet opens. From a terminal, the same step is (with the
venv active: `source .venv/bin/activate`):

    ha new designs/my_design --top MyDesignFpga --device XCZU3EG --project my_design
    ha new --list-devices                  # the devices to choose from

`--project` names the project (ha.toml's `[scaffold] project`, which the
first `ha scaffold` uses); without it the project takes the folder's name.

## 3. A first drawing

Everything is a right-click or a click away. Each step names the
SysML element it makes.

1. **Add a port to the FPGA:** right-click the grey band on the left or
   right edge, then **Add a port ▸**, the interface's family (such as
   **SPI ▸**), then the interface (such as **Spi4WireController**). Each
   interface shows what it is for. The **New port** window asks for the
   name and the interface's settings; press **Add port**. This makes a
   port on the FPGA's part def, typed by a port def.
2. **Not in the list?** **Add a port ▸ New interface…** defines one: its
   family, the two sides (such as `DshotOut` and `DshotIn`), and its
   signals. It goes in your design's own `<top>_interfaces.json`. **No
   interface yet…** adds a port without one (drawn hollow); right-click
   it later, **Set interface ▸**.
3. **Add a block inside:** right-click a white column, then pick a kind,
   such as **Add Subsystem…**. This makes a part usage, with its own new
   part def.
4. **Wire them:** click the edge port (it turns orange), then click the
   block. The block gets a new port, bound to the edge port.
5. **Open the block:** double-click it. Its own sheet opens, with that
   port on its edge. ◀ goes back.

## 4. Where your work goes

- Every change saves within half a second; the status at the top right
  says when. Undo is Ctrl+Z.
- The model is the `.json` files in `sysml/`: SysML-shaped JSON, the
  design's source of truth. Box positions go in a `.layout.json` file in
  `ha/`, one for each model file, never in the model.
- From the design's folder, with the venv active, `ha check` checks the
  model files (ha.toml's paths, or `--path DIR`); `ha check --activity` lists the process's
  tasks and sub-processes (BPMN's activities) and what each still needs
  (`ha check --activity define-resets` for one, `--json` for agents;
  `--step` is the old, deprecated name, `ha check --explain reset_002` for one rule;
  every rule is in docs/rules.md); `ha check --phase architecture` checks
  one phase (Bid, Architecture, Preliminary design, Simulation, Build,
  Documentation; exit 1 until it is green) and `ha check --phases` prints
  every activity by every phase; and `ha report addresses`, `ha report resources` and
  `ha report actions` print the reports (they read `ha.toml`).
- `ha add-port --list` lists the interfaces (port defs) by family, as
  HA 2's **Add a port ▸** menu does; `ha add-part-def --list` lists the
  kinds and `ha add-part-usage --list` the part defs. `ha set-interface
  --list` and `ha set-kind --list` give the same lists.
- A block is made in two steps, as SysML has them: its `part def`, then
  a `part usage` of it on a sheet for each instance. Four identical ADC
  channels are one part def and four part usages:

      ha add-part-def AdcSpi --kind Rtl
      ha add-part-usage AdcBank.ADC0 --def AdcSpi
      ha add-part-usage AdcBank.ADC1 --def AdcSpi
- Data ports are wired: `ha connect --sheet SHEET A B`. Clocks, resets
  and SYSREF are nets instead: one source drives every port on the net,
  and `ha connect` refuses them. Join one with
  `ha op assign_net sheet=SHEET end=SINK source=SOURCE`; both ports must
  exist first (`ha op new_port def=DEF name=NAME type=ClockIn` makes one).
  `ha op connect_new`'s refusal names both commands.
- `ha op --list` lists every model operation; `ha op NAME --help` gives
  one operation's arguments, the shape of each (JSON where it takes a
  list or an object) and an example. A refused argument ends with that
  command, `(ha op NAME --help)`.
- The commands that change the model (`ha add-part-def`, `ha connect`,
  `ha op ...`) print one line for each element they changed, named as
  SysML names it, then the files they wrote:

      $ ha add-part-def TempMon --kind Rtl --automatic
      [ADDED]   part def TempMon :> Rtl
      [ADDED]   port TempMon.clk : ClockIn  (automatic: every new block starts with a clock and a reset)
                to change it: ha delete-port TempMon.clk
      ...
      $ ha add-part-usage MyDesignFpga.TEMP_MON --def TempMon
      [ADDED]   part MyDesignFpga.TEMP_MON : TempMon
      [OPEN]    TEMP_MON.clk, TEMP_MON.rst are not connected  (in MyDesignFpga)

  `[ADDED]`, `[CHANGED]` and `[REMOVED]` are changes; "automatic" marks a
  choice the tool made for you, with how to change it; `[OPEN]` is what the
  command left unconnected; `[NOTE]` is anything else worth knowing. Add
  `--json` for the same entries as JSON (for scripts and agents). A refused
  command changes nothing and says why.
- The commands guess nothing unless you add `--automatic`: without it, a
  new block has no `clk` or `rst` and a new port no clock, so you add and
  set each one yourself (`ha check --activity` names what is left). With it,
  they guess as HA 2 does: a new block is born with `clk` and `rst`, and a
  new port is synchronous to its block's only clock. HA 2 always guesses.

## 5. Next

In the full guide ([ha2.md](ha2.md)):

- [Doing things](ha2.md#doing-things): every edit, click by click.
- [Clocks, resets and SYSREF](ha2.md#clocks-resets-and-sysref-global-nets),
  and the [clock and reset trees](ha2.md#clock-tree-and-reset-tree).
- [Memory map](ha2.md#memory-map): roots, crossbars and their windows.
- [Performed actions](ha2.md#performed-actions): what the design does, step
  by step.
- [Resource estimates](ha2.md#resource-estimates) and
  [Checks](ha2.md#checks).

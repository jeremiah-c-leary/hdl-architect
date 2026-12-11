# HANDOFF

Current state, decisions, open questions and the task list. Read
`CLAUDE.md` for the standing rules. History: `docs/history/` (the SysML
spike, 2026-10 to 2026-11-24, and the Claude.ai strategy session of
2026-11-15 to 24, referred to below as **[S]** with its section number).

## Where we are (2026-12-04)

- **The drone trial** (2026-11-27 to 12-03, PRs for its work: "Drone trial
  start" to "Memory map mode, end of trial"): a new FPGA design built in HA
  2 from a made-up design package (`examples/drone_gnc/`), from an empty
  folder to a generated workspace, in ten steps. Built on the way: a new
  design from an empty folder; the actions window and the part def window
  (Items, Port defs, Port usages, Action defs, Perform actions; schema
  0.12); the package window; modes with a banner each (Scenarios, Clocks &
  resets, Memory map); memory map roots by port def. Numbers, phases and 96
  candidate fixes: `examples/drone_gnc/retrospective-4.md` (and 1 to 3);
  the user's view at its end.
- **IP** (2026-12-04, PRs "IP trial" and "IP mode"; decision 15): the user
  judged the method viable ("the IP method itself seems to be viable").
  `UserIp` kind, `ha new-ip`, `ha check-map`, the HDL map; HA 2's IP mode
  (Create, Load and Copy IP; the IP's drawing). Log:
  `examples/ip_trial/log.md`. Kactus2 and IP-XACT were tried and set aside
  (the log has why).
- Checks: `scripts/check` passes: 282 pytest, plus the HA 2 behaviour tests.

The state before the drone trial (2026-11-26):

- **Moved here from `~/projects/sysmlpy_spike`** (now frozen) on branch
  `ha2`. HA 1 is the tag `ha1`. Checked after the move: FpgaOne generates
  the same VHDL, compile script and SysML text as in the spike (only the
  generator name in the header line changed); GHDL analyzes it; Questa
  compiles it with 0 errors; HA 2 serves the Wi-Fi model; the scaffolder +
  FuseSoC run. `python -m pytest`: 5 passed.
- **Working:** HA 2 (sheets, components, ports, wires, kinds, flipping,
  global nets for clocks / resets / SYSREF with clock pairing, CDC and reset
  checks, AXI4-Stream / AXI4-Lite interfaces, clock and reset trees, SVG/PNG
  export, stale-save protection); generators for container VHDL and leaf
  skeletons, Questa compile script, SysML text; the scaffolder (Copier +
  generated container cores); the `ha` command with generator plugins.
- **Resource estimates** (2026-11-25/26, PRs #29-#32): a device library
  (every Zynq UltraScale+ MPSoC, from AMD DS891 v1.11.1, with GTH/GTY);
  the FPGA's target device and per-resource margins in the model; leaf
  estimates rolled up by the core (`core/resources.py`); `ha report
  resources` and `ha report devices`; in HA 2 the resource banner (a bar
  per resource), the hierarchy view (Vivado style), the device view (every
  device of the family, "Use" to retarget) and "Estimate…" on leaves.
- **Performed actions, core** (2026-11-26, PR #34): schema 0.8 (items on
  ports, part-def flows, `perform` with doc); `core/actions.py` walks each
  step of each action the FPGA performs (performed / decomposed / to break
  down / not performed / not allocated) and finds missing wires; `ha report
  actions`. HA 2 views not built yet (next task).
- **Code quality** (PRs #21-#28): the Clean Code rules in `CLAUDE.md`,
  enforced by ESLint on every HA 2 file not in `NOT_YET_CLEAN`; `main.js`,
  `model.js` and the new modules are clean. Since then: tidy first (below).
- Checks: `scripts/check` passes: 110 pytest, plus the HA 2 behaviour tests.
- **The Wi-Fi example is incomplete on purpose** (the user's design in
  progress): `hard_macro : HardMacro2` has no core yet, so `ha scaffold`
  reports it missing and FuseSoC will not resolve the top. Five subsystems
  have no parts yet, so they are "to break down" in the resource views; its
  estimates are illustrative. `ha report actions` finds four missing wires
  in `ReadTemperature` (see "Waiting on the user", 9).

## Decisions

From the spike (2026-11-22) and [S] section A, confirmed by the user:

1. **The model is SysML-shaped JSON** with a JSON Schema; HA 2 reads and
   writes it; every save and load is validated. [S A1] (Remaining: run the
   validation in CI.)
2. **The SysML spike is over.** SysML text is generated one way, for SysON
   and exchange. Conclusions: `docs/history/spike-conclusions.md`. [S A2]
3. **FuseSoC `.core` files are each block's manifest**; leaf cores
   hand-written with the IP, container cores generated; file facts move out
   of the model into cores (not done yet). [S A3; spike D1-D3]
4. **The scaffolder owns the folder structure** through team Copier
   templates; project settings are the template's answers. A separate
   workspace map is probably unnecessary (block cores are found by name).
5. **Documentation is generated as far as possible, following the DIDs**;
   first target MIL-STD-498 SDD (DI-IPSC-81435). No DITA. [S A4]
6. **No authoring tool for SystemRDL.** [S A5]
7. **Planning tools:** MS Project for effort reasoning, Jira for
   execution. [S A8]
8. **Personal open-source project on GitHub** (unaffiliated with the
   user's employer; no data-control concerns). This replaces [S A7]'s
   GitLab plan and [S B16]; [S B30 items 1-2] do not apply.
9. **HA 2 lives here**, one repo with core / editor / generators / flow as
   separate packages, generators as plugins; Copier templates in their own
   repos; a generator moves to its own repo when it has heavy dependencies,
   its own users, or a stable schema to target. (2026-11-25)
10. **Resource estimates** (2026-11-25/26): an estimate is an attribute per
    device family (`attribute zynqUltraScalePlusEstimate :
    ZynqUltraScalePlusResources { :>> lut = 250; }`); a block specializes
    per family only when its implementation differs (SysML variability,
    later). Only leaves (Rtl, VendorIp, HardMacro, RegisterFile) are
    estimated: a roll-up block (with parts, or Subsystem/FPGA kind) is the
    sum of its parts and is broken down, never estimated. A device is an
    attribute def (its capacity in its family's resources); the FPGA names
    its target (`attribute device : XCZU9EG;`). Margins are per resource
    (`FpgaResourceMargins`, family defaults, the FPGA's own values). No
    per-instance overrides yet; estimate sources and effort later.
    Shape and SysON check: `docs/history/schema-notes.md`, version 0.7.
11. **Tidy first** (2026-11-25): no more clean-up sweeps. Before a feature,
    tidy only the code it touches, in its own PR, with a plain-English
    walkthrough of what that code does (the sweep "turned into a slog": the
    user often could not tell what the code did).
12. **Working style** (2026-11-26 retrospective): for a feature, Claude
    proposes the whole design (model in SysML terms, core, an ASCII mockup
    of any UI, extras) and decides details itself; the user decides only
    real choices. UI is agreed as a mockup before it is built. A value is
    cited to a source only if it was read from it; otherwise it is marked
    unverified (the XCZU9EG was cited to DS891 from memory, 2026-11-25).
13. **Performed actions** (2026-11-26): what HA 1 called a feature is a
    SysML `perform action`. Revised 2026-11-29 (drone trial): **define
    first**. A part def's actions (perform usages, their items, the ports
    they use) are defined on the part def (HA 2's Actions… on a part)
    before a step uses them; a step on a part that does not perform its
    action def is refused, and the walk makes none. IP is a part def like
    any other. The standard protocols' item defs are in HA 2's interface
    library, declared on the interfaces (port defs), so IP and designs
    connect. (Until then: top-down, a step made its part perform the
    action; IP brought its own.) A step's inputs and outputs are items carried "via a
    port": the port declares the item (`out item frame : EthFrame;`) and
    the part def's flow names it (`flow from mac.frame to
    receiveFrame.frame;`); a bare port is not a valid flow end in SysML v2
    (SysON leaves it unresolved). No separate "arc" concept. Shape and
    SysON check: `docs/history/schema-notes.md`, version 0.8.
    The editor is a table, like timing arcs (2026-11-26): one row per
    action (part usage, action, action def), each with an ingress (a port
    of the part, and the item it carries in) and an egress (a port, and the
    item it carries out). Which action feeds which is not chosen: it is
    worked out from the wires (the latest earlier egress on a port wired to
    the ingress, with the same item def; the sheet's own port at the edges)
    and written as successions and bindings (`core/action_links.py`).
    The user found a missing interrupt by mapping ReadTemperature this way,
    before any RTL. "Step" is "action" in the UI (SysML's word).
14. **Address map** (2026-11-27, settles [S A6]): the architect owns the
    crossbars' memory maps, the designers own the leaf `.rdl` files. A
    crossbar is its own part usage with its own part def; right-click it
    in HA 2 to set each window (base and size) on its manager ports. HA 2
    generates one `addrmap` per crossbar placing what it reaches, the
    top-level `.rdl` and the crossbar config, so systemrdl-compiler works
    out every register's absolute address (checked with 1.33.0 on a
    scratch copy: nested `addrmap`s at offsets give absolute addresses, as
    Regassist's maps do). HA 2 shows the whole memory map. A scaffolded
    block with no `.rdl` gets a test register file (ID and scratchpad,
    [S B21]) so addressing can be simulated and the designer starts from a
    file that works. Later, maybe: a Regassist plugin for teams that must
    use it. A memory map has a root, and a design may have several (user,
    2026-11-27): e.g. the processor's bus and a PCIe bridge, each with its
    own top `addrmap` and its own tree in HA 2's view. A block's `.rdl`
    is found through its FuseSoC `.core` file, not a naming convention
    (user, 2026-11-27: less fragile), so showing registers in the memory
    map view, and checking a `.rdl` fits its window, wait on per-block
    cores. Changed 2026-12-03 (the user, drone trial step 9): a root is
    said by its port def, not marked on the port. A root's port def
    specializes the abstract port def `MemoryMapRoot` as well as its bus
    (`port def AxiLiteRoot :> AxiLite, MemoryMapRoot`), so an IP such as
    a processor comes with its roots; the port gives the values (`port
    csr : AxiLiteRoot { :>> map_name = "ps"; :>> base = ...; }`), the
    name defaulting to its part and port (`ps_csr`). One form only: the
    old `attribute root : MemoryMapRoot` is gone and FpgaOne was migrated.
    Built 2026-12-08 (the user): `ha scaffold` writes the memory maps as
    SystemRDL (`flow/register_maps.py`). A container's `gen/` is split into
    `gen/rtl/<entity>.vhd` and `gen/regs/`; `gen/regs/` holds, every run,
    one `addrmap` per crossbar on its sheet (`<container>__<part>`, placing
    what each window reaches at its offset) and one top per address space,
    `<space>_root.rdl`. A part's root ports share one space, named after the
    part (the PS's FPD_CSR_1 and FPD_CSR_2: `ps_root.rdl`); a `map_name`
    of the user's own names a space of its own. A window that reaches a
    leaf places the leaf's own `addrmap <entity>_regs` (a convention: the
    starter `.rdl` uses it, and the scaffolder checks the leaf's file
    defines it), found through the leaf's core. A leaf without one is left
    out, with a warning; nothing is written in its folder (a leaf's folder
    is the designer's once made). New blocks with a bus port get the
    starter: Rtl blocks (#89), IPs (`ha scaffold-ip`, with a new core) and
    a ComponentSubsystem's parts (once, in its folder). Not yet: HA 2's
    memory map view and `ha report addresses` still show one map per root
    port; a crossbar inside a ComponentSubsystem gets no `.rdl`.

15. **IP** (2026-12-04, the IP trial; `examples/ip_trial/log.md`): an IP
    is a part def in a package of its own, in a folder of its own, with its
    core and its HDL; every edit to it saves there. IP folders are listed in
    ha.toml (`[ip] paths`; they join the model's paths), and the folders
    under them group the IP. Two kinds: **Rtl** (new HDL: HA writes the
    entity skeleton, the names are the model's) and **UserIp** (the HDL
    exists). Changed 2026-12-09 (the user): a UserIp is a wrapped IP, like
    a vendor IP ("the user is the vendor"), and the HDL map, `ha check-map`
    and the direct instantiation are retired. One layout for every wrapped
    IP (VendorIp, HardMacro, UserIp), from the `vendor-ip` template:
    `gen/rtl/<e>_ent.vhd` (the entity, every run), `rtl/<e>_rtl.vhd` (the
    wrapper's architecture, once, then the designer's: it instantiates the
    IP and does the renames, inversions and open outputs the map did),
    `vendor/` (the IP itself: the vendor tool's output or the user IP's
    HDL, untouched), `regs/<e>.rdl` (when it has a bus port: written once
    as an example, listed in the core, for the designer to replace with
    the IP's existing registers from its documentation, `addrmap
    <e>_regs`; placed in the memory map's `.rdl` files like any block's,
    never turned into VHDL by `ha regs`) and the core (once). `ha new-ip` writes it. The IP trial's SPI master was
    moved over. Top down: ports are defined in HA first,
    then mapped; a new port def is made if needed; nobody writes IP-XACT
    or a map by hand (an agent can fill the map). An IP's action defs are
    its own (local to its part def). An IP brings its own port defs (in its
    folder) or uses the library's; one that uses the design's own cannot
    leave the design. In HA 2: IP mode (Create IP, Load IP, Copy IP, the
    IP's drawing); `ha new-ip` makes an IP of a part def drawn in a design.
    `ha scaffold-ip` (2026-12-06, the user) writes an IP-mode IP's files in
    its own folder: the entity (from the model, every run), the architecture
    and the core (once, then the designer's); HA 2 stays an editor and does
    not run it. A design's `ha scaffold` depends on the IP's core and never
    writes in an IP's folder. The drone design compiles with them (GHDL).
    Vendor IP (2026-12-06, the user): `part def HardMacro :> VendorIp` (a
    hard macro is a vendor IP in hard silicon). Either gets a wrapper from
    the `vendor-ip` template, the same three files: in the workspace's
    `vendor_ip/` when drawn in the design, in its IP folder when drawn in IP
    mode. The designer generates the IP in the vendor tool, adds its output
    to the core and instantiates it in the architecture.
    ComponentSubsystem (2026-12-06, the user: "a component that was broken
    down"): `part def ComponentSubsystem :> Subsystem`. Drawn like any
    subsystem, but `ha scaffold` writes one folder, `components/<entity>/`,
    with one core and one VHDL library (both generated every run). Its own
    entity and structural architecture are regenerated every run; for each
    of its parts (a design leaf used nowhere else), `<part>_ent.vhd` every
    run and `<part>_rtl.vhd` once, then the designer's. IPs, vendor IPs,
    subsystems and shared part defs keep their own cores. A part def used in
    a ComponentSubsystem and elsewhere too is a design issue: HA 2's Package
    window flags it ("it should be a component of its own"). Folders left
    from before are reported, never moved or deleted.
16. **Registers** (2026-12-05, the user; closes the 11-13 question):
    registers live either **inside the block they control** (the block's
    own `.rdl`; the model shows only its bus port) or in **a part usage of
    kind RegisterFile, anywhere** in the hierarchy. A RegisterFile's ports
    are design signals, one per signal, named in design terms and wired
    like any other ports; they are added as the design reveals them (at bid
    time a placeholder port is enough). Its HDL is owned like Rtl: a
    skeleton written once, then the designer's; how the designer makes the
    registers inside it (PeakRDL or otherwise) and joins them to its ports
    is theirs. So: no field-to-signal map in HA, no generated wrapper
    (option E dropped). Which blocks have registers is derived, never
    stated (2026-12-07, the user: "derive it from the bus port"): a leaf
    with a subordinate port on a memory-mapped bus, not a crossbar
    (`core.addresses.has_registers`, the one place generators ask). `ha
    scaffold` gives a new Rtl block with one a starter `regs/<entity>.rdl`
    (an ID and a scratchpad) in its core, and notes an existing one whose
    core lists no `.rdl`. Looked at and not taken: a flag the architect
    sets (it says the bus port's fact twice, and drifts). If a memory or
    bridge behind a window needs saying, an opt-out kind like `Crossbar`. What the kind adds over Rtl: HA knows the part has
    registers (a memory map window, the scaffolder's test `.rdl`, its
    `.rdl` found through its core, decision 14). Evidence (scratch check,
    PeakRDL 1.5.0, peakrdl-regblock-vhdl 1.3.1.1, GHDL): PeakRDL's fields
    are two records (`hwif_in`, `hwif_out`); `open` on one record field is
    illegal VHDL, whole-record signals with per-field assignments work;
    `--hwif-report` lists every field path and width. Looked at and not
    taken: an HDL map with record paths, a PeakRDL kind with record ports,
    flattening, matching names (brittle: a renamed field silently loses its
    port), nested ports (kept for bundles that cross the hierarchy, if a
    design needs them). Revisited 2026-12-06 (the user, on the friction of
    joining fields to ports by hand, and on keeping registers as JSON or
    TOML instead of SystemRDL); confirmed, for these reasons:
    - **The register file conforms to the design, never the other way.**
      A part's ports are the architecture: what the block exchanges with
      the rest of the system, known at bid time, before anyone knows the
      registers. How registers are laid out (fields, packing, offsets) is
      an implementation detail. If the register file shaped the ports,
      repacking a register would change the drawing, and the model would
      depend on a tool's output, which the one-way dependency rule forbids
      (generators read the model; the model never reads them). This is the
      rule already used for vendor IP: the tool's interface goes behind a
      wrapper, and the design's ports stay the design's.
    - **Two owners meet at a register file.** The architect owns which
      signals there are (the ports, in the model); the designer owns how
      the registers hold them (the `.rdl`). The mapping between the two
      belongs to whoever owns the side that changes most, the
      implementation: when the designer repacks registers, the mapping
      changes in the same edit, by the same person. So it lives in the
      RegisterFile's HDL, the designer's file.
    - **The mapping is explicit code, not inferred.** One assignment per
      port (`enable <= hwif_out.ctrl.enable.value;`): the compiler checks
      every join, and a renamed field fails to compile instead of silently
      disconnecting. Nothing is matched by name, so nothing is brittle.
    - **HA needs to provide nothing more.** How a team makes registers
      (PeakRDL, another generator, a CSV flow, by hand) is the team's
      choice behind the ports; HA only needs to know the part has
      registers. The scaffolder's test `.rdl` (ID and scratchpad, decision
      14) is all HA writes, so addressing can be simulated from day one.
    - **SystemRDL stays the register format** (decision 6). Writing
      registers as JSON or TOML would not remove the mapping (it has to be
      said somewhere), and documentation tables need no new format:
      systemrdl-compiler elaborates a `.rdl` into a tree that a generator
      queries like the model's JSON. Register generators are a rite of
      passage (GitHub has many, each with its own format); SystemRDL is the
      standard they converge on, and PeakRDL can stay one choice among
      others. PeakRDL's VHDL output has no flat field ports (checked
      2026-12-06 with the pinned versions: `--cpuif` has `-flat` variants,
      the field side is always the `hwif_in`/`hwif_out` records).
17. **Names scoped by package** (2026-12-05, the user: "I would want to be
    able to select between them without have to uniquify the names across
    libraries"): a definition's name is unique only in its namespace (a
    package; a part def for the action defs it owns, schema 0.13), so a
    vendor library, a user library and the project may each have a `uart`,
    and two crossbar versions may each own a `ForwardRead`. A design picks
    one by its qualified name (`user_lib::uart`). A bare name two packages
    define is an error naming them, never a guess: SysON silently takes the
    first import (checked; `docs/history/schema-notes.md`, version 0.13).
    Two part defs that would be one VHDL entity in one library clash.
    Reader: `core/names.py`.
18. **Item defs specialize; a port carries their specializations**
    (2026-12-05, the user: "I would like to add SpiWrite and SpiRead"):
    `item def SpiWrite :> SpiTransfer` (schema 0.14). An item travels as a
    port's (or a step's) item of its own item def or of one it
    specializes, so an SPI IP's action gives out a `SpiWrite` by the
    library's `Spi4WireController`, whose `transfer` is a `SpiTransfer`:
    no port def of its own (a port def that adds items is its own bus and
    would not mate with the library's other role). Where a definition
    belongs: the most specific package every user of it can import (HA's
    library for generic ones such as `SpiWrite`/`SpiRead`; the IP's package;
    a shared library, not built; the design's). Checked in SysON
    (`docs/history/schema-notes.md`, version 0.14).
    Changed 2026-12-07 (the user: "I would like to indicate what type of SPI
    transaction is going on"): the library's `SPI` port def has `out item
    write : SpiWrite` and `out item read : SpiRead` in place of `transfer`
    (`readData` stays), so a flow says which: `spiWrite` to `spi.write`.
    `SpiTransfer` stays as their general item def. The same for I2C
    (2026-12-07, the user): `item def I2cWrite :> I2cTransfer`, `I2cRead
    :> I2cTransfer`, and the `I2C` port def's `write` and `read`.

19. **Block folders: `gen/` is derived output, committed** (2026-12-08,
    the user). Every block folder the scaffolders make (a container, a
    ComponentSubsystem, an Rtl or RegisterFile leaf, a scaffolded IP)
    follows one rule: `gen/` holds only what a tool writes from the model or
    from the designer's own files, rewritten every run; everything else is
    the designer's once made. Nobody edits `gen/`.
    - `gen/rtl/`: every entity HA knows about (`<entity>_ent.vhd`, from the
      model's ports), a container's or ComponentSubsystem's structural
      architecture, and PeakRDL's VHDL from the block's `regs/*.rdl`.
    - `gen/regs/`: the crossbars' and address spaces' `.rdl` (decision 14).
    - Outside `gen/`, written once then the designer's: the core (a
      container's and a ComponentSubsystem's are generated), `rtl/<x>_rtl.vhd`
      architectures and any other HDL, `regs/<entity>.rdl`. A leaf's
      architecture instantiates PeakRDL's block straight from `gen/rtl/`:
      PeakRDL's port names stay inside it, never on a SysML port.
    - Register VHDL: a command (wrapping `peakrdl regblock-vhdl`) writes it
      into each block's `gen/rtl/`; run by hand or by a flow step (a FuseSoC
      generator, CI; none exists for PeakRDL yet). Built: `ha regs`
      (`flow/register_vhdl.py`), PeakRDL pinned in the `regs` extra. The
      user, 2026-12-08: the designer maps PeakRDL's bus interface, in
      `regs/<entity>.args` (PeakRDL's own `-f` options file: its TOML
      config cannot choose the interface), written once with the starter
      `.rdl`, `--cpuif axi4-lite-flat` for an `Axi4LiteSubordinate`. Every
      reset port says its polarity (the user, 2026-12-08: `active`, low or
      high); `ha regs` takes the reset style from the block's reset port
      and warns, never guesses, when it does not say. Left to the
      designer, by intent: configuring the
      crossbar IP to match the windows, and connecting PeakRDL's `hwif`
      in the architecture (a mapping was tried: it only moved effort and
      tied SystemRDL into HA). Whether a block's registers fit its window
      is SystemRDL's check, not HA's: HA knows nothing of the registers.
      Goal: once scaffolded, PeakRDL builds the documents (HTML memory map,
      C headers, ...) from the address spaces' `<space>_root.rdl`.
    - `gen/` is committed with the rest of the code: under configuration
      control and in the SBOM, a record of everything that built the
      binary, and still rebuildable. So: generated output stays
      byte-identical for the same inputs; the SBOM lists the pinned tool
      versions that wrote `gen/` (HA, PeakRDL, VSG); a CI gate regenerates
      `gen/` and fails if it differs from what is committed (command line,
      non-zero exit, JUnit XML). Not built.
    - Status (branch crossbar-rdl, 2026-12-08): built. Containers and
      ComponentSubsystems have `gen/rtl/` and `gen/regs/` (a
      ComponentSubsystem's scaffolder-written files in `rtl/` from before
      move, when their first line still says so). New leaves, IPs and
      vendor wrappers have the entity in `gen/rtl/` and the architecture in
      `rtl/` (a new leaf's with its outputs tied off, as the old skeleton);
      their cores list PeakRDL's files (`reg_utils.vhd`,
      `<entity>_regs_pkg.vhd`, `<entity>_regs.vhd`), so `ha regs` runs
      before a build. Blocks made before keep their layout until they move
      over, planned separately (the late-changes candidate). Not built: the
      CI gate, the SBOM entries, entities and architectures for a
      designer's own sub-blocks (a candidate).
    - An IP comes built (the user, 2026-12-10): a design uses an IP and
      never changes it. `ha regs` makes register VHDL for the design's own
      blocks only and skips every IP (model file under `[ip] paths`);
      `ha regs-ip [DEF ...]` builds an IP's, in its own `gen/rtl/`, as
      `ha scaffold-ip` scaffolds it. A design's `ha scaffold` and `ha regs`
      warn (non-zero exit) when an IP's core lists register VHDL that is
      not there: "the IP is not built".

20. **Block folders: the model in `sysml/`, the drawings in `ha/`**
    (2026-12-10, the user). One more folder per owner, for a design and an
    IP alike: a design's block can become an IP later (reused by another
    FPGA) by moving its folder to the IP folder as it is, and one layout
    keeps the code simple.

        <block>/
            README.md, <block>.core
            sysml/   the model files (<block>.json, <block>_interfaces.json;
                     a design's library/ too)
            ha/      HA 2's drawings (<stem>.layout.json): never model facts
            gen/rtl/, gen/regs/, rtl/, regs/, vendor/   (decisions 19, 15)

    The rule is in `core/files.py` (`block_folder`, `layout_file`,
    `model_file_in`): a model file's block is the folder holding its
    `sysml/`; its drawing is `ha/` + its path under `sysml/`. A model file
    not under a `sysml/` folder is in the layout of before (its block is
    its own folder, its drawing beside it), so old folders keep working
    until they move. New designs (`ha new`, HA 2's Start box), new IPs
    (Create IP, Copy IP, `ha new-ip`) use the new layout; `ha new` writes
    `paths = ["sysml"]`. Moved on branch wrapped-ip: the IP trial's SPI
    master. Not moved: the drone and wifi examples (the user's uncommitted
    edits there), fpga_one (legacy, @HdlSource paths), `ws/ip` (the user's).

21. **Every port says the clock it is synchronous to** (2026-12-10, the
    user; groundwork for clock domain crossing). A port def cannot know its
    clock, so the part def says it on each port usage: one of its own clock
    ports, in or out (`@SynchronousTo { clock = "clk"; }`), or
    `@Asynchronous` (an FPGA pin, a discrete from another board, an
    interface clocked from outside such as an SPI target's sclk; an SPI
    controller makes sclk from its input clock, so its port is synchronous
    to that clock). Clock ports need nothing; a reset or SYSREF keeps its
    `clock_port`. Both metadata defs are in the library's PartMetadata
    (`core/synchronous_ops.py`, operation `set_synchronous_to`).
    - A clock domain is not stored: it is found once the part is connected,
      by following its clock port to the source (as the clock tree does). A
      crossing is a connection whose ends resolve to different domains, or
      where one is asynchronous. Related clocks (one PLL) are a later
      question for the CDC check.
    - HA 2's [Port usages] tab: the "Sampled by" column became "Synchronous
      to", with a choice for every port; a port with none chosen is a ⚠
      problem. A port added to a part def with exactly one clock port is
      synchronous to it at once (a new part is born with a clock and a
      reset); renaming a clock port updates its ports, deleting it leaves
      them unassigned, and a port retyped as a clock, reset or SYSREF loses
      the metadata. Existing ports are assigned by hand (the user: no bulk
      tool for now; a candidate).
    - A clock process in a new leaf (the user, 2026-12-10): the first
      architecture of an Rtl or RegisterFile leaf (`ha scaffold`) or an Rtl
      IP (`ha scaffold-ip`) gets one clocked process per clock input,
      shaped by its reset: the reset paired with the clock gives the
      synchronous form, else an unpaired reset the asynchronous form, else
      none. `active` gives the level (unset: high, said in a comment). The
      process drives nothing; the outputs keep their tie-offs. Wrapped IPs
      get none.
    - Clock arcs (the user, 2026-12-10, for the CDC window's clock
      groups): every clock output of a leaf part def in the FPGA says the
      clock input it is derived from, `@DerivedFrom { clock = "refclk"; }`
      (a PLL), or that a clock starts there, `@ClockSource` (an oscillator,
      a processing system's own clocks). The architect must decide, in
      [Port usages]' Derived from column of the ClockOut group (its own
      column: being derived from is not being synchronous to); until then
      a ⚠, counted on the tab. Sheets' clock
      outputs (the wire is the arc) and board parts' (HwPart) need none.
      Renaming the input updates its arcs; deleting it leaves them
      undecided, not sources.
    - The CDC window (the user, 2026-12-10): [CDC] in the top bar, for
      the whole FPGA. Its header: clocks, those not in a group, groups,
      those without a justification, clock arcs set. Its [Clock groups]
      tab lists every clock (an FPGA clock pin, each leaf part's clock
      output at any depth), its frequency, where it traces to (Derived
      from inside a part, the wire between parts, to a pin or a Source
      clock) and its group. A clock group is an `attribute` of the FPGA's
      part def typed by the library's `ClockGroup`: its doc the
      justification, `clocks` its clocks' paths ("PS.sys_clk_100mhz";
      `core/clock_group_ops.py`; SysON check in
      `docs/history/schema-notes.md`). ⚠: a clock in no group, a group
      without a justification, a group whose clocks have different roots
      ("no common source"), a trace that stops (arc not set, input not
      wired, a loop). Renaming a part or port renames its paths; deleting
      it takes them out. [Crossings] comes next.
    - An FPGA pin's clock (the user, 2026-12-11): a clock made inside the
      FPGA never reaches its boundary, so on the FPGA's own [Port usages]
      Synchronous to also offers every clock made inside it, by path:
      `@SynchronousTo { clock = "PS.sys_clk_100mhz"; }`. Renames of the
      parts and port on the path follow; deleting one leaves the pin
      unassigned. For [Crossings]: an output pin is checked against the
      clock of what drives it, an input pin launches from its clock. A
      port excluded from the HDL (a PS's DDR pins) needs no clock: no FPGA
      logic launches or captures on it; its cell says "(not in HDL)".
    - [Crossings] (the user, 2026-12-11), the CDC window's second tab: HA
      finds every crossing (the wires of every sheet joined end to end, a
      leaf's port or an FPGA pin to another; the driving end launches)
      whose ends are in different clock groups, or either asynchronous
      (async to async too), or a clock not known yet. Each row opens a
      drawing: the FPGA, the subsystems on the way and the parts as boxes
      in boxes, data in red, each clock unbroken from where it is made to
      the part's clock port. HA shows what it sees as a mitigation (the
      capture part is a ClockDomainCrossing part; its port is
      asynchronous) as a claim only. The architect's review is an
      `attribute : CdcReview` on the FPGA's part def (launch, capture,
      status : CdcStatus; doc the justification); no review: to review.
      Show [To review / Needs a fix / Accepted / All] and a text filter.
      Not yet: `ha report cdc`, the Questa CDC Tcl, a header count of
      FPGA pins without a clock (candidate).
    - A part says how it copes (the user, 2026-12-11): an asynchronous
      port's `@Asynchronous` may carry `mitigation : CdcMitigation`
      (synchronizer, handshake, fifo, other; `oversampled` dropped: a UART
      pin is synchronized before it is oversampled) and `reason`. It is a
      claim, never a status: the architect always says a crossing is valid
      (the user, 2026-12-11), so a crossing into that port stays To review
      and the reason is offered as its justification (saved with the first
      status the architect chooses). Set only next to "(asynchronous)" on
      the part def's [Port usages]: a crossing shows it read only, with a
      link there (the user: a crossing does not change the part). Choosing
      "(asynchronous)" again keeps it.
    - CDC parts (the user, 2026-12-11): no CDC library and no method names
      (the Accellera CDC 0.5 draft names none); the user writes each
      synchronizer. A part def that specializes ClockDomainCrossing is the
      claim, its description the method; its ports' clocks say the form: an
      asynchronous input synchronized (RST_SYNC) is a crossing on the wire
      into it; ports on two clocks (a FIFO) give a crossing inside each part
      usage, one per pair of clocks with a wired input on the first and a
      wired output on the second ("uart.clk -> uart.clk_b", listed
      "(inside)"). Its drawing: the clocks' sources, the parts feeding its
      inputs, the part (a dashed arrow inside, inputs to outputs) and the
      parts reading its outputs, the clocks in lanes below the parts; clock
      ports at the bottom of every box. A crossing into a CDC part's
      asynchronous data port (a 2DFF) also draws what it synchronizes to:
      its clock, its outputs and their readers (not a reset synchronizer:
      the reset tree shows that). Both forms start To review. A CDC part
      says how it copes once, in its description (the user, 2026-12-11):
      ticking Clock domain crossing removes its ports' mitigations (a
      note names each), its [Port usages] has no mitigation fields, and
      set_port_mitigation refuses it; port mitigations are for parts whose
      job is not CDC (the PS). A leaf part whose
      ports use clocks in different clock groups but is not a
      ClockDomainCrossing part is a ⚠ line above the list, with a link to
      its [Part def] tab. Candidate: check a synchronizer resets to the
      de-asserted level of what it synchronizes (ActiveLevel).
    - One reset per clock, and `active` is an `ActiveLevel` (the user,
      2026-12-10): `enum def ActiveLevel { enum high; enum low; }` in the
      library types `active` on ResetOut and BitOut (schema 0.15,
      `docs/history/schema-notes.md`); a port says `:>> active =
      ActiveLevel::low;`. A string written before ("High") still reads,
      whatever its case; HA 2's [Properties…] shows a list and writes the
      literal. On [Port usages], a second reset paired with the same clock
      is a ⚠ on both.
    - [Port usages] grouped by port def (the user, 2026-12-10, like
      [Perform actions]): each group has a column per setting of its port
      def, edited in its cell (lists, checkboxes, number boxes; blank is the
      default), then Synchronous to (not for clocks). `clock_port` is not a
      column. Candidates: hide the reset's `synchronous` (pairing writes
      it), and Description and "In HDL" columns in place of [Properties…].
    - Clock domain crossing parts (the user, 2026-12-10): a part def that
      crosses clock domains on purpose (a synchronizer, an async FIFO, a
      handshake) says so with a role, like Crossbar: `part def RSTSYNC :>
      Rtl, ClockDomainCrossing` (abstract, in PartKinds). Which ports cross
      is what their clocks already say. HA 2: a checkbox on the [Part def]
      tab and in the Package window, with the ports listed by clock; a
      "CDC" badge on every part usage of it. The CDC check shows it as a
      claim; the architect still reviews every crossing (see CDC parts).
    - Born with a clock (the user, 2026-12-10): a new Subsystem,
      ComponentSubsystem, Rtl, RegisterFile, VendorIp, UserIp or HardMacro
      part def (Add part on a sheet, Create IP) starts with `clk : ClockIn`
      and `rst : ResetIn` paired with it, so its other ports have a clock to
      take. Board-level kinds and the FPGA top are not: their clocks come
      from the board. Containers are top-down: a subsystem's own choice is
      its decision and is never replaced by a leaf's (a derive-from-the-leaf
      rule was tried and rejected).

## Waiting on the user

1. **Address map ownership** [S A6]: decided 2026-11-27 (decision 14).
2. **B21's ID register value**: setting it in each leaf `.rdl` from the
   database would make the leaf refer to the system. Proposed instead: set
   it where the generated top level places the leaf.
3. **The sequence file** [S B19] as a new hand-written design input.
4. **The model-package layer rule** broken by moving blocks up a level.
5. **Register field <-> signal mapping**: decided 2026-12-05 (decision 16).
6. **Multiple architectures per entity**; explicit `entity lib.name(arch)`.
7. **Verification framework**: Questa Starter runs directed UVM only.
   UVMF (free download, licence unconfirmed) likely needs `randomize()`
   and covergroups. Options: directed UVM, OSVVM, UVVM, cocotb + pyuvm.
8. From [S E], still open: the pilot design; the Word and PowerPoint
   templates; which DIDs a CDRL would list; requirements tool; software
   coding standard; operating modes in the model or a hand-written diagram;
   the scenario tag for a feature's representative scenario.
9. **Wi-Fi `ReadTemperature`**: decided (2026-11-26): `Control`, as the
   user's seven rows (receiveFrame, readFrame, rxFrameReq, requestTemp,
   returnTemp, forwardTemp, transmitFrame; an interrupt from `ethernet` to
   `Control`). The user enters them in the HA 2 actions table once it is
   built (`tests/test_action_links.py` has the same rows, on a scratch copy).

10. **IP, open** (2026-12-04; decision 15):
    - **Names are global**: decided 2026-12-05, decision 17 (names scoped
      by package; action defs a part def owns).
    - **A shared library of port defs** that IP depends on (candidate 94),
      and **IP across designs**: the list of IP locations (git and svn),
      FuseSoC, who pins an IP's version.
    - **Proposing a wrapper's port map from the IP's entity** (names,
      directions, widths): the user found writing the HDL map by hand "a
      pain and error prone" (a swapped pair compiles silently); the same
      holds for the wrapper's architecture. (`ha check-map` is retired.)
    - **SPI signal names**: the library's Spi4WireController names its
      signals from the target's view (sdi, sdo); `mosi` / `miso` would read
      the same from both ends (the user names pins from the device's view).
    - **The IP window's Description and Settings tabs** (mocked up): what
      Description holds besides `doc`, and whether every part def window
      gets both.

## Corrections to the Claude.ai session (it could not see the repo)

- [S B3] asks for a `description` field: use SysML's `doc` (already in the
  schema and HA 2).
- [S B5] generates block diagrams with Graphviz/D2/PlantUML: that loses the
  planar layout. Render HA 2's own drawing headlessly instead (the SVG
  export proved the approach). PlantUML/Mermaid stay right for sequence and
  state diagrams.
- [S B28] hook blocking direct model-JSON edits: only once the operations
  API exists (it would block HA 2 and scripted changes today).
- [S B10]'s operation layer means moving HA 2's editing operations from
  browser JavaScript into a Python core that the server, a CLI and an MCP
  server share. Agreed direction; a real rewrite of HA 2's middle, best
  done before HA 2 grows much more.
- [S B30 item 4] schema versioning: every file already has
  `schemaVersion`; migration scripts are what is missing.
- [S E] "What language is HA 2?": Python stdlib server, plain JavaScript +
  SVG, no build step.

## Open proposals (not decided; details in [S])

Interfaces on connections (2026-11-25, user: "may want to change it later"):
SysML `interface def Axi4Lite { end manager : Axi4LiteManager; end
subordinate : Axi4LiteSubordinate; }` and typed connections (`interface :
Axi4Lite connect a to b`). HA 2 would label each wire once ("Axi4Lite") and
port labels would show only the readable name (they truncate now); the
protocol library gets a real "Axi4Lite"; a typed connection checks manager
to subordinate. Needs: schema, loader, HA 2, SysON check. Interim option:
show only the name on wired ports.

Documents and reviews: modular docs with Sphinx + MyST [B1]; scaffolded vs
generated doc pages [B2]; SDD section-by-section plan, coverage gates,
document control, interface change report [B3]; SVD [B4]; DIDs applicable
to FPGAs [B23]; states-and-modes diagrams [B24]; features as SDD 4.2 [B25];
deck recipes with python-pptx [B26]; Pandoc to Word for delivery (discussed
2026-11-22).

Registers and software: register docs [B7]; SystemC / running software
early [B8]; address map, crossbar windows and leaf `.rdl` template [B13];
register view in HA 2, no editing [B14]; sequence chain to UVM / Tcl / C
[B19]; CSR hello-world test passing with skeletons [B21].

Verification: UVMF from the model with a protocol-to-agent registry [B17];
Gherkin to tests [B18]; mutation testing [B33]; coverage from scenarios
[B34].

Flow and tools: database API shared by HA 2, CLI and MCP [B10]; MCP for
other tools [B11]; CI as one `flow ci --stage` entry point [B15]; stacv
per-instance timing templates [B9]; other FPGA steps HA 2 could assist
(CDC constraints, pin planning, protocol checkers, device tree, results
back on the hierarchy, build ID, debug planning) [B20]; friction reducers
(dev container + doctor, impact analysis, change notification, one waiver
format, one-command release, wave files, MR descriptions, context packs,
metrics, worked example) [B27]; capability matrix [B31]; open-source VHDL
IP and when to write your own [B32]; WBS skeleton from the model [B22].

Process: agents evaluating the process as it is built [B28]; agent and
human design guidelines in `docs/design-guidelines.md` [B29, B29b]; gaps:
VHDL importer, schema migrations, maintainability, adoption, licences
[B30]; notes and whiteboards [B12]; process map work instructions [B6].

## Tasks

The roadmap as a table, every capability against the data it needs:
`docs/roadmap.md`. Recommended order: phase 0, then phase 2, phase 1 items
as friction shows.
[S] task numbers in brackets.

**Phase 0: consolidate**
- [x] Commit the move, push, merge to `main`; every change since is a PR.
- [x] CI on GitHub Actions: `scripts/check` on every PR and on main, Python
      3.11 and 3.14 (2026-11-25) [D2-3]. Also Black, Prettier, flake8, ESLint.
- [ ] Move `@HdlSource` / `@IpConfig` / `@Provenance` into cores.
- [x] An Edalize Questa target [D10]: the top core's `questa` target
      (2026-12-06, the user: Questa is the tool used at work). Edalize's
      flow API has no Questa tool (0.6.8), so it uses the tool API
      (`default_tool: modelsim`). Needs `MODEL_TECH` (Questa's `bin`) and
      the licence variables set. The drone compiles and elaborates (0 errors).
- [ ] VHDL generator: `FpgaPart` as a container (the scaffolder already does).
- [ ] Leaf drift check: a designer's entity vs the model's ports.
- [ ] Schema migrations alongside `schemaVersion` [D19].
- [ ] Design guidelines doc, baseline agent task, gate mutations [D0, D0b].

**Phase 1: HA 2 for architecture**
- [ ] Move to parent / into a subsystem (one command instead of ~10 edits).
- [x] Operations API in Python shared by HA 2 and the CLI [D4]: every
      model change in `core/ops.py` (`operations()`), HA 2 via `POST /api/op`,
      `ha op` (2026-11-25). Next: an MCP server on the same table.
- [ ] Address map (decision 14) [D5]:
  - [x] Schema 0.10 (port defs specialize `MemoryMappedManager`; windows on
        connections; roots on ports), `core/addresses.py` and `ha report
        addresses` (memory maps from each root, overlap / outside / missing
        window problems, alignment warnings); FpgaOne has a root and windows.
  - [x] HA 2: Memory map root… on a manager port, Memory map windows… and
        the Crossbar switch on a part (`core/address_ops.py`: set_root,
        set_windows, set_crossbar); the memory map view, docked under the
        sheet, with a Map tab (address order) and a Define tab (the tree,
        windows edited on its lines) (`docs/ha2.md`, "Memory map").
  - [ ] Generated crossbar and top-level `.rdl`, and the crossbar config.
  - [ ] The scaffolder's test register file (ID and scratchpad) for empty blocks.
- [ ] Clock domain crossings (`docs/roadmap.md`, "Clock domain crossings";
      drone retrospective-3 items 88, 90, 92, 93): synchronous clock groups
      (how to model them in SysML is open), clock domains banded on the
      sheet with crossings marked, connections across groups refused in the
      core, one stack per domain in the clock tree.
- [ ] Files view (scaffold status per block); protocol editor; new package.
- [ ] Headless diagram export command for document builds.

**Phase 2: the user's process**
- [x] Performed actions: model (schema 0.8), core walk, `ha report
      actions` (PR #34, decision 13); the 12 operations that edit them
      (`core/action_ops.py`).
- [x] HA 2, read-only: the Performs section, the sequence view (expandable
      lifelines) and the footprint (`docs/ha2.md`).
- [x] The actions table in the core: `set_action_end` (a row's ingress or
      egress) and `link_actions` (`core/action_links.py`, decision 13).
- [x] The Actions tab in HA 2 (the table), [+ Perform action…] and Delete
      in the Performs section, "step" renamed "action" in what HA 2 shows.
- [x] The Actions tab docks under the sheet; the table is built by
      clicking source ports: each click a hop (`set_hop`,
      `core/action_hops.py`) whose item is chosen once for both ends.
- [x] The walk (decided 2026-11-27): + Perform action opens the dock with
      the footprint on; click the sheet port the request comes in by, then
      each part it reaches, picking the action def that comes in by that
      port and its exit (`walk_step`, `core/action_walk.py`); New action…
      at a part makes an action def with untyped items (schema 0.9, SysON
      check in `docs/history/schema-notes.md`).
- [ ] **The user:** play with the walk for a while before more changes
      (decided 2026-11-27); the seven ReadTemperature rows were walked in
      under a minute.
- [ ] Updating actions: change a performed action once built (re-route a
      step, change its action def or exit, insert or remove a step), found
      by using the walk. Known so far: an action fed from two paths; the
      hint over the sheet; the sequence view's step indicators; choosing
      item defs for untyped items.
- [ ] A user guide (`docs/user-guide/`), click by click, one chapter per
      feature, starting with the walk.

**IP (decision 15)**
- [x] `UserIp`, `ha new-ip`, `ha check-map [--fill]`, the HDL map; the
      container instantiates a UserIp's entity directly (IP trial).
- [x] HA 2's IP mode: Create IP, Load IP, Copy IP, the IP's drawing,
      port Properties… in the IP window.
- [ ] Description and Settings tabs (Crossbar, kind; more as needed).
- [ ] Resources tab in the IP window.
- [x] Scaffold for IP: `ha scaffold-ip` (core, entity, architecture in the
      IP's folder); `ha scaffold` treats anything under `[ip] paths` as IP.
- [ ] Candidate, not to build yet: HA 2 running `ha scaffold-ip` ([Scaffold]
      in IP mode); the user, 2026-12-06: keep HA an editor/viewer.
- [x] Revisit `UserIp` (2026-12-09, the user): the architecture is the
      wrapper; the HDL map is retired. One layout for every wrapped IP.
- [ ] The action checks treat only VendorIp/UserIp/HardMacro as IP, not an
      Rtl IP under `[ip] paths`.
- [x] A design using IP-mode IPs, generated and compiled end to end (drone,
      2026-12-06). PS now gets a wrapper (HardMacro :> VendorIp); REGFILE
      (RegisterFile, PeakRDL) still needs a core.
- [x] ComponentSubsystem: one folder, core and library for a subsystem
      that is one component (the user, 2026-12-06). Not yet: a container
      inside one (it keeps its own folder), adding hand-written files to
      its core.
- [ ] The open questions in "Waiting on the user", 10.

**Names (decision 17)**
- [ ] The SysML text generator quotes (or HA refuses) names that are SysML
      keywords (`first`, `all`, ...): SysON silently drops what follows
      (found 2026-12-05, `docs/history/schema-notes.md`, version 0.13).

**Estimates (E)**
- [x] Resources: model, roll-up, margins, device library, reports, HA 2
      banner, hierarchy view, device view, leaf entry (PRs #29-#32).
- [ ] Effort, rolled up like resources [S B22].
- [ ] Packages: bonded transceivers and I/O per package (DS891 Tables 2, 4).
- [ ] What the comparison cannot see: CG/EG/EV processor-system differences.
- [ ] Device view hierarchy (family, series) once there are more devices.
- [ ] Estimate sources (where a number came from), as HA 1 had.

**Phase 3: breadth**
- [ ] Registers: leaf `.rdl` template with ID + scratchpad, generated top
      `.rdl` and crossbar config, CSR hello-world test [D5].
- [ ] Verification slice with the chosen framework [D6-7].
- [ ] SDD vertical slice: Pandoc + Word template [D8]; `doc` coverage gate [D9].
- [ ] CDC: a synchronizer at each crossing; CDC constraints (XDC; which
      tool owns internal clock constraints is undecided); later, a
      structural CDC check on the RTL (tool to be chosen) [D11].
- [ ] Protocol checkers, interrupt map, device tree [D11].
- [ ] stacv templates [D13]; dev container + doctor [D14]; impact analysis
      [D15]; waivers and `release` [D17]; WBS [D12]; capability matrix
      [D23a]; VHDL importer [D20]; CycloneDX SBOM from cores.

**Phase 4: pilot**
- [ ] A small real design (candidate: an agent-written UART through the
      full flow) [D22, D23d].

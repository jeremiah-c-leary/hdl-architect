# SysML-shaped JSON (spike10, started 2026-11-22)

> Historical note, copied from `sysmlpy_spike` at the move (2026-11-25). Paths
> refer to that repository; the maintained code is in `src/hdl_architect/`.

The model's data in JSON, following SysML v2: one JSON object is one SysML
element, and relationship objects (memberships, typings, specializations) are
folded into fields. Rule: **no concept that SysML does not have.** A need that
SysML can't express becomes a SysML `metadata def`, not a new JSON field.

Why not the OMG standard JSON (`SysML.json` in the Systems Modeling API)? It
is an interchange format: `part def Uart :> Subsystem { doc ... }` is 4
objects and 7 KB there (measured from SysON's REST API), mostly derived
fields and UUID links. Not readable, not diffable, and writing it correctly
needs the language's semantics.

| File | Role |
|---|---|
| `../../layered/schema/sysml-json.schema.json` | The schema (JSON Schema 2020-12), version 0.4 (moved there at the switch, 2026-11-22) |
| `../model-json/*.json` | Model data (hand-written for now; later written by the view tool) |
| `../../layered/gen_sysml.py` | Generator: JSON -> SysML text (validates first); was `spike10/tools/json_to_sysml.py` |
| `../tools/compare_defs.py` | Migration check (done): definitions in two sets of .sysml files, via sysmlpy |
| `../tools/sysml_to_json_once.py` | One-off migration of our existing .sysml files (a subset reader, not a parser) |

## Version 0.1: packages, attribute defs, port defs

| JSON | SysML |
|---|---|
| `package {name, doc, imports}` | `package Name { doc /* */ private import X::*; }` |
| `attributeDefs[] {name, doc, attributes}` | `attribute def Name { ... }` |
| `portDefs[] {name, doc, attributes}` | `port def Name { ... }` |
| `attributes[] {name, type}` | `attribute name : Type;` (a parameter) |
| `... direction: in/out/inout` | `in attribute name : Type;` (a directed feature: a signal) |
| `... default: v` | `attribute name : Type default v;` |
| `... redefines: {width: 4}` | `attribute name : LogicVector { attribute :>> width = 4; }` |
| `{expr: "lanes"}` | an expression (`lanes`), as opposed to a string literal |
| `portDefs[] {name, doc, conjugateOf: X}` | SysML conjugation, written out: X's features with in/out swapped |

`conjugateOf` keeps both roles of an interface in one place (as HA's
protocols do) while the text keeps the convention of explicit role pairs
(no `~`).

Names must be legal VHDL identifiers too (`^[A-Za-z](_?[A-Za-z0-9])*$`).

## Check (2026-11-22)

`model-json/port_defs.json` was written from
`spike8/part-library/lib/port_defs.sysml`. Generating SysML from it and
comparing with the original: 27 definitions, 0 differences (direction, type,
default and redefinitions of every attribute). The output is byte-identical
across runs. A changed direction in a base port def shows up in its
conjugate; invalid input (a name with a space, both `attributes` and
`conjugateOf`, an unknown `conjugateOf`) is rejected with exit 1.

## Version 0.2: part defs and metadata defs (2026-11-22)

| JSON | SysML |
|---|---|
| `package.comments[]`, `partDef.comments[]` | `comment /* */` (a model element; `//` notes have no JSON form) |
| `metadataDefs[] {name, doc, attributes}` | `metadata def Name { attribute ...; }` |
| `partDefs[] {name, doc, isAbstract, specializes}` | `abstract part def Name :> A, B { ... }` |
| `metadata[] {type, values}` | `@Datasheet { manufacturer = "..."; ... }` |
| `parts[] {name, type, multiplicity, doc, redefines}` | `part name : Type[n] { doc; attribute :>> k = v; }` |
| `ports[] {name, type, doc, redefines}` | `port name : PortDef { doc; attribute :>> lanes = 8; }` |
| `bindings[] {ends: [a, b]}` | `bind a = b;` |
| `connections[] {ends: [a, b]}` | `connect a to b;` |
| `performs[] {name, type}` | `perform action name : ActionDef;` |
| `allocations[] {from, to}` | `allocate from to to;` |

Converted with `sysml_to_json_once.py`: PartKinds, PartMetadata, the four HW
parts (AD9172, AD9208, HMC7044, TMP117), WifiPacketRouterSubsystems and
WifiPacketRouterFpgaSys. `//` comments were dropped by the converter; the ones
that matter (OPEN items, "not modelled", the HMC7044 channel pairing) were
added back by hand as `comments`; section headers were not.

Check: the original files against the generated ones (with the behaviour and
interfaces files, not yet converted, on both sides): 47 definitions, 0
differences. `gen_views.py` gives byte-identical PlantUML from the generated
SysML. Generation is deterministic. A removed bind, a changed port value and a
changed metadata value are each reported.

## Version 0.3: items and actions (2026-11-22)

| JSON | SysML |
|---|---|
| `itemDefs[] {name, doc, attributes}` | `item def Name { ... }` |
| `portDefs[].items[] {name, direction, type, doc}` | `out item cmd : Command;` in a port def (what it carries) |
| `conjugateOf` | now swaps items as well as attributes |
| `actionDefs[] {name, doc, comments}` | `action def Name { ... }` |
| `... parameters[]` (items) | `in item cmdFrame : EthFrame;` |
| `... actions[] {name, type, doc, parameters}` | `action step { in item ...; }` or `action step : Def;` |
| `... bindings[] {ends}` | `bind receiveFrame.ethFrame = cmdFrame;` |
| `... flows[] {from, to, succession}` | `succession flow from a.x to b.y;` (`flow` without succession) |

Converted: WifiPacketRouterBehavior and WifiPacketRouterInterfaces. The
converter turns a port def that mirrors an earlier one into `conjugateOf`
(CommandTarget, TempReadTarget). The `//` notes on the interfaces became
their port defs' docs.

The whole spike10 model is now JSON (11 files). Check: the original .sysml
files against the SysML generated from JSON alone: 53 definitions, 0
differences; `gen_views.py` run on the generated SysML only gives
byte-identical PlantUML; generation is deterministic. A dropped flow, a flow
that lost `succession`, a flipped step parameter and a changed item type
(which also shows in the conjugate) are each reported.

## SysON check (2026-11-22)

The 11 generated files were inserted into a new SysON v2026.11 project,
`spike10-json` (one root package `GeneratedFromJson`), through SysON's
`insertTextualSysMLv2` mutation: all accepted. Read back with AQL and the REST
API:

- Counts match the JSON: 15 part defs, 28 port defs (SysON adds a conjugate
  for each: 56), 5 item defs, 1 action def, 1 metadata def, 73 ports, 6 parts,
  15 binds, 2 connects, 5 allocations, 4 succession flows, 1 perform, 4
  metadata usages, 126 docs, 6 comments, 11 specializations; attributes 128 =
  128, by name.
- Everything resolved: no untyped port, part or item; no unresolved
  specialization, redefinition, import (22), metadata def or perform; all 52
  connector ends present, the 24 chained ones (`readTemperature.receiveFrame`)
  fully resolved.
- Values survived: e.g. `sys_clock` frequency 100000000.0 and duty cycle 0.5;
  the AD9172's @Datasheet values.

So the generated text is SysML that a second, independent implementation
accepts and resolves in full.

## Version 0.4: what layered/ uses (2026-11-22)

| JSON | SysML |
|---|---|
| `ports[].conjugated: true` | `port csr : ~AxiLite;` |
| `parts[] {isAbstract, multiplicity: "0..*", subsets: [children]}` | `abstract part children : FpgaComponent[0..*];`, `part regs : SerialCsr :> children;` |
| `partDefs[].attributes[]` | `attribute baud : Integer default 115200;` (generics, parameters) |
| `partDefs[].redefines` | `attribute :>> lut = 500;` (values for inherited attributes; may be an expression) |
| `partDefs[].constraints[] {name, assert, expr}` | `assert constraint lutMargin { ... }` |
| `attributes[].multiplicity` | `attribute files : String[1..*];` |
| a list value `["a", "b"]` | `("a", "b")` |

Converted: `layered/` FpgaLib, the five IPs, the serial subsystem and
FpgaOne (8 JSON files next to their .sysml, so `@HdlSource` paths stay
relative to the same directory).

Check: a copy of `layered/` with every .sysml replaced by the one generated
from its JSON, run through the unchanged pipeline (`fpga_ir.py` with
sysmlpy, `gen_vhdl.py`, `gen_questa_compile.py`): `serial_subsystem.vhd`,
`fpga_one.vhd` and `compile.do` are byte-identical to the originals' output;
the IR (`ir.json`) is identical apart from the directory name; the warnings
are the same.

## JSON front end in layered/fpga_ir.py (2026-11-22)

`load_ir(paths, top, source="json")`, or `--source json` on `fpga_ir.py`,
`gen_vhdl.py` and `gen_questa_compile.py` (default: `sysml`). No parser: the
files are validated against this schema, names are resolved through each
package's imports, and the same elaboration rules build the IR. FpgaOne from
JSON: the IR equals the sysmlpy IR except `source_file`; `compile.do` is
byte-identical; the VHDL differs only in its header line ("generated ... from
fpga_one.json"); Questa compiles it with 0 errors.

## Version 0.7: devices and resource estimates (2026-11-25)

Attribute defs may now be abstract, specialize other attribute defs and give
values (`redefines`), and values may nest: `{"capacity": {"lut": 274080}}` is
`attribute :>> capacity { attribute :>> lut = 274080; }`. The shape, in
`examples/wifi_router/fpga_devices.json`:

| JSON | SysML |
|---|---|
| `attributeDefs[] {name: ZynqUltraScalePlusResources, specializes: [FpgaResources], attributes: [lut, ...]}` | a device family's resources: what blocks estimate |
| `attributeDefs[] {name: XCZU9EG, specializes: [ZynqUltraScalePlusDevice], redefines: {capacity: {lut: 274080, ...}}}` | a device and its capacity |
| part def `attributes[] {name: device, type: XCZU9EG}` | the FPGA's target device |
| part def `attributes[] {name: zynqUltraScalePlusEstimate, type: ZynqUltraScalePlusResources, redefines: {lut: 120}}` | a block's estimate |

Only attributes of a scalar type (Integer, Natural, Positive, Real, Boolean,
String) become VHDL generics; a device or an estimate is model data only.

SysON check: the 12 files generated from the Wi-Fi example were inserted into
a new SysON v2026.11 project (`resource-estimates-check-2`): all accepted, no
messages (a first try warned that `FpgaDevices` used `Integer` without
importing `ScalarValues`: fixed in the JSON). Read back with AQL: all 30
redefinitions of the new attributes resolve to the right element (29 to the
same-named attribute of `ZynqUltraScalePlusResources`, `capacity` to
`ZynqUltraScalePlusDevice`'s); `device` is typed by `FpgaDevices::XCZU9EG`,
the 9 estimates by `ZynqUltraScalePlusResources`; XCZU9EG specializes
`ZynqUltraScalePlusDevice`; `lut = 274080` sits under `XCZU9EG.capacity`.

Rule (decided 2026-11-25): only leaves (Rtl, VendorIp, HardMacro,
RegisterFile) carry estimates. A roll-up block (one with parts, or of a
roll-up kind: Subsystem, FpgaPart, ...) is the sum of its parts and may not
have an estimate: a subsystem is broken down, never estimated. An estimate on
one is an error in `ha report resources`; a roll-up block without parts is
listed "to break down". The Wi-Fi subsystems' estimates (in the SysON check
above) were removed accordingly.

## Version 0.8: performed actions through ports (2026-11-26)

What HA 1 called features and feature arcs, in SysML terms (decided with the
user: top-down composition; IP brings its own performed actions; SysML's
`perform action`, not "feature", which means any attribute, port or part in
SysML):

| JSON | SysML |
|---|---|
| part def `performs[] {name, type}` | `perform action readSensor : ReadSensor;` (existed) |
| port usage `items[] {name, direction, type}` | `port temp_read : Axi4LiteSubordinate { in item request : TemperatureRequest; }`: what the port carries |
| part def `flows[] {from, to}` | `flow from temp_read.request to readSensor.request;`: which port an action's item enters or leaves by |
| part def `allocations[]` | `allocate readTemperature.readSensor to temp_if;` (existed): who performs a step |

A step is performed by the part it is allocated to, whose def must perform
the step's action def; a flow between steps on two parts needs a wire
between their ports; an item of the action itself needs a wire from the
sheet's port. A step on a roll-up block whose action def has no steps is "to
break down"; with steps on the block's own parts it is "decomposed"
(`core/actions.py`, `ha report actions`).

SysON check: the first form, `flow from temp_read to readSensor.request`
(a port as a flow end), loaded without messages but SysON left the port end
unresolved: in SysML v2 a flow end is `feature.item`, the item being a
feature of the end's feature. Hence `items` on ports. With them, the 12 files
generated from the Wi-Fi example load with no messages, and all 24 ends of
the 12 part-def flows resolve to the right element (12 to a port of the
flow's own part def, its item an item of that port; 12 to a perform of that
part def, its item an item of the perform's action def); the 6 performs are
typed by their action defs (project `performed-actions-check-2`).

## Version 0.9: items with no item def yet (2026-11-27)

| JSON | SysML |
|---|---|
| `{"name": "temp_read", "direction": "in"}` (no `type`) | `in item temp_read;` |

Why: building a performed action by walking the sheet in HA 2 (decided with
the user, 2026-11-27). During a bid the sequence matters, not the data
types: New action… at a part gives the new action def an item for the way
in and one for the exit, named after their ports, untyped. The Actions
table types them later (a hop's item list, or New item…). SysML allows an
untyped usage, as for ports since 0.5.

SysON check: the 12 files generated from a scratch copy of the Wi-Fi fixture
walked with five new action defs (`tests/test_action_walk.py`, SKETCH:
ReceiveFrame, ReadFrame, ReturnTemp, ForwardTemp, TransmitFrame, all items
untyped) were inserted into a new SysON v2026.11 project
(`untyped-items-check-2`) as one text: accepted, no messages. Read back with
AQL: ReturnTemp's `temp_read` and `temp_read_2` are item usages with no
typing; the five actions of ReadTemperature are typed by their five action
defs; all 8 ends of its 4 succession flows resolve, each to an item of the
action def that types the action at that end (`readFrame` to ReadFrame's
`eth_int` and `temp_if`, ...).

Inserting the files one at a time (`untyped-items-check`) left 4 of the 8
ends and 2 actions unresolved: SysON resolves a text when it is inserted,
and Behavior and FpgaSys import each other. Insert the files as one text.


## Version 0.10: the address map (2026-11-27)

Decision 14 (`HANDOFF.md`): the architect sets crossbar windows in HA 2; the
crossbar and top-level `.rdl` files are generated from them; a memory map
starts at one or more roots.

| JSON | SysML |
|---|---|
| port def `isAbstract`, `specializes` | `abstract port def MemoryMappedManager;`, `port def AxiLite :> MemoryMappedManager { ... }`: a memory-mapped bus's manager role (AXI4, AXI4-Lite, Avalon-MM, ...) |
| connection `attributes[]` | `connect crossbar.m0 to csr.csr { attribute window : AddressWindow { attribute :>> base = 0; attribute :>> size = 4096; } }`: a crossbar's window, base as an offset from the crossbar's own |
| port usage `attributes[]` | `port csr : AxiLite { attribute root : MemoryMapRoot { attribute :>> map_name = "ps"; attribute :>> base = 1073741824; } }`: where a memory map starts (until 2026-12-03; see below) |

A crossbar says it is one (the user, 2026-11-27: recognising it from its
ports would be fragile, and the generator writes its `addrmap` from it): its
part def specializes the abstract part def `Crossbar` as well as its kind,
`part def AxiCrossbar1to2 :> VendorIp, Crossbar`. The kind still says who
owns its HDL (set_kind keeps the other specializations, and the kind
first); `Crossbar` says what it does. Every wired manager port of a crossbar
needs a window, and a window from a part that is not a crossbar is an error
(`core/addresses.py`, `ha report addresses`). FpgaOne's root is its PS at
0x4000_0000 (illustrative: Zynq-7000's M_AXI_GP0 from memory, not checked
against a datasheet).

SysON check: the 8 files generated from FpgaOne, inserted as one text into a
new SysON v2026.11 project (`address-map-check`): no messages. Read back
with AQL: `AxiLite` specializes `MemoryMappedManager`; both `window`
attributes are owned by connection usages whose ends resolve to
`crossbar.m0` → `csr.csr` and `crossbar.m1` → `serial.csr`, are typed by
`AddressWindow`, and their 4 redefinitions resolve to `AddressWindow`'s
`base` and `size`; `root` is owned by `ZynqPs`'s port `csr`, typed by
`MemoryMapRoot`, its 2 redefinitions resolving to `MemoryMapRoot`'s.

SysON check of `:> VendorIp, Crossbar` (project
`crossbar-specialization-check`): FpgaOne's regenerated text loads with no
messages, and `AxiCrossbar1to2` has two specializations, resolving to
FpgaLib's `VendorIp` and `Crossbar`.

Roots by port def (2026-12-03, decision 14 changed; no new construct, so
the schema stays 0.12): `MemoryMapRoot` is an abstract port def with
`map_name` and `base`; a root's port def specializes it as well as its bus,
`port def AxiLiteRoot :> AxiLite, MemoryMapRoot`, and the port gives the
values as redefinitions, `port csr : AxiLiteRoot { attribute :>> map_name =
"ps"; attribute :>> base = 1073741824; }` (JSON: the port usage's
`redefines`, as a clock's `frequency_hz`). A port def that adds nothing and
specializes one concrete port def (and abstract marks) carries that one's
signals and connects to its other end (`core/model.py`, `_bus_name`).
SysON check (project `memory-root-check`, since deleted): the generated
text of FpgaLib's root defs, ZynqPs and a part connecting `ps.csr` to a
`~AxiLite` port loads; `AxiLiteRoot`'s two specializations resolve to
`AxiLite` and `MemoryMapRoot`, the 2 redefinitions on `ZynqPs::csr` to
`MemoryMapRoot`'s `map_name` and `base`, and both connect ends to the
right ports.


## Version 0.11: interface families and @ExcludeFromHdl (2026-11-28)

Found by the drone trial (step 2): choosing an interface from one flat list
of 29 was slow and unguided, HA 2 could not define a new one (DShot600,
SBUS), and some ports (a Zynq's DDR and boot flash pins) belong on the
drawing but not in the generated entity.

| JSON | SysML |
|---|---|
| port def `isAbstract` (no attributes), and `specializes` on a driving role | `abstract port def SPI;`, `port def Spi4WireController :> SPI { ... }`: an interface's family. A mirror role (`conjugateOf`) is in its base's family. No schema change: port defs could already specialize (0.10). |
| port usage `metadata[]` | `port ddr : DdrPins { @ExcludeFromHdl; }`: the generated HDL leaves the port out (no VHDL entity port; a bind to it inside becomes an internal signal). `metadata def ExcludeFromHdl` is in the standard library's `PartMetadata`. |

The family of a port def is the first abstract port def in its
`specializes` (so `Axi4LiteManager :> AXI4Lite, MemoryMappedManager` is in
AXI4Lite, and still a memory-mapped manager). The name was the user's call
(2026-11-28): "entity" is VHDL's word and a Verilog generator would say
"module", so the name says HDL.

A design's own interfaces go in its `<Top>Interfaces` package
(`<top>_interfaces.json`), created by the first `add_interface`; the copy of
the standard library in `library/` is not changed.

SysON check (2026-11-28, project `schema-0-11-check`, SysON v2026.11): a
scratch copy of the drone design with a new family (`MotorControl`), a new
interface (`DshotOut`/`DshotIn`, made with `add_interface`) and an excluded
port (`ddr : BitOut`, `active = "high"`, `@ExcludeFromHdl`), generated with
`ha gen sysml` and inserted as one text (FpgaDevices as an empty package: it
did not change, and the top only imports it): no messages. Read back with
AQL: 13 abstract port defs (the 11 library families, MemoryMappedManager,
MotorControl); all 16 port def specializations resolve to their families,
both of Axi4LiteManager's included, and `DshotOut :> MotorControl` resolves
into `DroneControlFPGAInterfaces`; the four ports are typed from the right
packages; `ddr`'s metadata usage resolves to `PartMetadata::ExcludeFromHdl`,
and its `active` redefines `BitOut::active`.

## Version 0.13: names scoped by package; action defs a part def owns (2026-12-05)

Until 0.12 every definition's name was unique in the whole model. The user
(2026-12-05): "I would want to be able to select between them without have
to uniquify the names across libraries", e.g. a `uart` in a vendor library,
a user library and the project. SysML scopes names by namespace, so this
needs no new construct; the reader (`core/names.py`) now does the same.

| JSON | SysML |
|---|---|
| a type written `user_lib::uart` | a qualified name, as SysML writes it |
| part def `actionDefs[]` (0.13) | `part def Xbar { action def ForwardRead; perform action fwd : ForwardRead; }`: the part def is the action def's namespace |

How the reader resolves a reference (`core/names.py`), stricter than SysML
so that no reader guesses: a bare name inside a part def means that part
def's own definition first; otherwise the one package-level definition with
that name in the model; a qualified name (`Xbar::ForwardRead`,
`user_lib::uart`) the one whose qualified name ends so. A bare name two
packages define is an error listing them ("write one of ..."). Imports
still decide what a package may use; a reference that starts with a
package's name needs no import.

One more check, on the elaborated design: two part defs that become one
VHDL entity in one library (both `uart`, neither with a `vhdl_library`)
clash; give one a library of its own.

SysON check (2026-12-05, project `scoped-names-check`, SysON v2026.11),
inserted as text and read back with AQL:
- Two packages each with a part def owning `action def ForwardReadRequest`
  and performing it: each perform's type is its own part def's
  (`XbarM2Ip::XbarM2::ForwardReadRequest`, `XbarM3Ip::XbarM3::...`); a
  design's `perform xbarA.fwdRead` and `perform xbarB.fwdRead` reach the
  right ones; `action step : XbarM3::ForwardReadRequest` from the design
  resolves to XbarM3's.
- `vendor_lib`, `user_lib` and `project_lib`, each with `part def uart`:
  `import user_lib::*` then `part u0 : uart` is user_lib's; `part u0 :
  vendor_lib::uart; part u1 : project_lib::uart;` in one part def, each its
  own. But `import vendor_lib::*; import user_lib::*;` then `uart` gives
  **vendor_lib's, silently** (no message: the first import wins), and so
  does `import vendor_lib::*; import project_lib::uart;` (the member import
  does not win either). Hence the reader's rule above: the model never
  depends on how a reader settles an ambiguous name.

Generated text, same day (project `scoped-names-check`, package `Gen3`):
`ha gen sysml` on two crossbar packages that each own `ForwardRead` and
`Forward` (a step `readStep : ForwardRead` inside `Forward`), inserted as
generated (FpgaLib cut down to the kinds they use): every perform and the
step resolve to their own part def's action defs
(`XbarM3Ip::XbarM3::ForwardRead`, `...::XbarM3::Forward`).

Found on the way, not yet handled: a name that is a SysML keyword (`first`,
`all`) is not quoted by the generator, and SysON then silently drops the
rest of the text (a perform named `all` became an unnamed `Actions::Action`
and the next package was missing). Such names need `'first'`, or refusing.

## Version 0.14: item defs that specialize others (2026-12-05)

The user wanted an SPI IP's actions to say whether a transfer writes or
reads, without a port def of its own (decision 18). SysML has the
construct: an item def specializes another, and a usage of the specific
one is a usage of the general one too.

| JSON | SysML |
|---|---|
| item def `specializes[]` (0.14) | `item def SpiWrite :> SpiTransfer;` |

HA's library (`library/port_defs.json`) has `SpiWrite :> SpiTransfer` and
`SpiRead :> SpiTransfer`. The core (`action_ops.travels_as`) and HA 2
(`model.travelsAs`) let an item travel as a port's item of its own item def
or of one it specializes; two steps' items connect when one's item def is
the other's or specializes it.

SysON check (2026-12-05, project `item-def-specialization-check`, SysON
v2026.11, deleted afterwards), inserted as text and read back with AQL:
`PortDefs` with the four SPI item defs, `abstract port def SPI { out item
transfer : SpiTransfer; ... }` and `port def Spi4WireController :> SPI`;
`SpiIp` with `part def SPI_MASTER { action def CommandWrite { out item
spiWrite : SpiWrite; } perform action commandWrite : CommandWrite; flow
from commandWrite.spiWrite to spi.transfer; port spi : Spi4WireController;
}`. Both item defs' superclassifier is `SpiTransfer` (supertypes up to
`Item`); the flow's ends are `spiWrite` and the `transfer` declared in
`SPI`, through `Spi4WireController`. SysON does not check a flow's item
types itself, so the rule above is HA's.

## Version 0.15: enum defs (2026-12-10)

A reset's or a discrete's `active` was a String ("low" or "high"), and the
user's models said it in several ways ("High", "high"). The user: "We
should always use SysML to define attributes." SysML has the construct: an
`enum def`, a kind of attribute def (EnumerationDefinition specializes
AttributeDefinition), whose values are its `enum` literals.

| JSON | SysML |
|---|---|
| attribute def with `enumeratedValues[]` (0.15) | `enum def ActiveLevel { enum high; enum low; }` |
| a value `{"expr": "ActiveLevel::low"}` (an Expression, as before) | `attribute :>> active = ActiveLevel::low;` |

HA's library has `ActiveLevel` and types `active` on ResetOut and BitOut
with it. A value written before 0.15 (a string) still loads and reads,
whatever its case (`core.model.literal_name`); HA 2's Properties… shows it
as its literal and writes the literal when saved. The core refuses a value
that is not one of the enum def's literals (`interface_ops.enum_value`).

SysON check (2026-12-10, project `enum-def-check`, SysON v2026.11, deleted
afterwards), inserted as text in the form `ha gen sysml` writes and read
back with AQL: `PortDefs` with `enum def ActiveLevel { enum high { doc ... }
enum low { doc ... } }` and `port def ResetOut { attribute active :
ActiveLevel; ... }`; `DroneSys` (`private import PortDefs::*;`) with `part
def PS { port sys_rst : ResetOut { attribute :>> active = ActiveLevel::low;
} }`. `ActiveLevel` is an EnumerationDefinition whose `enumeratedValue`s are
the EnumerationUsages `high` and `low`; the port's `active` redefines the
`active` typed by `ActiveLevel`; its value is a FeatureReferenceExpression
whose referent is that `low` literal itself.

## Clock groups: no new construct (2026-12-11)

The CDC window's clock groups (the user, 2026-12-10) use what the schema
has: an attribute usage of the FPGA's part def, typed by the library's
`attribute def ClockGroup` (in `PartMetadata`), its doc the justification,
its `clocks` (a String list, `[0..*]`) the paths of its clocks from the FPGA.

| JSON | SysML |
|---|---|
| part def `attributes[]`: `{name, type: "ClockGroup", doc, redefines: {clocks: [..]}}` | `attribute ps_clocks : ClockGroup { doc /* why */ attribute :>> clocks = ("ps_ref_clk", "PS.sys_clk_100mhz"); }` |
| a group with no clocks yet | `attribute ps_clocks : ClockGroup;` (a SysML list has one item at least, so no value) |

SysON check (2026-12-11, project `clockgroup-check`, SysON v2026.11, deleted
afterwards), inserted as text in the form `ha gen sysml` writes and read
back with AQL: `ClockGroup` is an AttributeDefinition with an AttributeUsage
`clocks`; `ps_clocks` is an AttributeUsage typed by `ClockGroup` with its
Documentation; its `clocks` is an AttributeUsage redefining
`ClockGroup::clocks`, its value nested "," OperatorExpressions over the three
LiteralStrings. (Written without the `attribute` keyword, `:>> clocks` is a
ReferenceUsage instead, also valid.) An empty group loads too.

## CDC reviews: no new construct (2026-12-11)

The [Crossings] tab's review of one clock domain crossing (the user,
2026-12-11) is the same pattern as a clock group: an attribute usage of the
FPGA's part def, typed by a library attribute def, with an enum def for its
status (enum defs since 0.15). HA finds the crossings; the model keeps only
what the architect decided.

| JSON | SysML |
|---|---|
| library `attributeDefs[]`: `{name: "CdcStatus", enumeratedValues: [mitigated, notNeeded, needsFix]}` | `enum def CdcStatus { enum mitigated; enum notNeeded; enum needsFix; }` |
| library `attributeDefs[]`: `{name: "CdcReview", attributes: [launch : String, capture : String, status : CdcStatus]}` | `attribute def CdcReview { attribute launch : String; attribute capture : String; attribute status : CdcStatus; }` |
| part def `attributes[]`: `{name, type: "CdcReview", doc, redefines: {launch, capture, status: {expr: "CdcStatus::needsFix"}}}` | `attribute X : CdcReview { doc /* why */ attribute :>> launch = "GNSS_PPS"; attribute :>> capture = "..."; attribute :>> status = CdcStatus::needsFix; }` |

The name is made from the capture path (`SUB.ctrl.pps` -> `SUB_ctrl_pps`,
then `_2`, ...) and never shown. No review: to review.

SysON check (2026-12-11, project `cdcreview-check`, SysON v2026.11, deleted
afterwards), inserted as text in the form `ha gen sysml` writes and read
back with AQL: `CdcStatus` is an EnumerationDefinition with three
EnumerationUsages; `CdcReview` an AttributeDefinition with three
AttributeUsages; the review an AttributeUsage typed by `CdcReview`, its
three values redefining `CdcReview`'s features, the status value a
FeatureReferenceExpression whose referent is the `needsFix` literal, both
LiteralStrings and the Documentation present.

## A part's CDC mitigation: no new construct (2026-12-11)

An asynchronous port may say how its part copes with every crossing into
it (the user, 2026-12-11; option 2 of five: on the port, a kind and a
reason). Two attributes on the existing `metadata def Asynchronous`, and an
enum def for the kind.

| JSON | SysML |
|---|---|
| library `attributeDefs[]`: `{name: "CdcMitigation", enumeratedValues: [synchronizer, handshake, fifo, other]}` (`oversampled` dropped 2026-12-11: a UART pin is synchronized before it is oversampled) | `enum def CdcMitigation { enum synchronizer; ... enum other; }` |
| `metadataDefs[]` Asynchronous: `attributes: [mitigation : CdcMitigation [0..1], reason : String [0..1]]` | `metadata def Asynchronous { attribute mitigation : CdcMitigation[0..1]; attribute reason : String[0..1]; }` |
| port `metadata[]`: `{type: "Asynchronous", values: {mitigation: {expr: "CdcMitigation::synchronizer"}, reason: "..."}}` | `@Asynchronous { mitigation = CdcMitigation::synchronizer; reason = "..."; }` |

SysON check (2026-12-11, project `cdcmitigation-check`, SysON v2026.11,
deleted afterwards), inserted as text in the form `ha gen sysml` writes and
read back with AQL: `CdcMitigation` an EnumerationDefinition with five
EnumerationUsages; `Asynchronous` a MetadataDefinition; three MetadataUsages
typed by it, each annotating its PortUsage; their values redefine
`mitigation` and `reason`; the enum values FeatureReferenceExpressions whose
referents are the `synchronizer` and `oversampled` literals; the reason a
LiteralString. A bare `@Asynchronous;` still loads.

## Version 0.16: a leaf action def's body (2026-12-12)

An action def listed only its items; nothing said in what order a leaf
does things. The user's DAC tune, in Gherkin: When prepare_tune is
asserted, Then three SPI writes, When start_tune asserts, Then a write,
When it deasserts, Then a write And transmit deasserts (Then → Then is
one after another; Then → And is together). Decided with the user: the
standard SysML idiom, where a leaf's steps accept and send on its own
ports; the action waits (its first step accepts) and repeats; values live
on named items; steps have no names.

| JSON | SysML |
|---|---|
| action def `items[]`: `{"name", "type", "values"?}` (no direction) | `item tuneMode : SpiWrite { attribute :>> address = 15; }` |
| `steps[]`, in order | `first start; then ...; then done;` |
| `{"accept": "Assert", "via": "prepare_tune"}` | `then accept : Assert via prepare_tune;` |
| `{"send": "tuneMode", "via": "dac_spi"}` | `then send tuneMode via dac_spi;` |
| `{"fork": [step, step]}` | `then fork fork1; then a; then b; action a ...; first a then join1; ... join join1;` |
| `{"loop": [steps]}` | `then loop { first start; ...; then done; }` |

The text needs names for a fork's nodes and branches; the file has none:
`ha gen sysml` makes them (`fork1`, `join1`, `sendStopWrite`). Values are
numbers (decimal) in the file: SysON read `0xA4` as 0 and a name `xA4`;
HA shows and takes hex. `send new SpiWrite(15, 4)` (values in the step)
does not load in SysON, so values go on a named item.

SysON check (2026-12-12, project `tunedac-016-check`, SysON v2026.11,
deleted afterwards), on the exact text `ha gen sysml` writes for the DAC
tune: TuneDac holds the six ItemUsages (values as LiteralIntegers, frequency
address 164, data 22134) and a WhileLoopActionUsage whose body action has
successions start → accept → send ×3 → accept → send → accept → fork1 →
{sendStopWrite, sendTransmitOff} → join1 → done; each send's payload is its
item and its sender the PortUsage; each accept's payload is typed by its
item def and its receiver is the port.

HA's core (`core/action_body.py`) takes and gives the steps as the file
holds them: SysML, not HA's words (the user, 2026-12-12: "make the core
speak SysML"). HA 2 reads them as the user's Gherkin (When, Then, And,
Repeat) in the browser. Renaming an item, a port or an item def follows
into the steps.

## Version 0.17: a scenario's order without item flows (2026-12-12)

The user asked to "build the walk on Steps first": once a leaf's action def
says its ports in steps of its own (0.16), a scenario need not link items
from one step to the next, nor tie each item to a port on the part def
([Perform actions]). The walk stores only the steps, their allocations, and
their order; the core finds what passes between them from the leaves'
accepts and sends and the wires (`core/actions.py`, a flow's `found`).

| JSON | SysML |
|---|---|
| `"steps": [{"action": "kickTune"}, {"action": "tuneDac"}]` on a composed action def (ActionStep) | `first start then kickTune; first kickTune then tuneDac; first tuneDac then done;` |

SysON check (v2026.11, project walkcheck-017, deleted): with the actions
declared (`action kickTune : Sequencer::KickTune;`), `first start; then
kickTune; then tuneDac;` does NOT chain: a `then` that only names an action
is a succession from `start` (both `then`s resolved start → kickTune and
start → tuneDac). Naming both ends, `first a then b;`, resolves exactly:
start → sendW → takeW → done, each step typed by its leaf's action def. So
the printer writes the order that way.

Amended the same day, before any design used it, for the scenario tree
(the user: "allow the user to follow either branch until the end and then
be able to come back and continue the next branch ... Maybe it is a
hierarchical tree"):

| JSON | SysML |
|---|---|
| `{"action": "rfOn", "after": "tuneDac"}` (ActionStep `after`; none: it follows nothing) | `first tuneDac then rfOn;` (`first start then …` without `after`; `first … then done;` for each step nothing follows) |
| `{"accept": "Assert", "via": "DacFpga::start_tune"}` in a composed action def (AcceptStep; `via` may now be a qualified name) | `accept : Assert via DacFpga::start_tune;` |

The order is a tree: several steps may follow one (a fork's branches), and
the walk stores the step it came from. An accept in a scenario is what the
sheet takes in by its own port; it continues the step whose next When is
wired to that port (TuneDac waits on start_tune twice). A step continued
over a wire from another step (transmitOff into RfOn's second When) is
stored nowhere: the leaves' Steps and the wires say it. The tree itself
(paths, branches, what each step waits for) is found by
`core/scenario_tree.py`; nothing of it is stored.

SysON check (v2026.11, project treecheck-017, deleted): `first start then
tuneDac; first tuneDac then rfOn; first tuneDac then rfLog; first rfOn then
done; first rfLog then done;` resolve exactly (start → tuneDac, tuneDac →
rfOn, tuneDac → rfLog, rfOn → done, rfLog → done). In the scenario action
def (not owned by the FPGA's part def) `accept : Assert via start_tune;`
does not resolve its port; `via DacFpga::start_tune` resolves to the FPGA
part def's own port. So the file says the qualified name.

Not yet: either/or (decided: not now).

## Steps in nested parts: no new construct (2026-12-12)

For a scenario built in the sequence diagram that opens subsystems (a
software write from the PS, through two crossbars, to the IMU's register
file), a step performed by a part inside a part is an allocation whose
target is a longer feature chain:
`allocate software_writes_to_IMU_register.forwardWrite_2 to
EXTERNAL_SENSOR_SUBSYSTEM.xbar.forwardWrite;`. Two steps of one action def
(the two crossbars' ForwardWrite) are two action usages with different names
(forwardWrite, forwardWrite_2).

SysON check (v2026.11, project nestcheck-017, deleted): every chain resolves
to the right owner at each level, three deep included
(EXTERNAL_SENSOR_SUBSYSTEM(DroneControlFPGA) . IMU_CONTROL_SUBSYSTEM
(EXTERNALSENSORSUBSYSTEM) . REG_FILE(IMUCTRLSUBSYSTEM) . writeRegister
(REGFILE)), and the successions start → … → done resolve. A part named like
its def (`part PS : PS;`) types itself and its chain does not resolve; with
the qualified type HA already prints (`part PS : DroneControlFPGASys::PS;`)
it resolves.

## Version 0.18: an interface standard defined once (2026-12-17)

The user decided (SDD 4.3, "Interface standards: where they live") that each
standard is defined once and picked by name on a hardware part's port,
instead of every port repeating the standard's fields. A standard is a
metadata def specializing the library's `InterfaceStandard`, with its
document's values redefined; a port applies it as metadata, with only
`fixed` of its own (core/interface_standard_ops.py). A metadata def can now
say what it specializes and redefine values, as part defs already could.

| JSON | SysML |
|---|---|
| `"metadataDefs": [{"name": "UM10204", "specializes": ["InterfaceStandard"], "redefines": {"standardName": "I2C", "revision": "7.0"}}]` | `metadata def UM10204 :> InterfaceStandard { attribute :>> standardName = "I2C"; attribute :>> revision = "7.0"; }` |
| `"metadata": [{"type": "UM10204", "values": {"fixed": true}}]` on a port | `port FPGA : I2cTarget { @UM10204 { fixed = true; } }` |

SysON check (v2026.11, project "zz standard defs check", deleted): the
metadata def above, with `@UM10204 { fixed = true; }` on Barometer.FPGA and
`@UM10204;` on Magnetometer.FPGA, loaded; AQL read back the def's general
(InterfaceStandard) and its six values, and each port's metadata usage
(Barometer's with one value of its own, Magnetometer's with none).

Ports written before carry the fields themselves
(`@InterfaceStandard { standardName = ...; }`). Those still read, with a
warning in the SDD; `ha op migrate_interface_standards top=TOP` makes a
standard def for each distinct set of values and leaves each port its pick
and Fixed.

## Version 0.19: requirements (2026-12-17)

SDD section 6 (Requirements traceability) needs the requirements in the
model. The user decided (doc/sdd/section_6-structure.md in the drone design
round) that they come from the team's requirements tool through ReqIF, keep
the tool's ID, and keep only its text; the hierarchy is headings only, so a
requirement owns no requirements. A package (or a package inside one: a
heading) may now hold requirement usages.

| JSON | SysML |
|---|---|
| `"requirements": [{"name": "FC_10", "shortName": "FC-10", "doc": "The motor outputs send ..."}]` in a package | `requirement <'FC-10'> FC_10 { doc /* The motor outputs send ... */ }` |

Nothing stores a `satisfy`: the FPGA satisfies every requirement, so
`ha gen sysml` writes `<Top>RequirementsSatisfied.sysml`, one
`satisfy <requirement> by <system part def>::<FPGA usage>;` per requirement
(core/satisfy.py). With no usage of the top part def, or several, it
writes none and warns (exit code 1).

SysON checks (v2026.11, scratch projects, deleted):

- `requirement <'FC-10'> name { doc /* */ }` keeps FC-10 as the short name,
  and SysML's `reqId` reads FC-10.
- `satisfy R by self;` inside the FPGA's part def, or inside its part usage,
  resolves `self` to the requirement's own self, not the FPGA: so the
  `satisfy` names the FPGA's part usage from a package of its own.
- The generated text for the drone (12 requirements under three headings,
  `'Motor safety'` and so on, and the 12 `satisfy` lines by
  `DroneControlFPGASys::DroneSystem::Drone_Control_FPGA`): every `satisfy`
  resolved to the part usage.

## Version 0.20: requirement allocations and recursive imports (2026-12-17)

SDD section 6 traces each requirement to the part usages it is allocated
to. The user decided (doc/sdd/section_6-structure.md, Decided 3 and 14, in
the drone design round) that a requirement is allocated to a scenario, a
part usage or a part def (every usage), in HA 2's Requirements mode. No new
construct: it is SysML `allocate`, the same as a scenario step's. What is
new is that `from` may be a requirement, and that a package may import
another with the packages inside it.

| JSON | SysML |
|---|---|
| `{"from": "FC_14", "to": "receiverLost"}` in the FPGA part def's `allocations` | `allocate FC_14 to receiverLost;` (a scenario: the FPGA's perform usage) |
| `{"from": "FC_20", "to": "SENSORS.GNSS_SYNC"}` in the FPGA part def | `allocate FC_20 to SENSORS.GNSS_SYNC;` (a part usage, by its path from the FPGA) |
| `{"from": "FC_03", "to": "self"}` in a part def | `allocate FC_03 to self;` (every usage of the part def) |
| `"imports": [{"name": "DroneRequirements::**"}]` | `private import DroneRequirements::**;` |

The requirements are filed in a package per specification (with spaces in
its name), so the design imports their file's package recursively and
names a requirement bare. A part def's own allocation is written in the
part def, so HA takes one only for a part def in the design's own file
(core/requirement_allocations.py); a library or IP part def is shared with
other designs.

SysON check (v2026.11, a scratch project, deleted): with
`private import DroneReqs::**;` and the requirements in
`package 'Spec A - Section 5'` inside DroneReqs, all three forms resolved:
the requirement, the perform usage, the chain `sub.s1`, and `self`.

## Version 0.21: a scenario's Gherkin (2026-12-27)

The user wants a scenario's Given/When/Then as rows, each tied to the port it
happens on, instead of free text in its description (docs/scenario-gherkin.md).
No new construct: an action def may carry metadata, as a part def and a port
already do, and the library adds `metadata def GherkinStep` and
`enum def GherkinKeyword`. The rows are the action def's metadata usages, in
order.

| JSON | SysML |
|---|---|
| `"metadata": [{"type": "GherkinStep", "values": {"keyword": {"expr": "GherkinKeyword::When"}, "statement": "Software writes BUZZER_EN = 1", "context": "PS.FPD_CSR_2"}}]` on an action def | `@GherkinStep { keyword = GherkinKeyword::When; statement = "Software writes BUZZER_EN = 1"; context = "PS.FPD_CSR_2"; }` in the action def's body |

SysML reserves `when`, `then`, `and` and `port`: the enum's literals are
capitalized and the attribute naming the port is `context`. SysON check
(v2026.11, a scratch project, deleted): with lowercase literals only the enum
def loaded, and with `attribute port` the metadata def lost the attribute and
the action def did not load; with `Given`/`When`/`Then`/`And` and `context`,
all four `@GherkinStep` usages loaded on the action def in the order written
(the first's statement read back as the first line, the last's as the last).

## Version 0.22: internal steps (2026-12-29)

The P1 trial's scenarios have "(internal)" rows (store the sample in the
buffer, clear the latch): something a part does inside itself, with no port.
A leaf's steps could only accept or send by a port, so such a row had no step
(the agent wrote it in the action def's description). The user: "we should
examine it". An internal step is an ordinary SysML action step with no port,
and its text is all it says (the user: text only; step names stay hidden, as
decided 2026-12-12). The generated text names the action from the first words
of the text, as it names a fork's branches; the file does not.

| JSON | SysML |
|---|---|
| `{"doc": "store the sample in the sample buffer"}` in an action def's `steps` (or in a `fork`) | `then action storeTheSampleInTheSample { doc /* store the sample in the sample buffer */ }`; in a fork, `then storeThe…;` and the action declared after the branches |

SysON check (v2026.11, scratch projects, deleted): the printer's own text for
the DAC tune with an internal step after a send and one in a fork loaded with
every element: the internal steps are `ActionUsage`s with their
`Documentation`, and the successions run start → accept → send →
rememberTheTuneIsStarted → accept → fork1 → {sendStopWrite, forgetTheTune} →
join1 → done inside the loop.

Found on the way (not changed here): inside an action def, an item named like
a port of its part def hides the port, so `via sample` resolves to the item
`sample` (the P1 AdcChannel's SampleAdc has the clash).

"""Decompose FPGA: the FPGA split into described parts, every subsystem
broken down, every port typed by a port def that says what it carries."""

from __future__ import annotations

from hdl_architect.core.cdc import is_excluded, port_id
from hdl_architect.core.design_facts import used_part_defs
from hdl_architect.core.model import is_generic, snake_name
from hdl_architect.core.ops import short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.resources import (
    ROLL_UP_KINDS,
    concrete_parts,
    part_def,
    part_generals,
)
from hdl_architect.core.sheet_rules import misplaced
from hdl_architect.core.vhdl_names import name_problem, prefix_problem

STEP = "decompose-fpga"


@rule(
    id="description_001",
    title="Every part def has a description",
    step=STEP,
    checks="the FPGA's part def and every part def used inside it for a "
    "description (its doc).",
    why="the SDD describes each part def (4.1, 5.x); a reader of the model "
    "learns what each part is for.",
    fix="the part def window's [Part def] tab, Description, or `ha op set_doc "
    "def=DEF text=TEXT`.",
    go="part-def/partDef",
)
def part_defs_are_described(design: Design) -> Checked:
    found = [
        Finding(definition["name"], "no description yet", {"def": definition["name"]})
        for definition in design.part_defs
        if not (definition.get("doc") or "").strip()
    ]
    return counted(found, len(design.part_defs))


@rule(
    id="part_001",
    title="Every subsystem is broken down into parts",
    step=STEP,
    checks="each subsystem (and the FPGA) for at least one part.",
    why="a subsystem is the sum of its parts: it has no estimate or RTL of "
    "its own until it is broken down.",
    fix="open its sheet in HA 2 and add parts (right-click a column), or "
    "`ha add-part-def DEF --kind Rtl` then `ha add-part-usage SHEET.PART "
    "--def DEF`.",
    go="sheet",
)
def subsystems_are_broken_down(design: Design) -> Checked:
    roll_ups = [
        definition
        for definition in design.part_defs
        if ROLL_UP_KINDS & part_generals(design.model, definition)
        and definition["name"] not in ROLL_UP_KINDS
    ]
    found = [
        Finding(definition["name"], "no parts yet", {"sheet": definition["name"]})
        for definition in roll_ups
        if not concrete_parts(definition)
    ]
    return counted(found, len(roll_ups))


@rule(
    id="part_002",
    title="Every part is on a sheet of its level",
    step=STEP,
    checks="each part usage on the system sheet, a HW assembly's sheet, the "
    "FPGA's and each subsystem's: the system sheet holds the FPGA, HW parts "
    "and HW assemblies; an assembly's sheet holds HW parts and assemblies; "
    "the FPGA's and a subsystem's hold only what goes inside the FPGA.",
    why="a board part has no HDL and an FPGA block needs a container: a part "
    "on the wrong sheet is generated, estimated and checked as the wrong "
    "thing.",
    fix="delete the part usage and add it on a sheet of its level (HA 2's "
    "Library pane lists only what the open sheet may hold), or `ha op "
    "delete_part sheet=SHEET name=PART` then `ha add-part-usage`.",
    go="sheet",
)
def parts_are_on_their_level(design: Design) -> Checked:
    model = design.model
    root = design.facts.context_sheet or design.top
    found, checked = [], 0
    for sheet in used_part_defs(model, root):
        placed = [(part, def_of(model, part)) for part in sheet.get("parts", [])]
        placed = [(part, definition) for part, definition in placed if definition]
        checked += len(placed)
        found += misplaced_parts(model, sheet, placed)
    return counted(found, checked)


def def_of(model, part: dict) -> dict | None:
    entry = model.defs.entry(part["type"], kinds=("partDefs",))
    return entry.definition if entry else None


def misplaced_parts(model, sheet: dict, placed: list) -> list[Finding]:
    """A finding per part usage on `sheet` that its sheet may not hold."""
    sheet_kinds = part_generals(model, sheet)
    found = []
    for part, definition in placed:
        kinds = part_generals(model, definition)
        reason = misplaced(sheet["name"], sheet_kinds, definition["name"], kinds)
        if reason:
            where = f"{sheet['name']}.{part['name']}"
            found.append(Finding(where, reason, {"sheet": sheet["name"]}))
    return found


@rule(
    id="port_001",
    title="Every port has a port def",
    step=STEP,
    checks="every port of the FPGA and of the part defs inside it for a "
    "port def (its interface).",
    why="the port def says the port's signals and direction: the scaffold "
    "needs it for the VHDL port, the SDD for the interface tables.",
    fix="right-click the port, Set interface; or the part def window's "
    "[Port usages] tab.",
    go="part-def/ports",
)
def ports_have_port_defs(design: Design) -> Checked:
    ports = [
        (definition["name"], port)
        for definition in design.part_defs
        for port in definition.get("ports", [])
    ]
    found = [
        Finding(f"{owner}.{port_id(port)}", "no port def yet", port_target(owner, port))
        for owner, port in ports
        if not port.get("type")
    ]
    return counted(found, len(ports))


@rule(
    id="port_002",
    title="Every port def says what it carries",
    step=STEP,
    checks="every port def the design's ports use (clocks, resets and "
    "SYSREF aside) for items, its own or a general port def's.",
    why="the items give an interface its direction (the SDD's 4.3 and 5.x) "
    "and are what the Actions window can send over the port.",
    fix="the Package window: select the port def, [Items] tab, or `ha op "
    'set_interface_items def=PORTDEF items=\'[{"name": "data", '
    '"direction": "out"}]\'` (ha op set_interface_items --help).',
    go="package",
)
def port_defs_carry_items(design: Design) -> Checked:
    cdc = design.cdc
    names = sorted(
        {
            short(port["type"])
            for definition in design.part_defs
            for port in definition.get("ports", [])
            if port.get("type") and cdc.category(port) is None
        }
    )
    roles = [cdc.base_port_def(name) for name in names]
    known = {role["name"]: role for role in roles if role is not None}
    found = [
        Finding(name, "carries no items yet", {"name": name})
        for name, role in known.items()
        if not design.interfaces.items_of(role)
    ]
    return counted(found, len(known))


@rule(
    id="port_003",
    title="Every sheet port is wired inside",
    step=STEP,
    checks="each sheet's own ports (clocks, resets and SYSREF aside: they "
    "are nets) for a wire to a part inside.",
    why="a sheet port wired to nothing inside goes nowhere: the container's "
    "VHDL would leave it open.",
    fix="open the sheet in HA 2 and wire the edge port to a part, or `ha "
    "connect --sheet SHEET PORT PART.PORT` (a clock or reset: `ha op "
    "assign_net`).",
    go="sheet",
)
def sheet_ports_are_wired(design: Design) -> Checked:
    checked, found = 0, []
    for sheet in design.sheets:
        definition = part_def(design.model, sheet)
        used = wired_ends(definition)
        for port in definition.get("ports", []):
            if design.cdc.category(port):
                continue
            checked += 1
            if port_id(port) not in used:
                element = f"{sheet}.{port_id(port)}"
                found.append(Finding(element, "not wired inside", {"sheet": sheet}))
    return counted(found, checked)


def wired_ends(definition: dict) -> set[str]:
    wires = definition.get("connections", []) + definition.get("bindings", [])
    return {end for wire in wires for end in wire.get("ends", [])}


@rule(
    id="name_001",
    title="Every name is a legal VHDL identifier",
    step=STEP,
    checks="the names the generated VHDL uses as they are: each part def's "
    "(as its entity, snake_case), each part usage's, each port's (its "
    "short name when it has one; not a port left out of the HDL) and each "
    "generic's (an attribute of a scalar type). The schema already keeps "
    "most names to letters, digits and single underscores; this adds the "
    "VHDL reserved words, and port names with no short name.",
    why="`ha scaffold` and `ha gen vhdl` write these names into the VHDL: "
    "one that is not a legal identifier, or is a reserved word, does not "
    "compile.",
    fix="rename it in HA 2, or give it a short name (the port's Properties…).",
    go="part-def/ports",
)
def names_are_legal_vhdl(design: Design) -> Checked:
    names = [each for definition in design.part_defs for each in vhdl_names(definition)]
    found = [
        Finding(element, problem, target)
        for element, problem, target in names
        if problem
    ]
    return counted(found, len(names))


def vhdl_names(definition: dict) -> list[tuple[str, str, dict]]:
    """(element, problem, target) for each name of the part def the VHDL
    uses: a port's target is its row in [Port usages]."""
    owner = definition["name"]
    here = {"def": owner}
    found = [(owner, name_problem(snake_name(owner)), here)]
    found += [
        (f"{owner}.{usage_id(part)}", prefix_problem(usage_id(part)), here)
        for part in definition.get("parts", [])
    ]
    found += [
        (
            f"{owner}.{port_id(port)}",
            name_problem(port_id(port)),
            port_target(owner, port),
        )
        for port in definition.get("ports", [])
        if not is_excluded(port)
    ]
    found += [
        (f"{owner}.{attribute['name']}", name_problem(attribute["name"]), here)
        for attribute in definition.get("attributes", [])
        if "type" in attribute and is_generic(attribute)
    ]
    return found


def usage_id(part: dict) -> str:
    return part.get("shortName") or part["name"]


def port_target(owner: str, port: dict) -> dict:
    """A port's row in its part def's [Port usages]."""
    return {"def": owner, "port": port_id(port)}

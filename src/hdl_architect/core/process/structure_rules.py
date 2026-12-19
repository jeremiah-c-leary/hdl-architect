"""Decompose FPGA: the FPGA split into described parts, every subsystem
broken down, every port typed by a port def that says what it carries."""

from __future__ import annotations

from hdl_architect.core.cdc import port_id
from hdl_architect.core.ops import short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.resources import (
    ROLL_UP_KINDS,
    concrete_parts,
    part_def,
    part_generals,
)

STEP = "decompose-fpga"


@rule(
    id="description_001",
    title="Every part def has a description",
    step=STEP,
    checks="the FPGA's part def and every part def used inside it for a "
    "description (its doc).",
    why="the SDD describes each part def (4.1, 5.x); a reader of the model "
    "learns what each part is for.",
    fix="the part def window's [Part def] tab, Description.",
)
def part_defs_are_described(design: Design) -> Checked:
    found = [
        Finding(definition["name"], "no description yet")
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
    fix="open its sheet in HA 2 and add parts (right-click a column).",
)
def subsystems_are_broken_down(design: Design) -> Checked:
    roll_ups = [
        definition
        for definition in design.part_defs
        if ROLL_UP_KINDS & part_generals(design.model, definition)
        and definition["name"] not in ROLL_UP_KINDS
    ]
    found = [
        Finding(definition["name"], "no parts yet")
        for definition in roll_ups
        if not concrete_parts(definition)
    ]
    return counted(found, len(roll_ups))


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
)
def ports_have_port_defs(design: Design) -> Checked:
    ports = [
        (definition["name"], port)
        for definition in design.part_defs
        for port in definition.get("ports", [])
    ]
    found = [
        Finding(f"{owner}.{port_id(port)}", "no port def yet")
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
    fix="the Package window: select the port def, [Items] tab.",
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
        Finding(name, "carries no items yet")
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
    fix="open the sheet in HA 2 and wire the edge port to a part.",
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
                found.append(Finding(f"{sheet}.{port_id(port)}", "not wired inside"))
    return counted(found, checked)


def wired_ends(definition: dict) -> set[str]:
    wires = definition.get("connections", []) + definition.get("bindings", [])
    return {end for wire in wires for end in wire.get("ends", [])}

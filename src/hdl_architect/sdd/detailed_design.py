"""Section 5, CSCI detailed design (the user, 2026-12-17; the drone trial's
doc/sdd/section_5-structure.md): one 5.x per software unit, a flat list.

A software unit is a leaf part def: one used in the design that holds no
parts of its own (RTL, register files, hard macros, vendor and company IP
alike). Each part def is one 5.x however many part usages it has, in
alphabetical order. Its paragraph opens with the part def's description:
what the block is. Its part usages (where it is used, and its role there)
are left out: 4.1 shows them (the user, 2026-12-17, on seeing slice 1).

Slice 1 of 5: the headings and descriptions. Still to come: the Symbol,
Features and Concept of execution, the Interfaces table, and the
designer's own file (`<leaf folder>/doc/<entity>.md`).

A part def with no description shows "[no description yet]"; 4.1 already
warns about it, so 5 does not warn again.
"""

from __future__ import annotations

from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.markdown import described, escaped

SECTION = "5"
LEAD = (
    "Each software unit is a leaf part def: one that holds no parts of its "
    "own (RTL, register files, hard macros, vendor and company IP). Each is "
    "described once, however many part usages it has, in alphabetical order."
)
NO_UNITS = "{top} has no leaf part defs yet."
NO_DESCRIPTION = "\\[no description yet\\]"


def detailed_design_markdown(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """Section 5's generated text, and its problems (none yet)."""
    units = units_of(model, top)
    if not units:
        return NO_UNITS.format(top=escaped(top)), []
    blocks = [LEAD]
    for number, unit in enumerate(units, start=1):
        blocks += unit_blocks(f"{SECTION}.{number}", unit)
    return "\n\n".join(blocks), []


def units_of(model: _JsonModel, top: str) -> list[dict]:
    """Each leaf part def under `top`, at any depth, by name."""
    found: dict[str, dict] = {}
    collect_units(model, top, found, set())
    return [found[name] for name in sorted(found, key=str.lower)]


def collect_units(model: _JsonModel, sheet: str, found: dict, seen: set) -> None:
    """Walk the part usages on `sheet`; a container's own sheet once."""
    if sheet in seen:
        return
    seen.add(sheet)
    for part in parts_of(model, sheet):
        definition = part_def_of(model, part)
        if definition is None:
            continue
        if definition.get("parts"):
            collect_units(model, definition["name"], found, seen)
        else:
            found[definition["name"]] = definition


def parts_of(model: _JsonModel, name: str) -> list[dict]:
    entry = model.defs.entry(name, kinds=("partDefs",))
    return entry.definition.get("parts", []) if entry else []


def part_def_of(model: _JsonModel, part: dict) -> dict | None:
    entry = model.defs.entry(part.get("type", ""), kinds=("partDefs",))
    return entry.definition if entry else None


def unit_blocks(number: str, definition: dict) -> list[str]:
    """5.x: the heading, then the part def's description."""
    heading = f"## {number} {escaped(definition['name'])}"
    return [heading, description(definition)]


def description(definition: dict) -> str:
    text = (definition.get("doc") or "").strip()
    return described(text) if text else NO_DESCRIPTION

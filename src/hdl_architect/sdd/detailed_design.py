"""Section 5, CSCI detailed design (the user, 2026-12-17; the drone trial's
doc/sdd/section_5-structure.md): one 5.x per software unit, a flat list.

A software unit is a leaf part def: one used in the design that holds no
parts of its own (RTL, register files, hard macros, vendor and company IP
alike). Each part def is one 5.x however many part usages it has, in
alphabetical order. Its paragraph opens with the part def's description:
what the block is. Its part usages (where it is used, and its role there)
are left out: 4.1 shows them (the user, 2026-12-17, on seeing slice 1).

Then its Symbol (drawing/symbol.py), the block alone with its ports'
names, written as sdd_symbol_<part def>.svg.

Then its Interfaces table (sdd/unit_interfaces.py): every port, its port
def, direction, settings and clock.

Then, for a unit with a .rdl, its Memory map (sdd/unit_registers.py):
PeakRDL-Markdown's text for it, adjusted to fit.

Features and a generated Concept of execution were tried and left out
(the user, 2026-12-17): how the part works is the designer's to tell, in
their own file, shown last (sdd/designer_text.py:
`<unit's folder>/doc/sdd/<entity>.md`).

A part def with no description shows "[no description yet]"; 4.1 already
warns about it, so 5 does not warn again.
"""

from __future__ import annotations

from pathlib import Path

from hdl_architect.core.model import _JsonModel
from hdl_architect.drawing.symbol import symbol_svg
from hdl_architect.sdd.designer_text import DesignerTexts
from hdl_architect.sdd.markdown import described, escaped
from hdl_architect.sdd.unit_interfaces import UnitInterfaces
from hdl_architect.sdd.unit_registers import UnitRegisters
from hdl_architect.sdd.units import Places

SECTION = "5"
LEAD = (
    "Each software unit is a leaf part def: one that holds no parts of its "
    "own (RTL, register files, hard macros, vendor and company IP). Each is "
    "described once, however many part usages it has, in alphabetical order."
)
NO_UNITS = "{top} has no leaf part defs yet."
NO_DESCRIPTION = "\\[no description yet\\]"
SYMBOL_PREFIX = "sdd_symbol_"


def detailed_design_markdown(
    model: _JsonModel, top: str, out: Path, places: Places | None = None
) -> tuple[str, list[str]]:
    """Section 5's generated text, its Symbols written into `out`, and its
    problems (port defs with no items, so no direction)."""
    units = units_of(model, top)
    remove_old_symbols(out, {symbol_name(unit["name"]) for unit in units})
    if not units:
        return NO_UNITS.format(top=escaped(top)), []
    blocks, interfaces = [LEAD], UnitInterfaces(model, top)
    texts = DesignerTexts(model, places or Places())
    registers = UnitRegisters(texts)
    for number, unit in enumerate(units, start=1):
        blocks += unit_blocks(f"{SECTION}.{number}", unit)
        draw_symbol(model, unit, out)
        blocks += interfaces.blocks(unit)
        blocks += registers.blocks(unit)
        blocks += texts.blocks(unit, out)
    problems = interfaces.problems + registers.problems + texts.problems
    return "\n\n".join(blocks), problems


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
    """5.x: the heading, the part def's description, its Symbol."""
    name = definition["name"]
    heading = f"## {number} {escaped(name)}"
    picture = f"![Symbol of {escaped(name)}.]({symbol_name(name)})"
    return [heading, description(definition), picture]


def symbol_name(name: str) -> str:
    return f"{SYMBOL_PREFIX}{name}.svg"


def draw_symbol(model: _JsonModel, definition: dict, out: Path) -> None:
    entry = model.entry_of(definition)
    svg = symbol_svg(model, definition, entry.file)
    (out / symbol_name(definition["name"])).write_text(svg, encoding="utf-8")


def remove_old_symbols(out: Path, keep: set[str]) -> None:
    """Symbols of part defs no longer units of the design."""
    for picture in out.glob(f"{SYMBOL_PREFIX}*.svg"):
        if picture.name not in keep:
            picture.unlink()


def description(definition: dict) -> str:
    text = (definition.get("doc") or "").strip()
    return described(text) if text else NO_DESCRIPTION

"""Section 4.1, CSCI components: what HA writes after any prose of the
writer's (the user, 2026-12-14; moved from section 4's introduction to 4.1
on 2026-12-15: "there is no other place for that information, but it is
important to include it"; doc/sdd/section_4-outline.md in the drone trial).

First the deployment diagram (drawing/deployment.py, written as
sdd_deployment.svg): every part usage and where it is, the whole design in
one picture. Then the block diagrams: the top part def's sheet, then the sheet of
every container inside it, at every depth, each part def once, in the order
its parts give them. Each sheet has its picture (drawn by drawing/sheet.py,
as section 1's context picture is, into the output folder as
sdd_block_<part def>.svg), then each part def on it, once, with the part
usages (the boxes) that are of it and its description: the reader sees how
the blocks connect, then what each does. Each sheet's own description is
under its heading, before its picture, so a reader who goes straight to a
subsystem reads what it is first, though its parent's list described it
too (the user, 2026-12-14). A part def with no description is a warning,
once.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.resources import part_generals
from hdl_architect.drawing.deployment import deployment_svg
from hdl_architect.drawing.sheet import SheetDrawing
from hdl_architect.sdd.cdc_sections import cdc_sections
from hdl_architect.sdd.clock_tables import clock_tables
from hdl_architect.sdd.memory_map import memory_map_markdown
from hdl_architect.sdd.markdown import described, escaped
from hdl_architect.sdd.units import Places, Units

DEPLOYMENT_FILE = "sdd_deployment.svg"
DEPLOYMENT_LEAD = (
    "The deployment diagram shows every part usage in the design and where "
    "it is: each subsystem is a frame holding its part usages, and each "
    "part usage is coloured by its kind, as in the block diagrams. A dashed "
    "frame is a component subsystem."
)
BLOCK_PREFIX = "sdd_block_"
BLOCK_LEAD = (
    "The block diagrams show how the parts are connected: the top level "
    "first, then each subsystem inside it. Under each diagram, each part def "
    "in it is described once, with the part usages (the boxes) that are of it."
)
COMPONENT_NOTE = "A component subsystem: one part def, the same wherever it is used."
NO_DESCRIPTION = "\\[no description yet\\]"
NOT_DRAWN = "\\[no block diagram yet\\]"
WHERE_DESCRIBED = "its part def window's [Part def] tab"


@dataclass
class Sheet:
    """One container part def and how deep it is."""

    name: str
    definition: dict
    depth: int


@dataclass
class Entry:
    """A part def on a sheet: its definition and its part usages there."""

    definition: dict
    usages: list[dict]


def containers(model: _JsonModel, top: str) -> list[Sheet]:
    """The top part def and every container in it, depth first, each once."""
    found: dict[str, Sheet] = {}
    visit(model, top, 0, found)
    return list(found.values())


def visit(model, name: str, depth: int, found: dict) -> None:
    """Add `name` and the containers in it; the top always, even empty."""
    entry = model.defs.entry(name, kinds=("partDefs",))
    if entry is None or (depth > 0 and not entry.definition.get("parts")):
        return
    key = entry.definition["name"]
    if key in found:
        return
    found[key] = Sheet(key, entry.definition, depth)
    for part in entry.definition.get("parts", []):
        visit(model, part["type"], depth + 1, found)


class BlockDiagrams:
    """The Block diagram part of section 4.1, with its pictures
    written into `out`, and the problems found on the way."""

    def __init__(self, model: _JsonModel, top: str, out: Path, units: Units):
        self.model = model
        self.top = top
        self.out = out
        self.units = units
        self.problems: list[str] = []
        self.undescribed: set[str] = set()

    def markdown(self) -> str:
        sheets = containers(self.model, self.top)
        remove_old_pictures(self.out, {picture_name(sheet.name) for sheet in sheets})
        blocks = ["## Block diagram", BLOCK_LEAD]
        for sheet in sheets:
            blocks += self.sheet_blocks(sheet)
        return "\n\n".join(blocks)

    def sheet_blocks(self, sheet: Sheet) -> list[str]:
        blocks = [f"### {escaped(sheet.name)} block diagram"]
        blocks.append(self.description(sheet.definition))
        if "ComponentSubsystem" in part_generals(self.model, sheet.definition):
            blocks.append(COMPONENT_NOTE)
        drawn = self.draw(sheet.name)
        blocks.append(picture_line(sheet.name) if drawn else NOT_DRAWN)
        for entry in self.entries(sheet.definition):
            blocks += self.entry_blocks(entry)
        return blocks

    def entries(self, container: dict) -> list[Entry]:
        """Each part def on the sheet, once, in the order of its parts."""
        found: dict[str, Entry] = {}
        for part in container.get("parts", []):
            known = self.model.defs.entry(part["type"], kinds=("partDefs",))
            if known is None:
                continue
            name = known.definition["name"]
            found.setdefault(name, Entry(known.definition, [])).usages.append(part)
        return list(found.values())

    def entry_blocks(self, entry: Entry) -> list[str]:
        names = ", ".join(escaped(usage["name"]) for usage in entry.usages)
        label = "Part usage" if len(entry.usages) == 1 else "Part usages"
        blocks = [f"#### {escaped(entry.definition['name'])}", f"{label}: {names}"]
        blocks.append(self.description(entry.definition))
        blocks.append(self.units.lines(entry.definition))
        blocks += [
            f"{escaped(usage['name'])}: {escaped(usage['doc'].strip())}"
            for usage in entry.usages
            if (usage.get("doc") or "").strip()
        ]
        return blocks

    def description(self, definition: dict) -> str:
        text = (definition.get("doc") or "").strip()
        if text:
            return described(text)
        name = definition["name"]
        if name not in self.undescribed:
            self.undescribed.add(name)
            self.problems.append(
                f"4.1: {name} has no description yet ({WHERE_DESCRIBED})"
            )
        return NO_DESCRIPTION

    def draw(self, name: str) -> bool:
        """Write the sheet's picture; False (and why) when it can't be drawn,
        e.g. a sheet never opened in HA 2 has no layout."""
        picture = self.out / picture_name(name)
        try:
            drawing = SheetDrawing(self.model, name).drawing()
        except ModelError as error:
            picture.unlink(missing_ok=True)
            self.problems.append(f"4.1: no block diagram of {name}: {error}")
            return False
        picture.write_text(drawing.svg, encoding="utf-8")
        self.problems += [f"{picture.name}: {problem}" for problem in drawing.problems]
        return True


def components(
    model: _JsonModel, top: str, out: Path, places: Places | None = None
) -> tuple[str, list]:
    """What HA writes in section 4.1, in the order it was built: the
    deployment diagram, the block diagrams (each part def with its
    development status, library and resources), the clock and reset trees,
    the clock domain crossing part (clock groups, crossings), the memory
    map, then the resource estimates; and the problems. Each part's
    heading is one level under 4.1's."""
    units = Units(model, top, places or Places())
    blocks, problems = block_diagrams(model, top, out, units)
    tables, table_problems = clock_tables(model, top, out)
    crossings, crossing_problems = cdc_sections(model, top)
    memory_map, map_problems = memory_map_markdown(model, top)
    parts = [deployment(model, top, out), blocks, tables, crossings, memory_map]
    parts.append(units.markdown())
    problems += table_problems + crossing_problems + map_problems
    problems += units.problems
    text = "\n\n".join(part for part in parts if part)
    return one_level_down(text), problems


def one_level_down(text: str) -> str:
    """Every Markdown heading one level deeper ("## X" becomes "### X")."""
    return re.sub(r"^(#+) ", r"#\1 ", text, flags=re.M)


def deployment(model: _JsonModel, top: str, out: Path) -> str:
    """The Deployment diagram part, its picture written into `out`."""
    (out / DEPLOYMENT_FILE).write_text(deployment_svg(model, top), encoding="utf-8")
    picture = f"![Deployment diagram of {escaped(top)}.]({DEPLOYMENT_FILE})"
    return "\n\n".join(["## Deployment diagram", DEPLOYMENT_LEAD, picture])


def block_diagrams(
    model: _JsonModel, top: str, out: Path, units: Units
) -> tuple[str, list]:
    """The Block diagram part of section 4.1, as Markdown, and
    the problems found."""
    diagrams = BlockDiagrams(model, top, out, units)
    text = diagrams.markdown()
    return text, diagrams.problems


def picture_name(name: str) -> str:
    return f"{BLOCK_PREFIX}{name}.svg"


def picture_line(name: str) -> str:
    caption = f"Block diagram of {escaped(name)}."
    return f"![{caption}]({picture_name(name)})"


def remove_old_pictures(out: Path, keep: set[str]) -> None:
    """Block diagrams of part defs no longer in the design."""
    for picture in out.glob(f"{BLOCK_PREFIX}*.svg"):
        if picture.name not in keep:
            picture.unlink()

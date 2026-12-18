"""Section 6, Requirements traceability (the user, 2026-12-17/18; the drone
trial's doc/sdd/section_6-structure.md, Decided 1-14): the DID's two lists,
each a table.

- 6.a, each software unit to its requirements: one group of rows per part
  usage, by its full path from the FPGA (the only way to tell each usage is
  covered). Every leaf part usage is listed, those with no requirement too
  (the user, 2026-12-18: "I want to see what it looks like"); a container's
  part usage only when a requirement is allocated to it.
- 6.b, each requirement to its part usages, in the requirements file's
  order. A requirement that reaches no part usage says so, and is a warning.

Formatting (the user, 2026-12-18, in Word): no How column, 10 pt text, the
Requirement column just wide enough for an ID so a path does not wrap
(sdd/word.py, TraceTable).

A requirement reaches a part usage three ways (core/requirement_allocations.py):

- "allocated": `allocate R to path;` in the FPGA part def;
- "part def X": `allocate R to self;` in part def X, for every usage of it;
- "scenario S": `allocate R to S;` (one of the FPGA's perform usages), for
  every part S's steps are allocated to (`allocate S.step to path.perform;`).
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.markdown import escaped

SECTION = "6"
TABLE_STYLE = "TraceTable"  # sdd/word.py: 10 pt, narrow ID column, grouped
SELF = "self"
ALLOCATED = "allocated"
NONE = "*none*"
NOT_ALLOCATED = "*not allocated*"
NO_STEPS = "*not traced*: {scenario} has no steps"
LEAD = (
    "Each requirement is traced to the part usages it reaches: allocated to "
    "the part usage, to its part def (every usage), or to a scenario whose "
    "steps the part performs. A part usage is named by its path from {top}."
)
UNITS_HEADING = "| Part usage | Requirement |"
REQUIREMENTS_HEADING = "| Requirement | Part usage |"
DASHES = "|---|---|"
UNITS_CAPTION = "Software units of {top} to the requirements allocated to them."
REQUIREMENTS_CAPTION = "Requirements to the software units of {top}."
NO_REQUIREMENTS = (
    "{top} has no requirements yet: say where they are in ha.toml "
    "[requirements], then run `ha import-requirements`."
)


@dataclass(frozen=True)
class Usage:
    path: str  # from the top: A.B.PART
    definition: dict | None
    is_leaf: bool


@dataclass(frozen=True)
class Link:
    requirement: str  # its name
    path: str | None  # None: a scenario with no steps
    how: str


def traceability_markdown(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """Section 6's generated text, and its problems (requirements that reach
    no part usage)."""
    trace = Trace(model, top)
    if not trace.identifiers:
        return NO_REQUIREMENTS.format(top=escaped(top)), []
    blocks = [LEAD.format(top=escaped(top))]
    blocks += [trace.units_table(), trace.requirements_table()]
    return "\n\n".join(blocks), trace.problems()


class Trace:
    def __init__(self, model: _JsonModel, top: str):
        self.model = model
        self.top = top
        entries = model.requirements
        self.identifiers = {e.requirement["name"]: e.identifier for e in entries}
        self.usages = list(walk(model, top, ""))
        self.links = sorted(set(self.all_links()), key=link_order)

    # ------------------------------------------------------------ the links

    def all_links(self):
        top = definition_of(self.model, self.top) or {}
        yield from self.top_links(top)
        yield from self.part_def_links()

    def top_links(self, top: dict):
        performs = {perform["name"] for perform in top.get("performs", [])}
        allocations = top.get("allocations", [])
        for allocation in allocations:
            requirement, target = allocation["from"], allocation["to"]
            if requirement not in self.identifiers:
                continue
            if target in performs:
                yield from scenario_links(requirement, target, allocations)
            else:
                yield Link(requirement, target, ALLOCATED)

    def part_def_links(self):
        for usage in self.usages:
            definition = usage.definition or {}
            for allocation in definition.get("allocations", []):
                if self.is_own(allocation):
                    how = f"part def {definition['name']}"
                    yield Link(allocation["from"], usage.path, how)

    def is_own(self, allocation: dict) -> bool:
        return allocation["to"] == SELF and allocation["from"] in self.identifiers

    # ------------------------------------------------------------ 6.a

    def units_table(self) -> str:
        lines = [UNITS_HEADING, DASHES]
        for path in self.unit_paths():
            lines += self.unit_rows(path)
        return table_text(lines, UNITS_CAPTION.format(top=escaped(self.top)))

    def unit_paths(self) -> list[str]:
        """Every leaf part usage, and any part usage a requirement reaches."""
        paths = {usage.path for usage in self.usages if usage.is_leaf}
        paths |= {link.path for link in self.links if link.path}
        return sorted(paths, key=str.lower)

    def unit_rows(self, path: str) -> list[str]:
        found = {link.requirement for link in self.links if link.path == path}
        identifiers = sorted(self.identifiers[name] for name in found)
        if not identifiers:
            return [row(escaped(path), NONE)]
        rows = []
        for index, identifier in enumerate(identifiers):
            first = escaped(path) if index == 0 else ""
            rows.append(row(first, escaped(identifier)))
        return rows

    # ------------------------------------------------------------ 6.b

    def requirements_table(self) -> str:
        lines = [REQUIREMENTS_HEADING, DASHES]
        for requirement in self.identifiers:
            lines += self.requirement_rows(requirement)
        caption = REQUIREMENTS_CAPTION.format(top=escaped(self.top))
        return table_text(lines, caption)

    def requirement_rows(self, requirement: str) -> list[str]:
        identifier = escaped(self.identifiers[requirement])
        texts = []
        for link in self.links:
            if link.requirement == requirement and path_text(link) not in texts:
                texts.append(path_text(link))
        if not texts:
            return [row(identifier, NOT_ALLOCATED)]
        rows = []
        for index, text in enumerate(texts):
            first = identifier if index == 0 else ""
            rows.append(row(first, text))
        return rows

    # ------------------------------------------------------------ problems

    def problems(self) -> list[str]:
        found = []
        known = {usage.path for usage in self.usages}
        for requirement, identifier in self.identifiers.items():
            if not self.reaches_a_part(requirement):
                found.append(f"{SECTION}: {identifier} reaches no part usage")
        for link in self.links:
            if link.path and link.path not in known:
                identifier = self.identifiers[link.requirement]
                found.append(
                    f"{SECTION}: {identifier} is allocated to {link.path}, "
                    f"which is not a part usage of {self.top}"
                )
        return found

    def reaches_a_part(self, requirement: str) -> bool:
        return any(link.requirement == requirement and link.path for link in self.links)


# ---------------------------------------------------------------- the pieces


def walk(model: _JsonModel, sheet: str, prefix: str):
    """Every part usage under `sheet`, at any depth, with its path."""
    for part in (definition_of(model, sheet) or {}).get("parts", []):
        path = f"{prefix}{part['name']}"
        definition = definition_of(model, part.get("type", ""))
        is_leaf = not (definition or {}).get("parts")
        yield Usage(path, definition, is_leaf)
        if definition and not is_leaf:
            yield from walk(model, definition["name"], f"{path}.")


def definition_of(model: _JsonModel, name: str) -> dict | None:
    entry = model.defs.entry(name, kinds=("partDefs",)) if name else None
    return entry.definition if entry else None


def scenario_links(requirement: str, scenario: str, allocations: list[dict]):
    """The parts a scenario's steps are allocated to; none: one link with no part."""
    how = f"scenario {scenario}"
    reached = {
        part_of_step_target(allocation["to"])
        for allocation in allocations
        if allocation["from"].startswith(f"{scenario}.")
    }
    if not reached:
        yield Link(requirement, None, how)
    for path in reached:
        yield Link(requirement, path, how)


def part_of_step_target(target: str) -> str:
    """`A.B.PART.perform` -> `A.B.PART`; a bare `PART` stays."""
    names = target.split(".")
    return target if len(names) == 1 else ".".join(names[:-1])


def link_order(link: Link) -> tuple:
    return ((link.path or "").lower(), link.how)


def path_text(link: Link) -> str:
    if link.path:
        return escaped(link.path)
    return NO_STEPS.format(scenario=escaped(link.how.removeprefix("scenario ")))


def row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"


def table_text(lines: list[str], caption: str) -> str:
    lines += ["", f': {caption} {{custom-style="{TABLE_STYLE}"}}']
    return "\n".join(lines)

"""Requirements traceability, as the model says it (core/requirement_allocations.py
writes it): which part usages each requirement reaches. Moved out of the
SDD's section 6 (sdd/traceability.py, which adds the tables) so the process
rule requirement_002 reads the same links.

A requirement reaches a part usage three ways:

- "allocated": `allocate R to path;` in the FPGA part def;
- "part def X": `allocate R to self;` in part def X, for every usage of it;
- "scenario S": `allocate R to S;` (one of the FPGA's perform usages), for
  every part S's steps are allocated to (`allocate S.step to path.perform;`).
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.model import _JsonModel

SELF = "self"
ALLOCATED = "allocated"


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


class TraceLinks:
    """The requirements and the part usages each reaches, under `top`."""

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

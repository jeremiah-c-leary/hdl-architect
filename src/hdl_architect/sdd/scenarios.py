"""Section 4.2, Concept of execution (the user, 2026-12-15; the design's
doc/sdd/section_4-outline.md, its 4.2 part): how the part usages of the
FPGA work together, one scenario at a time.

The FPGA's scenarios, in the groups they are filed in (as HA 2's action list
shows them: core/action_groups.py, editor/static/actiontree.js), become the
headings (no table): each group a numbered heading, each scenario a
numbered heading "Scenario: <name>" (underscores as spaces) under it, in the
model's order. A group prints its package's `doc` when it has one; a
scenario prints its action def's `doc`. A scenario with no steps yet says
so, and the generator warns.

Section 4 is heading level 1, so 4.2 (level 2) leaves levels 3 to 6. A group
has its own heading down to level 5, so its scenarios fit at level 6; the
groups below that join their parent's heading ("buzzer: alarms"), and the
generator warns once.

Under each scenario with steps, its sequence diagram (drawing/sequence.py,
a copy of HA 2's, fully expanded), written as sdd_scenario_<perform>.svg;
each ◌ (nothing takes an item, or nothing sends what a step waits for) is
drawn and warned about: the reader sees the gap (the user, 2026-12-15).

Under a scenario's description, its Gherkin rows (core/gherkin.py) as a
table, Keyword / Context / Statement, before its sequence diagram
(docs/scenario-gherkin.md, section 5): the owner's intent, then how it is
done.

After the lead, a table maps the section (the user, 2026-12-15: the table
of contents stops at level 3, and the reader needs a map): every group and
scenario with its number, indented by depth.

Only the FPGA's scenarios: its sequence diagrams go inside the subsystems.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pathlib import Path

from hdl_architect.core.actions import ActionWalk, performed_as_dict
from hdl_architect.core.gherkin import gherkin_rows
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.resources import part_def
from hdl_architect.drawing.sequence import (
    gaps_of,
    placed_order,
    scene_of,
    sequence_svg,
)
from hdl_architect.sdd.markdown import described, escaped

SHEET_PACKAGE_SUFFIX = "Scenarios"  # as core/action_groups.py
SECTION = "4.2"
SECTION_LEVEL = 2  # "## 4.2 Concept of execution"
LAST_LEVEL = 6  # Markdown's deepest heading
LAST_GROUP_LEVEL = LAST_LEVEL - 1  # a group's scenarios go one deeper
JOINER = ": "
NO_STEPS = "\\[no steps yet\\]"
NOT_DRAWN = "\\[not drawn: walked before the sequence diagram\\]"
PICTURE_PREFIX = "sdd_scenario_"
LEAD = (
    "How the parts of {top} work together, one scenario at a time, in the "
    "groups the scenarios are filed in (as in HA 2's list of {top}'s "
    "actions)."
)
NO_SCENARIOS = "{top} has no scenarios yet."
MAP_HEADING = "| Section | Group or scenario |"
MAP_DASHES = "|" + "-" * 16 + "|" + "-" * 60 + "|"  # sets the widths (Pandoc)
MAP_CAPTION = ": The scenarios of {top}, by group (groups in bold)."
INDENT = "\u00a0" * 4  # a non-breaking space survives Pandoc and Word
GHERKIN_HEADING = "| Keyword | Context | Statement |"
GHERKIN_DASHES = "|" + "-" * 10 + "|" + "-" * 24 + "|" + "-" * 52 + "|"
GHERKIN_CAPTION = ": The Gherkin of {title}."
INTERNAL_CONTEXT = "{top} (internal)"


@dataclass
class Scenario:
    """A perform usage of the sheet and the action def it is of."""

    perform: str
    definition: dict


@dataclass
class Group:
    """A group package: its name, its `doc`, what is filed in it."""

    name: str
    doc: str = ""
    groups: list[Group] = field(default_factory=list)
    scenarios: list[Scenario] = field(default_factory=list)


# ---------------------------------------------------------------- the tree


def scenario_tree(model: _JsonModel, top: str) -> Group:
    """The top's scenarios in their groups; those filed nowhere (or in
    another file) at the root, after the groups, as HA 2 lists them."""
    _, sheet, package_name, _ = model.defs.get(top)
    file_package = model.packages[package_name][0]
    unfiled = performs_by_definition(sheet)
    own = own_package(file_package, sheet["name"]) or {}
    root = group_of(own, unfiled)
    root.scenarios += left_scenarios(model, unfiled, package_name)
    return root


def performs_by_definition(sheet: dict) -> dict[str, list[str]]:
    """The sheet's perform usages, by the short name of their action def,
    in the sheet's order."""
    found: dict[str, list[str]] = {}
    for perform in sheet.get("performs", []):
        found.setdefault(short(perform["type"]), []).append(perform["name"])
    return found


def own_package(file_package: dict, sheet: str) -> dict | None:
    name = f"{sheet}{SHEET_PACKAGE_SUFFIX}"
    for inner in file_package.get("packages", []):
        if inner["name"] == name:
            return inner
    return None


def group_of(package: dict, unfiled: dict[str, list[str]]) -> Group:
    group = Group(package.get("name", ""), (package.get("doc") or "").strip())
    group.groups = [group_of(inner, unfiled) for inner in package.get("packages", [])]
    group.scenarios = filed_scenarios(package, unfiled)
    return group


def filed_scenarios(package: dict, unfiled: dict[str, list[str]]) -> list[Scenario]:
    """The sheet's scenarios whose action defs are filed in `package`, in
    the package's order (taken out of `unfiled`)."""
    found = []
    for definition in package.get("actionDefs", []):
        for perform in unfiled.pop(definition["name"], []):
            found.append(Scenario(perform, definition))
    return found


def left_scenarios(
    model: _JsonModel, unfiled: dict[str, list[str]], package_name: str
) -> list[Scenario]:
    """What no group holds: those of the sheet's own file first, then those
    whose action defs are in other files."""
    left = []
    for name, performs in unfiled.items():
        entry = model.defs.get(name)
        definition = entry[1] if entry else {"name": name}
        in_file = bool(entry) and entry[2] == package_name
        left += [(not in_file, Scenario(perform, definition)) for perform in performs]
    return [scenario for _, scenario in sorted(left, key=lambda pair: pair[0])]


def short(name: str) -> str:
    return name.split("::")[-1]


# ---------------------------------------------------------------- the text


class ScenarioSection:
    """4.2's generated text and the problems found on the way."""

    def __init__(self, model: _JsonModel, top: str, out: Path):
        self.model = model
        self.top = top
        self.out = out
        self.tree = scenario_tree(model, top)
        self.walked = walked_scenarios(model, top)
        self.pictures: set[str] = set()
        self.problems: list[str] = []
        self.joined_warned = False
        self.rows: list[str] = []  # the map, filled as the headings are made

    def markdown(self) -> str:
        lead = LEAD.format(top=escaped(self.top))
        if not has_scenarios(self.tree):
            self.problems.append(
                f"{SECTION}: {self.top} has no scenarios yet (HA 2's action list)"
            )
            return "\n\n".join([lead, NO_SCENARIOS.format(top=escaped(self.top))])
        blocks = self.children(self.tree, SECTION_LEVEL + 1, SECTION)
        return "\n\n".join([lead, self.map_table(), *blocks])

    def map_table(self) -> str:
        """The map of the section (the user, 2026-12-15: "I do not have a
        map"): every group and scenario, numbered as its heading, indented
        by depth; groups in bold."""
        caption = MAP_CAPTION.format(top=escaped(self.top))
        return "\n".join([MAP_HEADING, MAP_DASHES, *self.rows, "", caption])

    def add_row(self, number: str, title: str, is_group: bool) -> None:
        depth = number.count(".") - SECTION.count(".") - 1
        text = f"**{escaped(title)}**" if is_group else escaped(title)
        self.rows.append(f"| {number} | {INDENT * depth}{text} |")

    def children(self, group: Group, level: int, number: str) -> list[str]:
        """The headings under `group`: its groups, then its scenarios,
        numbered on from `number` at heading `level`."""
        entries = self.entries_of(group, level)
        blocks = []
        for index, (kind, item) in enumerate(entries, start=1):
            child = f"{number}.{index}"
            if kind == "group":
                blocks += self.group_blocks(item, level, child)
            else:
                blocks += self.scenario_blocks(item, level, child)
        return blocks

    def entries_of(self, group: Group, level: int) -> list[tuple[str, object]]:
        """The groups (joined when they would be too deep), then the
        scenarios."""
        if level >= LAST_GROUP_LEVEL:
            groups = self.joined_groups(group)
        else:
            groups = [(inner.name, inner) for inner in group.groups]
        named = [("group", pair) for pair in groups]
        return named + [("scenario", scenario) for scenario in group.scenarios]

    def joined_groups(self, group: Group) -> list[tuple[str, Group]]:
        """`group`'s groups, at the last level a group heading can have:
        each with every group below it, named by its path ("buzzer: alarms"),
        with only its own scenarios."""
        joined = []
        for inner in group.groups:
            joined += flattened(inner, inner.name)
        if any(inner.groups for inner in group.groups) and not self.joined_warned:
            self.joined_warned = True
            self.problems.append(
                f"{SECTION}: {self.top}'s scenario groups are deeper than the "
                "SDD's headings: the deepest groups join their parent's heading"
            )
        return joined

    def group_blocks(self, pair: tuple[str, Group], level: int, number: str) -> list:
        name, group = pair
        self.add_row(number, name, is_group=True)
        blocks = [heading(level, number, name)]
        if group.doc:
            blocks.append(described(group.doc))
        return blocks + self.children(group, level + 1, number)

    def scenario_blocks(self, scenario: Scenario, level: int, number: str) -> list:
        definition = scenario.definition
        title = readable(definition["name"])
        self.add_row(number, title, is_group=False)
        blocks = [heading(level, number, f"Scenario: {title}")]
        doc = (definition.get("doc") or "").strip()
        if doc:
            blocks.append(described(doc))
        rows = gherkin_rows(definition)
        if rows:
            blocks.append(self.gherkin_table(rows, title))
        has_steps = bool(definition.get("actions"))
        if not has_steps:
            blocks.append(NO_STEPS)
        else:
            blocks.append(self.diagram(scenario.perform, title))
        # no description or no steps: the rules scenario_001 and scenario_002
        return blocks

    def gherkin_table(self, rows: list[dict], title: str) -> str:
        """The scenario's rows, in order: what it is for (the walk below
        shows how)."""
        lines = [GHERKIN_HEADING, GHERKIN_DASHES]
        lines += [self.gherkin_line(row) for row in rows]
        caption = GHERKIN_CAPTION.format(title=escaped(title))
        return "\n".join([*lines, "", caption])

    def gherkin_line(self, row: dict) -> str:
        cells = [row["keyword"], self.context_text(row["context"]), row["statement"]]
        return "| " + " | ".join(escaped(cell) for cell in cells) + " |"

    def context_text(self, context: str | None) -> str:
        """A port as the row names it; the FPGA itself; nothing (a Given)."""
        if context is None:
            return ""
        if context == "":
            return INTERNAL_CONTEXT.format(top=self.top)
        return context

    def diagram(self, perform: str, title: str) -> str:
        """The scenario's sequence diagram, written into `out`; a note when
        it was walked the older way (items, not the sequence diagram)."""
        action = self.walked.get(perform)
        if action is None or not action["tree"]:
            self.problems.append(
                f"{SECTION}: scenario {title} was not walked in the sequence "
                "diagram: walk it again there to draw it"
            )
            return NOT_DRAWN
        name = picture_name(perform)
        svg = sequence_svg(self.model, self.top, action)
        (self.out / name).write_text(svg, encoding="utf-8")
        self.pictures.add(name)
        self.warn_gaps(title, action)
        return f"![Sequence diagram of {escaped(title)}.]({name})"

    def warn_gaps(self, title: str, action: dict) -> None:
        placed = placed_order(self.model, self.top, action["name"])
        for gap in gaps_of(scene_of(action, placed)):
            self.problems.append(f"{SECTION}: scenario {title}: {gap}")


def flattened(group: Group, name: str) -> list[tuple[str, Group]]:
    """`group` (when it holds scenarios or nothing at all), then every group
    below it, each named by its path."""
    own = Group(group.name, group.doc, [], group.scenarios)
    found = [(name, own)] if group.scenarios or not group.groups else []
    for inner in group.groups:
        found += flattened(inner, f"{name}{JOINER}{inner.name}")
    return found


def has_scenarios(group: Group) -> bool:
    return bool(group.scenarios) or any(has_scenarios(inner) for inner in group.groups)


def heading(level: int, number: str, title: str) -> str:
    return f"{'#' * level} {number} {escaped(title)}"


def readable(name: str) -> str:
    """ "software_arms_motors" -> "software arms motors" (as HA 2)."""
    return name.replace("_", " ")


def walked_scenarios(model: _JsonModel, top: str) -> dict[str, dict]:
    """Each of the top's performed actions, as GET /api/actions sends it
    (with its tree when it was walked in the sequence diagram)."""
    walk = ActionWalk(model)
    owner = part_def(model, top)
    found = {}
    for perform in owner.get("performs", []):
        found[perform["name"]] = performed_as_dict(walk.performed(owner, perform))
    return found


def picture_name(perform: str) -> str:
    return f"{PICTURE_PREFIX}{perform}.svg"


def remove_old_pictures(out: Path, keep: set[str]) -> None:
    """A scenario renamed or emptied leaves no picture behind."""
    for picture in out.glob(f"{PICTURE_PREFIX}*.svg"):
        if picture.name not in keep:
            picture.unlink()


def scenarios_markdown(model: _JsonModel, top: str, out: Path) -> tuple[str, list[str]]:
    """4.2's generated text (its pictures written into `out`), and its
    problems."""
    section = ScenarioSection(model, top, out)
    text = section.markdown()
    remove_old_pictures(out, section.pictures)
    return text, section.problems

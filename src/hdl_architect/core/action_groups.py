"""Groups of actions: filing a design's scenarios in a tree (HA 2's Actions
window, decided with the user 2026-11-29).

A scenario is an action the sheet performs (`perform action
software_arms_motors : Software_arms_motors;`), described by its composed
action def. The user's outline (1.0 Status and control, 1.1 External
indicators, ...) is a filing of those action defs, not a breakdown: nobody
performs "1.0". So a group is a SysML package (schema 0.12), and filing an
action moves its action def there.

Each sheet files in a package of its own, `<sheet>Scenarios`, inside the
file's package (the user, 2026-12-12: "each subsystem should be allowed to
define their own hierarchy of scenarios"), so a subsystem in the FPGA's file
does not see the FPGA's groups:

    package DroneControlFPGASys {
        package DroneControlFPGAScenarios {
            package 'Status and control' {
                package 'External indicators' {
                    action def Software_enables_buzzer;
                }
            }
        }
        package EXTERNALCOMMUNICATIONSUBSYSTEMScenarios { ... }
        part def DroneControlFPGA {
            perform action software_enables_buzzer : Software_enables_buzzer;
        }
    }

A sheet with no groups may copy another sheet's groups, once, empty (the
user: "remove what they do not want instead of possibly recreating the same
structure"). Groups made before this, straight in the file's package, are
shared by every sheet in the file; a sheet can take them as its own.

The perform usage stays on the part def (a feature cannot move to a
package). The numbers (1.0, 1.1, 1.3.2) come from the packages' order and are
not stored. A group is named by its path from the file's package: a list of
names, [] for the file's package itself ("not grouped").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.scenario_gherkin import set_gherkin
from hdl_architect.core.ops import (
    NAME_RE,
    Model,
    OpError,
    Result,
    rename_def,
    set_doc,
    short,
)

# The schema version that has packages inside packages.
GROUPS_SCHEMA_VERSION = "0.12"
# What a scenario's Properties… may change (set_action_properties).
PROPERTIES = ("name", "doc", "group", "gherkin")
# A sheet's own package for its groups: `<sheet>Scenarios`.
SHEET_PACKAGE_SUFFIX = "Scenarios"
# What a group may hold, moved up a level when the group is deleted.
GROUP_CONTENTS = ("attributeDefs", "itemDefs", "partDefs", "actionDefs", "packages")
UNREADABLE = re.compile(r"['\\\n\r]")


@dataclass
class Filing:
    """The sheet whose actions are filed, its file's package and the name
    of the sheet's own package for its groups."""

    file: str
    package: dict  # the file's package
    owner: dict  # the sheet's part def
    name: str  # the sheet's package: `<sheet>Scenarios`


def filing_of(model: Model, sheet: str) -> Filing:
    file, _, owner = model.part_def(sheet)
    return Filing(
        file, model.docs[file]["package"], owner, sheet_package_name(owner["name"])
    )


def sheet_package_name(sheet: str) -> str:
    return f"{short(sheet)}{SHEET_PACKAGE_SUFFIX}"


def sheet_package(filing: Filing, make: bool = False) -> dict | None:
    """The sheet's own package; made (last in the file's package) if asked."""
    for inner in filing.package.get("packages", []):
        if inner["name"] == filing.name:
            return inner
    if not make:
        return None
    made = {"name": filing.name}
    filing.package.setdefault("packages", []).append(made)
    return made


# ---------------------------------------------------------------- finding groups


def group_at(filing: Filing, path: list, make: bool = False) -> dict:
    """The package at a path of group names; [] is the sheet's own package
    (made if `make`)."""
    check_path(path)
    package = sheet_package(filing, make)
    if package is None:
        raise OpError("not_found", f"{filing.owner['name']} has no groups")
    for name in path:
        package = child_group(package, name)
    return package


def check_path(path) -> None:
    if not isinstance(path, list) or not all(isinstance(n, str) for n in path):
        raise OpError("bad_request", "a group is a list of names, [] for none")


def child_group(package: dict, name: str) -> dict:
    for inner in package.get("packages", []):
        if inner["name"] == name:
            return inner
    raise OpError("not_found", f"{package['name']} has no group {name}")


def parent_and_group(filing: Filing, path: list) -> tuple[dict, dict]:
    check_path(path)
    if not path:
        raise OpError("bad_request", "say which group")
    parent = group_at(filing, path[:-1])
    return parent, child_group(parent, path[-1])


def home_of(package: dict, definition: dict) -> dict | None:
    """The package (the file's or a group) that holds an action def."""
    if any(d is definition for d in package.get("actionDefs", [])):
        return package
    for inner in package.get("packages", []):
        found = home_of(inner, definition)
        if found is not None:
            return found
    return None


# ---------------------------------------------------------------- groups


def add_action_group(model: Model, sheet: str, where: dict) -> Result:
    """A new group in `where["parent"]` ([] for the top level), named
    `where["name"]`, at `where["index"]` among its groups (else last)."""
    filing = filing_of(model, sheet)
    parent = group_at(filing, where["parent"], make=not where["parent"])
    name = checked_group_name(where["name"])
    check_free(parent, name)
    groups = parent.setdefault("packages", [])
    groups.insert(clamped(where.get("index"), len(groups)), {"name": name})
    uses_groups(model, filing)
    return Result([], data={"group": where["parent"] + [name]})


def checked_group_name(name) -> str:
    """A group's name is readable text (`package 'Status and control'`)."""
    text = name.strip() if isinstance(name, str) else ""
    if not text or UNREADABLE.search(text) or "::" in text:
        raise OpError(
            "bad_name",
            "A group needs a name, without quotes, backslashes, :: or line breaks.",
        )
    return text


def check_free(parent: dict, name: str) -> None:
    if any(inner["name"] == name for inner in parent.get("packages", [])):
        raise OpError("exists", f"{parent['name']} already has a group {name}")


def clamped(index, length: int) -> int:
    """A position to insert at: 0 to length; none (or past the end) is last."""
    if not isinstance(index, int) or index > length:
        return length
    return max(index, 0)


def uses_groups(model: Model, filing: Filing) -> None:
    """A file with groups is schema 0.12 at least."""
    doc = model.docs[filing.file]
    if version_of(doc["schemaVersion"]) < version_of(GROUPS_SCHEMA_VERSION):
        doc["schemaVersion"] = GROUPS_SCHEMA_VERSION


def version_of(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))


def rename_action_group(model: Model, sheet: str, path: list, name: str) -> Result:
    filing = filing_of(model, sheet)
    parent, group = parent_and_group(filing, path)
    name = checked_group_name(name)
    if name == group["name"]:
        return Result([])
    check_free(parent, name)
    group["name"] = name
    model.reindex()
    return Result([])


def set_action_group_properties(
    model: Model, sheet: str, path: list, properties: dict
) -> Result:
    """Properties… of a scenario group (slice 3 of SDD 4.2, 2026-12-15): its
    name and its description (the group package's doc, printed under the
    group's heading in the SDD; empty removes it). Each is changed only if
    given."""
    filing = filing_of(model, sheet)
    _, group = parent_and_group(filing, path)
    if "doc" in properties:
        set_group_doc(group, properties["doc"])
    name = properties.get("name")
    if name is not None:
        rename_action_group(model, sheet, path, name)
    return Result([], data={"group": [*path[:-1], group["name"]]})


def set_group_doc(group: dict, text: str | None) -> None:
    """Each line trimmed, as set_doc does; empty removes the doc."""
    lines = (line.strip() for line in (text or "").split("\n"))
    trimmed = "\n".join(lines).strip()
    if trimmed:
        group["doc"] = trimmed
    else:
        group.pop("doc", None)


def delete_action_group(model: Model, sheet: str, path: list) -> Result:
    """The group goes with everything under it (the user, 2026-12-12): its
    groups, and the scenarios filed in them, as Delete on a scenario does:
    the sheet no longer performs it, and its action def goes unless
    something else performs it or has a step of it (then it moves up a
    level, kept). Anything else a group holds moves up a level too."""
    filing = filing_of(model, sheet)
    parent, group = parent_and_group(filing, path)
    doomed = all_in(group, "actionDefs")
    notes = []
    for perform in performs_of(model, filing, doomed):
        notes += action_ops.delete_perform(model, sheet, perform).notes
    kept = [d for d in doomed if is_used_outside(model, d, doomed)]
    parent["packages"].remove(group)
    action_ops.drop_if_empty(parent, "packages")
    move_up(parent, "actionDefs", kept)
    for key in ("attributeDefs", "itemDefs", "partDefs"):
        move_up(parent, key, all_in(group, key))
    model.reindex()
    gone = len(doomed) - len(kept)
    notes.append(f"Deleted group {group['name']} and {gone} action def(s) in it.")
    notes += [f"{d['name']} is used elsewhere: kept, a level up." for d in kept]
    return Result([], notes)


def all_in(group: dict, key: str) -> list[dict]:
    """What a group and its groups hold under `key`."""
    inner = [each for g in group.get("packages", []) for each in all_in(g, key)]
    return group.get(key, []) + inner


def performs_of(model: Model, filing: Filing, definitions: list[dict]) -> list[str]:
    """The sheet's perform usages of these action defs."""
    return [
        perform["name"]
        for perform in filing.owner.get("performs", [])
        if any(model.means(perform["type"], d, filing.owner) for d in definitions)
    ]


def is_used_outside(model: Model, definition: dict, doomed: list[dict]) -> bool:
    """Whether a part def performs it, or an action def that stays has a step
    of it."""
    for _, _, owner in model.part_defs.values():
        if performs_it(model, owner, definition):
            return True
    for _, _, action in model.action_defs.values():
        if all(action is not d for d in doomed):
            if has_step_of(model, action, definition):
                return True
    return False


def move_up(parent: dict, key: str, moved: list[dict]) -> None:
    if moved:
        parent.setdefault(key, []).extend(moved)


def move_action_group(model: Model, sheet: str, path: list, to: dict) -> Result:
    """Move a group to `to["parent"]` at `to["index"]` among its groups: up,
    down, in a level (Tab) or out (Shift+Tab)."""
    filing = filing_of(model, sheet)
    parent, group = parent_and_group(filing, path)
    target_path = to["parent"]
    if target_path[: len(path)] == path:
        raise OpError("bad_request", "a group cannot go inside itself")
    target = group_at(filing, target_path)
    if target is not parent:
        check_free(target, group["name"])
    parent["packages"].remove(group)
    groups = target.setdefault("packages", [])
    groups.insert(clamped(to.get("index"), len(groups)), group)
    action_ops.drop_if_empty(parent, "packages")
    model.reindex()
    return Result([], data={"group": target_path + [group["name"]]})


# ---------------------------------------------------------------- actions


def file_action(model: Model, sheet: str, perform: str, to: dict) -> Result:
    """File the action the sheet performs as `perform` in group `to["group"]`
    ([]: not grouped), at `to["index"]` among the sheet's actions there (else
    last): its action def moves to that package."""
    filing = filing_of(model, sheet)
    definition = performed_def(model, filing, perform)
    home = home_of(filing.package, definition) or owned_by(filing.owner, definition)
    if home is None:
        raise OpError(
            "other_file",
            f"{definition['name']} is in another file: only the sheet's own "
            "actions can be filed",
        )
    target = group_at(filing, to["group"], make=True)
    home["actionDefs"].remove(definition)
    action_ops.drop_if_empty(home, "actionDefs")
    insert_action(target, definition, sheet_actions_position(filing, target, to))
    model.reindex()
    return Result([])


def performed_def(model: Model, filing: Filing, perform: str) -> dict:
    the_perform = action_ops.find_perform(filing.owner, perform)
    return action_ops.action_def(model, the_perform["type"], filing.owner)[2]


def owned_by(owner: dict, definition: dict) -> dict | None:
    """The sheet's part def, if it owns the action def (0.13): filing moves
    it out, into the group's package."""
    if any(owned is definition for owned in owner.get("actionDefs", [])):
        return owner
    return None


def sheet_actions_position(filing: Filing, target: dict, to: dict) -> int:
    """Where in the package's action defs the `index`-th of the sheet's
    actions there is (the package also holds the steps' action defs)."""
    performed = {short(perform["type"]) for perform in filing.owner.get("performs", [])}
    definitions = target.get("actionDefs", [])
    positions = [at for at, d in enumerate(definitions) if d["name"] in performed]
    index = to.get("index")
    if not isinstance(index, int) or index >= len(positions):
        return len(definitions)
    return positions[max(index, 0)]


def insert_action(target: dict, definition: dict, at: int) -> None:
    target.setdefault("actionDefs", []).insert(at, definition)


def delete_action(model: Model, sheet: str, perform: str) -> Result:
    """The sheet no longer performs it; its action def goes too, unless
    something else performs it or uses it as a step."""
    filing = filing_of(model, sheet)
    definition = performed_def(model, filing, perform)
    notes = action_ops.delete_perform(model, sheet, perform).notes
    if is_used(model, definition):
        return Result([], notes + [f"{definition['name']} is used elsewhere: kept."])
    home = model.action_defs[model.qualified_of(definition)][1]
    home["actionDefs"].remove(definition)
    action_ops.drop_if_empty(home, "actionDefs")
    model.reindex()
    return Result([], notes + [f"Deleted action def {definition['name']}."])


def is_used(model: Model, definition: dict) -> bool:
    """Whether any part def performs the action def, or any action def has a
    step of it."""
    for _, _, owner in model.part_defs.values():
        if performs_it(model, owner, definition):
            return True
    for _, _, action in model.action_defs.values():
        if has_step_of(model, action, definition):
            return True
    return False


def performs_it(model: Model, owner: dict, definition: dict) -> bool:
    performs = owner.get("performs", [])
    return any(model.means(p["type"], definition, owner) for p in performs)


def has_step_of(model: Model, action: dict, definition: dict) -> bool:
    steps = action.get("actions", [])
    return any(model.means(s.get("type"), definition, action) for s in steps)


def add_action(model: Model, sheet: str, spec: dict) -> Result:
    """A new scenario: the sheet performs a new action def named from
    `spec["name"]` (readable text: "Software arms motors" ->
    `Software_arms_motors`), filed in group `spec["group"]` ([] or absent:
    not grouped)."""
    filing = filing_of(model, sheet)
    group = spec.get("group") or []
    if group:
        group_at(filing, group)  # refused before anything changes
    action_name = identifier_of(spec["name"])
    added = action_ops.add_perform(model, sheet, action_name, owned=False)
    definition = model.action_defs[action_name][2]
    target = group_at(filing, group, make=True)
    filing.package["actionDefs"].remove(definition)
    action_ops.drop_if_empty(filing.package, "actionDefs")
    insert_action(target, definition, len(target.get("actionDefs", [])))
    uses_groups(model, filing)
    model.reindex()
    notes = filed_notes(model, added.notes, action_name, target)
    return Result([], notes, data={"perform": added.data["name"]})


def filed_notes(model: Model, notes: list[str], action_name: str, target: dict):
    """add_perform's notes, its "New action def … in package …" naming the
    package the scenario is filed in, not the one it was first made in (the
    button LED trial, 2026-12-20: two packages named for one action def)."""
    made = f"New action def {action_name} in package "
    where = model.package_name.get(id(target))
    kept = [note for note in notes if not note.startswith(made)]
    return kept + ([f"{made}{where}."] if where else [])


def set_action_properties(
    model: Model, sheet: str, perform: str, properties: dict
) -> Result:
    """Properties… of a scenario the sheet performs: its name (readable text;
    the action def's identifier is made from it: "Software arms motors" ->
    `Software_arms_motors`), its description (the action def's doc), its
    group (a list of names) and its Gherkin rows (scenario_gherkin's
    set_gherkin). Each is changed only if given."""
    filing = filing_of(model, sheet)
    definition = performed_def(model, filing, perform)
    notes = []
    if properties.get("gherkin") is not None:
        set_gherkin(model, sheet, perform, properties["gherkin"])
    if properties.get("name") is not None:
        new_name = identifier_of(properties["name"])
        notes += rename_def(model, definition["name"], new_name).notes
    if "doc" in properties:
        set_doc(model, definition["name"], None, properties["doc"])
    if properties.get("group") is not None:
        file_action(model, sheet, perform, {"group": properties["group"]})
    model.reindex()
    return Result([], notes, data={"action": definition["name"]})


# -------------------------------------------------------- another sheet's groups


def copy_action_groups(model: Model, sheet: str, source: str) -> Result:
    """The sheet, with no groups yet, gets a copy of `source`'s groups:
    their names and order, empty. From then on each sheet's are its own."""
    filing = filing_of(model, sheet)
    own = sheet_package(filing)
    if own is not None and own.get("packages"):
        raise OpError("has_groups", f"{sheet} has groups already")
    origin = sheet_package(filing_of(model, source))
    if origin is None or not origin.get("packages"):
        raise OpError("no_groups", f"{source} has no groups to copy")
    target = sheet_package(filing, make=True)
    target["packages"] = [empty_copy(group) for group in origin["packages"]]
    uses_groups(model, filing)
    model.reindex()
    return Result([], [f"Copied {source}'s groups to {sheet}."])


def empty_copy(group: dict) -> dict:
    """A group's name and its groups, without what is filed in them."""
    copied = {"name": group["name"]}
    inner = [empty_copy(each) for each in group.get("packages", [])]
    if inner:
        copied["packages"] = inner
    return copied


def shared_groups(model: Model, filing: Filing) -> list[dict]:
    """Groups made straight in the file's package (before each sheet had
    its own): shared by every sheet in the file."""
    return [
        group
        for group in filing.package.get("packages", [])
        if not is_sheet_package(model, group)
    ]


def is_sheet_package(model: Model, package: dict) -> bool:
    name = package["name"]
    if not name.endswith(SHEET_PACKAGE_SUFFIX):
        return False
    return name[: -len(SHEET_PACKAGE_SUFFIX)] in model.part_defs


def take_shared_groups(model: Model, sheet: str) -> Result:
    """The file's shared groups, and what is filed in them, become the
    sheet's own (after any it has)."""
    filing = filing_of(model, sheet)
    shared = shared_groups(model, filing)
    if not shared:
        raise OpError("no_groups", "this file has no shared groups")
    target = sheet_package(filing, make=True)
    taken = {group["name"] for group in target.get("packages", [])}
    clash = [group["name"] for group in shared if group["name"] in taken]
    if clash:
        raise OpError(
            "exists",
            f"{sheet} already has a group {clash[0]}: rename one first",
        )
    for group in shared:
        filing.package["packages"].remove(group)
    target.setdefault("packages", []).extend(shared)
    model.reindex()
    names = ", ".join(group["name"] for group in shared)
    return Result([], [f"{sheet} now files in: {names}."])


def identifier_of(text: str) -> str:
    """ "Software arms motors" -> `Software_arms_motors`: words joined by `_`,
    other characters dropped."""
    words = re.findall(r"[A-Za-z0-9]+", text or "")
    name = "_".join(words)
    if not NAME_RE.match(name) or not name[:1].isalpha():
        raise OpError("bad_name", f'"{text}" does not make a name: start with a letter')
    return name


# name -> (call, required arguments, optional arguments), as ops.OPERATIONS.
GROUP_OPERATIONS = {
    "add_action_group": (
        lambda m, a: add_action_group(
            m,
            a["sheet"],
            {"parent": a["parent"], "name": a["name"], "index": a.get("index")},
        ),
        ["sheet", "parent", "name"],
        ["index"],
    ),
    "rename_action_group": (
        lambda m, a: rename_action_group(m, a["sheet"], a["group"], a["name"]),
        ["sheet", "group", "name"],
        [],
    ),
    "set_action_group_properties": (
        lambda m, a: set_action_group_properties(
            m,
            a["sheet"],
            a["group"],
            {key: a[key] for key in ("name", "doc") if key in a},
        ),
        ["sheet", "group"],
        ["name", "doc"],
    ),
    "delete_action_group": (
        lambda m, a: delete_action_group(m, a["sheet"], a["group"]),
        ["sheet", "group"],
        [],
    ),
    "move_action_group": (
        lambda m, a: move_action_group(
            m,
            a["sheet"],
            a["group"],
            {"parent": a["parent"], "index": a.get("index")},
        ),
        ["sheet", "group", "parent"],
        ["index"],
    ),
    "file_action": (
        lambda m, a: file_action(
            m, a["sheet"], a["perform"], {"group": a["group"], "index": a.get("index")}
        ),
        ["sheet", "perform", "group"],
        ["index"],
    ),
    "delete_action": (
        lambda m, a: delete_action(m, a["sheet"], a["perform"]),
        ["sheet", "perform"],
        [],
    ),
    "add_action": (
        lambda m, a: add_action(
            m, a["sheet"], {"name": a["name"], "group": a.get("group")}
        ),
        ["sheet", "name"],
        ["group"],
    ),
    "set_action_properties": (
        lambda m, a: set_action_properties(
            m,
            a["sheet"],
            a["perform"],
            {key: a[key] for key in PROPERTIES if key in a},
        ),
        ["sheet", "perform"],
        list(PROPERTIES),
    ),
    "copy_action_groups": (
        lambda m, a: copy_action_groups(m, a["sheet"], a["source"]),
        ["sheet", "source"],
        [],
    ),
    "take_shared_groups": (
        lambda m, a: take_shared_groups(m, a["sheet"]),
        ["sheet"],
        [],
    ),
}

GROUP_OPERATIONS = {
    name: (action_ops.tracked(call), required, optional)
    for name, (call, required, optional) in GROUP_OPERATIONS.items()
}

"""
hdl_architect.core.def_report - what HA 2's Package window shows (the user,
2026-12-05): every package and every definition, where it is (its level:
Library, IP, Design), who uses it, what is wrong with where it is, and
where it may move to.

    {"packages": [{"qualified", "file", "level"}],
     "definitions": [{"qualified", "name", "kind", "package", "owner",
                      "file", "level", "generals", "usedBy", "problems",
                      "targets", "noTargets"}]}

Where a definition may move (core/def_refs.move_def does the moving):

    used by an IP       only into that IP's own packages (an IP never
                        imports a design, nor another IP); used by two
                        IPs: nowhere yet (a shared library, not set up)
    uses a design's     not into an IP
    the library's, a part def, an owned action def: does not move
"""

from __future__ import annotations

from pathlib import PurePath

from hdl_architect.core.def_refs import (
    MOVABLE_KINDS,
    all_packages,
    is_fpga,
    is_library_file,
    meanings,
    other_roles,
    typed_usages,
)
from hdl_architect.core.interface_standard_ops import (
    model_standard_defs,
    standard_problems,
    standard_values,
)
from hdl_architect.core.names import Entry, owner_of
from hdl_architect.core.ops import Model


def definitions_report(model: Model, level_of) -> dict:
    """`level_of(file)`: "Library", "IP" or "Design"."""
    uses = meanings(model)
    packages = [
        package_row(model, fid, package, level_of)
        for fid, package in all_packages(model)
    ]
    rows = [
        definition_row(model, entry, uses, level_of) for entry in model.names.entries()
    ]
    by_qualified = {row["qualified"]: row for row in rows}
    shared = shared_component_parts(model, uses)
    standards = model_standard_defs(model)
    for entry in model.names.entries():
        row = by_qualified[entry.qualified]
        row["problems"] = problems_of(model, entry, row, by_qualified)
        row["problems"] += shared.get(id(entry.definition), [])
        row["standard"] = entry.definition["name"] in standards
        if row["standard"] and row["level"] != "Library":
            values = standard_values(entry.definition["name"], standards)
            row["problems"] += standard_problems(values)
        row["deletable"] = is_deletable(entry, row)
        if row["standard"]:
            row["deletable"] = (
                row["level"] != "Library" and row["name"] != "InterfaceStandard"
            )
        row["unused"] = row["deletable"] and all(
            not each["usedBy"] for each in roles_of(row, by_qualified)
        )
        row["targets"], row["noTargets"] = targets_of(row, rows, packages)
    return {"packages": packages, "definitions": rows}


def package_row(model: Model, fid: str, package: dict, level_of) -> dict:
    """A package; `parent`: the package it is in (None for a file's own)."""
    qualified = model.package_name[id(package)]
    root = model.docs[fid]["package"]
    return {
        "qualified": qualified,
        "parent": None if package is root else owner_of(qualified),
        "file": fid,
        "level": level_of(fid),
    }


def definition_row(model: Model, entry: Entry, uses, level_of) -> dict:
    definition = entry.definition
    used_by = [
        user_of(model, site, level_of)
        for site, meant in uses
        if meant is definition and is_a_use(site, definition)
    ]
    row = {
        "qualified": entry.qualified,
        "name": entry.name,
        "kind": entry.kind,
        "package": home_of(entry),
        "owner": entry.owner,
        "file": entry.file,
        "level": level_of(entry.file),
        "generals": generals_of(model, entry, uses),
        "uses": used_levels(model, entry, uses, level_of),
        "usedBy": used_by,
        "otherRoles": [other.qualified for other in other_roles(model, entry)],
        "roleOf": role_of(model, entry),
    }
    return row


def role_of(model: Model, entry: Entry) -> str | None:
    """For a port def's other role: the driving role it is conjugateOf
    (qualified), so the tree can show the pair together."""
    mirror_of = entry.definition.get("conjugateOf")
    if entry.kind != "portDefs" or not mirror_of:
        return None
    for other in other_roles(model, entry):
        if model.means(mirror_of, other.definition, entry.definition):
            return other.qualified
    return None


def is_a_use(site, definition: dict) -> bool:
    """Not its own reference, nor its other role's link to it (a pair of
    roles is one interface)."""
    return site.inside is not definition and site.key != "conjugateOf"


def home_of(entry: Entry) -> str:
    """The package it is in (an owned action def: its part def's)."""
    return owner_of(entry.owner) if entry.owner else owner_of(entry.qualified)


def user_of(model: Model, site, level_of) -> dict:
    """Where a reference is: "XbarM2Ip::XbarM2.fwd", "Top (import)"."""
    return {
        "where": where_text(model, site),
        "file": site.fid,
        "level": level_of(site.fid),
    }


def where_text(model: Model, site) -> str:
    if site.is_import:
        return f"{site.root['name']} (import)"
    owner = model.qualified_of(site.inside) or site.inside["name"]
    if isinstance(site.holder, list):
        return f"{owner} (specializes it)"
    return f"{owner}.{usage_name(site)}"


def usage_name(site) -> str:
    """The usage's name; for metadata (which has none), the usage it is on:
    "Barometer.FPGA" for `@UM10204` on Barometer's port FPGA."""
    if site.holder.get("name"):
        return site.holder["name"]
    for usage, _ in typed_usages(site.inside or {}):
        if any(each is site.holder for each in usage.get("metadata", [])):
            return usage.get("name", "")
    return ""


def generals_of(model: Model, entry: Entry, uses) -> list[str]:
    """The definitions it specializes (qualified): a tree shows it under them."""
    return [
        model.qualified_of(meant)
        for site, meant in uses
        if site.inside is entry.definition
        and isinstance(site.holder, list)
        and site.context is entry.definition
    ]


def used_levels(model: Model, entry: Entry, uses, level_of) -> list[str]:
    """The levels of the definitions it uses itself (its generals, its items' types)."""
    levels = set()
    for site, meant in uses:
        if site.inside is entry.definition and not site.is_import:
            levels.add(
                level_of(model.names.by_qualified[model.qualified_of(meant)].file)
            )
    return sorted(levels)


def problems_of(model: Model, entry: Entry, row: dict, by_qualified: dict) -> list[str]:
    problems = []
    others = also_in(model, entry)
    if others:
        problems.append(f"also in {', '.join(others)}")
    user_levels = {user["level"] for user in row["usedBy"]}
    if row["level"] == "Design" and "IP" in user_levels:
        problems.append("used by an IP: other designs using the IP won't have it")
    if all(is_unused(each) for each in roles_of(row, by_qualified)):
        problems.append("used by nothing")
    return problems


# ---------------------------------------------------------------- ComponentSubsystem

COMPONENT_SUBSYSTEM = "ComponentSubsystem"


def shared_component_parts(model: Model, uses) -> dict[int, list[str]]:
    """{id(part def): [problem]} for each part def used in a ComponentSubsystem
    and anywhere else (the user, 2026-12-06): a ComponentSubsystem's parts are
    files in its own folder, so a part def used elsewhere too is a design
    issue: it should be a component of its own."""
    holders = part_holders(uses)
    generals = generals_by_definition(uses)
    found = {}
    for key, holding in holders.items():
        names = sorted({model.qualified_of(each) for each in holding})
        composites = [
            model.qualified_of(each)
            for each in holding
            if is_component_subsystem(each, generals)
        ]
        if composites and len(names) > 1:
            found[key] = [shared_part_text(sorted(set(composites)), names)]
    return found


def shared_part_text(composites: list[str], names: list[str]) -> str:
    others = [name for name in names if name not in composites[:1]]
    return (
        f"used in {COMPONENT_SUBSYSTEM} {composites[0]} and in "
        f"{', '.join(others)}: it should be a component of its own"
    )


def part_holders(uses) -> dict[int, list[dict]]:
    """{id(part def): [each part def that has a part of it]}."""
    holders: dict[int, list[dict]] = {}
    for site, meant in uses:
        if is_part_type(site):
            holders.setdefault(id(meant), []).append(site.inside)
    return holders


def is_part_type(site) -> bool:
    """A part usage's type: `"type"` of a dict in its part def's `parts`."""
    if site.key != "type" or site.inside is None:
        return False
    return any(part is site.holder for part in site.inside.get("parts", []))


def generals_by_definition(uses) -> dict[int, list[dict]]:
    """{id(definition): [the definitions it specializes]}."""
    generals: dict[int, list[dict]] = {}
    for site, meant in uses:
        if isinstance(site.holder, list) and site.context is site.inside:
            generals.setdefault(id(site.inside), []).append(meant)
    return generals


def is_component_subsystem(definition: dict, generals: dict) -> bool:
    """It specializes ComponentSubsystem, directly or not."""
    pending, seen = [definition], set()
    while pending:
        each = pending.pop()
        if each["name"] == COMPONENT_SUBSYSTEM:
            return True
        if id(each) not in seen:
            seen.add(id(each))
            pending += generals.get(id(each), [])
    return False


def also_in(model: Model, entry: Entry) -> list[str]:
    """The other packages with a definition of this name (not an owned one's)."""
    if entry.owner is not None:
        return []
    return [
        home_of(other)
        for other in model.names.by_name.get(entry.name, [])
        if other is not entry and other.owner is None
    ]


def roles_of(row: dict, by_qualified: dict) -> list[dict]:
    """The row, and its other role's (a pair of port def roles is one interface)."""
    return [row, *(by_qualified[name] for name in row["otherRoles"])]


# kinds the Package window's [Delete] is for (each has its delete operation)
DELETABLE_KINDS = ("itemDefs", "portDefs", "actionDefs", "partDefs")


def is_deletable(entry: Entry, row: dict) -> bool:
    """[Delete] is offered (on when nothing uses it): not for the library's,
    an action def a part def owns (it goes with its part def), the FPGA, or
    an IP's part defs (its block is used from outside the model)."""
    if row["level"] == "Library" or entry.owner or entry.kind not in DELETABLE_KINDS:
        return False
    if entry.kind == "partDefs":
        return row["level"] != "IP" and not is_fpga(entry.definition)
    return True


def is_unused(row: dict) -> bool:
    """Nothing uses it: not said of the library's, nor of part defs (a top,
    an IP's block, are used from outside the model)."""
    if row["level"] == "Library" or row["kind"] == "partDefs":
        return False
    return not row["usedBy"]


# ---------------------------------------------------------------- where it may move


def targets_of(row: dict, rows: list, packages: list) -> tuple[list[str], str]:
    """(the packages it may move to, why there are none)."""
    why = why_not_movable(row)
    if why:
        return [], why
    allowed = [
        package
        for package in packages
        if package["level"] != "Library"
        and package["parent"] is None
        and package["qualified"] != row["package"]
        and not name_taken(rows, package["qualified"], row["name"])
    ]
    ip_folders = {
        ip_folder(user["file"]) for user in row["usedBy"] if user["level"] == "IP"
    }
    if len(ip_folders) > 1:
        return [], "used by two IPs: it needs a shared library (not set up yet)"
    if ip_folders:
        folder = ip_folders.pop()
        allowed = [each for each in allowed if ip_folder(each["file"]) == folder]
    if "Design" in row["uses"]:
        allowed = [each for each in allowed if each["level"] != "IP"]
    names = [each["qualified"] for each in allowed]
    return names, "" if names else "no package it can move to"


def why_not_movable(row: dict) -> str:
    if row["level"] == "Library":
        return "the library's: changed in the library"
    if row["owner"]:
        return f"belongs to {row['owner']}"
    if row["kind"] == "metadataDefs":
        return "a metadata def stays where it is defined"
    if row["kind"] not in MOVABLE_KINDS:
        return "a part def stays with its files (HDL, layout)"
    return ""


def name_taken(rows: list, package: str, name: str) -> bool:
    return any(
        row["package"] == package and row["name"] == name and not row["owner"]
        for row in rows
    )


def ip_folder(fid: str) -> str:
    """The folder of an IP's model files."""
    return str(PurePath(fid).parent)


def level_by_folders(ip_folders: list[str]):
    """level_of for a model: library/ is the Library, under an [ip] folder an
    IP, else the design's."""

    def level_of(fid: str) -> str:
        if is_library_file(fid):
            return "Library"
        if any(fid.startswith(f"{folder}/") for folder in ip_folders):
            return "IP"
        return "Design"

    return level_of

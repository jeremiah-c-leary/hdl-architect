"""Allocating requirements (SDD section 6, slice 3; the user, 2026-12-17,
doc/sdd/section_6-structure.md Round 9): HA 2's Requirements mode allocates
a requirement to a scenario, a part usage, or a part def (every usage).

All three are SysML `allocate`, the same construct as a scenario step's
allocation (schema 0.20). Where each one is written:

    part def DroneControlFPGA {                  // the FPGA (the top)
        allocate FC_14 to receiverCommunicationsLost;   // a scenario
        allocate FC_20 to EXTERNAL_SENSOR_SUBSYSTEM.GNSS_SYNC;  // a part usage
    }
    part def ImuSequencer {                      // a part def: every usage
        allocate FC_03 to self;
    }

A requirement is named by its name, which the import makes from its ID
(FC-14 -> FC_14), so an allocation follows the ID. The requirements are in
their own import-owned package, nested by specification; the package that
holds the allocation imports it whole and recursively (`import
DroneControlFPGARequirements::**;`, checked in SysON 2026-12-17).

A part def's allocation is written in the part def, so only a part def in
the design's own file (the file of the top) can take one: a library or IP
part def is shared with other designs; allocate its usages instead.
"""

from __future__ import annotations

from hdl_architect.core.interface_standard_ops import version_of
from hdl_architect.core.ops import Model, OpError, Result, ident

ALLOCATION_SCHEMA_VERSION = "0.20"
SELF = "self"
RECURSIVE = "::**"


# ---------------------------------------------------------------- reading


def requirement_packages(model: Model) -> dict[str, str]:
    """Every requirement's name, with the root package of its file."""
    found = {}
    for doc in model.docs.values():
        root = doc.get("package")
        if isinstance(root, dict):
            for name in requirement_names(root):
                found[name] = root["name"]
    return found


def requirement_names(package: dict) -> list[str]:
    names = [r["name"] for r in package.get("requirements", [])]
    for nested in package.get("packages", []):
        names += requirement_names(nested)
    return names


# ---------------------------------------------------------------- the operations


def allocate_requirement(model: Model, top: str, args: dict) -> Result:
    """Allocate requirement `args["requirement"]` to a scenario or part usage
    of the top (`args["to"]`: a perform usage or a part path from the top),
    or, with `args["def"]`, to that part def (every usage)."""
    requirement = requirement_named(model, args["requirement"])
    root = requirement_root(model, requirement)
    file, definition, target = where_written(model, top, args)
    allocation = {"from": requirement, "to": target}
    if allocation in definition.get("allocations", []):
        return Result([])
    definition.setdefault("allocations", []).append(allocation)
    ensure_recursive_import(model, file, root)
    return Result({file}, [f"Allocated {requirement} to {shown(args)}."])


def remove_requirement_allocation(model: Model, top: str, args: dict) -> Result:
    """Take requirement `args["requirement"]`'s allocation off (the same
    arguments as allocate_requirement)."""
    requirement = requirement_named(model, args["requirement"])
    file, definition, target = where_written(model, top, args, check=False)
    allocation = {"from": requirement, "to": target}
    allocations = definition.get("allocations", [])
    if allocation not in allocations:
        return Result([])
    allocations.remove(allocation)
    if not allocations:
        del definition["allocations"]
    return Result({file}, [f"Took {requirement} off {shown(args)}."])


def shown(args: dict) -> str:
    if args.get("def"):
        return f"part def {args['def']} (every usage)"
    return args["to"]


# ---------------------------------------------------------------- where it goes


def where_written(model: Model, top: str, args: dict, check: bool = True):
    """(file, definition holding the allocation, its `to`)."""
    top_file, _, top_def = model.part_def(top)
    if args.get("def"):
        file, _, definition = model.part_def(args["def"])
        if check:
            check_in_design_file(args["def"], file, top_file)
        return file, definition, SELF
    target = args.get("to")
    if not target:
        raise OpError("bad_request", "say what to allocate to: to, or def")
    if check:
        check_target(model, top_def, target)
    return top_file, top_def, target


def check_in_design_file(def_name: str, file: str, top_file: str) -> None:
    if file != top_file:
        raise OpError(
            "not_in_design",
            f"{def_name} is in {file}, which other designs share: allocate the "
            "requirement to its part usages instead.",
        )


def check_target(model: Model, top_def: dict, target: str) -> None:
    """`target` is one of the top's perform usages (a scenario) or a part
    usage, by its path from the top."""
    first, *rest = target.split(".")
    if not rest and any(ident(p) == first for p in top_def.get("performs", [])):
        return
    if not any(p["name"] == first for p in top_def.get("parts", [])):
        raise OpError(
            "not_found",
            f"{top_def['name']} has no scenario (perform usage) or part usage "
            f"{first}",
        )
    definition = top_def
    for name in target.split("."):
        definition = part_def_of_usage(model, definition, name, target)


def part_def_of_usage(model: Model, definition: dict, name: str, target: str):
    usage = next((p for p in definition.get("parts", []) if p["name"] == name), None)
    if usage is None:
        raise OpError(
            "not_found", f"{target}: {definition['name']} has no part usage {name}"
        )
    entry = model.part_defs.get(usage["type"].split("::")[-1])
    return entry[2] if entry else {}


def requirement_named(model: Model, given: str) -> str:
    """The requirement's name, given its name (BL_01) or its ID (BL-01):
    findings and the requirements tool say the ID (the button LED trial,
    2026-12-20)."""
    from hdl_architect.core.requirements_import import ImportStopped, name_from_id

    names = requirement_packages(model)
    if given in names:
        return given
    try:
        from_id = name_from_id(given)
    except ImportStopped:
        return given
    return from_id if from_id in names else given


def requirement_root(model: Model, requirement: str) -> str:
    root = requirement_packages(model).get(requirement)
    if root is None:
        raise OpError(
            "not_found",
            f"no requirement {requirement} (import them with "
            "`ha import-requirements`)",
        )
    return root


def ensure_recursive_import(model: Model, file: str, root: str) -> None:
    """The file's package imports the requirements package and its nested
    packages (`import Root::**;`)."""
    doc = model.docs[file]
    if version_of(doc["schemaVersion"]) < version_of(ALLOCATION_SCHEMA_VERSION):
        doc["schemaVersion"] = ALLOCATION_SCHEMA_VERSION
    package = doc["package"]
    name = root + RECURSIVE
    if package["name"] == root:
        return
    if all(i["name"] != name for i in package.get("imports", [])):
        package.setdefault("imports", []).append({"name": name})


REQUIREMENT_OPERATIONS = {
    "allocate_requirement": (
        lambda m, a: allocate_requirement(m, a["top"], a),
        ["top", "requirement"],
        ["to", "def"],
    ),
    "remove_requirement_allocation": (
        lambda m, a: remove_requirement_allocation(m, a["top"], a),
        ["top", "requirement"],
        ["to", "def"],
    ),
}

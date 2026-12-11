"""Clock groups (the user, 2026-12-10, for the CDC window): the architect
says which clocks of the FPGA are synchronous to each other, and why.

A group is an attribute usage of the FPGA's part def, typed by the library's
`attribute def ClockGroup`; its doc is the justification, its `clocks` the
clocks in it, each a path from the FPGA ("ps_ref_clk", a clock pin;
"PS.sys_clk_100mhz", a part's clock output; "SUB.pll.clk", deeper):

    part def DroneControlFPGA {
        attribute ps_clocks : ClockGroup {
            doc /* All from the PS PLLs, fed by ps_ref_clk. */
            attribute :>> clocks = ("ps_ref_clk", "PS.sys_clk_100mhz");
        }
    }

A group is made with only its name; the justification comes later (HA 2
shows a problem until then). A clock is in one group at most. Renaming a
part or a port renames its paths; deleting it takes them out of their
groups. (Checked in SysON 2026-12-11: docs/history/schema-notes.md.) The
same walks keep the FPGA pins' clock paths and the CDC reviews' paths
(core/cdc_review_ops.py) up to date.
"""

from __future__ import annotations

from hdl_architect.core.cdc_review_ops import edit_review_paths, forget_reviews
from hdl_architect.core.synchronous_ops import SYNCHRONOUS_TO, clear_clock
from hdl_architect.core.ops import (
    GLOBAL,
    NAME_RE,
    Model,
    OpError,
    Result,
    ident,
    short,
)

CLOCK_GROUP = "ClockGroup"
CLOCKS = "clocks"


# ---------------------------------------------------------------- reading


def is_clock_group(attribute: dict) -> bool:
    return short(attribute.get("type")) == CLOCK_GROUP


def groups_of(owner: dict) -> list[dict]:
    """The part def's clock groups, in its order."""
    return [a for a in owner.get("attributes", []) if is_clock_group(a)]


def clocks_of(group: dict) -> list[str]:
    return list((group.get("redefines") or {}).get(CLOCKS) or [])


def set_clocks(group: dict, clocks: list[str]) -> None:
    """Its clocks; none: no value at all (a SysML list has one item at least)."""
    values = group.setdefault("redefines", {})
    if clocks:
        values[CLOCKS] = clocks
    else:
        values.pop(CLOCKS, None)
    if not values:
        del group["redefines"]


def group_named(owner: dict, def_name: str, name: str) -> dict:
    for group in groups_of(owner):
        if group["name"] == name:
            return group
    raise OpError("not_found", f"{def_name} has no clock group {name}")


# ---------------------------------------------------------------- a clock's path


def owners_of_path(model: Model, top: str, path: str) -> list[str] | None:
    """The part def that owns each name of `path` from part def `top`
    ("PS.clk" -> [top, PS's def]); None where a part is not found."""
    owners, current = [], top
    names = path.split(".")
    for name in names[:-1]:
        owners.append(current)
        part = part_named(model, current, name)
        if part is None or not part.get("type"):
            return None
        current = short(part["type"])
    owners.append(current)
    return owners


def part_named(model: Model, def_name: str, name: str) -> dict | None:
    entry = model.part_defs.get(def_name)
    if entry is None:
        return None
    return next((p for p in entry[2].get("parts", []) if p["name"] == name), None)


def is_clock_path(model: Model, top: str, path: str) -> bool:
    """A clock port: the FPGA's own, or one of a part's (at any depth)."""
    owners = owners_of_path(model, top, path)
    if owners is None or owners[-1] not in model.part_defs:
        return False
    port_name = path.split(".")[-1]
    ports = model.part_defs.get(owners[-1])[2].get("ports", [])
    usage = next((u for u in ports if ident(u) == port_name), None)
    return usage is not None and is_clock(usage)


def is_clock(usage: dict) -> bool:
    return GLOBAL.get(short(usage.get("type")), ("",))[0] == "clock"


# ---------------------------------------------------------------- the operations


def add_clock_group(model: Model, def_name: str, name: str) -> Result:
    """A new, empty clock group of part def `def_name` (the FPGA), with no
    justification yet."""
    file, pkg, owner = model.part_def(def_name)
    check_group_name(owner, def_name, name)
    ensure_clock_group_import(model, pkg)
    owner.setdefault("attributes", []).append({"name": name, "type": CLOCK_GROUP})
    return Result({file})


def check_group_name(owner: dict, def_name: str, name: str) -> None:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError(
            "bad_name",
            f'"{name}" is not a legal name: a letter, then letters, digits and '
            "single underscores.",
        )
    if any(a["name"] == name for a in owner.get("attributes", [])):
        raise OpError("exists", f"{def_name} already has an attribute {name}.")


def ensure_clock_group_import(model: Model, pkg: dict) -> None:
    """Make the library's ClockGroup visible in package `pkg` (add `Pkg::*`)."""
    entry = model.attribute_defs.get(CLOCK_GROUP)
    if entry is None:
        raise OpError("not_found", f"no attribute def {CLOCK_GROUP} in the model")
    if entry[1] is pkg:
        return
    owner = model.package_name[id(entry[1])]
    names = {i["name"] for i in pkg.get("imports", [])}
    if f"{owner}::*" not in names and f"{owner}::{CLOCK_GROUP}" not in names:
        pkg.setdefault("imports", []).append({"name": f"{owner}::*"})


def set_clock_group(
    model: Model, def_name: str, clock: str, group_name: str | None
) -> Result:
    """Put clock `clock` (a path from `def_name`) in group `group_name`, out of
    any other; None: in no group."""
    file, _, owner = model.part_def(def_name)
    if not is_clock_path(model, def_name, clock):
        raise OpError("not_a_clock", f"{clock} is not a clock of {def_name}.")
    target = group_named(owner, def_name, group_name) if group_name else None
    for group in groups_of(owner):
        set_clocks(group, [c for c in clocks_of(group) if c != clock])
    if target is not None:
        set_clocks(target, clocks_of(target) + [clock])
    return Result({file})


def set_clock_group_doc(model: Model, def_name: str, name: str, doc: str) -> Result:
    """The group's justification: why its clocks are synchronous."""
    file, _, owner = model.part_def(def_name)
    group = group_named(owner, def_name, name)
    if doc.strip():
        group["doc"] = doc.strip()
    else:
        group.pop("doc", None)
    return Result({file})


def rename_clock_group(model: Model, def_name: str, old: str, new: str) -> Result:
    file, _, owner = model.part_def(def_name)
    group = group_named(owner, def_name, old)
    if new == old:
        return Result([])
    check_group_name(owner, def_name, new)
    group["name"] = new
    return Result({file})


def delete_clock_group(model: Model, def_name: str, name: str) -> Result:
    """Delete the group; its clocks are in no group again."""
    file, _, owner = model.part_def(def_name)
    owner["attributes"].remove(group_named(owner, def_name, name))
    if not owner["attributes"]:
        del owner["attributes"]
    return Result({file})


# ---------------------------------------------------------------- an FPGA pin's clock
# (the user, 2026-12-11): a clock made inside the FPGA never reaches its
# boundary, so a pin of the FPGA may be synchronous to any clock of the
# FPGA, by path: `@SynchronousTo { clock = "PS.sys_clk_100mhz"; }`.


def is_fpga_clock(model: Model, def_name: str, clock: str) -> bool:
    """A clock path an FPGA pin may be synchronous to."""
    from hdl_architect.core.def_refs import is_fpga

    owner = model.part_def(def_name)[2]
    return is_fpga(owner) and "." in clock and is_clock_path(model, def_name, clock)


def pin_clocks_everywhere(model: Model):
    """(file, FPGA, port, its @SynchronousTo) for each port of an FPGA
    synchronous to a clock path."""
    from hdl_architect.core.def_refs import is_fpga

    for name, (file, _, owner) in model.part_defs.items():
        if not is_fpga(owner):
            continue
        for usage in owner.get("ports", []):
            for applied in usage.get("metadata", []):
                if is_path_clock(applied):
                    yield file, name, usage, applied


def is_path_clock(applied: dict) -> bool:
    clock = (applied.get("values") or {}).get("clock") or ""
    return short(applied["type"]) == SYNCHRONOUS_TO and "." in clock


# ---------------------------------------------------------------- with other edits


def groups_everywhere(model: Model):
    """(file, part def name, group) for every clock group in the model."""
    for name, (file, _, owner) in model.part_defs.items():
        for group in groups_of(owner):
            yield file, name, group


def follow_part_rename(model: Model, sheet: str, old: str, new: str) -> set[str]:
    """Part `old` of `sheet` is being renamed `new`: the paths through it
    follow. Called before the rename (a path is read through its parts)."""
    return edit_paths(
        model, lambda path, owners: renamed(path, owners, (sheet, old), new)[0]
    )


def follow_port_rename(model: Model, def_name: str, old: str, new: str) -> set[str]:
    """Port `old` of `def_name` renamed `new`: the paths to it follow."""
    return edit_paths(
        model, lambda path, owners: renamed(path, owners, (def_name, old), new)[1]
    )


def forget_part(model: Model, sheet: str, name: str) -> tuple[set[str], list[str]]:
    """Part `name` of `sheet` is being deleted: paths through it leave their
    groups. Called before the delete."""
    return forget_paths(model, (sheet, name), through=True)


def forget_port(model: Model, def_name: str, port: str) -> tuple[set[str], list[str]]:
    """Port `port` of `def_name` deleted: paths to it leave their groups."""
    return forget_paths(model, (def_name, port), through=False)


def renamed(
    path: str, owners: list[str], named: tuple[str, str], new: str
) -> tuple[str, str]:
    """`path` with `named` = (its part def, the name) made `new`: (as a part
    on the way, as the port at its end)."""
    names = path.split(".")
    parts = [
        new if (owner, name) == named else name
        for owner, name in zip(owners[:-1], names[:-1])
    ]
    port = new if (owners[-1], names[-1]) == named else names[-1]
    return ".".join(parts + [names[-1]]), ".".join(names[:-1] + [port])


def edit_paths(model: Model, edit) -> set[str]:
    changed = set()
    for file, top, group in groups_everywhere(model):
        clocks = clocks_of(group)
        edited = [edit_one(model, top, path, edit) for path in clocks]
        if edited != clocks:
            set_clocks(group, edited)
            changed.add(file)
    for file, top, _, applied in pin_clocks_everywhere(model):
        values = applied["values"]
        edited = edit_one(model, top, values["clock"], edit)
        if edited != values["clock"]:
            values["clock"] = edited
            changed.add(file)
    return changed | edit_review_paths(
        model, lambda top, path: edit_one(model, top, path, edit)
    )


def edit_one(model: Model, top: str, path: str, edit) -> str:
    owners = owners_of_path(model, top, path)
    return path if owners is None else edit(path, owners)


def forget_paths(
    model: Model, named: tuple[str, str], through: bool
) -> tuple[set[str], list[str]]:
    """Take out of their groups the paths to `named` (a port), or through it
    (a part)."""
    changed, notes = set(), []
    for file, top, group in groups_everywhere(model):
        kept = [
            p for p in clocks_of(group) if not names_it(model, top, p, named, through)
        ]
        gone = [p for p in clocks_of(group) if p not in kept]
        if gone:
            set_clocks(group, kept)
            changed.add(file)
            notes.append(f"Clock group {group['name']}: {', '.join(gone)} left it.")
    for file, top, usage in pins_on_a_deleted_clock(model, named, through):
        clear_clock(usage)
        changed.add(file)
        notes.append(f"{top}.{ident(usage)} is no longer synchronous to a clock.")
    reviews_changed, review_notes = forget_reviews(
        model, lambda top, path: names_it(model, top, path, named, through)
    )
    return changed | reviews_changed, notes + review_notes


def pins_on_a_deleted_clock(model: Model, named: tuple[str, str], through: bool):
    """(file, FPGA, port) for each FPGA port synchronous to a clock path that
    names `named`. A list: the ports change after."""
    found = []
    for file, top, usage, applied in pin_clocks_everywhere(model):
        if names_it(model, top, applied["values"]["clock"], named, through):
            found.append((file, top, usage))
    return found


def names_it(
    model: Model, top: str, path: str, named: tuple[str, str], through: bool
) -> bool:
    owners = owners_of_path(model, top, path)
    if owners is None:
        return False
    pairs = list(zip(owners, path.split(".")))
    looked_at = pairs[:-1] if through else pairs[-1:]
    return named in looked_at


CLOCK_GROUP_OPERATIONS = {
    "add_clock_group": (
        lambda m, a: add_clock_group(m, a["def"], a["name"]),
        ["def", "name"],
        [],
    ),
    "set_clock_group": (
        lambda m, a: set_clock_group(m, a["def"], a["clock"], a.get("group")),
        ["def", "clock"],
        ["group"],
    ),
    "set_clock_group_doc": (
        lambda m, a: set_clock_group_doc(m, a["def"], a["name"], a["doc"]),
        ["def", "name", "doc"],
        [],
    ),
    "rename_clock_group": (
        lambda m, a: rename_clock_group(m, a["def"], a["old"], a["new"]),
        ["def", "old", "new"],
        [],
    ),
    "delete_clock_group": (
        lambda m, a: delete_clock_group(m, a["def"], a["name"]),
        ["def", "name"],
        [],
    ),
}

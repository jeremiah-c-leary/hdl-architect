"""Moving part usages into and out of a HW assembly or a subsystem (the
user, 2026-12-28; docs/board-level-mockup.md, D2 mockup), each one undo
step.

Moving in: the parts leave the sheet for the container's def; a wire that
now crosses the container's edge is split in two, an edge port of the same
interface as the inside part's port (named `<part>_<port>`) between: the
outside half keeps its kind (connect, or bind on a sheet's own edge), the
inside half is a bind. Wires from one outside end to several parts that
move in together share one edge port (a bus stays one bus); a wire between
two parts that both move stays whole, inside.

Moving out is the reverse, to the sheet above: the edge port the part used
goes (and its wire is made direct again) unless another part inside still
uses it; a wire from the part to one that stays inside gets a new edge
port.

v1 limits (said, not hidden): the container must have one part usage (its
def would change for all), and a part that a scenario step is allocated
to, or that a clock group path goes through, is refused: those paths are
not rewritten yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core.ops import Model, OpError, Result, ident

WIRE_KINDS = ("connections", "bindings")


@dataclass
class Move:
    """One move: the outer sheet, the container's part usage on it and its
    def, and the names of the parts that move."""

    model: Model
    outer: dict
    usage: dict
    inner: dict
    names: set[str]
    files: set = field(default_factory=set)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    touched: set[str] = field(default_factory=set)
    rewired: int = 0

    def is_moving(self, end: str) -> bool:
        return "." in end and end.split(".")[0] in self.names

    def outer_end(self, port: str) -> str:
        return f"{self.usage['name']}.{port}"


# ---------------------------------------------------------------- finding them


def container_on(model: Model, sheet_name: str, name: str) -> tuple[dict, dict]:
    """(the outer sheet's def, the container's part usage on it)."""
    outer = model.part_def(sheet_name)[2]
    usage = next((p for p in outer.get("parts", []) if p["name"] == name), None)
    if usage is None:
        raise OpError("not_found", f"no part {name} on {outer['name']}'s sheet")
    return outer, usage


def only_usage(model: Model, inner: dict) -> tuple[dict, dict]:
    """(the sheet above `inner`, its one part usage of it); refused when it
    has none or several."""
    found = [
        (sheet, part)
        for _, _, sheet in model.part_defs.values()
        for part in sheet.get("parts", [])
        if model.means(part["type"], inner, sheet)
    ]
    if len(found) != 1:
        raise OpError(
            "shared_def",
            f"{inner['name']} has {len(found)} part usages: moving a part into "
            "or out of it changes its def, so every usage; a container used "
            "once only",
        )
    return found[0]


def check_container(model: Model, inner: dict) -> None:
    from hdl_architect.core.ops import _def_generals

    if not {"HwAssembly", "Subsystem"} & _def_generals(model, inner):
        raise OpError(
            "not_a_container",
            f"{inner['name']} is not a HW assembly or a subsystem",
        )


def parts_named(sheet: dict, names: list[str]) -> list[dict]:
    found = {p["name"]: p for p in sheet.get("parts", [])}
    missing = [name for name in names if name not in found]
    if missing or not names:
        raise OpError(
            "not_found", f"no part {', '.join(missing)} on {sheet['name']}'s sheet"
        )
    return [found[name] for name in names]


def refuse_tied(model: Model, sheet: dict, names: set[str]) -> None:
    """v1: a part with allocated scenario steps or in a clock group path."""
    from hdl_architect.core.clock_group_ops import groups_everywhere, names_it
    from hdl_architect.core.clock_group_ops import clocks_of

    for allocation in sheet.get("allocations", []):
        if allocation["to"].split(".")[0] in names:
            raise OpError(
                "tied",
                f"{allocation['to'].split('.')[0]} does a scenario step "
                f"({allocation['from']}): moving it is not supported yet",
            )
    for _, top, group in groups_everywhere(model):
        for path in clocks_of(group):
            for name in names:
                if names_it(model, top, path, (sheet["name"], name), True):
                    raise OpError(
                        "tied",
                        f"{name} is in clock group {group['name']} ({path}): "
                        "moving it is not supported yet",
                    )


def refuse_misplaced(model: Model, inner: dict, parts: list[dict]) -> None:
    from hdl_architect.core.ops import _refuse_misplaced

    for part in parts:
        _refuse_misplaced(model, inner, model.part_def(part["type"])[2])


def refuse_clashes(sheet: dict, parts: list[dict]) -> None:
    taken = {p["name"] for p in sheet.get("parts", [])}
    clash = [part["name"] for part in parts if part["name"] in taken]
    if clash:
        raise OpError(
            "exists", f"{sheet['name']} already has a part {', '.join(clash)}"
        )


# ---------------------------------------------------------------- ports


def port_usage(model: Model, sheet: dict, end: str) -> dict:
    """The port usage an end `PART.PORT` on `sheet` names."""
    part_name, port_name = end.split(".", 1)
    part = next(p for p in sheet["parts"] if p["name"] == part_name)
    definition = model.part_def(part["type"])[2]
    ports = definition.get("ports", [])
    return next((u for u in ports if ident(u) == port_name), {"name": port_name})


def new_edge_port(move: Move, sheet: dict, end: str) -> str:
    """An edge port on the container like the port `end` names: same
    interface, same direction (a bind). Returns its name."""
    usage = port_usage(move.model, sheet, end)
    taken = {ident(p) for p in move.inner.get("ports", [])}
    base = end.replace(".", "_").lower()
    name, count = base, 2
    while name in taken:
        name, count = f"{base}_{count}", count + 1
    port = {"name": name}
    for key in ("type", "conjugated"):
        if key in usage:
            port[key] = usage[key]
    move.inner.setdefault("ports", []).append(port)
    if "type" in port:
        pkg = move.model.part_def(move.inner["name"])[1]
        move.model.ensure_import(pkg, port["type"])
    move.added.append(name)
    return name


# ---------------------------------------------------------------- moving in


def move_into(model: Model, sheet_name: str, names: list[str], target: str) -> Result:
    """Move part usages `names` of `sheet_name` into its part `target`."""
    outer, usage = container_on(model, sheet_name, target)
    file, pkg, inner = model.part_def(usage["type"])
    check_container(model, inner)
    only_usage(model, inner)
    if target in names:
        raise OpError("bad_request", f"{target} cannot move into itself")
    parts = parts_named(outer, names)
    refuse_misplaced(model, inner, parts)
    refuse_clashes(inner, parts)
    refuse_tied(model, outer, set(names))
    move = Move(model, outer, usage, inner, set(names))
    move.files |= {model.part_def(outer["name"])[0], file}
    carry_parts(model, outer, inner, parts)
    split_wires_in(move)
    tidy(outer)
    return Result(move.files, [said_in(move)], data=said_data(move))


def carry_parts(model: Model, source: dict, destination: dict, parts: list) -> None:
    """The part usages leave `source` for `destination`, each type written
    as `destination` sees it."""
    pkg = model.part_def(destination["name"])[1]
    for part in parts:
        source["parts"].remove(part)
        definition = model.part_def(part["type"])[2]
        model.ensure_part_import(pkg, definition["name"])
        part["type"] = model.reference(definition, destination)
        destination.setdefault("parts", []).append(part)


def split_wires_in(move: Move) -> None:
    shared: dict[tuple, str] = {}
    for kind in WIRE_KINDS:
        kept = []
        for wire in move.outer.get(kind, []):
            kept += wire_in(move, kind, wire, shared)
        if kind in move.outer:
            move.outer[kind] = kept


def wire_in(move: Move, kind: str, wire: dict, shared: dict) -> list[dict]:
    """What becomes of an outer wire: the wires the outer sheet keeps."""
    ends = wire["ends"]
    inside = [end for end in ends if move.is_moving(end)]
    if not inside:
        return [wire]
    outside = [end for end in ends if end not in inside]
    if not outside:
        move.inner.setdefault(kind, []).append(wire)
        return []
    move.rewired += 1
    key = (kind, tuple(sorted(outside)))
    port = shared.get(key)
    first = port is None
    if first:
        port = shared[key] = new_edge_port(move, move.inner, inside[0])
    move.inner.setdefault("bindings", []).append({"ends": [port, *inside]})
    if not first:
        return []
    return [dict(wire, ends=outside + [move.outer_end(port)])]


# ---------------------------------------------------------------- moving out


def move_out(model: Model, sheet_name: str, names: list[str]) -> Result:
    """Move part usages `names` of container `sheet_name` to the sheet above."""
    file, _, inner = model.part_def(sheet_name)
    check_container(model, inner)
    outer, usage = only_usage(model, inner)
    parts = parts_named(inner, names)
    refuse_clashes(outer, parts)
    refuse_tied(model, inner, set(names))
    move = Move(model, outer, usage, inner, set(names))
    move.files |= {model.part_def(outer["name"])[0], file}
    joins = join_wires_out(move)
    carry_parts(model, inner, outer, parts)
    for kind, wire in joins:
        outer.setdefault(kind, []).append(wire)
    drop_unused_edge_ports(move)
    tidy(inner)
    tidy(outer)
    return Result(move.files, [said_out(move)], data=said_data(move))


def join_wires_out(move: Move) -> list[tuple[str, dict]]:
    """The inner wires that touch a moving part, taken out; returns the
    wires to add on the outer sheet."""
    joins: list[tuple[str, dict]] = []
    for kind in WIRE_KINDS:
        kept = []
        for wire in move.inner.get(kind, []):
            kept += wire_out(move, kind, wire, joins)
        if kind in move.inner:
            move.inner[kind] = kept
    return joins


def wire_out(move: Move, kind: str, wire: dict, joins: list) -> list[dict]:
    """What becomes of an inner wire: the wires the container keeps."""
    ends = wire["ends"]
    leaving = [end for end in ends if move.is_moving(end)]
    if not leaving:
        return [wire]
    edges = [end for end in ends if "." not in end]
    staying = [end for end in ends if end not in leaving and end not in edges]
    move.rewired += 1
    if not edges and not staying:
        joins.append((kind, wire))
        return []
    if edges and staying:
        raise OpError(
            "tangled",
            f"a wire joins {', '.join(ends)}: an edge port, a part that "
            "leaves and one that stays; take the wire apart first",
        )
    if edges:
        move.touched |= set(edges)
        joins += outer_wires_for(move, edges, leaving)
        return []
    port = new_edge_port(move, move.inner, staying[0])
    joins.append(("connections", {"ends": [move.outer_end(port), *leaving]}))
    return [{"ends": [port, *staying]}]


def outer_wires_for(move: Move, edges: list, leaving: list) -> list[tuple]:
    """The outer wires on these edge ports, again for the leaving ends."""
    found = []
    for kind in WIRE_KINDS:
        for wire in move.outer.get(kind, []):
            for edge in edges:
                if move.outer_end(edge) in wire["ends"]:
                    ends = [e for e in wire["ends"] if e != move.outer_end(edge)]
                    found.append((kind, dict(wire, ends=ends + leaving)))
    return found


def drop_unused_edge_ports(move: Move) -> None:
    """An edge port no inner wire uses any more goes, with its outer wires."""
    used = {
        end
        for kind in WIRE_KINDS
        for wire in move.inner.get(kind, [])
        for end in wire["ends"]
        if "." not in end
    }
    for port in list(move.inner.get("ports", [])):
        name = ident(port)
        if name in used or name not in move.touched:
            continue
        move.inner["ports"].remove(port)
        move.removed.append(name)
        drop_outer_wires(move, move.outer_end(name))


def drop_outer_wires(move: Move, end: str) -> None:
    for kind in WIRE_KINDS:
        if kind in move.outer:
            move.outer[kind] = [w for w in move.outer[kind] if end not in w["ends"]]


# ---------------------------------------------------------------- saying it


def tidy(sheet: dict) -> None:
    for key in ("parts", "ports", *WIRE_KINDS):
        if key in sheet and not sheet[key]:
            del sheet[key]


def said_in(move: Move) -> str:
    return (
        f"moved {len(move.names)} part(s) into {move.usage['name']}; "
        f"{ports_text('added', move.added)}; rewired {move.rewired} wire(s)"
    )


def said_out(move: Move) -> str:
    return (
        f"moved {len(move.names)} part(s) out of {move.usage['name']} to "
        f"{move.outer['name']}; {ports_text('added', move.added)}; "
        f"{ports_text('removed', move.removed)}; rewired {move.rewired} wire(s)"
    )


def ports_text(verb: str, names: list[str]) -> str:
    if not names:
        return f"{verb} no ports"
    return f"{verb} {len(names)} port(s) ({', '.join(names)})"


def said_data(move: Move) -> dict:
    return {"added": move.added, "removed": move.removed, "rewired": move.rewired}


def names_of(value) -> list[str]:
    """`parts`: a list, or one name, or names with commas (the command line)."""
    if isinstance(value, list):
        return [str(each) for each in value]
    return [name.strip() for name in str(value).split(",") if name.strip()]


MOVE_OPERATIONS = {
    "move_into": (
        lambda m, a: move_into(m, a["sheet"], names_of(a["parts"]), a["into"]),
        ["sheet", "parts", "into"],
        [],
    ),
    "move_out": (
        lambda m, a: move_out(m, a["sheet"], names_of(a["parts"])),
        ["sheet", "parts"],
        [],
    ),
}

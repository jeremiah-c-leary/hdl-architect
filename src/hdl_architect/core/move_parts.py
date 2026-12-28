"""Moving part usages into and out of a HW assembly or a subsystem (the
user, 2026-12-28; docs/board-level-mockup.md, D2 mockup and round 3), each
one undo step.

Rebuild, don't patch (the owner, round 3): a move follows each wire of the
moving parts through the container's edge ports to the real far end (a
pair of ends), deletes those wires and any edge port nothing uses any
more, moves the parts, then wires each pair again for where the parts are
now: direct when both are on one sheet, through an edge port when not. An
outside end already wired to one of the container's edge ports reuses that
port (a bus, a clock, a reset stays one port, whatever the order of the
moves); a new one is named `<part>_<port>` (the user renames it). The part
usages' own ports are never touched.

Ends are written as the outer sheet sees them: `P.x` and `x` (the outer
sheet's own edge) outside; `U.Q.y` inside, U being the container's part
usage.

Requirement allocations go with a part (`allocate FC_02 to U.Q`). Refused,
with the reason: a container with more than one part usage, a part on the
wrong level, and a part a scenario step is allocated to or a clock group
path goes through (those are not rewritten yet).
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
    pairs: list[tuple] = field(default_factory=list)

    def is_moving(self, end: str) -> bool:
        """`end`, in the outer sheet's terms, is on a moving part (outside,
        or inside the container)."""
        first = end.split(".")
        if first[0] == self.prefix_name and len(first) > 2:
            return first[1] in self.names
        return len(first) > 1 and first[0] in self.names

    @property
    def prefix_name(self) -> str:
        return self.usage["name"]

    def outer_end(self, port: str) -> str:
        return f"{self.usage['name']}.{port}"

    def is_inside(self, end: str) -> bool:
        return end.count(".") >= 2 and end.startswith(self.prefix_name + ".")

    def inner_end(self, end: str) -> str:
        """`U.Q.y` as the container sees it: `Q.y`."""
        return end[len(self.prefix_name) + 1 :]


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
        if is_requirement(allocation):
            continue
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


def is_requirement(allocation: dict) -> bool:
    """`allocate FC_02 to X`: a requirement (a name); a scenario step's
    `from` is a path (`perform.step`)."""
    return "." not in allocation["from"]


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


# ---------------------------------------------------------------- the pairs


def take_pairs(move: Move, owner: dict, view) -> None:
    """Take out of `owner` (the outer sheet or the container) every wire
    that touches a moving part, keeping its pairs (moving end, far end) in
    the outer sheet's terms (`view`: OuterView or InnerView)."""
    for kind in WIRE_KINDS:
        kept = []
        for wire in owner.get(kind, []):
            kept += pairs_of(move, wire, view)
        if kind in owner:
            owner[kind] = kept


def pairs_of(move: Move, wire: dict, view) -> list[dict]:
    """A wire's pairs (into move.pairs); what of it stays (its other ends,
    when two or more are left)."""
    expanded = {end: view.expand(end) for end in wire["ends"]}
    ends = [far for end in wire["ends"] for far in expanded[end]]
    moving = [end for end in ends if move.is_moving(end)]
    if not moving:
        return [wire]
    move.touched |= {view.edge(end) for end in wire["ends"]} - {None}
    extras = {key: value for key, value in wire.items() if key != "ends"}
    for index, end in enumerate(moving):
        for far in ends:
            if far != end and far not in moving[:index]:
                move.pairs.append((*in_wire_order(ends, end, far), extras))
    staying = [
        end
        for end in wire["ends"]
        if not any(move.is_moving(far) for far in expanded[end])
    ]
    return [dict(wire, ends=staying)] if len(staying) > 1 else []


def in_wire_order(ends: list[str], first: str, second: str) -> tuple:
    """The two ends as the wire had them (a driver stays first)."""
    if ends.index(first) <= ends.index(second):
        return first, second
    return second, first


class OuterView:
    """An outer sheet's end: one on a container's edge port stands for the
    ends bound to it inside."""

    def __init__(self, move: Move):
        self.move = move

    def edge(self, end: str) -> str | None:
        name, _, port = end.partition(".")
        if name != self.move.prefix_name or not port or "." in port:
            return None
        return port

    def expand(self, end: str) -> list[str]:
        port = self.edge(end)
        if port is None:
            return [end]
        inside = bound_inside(self.move, port)
        return [f"{self.move.prefix_name}.{each}" for each in inside] or [end]


class InnerView:
    """A container's end: an edge port stands for the outer ends wired to
    it; a part's port is `U.Q.y`."""

    def __init__(self, move: Move):
        self.move = move

    def edge(self, end: str) -> str | None:
        return None if "." in end else end

    def expand(self, end: str) -> list[str]:
        if "." in end:
            return [f"{self.move.prefix_name}.{end}"]
        return wired_outside(self.move, end) or [self.move.outer_end(end)]


def bound_inside(move: Move, port: str) -> list[str]:
    return [
        end
        for wire in move.inner.get("bindings", [])
        if port in wire["ends"]
        for end in wire["ends"]
        if end != port
    ]


def wired_outside(move: Move, port: str) -> list[str]:
    edge = move.outer_end(port)
    return [
        end
        for kind in WIRE_KINDS
        for wire in move.outer.get(kind, [])
        if edge in wire["ends"]
        for end in wire["ends"]
        if end != edge
    ]


# ---------------------------------------------------------------- wiring again


def wire_pairs(move: Move) -> None:
    for end, far, extras in move.pairs:
        if move.is_inside(end) == move.is_inside(far):
            wire_same_sheet(move, (end, far), extras)
        else:
            inside, outside = (end, far) if move.is_inside(end) else (far, end)
            wire_through_edge(move, inside, outside, extras)


def wire_same_sheet(move: Move, ends: tuple, extras: dict) -> None:
    if move.is_inside(ends[0]):
        inner_ends = [move.inner_end(end) for end in ends]
        add_wire(move.inner, "connections", inner_ends, extras)
        return
    kind = "bindings" if any("." not in end for end in ends) else "connections"
    add_wire(move.outer, kind, list(ends), extras)


def wire_through_edge(move: Move, inside: str, outside: str, extras: dict) -> None:
    """An outside end to an inside one: by the edge port already wired to
    `outside`, or a new one named after the inside end."""
    port = edge_port_wired_to(move, outside)
    if port is None:
        port = new_edge_port(move, move.inner, move.inner_end(inside))
        kind = "bindings" if "." not in outside else "connections"
        add_wire(move.outer, kind, [outside, move.outer_end(port)], extras)
    add_wire(move.inner, "bindings", [port, move.inner_end(inside)], {})


def edge_port_wired_to(move: Move, outside: str) -> str | None:
    """The container's edge port a two-ended outer wire joins to `outside`."""
    ports = {ident(port) for port in move.inner.get("ports", [])}
    for kind in WIRE_KINDS:
        for wire in move.outer.get(kind, []):
            ends = wire["ends"]
            if len(ends) == 2 and outside in ends:
                other = ends[1] if ends[0] == outside else ends[0]
                name, _, port = other.partition(".")
                if name == move.prefix_name and port in ports:
                    return port
    return None


def add_wire(owner: dict, kind: str, ends: list[str], extras: dict) -> None:
    """A wire, unless the same ends are already wired."""
    for wire in owner.get(kind, []):
        if sorted(wire["ends"]) == sorted(ends):
            return
    owner.setdefault(kind, []).append({"ends": ends, **extras})


def drop_unused_edge_ports(move: Move) -> None:
    """An edge port the move touched goes when it is wired on one side
    only (and its wire on that side with it)."""
    for port in list(move.inner.get("ports", [])):
        name = ident(port)
        if name not in move.touched or name in move.added:
            continue
        if bound_inside(move, name) and wired_outside(move, name):
            continue
        move.inner["ports"].remove(port)
        move.removed.append(name)
        drop_wires(move.outer, move.outer_end(name))
        drop_wires(move.inner, name)


def drop_wires(owner: dict, end: str) -> None:
    for kind in WIRE_KINDS:
        if kind in owner:
            owner[kind] = [w for w in owner[kind] if end not in w["ends"]]


# ---------------------------------------------------------------- allocations


def carry_allocations_in(move: Move) -> None:
    """`allocate FC_02 to X.Y` on the outer sheet: `to U.X.Y` once X is in."""
    for allocation in move.outer.get("allocations", []):
        if allocation["to"].split(".")[0] in move.names:
            allocation["to"] = f"{move.prefix_name}.{allocation['to']}"


def carry_allocations_out(move: Move) -> None:
    """The reverse, and the container's own allocations to a leaving part
    move up to the outer sheet."""
    prefix = move.prefix_name + "."
    for allocation in move.outer.get("allocations", []):
        rest = allocation["to"][len(prefix) :]
        if allocation["to"].startswith(prefix) and rest.split(".")[0] in move.names:
            allocation["to"] = rest
    leaving = [
        a
        for a in move.inner.get("allocations", [])
        if a["to"].split(".")[0] in move.names
    ]
    for allocation in leaving:
        move.inner["allocations"].remove(allocation)
        move.outer.setdefault("allocations", []).append(allocation)


def refuse_outer_scenarios(move: Move) -> None:
    """Moving out: a scenario step on the outer sheet allocated to `U.X`."""
    prefix = move.prefix_name + "."
    for allocation in move.outer.get("allocations", []):
        rest = allocation["to"][len(prefix) :]
        if is_requirement(allocation) or not allocation["to"].startswith(prefix):
            continue
        if rest.split(".")[0] in move.names:
            raise OpError(
                "tied",
                f"{rest.split('.')[0]} does a scenario step "
                f"({allocation['from']}): moving it is not supported yet",
            )


# ---------------------------------------------------------------- the moves


def move_into(model: Model, sheet_name: str, names: list[str], target: str) -> Result:
    """Move part usages `names` of `sheet_name` into its part `target`."""
    outer, usage = container_on(model, sheet_name, target)
    file, _, inner = model.part_def(usage["type"])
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
    take_pairs(move, outer, OuterView(move))
    carry_parts(model, outer, inner, parts)
    rename_moved_ends(move, inward=True)
    finish(move)
    carry_allocations_in(move)
    return Result(move.files, [said_in(move)], data=said_data(move))


def move_out(model: Model, sheet_name: str, names: list[str]) -> Result:
    """Move part usages `names` of container `sheet_name` to the sheet above."""
    file, _, inner = model.part_def(sheet_name)
    check_container(model, inner)
    outer, usage = only_usage(model, inner)
    parts = parts_named(inner, names)
    refuse_clashes(outer, parts)
    refuse_tied(model, inner, set(names))
    move = Move(model, outer, usage, inner, set(names))
    refuse_outer_scenarios(move)
    move.files |= {model.part_def(outer["name"])[0], file}
    take_pairs(move, inner, InnerView(move))
    carry_parts(model, inner, outer, parts)
    rename_moved_ends(move, inward=False)
    finish(move)
    carry_allocations_out(move)
    return Result(move.files, [said_out(move)], data=said_data(move))


def rename_moved_ends(move: Move, inward: bool) -> None:
    """The pairs' ends on a moved part, where the part is now."""
    prefix = move.prefix_name + "."

    def moved(end: str) -> str:
        if inward and end.split(".")[0] in move.names and "." in end:
            return prefix + end
        if not inward and move.is_inside(end) and move.is_moving(end):
            return move.inner_end(end)
        return end

    move.pairs = [(moved(a), moved(b), extras) for a, b, extras in move.pairs]


def finish(move: Move) -> None:
    wire_pairs(move)
    drop_unused_edge_ports(move)
    tidy(move.inner)
    tidy(move.outer)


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


# ---------------------------------------------------------------- saying it


def tidy(sheet: dict) -> None:
    for key in ("parts", "ports", "allocations", *WIRE_KINDS):
        if key in sheet and not sheet[key]:
            del sheet[key]


def said_in(move: Move) -> str:
    return (
        f"moved {len(move.names)} part(s) into {move.usage['name']}; "
        f"{ports_text('added', move.added)}; "
        f"{ports_text('removed', move.removed)}; rewired {len(move.pairs)} wire(s)"
    )


def said_out(move: Move) -> str:
    return (
        f"moved {len(move.names)} part(s) out of {move.usage['name']} to "
        f"{move.outer['name']}; {ports_text('added', move.added)}; "
        f"{ports_text('removed', move.removed)}; rewired {len(move.pairs)} wire(s)"
    )


def ports_text(verb: str, names: list[str]) -> str:
    if not names:
        return f"{verb} no ports"
    return f"{verb} {len(names)} port(s) ({', '.join(names)})"


def said_data(move: Move) -> dict:
    return {"added": move.added, "removed": move.removed, "rewired": len(move.pairs)}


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

"""The walk of HA 2: building a composite action def by following the data
through the sheet (decided with the user, 2026-11-27).

The user clicks the sheet's own port the request comes in by; its wire leads
to a part. At that part they pick one of the action defs it performs that
come in by that port, and one of that action def's exits (the port an item
leaves by, as the part def says: `flow from receiveFrame.int to
Interrupt.int;`). That is one step of the walk: the composite action def
gets an action of that action def, performed by the part, fed by what came
before (the sheet's own port, or the previous action's exit). The exit's
wire leads to the next part, and so on until an exit leads back to a sheet
port.

A part may need an action def it does not have yet: New action… names one,
and the walk gives it an item for the way in (named after the port it comes
in by) and one for its exit, with no item def yet (`in item temp_if;`): the
bid needs the sequence, not the data types; they are chosen later, in the
Actions table.

New action… may also name an action def the part already performs, for
another exit: a crossbar forwards a write to each of its managers. The walk
then gives the part def another perform usage of it (`perform action
forwardWriteToM1 : ForwardWrite;`), unless one has no items by a port yet,
and allocates the step to that perform usage, so each exit is its own.

(The table's operations, set_action_end and set_hop, set one line or one hop
at a time; this adds a whole action whose lines the part def says.)
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.action_hops import end_text, unique_step_name
from hdl_architect.core.action_links import (
    EGRESS,
    INGRESS,
    gets_or_gives,
    link_to_sheet,
    performer_of,
    placed_actions,
    sheet_port_wired_to,
    unique_parameter_name,
)
from hdl_architect.core.actions import allocated_part, has_wire
from hdl_architect.core.ops import Model, OpError, Result, pascal, short


@dataclass
class Walk:
    """One step of a walk.

    - came_from: (step, port): the action before and its exit port, or
      (None, port): the sheet's own port the walk starts at;
    - at: (part, port): where it arrives, over the wire from `came_from`;
    - action: the action def the part performs there;
    - exit: the port of the part it leaves by; None: it leaves by none;
    - new_items: give the action def the items it lacks for the way in and
      the exit (untyped, named after their ports): a new action def;
    - performed_as: which of the part def's perform usages of the action def
      it is (a crossbar forwards once per manager); None: its first.
    """

    sheet: str
    perform: str
    came_from: tuple
    at: tuple
    action: str
    exit: str | None = None
    new_items: bool = False
    performed_as: str | None = None


def walk_step(model: Model, walk: Walk) -> Result:
    """Add the action the part performs where the walk arrives, fed by what
    came before; if its exit leads to the sheet's own port, it leaves there."""
    found = action_ops.performance(model, walk.sheet, walk.perform)
    check_wired(found, walk)
    name = unique_step_name(found.action, walk.action)
    step = {"name": name, "part": walk.at[0], "action": walk.action}
    step["perform"], notes = performance_for_walk(model, found, walk)
    notes += action_ops.add_step(model, walk.sheet, walk.perform, step).notes
    if walk.new_items:
        notes += make_lines(model, found, (name, walk.at[1], walk.exit))
    ingress = line_via(model, found, (name, INGRESS, walk.at[1]))
    notes += feed(model, found, (walk.came_from, ingress))
    if walk.exit is not None:
        egress = line_via(model, found, (name, EGRESS, walk.exit))
        notes += leave_to_sheet(model, found, egress)
    return Result([], notes, {"step": name})


def performance_for_walk(model: Model, found, walk: Walk) -> tuple:
    """(the perform usage that does the step, notes): the one picked, else
    for New action… one the part's def has without items by a port yet, else
    a new one; None when the part's def does not perform the action def yet
    (add_step makes its first)."""
    if walk.performed_as is not None or not walk.new_items:
        return walk.performed_as, []
    owner = performer_def(model, found, walk.at[0])
    performs = performs_of(owner, walk.action)
    if not performs:
        return None, []
    for perform in performs:
        if not has_port_flows(owner, perform["name"]):
            return perform["name"], []
    return another_perform(model, owner, walk)


def performer_def(model: Model, found, part_name: str) -> dict:
    part = action_ops.find_part(found.owner, part_name)
    return model.part_def(short(part["type"]))[2]


def performs_of(owner: dict, action_name: str) -> list[dict]:
    """The part def's perform usages of an action def."""
    return [
        perform
        for perform in owner.get("performs", [])
        if short(perform["type"]) == short(action_name)
    ]


def has_port_flows(owner: dict, perform_name: str) -> bool:
    """Whether any item of the perform usage enters or leaves by a port."""
    return any(
        perform_name in (flow["from"].split(".")[0], flow["to"].split(".")[0])
        for flow in owner.get("flows", [])
    )


def another_perform(model: Model, owner: dict, walk: Walk) -> tuple:
    """Another perform usage of the action def, named for its exit
    (`forwardWriteToM1`). Not on IP: its actions are its own."""
    if action_ops.is_ip(model, owner["name"]):
        raise OpError("ip_actions", f"{owner['name']} is IP: its actions are its own")
    action_name = short(walk.action)
    name = action_ops.unique_perform_name(owner, another_perform_base(walk))
    owner["performs"].append({"name": name, "type": action_name})
    return name, [f"{owner['name']} now also performs {name} : {action_name}."]


def another_perform_base(walk: Walk) -> str:
    base = action_ops.lower_first(short(walk.action))
    if walk.exit is None:
        return base
    return f"{base}To{pascal(walk.exit)}"


def check_wired(found, walk: Walk) -> None:
    """The walk arrives over a wire from where it came from."""
    source = source_end(found, walk.came_from)
    if not has_wire(found.owner, source, walk.at):
        raise OpError(
            "no_wire", f"no wire from {end_text(source)} to {end_text(walk.at)}"
        )


def source_end(found, came_from: tuple) -> tuple:
    """(part, port) the walk comes from; (None, port) for the sheet's own."""
    step, port = came_from
    if step is None:
        return (None, port)
    part = allocated_part(found.owner, found.step_ref(step))
    if part is None:
        raise OpError("not_allocated", f"{step} is not performed by a part yet")
    return (part["name"], port)


def line_via(model: Model, found, wanted: tuple):
    """The line of an action that goes in or out by a port."""
    step, direction, port = wanted
    for placed in placed_actions(model, found):
        if placed.name != step:
            continue
        for line in placed.lines_of(direction):
            if line.end is not None and line.end[1] == port:
                return line
    way = "comes in" if direction == INGRESS else "goes out"
    raise OpError("no_line", f"{step} has no item that {way} by {port}")


def make_lines(model: Model, found, wanted: tuple) -> list[str]:
    """The action's way in, and its exit (if any), each an item of its
    action def by that port, made if it has none."""
    step, way_in, exit_port = wanted
    notes = make_line(model, found, (step, INGRESS, way_in))
    if exit_port is not None:
        notes += make_line(model, found, (step, EGRESS, exit_port))
    return notes


def make_line(model: Model, found, wanted: tuple) -> list[str]:
    """`in item temp_if;` in the action def, by port temp_if of the part (no
    item def yet); nothing if the action already goes that way. Not on IP:
    its actions are its own."""
    step, direction, port = wanted
    if has_line(model, found, wanted):
        return []
    performer = performer_of(model, found, step)
    if action_ops.is_ip(model, performer.def_name):
        raise OpError(
            "ip_actions", f"{performer.def_name} is IP: its actions are its own"
        )
    unported = unported_line(model, found, (step, direction))
    if unported is not None:
        return give_port(model, performer, (unported, port))
    name = unique_parameter_name(performer.action, port)
    item = {"name": name, "direction": direction}
    notes = action_ops.add_action_item(model, performer.action_name, item).notes
    via = {"item": name, "port": port}
    notes += action_ops.set_item_port(
        model, performer.def_name, performer.perform, via
    ).notes
    return notes + [f"{performer.action_name} {gets_or_gives(item)} {name}."]


def unported_line(model: Model, found, wanted: tuple):
    """A line of the action, that way, that says no port yet: another perform
    usage of an action def has its items, but not yet their ports."""
    step, direction = wanted
    for placed in placed_actions(model, found):
        if placed.name != step:
            continue
        for line in placed.lines_of(direction):
            if line.end is None:
                return line
    return None


def give_port(model: Model, performer, line_and_port: tuple) -> list[str]:
    """`flow from port.item to perform.item;` (or the other way) for an item
    the action def has already."""
    line, port = line_and_port
    via = {"item": line.item["name"], "port": port}
    return action_ops.set_item_port(
        model, performer.def_name, performer.perform, via
    ).notes


def has_line(model: Model, found, wanted: tuple) -> bool:
    try:
        line_via(model, found, wanted)
    except OpError:
        return False
    return True


def feed(model: Model, found, where: tuple) -> list[str]:
    """`bind ingress = own;` from the sheet's own port, else `succession
    flow from previous exit to ingress;`."""
    came_from, ingress = where
    step, port = came_from
    if step is None:
        return link_to_sheet(model, (found, port), ingress)
    exit_line = line_via(model, found, (step, EGRESS, port))
    action_ops.add_item_link(found.action, exit_line.ref, ingress.ref)
    return [f"{ingress.ref} gets {exit_line.ref}."]


def leave_to_sheet(model: Model, found, egress) -> list[str]:
    """An exit wired to the sheet's own port: the walk ends there."""
    sheet_port = sheet_port_wired_to(found.owner, egress.end)
    if sheet_port is None:
        return []
    return link_to_sheet(model, (found, sheet_port), egress)


# ---------------------------------------------------------------- the table


def walk_of(args: dict) -> Walk:
    """A walk step as the browser sends it."""
    came_from, at = args["from"], args["at"]
    if not isinstance(came_from, dict) or not isinstance(at, dict):
        raise OpError("bad_request", "from is {step, port}; at is {part, port}")
    return Walk(
        args["sheet"],
        args["perform"],
        (came_from.get("step"), came_from.get("port")),
        (at.get("part"), at.get("port")),
        args["action"],
        args.get("exit"),
        bool(args.get("newItems")),
        args.get("performedAs"),
    )


# name -> (call, required arguments, optional arguments), as ops.OPERATIONS.
WALK_OPERATIONS = {
    "walk_step": (
        action_ops.tracked(lambda m, a: walk_step(m, walk_of(a))),
        ["sheet", "perform", "from", "at", "action"],
        ["exit", "newItems", "performedAs"],
    ),
}

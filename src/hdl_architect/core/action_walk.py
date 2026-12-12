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

The walk makes no actions on a part (decided with the user, 2026-11-29:
define first). A part's actions are defined on its part def (HA 2's
Actions… on a part); the walk offers what is defined. A part that performs
one action def more than once (a crossbar forwards a write to each of its
managers) has a perform usage for each (`forwardWriteToM1`), and the step is
allocated to the one picked.

(The table's operations, set_action_end and set_hop, set one line or one hop
at a time; this adds a whole action whose lines the part def says.)

A part whose action def has steps of its own (0.16) says its ports there,
so the walk links no items (the user, 2026-12-12): it adds the action and
its place in the order (`first a then b;`, the composed action def's steps,
0.17), and the core finds what passes from one to the next over the wires
(core.actions).
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.action_hops import end_text, unique_step_name
from hdl_architect.core.action_links import (
    EGRESS,
    INGRESS,
    link_to_sheet,
    placed_actions,
    sheet_port_wired_to,
)
from hdl_architect.core.action_body import version_of
from hdl_architect.core.actions import allocated_part, has_body, has_wire
from hdl_architect.core.ops import Model, OpError, Result


@dataclass
class Walk:
    """One step of a walk.

    - came_from: (step, port): the action before and its exit port, or
      (None, port): the sheet's own port the walk starts at, or (None, None):
      it starts at the part (the PS starts a write: decided 2026-11-29);
    - at: (part, port): where it arrives, over the wire from `came_from`;
    - action: the action def the part performs there;
    - exit: the port of the part it leaves by; None: it leaves by none;
    - performed_as: which of the part def's perform usages of the action def
      it is (a crossbar forwards once per manager); None: its first.
    """

    sheet: str
    perform: str
    came_from: tuple
    at: tuple
    action: str
    exit: str | None = None
    performed_as: str | None = None


def walk_step(model: Model, walk: Walk) -> Result:
    """Add the action the part performs where the walk arrives, fed by what
    came before; if its exit leads to the sheet's own port, it leaves there.
    A walk can start at a part instead (came_from (None, None): the PS
    starts a register write): its first action is fed by nothing."""
    found = action_ops.performance(model, walk.sheet, walk.perform)
    starts_at_part = walk.came_from == (None, None)
    if not starts_at_part:
        check_wired(found, walk)
    # Named after the perform usage picked (forwardWrite_M2), else the action def.
    name = unique_step_name(found.action, walk.performed_as or walk.action)
    step = {"name": name, "part": walk.at[0], "action": walk.action}
    step["perform"] = walk.performed_as
    notes = action_ops.add_step(model, walk.sheet, walk.perform, step).notes
    if has_body(step_action_def(model, found, name)):
        add_to_order(model, found, name)
        return Result([], notes, {"step": name})
    if not starts_at_part:
        ingress = line_via(model, found, (name, INGRESS, walk.at[1]))
        notes += feed(model, found, (walk.came_from, ingress))
    if walk.exit is not None:
        egress = line_via(model, found, (name, EGRESS, walk.exit))
        notes += leave_to_sheet(model, found, egress)
    return Result([], notes, {"step": name})


ORDER_SCHEMA_VERSION = "0.17"


def step_action_def(model: Model, found, name: str) -> dict:
    """The action def of the composed action's step `name`."""
    step = next(a for a in found.action["actions"] if a["name"] == name)
    return action_ops.action_def(model, step["type"], found.action)[2]


def add_to_order(model: Model, found, name: str) -> None:
    """The step comes last in the composed action's order (0.17). Its
    earlier steps, walked before there was an order, come first as listed."""
    order = found.action.setdefault("steps", [])
    if not order:
        order += [
            {"action": a["name"]} for a in found.action["actions"] if a["name"] != name
        ]
    order.append({"action": name})
    doc = model.docs[found.action_file]
    if version_of(doc["schemaVersion"]) < version_of(ORDER_SCHEMA_VERSION):
        doc["schemaVersion"] = ORDER_SCHEMA_VERSION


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
        args.get("performedAs"),
    )


# name -> (call, required arguments, optional arguments), as ops.OPERATIONS.
WALK_OPERATIONS = {
    "walk_step": (
        action_ops.tracked(lambda m, a: walk_step(m, walk_of(a))),
        ["sheet", "perform", "from", "at", "action"],
        ["exit", "performedAs"],
    ),
}

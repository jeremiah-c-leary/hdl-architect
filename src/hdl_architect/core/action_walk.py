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

from hdl_architect.core import action_ops, part_paths
from hdl_architect.core.action_hops import end_text, unique_step_name
from hdl_architect.core.action_links import (
    EGRESS,
    INGRESS,
    link_to_sheet,
    placed_actions,
    sheet_port_wired_to,
)
from hdl_architect.core.action_body import version_of
from hdl_architect.core.actions import (
    allocation_target,
    has_body,
    unqualified,
)
from hdl_architect.core.ops import Model, OpError, Result, short
from hdl_architect.core.scenario_tree import segments_of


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
        check_wired(model, found, walk)
    # Named after the perform usage picked (forwardWrite_M2), else the action def.
    name = unique_step_name(found.action, walk.performed_as or walk.action)
    step = {"name": name, "part": walk.at[0], "action": walk.action}
    step["perform"] = walk.performed_as
    notes = action_ops.add_step(model, walk.sheet, walk.perform, step).notes
    if is_ordered_step(model, found, name):
        add_to_order(model, found, (name, walk.came_from[0]))
        notes += take_later_whens(model, found, (name, walk.at[0]))
        return Result([], notes, {"step": name})
    if not starts_at_part:
        ingress = line_via(model, found, (name, INGRESS, walk.at[1]))
        notes += feed(model, found, (walk.came_from, ingress))
    if walk.exit is not None:
        egress = line_via(model, found, (name, EGRESS, walk.exit))
        notes += leave_to_sheet(model, found, egress)
    return Result([], notes, {"step": name})


ORDER_SCHEMA_VERSION = "0.17"


def is_ordered_step(model: Model, found, name: str) -> bool:
    """The step joins the composed action's order: its action def has steps
    of its own, or the walk already has an order (a step before it sends
    from its steps: the PS's `send registerWrite via FPD_CSR_2`, which has
    no item to link to the crossbar's; 2026-12-26). The core finds what
    passes from one to the next over the wires."""
    if found.action.get("steps"):
        return True
    return has_body(step_action_def(model, found, name))


def step_action_def(model: Model, found, name: str) -> dict:
    """The action def of the composed action's step `name`."""
    step = next(a for a in found.action["actions"] if a["name"] == name)
    return action_ops.action_def(model, step["type"], found.action)[2]


def add_to_order(model: Model, found, placed: tuple) -> None:
    """The step `name` follows `after`, the step the walk came from (None:
    it follows nothing, a path of its own) in the composed action's order
    (0.17). Its earlier steps, walked before there was an order, come first,
    each a path of its own."""
    name, after = placed
    order = found.action.setdefault("steps", [])
    if not order:
        order += [
            {"action": a["name"]} for a in found.action["actions"] if a["name"] != name
        ]
    entry = {"action": name}
    if after is not None:
        entry["after"] = after
    order.append(entry)
    bump_to_order_version(model, found)


def take_later_whens(model: Model, found, placed: tuple) -> list[str]:
    """The sheet takes in what the new step waits for later by ports wired
    to the sheet's own (`accept : Assert via DacFpga::start_tune;`), up to
    the first When something else feeds: picking TuneDac draws its whole
    conversation (the user, 2026-12-12, building scenarios in the sequence
    diagram)."""
    name, part = placed
    part_def = action_ops.part_of(model, found, part)["type"]
    leaf = action_ops.performed_def(model, part_def, step_type(found, name))
    notes = []
    for segment in segments_of(leaf)[1:]:
        item, port = segment.accept
        sheet_port = sheet_port_of(model, found, (part, port))
        if sheet_port is None:
            break
        entry = {
            "accept": unqualified(item),
            "via": f"{found.owner['name']}::{sheet_port}",
        }
        found.action["steps"].append(entry)
        notes.append(f"{name} then waits for {unqualified(item)} on {sheet_port}.")
    return notes


def step_type(found, name: str) -> str:
    return next(a["type"] for a in found.action["actions"] if a["name"] == name)


def bump_to_order_version(model: Model, found) -> None:
    doc = model.docs[found.action_file]
    if version_of(doc["schemaVersion"]) < version_of(ORDER_SCHEMA_VERSION):
        doc["schemaVersion"] = ORDER_SCHEMA_VERSION


def continue_step(model: Model, at: tuple, taken: tuple) -> Result:
    """The sheet takes `item` in by its own `port` (`accept : Assert via
    DacFpga::start_tune;`, 0.17): it continues the step that waits for it
    there (the user, 2026-12-12: the DAC tune waits on start_tune twice
    after prepare_tune). `at` is (sheet, perform); `taken` (port, item def)."""
    sheet, perform = at
    port, item = taken
    found = action_ops.performance(model, sheet, perform)
    if port not in {p["name"] for p in found.owner.get("ports", [])}:
        raise OpError("not_found", f"{sheet} has no port {port}")
    if not found.action.get("steps"):
        raise OpError("bad_request", "walk a step first: nothing waits yet")
    found.action["steps"].append({"accept": item, "via": f"{sheet}::{port}"})
    bump_to_order_version(model, found)
    return Result([], [f"{sheet} takes {short(item)} in by {port}."])


def trace_back(model: Model, at: tuple, waiting: tuple, sender: tuple) -> Result:
    """What step `waiting` (step, port) waits for comes from a part nothing
    has picked an action for: that part (`sender`: part path, action def)
    does `action`, which sends it there (the user, 2026-12-12: "reaching
    back into the design asking for an action"; slice 3, 2026-12-13).
    Feeding the step's first When, the new step comes before it in the order
    and the step follows it; feeding a later When, it is a path of its own
    and the tree finds the step it continues. `at` is (sheet, perform)."""
    sheet, perform = at
    step, port = waiting
    part, action = sender
    found = action_ops.performance(model, sheet, perform)
    entry = order_entry(found, step)
    receiver = (step_part_path(found, step), port)
    check_sends_to(model, found, (part, action), receiver)
    name = unique_step_name(found.action, action)
    placed = {"name": name, "part": part, "action": action, "perform": None}
    action_ops.add_step(model, sheet, perform, placed)
    if is_first_when(model, found, (step, port)) and "after" not in entry:
        put_before(found.action["steps"], entry, name)
    else:
        found.action["steps"].append({"action": name})
    notes = [f"{name} on {part} sends what {step} waits for on {port}."]
    notes += take_later_whens(model, found, (name, part))
    bump_to_order_version(model, found)
    return Result([], notes, {"step": name})


def order_entry(found, step: str) -> dict:
    for entry in found.action.get("steps", []):
        if entry.get("action") == step:
            return entry
    raise OpError("not_found", f"{step} is not a step of the scenario's order")


def check_sends_to(model: Model, found, sender: tuple, receiver: tuple) -> None:
    """The sender's action def sends something on a port wired to the
    receiver's port (across frames)."""
    part, action = sender
    part_def = action_ops.part_of(model, found, part)["type"]
    leaf = action_ops.performed_def(model, part_def, action)
    for segment in segments_of(leaf):
        for send in segment.sends:
            reached = part_paths.routes(
                found.owner, (part, send.port), action_ops.def_of(model)
            )
            if any(route.end == receiver for route in reached):
                return
    raise OpError(
        "no_wire",
        f"{short(action)} on {part} sends nothing to {receiver[0]}.{receiver[1]}",
    )


def is_first_when(model: Model, found, waiting: tuple) -> bool:
    """The port is the one the step's first When waits on."""
    step, port = waiting
    part = action_ops.part_of(model, found, step_part_path(found, step))
    leaf = action_ops.performed_def(model, part["type"], step_type(found, step))
    segments = segments_of(leaf)
    return (
        bool(segments)
        and segments[0].accept is not None
        and (segments[0].accept[1] == port)
    )


def put_before(order: list[dict], entry: dict, name: str) -> None:
    """The new step comes first; the step it feeds follows it."""
    order.insert(order.index(entry), {"action": name})
    entry["after"] = name


def remove_from_step(model: Model, at: tuple, step: str) -> Result:
    """Take back a pick in the sequence (the user, 2026-12-13): the step, every
    step that follows it (`after`, all the way down), and what the sheet takes
    in for them alone (their later Whens on the sheet's ports). The arrival
    the step took is open again. `at` is (sheet, perform)."""
    sheet, perform = at
    found = action_ops.performance(model, sheet, perform)
    order = found.action.get("steps", [])
    if not any(entry.get("action") == step for entry in order):
        raise OpError("not_found", f"{step} is not a step of the scenario's order")
    gone = step_and_followers(order, step)
    taken = accepts_taken_by(model, found, gone)
    found.action["steps"] = [e for e in order if not any(e is t for t in taken)]
    for name in reversed(gone):
        action_ops.delete_step(model, sheet, perform, name)
    return Result([], [removed_text(gone, taken)], {"removed": gone})


def step_and_followers(order: list[dict], step: str) -> list[str]:
    """The step and the steps that follow it, in the order."""
    gone = [step]
    for entry in order:
        if entry.get("after") in gone and entry["action"] not in gone:
            gone.append(entry["action"])
    return gone


def accepts_taken_by(model: Model, found, gone: list[str]) -> list[dict]:
    """The sheet's accepts after a removed step that take in what it waits
    for on a sheet port, unless a step that stays waits for the same."""
    stays = [e["action"] for e in found.action["steps"] if "action" in e]
    kept_waits = set()
    for name in stays:
        if name not in gone:
            kept_waits |= sheet_whens(model, found, name)
    taken = []
    for name in gone:
        waits = sheet_whens(model, found, name) - kept_waits
        taken += [
            e
            for e in accepts_after(found.action["steps"], name)
            if accept_key(e) in waits
        ]
    return taken


def accepts_after(order: list[dict], name: str) -> list[dict]:
    """The accepts that come after the step `name` in the order."""
    start = next(i for i, e in enumerate(order) if e.get("action") == name)
    return [e for e in order[start + 1 :] if "accept" in e]


def sheet_whens(model: Model, found, name: str) -> set[tuple]:
    """(item, "Sheet::port") for each When of the step on a port wired to
    the sheet's own."""
    path = step_part_path(found, name)
    if path is None:
        return set()
    part = action_ops.part_of(model, found, path)
    leaf = action_ops.performed_def(model, part["type"], step_type(found, name))
    whens = set()
    for segment in segments_of(leaf):
        if segment.accept is None:
            continue
        item, port = segment.accept
        sheet_port = sheet_port_of(model, found, (path, port))
        if sheet_port is not None:
            whens.add((unqualified(item), f"{found.owner['name']}::{sheet_port}"))
    return whens


def accept_key(entry: dict) -> tuple:
    return (unqualified(entry["accept"]), entry["via"])


def removed_text(gone: list[str], taken: list[dict]) -> str:
    text = f"Removed {', '.join(gone)}"
    if taken:
        text += f", and {len(taken)} thing(s) the sheet took in for them"
    return text + "."


def step_part_path(found, name: str) -> str | None:
    """The path of the part a step is allocated to ("A.B.DAC_SPI")."""
    target = allocation_target(found.owner, found.step_ref(name))
    return target[0] if target else None


def sheet_port_of(model: Model, found, end: tuple) -> str | None:
    """The sheet's own port a part's port leads to, across frames."""
    return part_paths.sheet_port_of(found.owner, end, action_ops.def_of(model))


def check_wired(model: Model, found, walk: Walk) -> None:
    """The walk arrives over a wire from where it came from (across frames)."""
    source = source_end(found, walk.came_from)
    if not part_paths.is_wired(found.owner, source, walk.at, action_ops.def_of(model)):
        raise OpError(
            "no_wire", f"no wire from {end_text(source)} to {end_text(walk.at)}"
        )


def source_end(found, came_from: tuple) -> tuple:
    """(part, port) the walk comes from; (None, port) for the sheet's own."""
    step, port = came_from
    if step is None:
        return (None, port)
    path = step_part_path(found, step)
    if path is None:
        raise OpError("not_allocated", f"{step} is not performed by a part yet")
    return (path, port)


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
    "continue_step": (
        action_ops.tracked(
            lambda m, a: continue_step(
                m, (a["sheet"], a["perform"]), (a["port"], a["item"])
            )
        ),
        ["sheet", "perform", "port", "item"],
        [],
    ),
    "trace_back": (
        action_ops.tracked(
            lambda m, a: trace_back(
                m,
                (a["sheet"], a["perform"]),
                (a["step"], a["port"]),
                (a["part"], a["action"]),
            )
        ),
        ["sheet", "perform", "step", "port", "part", "action"],
        [],
    ),
    "remove_from_step": (
        action_ops.tracked(
            lambda m, a: remove_from_step(m, (a["sheet"], a["perform"]), a["step"])
        ),
        ["sheet", "perform", "step"],
        [],
    ),
}

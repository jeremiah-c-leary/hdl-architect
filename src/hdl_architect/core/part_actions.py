"""A part def's actions, defined before any step uses them (HA 2's Actions…
on a part, decided with the user 2026-11-29: define first).

A part def's action is a perform usage of an action def; each of the action
def's items travels by a port of the part def, said by a flow:

    part def TIMESTAMP {
        perform action enableCounter : EnableCounter;
        flow from csr.write to enableCounter.write;
        flow from enableCounter.writeResponse to csr.writeResponse;
    }

The port is chosen first, then one of the items it carries that way (its
own or its interface's, core.port_items): the action def's item is named and
typed after it. One action def performed more than once (on five ports, or a
crossbar's managers) has a perform usage for each, its items the action
def's, each perform usage with its own ports.

Each operation is one undo step in HA 2.
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.ops import Model, OpError, Result, _port, ident, short
from hdl_architect.core.port_items import ops_port_defs, port_items


@dataclass
class Line:
    """One item of a part's action, by a port: `direction` ("in" or "out"),
    the port, and the port's item it travels as."""

    direction: str
    port: str
    port_item: str


def add_part_action(model: Model, def_name: str, spec: dict) -> Result:
    """The part def performs action def `spec["action"]` (made if new) as
    perform usage `spec["name"]` (else named after the action def). For an
    action def that has items, `spec["ports"]` says which port each travels
    by: {item: port} (the port's item of the same name), or {item: {"port",
    "portItem"}}; the port must carry that item that way (checked before
    any change)."""
    ports = {
        item: port_choice(item, via) for item, via in (spec.get("ports") or {}).items()
    }
    check_ports_carry(model, def_name, (spec["action"], ports))
    added = action_ops.add_perform(model, def_name, spec["action"], spec.get("name"))
    perform = added.data["name"]
    notes = list(added.notes)
    for item, (port, port_item) in ports.items():
        via = {"item": item, "port": port, "portItem": port_item}
        notes += action_ops.set_item_port(model, def_name, perform, via).notes
    return Result([], notes, data={"name": perform})


def port_choice(item: str, via) -> tuple[str, str]:
    """(port, the port's item): `csr`, or {"port": "csr", "portItem": "readRequest"}."""
    if isinstance(via, dict):
        return via["port"], via.get("portItem") or item
    return via, item


def check_ports_carry(model: Model, def_name: str, wanted: tuple) -> None:
    """Each item of the action def travels by a port that carries it."""
    action, ports = wanted
    if not ports:
        return
    definition = action_ops.action_def(model, action)[2]
    for item, (port, port_item) in ports.items():
        direction = action_ops.find_parameter(definition, item)["direction"]
        carried_item(model, (def_name, Line(direction, port, port_item)))


def add_action_line(model: Model, def_name: str, perform: str, line: Line) -> Result:
    """The action gets (in) or gives (out) the port's item: the action def's
    item of that name and direction is used if it has one this perform usage
    gives no port yet; else a new item, named and typed after the port's."""
    found = action_ops.performance(model, def_name, perform)
    carried = carried_item(model, (def_name, line))
    item = unported_item(found, line.direction, carried["name"])
    notes = []
    if item is None:
        item = new_item(found.action, line.direction, carried)
        notes = action_ops.add_action_item(model, found.action["name"], item).notes
    via = {"item": item["name"], "port": line.port, "portItem": carried["name"]}
    notes += action_ops.set_item_port(model, def_name, perform, via).notes
    return Result([], notes, data={"item": item["name"]})


def carried_item(model: Model, where: tuple) -> dict:
    """The port's item (its own or its interface's) the line travels as;
    refused if the port does not carry it that way."""
    def_name, line = where
    if line.direction not in action_ops.DIRECTIONS:
        raise OpError("bad_request", 'direction must be "in" or "out"')
    port = _port(model, def_name, line.port)[3]
    for item in port_items(ops_port_defs(model), port):
        if item["name"] == line.port_item:
            check_direction(port, item, line.direction)
            return item
    raise OpError("not_found", f"port {ident(port)} carries no item {line.port_item}")


def check_direction(port: dict, item: dict, direction: str) -> None:
    if item["direction"] != direction:
        raise OpError(
            "direction",
            f"{ident(port)}.{item['name']} is {item['direction']}, not {direction}",
        )


def unported_item(found, direction: str, name: str) -> dict | None:
    """The action def's item of that name and direction, if this perform
    usage says no port for it yet (another perform usage of the same action
    def may)."""
    for item in found.action.get("parameters", []):
        if item["name"] == name and item["direction"] == direction:
            if not has_port(found, item["name"]):
                return item
    return None


def has_port(found, item_name: str) -> bool:
    ref = f"{found.perform['name']}.{item_name}"
    return any(
        action_ops.is_port_flow(found.owner, flow, ref)
        for flow in found.owner.get("flows", [])
    )


def new_item(action: dict, direction: str, carried: dict) -> dict:
    """A new item of the action def, named and typed after the port's."""
    taken = {item["name"] for item in action.get("parameters", [])}
    name, number = carried["name"], 2
    while name in taken:
        name, number = f"{carried['name']}_{number}", number + 1
    item = {"name": name, "direction": direction}
    if carried.get("type"):
        item["type"] = short(carried["type"])
    return item


def move_action_line(model: Model, def_name: str, perform: str, change: dict) -> Result:
    """The action's item travels by another port (as one of its items of the
    same direction): `change` is {"item", "port", "portItem"}."""
    via = {"item": change["item"], "port": change["port"]}
    via["portItem"] = change["portItem"]
    found = action_ops.performance(model, def_name, perform)
    direction = action_ops.find_parameter(found.action, change["item"])["direction"]
    carried_item(model, (def_name, Line(direction, change["port"], change["portItem"])))
    return action_ops.set_item_port(model, def_name, perform, via)


def delete_part_action_def(model: Model, def_name: str, action: str) -> Result:
    """The part def no longer performs action def `action` at all: each of
    its perform usages goes (with its flows and its steps' allocations), and
    the action def too unless another part def performs it or a step is of
    it. One undo step (HA 2's ✕ on an action def's group)."""
    from hdl_architect.core.action_groups import is_used

    owner = model.part_def(def_name)[2]
    performs = [
        perform["name"]
        for perform in owner.get("performs", [])
        if short(perform["type"]) == short(action)
    ]
    if not performs:
        raise OpError("not_found", f"{def_name} does not perform {action}")
    notes = []
    for perform in performs:
        notes += action_ops.delete_perform(model, def_name, perform).notes
    if is_used(model, short(action)):
        return Result([], notes + [f"{action} is used elsewhere: kept."])
    home = model.action_defs[short(action)][1]
    home["actionDefs"].remove(model.action_defs[short(action)][2])
    action_ops.drop_if_empty(home, "actionDefs")
    model.reindex()
    return Result([], notes + [f"Deleted action def {action}."])


def add_action_def(model: Model, def_name: str, spec: dict) -> Result:
    """A new action def for part def `def_name` (in its package), performed
    by nothing yet: HA 2's Action defs tab, before + Perform action. spec =
    {name, doc?}."""
    from hdl_architect.core.ops import _def_names

    name = spec.get("name")
    action_ops.check_name(name, "action def")
    if name in _def_names(model):
        raise OpError("exists", f"{name} is already the name of a definition")
    file, package, _ = model.part_def(def_name)
    definition = {"name": name}
    if spec.get("doc"):
        definition["doc"] = spec["doc"]
    package.setdefault("actionDefs", []).append(definition)
    model.reindex()
    return Result({file}, data={"name": name})


def delete_action_def(model: Model, name: str) -> Result:
    """Delete an action def nothing performs or uses as a step."""
    from hdl_architect.core.action_groups import is_used

    file, home, definition = action_ops.action_def(model, name)
    if is_used(model, short(name)):
        raise OpError(
            "in_use", f"{name} is performed or used as a step: remove that first"
        )
    home["actionDefs"].remove(definition)
    action_ops.drop_if_empty(home, "actionDefs")
    model.reindex()
    return Result({file})


# name -> (call, required arguments, optional arguments), as ops.OPERATIONS.
PART_ACTION_OPERATIONS = {
    "add_part_action": (
        lambda m, a: add_part_action(
            m,
            a["def"],
            {"action": a["action"], "name": a.get("name"), "ports": a.get("ports")},
        ),
        ["def", "action"],
        ["name", "ports"],
    ),
    "add_action_line": (
        lambda m, a: add_action_line(
            m, a["def"], a["perform"], Line(a["direction"], a["port"], a["portItem"])
        ),
        ["def", "perform", "direction", "port", "portItem"],
        [],
    ),
    "delete_part_action_def": (
        lambda m, a: delete_part_action_def(m, a["def"], a["action"]),
        ["def", "action"],
        [],
    ),
    "add_action_def": (
        lambda m, a: add_action_def(
            m, a["def"], {"name": a["name"], "doc": a.get("doc")}
        ),
        ["def", "name"],
        ["doc"],
    ),
    "delete_action_def": (
        lambda m, a: delete_action_def(m, a["name"]),
        ["name"],
        [],
    ),
    "move_action_line": (
        lambda m, a: move_action_line(
            m,
            a["def"],
            a["perform"],
            {"item": a["item"], "port": a["port"], "portItem": a["portItem"]},
        ),
        ["def", "perform", "item", "port", "portItem"],
        [],
    ),
}

PART_ACTION_OPERATIONS = {
    name: (action_ops.tracked(call), required, optional)
    for name, (call, required, optional) in PART_ACTION_OPERATIONS.items()
}

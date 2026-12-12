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

import copy
from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.action_body import version_of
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
    definition = action_ops.action_def(model, action, owner)[2]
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
    if is_used(model, definition):
        return Result([], notes + [f"{action} is used elsewhere: kept."])
    home = model.action_defs[model.qualified_of(definition)][1]
    home["actionDefs"].remove(definition)
    action_ops.drop_if_empty(home, "actionDefs")
    model.reindex()
    return Result([], notes + [f"Deleted action def {action}."])


def add_action_def(model: Model, def_name: str, spec: dict) -> Result:
    """A new action def owned by part def `def_name` (0.13), performed by
    nothing yet: HA 2's Action defs tab, before + Perform action. spec =
    {name, doc?}. Its name need be new only in the part def."""
    name = spec.get("name")
    action_ops.check_name(name, "action def")
    file, _, owner = model.part_def(def_name)
    definition = {"name": name}
    if spec.get("doc"):
        definition["doc"] = spec["doc"]
    action_ops.add_owned_action_def(model, owner, definition)
    return Result(
        {file}, data={"name": name, "qualified": model.qualified_of(definition)}
    )


def copy_action_def(model: Model, def_name: str, action: str, name: str) -> Result:
    """A copy of action def `action` (one the part def owns, or one it can
    see), owned by part def `def_name` as `name` (the user, 2026-12-12: the
    crossbar forwards to each manager in an action def of its own). Its
    description, items, internal items with their values, steps and
    breakdown are copied. It is performed under its own name, lower first
    (the user, 2026-12-12: "there doesn't seem to be a decision I need to
    make there"): that perform moves to it if it performs the original (the
    crossbar's forwardWriteM1, with the scenario steps allocated to it),
    else a new one is made. Its file takes the original's schema version if
    that is later."""
    file, _, owner = model.part_def(def_name)
    source_file, _, original = action_ops.action_def(model, action, owner)
    action_ops.check_name(name, "action def")
    made = copy.deepcopy(original)
    made["name"] = name
    action_ops.add_owned_action_def(model, owner, made)
    source, target = model.docs[source_file], model.docs[file]
    if version_of(source["schemaVersion"]) > version_of(target["schemaVersion"]):
        target["schemaVersion"] = source["schemaVersion"]
    notes = [f"Copied {original['name']} as {name}."]
    notes += perform_copy(model, def_name, (original, made))
    return Result({file}, notes, {"name": name, "qualified": model.qualified_of(made)})


def perform_copy(model: Model, def_name: str, pair: tuple) -> list[str]:
    """The copy's perform, named after it: moved from the original, or new."""
    original, made = pair
    owner = model.part_def(def_name)[2]
    perform_name = action_ops.lower_first(made["name"])
    existing = next(
        (p for p in owner.get("performs", []) if p["name"] == perform_name), None
    )
    if existing is None:
        action_ops.add_perform(model, def_name, made["name"], perform_name)
        return [f"{def_name} performs it as {perform_name}."]
    if not model.means(existing["type"], original, owner):
        return [
            f"{perform_name} performs {short(existing['type'])}, not "
            f"{original['name']}: perform {made['name']} on Perform actions."
        ]
    existing["type"] = model.reference(made, owner)
    moved = retarget_steps(model, (owner, perform_name), made)
    return [f"{perform_name} now performs {made['name']}" + steps_text(moved)]


def retarget_steps(model: Model, performed: tuple, made: dict) -> int:
    """The scenario steps allocated to a part's perform become steps of the
    perform's new action def. Returns how many."""
    owner, perform_name = performed
    moved = 0
    for _, _, sheet in list(model.part_defs.values()):
        for allocation in sheet.get("allocations", []):
            if allocated_to(model, (sheet, allocation), (owner, perform_name)):
                retarget_step(model, (sheet, allocation["from"]), made)
                moved += 1
    return moved


def allocated_to(model: Model, where: tuple, performed: tuple) -> bool:
    """Whether an allocation names a part of the owner's def and that perform."""
    sheet, allocation = where
    owner, perform_name = performed
    part_name, _, its_perform = allocation["to"].partition(".")
    if its_perform != perform_name:
        return False
    part = next((p for p in sheet.get("parts", []) if p["name"] == part_name), None)
    return part is not None and model.means(part["type"], owner, sheet)


def retarget_step(model: Model, where: tuple, made: dict) -> None:
    sheet, step_ref = where
    scenario, _, step_name = step_ref.partition(".")
    found = action_ops.performance(model, sheet["name"], scenario)
    step = action_ops.find_step(found.action, step_name)
    step["type"] = model.reference(made, found.action)
    model.ensure_def_import(
        found.action_package, model.action_defs, model.qualified_of(made)
    )


def steps_text(moved: int) -> str:
    if not moved:
        return "."
    return f", and the {moved} scenario step(s) allocated to it are of it."


def delete_action_def(model: Model, name: str) -> Result:
    """Delete an action def nothing performs or uses as a step."""
    from hdl_architect.core.action_groups import is_used

    file, home, definition = action_ops.action_def(model, name)
    if is_used(model, definition):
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
    "copy_action_def": (
        lambda m, a: copy_action_def(m, a["def"], a["action"], a["name"]),
        ["def", "action", "name"],
        [],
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

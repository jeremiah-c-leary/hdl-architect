"""Operations on performed actions: what a part def does, its steps, who
performs each step, and which port each item uses. (The walk that reads
them, with the statuses and the missing-wire checks, is core/actions.py.)

Where things live in the model (examples/wifi_router shows it):

- A part def performs an action def: `performs` on the part def.
- A composed action def has steps (`actions`), each typed by an action def;
  the items between steps are `flows` of the action def, and its own items
  are `bindings` (`bind receiveFrame.ethFrame = cmdFrame;`).
- The sheet (the part def that performs the composed action) allocates each
  step to one of its parts' perform usages: `allocations`,
  `readTemperature.readSensor` to `temp_if.readSensor`. That part's def must
  perform the step's action def; naming the perform usage says which, when it
  performs the action def more than once (a crossbar's forward to each
  manager). An older allocation to the part alone (`temp_if`) means its first.
- Which port an item of a performed action uses is a flow on the part def,
  between the port's own item and the action's item:
  `flow from temp_read.request to readSensor.request;`.

The rules, decided with the user (HANDOFF decision 13, revised 2026-11-29):

- Define first: a part def's actions are defined on the part def (its
  perform usages, their items and the ports they use: HA 2's Actions… on a
  part), and a step uses one of them. A step given to a part that does not
  perform its action def is refused: nothing makes a part perform an action
  on the way. (Until 2026-11-29 it was top-down: the step made the part
  perform it.)
- IP is a part def like any other: its actions are defined the same way.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from hdl_architect.core import part_paths
from hdl_architect.core.actions import allocation_target
from hdl_architect.core.port_items import carrying_view, ops_port_defs
from hdl_architect.core.ops import (
    NAME_RE,
    Model,
    OpError,
    Result,
    _part_generals,
    _port,
    ident,
    pascal,
    short,
)

# Part kinds that are IP: they bring their own performed actions.
IP_KINDS = {"VendorIp", "UserIp", "HardMacro"}
DIRECTIONS = ("in", "out")


@dataclass
class Performance:
    """A part def's perform of an action def, and that action def."""

    file: str  # the part def's file
    package: dict
    owner: dict  # the part def
    perform: dict
    action_file: str
    action_package: dict
    action: dict  # the action def

    def step_ref(self, step: str) -> str:
        """How the part def's allocations name a step: `perform.step`."""
        return f"{self.perform['name']}.{step}"


# ---------------------------------------------------------------- lookups


def action_def(
    model: Model, name: str, context: dict | None = None
) -> tuple[str, dict, dict]:
    """(file, home, action def) the name means, read where it is written:
    in `context` (a part def, or an action def) a part def's own action
    defs come first (0.13). `home` holds it: its package, or its part def."""
    entry = model.action_defs.get(name, owner=model.scope_of(context))
    if entry is None:
        raise OpError("not_found", f"no action def {name}")
    return entry


def performed_def(model: Model, performer: str | None, action: str) -> dict:
    """The action def a step's part performs by that name: the part def's
    own first (0.13), else the one the name means in the model."""
    context = model.part_def(performer)[2] if performer else None
    return action_def(model, action, context)[2]


def find_perform(owner: dict, name: str) -> dict:
    for perform in owner.get("performs", []):
        if perform["name"] == name:
            return perform
    raise OpError("not_found", f"{owner['name']} does not perform {name}")


def performance(model: Model, def_name: str, perform_name: str) -> Performance:
    file, package, owner = model.part_def(def_name)
    perform = find_perform(owner, perform_name)
    action_file, action_package, action = action_def(model, perform["type"], owner)
    return Performance(
        file, package, owner, perform, action_file, action_package, action
    )


def find_step(action: dict, name: str) -> dict:
    for step in action.get("actions", []):
        if step["name"] == name:
            return step
    raise OpError("not_found", f"{action['name']} has no step {name}")


def find_part(owner: dict, name: str) -> dict:
    for part in owner.get("parts", []):
        if part["name"] == name:
            return part
    raise OpError("not_found", f"{owner['name']} has no part {name}")


def def_of(model: Model):
    """How the operations read a part's def, for core.part_paths."""
    return lambda reference, _context: model.part_def(short(reference))[2]


def part_of(model: Model, found: Performance, path: str) -> dict:
    """The part a path names from the sheet down ("A.B.DAC_SPI"; 2026-12-13)."""
    part = part_paths.part_at(found.owner, path, def_of(model))
    if part is None:
        raise OpError("not_found", f"{found.owner['name']} has no part {path}")
    return part


def find_parameter(action: dict, name: str) -> dict:
    for parameter in action.get("parameters", []):
        if parameter["name"] == name:
            return parameter
    raise OpError("not_found", f"{action['name']} has no item {name}")


def perform_of(owner: dict, action_name: str) -> dict | None:
    """The part def's perform of an action def, if it has one."""
    for perform in owner.get("performs", []):
        if short(perform["type"]) == short(action_name):
            return perform
    return None


def is_ip(model: Model, def_name: str) -> bool:
    return bool(IP_KINDS & _part_generals(model, def_name))


def lower_first(name: str) -> str:
    """`ReadSensor` -> `readSensor` (a usage named after its definition); a
    leading acronym is lowered whole: `LED_follows_BTN0` -> `led_follows_BTN0`,
    `DACTune` -> `dacTune` (the button LED trial, 2026-12-20, got
    `lED_follows_BTN0`). HA 2 names them the same (model.js usageNameOf)."""
    capitals = len(name) - len(name.lstrip(ASCII_CAPITALS))
    if capitals > 1 and name[capitals : capitals + 1].islower():
        capitals -= 1  # DACTune: the T starts the next word
    capitals = max(capitals, 1)
    return name[:capitals].lower() + name[capitals:]


ASCII_CAPITALS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def check_name(name: str, what: str) -> None:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError(
            "bad_name",
            f'"{name}" is not a legal {what} name: a letter, then letters, '
            "digits and single underscores.",
        )


def drop_if_empty(owner: dict, key: str) -> None:
    if key in owner and not owner[key]:
        del owner[key]


def names_step(end: str, step: str) -> bool:
    """Whether a flow or binding end (`step.item`) is on `step`."""
    return end.split(".")[0] == step


# ---------------------------------------------------------------- action defs


def new_action_def(
    model: Model, def_name: str, action_name: str, owned=True
) -> list[str]:
    """Make action def `action_name` for part def `def_name`, the part that
    will perform it: owned by it (0.13: action defs local to the part def,
    the user 2026-12-04), or in its package (a sheet's scenarios, filed in
    groups). Returns the note to show."""
    check_name(action_name, "action def")
    _, package, owner = model.part_def(def_name)
    if owned:
        add_owned_action_def(model, owner, {"name": action_name})
        return [f"New action def {action_name}, owned by {owner['name']}."]
    if model.action_defs.get(action_name) is not None:
        raise OpError("exists", f"there is already an action def {action_name}")
    package.setdefault("actionDefs", []).append({"name": action_name})
    model.reindex()
    return [
        f"New action def {action_name} in package {model.package_name[id(package)]}."
    ]


def add_owned_action_def(model: Model, owner: dict, definition: dict) -> None:
    """Put an action def in the part def `owner`; its name must be new there."""
    if any(a["name"] == definition["name"] for a in owner.get("actionDefs", [])):
        raise OpError(
            "exists", f"{owner['name']} already has an action def {definition['name']}"
        )
    owner.setdefault("actionDefs", []).append(definition)
    model.reindex()


def performed_names(model: Model, def_name: str) -> str:
    performs = model.part_def(def_name)[2].get("performs", [])
    return ", ".join(short(p["type"]) for p in performs) or "none yet"


def unique_perform_name(owner: dict, base: str) -> str:
    taken = {perform["name"] for perform in owner.get("performs", [])}
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    return name


# ---------------------------------------------------------------- performs


def add_perform(
    model: Model, def_name: str, action: str, name: str | None = None, owned=True
) -> Result:
    """Part def `def_name` performs action def `action` (made in its package
    if there is none by that name; for IP too, as this is how its own model
    says what it performs). The perform is named
    `name`, or after the action def (`ReadSensor` -> `readSensor`). A part
    def may perform one action def more than once (a crossbar forwards to
    each manager), each perform usage named."""
    file, package, owner = model.part_def(def_name)
    if perform_of(owner, action) and name is None:
        raise OpError(
            "exists",
            f"{def_name} already performs {action}: name the other perform usage",
        )
    name = name or lower_first(short(action))
    check_name(name, "perform")
    if any(perform["name"] == name for perform in owner.get("performs", [])):
        raise OpError("exists", f"{def_name} already performs an action {name}")
    notes = []
    scope = model.qualified_of(owner)
    if model.action_defs.visible(action, scope) is None:  # IP too: models the IP
        notes = new_action_def(model, def_name, action, owned)
    _, _, definition = action_def(model, action, owner)
    reference = model.reference(definition, owner)
    owner.setdefault("performs", []).append({"name": name, "type": reference})
    model.ensure_def_import(package, model.action_defs, model.qualified_of(definition))
    return Result([], notes, data={"name": name})


def delete_perform(model: Model, def_name: str, perform: str) -> Result:
    """The part def no longer performs it: the perform goes, with its flows
    (which ports its items use) and its steps' allocations. The action def
    stays."""
    file, _, owner = model.part_def(def_name)
    owner["performs"].remove(find_perform(owner, perform))
    drop_if_empty(owner, "performs")
    flows = remove_matching(owner, "flows", lambda flow: on_perform(flow, perform))
    allocations = remove_matching(
        owner,
        "allocations",
        lambda allocation: allocation["from"].startswith(f"{perform}."),
    )
    notes = []
    if flows:
        notes.append(f"Removed {flows} flow(s): which ports {perform}'s items use.")
    if allocations:
        notes.append(f"Removed {allocations} allocation(s) of {perform}'s steps.")
    return Result([], notes)


def on_perform(flow: dict, perform: str) -> bool:
    return perform in (flow["from"].split(".")[0], flow["to"].split(".")[0])


def remove_matching(owner: dict, key: str, matches) -> int:
    """Remove the entries of owner[key] that match; returns how many."""
    entries = owner.get(key, [])
    kept = [entry for entry in entries if not matches(entry)]
    removed = len(entries) - len(kept)
    if removed:
        owner[key] = kept
        drop_if_empty(owner, key)
    return removed


# ---------------------------------------------------------------- steps


def add_step(
    model: Model,
    sheet: str,
    perform: str,
    step: dict,
) -> Result:
    """Add a step to the action that `sheet` performs as `perform`, performed
    by one of the sheet's parts. `step` is {"name", "part", "action"?}: its
    action def is `action`, or one named after the step (`decodeCommand` ->
    `DecodeCommand`), made in the part's package if there is none. With
    "perform", the step is that perform usage of the part's def (one of the
    step's action def), else its first of the action def."""
    found = performance(model, sheet, perform)
    name = step["name"]
    check_name(name, "step")
    if any(s["name"] == name for s in found.action.get("actions", [])):
        raise OpError("exists", f"{found.action['name']} already has a step {name}")
    performer = short(part_of(model, found, step["part"])["type"])
    action_name = step.get("action") or pascal(name)
    check_not_inside_itself(model, found.action, (performer, action_name))
    check_performs(model, performer, action_name)
    check_chosen_perform(model, performer, (action_name, step.get("perform")))
    notes = []
    definition = performed_def(model, performer, action_name)
    found.action.setdefault("actions", []).append(
        {"name": name, "type": model.reference(definition, found.action)}
    )
    model.ensure_def_import(
        found.action_package, model.action_defs, model.qualified_of(definition)
    )
    choice = {"part": step["part"], "action": action_name}
    choice["perform"] = step.get("perform")
    allocate(found, name, perform_target(model, found, choice))
    return Result([], notes)


def allocate(found: Performance, step: str, target: str) -> None:
    """`allocate perform.step to part.perform;` on the sheet, replacing any
    other."""
    ref = found.step_ref(step)
    remove_matching(found.owner, "allocations", lambda a: a["from"] == ref)
    found.owner.setdefault("allocations", []).append({"from": ref, "to": target})


def perform_target(model: Model, found: Performance, choice: dict) -> str:
    """`part.perform`: the perform usage of the part's def that does a step.
    `choice` is {"part", "action", "perform"?}: the named perform usage (it
    must be of the action def), else the part def's first of the action def."""
    part = part_of(model, found, choice["part"])
    owner = model.part_def(short(part["type"]))[2]
    perform = chosen_perform(owner, choice["action"], choice.get("perform"))
    return f"{choice['part']}.{perform['name']}"


def check_performs(model: Model, performer: str, action_name: str) -> None:
    """Define first: the part def must perform the action def already."""
    if perform_of(model.part_def(performer)[2], action_name) is None:
        raise OpError(
            "not_performed",
            f"{performer} does not perform {short(action_name)}: define it "
            f"first (Actions… on the part)",
        )


def check_chosen_perform(model: Model, performer: str, chosen: tuple) -> None:
    """Before any change: a perform usage named for a step must be one of
    the step's action def. `chosen` is (action def, perform usage or None)."""
    action_name, perform_name = chosen
    if perform_name is not None:
        chosen_perform(model.part_def(performer)[2], action_name, perform_name)


def chosen_perform(owner: dict, action_name: str, perform_name: str | None) -> dict:
    if perform_name is None:
        return first_perform_of(owner, action_name)
    perform = find_perform(owner, perform_name)
    if short(perform["type"]) != short(action_name):
        raise OpError(
            "not_performed",
            f"{owner['name']}.{perform_name} performs {short(perform['type'])}, "
            f"not {short(action_name)}",
        )
    return perform


def first_perform_of(owner: dict, action_name: str) -> dict:
    perform = perform_of(owner, action_name)
    if perform is None:
        raise OpError(
            "not_performed", f"{owner['name']} does not perform {short(action_name)}"
        )
    return perform


def set_step_part(
    model: Model, sheet: str, perform: str, step: str, choice: dict
) -> Result:
    """Another part of the sheet performs the step; its def must perform the
    step's action def already. `choice` is {"part", "perform"?}: which of
    the part def's perform usages does it."""
    found = performance(model, sheet, perform)
    action_name = find_step(found.action, step)["type"]
    performer = short(part_of(model, found, choice["part"])["type"])
    check_performs(model, performer, action_name)
    check_chosen_perform(model, performer, (action_name, choice.get("perform")))
    notes = []
    target = {"part": choice["part"], "action": action_name}
    target["perform"] = choice.get("perform")
    allocate(found, step, perform_target(model, found, target))
    return Result([], notes)


def set_step_action(
    model: Model, sheet: str, perform: str, step: str, action: str
) -> Result:
    """The step is another action def, one its part performs already. Flows
    to items the new def does not have go."""
    found = performance(model, sheet, perform)
    the_step = find_step(found.action, step)
    performer = step_performer(found, step)
    performed_def(model, performer, action)  # it must exist
    check_not_inside_itself(model, found.action, (performer, action))
    if performer:
        check_performs(model, performer, action)
    notes = []
    definition = performed_def(model, performer, action)
    the_step["type"] = model.reference(definition, found.action)
    reallocate(model, found, the_step)
    model.ensure_def_import(
        found.action_package, model.action_defs, model.qualified_of(definition)
    )
    kept = {p["name"] for p in definition.get("parameters", [])}
    notes += remove_step_ends(found.action, step, kept)
    return Result([], notes)


def set_step_perform(model: Model, sheet: str, perform: str, change: dict) -> Result:
    """The step is another of its part's perform usages (`forwardWrite_M2`):
    `change` is {"step", "performedAs"}. Its action def becomes that perform
    usage's (flows to items it does not have go), then the step is
    allocated to it. One undo step (made for HA 2's Steps tab, removed 2026-12-12)."""
    found = performance(model, sheet, perform)
    step = change["step"]
    part = allocated_part_name(found, step)
    if part is None:
        raise OpError("no_part", f"{step} has no part yet: choose its part first")
    performer = short(part_of(model, found, part)["type"])
    chosen = find_perform(model.part_def(performer)[2], change["performedAs"])
    notes = []
    if short(chosen["type"]) != find_step(found.action, step)["type"]:
        notes += set_step_action(model, sheet, perform, step, chosen["type"]).notes
    target = {"part": part, "perform": chosen["name"]}
    notes += set_step_part(model, sheet, perform, step, target).notes
    return Result([], notes)


def check_not_inside_itself(model: Model, outer: dict, step: tuple) -> None:
    """A step's action def must not be, or contain, the action def it is a
    step of: an action inside itself (WriteImuRegister performed at two
    levels and walked at the lower one, 2026-12-01). `step` is (the def of
    the step's part or None, its action def's name): the name is read in
    that part def, as every crossbar IP owns a ForwardWrite (2026-12-26)."""
    performer, name = step
    context = model.part_def(performer)[2] if performer else None
    entry = model.action_defs.get(name, owner=model.scope_of(context))
    todo, seen = [entry[2]] if entry else [], set()
    while todo:
        definition = todo.pop()
        if definition is outer:
            raise OpError(
                "inside_itself",
                f"{short(name)} is, or contains, {outer['name']}: an "
                "action cannot be a step of itself. Give this level its own "
                "action def.",
            )
        if id(definition) in seen:
            continue
        seen.add(id(definition))
        todo += step_defs(model, definition)


def step_defs(model: Model, definition: dict) -> list[dict]:
    """The action defs of an action def's steps (the ones the model has)."""
    found = []
    for step in definition.get("actions", []):
        entry = model.action_defs.get(
            step.get("type"), owner=model.scope_of(definition)
        )
        if entry:
            found.append(entry[2])
    return found


def step_performer(found: Performance, step: str) -> str | None:
    """The def of the part the step is allocated to, if any."""
    part = allocated_part_name(found, step)
    if part is None:
        return None
    return short(find_part(found.owner, part)["type"])


def allocated_part_name(found: Performance, step: str) -> str | None:
    """The part named by the step's allocation (`part` or `part.perform`)."""
    target = allocation_target(found.owner, found.step_ref(step))
    return target[0] if target else None


def reallocate(model: Model, found: Performance, step: dict) -> None:
    """A step that changed its action def is done by its part's perform usage
    of the new one (its first)."""
    part = allocated_part_name(found, step["name"])
    if part is None:
        return
    choice = {"part": part, "action": step["type"]}
    allocate(found, step["name"], perform_target(model, found, choice))


def remove_step_ends(action: dict, step: str, kept: set[str]) -> list[str]:
    """Remove the action def's flows and bindings to items of `step` that are
    not in `kept` (all of them, when kept is empty). Returns the notes."""

    def gone(end: str) -> bool:
        name, _, item = end.partition(".")
        return name == step and item not in kept

    flows = remove_matching(
        action, "flows", lambda flow: gone(flow["from"]) or gone(flow["to"])
    )
    bindings = remove_matching(
        action, "bindings", lambda binding: any(gone(e) for e in binding["ends"])
    )
    if not flows + bindings:
        return []
    return [f"Removed {flows + bindings} flow(s) and binding(s) to {step}'s items."]


def delete_step(model: Model, sheet: str, perform: str, step: str) -> Result:
    """Delete a step from the action def: its flows and bindings, and its
    allocation on every part def that performs the action."""
    found = performance(model, sheet, perform)
    found.action["actions"].remove(find_step(found.action, step))
    drop_if_empty(found.action, "actions")
    remove_from_order(found.action, step)
    notes = remove_step_ends(found.action, step, set())
    for _, owner, its_perform in performers_of(model, found.action):
        ref = f"{its_perform['name']}.{step}"
        remove_matching(owner, "allocations", lambda a: a["from"] == ref)
    return Result([], notes)


def performers_of(model: Model, definition: dict):
    """(file, part def, perform) for every part def that performs the action def."""
    for file, _, owner in model.part_defs.values():
        for perform in owner.get("performs", []):
            if model.means(perform["type"], definition, owner):
                yield file, owner, perform


def move_step(model: Model, sheet: str, perform: str, step: str, index: int) -> Result:
    """Move a step to position `index` (0 first) in its action def's steps."""
    found = performance(model, sheet, perform)
    steps = found.action["actions"]
    the_step = find_step(found.action, step)
    if not isinstance(index, int) or not 0 <= index < len(steps):
        raise OpError("bad_request", f"index must be 0 to {len(steps) - 1}")
    steps.remove(the_step)
    steps.insert(index, the_step)
    if found.action.get("steps"):  # the order (0.17) follows the list
        found.action["steps"] = reordered(found.action["steps"], steps)
    return Result([])


def reordered(order: list[dict], steps: list[dict]) -> list[dict]:
    """The order's entries in the steps' new order, each still after the
    step it follows; the sheet's accepts last, as they were."""
    by_name = {entry["action"]: entry for entry in order if "action" in entry}
    moved = [by_name.get(each["name"], {"action": each["name"]}) for each in steps]
    return moved + [entry for entry in order if "accept" in entry]


def remove_from_order(action: dict, step: str) -> None:
    """A deleted step leaves the composed action's order (0.17); the steps
    that followed it follow the one it followed."""
    if not action.get("steps"):
        return
    gone = next((s for s in action["steps"] if s.get("action") == step), {})
    for entry in action["steps"]:
        if entry.get("after") == step:
            follow(entry, gone.get("after"))
    action["steps"] = [s for s in action["steps"] if s.get("action") != step]
    if not any("action" in s for s in action["steps"]):
        action.pop("steps")


def follow(entry: dict, after: str | None) -> None:
    if after is None:
        entry.pop("after", None)
    else:
        entry["after"] = after


# ---------------------------------------------------------------- an action's items


def add_action_item(model: Model, action: str, item: dict) -> Result:
    """Give an action def an item it gets (`in`) or gives (`out`): `item` is
    {"name", "direction", "type"?}; the item def is made in the action def's
    package if there is none. No type: an item whose item def is not chosen
    yet (`in item name;`)."""
    file, package, definition = action_def(model, action)
    name, direction, type_ = item["name"], item["direction"], item.get("type")
    check_name(name, "item")
    if direction not in DIRECTIONS:
        raise OpError("bad_request", 'direction must be "in" or "out"')
    if any(p["name"] == name for p in definition.get("parameters", [])):
        raise OpError("exists", f"{action} already has an item {name}")
    notes = []
    if type_:
        notes = ensure_item_def(model, (file, package), type_)
        model.ensure_def_import(package, model.item_defs, type_)
    parameter = with_type({"name": name, "direction": direction}, type_)
    definition.setdefault("parameters", []).append(parameter)
    return Result([], notes)


def with_type(item: dict, type_: str | None) -> dict:
    """The item with its item def, if it has one (else none is written)."""
    if type_:
        item["type"] = short(type_)
    return item


def type_of(item: dict) -> str | None:
    """An item's item def (unqualified); None while it has none."""
    return short(item.get("type"))


def item_def_line(model: Model, type_: str | None) -> list[str]:
    """An item def and the item defs it specializes, directly or not,
    nearest first (unqualified): SpiWrite, SpiTransfer (schema 0.14)."""
    line, pending = [], [type_] if type_ else []
    while pending:
        name = pending.pop(0)
        if short(name) in line:
            continue
        line.append(short(name))
        pending += generals_of(model, name)
    return line


def generals_of(model: Model, name: str) -> list[str]:
    """The item defs an item def specializes; none if it is not found."""
    try:
        place = model.item_defs.get(name)
    except OpError:  # a bare name two packages define
        return []
    return list(place[2].get("specializes", [])) if place else []


def travels_as(model: Model, item: dict, carrier: dict) -> bool:
    """Whether an item can travel as `carrier` (a port's item, or a step's):
    the same item def, or one the item's specializes (a SpiWrite is a
    SpiTransfer, so it goes out by an SPI port's transfer)."""
    return type_of(carrier) in item_def_line(model, item.get("type"))


def related_items(model: Model, first: dict, second: dict) -> bool:
    """Whether two items are the same kind of thing: one item def, or one
    specializes the other."""
    return travels_as(model, first, second) or travels_as(model, second, first)


def ensure_item_def(model: Model, where: tuple[str, dict], type_: str) -> list[str]:
    """Make item def `type_` in package `where` (file, package) if there is
    none by that name. Returns the notes to show."""
    if type_ in model.item_defs:
        return []
    check_name(short(type_), "item def")
    file, package = where
    package.setdefault("itemDefs", []).append({"name": short(type_)})
    model.reindex()
    where = model.package_name[id(package)]
    return [f"New item def {short(type_)} in package {where}."]


def delete_action_item(model: Model, action: str, item: str) -> Result:
    """Delete an action def's item, and everything that refers to it: its
    bindings in the action def, the flows to it where the action is a step,
    and the flows that say which port it uses where the action is performed."""
    file, _, definition = action_def(model, action)
    definition["parameters"].remove(find_parameter(definition, item))
    drop_if_empty(definition, "parameters")
    removed = remove_matching(
        definition, "bindings", lambda binding: item in binding["ends"]
    )
    for where, owner, usage in users_of(model, definition):
        ref = f"{usage}.{item}"
        removed += remove_matching(owner, where, lambda e: ref in flow_ends(e))
    notes = [f"Removed what referred to {item}: {removed} flow(s) or binding(s)."]
    return Result([], notes if removed else [])


def users_of(model: Model, definition: dict):
    """Where action def `action` is used, and so where its items are named:
    (key, owner, usage name) for the flows and bindings of each composed
    action def with a step of it, and the flows of each part def performing it."""
    for _, _, composed in model.action_defs.values():
        for step in composed.get("actions", []):
            if model.means(step.get("type"), definition, composed):
                yield "flows", composed, step["name"]
                yield "bindings", composed, step["name"]
    for _, owner, perform in performers_of(model, definition):
        yield "flows", owner, perform["name"]


def flow_ends(entry: dict) -> list[str]:
    """A flow's two ends, or a binding's."""
    return entry.get("ends") or [entry["from"], entry["to"]]


def connect_items(model: Model, action: str, source: str, target: str) -> Result:
    """An item passes from `source` to `target` inside a composed action def.
    Between two steps (`receiveFrame.cmd` to `decodeCommand.cmd`) it is a
    flow, the second step starting after the first. From the action's own
    item into a step (`cmdFrame` to `receiveFrame.ethFrame`), or from a
    step out to it, it is a binding: they are the same item."""
    file, _, definition = action_def(model, action)
    source_item = end_item(model, definition, source)
    target_item = end_item(model, definition, target)
    check_flow_direction(source, source_item, target, target_item)
    if not related_items(model, source_item, target_item):
        raise OpError(
            "types",
            f"{source} is {type_of(source_item)} but {target} is "
            f"{type_of(target_item)}",
        )
    add_item_link(definition, source, target)
    return Result([])


def end_item(model: Model, definition: dict, end: str) -> dict:
    """The item an end names: `step.item` (the step's action def's), or one
    of the action def's own items."""
    step_name, dot, item = end.partition(".")
    if not dot:
        return find_parameter(definition, end)
    step = find_step(definition, step_name)
    return find_parameter(action_def(model, step["type"])[2], item)


def check_flow_direction(
    source: str, source_item: dict, target: str, target_item: dict
) -> None:
    """A step's item flows out of it if it gives it (`out`); the action's own
    item flows in to the steps if the action gets it (`in`). And the reverse
    for a target."""
    if is_own(source) == (source_item["direction"] == "out"):
        raise OpError("direction", f"{source} does not give an item that can flow out")
    if is_own(target) == (target_item["direction"] == "in"):
        raise OpError("direction", f"{target} does not take an item that can flow in")
    if is_own(source) and is_own(target):
        raise OpError("bad_request", "one end must be a step's item (step.item)")


def is_own(end: str) -> bool:
    """An end without a step: one of the action def's own items."""
    return "." not in end


def add_item_link(definition: dict, source: str, target: str) -> None:
    if is_own(source) or is_own(target):
        step_end, own = (target, source) if is_own(source) else (source, target)
        add_unique(definition, "bindings", {"ends": [step_end, own]})
        return
    add_unique(definition, "flows", {"from": source, "to": target, "succession": True})


def add_unique(owner: dict, key: str, entry: dict) -> None:
    if entry in owner.get(key, []):
        raise OpError("exists", "they are already connected")
    owner.setdefault(key, []).append(entry)


def disconnect_items(model: Model, action: str, source: str, target: str) -> Result:
    """Remove the flow or binding that connect_items made."""
    file, _, definition = action_def(model, action)
    ends = {source, target}
    removed = remove_matching(
        definition, "flows", lambda flow: {flow["from"], flow["to"]} == ends
    )
    removed += remove_matching(
        definition, "bindings", lambda binding: set(binding["ends"]) == ends
    )
    if not removed:
        raise OpError("not_found", f"{source} and {target} are not connected")
    return Result([])


# ---------------------------------------------------------------- item via port


def set_item_port(model: Model, def_name: str, perform: str, via: dict) -> Result:
    """Say which port an item of a performed action uses: `via` is {"item",
    "port"?, "portItem"?}. The port carries it as its item `portItem`, or
    one of the same name and direction, added if it has none. No port: the
    item no longer says which port it uses."""
    found = performance(model, def_name, perform)
    item = find_parameter(found.action, via["item"])
    port = None
    if via.get("port"):
        port = _port(model, def_name, via["port"])[3]
    view = port and carrying_view(ops_port_defs(model), port)
    if port and via.get("portItem"):
        chosen_port_item(view, item, via["portItem"])  # refused before any change
    ref = f"{perform}.{item['name']}"
    removed = remove_matching(
        found.owner, "flows", lambda flow: is_port_flow(found.owner, flow, ref)
    )
    if port is None:
        notes = [f"{ref} no longer says which port it uses."] if removed else []
        return Result([], notes)
    port_item, notes = port_item_for(model, (port, view), (item, via.get("portItem")))
    if item.get("type"):
        model.ensure_def_import(found.package, model.item_defs, item["type"])
    found.owner.setdefault("flows", []).append(item_flow(item, ref, port, port_item))
    return Result([], notes)


def item_flow(item: dict, ref: str, port: dict, port_item: str) -> dict:
    """`flow from port.item to perform.item` for an item the action gets;
    the other way for one it gives."""
    port_end = f"{ident(port)}.{port_item}"
    if item["direction"] == "out":
        return {"from": ref, "to": port_end}
    return {"from": port_end, "to": ref}


def is_port_flow(owner: dict, flow: dict, ref: str) -> bool:
    """A flow between `ref` (perform.item) and a port of `owner`."""
    ports = {ident(port) for port in owner.get("ports", [])}
    ends = [flow["from"], flow["to"]]
    return ref in ends and any(end.split(".")[0] in ports for end in ends)


def port_item_for(model: Model, ports: tuple, asked: tuple) -> tuple[str, list]:
    """The port's item that carries `item`: `wanted`, or one with the item's
    name and direction (its own or its interface's), or the one the port
    already carries that fits it (its direction and item def); only when
    none fits, a new one on the port. `ports` is (the port, the port as its
    items read); `asked` is (item, wanted). Returns (its name, notes).

    The agent trial (2026-12-13) found the fitting item skipped: a scenario's
    item named assertion_2 (its first `assertion` was taken) made the FPGA's
    start_tune pin carry a new `assertion_2`, beside the `assertion` its
    interface already has."""
    port, view = ports
    item, wanted = asked
    if wanted:
        return chosen_port_item(view, item, wanted), []
    same = [i for i in view.get("items", []) if i["name"] == item["name"]]
    if same and same[0]["direction"] == item["direction"]:
        return item["name"], []
    fitting = fitting_port_item(model, view, item)
    if fitting:
        return fitting["name"], []
    return new_port_item(port, item)


def fitting_port_item(model: Model, view: dict, item: dict) -> dict | None:
    """The port's item an item travels as: its direction, and its item def
    (or one it specializes); the closest item def first. None if none fits."""
    line = item_def_line(model, item.get("type"))
    fitting = [
        carried
        for carried in view.get("items", [])
        if carried["direction"] == item["direction"] and type_of(carried) in line
    ]
    fitting.sort(key=lambda carried: line.index(type_of(carried)))
    return fitting[0] if fitting else None


def chosen_port_item(port: dict, item: dict, wanted: str) -> str:
    declared = next((i for i in port.get("items", []) if i["name"] == wanted), None)
    if declared is None:
        raise OpError("not_found", f"port {ident(port)} has no item {wanted}")
    if declared["direction"] != item["direction"]:
        raise OpError(
            "direction",
            f"{ident(port)}.{wanted} is {declared['direction']}; "
            f"{item['name']} is {item['direction']}",
        )
    return wanted


def new_port_item(port: dict, item: dict) -> tuple[str, list]:
    """The port carries the item from now on, under a name of its own."""
    items = port.setdefault("items", [])
    name = unique_item_name(items, item["name"])
    type_ = type_of(item)
    items.append(with_type({"name": name, "direction": item["direction"]}, type_))
    typed = f" : {type_}" if type_ else " (no item def yet)"
    note = f"Port {ident(port)} now carries {item['direction']} item {name}{typed}."
    return name, [note]


def unique_item_name(items: list, base: str) -> str:
    taken = {i["name"] for i in items}
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    return name


# ---------------------------------------------------------------- the table


def tracked(call):
    """An operation whose Result lists exactly the files whose contents it
    changed (found by comparing them before and after), so its functions
    need not keep count. Call the operations through ops.run."""

    def run(model: Model, args: dict) -> Result:
        before = {file: as_text(doc) for file, doc in model.docs.items()}
        result = call(model, args)
        result.changed = sorted(
            file for file, doc in model.docs.items() if as_text(doc) != before[file]
        )
        return result

    return run


def as_text(doc: dict) -> str:
    return json.dumps(doc, sort_keys=True)


# name -> (call, required arguments, optional arguments), as ops.OPERATIONS.
ACTION_OPERATIONS = {
    "add_perform": (
        lambda m, a: add_perform(m, a["def"], a["action"], a.get("name")),
        ["def", "action"],
        ["name"],
    ),
    "delete_perform": (
        lambda m, a: delete_perform(m, a["def"], a["perform"]),
        ["def", "perform"],
        [],
    ),
    "add_step": (
        lambda m, a: add_step(
            m,
            a["sheet"],
            a["perform"],
            {
                "name": a["name"],
                "part": a["part"],
                "action": a.get("action"),
                "perform": a.get("performedAs"),
            },
        ),
        ["sheet", "perform", "name", "part"],
        ["action", "performedAs"],
    ),
    "delete_step": (
        lambda m, a: delete_step(m, a["sheet"], a["perform"], a["step"]),
        ["sheet", "perform", "step"],
        [],
    ),
    "move_step": (
        lambda m, a: move_step(m, a["sheet"], a["perform"], a["step"], a["index"]),
        ["sheet", "perform", "step", "index"],
        [],
    ),
    "set_step_part": (
        lambda m, a: set_step_part(
            m,
            a["sheet"],
            a["perform"],
            a["step"],
            {"part": a["part"], "perform": a.get("performedAs")},
        ),
        ["sheet", "perform", "step", "part"],
        ["performedAs"],
    ),
    "set_step_perform": (
        lambda m, a: set_step_perform(
            m,
            a["sheet"],
            a["perform"],
            {"step": a["step"], "performedAs": a["performedAs"]},
        ),
        ["sheet", "perform", "step", "performedAs"],
        [],
    ),
    "set_step_action": (
        lambda m, a: set_step_action(
            m, a["sheet"], a["perform"], a["step"], a["action"]
        ),
        ["sheet", "perform", "step", "action"],
        [],
    ),
    "add_action_item": (
        lambda m, a: add_action_item(
            m,
            a["action"],
            {"name": a["name"], "direction": a["direction"], "type": a["type"]},
        ),
        ["action", "name", "direction", "type"],
        [],
    ),
    "delete_action_item": (
        lambda m, a: delete_action_item(m, a["action"], a["item"]),
        ["action", "item"],
        [],
    ),
    "connect_items": (
        lambda m, a: connect_items(m, a["action"], a["from"], a["to"]),
        ["action", "from", "to"],
        [],
    ),
    "disconnect_items": (
        lambda m, a: disconnect_items(m, a["action"], a["from"], a["to"]),
        ["action", "from", "to"],
        [],
    ),
    "set_item_port": (
        lambda m, a: set_item_port(
            m,
            a["def"],
            a["perform"],
            {"item": a["item"], "port": a.get("port"), "portItem": a.get("portItem")},
        ),
        ["def", "perform", "item"],
        ["port", "portItem"],
    ),
}

ACTION_OPERATIONS = {
    name: (tracked(call), required, optional)
    for name, (call, required, optional) in ACTION_OPERATIONS.items()
}

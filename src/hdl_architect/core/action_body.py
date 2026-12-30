"""A leaf action def's body (schema 0.16, decided with the user 2026-12-12):
its own items, with values, and its steps, which accept and send on the
ports of the part def that owns it.

    action def TuneDac {
        item tuneMode : SpiWrite { attribute :>> address = 15; attribute :>> data = 4; }
        first start;
        then loop {
            first start;
            then accept : Assert via prepare_tune;
            then send tuneMode via dac_spi;
            ...
        }
    }

The operations take and give the steps as the file holds them (SysML,
not HA's words for them):

    "items": [{"name": "tuneMode", "type": "SpiWrite", "values": {"address": 15}}],
    "steps": [{"loop": [{"accept": "Assert", "via": "prepare_tune"},
                        {"send": "tuneMode", "via": "dac_spi"},
                        {"fork": [{"send": ...}, {"send": ...}]}]}]

An accept waits for an item of an item def to arrive on a port; a send puts
one of the action's items out on a port; a fork's steps happen together; a
loop's steps run again after the last one. HA 2 shows them as the user's
Gherkin (When, Then, And, Repeat): that reading lives in the browser
(actionbody.js), not here.

Values are numbers in the file (decimal); HA shows and takes hex.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import PurePath

from hdl_architect.core.action_ops import (
    action_def,
    check_name,
    drop_if_empty,
    item_def_line,
    lower_first,
    travels_as,
    tracked,
)
from hdl_architect.core.ops import Model, OpError, Result, _part_generals, ident, short
from hdl_architect.core.port_items import ops_port_defs, port_items

BODY_SCHEMA_VERSION = "0.16"
INTERNAL_SCHEMA_VERSION = "0.22"  # an internal step: an action with no port
# a step's kind -> the direction its port must carry the item in
DIRECTIONS = {"accept": "in", "send": "out"}


@dataclass
class Body:
    """An action def with a body, and the part def whose ports it uses."""

    file: str
    owner: dict  # the part def that owns the action def
    package: dict  # the part def's package
    action: dict  # the action def


def body_of(model: Model, action: str) -> Body:
    """The action def named `action`; refused unless a part def owns it
    (its steps use that part def's ports)."""
    file, home, definition = action_def(model, action)
    for _, package, owner in model.part_defs.values():
        if owner is home:
            return Body(file, owner, package, definition)
    raise OpError(
        "not_owned",
        f"{definition['name']} belongs to no part def: its steps would have no ports",
    )


def uses_body(model: Model, body: Body) -> None:
    """A file with a body is schema 0.16 at least; 0.22 with an internal step."""
    wanted = BODY_SCHEMA_VERSION
    if internal_steps(body.action.get("steps", [])):
        wanted = INTERNAL_SCHEMA_VERSION
    doc = model.docs[body.file]
    if version_of(doc["schemaVersion"]) < version_of(wanted):
        doc["schemaVersion"] = wanted


def version_of(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))


# ---------------------------------------------------------------- the items


def add_body_item(model: Model, action: str, type_: str, name: str | None) -> Result:
    """A new item of the action, of item def `type_`. No name: the item def's,
    lower first, made unique (spiWrite, spiWrite2)."""
    body = body_of(model, action)
    check_item_def(model, type_)
    name = name or unique_item_name(body.action, lower_first(short(type_)))
    check_name(name, "item")
    check_item_name_free(body.action, name)
    body.action.setdefault("items", []).append({"name": name, "type": short(type_)})
    model.ensure_def_import(body.package, model.item_defs, type_)
    uses_body(model, body)
    return Result([], data={"name": name})


def set_body_item(model: Model, action: str, item: str, change: dict) -> Result:
    """Change an item: `change` has any of "name", "type", "values" (a number
    for each attribute of its item def; None clears one)."""
    body = body_of(model, action)
    found = find_item(body.action, item)
    notes = []
    if "name" in change:
        rename_item(body.action, found, change["name"])
    if "type" in change:
        notes += retype_item(model, body, found, change["type"])
    if "values" in change:
        set_values(model, found, change["values"])
    return Result([], notes)


def delete_body_item(model: Model, action: str, item: str) -> Result:
    """Delete an item, and the steps that send it."""
    body = body_of(model, action)
    found = find_item(body.action, item)
    body.action["items"].remove(found)
    drop_if_empty(body.action, "items")
    gone = prune(body.action, lambda step: step.get("send") == item)
    notes = [f"Removed {gone} step(s) that sent {item}."] if gone else []
    return Result([], notes)


def rename_item(action: dict, item: dict, name: str) -> None:
    """A new name, and the steps that send it follow."""
    if name == item["name"]:
        return
    check_name(name, "item")
    check_item_name_free(action, name)
    for step in every_step(action.get("steps", [])):
        if step.get("send") == item["name"]:
            step["send"] = name
    item["name"] = name


def retype_item(model: Model, body: Body, item: dict, type_: str) -> list[str]:
    """Another item def; values its attributes do not have are dropped."""
    check_item_def(model, type_)
    item["type"] = short(type_)
    model.ensure_def_import(body.package, model.item_defs, type_)
    names = set(attribute_names(model, type_))
    values = item.get("values", {})
    dropped = [name for name in values if name not in names]
    for name in dropped:
        del values[name]
    drop_if_empty(item, "values")
    if not dropped:
        return []
    return [f"Dropped {', '.join(dropped)}: {short(type_)} has no such attribute."]


def set_values(model: Model, item: dict, values: dict) -> None:
    """Each a whole number for an attribute of the item's item def, or None
    to clear it."""
    names = set(attribute_names(model, item["type"]))
    current = item.setdefault("values", {})
    for name, number in values.items():
        check_value(item, names, name, number)
        if number is None:
            current.pop(name, None)
        else:
            current[name] = number
    drop_if_empty(item, "values")


def check_value(item: dict, names: set, name: str, number) -> None:
    if name not in names:
        raise OpError("not_found", f"{item['type']} has no attribute {name}")
    if number is None:
        return
    if isinstance(number, bool) or not isinstance(number, int) or number < 0:
        raise OpError("bad_value", f"{name}: {number!r} is not a whole number")


def attribute_names(model: Model, type_: str) -> list[str]:
    """The attributes of an item def and of the item defs it specializes."""
    names = []
    for name in item_def_line(model, type_):
        entry = model.item_defs.get(name)
        if entry:
            names += [a["name"] for a in entry[2].get("attributes", [])]
    return names


# ------------------------------------------------------- an item def's attributes
# The agent trial (2026-12-13) found no way to give an item def attributes:
# "a DAC write carries a register address and a data value" could not be
# said, so no item could have values. An attribute here is a whole number
# (the values an item gives it are whole numbers: set_values).

ATTRIBUTE_TYPE = "ScalarValues::Integer"


def add_item_attribute(model: Model, item_def: str, name: str, doc=None) -> Result:
    """`attribute address : ScalarValues::Integer;` in the design's item def.
    Refused for the library's: make a kind of it (add_item_def specializes)."""
    file, definition = design_item_def(model, item_def)
    check_name(name, "attribute")
    check_attribute_free(model, item_def, name)
    attribute = {"name": name, "type": ATTRIBUTE_TYPE}
    if doc:
        attribute["doc"] = doc
    definition.setdefault("attributes", []).append(attribute)
    return Result({file}, [f"{item_def} now has attribute {name} (a whole number)."])


def delete_item_attribute(model: Model, item_def: str, name: str) -> Result:
    """Remove the attribute, and the values items of that item def give it."""
    file, definition = design_item_def(model, item_def)
    own = definition.get("attributes", [])
    found = [each for each in own if each["name"] == name]
    if not found:
        raise OpError("not_found", f"{item_def} has no attribute {name} of its own")
    own.remove(found[0])
    drop_if_empty(definition, "attributes")
    dropped = drop_values(model, item_def, name)
    notes = [f"Removed {item_def}'s attribute {name}."]
    if dropped:
        notes.append(f"Dropped its value from {', '.join(dropped)}.")
    return Result({file}, notes)


def design_item_def(model: Model, name: str) -> tuple[str, dict]:
    """(file, item def) of one of the design's own item defs."""
    entry = model.item_defs.get(name)
    if entry is None:
        raise OpError("not_found", f"no item def {name}")
    file, _, definition = entry
    if "library" in PurePath(file).parts:
        raise OpError(
            "library",
            f"{name} is the library's: make a kind of it in your design "
            f"(add_item_def name=... specializes={name}) and give that the "
            "attribute",
        )
    return file, definition


def check_attribute_free(model: Model, item_def: str, name: str) -> None:
    """Not the name of one of its attributes, inherited or of a kind of it."""
    if name in attribute_names(model, item_def):
        raise OpError("exists", f"{item_def} already has an attribute {name}")
    for other in model.item_defs:
        line = item_def_line(model, other)
        if item_def in line[1:] and name in attribute_names(model, other):
            raise OpError("exists", f"{other}, a kind of {item_def}, has {name}")


def drop_values(model: Model, item_def: str, name: str) -> list[str]:
    """Every action def's item of that item def (or a kind of it) loses its
    value for the attribute. Returns "Action.item" for each."""
    dropped = []
    for action_name, (_, _, action) in model.action_defs.items():
        for item in action.get("items", []):
            values = item.get("values", {})
            if name in values and item_def in item_def_line(model, item["type"]):
                del values[name]
                drop_if_empty(item, "values")
                dropped.append(f"{short(action_name)}.{item['name']}")
    return dropped


def check_item_def(model: Model, type_: str) -> None:
    if not type_ or type_ not in model.item_defs:
        raise OpError("not_found", f"no item def {type_}")


def check_item_name_free(action: dict, name: str) -> None:
    """One name in an action's items and parameters (SysML: one namespace)."""
    taken = action.get("items", []) + action.get("parameters", [])
    if any(each["name"] == name for each in taken):
        raise OpError("exists", f"{action['name']} already has an item {name}")


def find_item(action: dict, name: str) -> dict:
    for item in action.get("items", []):
        if item["name"] == name:
            return item
    raise OpError("not_found", f"{action['name']} has no item {name}")


def unique_item_name(action: dict, base: str) -> str:
    taken = {each["name"] for each in action.get("items", [])}
    taken |= {each["name"] for each in action.get("parameters", [])}
    name, number = base, 2
    while name in taken:
        name, number = f"{base}{number}", number + 1
    return name


# ---------------------------------------------------------------- the steps


def set_action_body(model: Model, action: str, steps: list) -> Result:
    """The whole body: `steps` as the file holds them (the schema's Step).
    No steps: the action def has no body."""
    body = body_of(model, action)
    check_steps(model, body, steps)
    body.action["steps"] = copy.deepcopy(steps)  # the model's own, not the caller's
    drop_if_empty(body.action, "steps")
    if steps:
        uses_body(model, body)
    return Result([])


def check_steps(model: Model, body: Body, steps: list) -> None:
    """Refuse steps that cannot be written: not the schema's Step, or an
    item, item def or port that is not there. (A port that does not carry
    the item is a problem shown, not a refusal: see body_problems.)"""
    errors = list(steps_validator().iter_errors(steps))
    if errors:
        raise OpError("bad_step", f"not a step: {errors[0].message}")
    ports = port_names(model, body.owner)
    for step in every_step(steps):
        if "accept" in step:
            check_item_def(model, step["accept"])
        else:
            find_item(body.action, step["send"])
        if step["via"] not in ports:
            owner = body.owner["name"]
            raise OpError("not_found", f"{owner} has no port {step['via']}")


_VALIDATOR = []


def steps_validator():
    """The schema's Step, for a list of steps (made once)."""
    if not _VALIDATOR:
        import json

        import jsonschema

        from hdl_architect.core.model import JSON_SCHEMA

        defs = json.loads(JSON_SCHEMA.read_text(encoding="utf-8"))["$defs"]
        schema = {"$defs": defs, "type": "array", "items": {"$ref": "#/$defs/Step"}}
        _VALIDATOR.append(jsonschema.Draft202012Validator(schema))
    return _VALIDATOR[0]


def every_step(steps: list) -> list[dict]:
    """Every accept and send, inside loops and forks too."""
    found = []
    for step in steps:
        if "loop" in step:
            found += every_step(step["loop"])
        elif "fork" in step:
            found += every_step(step["fork"])
        elif "accept" in step or "send" in step:  # not a scenario's step (0.17)
            found.append(step)
    return found


def is_internal(step: dict) -> bool:
    """An internal step (0.22): an action with no port, only its text."""
    return set(step) == {"doc"}


def internal_steps(steps: list) -> list[dict]:
    """Every internal step, inside loops and forks too."""
    found = []
    for step in steps:
        inner = step.get("loop", step.get("fork"))
        if inner is not None:
            found += internal_steps(inner)
        elif is_internal(step):
            found.append(step)
    return found


def prune(action: dict, drops) -> int:
    """Remove the accepts and sends `drops(step)` picks, wherever they are;
    a fork left with one step is that step, and an empty fork or loop goes.
    Returns how many were removed."""
    before = len(every_step(action.get("steps", [])))
    action["steps"] = pruned(action.get("steps", []), drops)
    drop_if_empty(action, "steps")
    return before - len(every_step(action.get("steps", [])))


def pruned(steps: list, drops) -> list[dict]:
    kept = []
    for step in steps:
        kept += pruned_step(step, drops)
    return kept


def pruned_step(step: dict, drops) -> list[dict]:
    """The step as it is left: [] when nothing of it is."""
    if "loop" in step:
        inner = pruned(step["loop"], drops)
        return [{"loop": inner}] if inner else []
    if "fork" in step:
        inner = pruned(step["fork"], drops)
        return [{"fork": inner}] if len(inner) > 1 else inner
    if is_internal(step):  # no port or item to lose
        return [step]
    return [] if drops(step) else [step]


# ---------------------------------------------------------------- ports


def port_names(model: Model, owner: dict) -> set[str]:
    return {ident(port) for port in ports_of(model, owner)}


def ports_of(model: Model, owner: dict) -> list[dict]:
    """The part def's ports, and those of the part defs it specializes."""
    found = []
    for name in sorted(_part_generals(model, owner["name"])):
        found += model.part_defs[name][2].get("ports", [])
    return found


def carrying_ports(model: Model, owner: dict, type_: str, direction: str) -> list[str]:
    """The ports that carry an item of this item def in this direction
    (a SpiWrite goes out by a port whose item is a SpiTransfer)."""
    port_def_of = ops_port_defs(model)
    found = []
    for port in ports_of(model, owner):
        if any(
            each["direction"] == direction and travels_as(model, {"type": type_}, each)
            for each in port_items(port_def_of, port)
        ):
            found.append(ident(port))
    return found


def on_port_rename(owner: dict, old: str, new: str) -> None:
    """A renamed port, in the steps of the action defs its part def owns."""
    for action in owner.get("actionDefs", []):
        for step in every_step(action.get("steps", [])):
            if step["via"] == old:
                step["via"] = new


def on_port_delete(owner: dict, port: str) -> list[str]:
    """A deleted port: the steps that use it go. Returns the notes to show."""
    notes = []
    for action in owner.get("actionDefs", []):
        gone = prune(action, lambda step: step["via"] == port)
        if gone:
            notes.append(
                f"Removed {gone} step(s) of {action['name']} that used {port}."
            )
    return notes


# ---------------------------------------------------------------- problems


def body_problems(model: Model, action: str) -> list[dict]:
    """What HA 2 flags (⚠) on a body: {"step": its path, or None for the
    whole body, "text"}. A path is the indexes down to it: [0, 7, 1] is the
    second step of the fork that is step 7 of the loop that is step 0."""
    body = body_of(model, action)
    steps = body.action.get("steps", [])
    problems = [
        {"step": path, "text": text}
        for path, step in step_paths(steps, [])
        for text in step_problems(model, body, step)
    ]
    problems += [{"step": None, "text": text} for text in body_wide(body, steps)]
    return problems


def step_paths(steps: list, above: list) -> list[tuple[list, dict]]:
    """(path, step) for every accept and send."""
    found = []
    for index, step in enumerate(steps):
        inner = step.get("loop", step.get("fork"))
        if inner is None:
            found.append((above + [index], step))
        else:
            found += step_paths(inner, above + [index])
    return found


def step_problems(model: Model, body: Body, step: dict) -> list[str]:
    if is_internal(step):
        return [] if step["doc"].strip() else ["An internal step with no text."]
    kind = "accept" if "accept" in step else "send"
    direction = DIRECTIONS[kind]
    type_ = step["accept"] if kind == "accept" else item_type(body.action, step["send"])
    if type_ is None:
        return [f"{step['send']} is not one of the action's items."]
    if step["via"] in carrying_ports(model, body.owner, type_, direction):
        return []
    return [f"{step['via']} carries no {short(type_)} {direction}."]


def item_type(action: dict, name: str) -> str | None:
    found = [each for each in action.get("items", []) if each["name"] == name]
    return found[0]["type"] if found else None


def body_wide(body: Body, steps: list) -> list[str]:
    problems = []
    sent = {step.get("send") for step in every_step(steps)}
    for item in body.action.get("items", []):
        if item["name"] not in sent:
            problems.append(f"No step sends {item['name']}.")
    for loop in loops_in(steps):
        if not any("accept" in step for step in every_step(loop["loop"])):
            problems.append(
                "A loop with no accept: it would run again and again at once."
            )
    return problems


def loops_in(steps: list) -> list[dict]:
    found = []
    for step in steps:
        if "loop" in step:
            found += [step] + loops_in(step["loop"])
    return found


# ---------------------------------------------------------------- the table

BODY_OPERATIONS = {
    "add_body_item": (
        lambda m, a: add_body_item(m, a["action"], a["type"], a.get("name")),
        ["action", "type"],
        ["name"],
    ),
    "set_body_item": (
        lambda m, a: set_body_item(
            m,
            a["action"],
            a["item"],
            {key: a[key] for key in ("name", "type", "values") if key in a},
        ),
        ["action", "item"],
        ["name", "type", "values"],
    ),
    "delete_body_item": (
        lambda m, a: delete_body_item(m, a["action"], a["item"]),
        ["action", "item"],
        [],
    ),
    "add_item_attribute": (
        lambda m, a: add_item_attribute(m, a["def"], a["name"], a.get("doc")),
        ["def", "name"],
        ["doc"],
    ),
    "delete_item_attribute": (
        lambda m, a: delete_item_attribute(m, a["def"], a["name"]),
        ["def", "name"],
        [],
    ),
    "set_action_body": (
        lambda m, a: set_action_body(m, a["action"], a["steps"]),
        ["action", "steps"],
        [],
    ),
}

BODY_OPERATIONS = {
    name: (tracked(call), required, optional)
    for name, (call, required, optional) in BODY_OPERATIONS.items()
}

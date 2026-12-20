"""Model operations on interfaces: a port's settings and @ExcludeFromHdl, and
new interfaces (port defs) a design defines for itself.

    new_port             a port with its interface, settings, description
                         and @ExcludeFromHdl, in one step (HA 2's New port)
    set_port_properties  a port's settings (values of its interface's
                         undirected attributes) and whether the generated HDL
                         leaves it out (@ExcludeFromHdl)
    add_interface        a new interface: two port defs, the driving role and
                         its mirror (conjugateOf), in the design's own
                         <Top>Interfaces package, in a family (an abstract port
                         def the driving role specializes)
    set_interface_items  the items an interface carries, from the driving
                         role's side (2026-11-29): what its ports carry, so a
                         part's actions can say which item travels by a port

An interface's signals are its directed attributes, seen from the driving
role; its settings are the undirected ones (Boolean, Integer, Real, String).
"""

from __future__ import annotations

import re
from pathlib import PurePath

from hdl_architect.core.model import literal_name
from hdl_architect.core.ops import (
    GLOBAL,
    Model,
    OpError,
    Result,
    _def_names,
    _port,
    ASYNCHRONOUS_RESET,
    add_global_port,
    add_port,
    ident,
    set_doc,
    short,
)

EXCLUDE_FROM_HDL = "ExcludeFromHdl"
SETTING_TYPES = {"Boolean": bool, "Integer": int, "Real": float, "String": str}
DIRECTIONS = ("out", "in", "inout")
NAME_RE = re.compile(r"^[A-Za-z](_?[A-Za-z0-9])*$")  # the schema's Name
INTERFACES_SUFFIX = "Interfaces"
SCHEMA_VERSION = "0.11"


# ---------------------------------------------------------------- a port's properties


def new_port(model: Model, def_name: str, name: str, props: dict) -> Result:
    """Add a port with its interface (props["type"], or none), and set its
    settings, description and @ExcludeFromHdl. A clock, reset or SYSREF port
    is added as add_global_port adds it (pairing, notes)."""
    type_ = props.get("type")
    if type_ in GLOBAL:
        added = add_global_port(model, def_name, *GLOBAL[type_], name)
    else:
        added = add_port(model, def_name, name, type_)
    port = added.data["name"]
    changed = set(added.changed)
    changed |= set(
        set_port_properties(
            model,
            def_name,
            port,
            props.get("settings"),
            props.get("excludeFromHdl"),
            props.get("doc") or None,
        ).changed
    )
    return Result(changed, notes_left(added.notes, props), added.data)


def notes_left(notes: list[str], props: dict) -> list[str]:
    """add_global_port's notes, less the reset one when the settings already
    say how the reset is clocked (the button LED trial, 2026-12-20: the note
    repeated synchronous=false back)."""
    settings = props.get("settings") or {}
    if not {"synchronous", "clock_port"} & set(settings):
        return notes
    return [note for note in notes if not note.endswith(ASYNCHRONOUS_RESET)]


def set_port_properties(
    model: Model,
    def_name: str,
    port: str,
    settings: dict | None = None,
    exclude_from_hdl: bool | None = None,
    doc: str | None = None,
    standard: dict | None = None,
) -> Result:
    """Set a port's settings ({name: value}; None removes a value, so the
    interface's default applies) and, if given, @ExcludeFromHdl, its
    description ("" removes it) and its interface standard ({standard:
    a standard def's name or "", fixed}: core/interface_standard_ops.py)."""
    file, pkg, _, usage = _port(model, def_name, port)
    if standard is not None:
        from hdl_architect.core.interface_standard_ops import apply_standard

        apply_standard(model, pkg, usage, standard)
    if settings:
        apply_settings(model, usage, settings, f"{def_name}.{port}")
    if exclude_from_hdl is not None:
        set_excluded(model, pkg, usage, bool(exclude_from_hdl))
    if doc is not None:
        set_doc(model, def_name, port, doc)
    return Result({file})


def apply_settings(model: Model, usage: dict, settings: dict, where: str) -> None:
    known = setting_types(model, usage)
    values = dict(usage.get("redefines", {}))
    for name, value in settings.items():
        if name not in known:
            raise OpError(
                "unknown_setting",
                f"{where}: its interface has no setting {name} "
                f"(settings: {', '.join(sorted(known)) or 'none'})",
            )
        if value is None:
            values.pop(name, None)
        else:
            values[name] = setting_value(model, value, known[name], f"{where}.{name}")
    if values:
        usage["redefines"] = values
    else:
        usage.pop("redefines", None)


def setting_types(model: Model, usage: dict) -> dict[str, str]:
    """{setting: type} of a port's interface: its undirected attributes of a
    scalar type or an enum def."""
    if "type" not in usage:
        raise OpError("no_interface", f"{ident(usage)} has no interface yet")
    base = driving_role(model, short(usage["type"]))
    return {
        a["name"]: short(a["type"])
        for a in all_attributes(model, base)
        if "direction" not in a and is_setting_type(model, short(a["type"]))
    }


def is_setting_type(model: Model, type_name: str) -> bool:
    return type_name in SETTING_TYPES or enum_literals(model, type_name) is not None


def enum_literals(model: Model, type_name: str) -> list[str] | None:
    """The values of enum def `type_name` (0.15); None if it is not one."""
    place = model.attribute_defs.get(type_name)
    if place is None:
        return None
    return [value["name"] for value in place[2].get("enumeratedValues", [])] or None


def setting_value(model: Model, value, type_name: str, where: str):
    """`value` as a value of `type_name`, a scalar type or an enum def."""
    literals = enum_literals(model, type_name)
    if literals is None:
        return checked_value(value, type_name, where)
    return enum_value(value, type_name, literals, where)


def enum_value(value, type_name: str, literals: list[str], where: str) -> dict:
    """`{"expr": "ActiveLevel::low"}` for "low", "Low", "ActiveLevel::low" or
    that expression itself."""
    text = value["expr"] if isinstance(value, dict) else value
    wanted = literal_name(text) if isinstance(text, str) else ""
    for literal in literals:
        if literal.lower() == wanted:
            return {"expr": f"{type_name}::{literal}"}
    raise OpError(
        "bad_value",
        f"{where}: {value!r} is not one of {type_name}'s values "
        f"({', '.join(literals)})",
    )


def all_attributes(model: Model, definition: dict, seen=None) -> list[dict]:
    """A driving role's signals and settings: those of the port defs it
    specializes (`ReceiverUartTX :> UartTX`: baud, parity, data, ...), then
    its own; its own win over an inherited one of the same name."""
    seen = seen if seen is not None else set()
    if definition["name"] in seen:
        return []
    seen.add(definition["name"])
    own = definition.get("attributes", [])
    names = {a["name"] for a in own}
    inherited = []
    for general in definition.get("specializes", []):
        entry = model.port_defs.get(general)
        if entry is None:
            continue
        for attribute in all_attributes(model, entry[2], seen):
            if attribute["name"] not in names:
                names.add(attribute["name"])
                inherited.append(attribute)
    return inherited + own


def driving_role(model: Model, name: str) -> dict:
    """The port def that declares an interface's attributes: a role's
    conjugateOf, else the def itself."""
    entry = model.port_defs.get(name)
    if entry is None:
        raise OpError("not_found", f"no port def {name}")
    mirrored = entry[2].get("conjugateOf")
    return model.port_defs[mirrored][2] if mirrored else entry[2]


def checked_value(value, type_name: str, where: str):
    """`value` as a value of `type_name`; Integer accepts 4.0, Real accepts 4."""
    if type_name == "Boolean" and isinstance(value, bool):
        return value
    if type_name == "Integer" and is_whole(value):
        return int(value)
    if type_name == "Real" and is_number(value):
        return float(value)
    if type_name == "String" and isinstance(value, str) and value.strip():
        return value.strip()
    raise OpError("bad_value", f"{where}: {value!r} is not a {type_name}")


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_whole(value) -> bool:
    return is_number(value) and float(value).is_integer()


def set_excluded(model: Model, pkg: dict, usage: dict, excluded: bool) -> None:
    others = [
        m for m in usage.get("metadata", []) if short(m["type"]) != EXCLUDE_FROM_HDL
    ]
    if excluded:
        others.append({"type": EXCLUDE_FROM_HDL})
        ensure_metadata_import(model, pkg, EXCLUDE_FROM_HDL)
    if others:
        usage["metadata"] = others
    else:
        usage.pop("metadata", None)


def ensure_metadata_import(model: Model, pkg: dict, def_name: str) -> None:
    """Make metadata def `def_name` visible in package `pkg` (add `Pkg::*`)."""
    owner = metadata_package(model, def_name)
    if owner is None:
        raise OpError("not_found", f"no metadata def {def_name} in the model")
    if owner is pkg:
        return
    qualified = model.package_name[id(owner)]
    names = {i["name"] for i in pkg.get("imports", [])}
    if f"{qualified}::*" not in names and f"{qualified}::{def_name}" not in names:
        pkg.setdefault("imports", []).append({"name": f"{qualified}::*"})


def metadata_package(model: Model, def_name: str) -> dict | None:
    for doc in model.docs.values():
        pkg = doc.get("package") or {}
        if any(m["name"] == def_name for m in pkg.get("metadataDefs", [])):
            return pkg
    return None


# ---------------------------------------------------------------- a new interface


def add_interface(model: Model, top: str, spec: dict) -> Result:
    """A new interface in `top`'s design: spec = {family, familyDoc?, driver,
    mirror, doc?, signals: [{name, direction, width?}], settings?: [{name,
    type, default?}]}. A family that does not exist yet is created."""
    check_interface(model, spec)
    file, pkg = interfaces_package(model, top)
    family_def(model, pkg, spec)
    pkg.setdefault("portDefs", []).extend(role_defs(spec))
    model.reindex()
    return Result({file}, data={"package": pkg["name"], "driver": spec["driver"]})


def check_interface(model: Model, spec: dict) -> None:
    for key in ("family", "driver", "mirror"):
        check_new_name(model, spec.get(key), key, allow_family=key == "family")
    if spec["driver"] == spec["mirror"]:
        raise OpError("bad_name", "the two sides need different names")
    signals = spec.get("signals") or []
    if not signals:
        raise OpError("bad_request", "an interface needs at least one signal")
    check_members(signals, spec.get("settings") or [])


def check_new_name(model: Model, name, what: str, allow_family: bool) -> None:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError("bad_name", f"the {what}: '{name}' is not a name")
    if allow_family and is_family(model, name):
        return
    if name_taken(model, name):
        raise OpError("taken", f"the {what}: {name} is already defined")


def is_family(model: Model, name: str) -> bool:
    entry = model.port_defs.get(name)
    return bool(entry and entry[2].get("isAbstract"))


def name_taken(model: Model, name: str) -> bool:
    indexes = (
        model.port_defs,
        model.part_defs,
        model.attribute_defs,
        model.action_defs,
        model.item_defs,
    )
    return any(name in index for index in indexes)


def check_members(signals: list, settings: list) -> None:
    names = [s.get("name") for s in signals] + [s.get("name") for s in settings]
    for name in names:
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise OpError("bad_name", f"'{name}' is not a signal or setting name")
    if len(set(names)) != len(names):
        raise OpError("bad_name", "two signals or settings have the same name")
    for signal in signals:
        check_signal(signal)
    for setting in settings:
        check_setting(setting)


def check_signal(signal: dict) -> None:
    if signal.get("direction") not in DIRECTIONS:
        raise OpError(
            "bad_value",
            f"signal {signal['name']}: the direction is one of {', '.join(DIRECTIONS)}",
        )
    width = signal.get("width", 1)
    if not is_whole(width) or width < 1:
        raise OpError("bad_value", f"signal {signal['name']}: the width is 1 or more")


def check_setting(setting: dict) -> None:
    if setting.get("type") not in SETTING_TYPES:
        raise OpError(
            "bad_value",
            f"setting {setting['name']}: the type is one of "
            f"{', '.join(SETTING_TYPES)}",
        )
    if setting.get("default") is not None:
        checked_value(setting["default"], setting["type"], f"setting {setting['name']}")


def family_def(model: Model, pkg: dict, spec: dict) -> None:
    """Create the family (an abstract port def) if it does not exist yet."""
    if is_family(model, spec["family"]):
        owner = model.port_defs[spec["family"]][1]
        if owner is not pkg:
            model.ensure_import(pkg, spec["family"])
        return
    family = {"name": spec["family"], "isAbstract": True}
    if spec.get("familyDoc"):
        family["doc"] = spec["familyDoc"].strip()
    pkg.setdefault("portDefs", []).append(family)


def role_defs(spec: dict) -> list[dict]:
    driver = {"name": spec["driver"], "specializes": [spec["family"]]}
    if spec.get("doc"):
        driver["doc"] = spec["doc"].strip()
    driver["attributes"] = [setting_attribute(s) for s in spec.get("settings") or []]
    driver["attributes"] += [signal_attribute(s) for s in spec["signals"]]
    mirror = {
        "name": spec["mirror"],
        "doc": f"The other end of a {spec['driver']}.",
        "conjugateOf": spec["driver"],
    }
    return [driver, mirror]


def signal_attribute(signal: dict) -> dict:
    width = int(signal.get("width", 1))
    attribute = {"name": signal["name"], "direction": signal["direction"]}
    if width == 1:
        return {**attribute, "type": "Logic"}
    return {**attribute, "type": "LogicVector", "redefines": {"width": width}}


def setting_attribute(setting: dict) -> dict:
    attribute = {"name": setting["name"], "type": setting["type"]}
    if setting.get("default") is not None:
        attribute["default"] = checked_value(
            setting["default"], setting["type"], setting["name"]
        )
    return attribute


# ---------------------------------------------------------------- where they go


def interfaces_package(model: Model, top: str) -> tuple[str, dict]:
    """The design's own interfaces package, <Top>Interfaces: found, or created
    in a new file next to the top's (<top>_interfaces.json)."""
    name = top + INTERFACES_SUFFIX
    for fid, doc in model.docs.items():
        if doc.get("package", {}).get("name") == name:
            return fid, doc["package"]
    top_file, _, _ = model.part_def(top)
    fid = str(PurePath(top_file).parent / interfaces_file_name(top))
    if fid in model.docs:
        raise OpError("taken", f"{fid} exists but is not package {name}")
    model.docs[fid] = new_interfaces_document(name, top)
    model.reindex()
    return fid, model.docs[fid]["package"]


def interfaces_file_name(top: str) -> str:
    """DroneControlFPGA -> drone_control_fpga_interfaces.json"""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", top)
    return f"{words.lower()}_interfaces.json"


def new_interfaces_document(name: str, top: str) -> dict:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "package": {
            "name": name,
            "doc": f"The interfaces (port defs) {top}'s design defines for itself.",
            "imports": [{"name": "ScalarValues::*"}, {"name": "PortDefs::*"}],
            "portDefs": [],
        },
    }


# ---------------------------------------------------------------- the table

# ---------------------------------------------------------------- an interface's items


def set_interface_items(model: Model, port_def: str, items: list) -> Result:
    """The items interface `port_def` declares, from the driving role's side:
    [{"name", "direction", "type"?}]. Given the mirror (conjugateOf), they
    are set on the driving role, in and out swapped. A new item def is made
    next to the interface. An item a part's flow uses cannot go."""
    definition = interface_def(model, port_def)
    swap = bool(definition.get("conjugateOf"))
    if swap:
        definition = interface_def(model, definition["conjugateOf"])
    wanted = [checked_item(item, swap) for item in items]
    check_item_defs_free(model, wanted)
    check_items_kept(model, definition, {item["name"] for item in wanted})
    file, package, _ = model.port_defs[definition["name"]]
    for item in wanted:
        make_item_def(model, (file, package), item)
    if wanted:
        definition["items"] = wanted
    else:
        definition.pop("items", None)
    return Result({file})


def interface_def(model: Model, name: str) -> dict:
    entry = model.port_defs.get(name)
    if entry is None:
        raise OpError("not_found", f"no interface {name}")
    return entry[2]


def checked_item(item: dict, swap: bool) -> dict:
    name, direction = item.get("name"), item.get("direction")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError("bad_name", f'"{name}" is not a legal item name.')
    if direction not in ("in", "out"):
        raise OpError("bad_request", 'an item\'s direction is "in" or "out"')
    if swap:
        direction = {"in": "out", "out": "in"}[direction]
    checked = {"name": name, "direction": direction}
    if item.get("type"):
        checked["type"] = short(item["type"])
    return checked


def check_item_defs_free(model: Model, items: list) -> None:
    """A new item def's name must not be another definition's (names are
    global): the family `Time` and an item def `Time` would clash."""
    taken = _def_names(model) - set(model.item_defs)
    for item in items:
        if item.get("type") in taken:
            raise OpError(
                "exists",
                f"{item['type']} is already the name of another definition: "
                "choose another item def name",
            )


def check_items_kept(model: Model, definition: dict, kept: set) -> None:
    """Refuse to drop an item some part def's flow uses (`csr.write`)."""
    for name in {item["name"] for item in definition.get("items", [])} - kept:
        user = flow_user(model, definition["name"], name)
        if user:
            raise OpError(
                "in_use",
                f"{definition['name']}.{name} is used by {user}: remove that first",
            )


def flow_user(model: Model, interface: str, item: str) -> str | None:
    """A part def with a flow to `port.item` on a port of that interface
    (either role)."""
    roles = {interface, model.counterpart(interface)}
    for _, _, owner in model.part_defs.values():
        ports = {
            ident(port)
            for port in owner.get("ports", [])
            if short(port.get("type")) in roles
        }
        for flow in owner.get("flows", []):
            for end in (flow["from"], flow["to"]):
                port, _, name = end.partition(".")
                if port in ports and name == item:
                    return owner["name"]
    return None


def make_item_def(model: Model, where: tuple, item: dict) -> None:
    """The item def, next to the interface, if there is none by that name."""
    if not item.get("type") or item["type"] in model.item_defs:
        return
    file, package = where
    package.setdefault("itemDefs", []).append({"name": item["type"]})
    model.reindex()


def add_item_def(model: Model, top: str, spec: dict) -> Result:
    """A new item def in `top`'s interfaces package (next to the interfaces
    that carry it; `top` is the design's top, or an IP's part def for one
    that belongs to the IP): spec = {name, doc?, specializes?}. Its name,
    like every definition's, must be free. `specializes`: the item def it
    is a kind of (decision 18), made visible to the package."""
    name = spec.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError("bad_name", f'"{name}" is not a legal item def name.')
    if name in _def_names(model):
        raise OpError("exists", f"{name} is already the name of a definition")
    file, package = interfaces_package(model, top)
    item_def = {"name": name}
    if spec.get("doc"):
        item_def["doc"] = spec["doc"]
    if spec.get("specializes"):
        item_def["specializes"] = [general_item_def(model, spec["specializes"])]
        model.ensure_def_import(package, model.item_defs, spec["specializes"])
    package.setdefault("itemDefs", []).append(item_def)
    model.reindex()
    return Result({file}, data={"name": name})


def general_item_def(model: Model, name) -> str:
    """The item def a new one is a kind of, as written (it must exist)."""
    if not isinstance(name, str) or model.item_defs.get(name) is None:
        raise OpError("not_found", f"no item def {name}")
    return name


def delete_item_def(model: Model, name: str) -> Result:
    """Delete the design's item def `name`. Refused for the library's, and
    while anything is typed by it (an interface's item, a port's, an action
    def's): those are named, to change first."""
    entry = model.item_defs.get(name)
    if entry is None:
        raise OpError("not_found", f"no item def {name}")
    file, package, item_def = entry
    if "library" in PurePath(file).parts:
        raise OpError("library", f"{name} is the library's: it is not deleted here")
    users = item_def_users(model, item_def)
    if users:
        raise OpError(
            "in_use", f"{name} types {', '.join(users)}: change or remove those first"
        )
    package["itemDefs"].remove(item_def)
    if not package["itemDefs"]:
        del package["itemDefs"]
    model.reindex()
    return Result({file})


def item_def_users(model: Model, item_def: dict) -> list[str]:
    """What is typed by it: "TimeStampSource.timeStamp", "Send.timeStamp".
    By the definition, not its name: the library's SpiRead and a design's
    SpiRead are two item defs."""
    users = []
    for index, key in (
        (model.port_defs, "items"),
        (model.action_defs, "parameters"),
    ):
        for def_name, (_, _, definition) in index.items():
            users += typed_by(model, definition.get(key, []), item_def, def_name)
    for def_name, (_, _, owner) in model.part_defs.items():
        for port in owner.get("ports", []):
            place = f"{def_name}.{ident(port)}"
            users += typed_by(model, port.get("items", []), item_def, place)
    return users


def typed_by(model: Model, items: list, item_def: dict, owner: str) -> list[str]:
    """The items typed by `item_def`: "Owner.item"."""
    return [
        f"{owner}.{item['name']}"
        for item in items
        if may_be_typed_by(model, item, item_def)
    ]


def may_be_typed_by(model: Model, item: dict, item_def: dict) -> bool:
    """Is the item typed by `item_def`? An ambiguous type counts as yes: it
    might mean it, and deleting it would change what the item means."""
    if short(item.get("type")) != item_def["name"]:
        return False
    try:
        place = model.item_defs.get(item.get("type"))
    except OpError:
        return True
    return place is not None and place[2] is item_def


def delete_interface(model: Model, name: str) -> Result:
    """Delete the design's interface `name` (either role) and its other role.
    Refused for the library's, and while a port is typed by either role or
    another port def is built on one (those are named). The family stays."""
    roles = interface_roles(model, name)
    for role in roles:
        if "library" in PurePath(model.port_defs[role][0]).parts:
            raise OpError("library", f"{role} is the library's: not deleted here")
    users = role_users(model, set(roles))
    if users:
        raise OpError(
            "in_use",
            f"{', '.join(roles)} used by {', '.join(users)}: change those first",
        )
    changed = set()
    for file, package, definition in [model.port_defs[role] for role in roles]:
        package["portDefs"].remove(definition)
        changed.add(file)
    model.reindex()
    return Result(changed, data={"deleted": roles})


def interface_roles(model: Model, name: str) -> list[str]:
    """The role named, then its other role if it has a named one."""
    if name not in model.port_defs:
        raise OpError("not_found", f"no interface {name}")
    other = model.counterpart(name)
    return [short(name)] + ([other] if other != short(name) else [])


def role_users(model: Model, roles: set) -> list[str]:
    """ "TIMESTAMP.timestamp0", "port def X": what uses one of the roles."""
    users = []
    for def_name, (_, _, owner) in model.part_defs.items():
        for port in owner.get("ports", []):
            if short(port.get("type")) in roles:
                users.append(f"{def_name}.{ident(port)}")
    for def_name, (_, _, definition) in model.port_defs.items():
        built_on = {short(general) for general in definition.get("specializes", [])}
        built_on.add(short(definition.get("conjugateOf")))
        if def_name not in roles and built_on & roles:
            users.append(f"port def {def_name}")
    return users


def set_interface_attributes(model: Model, port_def: str, spec: dict) -> Result:
    """The signals and settings of the design's interface `port_def`, as HA
    2's Port defs tab edits them: spec = {signals: [{name, direction,
    width?}], settings: [{name, type, default?}]}. Given the mirror
    (conjugateOf), the signals are from its side and are set on the driving
    role, in and out swapped. Refused for the library's; a setting cannot go,
    or change type, while a port gives it a value it would not take."""
    definition = interface_def(model, port_def)
    swap = bool(definition.get("conjugateOf"))
    if swap:
        definition = interface_def(model, definition["conjugateOf"])
    file = model.port_defs[definition["name"]][0]
    if "library" in PurePath(file).parts:
        raise OpError("library", f"{definition['name']} is the library's: not here")
    signals = [swapped_signal(signal, swap) for signal in spec.get("signals") or []]
    settings = spec.get("settings") or []
    check_members(signals, settings)
    check_settings_kept(model, definition, settings)
    docs = {
        a["name"]: a["doc"] for a in definition.get("attributes", []) if a.get("doc")
    }
    attributes = [setting_attribute(s) for s in settings]
    attributes += [signal_attribute(s) for s in signals]
    for attribute in attributes:
        if attribute["name"] in docs:
            attribute["doc"] = docs[attribute["name"]]
    if attributes:
        definition["attributes"] = attributes
    else:
        definition.pop("attributes", None)
    return Result({file})


def swapped_signal(signal: dict, swap: bool) -> dict:
    if not swap:
        return signal
    other = {"in": "out", "out": "in"}.get(
        signal.get("direction"), signal.get("direction")
    )
    return {**signal, "direction": other}


def check_settings_kept(model: Model, definition: dict, settings: list) -> None:
    """Every value a port gives a setting still has its setting, of a type
    that takes it."""
    types = {s["name"]: s["type"] for s in settings}
    for attribute in all_attributes(model, definition):  # inherited ones stay
        if "direction" not in attribute and attribute["name"] not in types:
            if not any(a is attribute for a in definition.get("attributes", [])):
                types[attribute["name"]] = short(attribute["type"])
    roles = {definition["name"], model.counterpart(definition["name"])}
    for def_name, (_, _, owner) in model.part_defs.items():
        for port in owner.get("ports", []):
            if short(port.get("type")) in roles:
                check_port_values(port, types, f"{def_name}.{ident(port)}")


def check_port_values(port: dict, types: dict, where: str) -> None:
    for name, value in port.get("redefines", {}).items():
        if name not in types:
            raise OpError(
                "in_use", f"{where} sets {name} = {value}: remove that value first"
            )
        if types[name] in SETTING_TYPES:  # an enum def's value is checked when set
            checked_value(value, types[name], f"{where}.{name}")


def specialize_interface(model: Model, top: str, spec: dict) -> Result:
    """A new interface that specializes another (`ReceiverUartTX :> UartTX`,
    its mirror `ReceiverUartRX`): it has everything the general one has
    (signals, settings, items) and adds its own. spec = {def (either role
    of the general one), driver, mirror}. Made in `top`'s design's
    interfaces package."""
    general = driving_role(model, short(spec["def"]))
    for key in ("driver", "mirror"):
        check_new_name(model, spec.get(key), key, allow_family=False)
    if spec["driver"] == spec["mirror"]:
        raise OpError("bad_name", "the two sides need different names")
    file, package = interfaces_package(model, top)
    if model.port_defs[general["name"]][1] is not package:
        model.ensure_import(package, general["name"])
    driver = {"name": spec["driver"], "specializes": [general["name"]]}
    mirror = {
        "name": spec["mirror"],
        "doc": f"The other end of a {spec['driver']}.",
        "conjugateOf": spec["driver"],
    }
    package.setdefault("portDefs", []).extend([driver, mirror])
    model.reindex()
    return Result({file}, data={"driver": spec["driver"]})


INTERFACE_OPERATIONS = {
    "new_port": (
        lambda m, a: new_port(m, a["def"], a["name"], a),
        ["def", "name"],
        ["type", "settings", "excludeFromHdl", "doc"],
    ),
    "set_port_properties": (
        lambda m, a: set_port_properties(
            m,
            a["def"],
            a["port"],
            a.get("settings"),
            a.get("excludeFromHdl"),
            a.get("doc"),
            a.get("standard"),
        ),
        ["def", "port"],
        ["settings", "excludeFromHdl", "doc", "standard"],
    ),
    "add_interface": (
        lambda m, a: add_interface(m, a["top"], a),
        ["top", "family", "driver", "mirror", "signals"],
        ["familyDoc", "doc", "settings"],
    ),
    "specialize_interface": (
        lambda m, a: specialize_interface(m, a["top"], a),
        ["top", "def", "driver", "mirror"],
        [],
    ),
    "set_interface_items": (
        lambda m, a: set_interface_items(m, a["def"], a["items"]),
        ["def", "items"],
        [],
    ),
    "add_item_def": (
        lambda m, a: add_item_def(m, a["top"], a),
        ["top", "name"],
        ["doc", "specializes"],
    ),
    "delete_item_def": (
        lambda m, a: delete_item_def(m, a["name"]),
        ["name"],
        [],
    ),
    "set_interface_attributes": (
        lambda m, a: set_interface_attributes(
            m, a["def"], {"signals": a.get("signals"), "settings": a.get("settings")}
        ),
        ["def"],
        ["signals", "settings"],
    ),
    "delete_interface": (
        lambda m, a: delete_interface(m, a["name"]),
        ["name"],
        [],
    ),
}

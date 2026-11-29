"""What a port carries: the items its interface declares, and any its usage
declares itself (decided with the user, 2026-11-29).

An interface (port def) says once what travels on it, from the driver's side:

    abstract port def MemoryMappedManager {
        out item write : RegisterWrite;
        in item writeResponse : RegisterWriteResponse;
        ...
    }

A port def that specializes it (`Axi4LiteManager :> MemoryMappedManager`)
carries the same items; the other role (`Axi4LiteSubordinate`, conjugateOf
the manager) carries them with in and out swapped. A port usage may also
declare items of its own (`port eth_rgmii : RgmiiMac { in item cmdFrame :
EthFrame; }`), as before; an item of the usage hides the interface's of the
same name.

The functions take `port_def_of(name)`: the port def of that name, or None,
so the editor's model (core.ops.Model) and the loader's (core.model) can both
use them.
"""

from __future__ import annotations

SWAP = {"in": "out", "out": "in", "inout": "inout"}


def interface_items(port_def_of, name: str | None) -> list[dict]:
    """The items an interface carries: its own, those of what it
    specializes, or its base's swapped when it is a conjugate role."""
    return interface_items_seen(port_def_of, name, set())


def interface_items_seen(port_def_of, name, seen: set) -> list[dict]:
    definition = port_def_of(unqualified(name)) if name else None
    if definition is None or definition["name"] in seen:
        return []
    seen.add(definition["name"])
    if definition.get("conjugateOf"):
        base = interface_items_seen(port_def_of, definition["conjugateOf"], seen)
        return [swapped(item) for item in base]
    items = list(definition.get("items", []))
    for general in definition.get("specializes", []):
        items += interface_items_seen(port_def_of, general, seen)
    return without_repeats(items)


def port_items(port_def_of, port: dict) -> list[dict]:
    """Every item a port usage carries: its own, then its interface's."""
    own = list(port.get("items", []))
    names = {item["name"] for item in own}
    inherited = [
        item
        for item in interface_items(port_def_of, port.get("type"))
        if item["name"] not in names
    ]
    return own + inherited


def carrying_view(port_def_of, port: dict) -> dict:
    """The port as its items read: a copy whose items include its
    interface's. For reading only: new items go on the port itself."""
    return {**port, "items": port_items(port_def_of, port)}


def is_from_interface(port: dict, name: str) -> bool:
    """Whether a port's item comes from its interface (not its usage)."""
    return not any(item["name"] == name for item in port.get("items", []))


def swapped(item: dict) -> dict:
    return {**item, "direction": SWAP[item["direction"]]}


def without_repeats(items: list[dict]) -> list[dict]:
    seen, kept = set(), []
    for item in items:
        if item["name"] not in seen:
            seen.add(item["name"])
            kept.append(item)
    return kept


def unqualified(name: str) -> str:
    return name.split("::")[-1]


def ops_port_defs(model):
    """port_def_of for core.ops.Model."""

    def port_def_of(name: str):
        entry = model.port_defs.get(name)
        return entry[2] if entry else None

    return port_def_of


def loader_port_defs(loaded):
    """port_def_of for core.model's loader (_JsonModel)."""

    def port_def_of(name: str):
        entry = loaded.defs.get(name)
        if entry is None or entry[0] != "portDefs":
            return None
        return entry[1]

    return port_def_of

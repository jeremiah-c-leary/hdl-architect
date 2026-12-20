"""What a command changed, as classified lines (the user, 2026-12-13, after two
agent trials: "agents would like feedback on what is happening after they
give a command"; "The agent shouldn't be surprised").

The model files are compared before and after the command, element by
element, so nothing can change without a line:

    [ADDED]   part def TEMPMON :> Rtl
    [ADDED]   port TEMPMON.clk : ClockIn  (automatic: every new block starts
              with a clock and a reset)
              to change it: ha delete-port TEMPMON.clk
    [CHANGED] port TEMPMON.I2C : I2cController  (type: BitIn → I2cController)
    [REMOVED] connect host_uart.regs to reg_xbar.host  (in SensorHubFpga)
    [OPEN]    TEMP_MON.clk, TEMP_MON.rst are not connected  (in SensorHubFpga)
    [NOTE]    ... (an operation's note: a fact that is not a change)

An element is anything in one of the model's lists (part defs, parts, ports,
connections, items, metadata, ...); its other values (type, doc, redefines,
steps) are its fields. An operation that decides something by itself says
so with note_automatic(ref, reason, how): the line gets "(automatic: why)"
and how to change it. The same entries go out as JSON (as_json) for agents
and scripts.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

# list key -> the SysML element its entries are
ELEMENT_KINDS = {
    "packages": "package",
    "imports": "import",
    "comments": "comment",
    "attributeDefs": "attribute def",
    "itemDefs": "item def",
    "metadataDefs": "metadata def",
    "portDefs": "port def",
    "partDefs": "part def",
    "actionDefs": "action def",
    "attributes": "attribute",
    "items": "item",
    "parameters": "item",
    "actions": "action",
    "performs": "perform",
    "parts": "part",
    "ports": "port",
    "connections": "connect",
    "bindings": "bind",
    "flows": "flow",
    "allocations": "allocate",
    "metadata": "metadata",
    "constraints": "constraint",
    "enumeratedValues": "enum",
}

DEFINITIONS = {
    "attribute def",
    "item def",
    "metadata def",
    "port def",
    "part def",
    "action def",
}


@dataclass
class Element:
    """One element of the model: its kind, how to name it, its own values."""

    kind: str
    ref: str  # how commands and notes name it: "TEMPMON.clk"
    text: str  # how a line shows it: "port TEMPMON.clk : ClockIn"
    fields: dict
    place: int = 0  # its place in its list


@dataclass
class Change:
    change: str  # added, changed, removed
    element: Element
    details: list[str] = field(default_factory=list)  # "type: A → B"
    automatic: dict | None = None  # {"reason", "how"}


@dataclass
class Report:
    changes: list[Change]
    open: list[dict]  # {"text", "sheet", "part", "ports"}
    notes: list[str]


# ------------------------------------------------------------ automatic choices

_automatic: ContextVar[list | None] = ContextVar("automatic", default=None)

# Whether operations may guess (the user, 2026-12-20): a new block's clock
# and reset, a new port's only clock, a SYSREF's only clock. HA 2 lets them
# (a person drawing wants a block ready to wire); the `ha` commands do not,
# unless --automatic: an agent says each fact itself, and the process's
# checks name what it has left. Facts copied from elsewhere (a wired port's
# settings, a device's default margins) are not guesses: always made.
_guesses: ContextVar[bool] = ContextVar("guesses", default=True)


def guesses_allowed() -> bool:
    return _guesses.get()


@contextmanager
def guesses(allowed: bool):
    """While a command runs: whether its operations may guess."""
    token = _guesses.set(allowed)
    try:
        yield
    finally:
        _guesses.reset(token)


def note_automatic(ref: str, reason: str, how: str | None = None) -> None:
    """An operation chose something by itself: the element `ref`, why, and
    the command that changes it. Kept only while a command records them."""
    recorded = _automatic.get()
    if recorded is not None:
        recorded.append({"ref": ref, "reason": reason, "how": how})


@contextmanager
def recording():
    """While a command runs: the automatic choices its operations make."""
    recorded: list = []
    token = _automatic.set(recorded)
    try:
        yield recorded
    finally:
        _automatic.reset(token)


# ------------------------------------------------------------ the elements


def elements_of(docs: dict) -> dict:
    """Every element of the model files: {(file, path...): Element}."""
    found: dict = {}
    for file, doc in docs.items():
        package = doc.get("package")
        if isinstance(package, dict):
            add_element(found, (file,), (package, "packages", ""), 0)
    return found


def add_element(found: dict, parent_key: tuple, entry: tuple, index: int) -> None:
    """The element and, below it, the elements in its lists. `index` is its
    place in its list (what tells apart elements with no name)."""
    node, list_key, owner = entry
    kind = ELEMENT_KINDS[list_key]
    identity = identity_of(node, list_key, index)
    key = parent_key + ((list_key, identity),)
    element = describe(node, kind, owner)
    element.place = index
    found[key] = element
    child_owner = owner_for_children(node, kind, element)
    for child_list, children in node.items():
        if child_list in ELEMENT_KINDS and isinstance(children, list):
            for place, child in enumerate(children):
                if isinstance(child, dict):
                    add_element(found, key, (child, child_list, child_owner), place)


def identity_of(node: dict, list_key: str, index: int) -> str:
    """What tells it from its siblings: its name, its ends, its type."""
    if "name" in node and list_key != "imports":
        return node["name"]
    if "ends" in node:
        return " ↔ ".join(sorted(node["ends"]))
    if "from" in node:
        return f"{node['from']} → {node['to']}"
    if list_key == "metadata":
        return short(node.get("type"))
    if list_key == "imports":
        return node.get("name", "")
    return f"#{index}"


def owner_for_children(node: dict, kind: str, element: Element) -> str:
    """How its children name their owner: a def by its name, a usage by its
    ref (TEMPMON.I2C), a connection by its ends."""
    if kind in ("package",) or kind in DEFINITIONS:
        return node.get("name", "")
    return element.ref


def fields_of(node: dict) -> dict:
    """Its own values: everything but its name and the lists of elements."""
    return {
        key: value
        for key, value in node.items()
        if key != "name" and not (key in ELEMENT_KINDS and isinstance(value, list))
    }


# ------------------------------------------------------------ how it is named


def describe(node: dict, kind: str, owner: str) -> Element:
    ref = ref_of(node, kind, owner)
    return Element(kind, ref, text_of(node, kind, (owner, ref)), fields_of(node))


def ref_of(node: dict, kind: str, owner: str) -> str:
    if kind in DEFINITIONS or kind == "package":
        return node.get("name", "")
    if kind in ("connect", "bind"):
        return f"{owner}: {' ↔ '.join(node.get('ends', []))}"
    if kind in ("flow", "allocate"):
        return f"{owner}: {node.get('from')} → {node.get('to')}"
    if kind == "metadata":
        return f"{owner}@{short(node.get('type'))}"
    if kind == "import":
        return f"{owner} imports {node.get('name')}"
    return f"{owner}.{node.get('name', '')}"


def text_of(node: dict, kind: str, where: tuple) -> str:
    owner, ref = where
    if kind == "metadata def":
        # its values (an interface standard's document), as a port's settings
        # (the button LED trial, 2026-12-20: they were not shown)
        return f"{kind} {ref}{generals(node)}{settings(node.get('redefines'))}"
    if kind in DEFINITIONS or kind == "package":
        return f"{kind} {ref}{generals(node)}"
    if kind == "connect":
        return f"connect {' to '.join(node['ends'])}  (in {owner})"
    if kind == "bind":
        return f"bind {' = '.join(node['ends'])}  (in {owner})"
    if kind in ("flow", "allocate"):
        return f"{kind} {node.get('from')} to {node.get('to')}  (in {owner})"
    if kind == "metadata":
        return f"@{short(node.get('type'))} on {owner}{settings(node.get('values'))}"
    if kind == "import":
        return f"import {node.get('name')}  (in {owner})"
    if kind == "comment":
        return f"comment on {owner}"
    if short(node.get("type")) == "AddressWindow":
        return window_text(node, owner)
    return usage_text(node, kind, ref)


def usage_text(node: dict, kind: str, ref: str) -> str:
    """A usage's line: "in item TuneDac.prepare : Assert",
    "port TEMPMON.rst : ResetIn  (clock_port = clk)"."""
    direction = f"{node['direction']} " if node.get("direction") else ""
    conjugated = "~" if node.get("conjugated") else ""
    typed = f" : {conjugated}{short(node['type'])}" if node.get("type") else ""
    values = node.get("redefines") or node.get("values")
    return f"{direction}{kind} {ref}{typed}{settings(values)}"


def window_text(node: dict, owner: str) -> str:
    """ "window on reg_xbar.adc0 ↔ acquisition.adc0_regs: 0x0000–0x0FFF (4 KiB)"."""
    values = node.get("redefines") or {}
    base, size = values.get("base"), values.get("size")
    if not isinstance(base, int) or not isinstance(size, int) or size <= 0:
        return f"window on {connection_ends(owner)}{settings(values)}"
    span = f"0x{base:04X}–0x{base + size - 1:04X} ({byte_size(size)})"
    return f"window on {connection_ends(owner)}: {span}"


def connection_ends(owner: str) -> str:
    """ "SensorHubFpga: a ↔ b" → "a ↔ b (in SensorHubFpga)"."""
    sheet, _, ends = owner.partition(": ")
    return f"{ends}  (in {sheet})" if ends else owner


def byte_size(size: int) -> str:
    for unit, scale in (("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if size >= scale and size % scale == 0:
            return f"{size // scale} {unit}"
    return f"{size} bytes"


def generals(node: dict) -> str:
    specializes = node.get("specializes") or []
    if not specializes:
        return ""
    return " :> " + ", ".join(short(each) for each in specializes)


def settings(values) -> str:
    """ "  (clock_port = clk, base = 0)"; nothing for none."""
    if not values:
        return ""
    if not isinstance(values, dict):
        return f"  ({values})"
    pairs = [f"{key} = {shown(value)}" for key, value in values.items()]
    return f"  ({', '.join(pairs)})"


def shown(value) -> str:
    if isinstance(value, dict) and "expr" in value:
        return str(value["expr"])
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k} = {shown(v)}" for k, v in value.items()) + "}"
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"  # SysML's literals, not Python's
    return str(value)


def short(name) -> str:
    return name.split("::")[-1] if isinstance(name, str) else str(name)


# ------------------------------------------------------------ the differences


def compare(before: dict, after: dict, automatic: list) -> list[Change]:
    """Added and changed in the model's order, then removed. An element
    renamed (or a wire whose end was renamed) is one change, not a removal
    and an addition: see renamed()."""
    added = {key: each for key, each in after.items() if key not in before}
    removed = {key: each for key, each in before.items() if key not in after}
    was = renamed(removed, added)  # new key -> old key
    changes = []
    for key, element in after.items():
        old_key = key if key in before else was.get(key)
        if old_key is None:
            changes.append(Change("added", element))
            continue
        details = change_details((old_key, before[old_key]), (key, element))
        if details:
            changes.append(Change("changed", element, details))
    gone = set(was.values())
    for key, element in before.items():
        if key not in after and key not in gone:
            changes.append(Change("removed", element))
    mark_automatic(changes, automatic)
    return changes


def change_details(old: tuple, new: tuple) -> list[str]:
    """ "renamed: i2c → bus", then its fields that changed."""
    (old_key, old_element), (new_key, new_element) = old, new
    details = []
    if old_key[-1] != new_key[-1] and "name" in identity_kinds(new_key):
        details.append(f"renamed: {old_key[-1][1]} → {new_key[-1][1]}")
    return details + field_changes(old_element.fields, new_element.fields)


def identity_kinds(key: tuple) -> set:
    """What its identity is: a name, unless it is a wire or flow."""
    if key[-1][0] in WIRES:
        return {"ends"}
    return {"name"}


WIRES = {"connections", "bindings", "flows", "allocations"}


def renamed(removed: dict, added: dict) -> dict:
    """{new key: old key} for an element that is the same one under a new
    name (same list, same owner, same values), with everything inside it; and
    for a wire in the same place of its list whose ends changed."""
    was: dict = {}
    for old_key, old in removed.items():
        new_key = same_element(old_key, old, (added, was))
        if new_key:
            was[new_key] = old_key
            was.update(inside(old_key, new_key, (removed, added)))
    return was


def same_element(old_key: tuple, old: Element, found: tuple):
    added, was = found
    for new_key, new in added.items():
        if new_key in was or new_key[:-1] != old_key[:-1]:
            continue
        if new_key[-1][0] != old_key[-1][0] or new.kind != old.kind:
            continue
        if is_wire(old_key) and new.place == old.place:
            return new_key
        if not is_wire(old_key) and new.fields == old.fields:
            return new_key
    return None


def is_wire(key: tuple) -> bool:
    return key[-1][0] in WIRES


def inside(old_key: tuple, new_key: tuple, both: tuple) -> dict:
    """The elements inside a renamed one: the same path below it."""
    removed, added = both
    depth = len(old_key)
    pairs = {}
    for key in removed:
        if key[:depth] == old_key and len(key) > depth:
            moved = new_key + key[depth:]
            if moved in added:
                pairs[moved] = key
    return pairs


def is_group(value) -> bool:
    """A dict of fields (redefines, values), not one value: an enum literal
    {"expr": ...} is a value (the button LED trial, 2026-12-20: the line
    said `expr: none → ActiveLevel::low`, not `active`)."""
    return isinstance(value, dict) and "expr" not in value


def field_changes(old: dict, new: dict) -> list[str]:
    """ "type: BitIn → I2cController", "clock_port: none → clk", "doc changed"."""
    details = []
    for key in sorted(set(old) | set(new)):
        before, after = old.get(key), new.get(key)
        if before == after:
            continue
        if is_group(before) or is_group(after):
            details += field_changes(before or {}, after or {})
        elif key in ("doc", "steps", "body"):
            details.append(f"{key} changed")
        else:
            details.append(f"{key}: {shown_field(before)} → {shown_field(after)}")
    return details


def shown_field(value) -> str:
    if isinstance(value, list):
        return ", ".join(short(each) for each in value) or "none"
    return shown(value)


def mark_automatic(changes: list[Change], automatic: list) -> None:
    by_ref = {each["ref"]: each for each in automatic}
    for change in changes:
        chosen = by_ref.get(change.element.ref)
        if chosen and change.change != "removed":
            change.automatic = {"reason": chosen["reason"], "how": chosen["how"]}


# ------------------------------------------------------------ left open


def open_ends(docs: dict, changes: list[Change]) -> list[dict]:
    """Parts the command added, or whose part def got ports: their ports that
    nothing connects yet, on the sheet they are on."""
    touched = touched_defs(changes)
    added_parts = {c.element.ref for c in changes if is_added(c, "part")}
    found = []
    for sheet in part_defs_of(docs).values():
        for part in sheet.get("parts", []):
            ref = f"{sheet['name']}.{part['name']}"
            if ref in added_parts or short(part.get("type")) in touched:
                found += unconnected(docs, sheet, part)
    return found


def touched_defs(changes: list[Change]) -> set[str]:
    """Part defs that got a port."""
    return {c.element.ref.split(".")[0] for c in changes if is_added(c, "port")}


def is_added(change: Change, kind: str) -> bool:
    return change.change == "added" and change.element.kind == kind


def part_defs_of(docs: dict) -> dict:
    """{name: part def} in every file (nested packages too)."""
    found: dict = {}
    for doc in docs.values():
        collect_part_defs(doc.get("package") or {}, found)
    return found


def collect_part_defs(package: dict, found: dict) -> None:
    for definition in package.get("partDefs", []):
        found[definition["name"]] = definition
    for nested in package.get("packages", []):
        collect_part_defs(nested, found)


def unconnected(docs: dict, sheet: dict, part: dict) -> list[dict]:
    """One entry for the part, naming its ports nothing connects on the sheet."""
    definition = part_defs_of(docs).get(short(part.get("type")))
    if definition is None:
        return []
    wired = wired_ends(sheet)
    ports = [
        port["name"]
        for port in definition.get("ports", [])
        if f"{part['name']}.{port['name']}" not in wired
    ]
    if not ports:
        return []
    names = ", ".join(f"{part['name']}.{port}" for port in ports)
    verb = "is" if len(ports) == 1 else "are"
    text = f"{names} {verb} not connected  (in {sheet['name']})"
    return [
        {"text": text, "sheet": sheet["name"], "part": part["name"], "ports": ports}
    ]


def wired_ends(sheet: dict) -> set[str]:
    ends = set()
    for wire in sheet.get("connections", []) + sheet.get("bindings", []):
        ends |= set(wire.get("ends", []))
    return ends


# ------------------------------------------------------------ the report


def report(before_docs: dict, after_docs: dict, outcome: tuple) -> Report:
    """`outcome` is (the operation's notes, the automatic choices recorded)."""
    notes, automatic = outcome
    changes = compare(elements_of(before_docs), elements_of(after_docs), automatic)
    return Report(changes, open_ends(after_docs, changes), list(notes))


TAGS = {"added": "[ADDED]", "changed": "[CHANGED]", "removed": "[REMOVED]"}
TAG_WIDTH = 10


def as_lines(made: Report) -> list[str]:
    lines = []
    for change in made.changes:
        lines += change_lines(change)
    lines += [tagged("[OPEN]", each["text"]) for each in made.open]
    lines += [tagged("[NOTE]", note) for note in made.notes]
    return lines


def change_lines(change: Change) -> list[str]:
    text = change.element.text
    if change.details:
        text += f"  ({'; '.join(change.details)})"
    if change.automatic:
        text += f"  (automatic: {change.automatic['reason']})"
    lines = [tagged(TAGS[change.change], text)]
    if change.automatic and change.automatic.get("how"):
        lines.append(" " * TAG_WIDTH + f"to change it: {change.automatic['how']}")
    return lines


def tagged(tag: str, text: str) -> str:
    return f"{tag:<{TAG_WIDTH}}{text}"


def as_json(made: Report, wrote: list[str]) -> dict:
    return {
        "changes": [change_entry(change) for change in made.changes],
        "open": made.open,
        "notes": made.notes,
        "wrote": wrote,
    }


def change_entry(change: Change) -> dict:
    entry = {
        "change": change.change,
        "element": change.element.kind,
        "ref": change.element.ref,
        "text": change.element.text,
    }
    if change.details:
        entry["details"] = change.details
    if change.automatic:
        entry["automatic"] = True
        entry["reason"] = change.automatic["reason"]
        if change.automatic.get("how"):
            entry["howToChange"] = change.automatic["how"]
    return entry

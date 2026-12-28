"""What a command may be given, listed from the design's own model: the
interfaces (`ha add-port --list`, `ha set-interface --list`), the kinds
(`ha add-part-def --list`, `ha set-kind --list`) and the part defs
(`ha add-part-usage --list`).

The agent trials (2026-12-13) read the library's JSON to find these; HA 2
shows them in its menus. The rules are the menus' (editor/static/
interfaces.js and partgeneraltab.js), so both views list the same things:
- An interface's family is the abstract port def it specializes; a mirror
  role (conjugateOf) is in its driver's family; one built on a concrete port
  def is in that one's family. The library's families come first, then the
  design's own.
- The kinds are the part defs HA 2 offers for a new part (Add Rtl…, ...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hdl_architect.core.ops import Model, short

LIBRARY_PACKAGE = "PortDefs"
OTHER = "Other"
# HA 2's kinds, in its order (state.js KIND_COLORS), less the hidden ones
# (partgeneraltab.js HIDDEN_KINDS).
KINDS_IN_ORDER = (
    "SystemPart",
    "FpgaPart",
    "Fpga",
    "HwPart",
    "HwAssembly",
    "Subsystem",
    "ComponentSubsystem",
    "Rtl",
    "VendorIp",
    "HardMacro",
    "RegisterFile",
)


@dataclass
class Family:
    name: str
    doc: str
    in_library: bool
    roles: list[tuple[str, str]] = field(default_factory=list)  # (name, doc)


# ---------------------------------------------------------------- interfaces


def interface_families(model: Model) -> list[Family]:
    """Every family with roles: the library's first, then the design's."""
    families: dict[str, Family] = {}
    for qualified, (_, _, definition) in model.port_defs.places.items():
        add_to_family(model, families, qualified, definition)
    found = [family for family in families.values() if family.roles]
    return [f for f in found if f.in_library] + [f for f in found if not f.in_library]


def add_to_family(model: Model, families: dict, qualified: str, definition: dict):
    name = definition["name"]
    if definition.get("isAbstract"):
        ensure_family(model, families, name)
        return
    family = ensure_family(model, families, family_of(model, name))
    family.roles.append((name, first_sentence(definition.get("doc", ""))))


def ensure_family(model: Model, families: dict, name: str) -> Family:
    if name not in families:
        definition = port_def(model, name)
        doc = definition.get("doc", "") if definition else ""
        in_library = name == OTHER or is_in_library(model, name)
        families[name] = Family(name, first_sentence(doc), in_library)
    return families[name]


def family_of(model: Model, name: str) -> str:
    """The abstract port def an interface specializes, else Other."""
    definition = port_def(model, name)
    if definition is None:
        return OTHER
    if definition.get("conjugateOf"):
        return family_of(model, short(definition["conjugateOf"]))
    generals = [short(general) for general in definition.get("specializes", [])]
    built_on = [general for general in generals if not is_abstract(model, general)]
    if built_on:
        return family_of(model, built_on[0])
    abstract = [general for general in generals if is_abstract(model, general)]
    return abstract[0] if abstract else OTHER


def port_def(model: Model, name: str) -> dict | None:
    place = model.port_defs.get(name)
    return place[2] if place else None


def is_abstract(model: Model, name: str) -> bool:
    definition = port_def(model, name)
    return bool(definition and definition.get("isAbstract"))


def is_in_library(model: Model, name: str) -> bool:
    entry = model.port_defs.entry(name)
    return entry is not None and entry.qualified.split("::")[0] == LIBRARY_PACKAGE


# ---------------------------------------------------------------- kinds and part defs


def kinds(model: Model) -> list[tuple[str, str]]:
    """(kind, what it is) for each kind the model has, in HA 2's order."""
    found = []
    for kind in KINDS_IN_ORDER:
        place = model.part_defs.get(kind)
        if place is not None:
            found.append((kind, first_sentence(place[2].get("doc", ""))))
    return found


def part_defs(model: Model) -> list[tuple[str, str]]:
    """(part def, its kind) for each part def a part can be (--def): not
    abstract, and not a kind."""
    found = []
    for _, (_, _, definition) in model.part_defs.places.items():
        if definition.get("isAbstract") or definition["name"] in KINDS_IN_ORDER:
            continue
        found.append((definition["name"], kind_of(model, definition)))
    return sorted(found)


def kind_of(model: Model, definition: dict, seen: set | None = None) -> str:
    """The first kind a part def specializes, directly or through others."""
    seen = seen if seen is not None else set()
    for general in map(short, definition.get("specializes", [])):
        if general in KINDS_IN_ORDER:
            return general
        place = model.part_defs.get(general)
        if place is None or general in seen:
            continue
        seen.add(general)
        kind = kind_of(model, place[2], seen)
        if kind:
            return kind
    return ""


# ---------------------------------------------------------------- the text


# Notes for the model's readers, not for choosing: "(spike10, 2026-11-21)",
# "(master: FPGA Part Def)", "(convention 2)".
HISTORY_NOTE = re.compile(
    r"\s*\((?:[^()]*\d{4}-\d\d-\d\d[^()]*|master:[^()]*|convention \d+)\)"
)
# A sentence ends at ". " before a capital, but not after e.g. or i.e.
SENTENCE_END = re.compile(r"(?<!e\.g)(?<!i\.e)\.\s+(?=[A-Z])")


def first_sentence(doc: str) -> str:
    """A doc's first sentence, on one line, without its history notes."""
    text = HISTORY_NOTE.sub("", " ".join(doc.split()))
    end = SENTENCE_END.search(text)
    return text if end is None else text[: end.start() + 1]


def interfaces_text(model: Model) -> str:
    lines = [
        "Interfaces (port defs) by family: give one as --type. Under each, its",
        "settings (set_port_properties settings='{...}'): type, values, default.",
        "",
    ]
    shown_design = False
    for family in interface_families(model):
        if not family.in_library and not shown_design:
            lines += ["This design", ""]
            shown_design = True
        lines += family_lines(model, family)
    return "\n".join(lines).rstrip()


def family_lines(model: Model, family: Family) -> list[str]:
    lines = [f"{family.name}" + (f"  {family.doc}" if family.doc else "")]
    width = max(len(name) for name, _ in family.roles)
    for name, doc in family.roles:
        lines.append(f"  {name.ljust(width)}  {doc}".rstrip())
        lines += setting_lines(model, name)
    return lines + [""]


# ---------------------------------------------------------------- settings


def setting_lines(model: Model, role: str) -> list[str]:
    """A role's settings, one line each (the button LED trial, 2026-12-19:
    the agent found their names by trial and guessed their values)."""
    rows = [setting_row(model, attribute) for attribute in role_settings(model, role)]
    if not rows:
        return []
    width = max(len(name) for name, _ in rows)
    return [f"      {name.ljust(width)}  {text}".rstrip() for name, text in rows]


def role_settings(model: Model, role: str) -> list[dict]:
    from hdl_architect.core.interface_ops import (
        all_attributes,
        driving_role,
        is_setting_type,
    )

    if model.port_defs.get(role) is None:
        return []
    return [
        attribute
        for attribute in all_attributes(model, driving_role(model, role))
        if "direction" not in attribute
        and is_setting_type(model, short(attribute["type"]))
    ]


def setting_row(model: Model, attribute: dict) -> tuple[str, str]:
    from hdl_architect.core.interface_ops import enum_literals

    type_name = short(attribute["type"])
    literals = enum_literals(model, type_name)
    shape = " | ".join(literals) if literals else type_name
    if "default" in attribute:
        shape += f", default {default_text(attribute['default'])}"
    doc = first_sentence(attribute.get("doc") or "")
    return attribute["name"], f"{shape}  {doc}".rstrip()


def default_text(value) -> str:
    if isinstance(value, dict) and "expr" in value:
        return str(value["expr"]).split("::")[-1]
    return json_text(value)


def json_text(value) -> str:
    import json

    return json.dumps(value)


def kinds_text(model: Model) -> str:
    lines = ["Kinds, for a part def: give one as --kind.", ""]
    lines += two_columns(kinds(model))
    return "\n".join(lines)


def part_defs_text(model: Model) -> str:
    lines = ["Part defs, for a part usage: give one as --def.", ""]
    defs = part_defs(model)
    lines += two_columns(defs) if defs else ["  (none yet: ha add-part-def)"]
    return "\n".join(lines)


def two_columns(rows: list[tuple[str, str]]) -> list[str]:
    width = max((len(name) for name, _ in rows), default=0)
    return [f"  {name.ljust(width)}  {text}".rstrip() for name, text in rows]

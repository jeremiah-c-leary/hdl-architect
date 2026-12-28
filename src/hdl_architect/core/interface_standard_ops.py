"""Interface standards (the user, 2026-12-15 and 2026-12-17; the SDD's 4.3
and 2.2): each standard is defined once, as a metadata def specializing the
library's ProtocolStandard with its document's values, and a hardware
part's port picks it by name, saying beside it whether the interface is
fixed (schema 0.18):

    metadata def UM10204 :> ProtocolStandard {
        attribute :>> standardName = "I2C";
        attribute :>> documentNumber = "UM10204"; ...
    }
    part def Barometer :> HwPart {
        port FPGA : I2cTarget { @UM10204 { fixed = true; } }
    }

The port is the part def's own port, so every part of that def shares it;
port defs stay generic (option A, decided 2026-12-17). Standards live in
the design's interfaces package, like its port defs.

Before 2026-12-17 a port carried the standard's fields itself
(`@ProtocolStandard { standardName = ...; fixed = true; }`). Those are
still read, and `migrate_interface_standards` turns them into standard
defs (identical ones merged), leaving each port its pick and Fixed.
"""

from __future__ import annotations

import re

from hdl_architect.core.interface_ops import (
    NAME_RE,
    ensure_metadata_import,
    interfaces_package,
    metadata_package,
    name_taken,
)
from hdl_architect.core.def_refs import is_library_file
from hdl_architect.core.ops import Model, OpError, Result, _port, short

PROTOCOL_STANDARD = "ProtocolStandard"
# its name before 2026-12-28 (the user: name it for what it asks for): a
# design whose library copy is older still reads
OLD_BASE = "InterfaceStandard"
BASES = {PROTOCOL_STANDARD, OLD_BASE}
# the library's answer when the standard is not found out yet: passes
# standard_001 (something was picked) and needs no document
UNKNOWN = "UnknownProtocol"
TEXT_FIELDS = ("standardName", "documentNumber", "title", "revision", "date", "source")
FIXED = "fixed"
YES = {True, "true", "yes", "1"}
NO = {False, "false", "no", "0"}
STANDARD_SCHEMA_VERSION = "0.18"
NOT_A_NUMBER = {"N/A", "NA", "-", "NONE"}
# what the SDD's 2.2 needs of a standard that has a document (a number or a
# title): no source is allowed, as for a vendor's document
DOCUMENT_NEEDS = ("documentNumber", "title", "revision", "date")
DOCUMENT_LABELS = {
    "documentNumber": "document number",
    "title": "title",
    "revision": "revision",
    "date": "date",
}


# ---------------------------------------------------------------- reading


def standard_defs(packages) -> dict[str, dict]:
    """ProtocolStandard and every metadata def specializing it, by name.
    `packages`: the model's top-level packages."""
    found: dict[str, dict] = {}
    for pkg in packages:
        collect_metadata_defs(pkg, found)
    return {name: found[name] for name in found if is_standard(name, found)}


def collect_metadata_defs(pkg: dict, found: dict) -> None:
    for definition in pkg.get("metadataDefs", []):
        found[definition["name"]] = definition
    for inner in pkg.get("packages", []):
        collect_metadata_defs(inner, found)


def is_standard(name: str, defs: dict, seen: frozenset = frozenset()) -> bool:
    if name in BASES:
        return True
    definition = defs.get(name)
    if definition is None or name in seen:
        return False
    generals = definition.get("specializes", [])
    return any(is_standard(short(each), defs, seen | {name}) for each in generals)


def standard_values(name: str, defs: dict) -> dict:
    """A standard def's values, its generals' first (the nearest wins)."""
    definition = defs.get(name)
    if definition is None:
        return {}
    values: dict = {}
    for general in definition.get("specializes", []):
        values.update(standard_values(short(general), defs))
    values.update(definition.get("redefines") or {})
    return values


def interface_standard(port: dict, defs: dict) -> dict | None:
    """What the port's standard says: the def's values and the port's own
    (Fixed, or an old port's fields) together, plus "name" (the standard
    def's name; None for an old port's own fields). None when it has none.
    `defs`: standard_defs(...)."""
    for applied in port.get("metadata", []):
        name = short(applied["type"])
        if name in defs:
            values = standard_values(name, defs)
            values.update(applied.get("values") or {})
            values["name"] = None if name in BASES else name
            return values
    return None


def has_own_fields(port: dict) -> bool:
    """An old port: @ProtocolStandard carrying the standard's fields."""
    return bool(own_fields(port))


def document_gaps(values: dict) -> list[str]:
    """What 2.2 misses of a standard's document: a standard needs one (the
    user, 2026-12-19)."""
    return [name for name in DOCUMENT_NEEDS if not values.get(name)]


def standard_problems(values: dict) -> list[str]:
    """The Package window's ⚠ for a standard: its document's gaps."""
    missing = [DOCUMENT_LABELS[name] for name in document_gaps(values)]
    if not missing:
        return []
    return [f"no {', no '.join(missing)} yet (the SDD's 2.2 lists its document)"]


def model_standard_defs(model: Model) -> dict[str, dict]:
    return standard_defs(doc["package"] for doc in model.docs.values())


# ---------------------------------------------------------------- defining a standard


def define_interface_standard(
    model: Model, top: str, name: str, fields: dict
) -> Result:
    """Define standard `name` in the design's interfaces package, or give
    an existing one new values (every port that picks it follows)."""
    check_library(model)
    existing = model_standard_defs(model).get(name)
    if name in BASES:
        existing = None
    kept = (existing.get("redefines") or {}) if existing is not None else {}
    values = checked_text(fields, kept)
    if not values.get("standardName"):
        raise OpError("bad_request", "a standard needs its short name (standardName)")
    if existing is not None:
        refuse_library_standard(model, existing)
        existing["redefines"] = values
        return Result({owning_file(model, existing)}, data=named(model, existing))
    check_standard_name(model, name)
    file, pkg = interfaces_package(model, top)
    add_standard_def(model, file, pkg, name, values)
    return Result({file}, data=named(model, pkg["metadataDefs"][-1]))


def refuse_library_standard(model: Model, definition: dict) -> None:
    """A library standard (SpiSboa621, I2cUm10204) is picked, not changed:
    the library is copied into every design."""
    if is_library_file(owning_file(model, definition)):
        raise OpError(
            "library",
            f"{definition['name']} is a library standard: pick it, or define "
            "your own under another name",
        )


def named(model: Model, definition: dict) -> dict:
    """The op's answer: the standard's name, and its qualified name (the
    Package window selects it by that)."""
    return {
        "standard": definition["name"],
        "qualified": model.qualified_of(definition),
    }


def add_standard_def(
    model: Model, file: str, pkg: dict, name: str, values: dict
) -> None:
    ensure_metadata_import(model, pkg, PROTOCOL_STANDARD)
    definition = {
        "name": name,
        "specializes": [PROTOCOL_STANDARD],
        "redefines": values,
    }
    pkg.setdefault("metadataDefs", []).append(definition)
    raise_schema_version(model.docs[file])
    model.reindex()


def check_standard_name(model: Model, name: str) -> None:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError(
            "bad_name",
            f"'{name}' is not a name: a letter, then letters, digits and "
            "single underscores (JESD8C.01 becomes JESD8C_01)",
        )
    if name_taken(model, name) or metadata_package(model, name) is not None:
        raise OpError("taken", f"{name} is already defined")


def suggested_name(values: dict) -> str:
    """The document number as a name (M2): JESD8C.01 -> JESD8C_01; the
    short name when there is no document number (DShot600)."""
    text = values.get("documentNumber") or ""
    if text.strip().upper() in NOT_A_NUMBER or not text.strip():
        text = values.get("standardName") or ""
    name = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    if name and not name[0].isalpha():
        name = "S_" + name
    return name or "Standard"


def owning_file(model: Model, definition: dict) -> str:
    for file, doc in model.docs.items():
        if contains(doc["package"], definition):
            return file
    raise OpError("not_found", f"no file holds {definition['name']}")


def contains(pkg: dict, definition: dict) -> bool:
    if any(each is definition for each in pkg.get("metadataDefs", [])):
        return True
    return any(contains(inner, definition) for inner in pkg.get("packages", []))


def raise_schema_version(doc: dict) -> None:
    if version_of(doc["schemaVersion"]) < version_of(STANDARD_SCHEMA_VERSION):
        doc["schemaVersion"] = STANDARD_SCHEMA_VERSION


def version_of(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))


def delete_interface_standard(model: Model, name: str) -> Result:
    """Delete standard `name` (bare or qualified); refused while a port
    picks it."""
    short_name = short(name)
    definition = model_standard_defs(model).get(short_name)
    if definition is None or short_name in BASES | {UNKNOWN}:
        raise OpError("not_found", f"no interface standard {short_name}")
    refuse_library_standard(model, definition)
    users = ports_picking(model, short_name)
    if users:
        raise OpError(
            "in_use",
            f"{short_name} is picked by {', '.join(users)}: pick another there first",
        )
    file = owning_file(model, definition)
    remove_definition(model.docs[file]["package"], definition)
    model.reindex()
    return Result({file})


def remove_definition(pkg: dict, definition: dict) -> None:
    defs = pkg.get("metadataDefs", [])
    if any(each is definition for each in defs):
        pkg["metadataDefs"] = [each for each in defs if each is not definition]
        if not pkg["metadataDefs"]:
            pkg.pop("metadataDefs")
    for inner in pkg.get("packages", []):
        remove_definition(inner, definition)


def ports_picking(model: Model, name: str) -> list[str]:
    """ "Barometer.FPGA": each part def's port that picks standard `name`."""
    found = []
    for doc in model.docs.values():
        for pkg in packages_in(doc["package"]):
            for part_def in pkg.get("partDefs", []):
                found += picking_in(part_def, name)
    return found


def picking_in(part_def: dict, name: str) -> list[str]:
    return [
        f"{part_def['name']}.{port['name']}"
        for port in part_def.get("ports", [])
        if any(short(each["type"]) == name for each in port.get("metadata", []))
    ]


# ---------------------------------------------------------------- picking one


def set_interface_standard(
    model: Model, def_name: str, port_name: str, standard: str = "", fixed=None
) -> Result:
    """Part def `def_name`'s port `port_name` follows standard `standard`
    (by name; "" for none), fixed or not (None: not said). Neither takes
    it off."""
    file, pkg, _, port = _port(model, def_name, port_name)
    apply_standard(model, pkg, port, {"standard": standard, FIXED: fixed})
    return Result({file})


def apply_standard(model: Model, pkg: dict, port: dict, choice: dict) -> None:
    """Replace the port's standard with `choice` ({standard, fixed}; also
    used by set_port_properties, the port window's Save)."""
    check_library(model)
    defs = model_standard_defs(model)
    name = str(choice.get("standard") or "").strip()
    fixed = fixed_value(choice.get(FIXED))
    if name and (name not in defs or name in BASES):
        raise OpError("not_found", f"no interface standard {name}")
    remove_standard(port, defs)
    if not name and fixed is None:
        return
    type_name = name or PROTOCOL_STANDARD
    ensure_metadata_import(model, pkg, type_name)
    applied: dict = {"type": type_name}
    if fixed is not None:
        applied["values"] = {FIXED: fixed}
    port.setdefault("metadata", []).append(applied)


def remove_standard(port: dict, defs: dict) -> None:
    kept = [
        applied
        for applied in port.get("metadata", [])
        if short(applied["type"]) not in defs
    ]
    if kept:
        port["metadata"] = kept
    else:
        port.pop("metadata", None)


def checked_text(fields: dict, kept: dict | None = None) -> dict:
    """The text fields that are not empty, in the metadata def's order: the
    ones given, else the ones `kept` (an edit changes only the fields it
    names; "" clears one; the button LED trial, 2026-12-20)."""
    unknown = set(fields) - set(TEXT_FIELDS)
    if unknown:
        raise OpError(
            "bad_field",
            f"{', '.join(sorted(unknown))}: not a field of ProtocolStandard "
            f"({', '.join(TEXT_FIELDS)})",
        )
    merged = {**(kept or {}), **fields}
    values = {}
    for name in TEXT_FIELDS:
        text = str(merged.get(name) or "").strip()
        if text:
            values[name] = text
    check_date(values.get("date"))
    return values


DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def check_date(date: str | None) -> None:
    """YYYY-MM-DD, or YYYY-MM or YYYY when the document gives no more (the
    button LED trial, 2026-12-20: JESD8C.01 is dated September 2007)."""
    if date and not DATE_RE.match(date):
        raise OpError(
            "bad_value",
            f"date {date}: write YYYY-MM-DD (or YYYY-MM, YYYY when the "
            "document gives no day)",
        )


def fixed_value(value) -> bool | None:
    """true/false (also yes/no); None or empty when not said."""
    if value is None or value == "":
        return None
    key = value.lower() if isinstance(value, str) else value
    if key in YES:
        return True
    if key in NO:
        return False
    raise OpError("bad_value", f"fixed: {value!r} is not true or false")


def check_library(model: Model) -> None:
    if metadata_package(model, PROTOCOL_STANDARD) is None:
        raise OpError(
            "old_library",
            "no ProtocolStandard: the design's copy of the library is older "
            "(run `ha update-library` in the design's folder)",
        )


# ---------------------------------------------------------------- migrating old ports


def migrate_interface_standards(model: Model, top: str) -> Result:
    """Each port that carries the standard's fields itself gets a standard
    def instead (an existing one with the same values, or a new one named
    by its document number), keeping only its pick and Fixed."""
    check_library(model)
    changed: set[str] = set()
    made: list[str] = []
    for file, pkg, port in list(old_ports(model)):
        name = standard_for(model, top, own_fields(port), made, changed)
        fixed = applied_values(port).get(FIXED)
        apply_standard(model, pkg, port, {"standard": name, FIXED: fixed})
        changed.add(file)
    return Result(changed, data={"standards": made})


def old_ports(model: Model):
    """(file, package, port) for each port with its own standard fields."""
    for file, doc in model.docs.items():
        for pkg in packages_in(doc["package"]):
            for part_def in pkg.get("partDefs", []):
                for port in part_def.get("ports", []):
                    if has_own_fields(port):
                        yield file, pkg, port


def packages_in(pkg: dict) -> list[dict]:
    found = [pkg]
    for inner in pkg.get("packages", []):
        found += packages_in(inner)
    return found


def applied_values(port: dict) -> dict:
    for applied in port.get("metadata", []):
        if short(applied["type"]) in BASES:
            return dict(applied.get("values") or {})
    return {}


def own_fields(port: dict) -> dict:
    values = applied_values(port)
    return {name: values[name] for name in TEXT_FIELDS if values.get(name)}


def standard_for(model: Model, top: str, values: dict, made: list, changed: set) -> str:
    """An existing standard with exactly these values, else a new one."""
    for name, definition in model_standard_defs(model).items():
        if name not in BASES and definition.get("redefines") == values:
            return name
    name = free_name(model, suggested_name(values))
    file, pkg = interfaces_package(model, top)
    add_standard_def(model, file, pkg, name, values)
    made.append(name)
    changed.add(file)
    return name


def free_name(model: Model, name: str) -> str:
    candidate, number = name, 2
    while name_taken(model, candidate) or metadata_package(model, candidate):
        candidate = f"{name}_{number}"
        number += 1
    return candidate


INTERFACE_STANDARD_OPERATIONS = {
    "define_interface_standard": (
        lambda m, a: define_interface_standard(
            m,
            a["top"],
            a["name"],
            {key: a[key] for key in TEXT_FIELDS if key in a},
        ),
        ["top", "name"],
        list(TEXT_FIELDS),
    ),
    "set_interface_standard": (
        lambda m, a: set_interface_standard(
            m, a["def"], a["port"], a.get("standard", ""), a.get(FIXED)
        ),
        ["def", "port"],
        ["standard", FIXED],
    ),
    "delete_interface_standard": (
        lambda m, a: delete_interface_standard(m, a["name"]),
        ["name"],
        [],
    ),
    "migrate_interface_standards": (
        lambda m, a: migrate_interface_standards(m, a["top"]),
        ["top"],
        [],
    ),
}

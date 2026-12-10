"""User IP (the IP trial, 2026-12-04): existing IP that HA instantiates as it
is, never generates.

- make_user_ip: move a part def, drawn top down in a design, into a package
  of its own in a new model file (the IP's folder), and make it a UserIp.
  The action defs only it performs go with it (an action def is one block's
  behaviour). Every package with a part of that def imports the new package.
  A name the model does not have yet makes a new, empty UserIp there
  instead (the user, 2026-12-04: make the IP first, then add its ports in
  HA 2; each port's port def is imported as the port is added).

- create_ip: HA 2's IP mode (the user, 2026-12-04): a new IP in a folder of
  its own, `<folder>/<name>/sysml/<name>.json`, with a clock and a reset. Its kind
  says how HA treats its HDL: Rtl (new HDL: HA writes the skeleton, the
  names follow the model) or UserIp (the HDL exists: a wrapper joins it to
  the model's ports, as a vendor IP's does; the user, 2026-12-09).
  Either way it is IP because of where it lives. Every later edit saves in
  that file, as any part def's does.

- copy_ip: another version of an IP, in a folder of its own (the user,
  2026-12-04: "copy within the IP library"). Its part def, ports, perform
  actions, flows, estimates and metadata are copied; its own action defs
  (in its package, performed by it) are copied under new names, as names
  are global; anything else its package defines (port defs, ...) is shared:
  the copy imports the original's package.

The IP's other files (its FuseSoC core, the wrapper, the IP's own HDL in
vendor/) are not model files: `ha new-ip` and `ha scaffold-ip` write them
around this.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path, PurePosixPath

from hdl_architect.core.files import model_file_in
from hdl_architect.core.ops import KINDS, Model, OpError, Result, short

USER_IP_KIND = "UserIp"
NEW_HDL_KIND = "Rtl"
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
CLOCK_AND_RESET = [
    {"name": "clk", "type": "ClockIn"},
    {"name": "rst", "type": "ResetIn", "redefines": {"clock_port": "clk"}},
]
KIND_PACKAGE = "PartKinds"
CONTAINER_KINDS = {
    "SystemPart",
    "FpgaPart",
    "Fpga",
    "Subsystem",
    "ComponentSubsystem",
    "Container",
}


def make_user_ip(model: Model, def_name: str, file_id: str, package: str) -> Result:
    """Move part def `def_name` into a new file `file_id` with package `package`
    (or make it there, empty, if the model has no such part def)."""
    if def_name not in model.part_defs:
        return new_user_ip(model, def_name, file_id, package)
    source_file, source_package, definition = model.part_def(def_name)
    check_can_move(model, definition, file_id, package)
    source_doc = model.docs[source_file]
    moved_actions = take_own_action_defs(model, definition, source_package)
    take_part_def(source_package, definition)
    make_kind_user_ip(definition)
    imports = source_doc["package"].get("imports", [])
    new_package = new_ip_package(package, definition, moved_actions, imports)
    model.docs[file_id] = {
        "schemaVersion": source_doc["schemaVersion"],
        "package": new_package,
    }
    model.reindex()
    still_needed = names_from_file(model, source_file, definition, moved_actions)
    if still_needed:
        add_import(new_package, f"{source_doc['package']['name']}::*")
    changed = {source_file, file_id} | import_where_used(model, definition)
    return Result(changed, notes_for(definition, moved_actions, still_needed))


def new_user_ip(model: Model, def_name: str, file_id: str, package: str) -> Result:
    """A new, empty UserIp in its own package; HA 2 adds its ports."""
    check_can_place(model, file_id, package)
    if KIND_PACKAGE not in model.package_name.values():
        raise OpError("not_found", "the model has no PartKinds package")
    definition = {"name": def_name, "specializes": [USER_IP_KIND]}
    new_package = new_ip_package(package, definition, [], [])
    add_import(new_package, f"{KIND_PACKAGE}::*")
    schema = next(iter(model.docs.values()))["schemaVersion"]
    model.docs[file_id] = {"schemaVersion": schema, "package": new_package}
    model.reindex()
    note = (
        f"{def_name} is a new, empty UserIp. In HA 2: Add an instance of a "
        "library part…, then give it its ports."
    )
    return Result({file_id}, [note])


def create_ip(model: Model, name: str, folder: str, has_hdl: bool) -> Result:
    """A new IP, `name`, in `<folder>/<name in snake case>/`."""
    check_ip_name(model, name)
    stem = folder_name(name)
    file_id = model_file_in(PurePosixPath(folder) / stem, stem)
    package = package_for(name)
    check_can_place(model, file_id, package)
    kind = USER_IP_KIND if has_hdl else NEW_HDL_KIND
    definition = {
        "name": name,
        "specializes": [kind],
        "ports": [dict(port) for port in CLOCK_AND_RESET],
    }
    new_package = new_ip_package(package, definition, [], [])
    add_import(new_package, f"{KIND_PACKAGE}::*")
    schema = next(iter(model.docs.values()))["schemaVersion"]
    model.docs[file_id] = {"schemaVersion": schema, "package": new_package}
    model.reindex()
    for port in CLOCK_AND_RESET:
        model.ensure_import(new_package, port["type"])
    return Result({file_id}, [], {"file": file_id, "def": name})


def copy_ip(
    model: Model, source: str, target: dict, renames: dict | None = None
) -> Result:
    """Copy IP `source` as `target` = {name, folder}. Its own action defs
    come inside the copy (owned by it, schema 0.13), so they keep their
    names: each IP's are its own. `renames` (optional) still renames some."""
    renames = renames or {}
    source_file, source_package, definition = model.part_def(source)
    check_ip_name(model, target["name"])
    own = own_action_defs(model, definition, source_package)
    check_renames(definition, own, renames)
    stem = folder_name(target["name"])
    file_id = model_file_in(PurePosixPath(target["folder"]) / stem, stem)
    package = package_for(target["name"])
    check_can_place(model, file_id, package)
    copied = copied_definition(definition, target["name"], renames)
    moved = [renamed_action(action, renames) for action in own]
    if moved:  # the package's ones it performs: now owned by the copy
        copied["actionDefs"] = copied.get("actionDefs", []) + moved
    imports = source_package.get("imports", [])
    new_package = new_ip_package(package, copied, [], imports)
    if shares_definitions(source_package, definition, own):
        add_import(new_package, f"{source_package['name']}::*")
    schema = model.docs[source_file]["schemaVersion"]
    model.docs[file_id] = {"schemaVersion": schema, "package": new_package}
    model.reindex()
    return Result({file_id}, [], {"file": file_id, "def": target["name"]})


def own_action_defs(model: Model, definition: dict, package: dict) -> list[dict]:
    """The action defs in `package` that `definition` performs."""
    performed = {short(p["type"]) for p in definition.get("performs", [])}
    return [a for a in package.get("actionDefs", []) if a["name"] in performed]


def check_renames(definition: dict, own: list[dict], renames: dict) -> None:
    """Only the copy's action defs may be renamed, each to a legal name; the
    names must stay unique inside the copy (they need not be anywhere else)."""
    names = [a["name"] for a in definition.get("actionDefs", []) + own]
    unknown = sorted(set(renames) - set(names))
    if unknown:
        raise OpError("not_found", f"the IP has no action def {', '.join(unknown)}")
    for name in renames.values():
        check_legal_name(name)
    final = [renames.get(name, name) for name in names]
    if len(set(final)) != len(final):
        raise OpError("exists", "two action defs would have the same name")


def check_legal_name(name: str) -> None:
    if not NAME_RE.match(name or ""):
        raise OpError(
            "bad_name", f"{name!r}: a name is a letter, then letters, digits or _"
        )


def copied_definition(definition: dict, name: str, renames: dict) -> dict:
    copied = copy.deepcopy(definition)
    copied["name"] = name
    for perform in copied.get("performs", []):
        perform["type"] = renames.get(short(perform["type"]), perform["type"])
    copied_owned = copied.get("actionDefs", [])
    copied["actionDefs"] = [renamed_action(a, renames) for a in copied_owned]
    if not copied["actionDefs"]:
        del copied["actionDefs"]
    return copied


def renamed_action(action: dict, renames: dict) -> dict:
    """A copy of an action def, renamed if asked; its steps follow renames."""
    copied = copy.deepcopy(action)
    copied["name"] = renames.get(action["name"], action["name"])
    for step in copied.get("actions", []):
        if step.get("type"):
            step["type"] = renames.get(step["type"], step["type"])
    return copied


def shares_definitions(package: dict, definition: dict, own: list[dict]) -> bool:
    """Does the original's package define more than its IP and own action defs?"""
    others = [d for d in package.get("partDefs", []) if d is not definition]
    extra_actions = [a for a in package.get("actionDefs", []) if a not in own]
    kinds = ("portDefs", "itemDefs", "attributeDefs", "packages")
    return bool(others or extra_actions or any(package.get(k) for k in kinds))


def check_ip_name(model: Model, name: str) -> None:
    """A legal name. It need not be new: the IP gets a package of its own
    (decision 17), and check_can_place refuses a package that is taken."""
    check_legal_name(name)


def folder_name(name: str) -> str:
    """The IP's folder and entity name: AxiXbar -> axi_xbar, SPI_MASTER -> spi_master
    (as the VHDL generator names entities)."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def package_for(name: str) -> str:
    """SPI_MASTER -> SpiMasterIp, AxiXbar -> AxiXbarIp (packages and
    definitions share one namespace)."""
    words = [word for word in re.split(r"[_\W]+", name) if word]
    return "".join(capitalized(word) for word in words) + "Ip"


def capitalized(word: str) -> str:
    """SPI -> Spi (a word in capitals); Xbar, xBar -> Xbar, XBar (mixed: kept)."""
    rest = word[1:].lower() if word.isupper() else word[1:]
    return word[:1].upper() + rest


def check_can_place(model: Model, file_id: str, package: str) -> None:
    if file_id in model.docs or Path(file_id).exists():
        raise OpError("exists", f"{file_id} exists already")
    if package_exists(model, package):
        raise OpError("exists", f"a package named {package} exists already")


def check_can_move(model: Model, definition: dict, file_id: str, package: str) -> None:
    kind = current_kind(definition)
    if kind in CONTAINER_KINDS:
        raise OpError(
            "bad_kind", f"{definition['name']} is a {kind}: only a leaf can be IP"
        )
    check_can_place(model, file_id, package)


def current_kind(definition: dict) -> str | None:
    kinds = [short(name) for name in definition.get("specializes", [])]
    return next((name for name in kinds if name in KINDS), None)


def package_exists(model: Model, package: str) -> bool:
    return any(doc["package"]["name"] == package for doc in model.docs.values())


def take_part_def(package: dict, definition: dict) -> None:
    package["partDefs"] = [d for d in package["partDefs"] if d is not definition]
    if not package["partDefs"]:
        package.pop("partDefs")


def make_kind_user_ip(definition: dict) -> None:
    others = [n for n in definition.get("specializes", []) if short(n) not in KINDS]
    definition["specializes"] = [USER_IP_KIND, *others]


# ---------------------------------------------------------------- its action defs


def take_own_action_defs(model: Model, definition: dict, package: dict) -> list[dict]:
    """The action defs `definition` performs that no other part def performs
    and that live in the same package: removed from it, returned."""
    performed = {short(p["type"]) for p in definition.get("performs", [])}
    own = [
        action
        for action in package.get("actionDefs", [])
        if action["name"] in performed
        and not performed_elsewhere(model, action, definition)
    ]
    if own:
        kept = [a for a in package["actionDefs"] if a not in own]
        package["actionDefs"] = kept
        if not kept:
            package.pop("actionDefs")
    return own


def performed_elsewhere(model: Model, action: dict, definition: dict) -> bool:
    for _, _, other in model.part_defs.values():
        if other is definition:
            continue
        performs = other.get("performs", [])
        if any(model.means(p["type"], action, other) for p in performs):
            return True
    return False


# ---------------------------------------------------------------- the new package


def new_ip_package(
    name: str, definition: dict, actions: list[dict], imports: list[dict]
) -> dict:
    package = {
        "name": name,
        "doc": package_doc(definition),
        "imports": [dict(i) for i in imports],
        "partDefs": [definition],
    }
    if actions:
        package["actionDefs"] = actions
    return package


def package_doc(definition: dict) -> str:
    """What the package is, by its IP's kind (UserIp: existing HDL; else new)."""
    if USER_IP_KIND in definition.get("specializes", []):
        return (
            f"{definition['name']}: existing IP (UserIp), behind a wrapper. Its "
            "HDL is in vendor/; the wrapper's architecture joins it to the ports."
        )
    return (
        f"{definition['name']}: IP whose HDL HA starts (an entity skeleton, "
        "the names the model's); its HDL is the designer's from then on."
    )


def add_import(package: dict, name: str) -> None:
    names = {i["name"] for i in package.get("imports", [])}
    if name not in names:
        package.setdefault("imports", []).append({"name": name})


def names_from_file(
    model: Model, file_id: str, definition: dict, actions: list[dict]
) -> list[str]:
    """Definitions the moved elements still use from the design's file."""
    used = referenced_names(definition) | set().union(
        *(referenced_names(a) for a in actions)
    )
    defined_there = definitions_in_file(model, file_id)
    return sorted(used & defined_there)


def referenced_names(element) -> set[str]:
    """Every name an element refers to by type or specialization."""
    found: set[str] = set()
    collect_references(element, found)
    return found


def collect_references(element, found: set[str]) -> None:
    if isinstance(element, list):
        for item in element:
            collect_references(item, found)
        return
    if not isinstance(element, dict):
        return
    for key, value in element.items():
        if key == "type" and isinstance(value, str):
            found.add(short(value))
        elif key == "specializes":
            found.update(short(name) for name in value)
        else:
            collect_references(value, found)


def definitions_in_file(model: Model, file_id: str) -> set[str]:
    indexes = (
        model.part_defs,
        model.port_defs,
        model.attribute_defs,
        model.action_defs,
        model.item_defs,
    )
    return {
        name
        for index in indexes
        for name, (where, _, _) in index.items()
        if where == file_id
    }


def import_where_used(model: Model, definition: dict) -> set[str]:
    """Every package with a part of `definition` imports its new package."""
    changed = set()
    qualified = model.qualified_of(definition)
    for file_id, package, owner in list(model.part_defs.values()):
        parts = owner.get("parts", [])
        if any(model.means(p["type"], definition, owner) for p in parts):
            model.ensure_part_import(
                model.file_package.get(id(package), package), qualified
            )
            changed.add(file_id)
    return changed


def notes_for(definition: dict, actions: list[dict], still_needed: list[str]) -> list:
    notes = [f"{definition['name']} is now a UserIp in its own package."]
    if actions:
        moved = ", ".join(a["name"] for a in actions)
        notes.append(f"Its action defs went with it: {moved}.")
    if still_needed:
        notes.append(
            "It still uses definitions from the design's file, so the IP "
            f"imports the design's package: {', '.join(still_needed)}. A "
            "shared IP needs them in a shared library instead."
        )
    return notes


IP_OPERATIONS = {
    "copy_ip": (
        lambda m, a: copy_ip(
            m, a["def"], {"name": a["name"], "folder": a["folder"]}, a.get("renames")
        ),
        ["def", "name", "folder"],
        ["renames"],
    ),
    "create_ip": (
        lambda m, a: create_ip(m, a["name"], a["folder"], bool(a.get("hasHdl"))),
        ["name", "folder"],
        ["hasHdl"],
    ),
    "make_user_ip": (
        lambda m, a: make_user_ip(m, a["def"], a["file"], a["package"]),
        ["def", "file", "package"],
        [],
    ),
}

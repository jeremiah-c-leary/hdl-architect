"""
hdl_architect.core.def_refs - every reference to a definition, and the two
operations that change what references must say: rename_def and move_def;
and delete_part_def, for a part def nothing uses.

A reference is a name written in the model that means a definition: a
specialization (`:>`), a port def's `conjugateOf`, the type of a usage
(part, port, attribute, item, parameter, perform, action step, metadata),
or an import that names one definition. What a reference means depends on
where it is written (core/names.py: a part def sees its own action defs
first).

Renaming or moving changes what some references would mean. Both work the
same way (the user, 2026-12-05):

    1. read what every reference means, before;
    2. rename, or move;
    3. rewrite only the references that no longer mean what they meant, as
       short as they can be where they are written (an import: in full).

So a rename never touches a reference to another definition of the same
name (two IPs may each own a `ForwardRead`), and a name that becomes
ambiguous elsewhere is qualified there. A move also adds the imports the
new place needs, both ways.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from hdl_architect.core.names import Ambiguous, Entry, owner_of
from hdl_architect.core.ops import NAME_RE, Model, OpError, Result

# a usage list -> the kind of definition its usages' types are
USAGE_KINDS = {
    "parts": "partDefs",
    "ports": "portDefs",
    "attributes": "attributeDefs",
    "items": "itemDefs",
    "parameters": "itemDefs",
    "performs": "actionDefs",
    "actions": "actionDefs",
    "metadata": "metadataDefs",
}

DEFINITION_KINDS = (
    "attributeDefs",
    "itemDefs",
    "metadataDefs",
    "portDefs",
    "partDefs",
    "actionDefs",
)

# kinds that move between packages (a part def stays with its HDL and layout)
MOVABLE_KINDS = ("attributeDefs", "itemDefs", "portDefs", "actionDefs")


@dataclass
class Site:
    """One reference: `holder[key]` is its text."""

    holder: object  # a dict (a usage, a definition, an import) or a list
    key: object  # a dict key, or a list index
    kinds: tuple | None  # the kinds it may mean (None: an import, any)
    context: dict | None  # the definition it is written in (None: a package)
    inside: dict | None  # the definition whose own reference it is
    fid: str  # the file it is in
    root: dict  # its file's package (where imports go)

    @property
    def text(self) -> str:
        return self.holder[self.key]

    @text.setter
    def text(self, value: str) -> None:
        self.holder[self.key] = value

    @property
    def is_import(self) -> bool:
        return self.kinds is None


# ---------------------------------------------------------------- every reference


def reference_sites(model: Model) -> list[Site]:
    """Every reference in every model file."""
    sites = []
    for fid, doc in model.docs.items():
        root = doc.get("package")
        if isinstance(root, dict):
            sites += package_sites(fid, root, root)
    return sites


def package_sites(fid: str, package: dict, root: dict) -> list[Site]:
    sites = [
        Site(each, "name", None, None, None, fid, root)
        for each in package.get("imports", [])
        if not each["name"].endswith("::*")
    ]
    for kind in DEFINITION_KINDS:
        for definition in package.get(kind, []):
            sites += definition_sites(fid, definition, kind, root)
    for nested in package.get("packages", []):
        sites += package_sites(fid, nested, root)
    return sites


def definition_sites(fid: str, definition: dict, kind: str, root: dict) -> list[Site]:
    """A definition's own references, then those of the action defs it owns."""

    def site(holder, key, kinds):
        return Site(holder, key, kinds, definition, definition, fid, root)

    generals = definition.get("specializes", [])
    sites = [site(generals, index, (kind,)) for index in range(len(generals))]
    if "conjugateOf" in definition:
        sites.append(site(definition, "conjugateOf", ("portDefs",)))
    sites += [
        site(usage, "type", (usage_kind,))
        for usage, usage_kind in typed_usages(definition)
    ]
    sites += [site(step, "accept", ("itemDefs",)) for step in accepts(definition)]
    for owned in definition.get("actionDefs", []) if kind == "partDefs" else []:
        sites += definition_sites(fid, owned, "actionDefs", root)
    return sites


def accepts(definition: dict) -> list[dict]:
    """An action def's accept steps (0.16): each names an item def."""
    from hdl_architect.core.action_body import every_step

    return [
        step for step in every_step(definition.get("steps", [])) if "accept" in step
    ]


def typed_usages(holder: dict) -> list[tuple[dict, str]]:
    """(usage, the kind its type is) for every usage in it, nested too (a
    port's items, an action step's parameters)."""
    found = []
    for list_name, kind in USAGE_KINDS.items():
        for usage in holder.get(list_name, []):
            if "type" in usage:
                found.append((usage, kind))
            found += typed_usages(usage)
    return found


def meaning_of(model: Model, site: Site) -> Entry | None:
    """The definition a reference means where it is written; None if it
    means none in the model (the SysML library's `Integer`) or is
    ambiguous."""
    try:
        return model.names.find(
            site.text, kinds=site.kinds, owner=model.scope_of(site.context)
        )
    except Ambiguous:
        return None


def meanings(model: Model) -> list[tuple[Site, dict]]:
    """(reference, the definition it means) for every reference that means one."""
    found = []
    for site in reference_sites(model):
        entry = meaning_of(model, site)
        if entry is not None:
            found.append((site, entry.definition))
    return found


def rewrite_changed(model: Model, before: list[tuple[Site, dict]]) -> set[str]:
    """After a rename or a move (and a reindex): rewrite each reference that
    no longer means what it meant. Returns the files changed."""
    changed = set()
    for site, definition in before:
        if model.means(site.text, definition, site.context):
            continue
        if site.is_import:
            site.text = model.qualified_of(definition)
        else:
            site.text = model.reference(definition, site.context)
        changed.add(site.fid)
    return changed


# ---------------------------------------------------------------- finding


def entry_named(model: Model, name: str) -> Entry:
    """The definition a name (bare or qualified) means; refused if none or ambiguous."""
    try:
        entry = model.names.find(name, lenient=True)
    except Ambiguous as error:
        raise OpError("ambiguous", str(error)) from error
    if entry is None:
        raise OpError("not_found", f"no definition {name}")
    return entry


def is_library_file(fid: str) -> bool:
    return "library" in PurePath(fid).parts


def check_name(name) -> None:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise OpError("bad_name", f'"{name}" is not a legal name.')


def check_free(model: Model, namespace: str, name: str) -> None:
    """No definition is called `name` in this package (or part def) yet."""
    if f"{namespace}::{name}" in model.names.by_qualified:
        raise OpError("exists", f"{namespace} already has a {name}.")


# ---------------------------------------------------------------- rename


def rename_def(model: Model, old: str, new: str) -> Result:
    """Rename a definition (of any kind; `old` bare or qualified) and every
    reference that means it, and only those. The new name must be free in
    its own package (or, for an owned action def, its part def)."""
    entry = entry_named(model, old)
    if new == entry.name:
        return Result([])
    check_name(new)
    check_free(model, owner_of(entry.qualified), new)
    before = meanings(model)
    entry.definition["name"] = new
    model.reindex()
    changed = rewrite_changed(model, before) | {entry.file}
    check_bare_names_kept(before, new)
    return Result(changed, data={"qualified": model.qualified_of(entry.definition)})


def check_bare_names_kept(before: list[tuple[Site, dict]], new: str) -> None:
    """A port def's conjugateOf is a bare name (the schema's Name), so it
    cannot be qualified when the new name makes it ambiguous: refuse rather
    than write a model that no longer loads (the bid trial, 2026-12-13: a
    part def renamed I2cController, the library's I2cTarget's other role).
    Nothing is written when an operation is refused."""
    for site, definition in before:
        if site.key == "conjugateOf" and "::" in site.text:
            raise OpError(
                "exists",
                f"{new} is the name of the port def {definition['name']}, "
                f"which {site.holder['name']} names as its conjugateOf, and "
                "that name cannot be qualified: pick another name",
            )


# ---------------------------------------------------------------- move


def move_def(model: Model, name: str, to: str) -> Result:
    """Move a definition to package `to` (its qualified name). A port def
    moves with its other role. References that mean it follow, and the
    imports the new place needs are added, both ways. Not for the library's,
    a part def (it stays with its HDL and its layout), or an action def a
    part def owns."""
    entry = entry_named(model, name)
    check_movable(entry)
    target_fid, target = package_named(model, to)
    if model.package_name[id(target)] == owner_of(entry.qualified):
        raise OpError("same", f"{entry.name} is already in {to}")
    moving = [entry, *other_roles(model, entry)]
    for each in moving:
        check_free(model, to, each.name)
    before = meanings(model)
    changed = {target_fid}
    for each in moving:
        changed.add(take_out(model, each))
        target.setdefault(each.kind, []).append(each.definition)
    moved = [each.definition for each in moving]
    now_in(before, moved, target_fid, model.docs[target_fid]["package"])
    model.reindex()
    changed |= rewrite_changed(model, before)
    changed |= add_imports(model, before, moved)
    return Result(changed, data={"qualified": model.qualified_of(entry.definition)})


def now_in(before: list[tuple[Site, dict]], moved: list, fid: str, root: dict) -> None:
    """The moved definitions' own references are now written in the target's file."""
    moved_ids = {id(each) for each in moved}
    for site, _ in before:
        if id(site.inside) in moved_ids:
            site.fid, site.root = fid, root


def check_movable(entry: Entry) -> None:
    if is_library_file(entry.file):
        raise OpError("library", f"{entry.name} is the library's: it is not moved")
    if entry.owner is not None:
        raise OpError("owned", f"{entry.name} belongs to {entry.owner}: move that")
    if entry.kind not in MOVABLE_KINDS:
        raise OpError(
            "not_movable", f"{entry.name} is a part def: it stays with its files"
        )


def package_named(model: Model, qualified: str) -> tuple[str, dict]:
    """(file, package) of a package by its qualified name; not the library's."""
    for fid, package in all_packages(model):
        if model.package_name.get(id(package)) == qualified:
            if is_library_file(fid):
                raise OpError("library", f"{qualified} is the library's")
            return fid, package
    raise OpError("not_found", f"no package {qualified}")


def all_packages(model: Model) -> list[tuple[str, dict]]:
    """(file, package) for every package, nested ones too."""
    found = []

    def walk(fid, package):
        found.append((fid, package))
        for nested in package.get("packages", []):
            walk(fid, nested)

    for fid, doc in model.docs.items():
        if isinstance(doc.get("package"), dict):
            walk(fid, doc["package"])
    return found


def other_roles(model: Model, entry: Entry) -> list[Entry]:
    """A port def's other role (its conjugateOf, or the one conjugate of it)."""
    if entry.kind != "portDefs":
        return []
    found = []
    for other in model.names.entries():
        if (
            other.kind == "portDefs"
            and other is not entry
            and roles_pair(model, entry, other)
        ):
            found.append(other)
    return found


def roles_pair(model: Model, one: Entry, other: Entry) -> bool:
    mirror_of = one.definition.get("conjugateOf")
    if mirror_of and model.means(mirror_of, other.definition, one.definition):
        return True
    reverse = other.definition.get("conjugateOf")
    return bool(reverse) and model.means(reverse, one.definition, other.definition)


def take_out(model: Model, entry: Entry) -> str:
    """Remove a definition from its package; returns its file."""
    index = getattr(model, KIND_INDEX[entry.kind])
    fid, package, definition = index.places[entry.qualified]
    package[entry.kind].remove(definition)
    if not package[entry.kind]:
        del package[entry.kind]
    return fid


KIND_INDEX = {
    "partDefs": "part_defs",
    "portDefs": "port_defs",
    "attributeDefs": "attribute_defs",
    "actionDefs": "action_defs",
    "itemDefs": "item_defs",
}


def add_imports(model: Model, before: list[tuple[Site, dict]], moved: list) -> set[str]:
    """Each reference to a moved definition, and each a moved one makes,
    must be visible where it is written: import the package it means
    (`Pkg::*`) into the file's package, unless it is that file's."""
    moved_ids = {id(each) for each in moved}
    changed = set()
    for site, definition in before:
        touched = id(definition) in moved_ids or id(site.inside) in moved_ids
        if touched and not site.is_import and import_into(model, site, definition):
            changed.add(site.fid)
    return changed


def import_into(model: Model, site: Site, definition: dict) -> bool:
    """Import the package of `definition` into the site's file package;
    True if added."""
    qualified = model.qualified_of(definition)
    entry = model.names.by_qualified[qualified]
    home = owner_of(entry.owner) if entry.owner else owner_of(qualified)
    if model.docs[entry.file]["package"] is site.root:
        return False
    names = {each["name"] for each in site.root.get("imports", [])}
    if f"{home}::*" in names or f"{home}::{entry.name}" in names:
        return False
    site.root.setdefault("imports", []).append({"name": f"{home}::*"})
    return True


# ---------------------------------------------------------------- delete


def delete_part_def(model: Model, name: str) -> Result:
    """Delete a part def nothing uses (the user, 2026-12-06: [Delete] in the
    Package window). The action defs it owns and its performs go with it;
    HDL files on disk are never touched. Not for the library's, nor the
    FPGA (the part def that specializes FpgaPart)."""
    entry = entry_named(model, name)
    if entry.kind != "partDefs":
        raise OpError("not_part_def", f"{entry.name} is not a part def")
    check_deletable(model, entry)
    fid = take_out(model, entry)
    model.reindex()
    return Result({fid})


def check_deletable(model: Model, entry: Entry) -> None:
    if is_library_file(entry.file):
        raise OpError("library", f"{entry.name} is in the library")
    if is_fpga(entry.definition):
        raise OpError("top", f"{entry.name} is the FPGA")
    users = users_of(model, entry.definition)
    if users:
        where = users[0].context.get("name", "?") if users[0].context else "?"
        raise OpError("in_use", f"{entry.name} is used ({len(users)}, e.g. in {where})")


def is_fpga(definition: dict) -> bool:
    """The FPGA: the part def that specializes FpgaPart."""
    return any(
        general.split("::")[-1] == "FpgaPart"
        for general in definition.get("specializes", [])
    )


def users_of(model: Model, definition: dict) -> list[Site]:
    """The references that use a definition: not its own, nor its other
    role's link to it."""
    return [
        site
        for site, meant in meanings(model)
        if meant is definition
        and site.inside is not definition
        and site.key != "conjugateOf"
    ]


DEFINITION_OPERATIONS = {
    "move_def": (lambda m, a: move_def(m, a["name"], a["to"]), ["name", "to"], []),
    "delete_part_def": (lambda m, a: delete_part_def(m, a["name"]), ["name"], []),
}

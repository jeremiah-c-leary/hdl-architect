"""
hdl_architect.core.model - the model reader: SysML-shaped JSON -> elaborated IR.

The model is a set of SysML-shaped JSON files (one JSON object per SysML
element), validated against core/schema/sysml-json.schema.json. This module
is the only code that reads model files. Generators call `load_ir()` and
work only with the dataclasses below (the IR: Instance, Port, Signal).

Model files are found on a search path (like a VHDL library path): every
.json file with a "schemaVersion" under each directory is loaded. File paths
in @HdlSource are relative to the file that declares them.

CLI:  ha ir --path DIR [--path DIR ...] --top FpgaOne [--out ir.json]
"""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from hdl_architect.core.names import Ambiguous, Clash, Entry, NameIndex, last_part

RESOURCE_ATTRS = {"lut", "ff", "dsp", "bram", "uram"}  # FpgaOne's older, flat form
# SysML's scalar value types: an attribute of one of these on a part def is a
# VHDL generic. Others (a device, a resource estimate) are model data only.
SCALAR_TYPES = {"Integer", "Natural", "Positive", "Real", "Boolean", "String"}
# A LogicVector attribute (no direction) on a part def is a vector generic:
# std_logic_vector(width - 1 downto 0), its value a number (a window's base
# address, which a VHDL natural cannot hold above 0x7FFFFFFF).
VECTOR_TYPE = "LogicVector"


@dataclass
class Signal:
    name: str  # signal name within the port, e.g. "awaddr"
    direction: str  # "in" / "out" / "inout", from this part's side
    width: int | None  # None = single bit (Logic)


@dataclass
class Port:
    name: str
    type: str
    conjugated: bool
    signals: list[Signal] = field(default_factory=list)
    params: dict[str, object] = field(default_factory=dict)  # e.g. frequency_hz
    doc: str = ""  # the port's `doc` in the model
    declared: str = (
        ""  # the interface as written: "AxiLite", "~AxiLite", "Axi4StreamReceiver"
    )
    title: str = (
        ""  # the readable SysML name when the port has a shortName ("Processing CSR")
    )
    exclude_from_hdl: bool = False  # @ExcludeFromHdl: drawn, not in the HDL
    # @SynchronousTo { clock = "clk" }: the part's clock port it is timed by
    synchronous_to: str = ""

    def hdl_names(self) -> list[tuple[str, Signal]]:
        """(HDL port name, signal): 'clk' for one-signal ports, else 'csr_awaddr'."""
        if len(self.signals) == 1:
            return [(self.name, self.signals[0])]
        return [(f"{self.name}_{s.name}", s) for s in self.signals]


@dataclass
class Instance:
    name: str  # instance name, e.g. "tx_core"
    definition: str  # definition name, e.g. "UartTx"
    kind: str | None  # Rtl, VendorIp, ..., Subsystem, ComponentSubsystem, Fpga
    metadata: dict[str, dict]  # {"HdlSource": {...}, "Provenance": {...}, ...}
    generics: dict[str, object]  # values for this instance (overrides applied)
    generic_defaults: dict[str, object]  # defaults declared on the definition
    generic_types: dict[
        str, str
    ]  # generic name -> SysML type name (Integer, Real, ...)
    ports: list[Port]
    connections: list[tuple[str, str]]
    bindings: list[tuple[str, str]]
    count: int = 1  # multiplicity, e.g. part mon : X[4]
    children: list["Instance"] = field(default_factory=list)
    path: str = ""  # hierarchical path, e.g. "fpga_one/serial/tx_core"
    source_file: Path | None = None  # .sysml file that defines this definition
    # the definition's qualified name (0.13: names are scoped by package), e.g.
    # "user_lib::Uart"; `definition` stays the bare name (the HDL entity's)
    qualified: str = ""
    # every part def it specializes, directly or not, by bare name: a HardMacro
    # is also a VendorIp (`part def HardMacro :> VendorIp`, the user, 2026-12-06)
    generals: set[str] = field(default_factory=set)
    # a vector generic's width in bits (its LogicVector `width`), by name
    generic_widths: dict[str, int] = field(default_factory=dict)

    def is_a(self, kind: str) -> bool:
        """Its kind is `kind`, or specializes it (directly or not)."""
        return self.kind == kind or kind in self.generals

    @property
    def identity(self) -> str:
        """What tells two definitions apart: the qualified name (two
        packages may each have a `uart`), else the bare one."""
        return self.qualified or self.definition

    def walk(self) -> Iterator["Instance"]:
        """Pre-order: parent before children."""
        yield self
        for c in self.children:
            yield from c.walk()

    def walk_post(self) -> Iterator["Instance"]:
        """Post-order: children before parent (compile order)."""
        for c in self.children:
            yield from c.walk_post()
        yield self


class ModelError(Exception):
    pass


def _resolve_sources(meta: dict, source_file: Path | None) -> None:
    """Make @HdlSource files absolute, relative to the declaring .sysml file."""
    src = meta.get("HdlSource")
    if not src or source_file is None:
        return
    files = src.get("files") or []
    if isinstance(files, str):
        files = [files]
    src["files_declared"] = list(files)
    src["files"] = [str((source_file.parent / f).resolve()) for f in files]


_FLIP = {"in": "out", "out": "in", "inout": "inout"}
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.floordiv,
    ast.FloorDiv: operator.floordiv,
}


def literal_name(value) -> str:
    """An enum value as its literal's name, in lowercase: "low" for
    `ActiveLevel::low` (0.15), and for a string written before enum defs
    ("Low"). "" when there is no value."""
    return str(value or "").split("::")[-1].strip().lower()


def _eval_width(expr: str, names: dict[str, object]) -> int:
    """Evaluate a width expression such as 'data_width / 8' against port parameters."""

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in names or not isinstance(names[node.id], int):
                raise ModelError(f"width refers to unknown or non-integer '{node.id}'")
            return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        raise ModelError(f"unsupported width expression '{expr}'")

    return ev(ast.parse(expr.strip(), mode="eval"))


class MissingSize(ModelError):
    """A vector port whose size setting has no value (e.g. BitsIn's bits)."""


def _port_width(expr: str, params: dict, where: str) -> int:
    """A signal's width on one port; a missing value names the port and the
    setting (trial 6, 2026-12-13: the error named only the setting)."""
    missing = missing_sizes(expr, params)
    if missing:
        names = ", ".join(missing)
        example = ", ".join(f'"{name}": N' for name in missing)
        raise MissingSize(
            f"{where}: {names} has no value, and it sizes the port's signals: "
            f"give it one (ha op set_port_properties ... settings='{{{example}}}')"
        )
    return _eval_width(expr, params)


def missing_sizes(expr: str, params: dict) -> list[str]:
    """The settings a width expression names that have no integer value."""
    tree = ast.parse(expr.strip(), mode="eval")
    names = [node.id for node in ast.walk(tree) if isinstance(node, ast.Name)]
    return [name for name in names if not isinstance(params.get(name), int)]


# ----------------------------------------------------------------------
# JSON front end: SysML-shaped JSON (schema/sysml-json.schema.json)
# One JSON object is one SysML element, so no parser and no workarounds:
# the model is read with json.load(), checked against the schema, names are
# resolved through each package's imports, and the same elaboration rules
# as the original .sysml front end build the Instance tree.
# ----------------------------------------------------------------------
JSON_SCHEMA = Path(__file__).resolve().parent / "schema" / "sysml-json.schema.json"
# Names from the SysML standard library that our models use without defining.
_STDLIB = {
    "Boolean",
    "Integer",
    "Real",
    "String",
    "Natural",
    "Positive",
    "Number",
    "Complex",
}
_STDLIB_PKGS = {"ScalarValues", "NumericalFunctions", "ISQ", "SI"}
_DEF_KINDS = (
    "attributeDefs",
    "itemDefs",
    "metadataDefs",
    "portDefs",
    "partDefs",
    "actionDefs",
)


def _folders_text(search_path) -> str:
    """The search path as a person reads it: folders joined by commas."""
    if isinstance(search_path, (str, Path)):
        search_path = [search_path]
    return ", ".join(str(folder) for folder in search_path)


def _json_files(search_path) -> list[Path]:
    if isinstance(search_path, (str, Path)):
        search_path = [search_path]
    files: list[Path] = []
    for d in map(Path, search_path):
        if not d.is_dir():
            raise ModelError(f"search path entry {d} is not a directory")
        files += sorted(d.rglob("*.json"))
    return files


def definition_entries(pkg: dict, file, prefix: str = "", root: str = ""):
    """An Entry (core/names.py) for every definition of a file's package:
    those of the packages inside it, and the action defs a part def owns
    (0.13), each with its qualified name."""
    qualified = prefix + pkg["name"]
    root = root or pkg["name"]
    for kind in _DEF_KINDS:
        for definition in pkg.get(kind, []):
            name = f"{qualified}::{definition['name']}"
            yield Entry(name, kind, definition, root, file)
            if kind == "partDefs":
                yield from _owned_entries(definition, name, root, file)
    for inner in pkg.get("packages", []):
        yield from definition_entries(inner, file, qualified + "::", root)


@dataclass(frozen=True)
class RequirementEntry:
    """One requirement (0.19) and where it is."""

    qualified: str  # e.g. "DroneRequirements::Timing::FC_01"
    requirement: dict
    file: Path

    @property
    def identifier(self) -> str:
        return self.requirement["shortName"]


def requirement_entries(pkg: dict, file, prefix: str = "") -> list[RequirementEntry]:
    """Every requirement of a file's package, those of the packages inside
    it too, in file order."""
    qualified = prefix + pkg["name"]
    found = [
        RequirementEntry(f"{qualified}::{each['name']}", each, file)
        for each in pkg.get("requirements", [])
    ]
    for inner in pkg.get("packages", []):
        found += requirement_entries(inner, file, qualified + "::")
    return found


def check_requirements(requirements: list[RequirementEntry]) -> None:
    """A requirement's ID, and its name, are the model's only once: an
    allocation names a requirement by them."""
    problems = repeated(requirements, lambda entry: entry.identifier, "ID")
    problems += repeated(requirements, lambda entry: entry.requirement["name"], "name")
    if problems:
        raise ModelError("the model's requirements:\n  " + "\n  ".join(problems))


def repeated(requirements: list[RequirementEntry], key, what: str) -> list[str]:
    seen: dict[str, RequirementEntry] = {}
    problems = []
    for entry in requirements:
        first = seen.setdefault(key(entry), entry)
        if first is not entry:
            problems.append(
                f"requirement {what} {key(entry)} is used twice: "
                f"{first.qualified} and {entry.qualified}"
            )
    return problems


def _owned_entries(part_def: dict, owner: str, root: str, file):
    for definition in part_def.get("actionDefs", []):
        name = f"{owner}::{definition['name']}"
        yield Entry(name, "actionDefs", definition, root, file, owner=owner)


def _is_stdlib(ref: str) -> bool:
    """A name from SysML's standard library (Integer, ScalarValues::Real)."""
    if "::" in ref:
        return ref.split("::")[0] in _STDLIB_PKGS
    return ref in _STDLIB


def _references(d: dict):
    """(reference, where) for every type a definition names."""
    for s in d.get("specializes", []):
        yield s, f"{d['name']} :> {s}"
    if "conjugateOf" in d:
        yield d["conjugateOf"], f"{d['name']} conjugateOf"
    for a in d.get("attributes", []):
        yield a["type"], f"{d['name']}.{a['name']}"
    for i in d.get("items", []) + d.get("parameters", []):
        if "type" in i:  # an item with no item def yet is allowed
            yield i["type"], f"{d['name']}.{i['name']}"
    for u in d.get("parts", []) + d.get("ports", []) + d.get("performs", []):
        yield from _usage_references(d, u)
    for c in d.get("connections", []):  # a window (0.10)
        for a in c.get("attributes", []):
            yield a["type"], f"{d['name']}: connect {' to '.join(c['ends'])}"
    for m in d.get("metadata", []):
        yield m["type"], f"{d['name']} @{m['type']}"
    for a in d.get("actions", []):
        yield from _usage_references(d, a)
    for step in _accept_steps(d.get("steps", [])):  # a leaf's body (0.16)
        yield step["accept"], f"{d['name']}: accept via {step['via']}"


def _accept_steps(steps: list) -> list[dict]:
    """The accept steps of a body, inside loops and forks too."""
    found = []
    for step in steps:
        if "accept" in step:
            found.append(step)
        found += _accept_steps(step.get("loop", []) + step.get("fork", []))
    return found


def _usage_references(d: dict, u: dict):
    if "type" in u:  # an untyped port or step is allowed
        yield u["type"], f"{d['name']}.{u['name']}"
    for a in u.get("attributes", []):  # a port's own (0.10)
        yield a["type"], f"{d['name']}.{u['name']}.{a['name']}"
    for m in u.get("metadata", []):  # a port's (0.11)
        yield m["type"], f"{d['name']}.{u['name']} @{m['type']}"
    for i in u.get("parameters", []):  # a step's items
        if "type" in i:
            yield i["type"], f"{d['name']}.{u['name']}.{i['name']}"


class _Defs:
    """The model's definitions, read as the reader always has: `get(name)`
    gives (kind, definition, package, file). A name may be bare or
    qualified (core/names.py); an ambiguous one is an error."""

    def __init__(self, index: NameIndex):
        self.index = index

    def get(self, name: str, owner: str | None = None):
        entry = self.entry(name, owner=owner)
        if entry is None:
            return None
        return entry.kind, entry.definition, entry.package, entry.file

    def entry(self, name: str, kinds=None, owner: str | None = None):
        try:
            return self.index.find(name, kinds=kinds, owner=owner)
        except Ambiguous as error:
            raise ModelError(str(error)) from error

    def items(self):
        """(qualified name, (kind, definition, package, file))."""
        for entry in self.index.entries():
            yield entry.qualified, (
                entry.kind,
                entry.definition,
                entry.package,
                entry.file,
            )

    def __contains__(self, name: str) -> bool:
        return self.get(name) is not None


class _JsonModel:
    """The definitions of all JSON model files on the search path, by name."""

    def __init__(self, search_path):
        import json
        import jsonschema

        if not JSON_SCHEMA.is_file():
            raise ModelError(f"the JSON schema is missing: {JSON_SCHEMA}")
        validator = jsonschema.Draft202012Validator(
            json.loads(JSON_SCHEMA.read_text(encoding="utf-8"))
        )
        self.index = NameIndex()
        self.defs = _Defs(self.index)  # name -> (kind, def, package, file)
        self.packages: dict[str, tuple[dict, Path]] = {}
        self.requirements: list[RequirementEntry] = []
        for f in _json_files(search_path):
            doc = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or "schemaVersion" not in doc:
                continue  # not a model file
            errors = sorted(
                validator.iter_errors(doc),
                key=lambda e: list(map(str, e.absolute_path)),
            )
            if errors:
                raise ModelError(
                    f"{f}: not valid SysML-shaped JSON:\n  "
                    + "\n  ".join(
                        f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: "
                        f"{e.message}"
                        for e in errors
                    )
                )
            pkg = doc["package"]
            if pkg["name"] in self.packages:
                raise ModelError(
                    f"package {pkg['name']} declared in both "
                    f"{self.packages[pkg['name']][1]} and {f}"
                )
            self.packages[pkg["name"]] = (pkg, f)
            self.requirements += requirement_entries(pkg, f)
            for entry in definition_entries(pkg, f):
                try:
                    self.index.add(entry)
                except Clash as error:
                    raise ModelError(str(error)) from error
        if not self.packages:
            raise ModelError(
                f"no model files in {_folders_text(search_path)} yet: "
                "start a design with `ha new` or HA 2's Start box"
            )
        self._check_symbols()
        check_requirements(self.requirements)

    def imports_of(self, package: str) -> tuple[set[str], set[str]]:
        """What a package may use besides its own definitions: the packages
        it imports whole (X::*), and the definitions it imports one by one
        (X::Name, qualified)."""
        whole, single = set(), set()
        for imp in self.packages[package][0].get("imports", []):
            if imp["name"].endswith("::**"):
                whole.add(self.recursive_import(imp["name"], package))
                continue
            target = imp["name"].removesuffix("::*")
            if target in self.packages:
                whole.add(target)
            elif target.split("::")[0] in _STDLIB_PKGS:
                continue
            elif imp["name"].endswith("::*") or self.index.find(target) is None:
                raise ModelError(
                    f"package {package}: import {imp['name']}: no such package on "
                    "the search path"
                )
            else:
                single.add(self.index.find(target).qualified)
        return whole, single

    def recursive_import(self, name: str, package: str) -> str:
        """`X::**` (0.20): X and the packages inside it (a file's nested
        packages are indexed under its own package, so X is enough)."""
        target = name.removesuffix("::**")
        if target not in self.packages:
            raise ModelError(
                f"package {package}: import {name}: no such package on the search path"
            )
        return target

    def _check_symbols(self) -> None:
        """Fail on unresolved references, e.g. a subsystem missing an IP import,
        and on bare names two packages define (write them qualified)."""
        errors = []
        for pname, (pkg, f) in self.packages.items():
            whole, single = self.imports_of(pname)
            whole.add(pname)

            def can_see(entry: Entry, ref: str) -> bool:
                first = ref.split("::")[0]
                named_in_full = "::" in ref and first in self.packages
                return (
                    entry.package in whole or entry.qualified in single or named_in_full
                )

            def need(ref, where, owner=None):
                if _is_stdlib(ref):
                    return
                try:
                    entry = self.index.find(ref, owner=owner)
                except Ambiguous as error:
                    errors.append(f"{f.name}: {where}: {error}")
                    return
                if entry is None or not can_see(entry, ref):
                    errors.append(
                        f"{f.name}: {where}: '{ref}' is not defined or not imported"
                    )

            for entry in definition_entries(pkg, f):
                d = entry.definition
                owner = entry.qualified if entry.kind == "partDefs" else entry.owner

                for ref, where in _references(d):
                    need(ref, where, owner)
                for u in d.get("ports", []):
                    errors += self._unknown_settings(f, d, u)
                    errors += self._missing_size(f, d, u)
                for part in d.get("parts", []):
                    errors += self._expression_generics(f, d, part)
        if errors:
            raise ModelError(
                "the model has problems (a reference that does not resolve may "
                "need an import):\n  " + "\n  ".join(errors)
            )

    def _missing_size(self, f: Path, owner: dict, usage: dict) -> list[str]:
        """A vector port with no value for its size: HDL cannot be made from
        it (trial 6, 2026-12-13: ha check said "model ok" and ha ir failed).
        Other gaps of a port (no interface yet) are fine while exploring."""
        if "type" not in usage:
            return []
        try:
            _jport(self, usage, owner["name"])
        except MissingSize as error:
            return [f"{f.name}: {error}"]
        except ModelError:
            return []  # reported by the other checks, or fine while exploring
        return []

    def _unknown_settings(self, f: Path, owner: dict, usage: dict) -> list[str]:
        """A port's redefined values must be attributes of its interface (a
        typo such as `buad` for `baud` would otherwise pass silently)."""
        if "type" not in usage or not usage.get("redefines"):
            return []
        known = self._port_attribute_names(usage["type"])
        if known is None:
            return []  # the port def itself is missing: reported elsewhere
        return [
            f"{f.name}: {owner['name']}.{usage['name']}: '{key}' is not an "
            f"attribute of {usage['type']} (it has: {', '.join(sorted(known))})"
            for key in usage["redefines"]
            if key not in known
        ]

    def _expression_generics(self, f: Path, owner: dict, part: dict) -> list[str]:
        """A part usage gives its part def's generics values, such as 8. An
        expression (an FPGA attribute's name) cannot be written into the
        generated VHDL's generic map yet: refused here, not as a traceback
        in `ha scaffold` (sensor hub trial C1, issue 8)."""
        generics = self._generic_names(part.get("type", ""))
        return [
            f"{f.name}: {owner['name']}.{part['name']}: {key} = {value['expr']}: "
            "a generic's value must be a number, true/false or text, such as "
            "8 (passing a value down from the FPGA is not supported yet)"
            for key, value in (part.get("redefines") or {}).items()
            if isinstance(value, dict) and key in generics
        ]

    def _generic_names(self, name: str, seen=None) -> set[str]:
        """The generics of a part def: its own and those it specializes."""
        entry = self.defs.get(name)
        seen = seen if seen is not None else set()
        if entry is None or entry[0] != "partDefs" or name in seen:
            return set()
        seen.add(name)
        definition = entry[1]
        names = {a["name"] for a in definition.get("attributes", []) if is_generic(a)}
        for general in definition.get("specializes", []):
            names |= self._generic_names(general, seen)
        return names

    def _port_attribute_names(self, name: str, seen=None) -> set[str] | None:
        """The attributes of a port def: its own, its base's (conjugateOf) and
        those of what it specializes. None if there is no such port def."""
        entry = self.defs.get(name)
        if entry is None or entry[0] != "portDefs":
            return None
        seen = seen or set()
        if name in seen:
            return set()
        seen.add(name)
        definition = entry[1]
        names = {a["name"] for a in definition.get("attributes", [])}
        related = list(definition.get("specializes", []))
        if "conjugateOf" in definition:
            related.append(definition["conjugateOf"])
        for other in related:
            names |= self._port_attribute_names(other, seen) or set()
        return names

    def get(self, name: str, kind: str, where: str) -> tuple[dict, Path]:
        entry = self.find(name, kind, where)
        return entry.definition, entry.file

    def entry_of(self, definition: dict) -> Entry | None:
        """The index entry of a definition (the very dict), or None."""
        if not hasattr(self, "_by_id"):
            self._by_id = {id(e.definition): e for e in self.index.entries()}
        return self._by_id.get(id(definition))

    def scope_of(self, context: dict | None) -> str | None:
        """The part def whose own definitions a reference written in
        `context` sees first: the part def itself, or an owned action def's
        owner. None for anything else."""
        entry = self.entry_of(context) if context is not None else None
        if entry is None:
            return None
        return entry.qualified if entry.kind == "partDefs" else entry.owner

    def resolve(self, name: str, kind: str, context: dict | None = None) -> Entry:
        """The definition a reference written in `context` (a definition)
        means; ModelError if there is none or it is ambiguous."""
        try:
            entry = self.index.find(name, kinds=(kind,), owner=self.scope_of(context))
        except Ambiguous as error:
            raise ModelError(str(error)) from error
        if entry is None:
            raise ModelError(f"{kind[:-1].replace('Def', ' def')} '{name}' not found")
        return entry

    def find(self, name: str, kind: str, where: str) -> Entry:
        """The definition of this kind a reference means (core/names.py)."""
        try:
            entry = self.index.find(name, kinds=(kind,))
        except Ambiguous as error:
            raise ModelError(f"{where}: {error}") from error
        if entry is None:
            raise ModelError(
                f"{where}: {kind[:-1].replace('Def', ' def')} '{name}' not found"
            )
        return entry


def _all_port_attributes(model: _JsonModel, pdef: dict, seen: set) -> list[dict]:
    """A port def's attributes: those of the port defs it specializes
    (`ReceiverUartTX :> UartTX`), then its own; its own win by name."""
    if pdef["name"] in seen:
        return []
    seen.add(pdef["name"])
    own = pdef.get("attributes", [])
    names = {a["name"] for a in own}
    inherited = []
    for general in pdef.get("specializes", []):
        gdef, _ = model.get(general, "portDefs", f"port def {pdef['name']}")
        for a in _all_port_attributes(model, gdef, seen):
            if a["name"] not in names:
                names.add(a["name"])
                inherited.append(a)
    return inherited + own


def _bus_name(model: _JsonModel, pdef: dict) -> str:
    """The port def whose signals a port carries: a port def that adds
    nothing of its own and specializes one concrete port def (and abstract
    marks, such as MemoryMapRoot: `AxiLiteRoot :> AxiLite, MemoryMapRoot`)
    is that one, so it connects to that one's other end."""
    while not pdef.get("attributes") and not pdef.get("items"):
        generals = [
            model.get(n, "portDefs", f"port def {pdef['name']}")[0]
            for n in pdef.get("specializes", [])
        ]
        concrete = [g for g in generals if not g.get("isAbstract")]
        if len(concrete) != 1:
            break
        pdef = concrete[0]
    return pdef["name"]


def _jport(model: _JsonModel, usage: dict, owner_path: str) -> Port:
    """Resolve a port usage into concrete signals (direction from this side, width)."""
    if "type" not in usage and EXCLUDE_FROM_HDL in _metadata_names(usage):
        return _untyped_excluded_port(usage)
    if "type" not in usage:
        raise ModelError(
            f"{owner_path}.{usage['name']}: the port has no port def yet "
            f"(fine while exploring; HDL needs one)"
        )
    pname = last_part(usage["type"])
    pdef, _ = model.get(usage["type"], "portDefs", f"{owner_path}.{usage['name']}")
    flip = bool(usage.get("conjugated"))
    base = _bus_name(model, pdef)
    if "conjugateOf" in pdef:  # SysML conjugation, written out: a role is ~base
        pdef, _ = model.get(pdef["conjugateOf"], "portDefs", f"port def {pname}")
        base = pdef["name"]
        flip = not flip
    params: dict[str, object] = {}
    raw: list[tuple[str, str, object]] = []
    for a in _all_port_attributes(model, pdef, set()):
        if "direction" not in a:
            d = a.get("default")
            params[a["name"]] = d["expr"] if isinstance(d, dict) else d
            continue
        width = None
        if a["type"] == "LogicVector":
            if "width" not in a.get("redefines", {}):
                raise ModelError(f"{pname}.{a['name']}: LogicVector without a width")
            width = a["redefines"]["width"]
        elif a["type"] != "Logic":
            raise ModelError(
                f"{pname}.{a['name']}: signal type must be Logic or LogicVector, "
                f"not {a['type']}"
            )
        raw.append((a["direction"], a["name"], width))
    for k, v in usage.get(
        "redefines", {}
    ).items():  # parameter overrides on the port usage
        params[k] = v["expr"] if isinstance(v, dict) else v
    signals = []
    for d, n, w in raw:
        if isinstance(w, dict):
            w = _port_width(w["expr"], params, f"{owner_path}.{usage['name']}")
        signals.append(Signal(n, _FLIP[d] if flip else d, w))
    # a role port (Axi4StreamReceiver, conjugateOf Axi4StreamTransmitter) is reported
    # as its
    # base type, conjugated, so both ends of a connection name the same port def
    declared = ("~" if usage.get("conjugated") else "") + pname
    # SysML: with a short name, the short name is the identifier and the name is
    # readable text
    ident = usage.get("shortName") or usage["name"]
    title = usage["name"] if "shortName" in usage else ""
    return Port(
        ident,
        base,
        flip,
        signals,
        params,
        doc=usage.get("doc", ""),
        declared=declared,
        title=title,
        exclude_from_hdl=EXCLUDE_FROM_HDL in _metadata_names(usage),
        synchronous_to=_synchronous_to(usage),
    )


EXCLUDE_FROM_HDL = "ExcludeFromHdl"


def _synchronous_to(usage: dict) -> str:
    """The clock its @SynchronousTo names; "" if it has none."""
    for applied in usage.get("metadata", []):
        if applied["type"].split("::")[-1] == "SynchronousTo":
            return str(applied.get("values", {}).get("clock") or "")
    return ""


def _metadata_names(usage: dict) -> set[str]:
    """The metadata applied to a usage, by short name: {"ExcludeFromHdl"}."""
    return {m["type"].split("::")[-1] for m in usage.get("metadata", [])}


def _untyped_excluded_port(usage: dict) -> Port:
    """A port the HDL leaves out needs no interface: it has no signals."""
    ident = usage.get("shortName") or usage["name"]
    title = usage["name"] if "shortName" in usage else ""
    return Port(
        ident,
        "",
        False,
        [],
        {},
        doc=usage.get("doc", ""),
        title=title,
        exclude_from_hdl=True,
    )


def snake_name(name: str) -> str:
    """DroneControlFPGA -> drone_control_fpga; FpgaOne -> fpga_one."""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name)
    return words.lower()


def _jvalue(v):
    return v["expr"] if isinstance(v, dict) else v


def is_generic(attribute: dict) -> bool:
    """A part def's attribute that becomes a VHDL generic: one of a scalar
    type, or a LogicVector (a vector generic)."""
    kind = attribute["type"].split("::")[-1]
    is_value = kind in SCALAR_TYPES or kind == VECTOR_TYPE
    return is_value and attribute["name"] not in RESOURCE_ATTRS


def is_vector(attribute: dict) -> bool:
    return attribute["type"].split("::")[-1] == VECTOR_TYPE


def vector_width(owner: str, attribute: dict) -> int:
    """A vector generic's width: its `width` redefined to a whole number."""
    width = _jvalue(attribute.get("redefines", {}).get("width"))
    if not isinstance(width, int) or isinstance(width, bool) or width < 1:
        raise ModelError(
            f"{owner}.{attribute['name']}: a LogicVector attribute needs its "
            "width set to a whole number ({:>> width = 32;})"
        )
    return width


def generic_widths(owner: str, attributes: list[dict]) -> dict[str, int]:
    return {a["name"]: vector_width(owner, a) for a in attributes if is_vector(a)}


def _jelaborate(model: _JsonModel, entry: Entry, name: str, path: str) -> Instance:
    defn, source_file = entry.definition, entry.file
    gen_attrs = [a for a in defn.get("attributes", []) if is_generic(a)]
    spec = defn.get("specializes", [])
    inst = Instance(
        name=name,
        definition=defn["name"],
        kind=spec[0].split("::")[-1] if spec else None,
        metadata={
            m["type"].split("::")[-1]: {
                k: _jvalue(v) for k, v in m.get("values", {}).items()
            }
            for m in defn.get("metadata", [])
        },
        generics={a["name"]: _jvalue(a.get("default")) for a in gen_attrs},
        generic_defaults={a["name"]: _jvalue(a.get("default")) for a in gen_attrs},
        generic_types={a["name"]: last_part(a["type"]) for a in gen_attrs},
        generic_widths=generic_widths(defn["name"], gen_attrs),
        ports=[_jport(model, p, path) for p in defn.get("ports", [])],
        connections=[tuple(c["ends"]) for c in defn.get("connections", [])],
        bindings=[tuple(b["ends"]) for b in defn.get("bindings", [])],
        path=path,
        source_file=source_file,
        qualified=entry.qualified,
        generals=_generals(model, defn),
    )
    _resolve_sources(inst.metadata, inst.source_file)
    for part in defn.get("parts", []):
        sub = model.find(part["type"], "partDefs", f"{path}/{part['name']}")
        child = _jelaborate(model, sub, part["name"], f"{path}/{part['name']}")
        for k, v in part.get("redefines", {}).items():  # instance overrides
            child.generics[k] = _jvalue(v)
        m = part.get("multiplicity")
        child.count = m if isinstance(m, int) else 1
        inst.children.append(child)
    return inst


def _generals(model: _JsonModel, defn: dict) -> set[str]:
    """Every part def `defn` specializes, directly or not, by bare name."""
    found: set[str] = set()
    pending = [(name, defn) for name in defn.get("specializes", [])]
    while pending:
        name, context = pending.pop()
        bare = name.split("::")[-1]
        if bare in found:
            continue
        found.add(bare)
        general = _general_definition(model, name, context)
        if general is not None:
            pending += [(n, general) for n in general.get("specializes", [])]
    return found


def _general_definition(model: _JsonModel, name: str, context: dict) -> dict | None:
    try:
        return model.resolve(name, "partDefs", context).definition
    except ModelError:
        return None


def _load_ir_json(search_path, top: str, instance_name: str | None = None) -> Instance:
    model = _JsonModel(search_path)
    entry = model.defs.entry(top, kinds=("partDefs",))
    if entry is None:
        raise ModelError(f"top-level definition '{top}' not found on the search path")
    name = instance_name or snake_name(last_part(top))
    top_instance = _jelaborate(model, entry, name, name)
    _check_entity_names(top_instance)
    return top_instance


def _check_entity_names(top: Instance) -> None:
    """Two part defs may share a name in different packages (0.13), but not
    an HDL entity: in one VHDL library each entity name is one design unit.
    Each library's entities, from @HdlSource (work when it names none)."""
    seen: dict[tuple[str, str], str] = {}
    problems = []
    for inst in top.walk():
        library = (inst.metadata.get("HdlSource") or {}).get("vhdl_library")
        key = (library or "work", snake_name(inst.definition))
        first = seen.setdefault(key, inst.qualified)
        if first != inst.qualified:
            problems.append(
                f"{first} and {inst.qualified} are both entity "
                f"{key[0]}.{key[1]}: give one a VHDL library of its own"
            )
    if problems:
        raise ModelError("\n  ".join(["entity names clash:"] + sorted(set(problems))))


# ----------------------------------------------------------------------
# JSON export (for agents, diffs between commits, and caching)
# ----------------------------------------------------------------------
def to_dict(inst: Instance) -> dict:
    return {
        "instance": inst.name,
        "path": inst.path,
        "definition": inst.definition,
        "qualified": inst.qualified,
        "kind": inst.kind,
        "source_file": str(inst.source_file) if inst.source_file else None,
        "metadata": inst.metadata,
        "generics": inst.generics,
        "generic_defaults": inst.generic_defaults,
        "generic_types": inst.generic_types,
        "generic_widths": inst.generic_widths,
        "ports": [
            {
                "name": p.name,
                "type": p.type,
                "conjugated": p.conjugated,
                "declared": p.declared,
                "title": p.title,
                "doc": p.doc,
                "params": p.params,
                "signals": [vars(s) for s in p.signals],
                **({"exclude_from_hdl": True} if p.exclude_from_hdl else {}),
            }
            for p in inst.ports
        ],
        "connections": [list(c) for c in inst.connections],
        "bindings": [list(b) for b in inst.bindings],
        "count": inst.count,
        "children": [to_dict(c) for c in inst.children],
    }


def check_model(search_path) -> None:
    """Load and check every model file on the search path (schema, names,
    imports) without elaborating; raises ModelError listing the problems."""
    _JsonModel(search_path)


def load_ir(search_path, top: str, instance_name: str | None = None) -> Instance:
    """Load the model on the search path and elaborate from definition `top`.

    search_path: a directory or a list of directories (searched recursively).
    """
    return _load_ir_json(search_path, top, instance_name)


def main(argv=None) -> int:
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser(
        prog="ha ir", description="Elaborate the model and dump the IR as JSON."
    )
    ap.add_argument(
        "--path",
        action="append",
        dest="paths",
        metavar="DIR",
        required=True,
        help="model search path directory; repeat for several",
    )
    ap.add_argument(
        "--top", required=True, help="top-level part definition, e.g. FpgaOne"
    )
    ap.add_argument("--out", help="output JSON file (default: stdout)")
    a = ap.parse_args(argv)
    try:
        ir = to_dict(load_ir(a.paths, a.top))
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    text = json.dumps(ir, indent=2, default=str)
    if a.out:
        Path(a.out).write_text(text + "\n")
    else:
        print(text)
    return 0

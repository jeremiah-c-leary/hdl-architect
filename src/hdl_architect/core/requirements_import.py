"""`ha import-requirements`: the team's requirements, from a ReqIF file, into
the model (SDD section 6, slice 2).

ha.toml says where the file is and which attributes hold the ID and the text:

    [requirements]
    file = "requirements.reqif"
    id = "External ID"
    text = "Requirement Text"

The import writes <top's file>_requirements.json next to the file that holds
the top part def, package <Top>Requirements: one package inside it per
specification, named as written, with its requirements in document order
(`requirement <'FC-10'> FC_10 { doc /* text */ }`). Every import overwrites
it; nobody edits it. The requirements tool stays the authority: HA keeps only
the ID and the text.

Headings are postponed until a real file shows one (the user, 2026-12-17):
an object with no ID is not a requirement, and is left out and listed.
What else is left out is said once: attributes not read, a picture or a
table in a text. It stops, writing nothing, on a requirement under a
requirement, an ID used twice, or a mapped attribute the file does not have.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from hdl_architect.core.reqif import (
    Node,
    ReqifError,
    ReqifFile,
    SpecObject,
    Specification,
    read,
)

SCHEMA_VERSION = "0.19"
SUFFIX = "_requirements"  # the file: drone_control_fpga_requirements.json
PACKAGE_SUFFIX = "Requirements"  # the package: DroneControlFPGARequirements
NOT_NAME_CHARACTERS = re.compile(r"[^A-Za-z0-9]+")
DASHES = ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015", "\u2212")


class ImportStopped(Exception):
    """A problem that stops the import: nothing is written."""


@dataclass(frozen=True)
class Mapping:
    """Which attributes hold the ID and the text (ha.toml [requirements])."""

    id: str
    text: str


@dataclass
class Imported:
    """The package to write, and what the import has to say about it."""

    package: dict
    count: int = 0
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- the package


def imported_package(reqif: ReqifFile, mapping: Mapping, top: str) -> Imported:
    """<Top>Requirements, one package per specification."""
    check_mapping(reqif, mapping)
    found = Found(mapping)
    packages = [found.specification_package(each) for each in reqif.specifications]
    found.check_repeats()
    package = {"name": f"{top}{PACKAGE_SUFFIX}", "doc": DOC}
    package["packages"] = packages
    imported = Imported(package, count=len(found.requirements))
    imported.notes = found.notes(reqif)
    return imported


DOC = (
    "The FPGA's requirements, written by `ha import-requirements` from the "
    "requirements tool's ReqIF: do not edit; change them there and import again."
)


def check_mapping(reqif: ReqifFile, mapping: Mapping) -> None:
    """Each attribute ha.toml names is in the file; if not, the file's own
    attribute names, to choose from (the button LED trial, 2026-12-20)."""
    for key, name in (("id", mapping.id), ("text", mapping.text)):
        if name not in reqif.attribute_names:
            known = ", ".join(sorted(reqif.attribute_names)) or "none"
            raise ImportStopped(
                f'the file has no attribute "{name}" (ha.toml [requirements] '
                f"{key}). Its requirements have:\n  {known}"
            )


class Found:
    """The requirements found in a file's specifications, and what was left."""

    def __init__(self, mapping: Mapping):
        self.mapping = mapping
        self.requirements: list[tuple[str, dict]] = []  # (specification, it)
        self.no_id: list[SpecObject] = []
        self.left_attributes: set[str] = set()
        self.lost: list[str] = []  # pictures and tables

    def specification_package(self, specification: Specification) -> dict:
        name = readable(specification.long_name) or "Requirements"
        found = []
        for node in specification.nodes:
            found += self.requirements_in(node, None)
        self.requirements += [(name, each) for each in found]
        return {"name": name, "requirements": found}

    def requirements_in(self, node: Node, under: SpecObject | None) -> list[dict]:
        """The requirements at and below a node, in document order."""
        spec_object = node.spec_object
        found = []
        if self.is_requirement(spec_object):
            refuse_nesting(spec_object, under, self.mapping)
            found.append(self.requirement(spec_object))
            under = spec_object
        else:
            self.no_id.append(spec_object)
        for child in node.children:
            found += self.requirements_in(child, under)
        return found

    def is_requirement(self, spec_object: SpecObject) -> bool:
        value = spec_object.values.get(self.mapping.id)
        return value is not None and bool(value.text.strip())

    def requirement(self, spec_object: SpecObject) -> dict:
        identifier = one_line(spec_object.values[self.mapping.id].text)
        found = {"name": name_from_id(identifier), "shortName": identifier}
        text = spec_object.values.get(self.mapping.text)
        if text is not None and text.text.strip():
            found["doc"] = text.text.strip()
            self.note_losses(identifier, text)
        self.left_attributes |= set(spec_object.values) - {
            self.mapping.id,
            self.mapping.text,
        }
        return found

    def note_losses(self, identifier: str, text) -> None:
        if text.has_picture:
            self.lost.append(
                f"{identifier}: its text has a picture; HA keeps the words"
            )
        if text.has_table:
            self.lost.append(f"{identifier}: its text has a table; HA keeps the words")

    def check_repeats(self) -> None:
        problems = repeats(self.requirements, "shortName", "ID")
        problems += repeats(self.requirements, "name", "name")
        if problems:
            raise ImportStopped("; ".join(problems))

    def notes(self, reqif: ReqifFile) -> list[str]:
        notes = list(self.lost)
        if self.left_attributes:
            listed = ", ".join(sorted(self.left_attributes))
            notes.append(f"attributes not read: {listed}")
        if self.no_id:
            notes.append(no_id_note(self.no_id, self.mapping))
        if reqif.unplaced:
            notes.append(f"{len(reqif.unplaced)} object(s) in no specification")
        return notes


def refuse_nesting(spec_object: SpecObject, under: SpecObject | None, mapping):
    """A requirement never has a requirement under it (Decided 13)."""
    if under is None:
        return
    inner = spec_object.values[mapping.id].text
    outer = under.values[mapping.id].text
    raise ImportStopped(
        f"requirement {inner} is under requirement {outer}: HA takes no "
        "requirement under a requirement (fix it in the requirements tool)"
    )


def no_id_note(objects: list[SpecObject], mapping: Mapping) -> str:
    names = ", ".join(each.long_name or each.identifier for each in objects)
    return f"{len(objects)} object(s) with no {mapping.id}: {names}"


def repeats(requirements: list[tuple[str, dict]], key: str, what: str) -> list[str]:
    seen: dict[str, str] = {}
    problems = []
    for specification, requirement in requirements:
        value = requirement[key]
        if value in seen:
            problems.append(
                f"the {what} {value} is used twice ({seen[value]}, {specification})"
            )
        seen.setdefault(value, specification)
    return problems


def name_from_id(identifier: str) -> str:
    """A SysML name made from an ID: `FC-10` -> FC_10, `1.2` -> R_1_2."""
    name = NOT_NAME_CHARACTERS.sub("_", identifier).strip("_")
    if not name:
        raise ImportStopped(f"the ID '{identifier}' has no letter or digit")
    if not name[0].isalpha():
        name = "R_" + name
    return name


def one_line(text: str) -> str:
    return " ".join(text.split())


def readable(text: str) -> str:
    """A specification's name as a package name: one line, no quotes, and
    plain ASCII (dashes become `-`, `é` becomes `e`, other characters go).
    SysON (v2026.11) keeps a name like 'Revision B — Section 5' but does not
    resolve a reference through it, so a `satisfy` would not reach the
    requirement."""
    for dash in DASHES:
        text = text.replace(dash, "-")
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(plain.replace("'", "").replace("\\", "/").split())


# ---------------------------------------------------------------- the files


def top_file(paths: list[str], top: str) -> Path:
    """The model file whose package holds the top part def."""
    for folder in paths:
        for path in sorted(Path(folder).rglob("*.json")):
            if holds_top(path, top):
                return path
    raise ImportStopped(f"no model file holds the part def {top}")


def holds_top(path: Path, top: str) -> bool:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(doc, dict) or not isinstance(doc.get("package"), dict):
        return False
    return any(each.get("name") == top for each in doc["package"].get("partDefs", []))


def output_path(paths: list[str], top: str) -> Path:
    """<top's file>_requirements.json, next to it."""
    found = top_file(paths, top)
    return found.with_name(found.stem + SUFFIX + ".json")


def write(path: Path, package: dict) -> bool:
    from hdl_architect.core.files import write_model_file

    return write_model_file(path, {"schemaVersion": SCHEMA_VERSION, "package": package})


# ---------------------------------------------------------------- the command


@dataclass(frozen=True)
class Settings:
    file: Path
    mapping: Mapping
    paths: list[str]
    top: str


def settings_of(config_path: str | None) -> Settings:
    from hdl_architect.core import config

    settings, path = config.load(config_path)
    wanted = settings.get("requirements", {})
    model = settings.get("model", {})
    if path is None or not model.get("paths") or not model.get("top"):
        raise ImportStopped(NEEDS)
    missing = [key for key in ("file", "id", "text") if key not in wanted]
    if missing:
        raise ImportStopped(settings_missing(missing))
    mapping = Mapping(wanted["id"], wanted["text"])
    return Settings(Path(wanted["file"]), mapping, model["paths"], model["top"])


# What ha.toml needs for an import, ready to copy: the import's errors and
# rule requirement_001's Fix show it (the user, 2026-12-20: "why force the
# user to go looking for the answer when we could just present it?").
SETTINGS_EXAMPLE = (
    "[requirements]\n"
    'file = "requirements.reqif"   # the export, relative to ha.toml\n'
    'id = "External ID"            # the attribute holding each ID\n'
    'text = "Requirement Text"     # the attribute holding the text'
)

NEEDS = "needs ha.toml with [model] paths and top (ha new makes one)"


def settings_missing(missing: list[str]) -> str:
    """No [requirements] (or part of it): what to add, ready to copy."""
    if len(missing) == 3:
        lead = "ha.toml has no [requirements]"
    else:
        lead = "ha.toml [requirements] has no " + ", ".join(missing)
    return f"{lead}; add (with your tool's attribute names):\n" + indented(
        SETTINGS_EXAMPLE
    )


def indented(text: str, by: str = "  ") -> str:
    return "\n".join(by + line for line in text.splitlines())


def run(settings: Settings) -> list[str]:
    """Import; the lines to print."""
    if not settings.file.is_file():
        raise ImportStopped(no_export_yet(settings.file))
    try:
        reqif = read(settings.file)
    except ReqifError as error:
        raise ImportStopped(str(error)) from None
    imported = imported_package(reqif, settings.mapping, settings.top)
    target = output_path(settings.paths, settings.top)
    changed = write(target, imported.package)
    specifications = len(reqif.specifications)
    verb = "wrote" if changed else "unchanged:"
    lines = [
        f"{verb} {target}: {imported.count} requirement(s) in "
        f"{specifications} specification(s), from {settings.file.name}"
    ]
    return lines + [f"left out: {note}" for note in imported.notes]


def no_export_yet(file: Path) -> str:
    """ha.toml names a file that is not there yet (ha new names
    requirements.reqif before there is one)."""
    return (
        f"no {file.name} yet ({file}): export your requirements tool's ReqIF "
        "to it, or change [requirements] file in ha.toml"
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="ha import-requirements",
        description="Read the requirements tool's ReqIF into the model "
        "(ha.toml [requirements] file, id, text).",
    )
    parser.add_argument(
        "--config", help="settings file (default: ha.toml here or above)"
    )
    args = parser.parse_args(argv)
    from hdl_architect.core.model import ModelError

    try:
        lines = run(settings_of(args.config))
    except (ImportStopped, ModelError) as error:
        print(stopped_message(str(error)), file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


def stopped_message(error: str) -> str:
    """One line, or a block (settings to copy) with "nothing written" under it."""
    if "\n" in error:
        return f"error: {error}\nnothing written"
    return f"error: {error}; nothing written"

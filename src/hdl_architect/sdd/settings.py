"""doc/sdd/sdd_config.yaml: what the SDD needs that is not in the model.

    title_page:      the title page (DID 4.a) and every page's header and
                     footer (DID 4.c)
    document:        how the document is made (the Word template)
    tailored:        DID paragraphs tailored out (DID 4.d)

Unknown sections or keys are errors (a typo must not be silently ignored).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hdl_architect.core.model import ModelError
from hdl_architect.sdd.did import paragraph_numbers

FILE_NAME = "sdd_config.yaml"

# section -> key -> (label, required: a warning while it is empty)
FIELDS = {
    "title_page": {
        "title": ("title", True),
        "subtitle": ("subtitle", False),
        "document_number": ("document number", True),
        "volume": ("volume", False),
        "revision": ("revision", True),
        "date": ("date", True),
        "security_marking": ("security marking", True),
        "contract_number": ("contract number", False),
        "cdrl_item": ("CDRL item", False),
        "prepared_for": ("prepared for", True),
        "prepared_by": ("prepared by", True),
        "prepared_by_address": ("address of the preparing organization", False),
        "distribution_statement": ("distribution statement", True),
    },
    "document": {
        "reference_doc": ("Word template", False),
    },
}
LIST_SECTIONS = {"tailored"}


@dataclass
class SddSettings:
    """The settings, every value a string ("" when not set)."""

    values: dict[str, dict[str, str]]
    tailored: list[str] = field(default_factory=list)
    folder: Path = Path(".")

    def get(self, section: str, key: str) -> str:
        return self.values[section][key]

    def missing(self) -> list[str]:
        """Labels of the required values that are not set."""
        return [
            f"{FILE_NAME}: {section}.{key} is empty (the {label})"
            for section, keys in FIELDS.items()
            for key, (label, required) in keys.items()
            if required and not self.get(section, key)
        ]

    def reference_doc(self) -> Path | None:
        name = self.get("document", "reference_doc")
        return (self.folder / name) if name else None


def load_settings(folder: Path) -> SddSettings:
    """Read `folder`/sdd_config.yaml; ModelError on a typo or a bad value."""
    path = folder / FILE_NAME
    if not path.is_file():
        raise ModelError(f"{path}: no such file (ha scaffold-sdd creates it)")
    raw = read_yaml(path)
    problems = unknown_names(raw)
    values = {
        section: section_values(raw.get(section) or {}, section, problems)
        for section in FIELDS
    }
    tailored = tailored_list(raw.get("tailored") or [], problems)
    if problems:
        raise ModelError(f"{path}: " + "; ".join(problems))
    return SddSettings(values, tailored, folder)


def read_yaml(path: Path) -> dict:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ModelError(f"{path}: {error}") from None
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ModelError(f"{path}: expected sections (title_page:, ...)")
    return raw


def unknown_names(raw: dict) -> list[str]:
    known = [*FIELDS, *LIST_SECTIONS]
    problems = [
        f"unknown section '{name}' (known: {', '.join(known)})"
        for name in raw
        if name not in known
    ]
    for section in FIELDS:
        given = raw.get(section) or {}
        if not isinstance(given, dict):
            problems.append(f"'{section}' should hold keys (key: value)")
            continue
        problems += unknown_keys(given, section)
    return problems


def unknown_keys(given: dict, section: str) -> list[str]:
    known = FIELDS[section]
    return [
        f"{section}: unknown key '{key}' (known: {', '.join(known)})"
        for key in given
        if key not in known
    ]


def section_values(given, section: str, problems: list[str]) -> dict[str, str]:
    if not isinstance(given, dict):
        given = {}
    values = {}
    for key in FIELDS[section]:
        value = given.get(key)
        if isinstance(value, (dict, list)):
            problems.append(f"{section}.{key}: should be one value, not a list")
            value = None
        values[key] = "" if value is None else str(value).strip()
    return values


def tailored_list(given, problems: list[str]) -> list[str]:
    if not isinstance(given, list):
        problems.append('tailored: should be a list, e.g. ["1.3"]')
        return []
    numbers = [str(item) for item in given]
    known = paragraph_numbers()
    problems += [
        f"tailored: '{number}' is not a paragraph HA writes yet "
        f"(known: {', '.join(sorted(known))})"
        for number in numbers
        if number not in known
    ]
    return numbers

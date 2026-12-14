"""What the SDD takes from the model, and where its files are.

doc/sdd/          the hand-written files (ha scaffold-sdd), next to ha.toml
gen/doc/sdd/      what ha gen sdd writes (sdd.md, sdd.docx, sdd_context.svg)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core import config
from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.resources import (
    NoTargetDevice,
    device_attribute,
    part_def,
    part_generals,
    unqualified,
)

FOLDER = Path("doc") / "sdd"
OUTPUT = Path("gen") / "doc" / "sdd"
CONTEXT_FILE = "sdd_context.svg"
# The context diagram as the hand-written files see it (a Markdown preview of
# doc/sdd/sdd_section_1.md shows it once ha gen sdd has drawn it).
CONTEXT_FROM_FOLDER = Path(os.path.relpath(OUTPUT / CONTEXT_FILE, FOLDER)).as_posix()


VENDOR_KINDS = ("VendorIp", "HwPart")  # part defs with a vendor's documents
KIND_NAMES = ("VendorIp", "HardMacro", "UserIp", "HwPart", "SystemPart")


@dataclass(frozen=True)
class VendorPart:
    """A part def whose documents come from its vendor."""

    name: str
    kind: str  # one of VENDOR_KINDS


@dataclass(frozen=True)
class DesignFacts:
    """The top part def, its device, the system sheet that holds it, and the
    vendor parts the design uses (on that sheet or inside the top)."""

    top: str
    device: str | None
    context_sheet: str | None
    vendor_parts: tuple[VendorPart, ...] = ()


def design_settings(config_path: str | None) -> tuple[Path, list[str], str]:
    """The design folder (ha.toml's), the model paths and the top part def."""
    settings, path = config.load(config_path)
    model = settings.get("model", {})
    if path is None or not model.get("paths") or not model.get("top"):
        raise ModelError("needs ha.toml with [model] paths and top")
    return path.resolve().parent, model["paths"], model["top"]


def design_facts(model: _JsonModel, top: str) -> DesignFacts:
    try:
        device = device_attribute(model, part_def(model, top))
    except NoTargetDevice:
        device = None
    sheet = context_sheet(model, top)
    return DesignFacts(
        top=top,
        device=device,
        context_sheet=sheet,
        vendor_parts=vendor_parts(model, sheet or top),
    )


def context_sheet(model: _JsonModel, top: str) -> str | None:
    """The system sheet: a SystemPart with the top part def as a part."""
    for _, (kind, definition, _, _) in sorted(model.defs.items()):
        if kind != "partDefs" or not holds(definition, top):
            continue
        if "SystemPart" in part_generals(model, definition):
            return definition["name"]
    return None


def holds(definition: dict, top: str) -> bool:
    return any(unqualified(part["type"]) == top for part in definition.get("parts", []))


def vendor_parts(model: _JsonModel, root: str) -> tuple[VendorPart, ...]:
    """Every vendor IP and board part under `root`, each once, by name:
    vendor IP first."""
    found = {}
    for definition in used_part_defs(model, root):
        generals = part_generals(model, definition)
        name = definition["name"]
        for kind in VENDOR_KINDS:
            if kind in generals and name not in KIND_NAMES:
                found[name] = VendorPart(name, kind)
                break
    return tuple(
        sorted(
            found.values(), key=lambda part: (VENDOR_KINDS.index(part.kind), part.name)
        )
    )


def used_part_defs(model: _JsonModel, root: str) -> list[dict]:
    """`root`'s part def and every part def used inside it, at any depth."""
    seen: dict[str, dict] = {}
    pending = [root]
    while pending:
        entry = model.defs.entry(pending.pop(), kinds=("partDefs",))
        if entry is None or entry.qualified in seen:
            continue
        seen[entry.qualified] = entry.definition
        pending += [part["type"] for part in entry.definition.get("parts", [])]
    return list(seen.values())

"""What the design is, read from the model: the top part def, its device,
the system sheet that holds it, the part defs it uses and their vendors'
documents, and what ha.toml says about it. The SDD (sdd/facts.py adds
where its files are) and the process rules (core/process_rules.py) share it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core import config
from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.resources import (
    NoTargetDevice,
    attribute_def,
    generals,
    device_attribute,
    part_def,
    part_generals,
    unqualified,
)

VENDOR_KINDS = ("VendorIp", "HwPart")  # part defs with a vendor's documents
KIND_NAMES = ("VendorIp", "HardMacro", "UserIp", "HwPart", "SystemPart")


DOCUMENT_FIELDS = ("documentNumber", "title", "revision", "date", "source")


@dataclass(frozen=True)
class Document:
    """One of a vendor's documents about a part (`attribute def
    VendorDocument`); a field not given is empty."""

    number: str
    title: str
    revision: str
    date: str
    source: str


@dataclass(frozen=True)
class VendorPart:
    """A part def whose documents come from its vendor: its part number and
    documents, as its part def window's [Datasheet] tab gives them."""

    name: str
    kind: str  # one of VENDOR_KINDS, or FpgaPart for the top
    part_number: str = ""
    documents: tuple[Document, ...] = ()


@dataclass(frozen=True)
class DesignFacts:
    """The top part def, its device, the system sheet that holds it, and the
    parts the design uses (on that sheet or inside the top): vendor parts,
    company IP (part defs from ha.toml's [ip] paths) and synchronizers."""

    top: str
    device: str | None
    context_sheet: str | None
    vendor_parts: tuple[VendorPart, ...] = ()
    fpga: VendorPart | None = None  # the top: its part number, its device's documents
    company_ip: tuple[str, ...] = ()
    synchronizers: tuple[str, ...] = ()


@dataclass(frozen=True)
class DesignSettings:
    """What ha.toml says: the design folder (its own), the model paths, the
    top part def and the IP folders."""

    folder: Path
    paths: list[str]
    top: str
    ip_paths: list[str]
    workspace: Path | None = None  # [scaffold] workspace, where the cores are


def design_settings(config_path: str | None) -> DesignSettings:
    settings, path = config.load(config_path)
    model = settings.get("model", {})
    if path is None or not model.get("paths") or not model.get("top"):
        raise ModelError("needs ha.toml with [model] paths and top")
    return DesignSettings(
        folder=path.resolve().parent,
        paths=model["paths"],
        top=model["top"],
        ip_paths=settings.get("ip", {}).get("paths", []),
        workspace=workspace_of(settings),
    )


def workspace_of(settings: dict) -> Path | None:
    workspace = settings.get("scaffold", {}).get("workspace")
    return Path(workspace) if workspace else None


def design_facts(
    model: _JsonModel, top: str, ip_paths: list[str] | None = None
) -> DesignFacts:
    try:
        device = device_attribute(model, part_def(model, top))
    except NoTargetDevice:
        device = None
    sheet = context_sheet(model, top)
    used = used_part_defs(model, sheet or top)
    return DesignFacts(
        top=top,
        device=device,
        context_sheet=sheet,
        vendor_parts=vendor_parts(model, used),
        fpga=fpga_part(model, part_def(model, top), device),
        company_ip=company_ip(model, used, ip_paths or []),
        synchronizers=names_of_kind(model, used, "ClockDomainCrossing"),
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


def vendor_parts(model: _JsonModel, used: list[dict]) -> tuple[VendorPart, ...]:
    """Every vendor IP and board part among `used`, each once, by name:
    vendor IP first."""
    found = {}
    for definition in used:
        generals = part_generals(model, definition)
        name = definition["name"]
        for kind in VENDOR_KINDS:
            if kind in generals and name not in KIND_NAMES:
                found[name] = vendor_part(definition, kind)
                break
    return tuple(
        sorted(
            found.values(), key=lambda part: (VENDOR_KINDS.index(part.kind), part.name)
        )
    )


def fpga_part(model: _JsonModel, fpga: dict, device: str | None) -> VendorPart:
    """The FPGA: its own part number (the ordering code the design chose),
    and its device's documents, from the library (the device's own, after
    its family's)."""
    own = vendor_part(fpga, "FpgaPart")
    documents = device_documents(model, device) if device else ()
    return VendorPart(own.name, own.kind, own.part_number, documents)


def part_number_problem(part_number: str, device: str | None) -> str | None:
    """What is wrong with the FPGA's part number (the ordering code Vivado
    builds for, the user, 2026-12-20), if anything: none yet, or one that is
    not the device's (xc7a35ticsg324-1L is an XC7A35T). HA keeps no list of
    packages and grades: the vendor's tool knows every valid code."""
    if not part_number:
        return "no part number yet (the device's ordering code)"
    if device and not part_number.lower().startswith(device.lower()):
        return f"part number {part_number} is not a {device}"
    return None


def device_documents(model: _JsonModel, device: str) -> tuple[Document, ...]:
    found: list[Document] = []
    for name in reversed(generals(model, device)):
        definition = attribute_def(model, name) or {}
        found += vendor_part(definition, "device").documents
    return tuple(found)


def vendor_part(definition: dict, kind: str) -> VendorPart:
    values = definition.get("redefines") or {}
    return VendorPart(
        name=definition["name"],
        kind=kind,
        part_number=str(values.get("partNumber") or ""),
        documents=tuple(
            document_of(attribute)
            for attribute in definition.get("attributes", [])
            if unqualified(attribute.get("type") or "") == "VendorDocument"
        ),
    )


def document_of(attribute: dict) -> Document:
    values = attribute.get("redefines") or {}
    return Document(*(str(values.get(field) or "") for field in DOCUMENT_FIELDS))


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


def company_ip(model: _JsonModel, used: list[dict], ip_paths: list[str]) -> tuple:
    """The names of the part defs among `used` that come from an IP folder."""
    folders = [Path(folder).resolve() for folder in ip_paths]
    names = [
        definition["name"]
        for definition in used
        if is_in_any(model.entry_of(definition).file, folders)
    ]
    return tuple(sorted(names, key=str.lower))


def is_in_any(file, folders: list[Path]) -> bool:
    return any(Path(file).resolve().is_relative_to(folder) for folder in folders)


def names_of_kind(model: _JsonModel, used: list[dict], kind: str) -> tuple:
    """The names of the part defs among `used` that are a `kind`."""
    return tuple(
        sorted(
            definition["name"]
            for definition in used
            if kind in part_generals(model, definition) and definition["name"] != kind
        )
    )

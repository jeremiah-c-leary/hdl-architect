"""Create System Model: the FPGA in its system, the hardware it talks to,
and the standards and documents of both."""

from __future__ import annotations

from hdl_architect.core.interface_standard_ops import document_gaps
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule

STEP = "create-system-model"
UNSAID = {"standardName": "standard", "fixed": "Fixed"}
DOCUMENT_FIELDS = ("number", "title", "revision", "date")


@rule(
    id="system_001",
    title="A system part def holds the FPGA",
    step=STEP,
    checks="that a part def specializing SystemPart has the FPGA as a part.",
    why="the system sheet is where the FPGA meets the hardware it talks to; "
    "the interfaces (4.3) and the SDD's context diagram come from it.",
    fix="`ha new` makes one; or add a SystemPart part def holding the FPGA "
    "and draw it in HA 2.",
)
def system_holds_the_fpga(design: Design) -> Checked:
    if design.facts.context_sheet:
        return Checked(1)
    return counted([Finding(design.top, "no system part def holds it")], 1)


@rule(
    id="standard_001",
    title="Every FPGA interface says its standard and whether it is Fixed",
    step=STEP,
    checks="each FPGA port's interface (the hardware part's port first, it "
    "owns the interface; else the FPGA port) for an interface standard and "
    "its Fixed setting.",
    why="the SDD's 4.3 lists each interface's type and whether it can change.",
    fix="the port's Properties… (pick a standard, tick Fixed), or `ha op "
    "set_interface_standard def=DEF port=PORT standard=NAME fixed=true`.",
)
def interfaces_say_their_standard(design: Design) -> Checked:
    owners: dict[str, dict] = {}
    for row in design.interface_rows:
        owners.setdefault(f"{row.owner}.{row.owner_port}", row.standard)
    found = [
        Finding(owner, f"no {' and no '.join(missing)} yet")
        for owner, standard in owners.items()
        if (missing := [label for key, label in UNSAID.items() if key not in standard])
    ]
    return counted(found, len(owners))


@rule(
    id="standard_002",
    title="Every interface standard's document is complete",
    step=STEP,
    checks="each interface standard that names a document for its number, "
    "title, revision and date.",
    why="the SDD's 2.2 lists the industry documents the interfaces follow.",
    fix="the Package window's [Standards] tab, or [Edit NAME…] in a port's "
    "Properties….",
)
def standards_are_complete(design: Design) -> Checked:
    documents: dict[str, list[str]] = {}
    for row in design.interface_rows:
        standard = row.standard
        if standard.get("documentNumber") or standard.get("title"):
            documents.setdefault(standard_label(row), document_gaps(standard))
    found = [
        Finding(name, f"no {', no '.join(gaps)} yet")
        for name, gaps in documents.items()
        if gaps
    ]
    return counted(found, len(documents))


def standard_label(row) -> str:
    name = row.standard.get("name")
    if name is None:  # an old port's own fields
        return f"{row.owner}.{row.owner_port}'s standard"
    return name


@rule(
    id="vendor_001",
    title="Every vendor part has its documents",
    step=STEP,
    checks="the FPGA's device, each vendor IP and each hardware part for "
    "vendor documents with a number, title, revision and date.",
    why="the SDD's 2.3 lists the vendor documents the design depends on.",
    fix="the part def window's [Datasheet] tab; the FPGA's device documents "
    "are in HA's device library.",
)
def vendor_parts_have_documents(design: Design) -> Checked:
    facts = design.facts
    parts = ([facts.fpga] if facts.fpga else []) + list(facts.vendor_parts)
    found = [
        Finding(part.name, problem)
        for part in parts
        if (problem := document_problem(part, facts.device))
    ]
    return counted(found, len(parts))


def document_problem(part, device: str | None) -> str:
    if not part.documents and part.kind == "FpgaPart":
        return f"its device ({device or 'none chosen'}) has no documents yet"
    if not part.documents:
        return "no vendor documents yet"
    gaps = sorted(
        {name for document in part.documents for name in missing_fields(document)},
        key=DOCUMENT_FIELDS.index,
    )
    return f"a document has no {', no '.join(gaps)}" if gaps else ""


def missing_fields(document) -> list[str]:
    return [name for name in DOCUMENT_FIELDS if not getattr(document, name)]

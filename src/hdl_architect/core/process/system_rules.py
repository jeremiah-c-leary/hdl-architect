"""Create System Model: the FPGA in its system, the hardware it talks to,
and the standards and documents of both."""

from __future__ import annotations

from hdl_architect.core.cdc import port_id
from hdl_architect.core.interface_standard_ops import (
    DOCUMENT_LABELS,
    UNKNOWN,
    document_gaps,
)
from hdl_architect.core.ops import short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.resources import part_def, part_generals

STEP = "create-system-model"
NO_SYSTEM_SHEET = "no system part def holds the FPGA yet (system_001)"
UNSAID = {"standardName": "protocol standard", "fixed": "Fixed"}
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


class SystemSheet:
    """The system sheet's FPGA part usage, HW part usages and wires. HW
    parts inside a HW assembly count too, by their path
    (`AlarmInputs.ALARM0`): a wire reaches the FPGA through the assembly's
    edge ports (the user, 2026-12-28)."""

    def __init__(self, design: Design):
        self.model = design.model
        self.definition = part_def(self.model, design.facts.context_sheet)
        parts = self.definition.get("parts", [])
        self.fpga = next(
            (part["name"] for part in parts if short(part["type"]) == design.top), ""
        )
        self.wires = wires_of(self.definition)
        self.reached: dict[str, bool] = {}
        self.hw_defs_found: set[str] = set()
        self.walk(self.definition, "", self.to_fpga)
        self.hw_parts = list(self.reached)
        self.hw_defs = sorted(self.hw_defs_found)

    def to_fpga(self, end: str) -> bool:
        return "." in end and end.split(".")[0] == self.fpga

    def walk(self, sheet: dict, prefix: str, reaches) -> None:
        """Every HW part on `sheet` and in the assemblies on it; `reaches`
        says whether a wire end on `sheet` leads to the FPGA."""
        wires = wires_of(sheet)
        for part in sheet.get("parts", []):
            definition = part_def(self.model, short(part["type"]))
            kinds = part_generals(self.model, definition)
            ports = ports_reaching(wires, part["name"], reaches)
            if "HwPart" in kinds:
                self.reached[prefix + part["name"]] = bool(ports)
                self.hw_defs_found.add(definition["name"])
            elif "HwAssembly" in kinds:
                inner = prefix + part["name"] + "."
                self.walk(definition, inner, edge_reaches(ports))

    def ports_wired(self, part: str) -> set[str]:
        """The ports of part usage `part` a wire ends on."""
        return {
            end.split(".")[1]
            for ends in self.wires
            for end in ends
            if end.split(".")[0] == part and "." in end
        }

    def wired_to_fpga(self, part: str) -> bool:
        return self.reached.get(part, False)


def wires_of(sheet: dict) -> list[list[str]]:
    """The ends of every connection and binding on a sheet."""
    wires = sheet.get("connections", []) + sheet.get("bindings", [])
    return [wire.get("ends", []) for wire in wires]


def ports_reaching(wires: list, part: str, reaches) -> set[str]:
    """The ports of part usage `part` on a wire with an end that `reaches`."""
    found = set()
    for ends in wires:
        mine = [end for end in ends if end.startswith(part + ".")]
        if mine and any(reaches(end) for end in ends if end not in mine):
            found |= {end.split(".", 1)[1] for end in mine}
    return found


def edge_reaches(ports: set[str]):
    """Inside an assembly: an end reaches the FPGA when it is one of these
    edge ports (written bare, without a part)."""
    return lambda end: "." not in end and end in ports


@rule(
    id="system_002",
    title="Every FPGA port is connected on the system sheet",
    step=STEP,
    checks="each port of the FPGA part def for a wire on the system sheet "
    "(to a HW part, usually); an FPGA with no ports yet is a finding.",
    why="an FPGA port no hardware is connected to has no interface in the "
    "SDD (4.3), and no pin.",
    fix="open the system sheet in HA 2 and wire the FPGA's port to the "
    "hardware it talks to, or `ha connect --sheet SYSTEM FPGA.PORT PART.PORT` "
    "(a clock or reset: `ha op assign_net`).",
    go="sheet",
)
def fpga_ports_are_connected(design: Design) -> Checked:
    if not design.facts.context_sheet:
        return Checked(0, blocked=NO_SYSTEM_SHEET)
    sheet = SystemSheet(design)
    wired = sheet.ports_wired(sheet.fpga)
    ports = [
        port_id(port) for port in part_def(design.model, design.top).get("ports", [])
    ]
    if not ports:
        return nothing_yet(design.top, "no ports yet", sheet)
    found = [
        Finding(
            f"{design.top}.{port}",
            "not connected on the system sheet",
            {"sheet": sheet.definition["name"], "part": sheet.fpga},
        )
        for port in ports
        if port not in wired
    ]
    return counted(found, len(ports))


def nothing_yet(element: str, detail: str, sheet: SystemSheet) -> Checked:
    """An empty system passes nothing: one finding, until there is something
    to check (the button LED trial, 2026-12-19)."""
    target = {"sheet": sheet.definition["name"]}
    return counted([Finding(element, detail, target)], 1)


@rule(
    id="system_003",
    title="Every HW part connects to the FPGA",
    step=STEP,
    checks="each HW part usage on the system sheet, and in the HW assemblies "
    "on it, for a wire to the FPGA (through the assembly's edge ports); a "
    "system sheet with no HW parts yet is a finding.",
    why="the system sheet shows the hardware the FPGA talks to: a part not "
    "wired to it says nothing about the FPGA's interfaces.",
    fix="wire one of its ports to the FPGA on the system sheet (`ha connect "
    "--sheet SYSTEM PART.PORT FPGA.PORT`), or delete it from the sheet "
    "(`ha delete-part SYSTEM.PART`).",
    go="sheet",
)
def hw_parts_connect_to_the_fpga(design: Design) -> Checked:
    if not design.facts.context_sheet:
        return Checked(0, blocked=NO_SYSTEM_SHEET)
    sheet = SystemSheet(design)
    if not sheet.hw_parts:
        return nothing_yet(sheet.definition["name"], "no HW parts yet", sheet)
    found = [
        Finding(
            f"{sheet.definition['name']}.{part}",
            "not wired to the FPGA",
            {"sheet": sheet.definition["name"], "part": part},
        )
        for part in sheet.hw_parts
        if not sheet.wired_to_fpga(part)
    ]
    return counted(found, len(sheet.hw_parts))


@rule(
    id="description_002",
    title="Every HW part def has a description",
    step=STEP,
    checks="the part def of each HW part on the system sheet for a "
    "description (its doc).",
    why="the system sheet is the FPGA's context: a reader learns what each "
    "part around the FPGA is and does there.",
    fix="the part def window's [Part def] tab, Description, or `ha op set_doc "
    "def=DEF text=TEXT`.",
    go="part-def/partDef",
)
def hw_part_defs_are_described(design: Design) -> Checked:
    if not design.facts.context_sheet:
        return Checked(0, blocked=NO_SYSTEM_SHEET)
    hw_defs = SystemSheet(design).hw_defs
    found = [
        Finding(name, "no description yet", {"def": name})
        for name in hw_defs
        if not (part_def(design.model, name).get("doc") or "").strip()
    ]
    return counted(found, len(hw_defs))


@rule(
    id="standard_001",
    title="Every FPGA interface says its protocol standard and whether it is " "Fixed",
    step=STEP,
    checks="each FPGA port's interface (the hardware part's port first, it "
    "owns the interface; through a HW assembly, the HW part inside; else the "
    "FPGA port) for a protocol standard (Unknown "
    "counts: it was picked) and its Fixed setting.",
    why="the SDD's 4.3 lists each interface's type and whether it can change.",
    fix="the port's Properties… (pick a protocol standard, or Unknown; tick "
    "Fixed), or `ha op set_interface_standard def=DEF port=PORT "
    "standard=NAME fixed=true` (standard=UnknownProtocol: not found out yet).",
    go="properties",
)
def interfaces_say_their_standard(design: Design) -> Checked:
    owners: dict[str, object] = {}
    for row in design.interface_rows:
        owners.setdefault(f"{row.owner}.{row.owner_port}", row)
    found = [
        Finding(
            owner,
            f"no {' and no '.join(missing)} yet",
            {"def": row.owner, "port": row.owner_port},
        )
        for owner, row in owners.items()
        if (
            missing := [
                label for key, label in UNSAID.items() if key not in row.standard
            ]
        )
    ]
    return counted(found, len(owners))


@rule(
    id="standard_002",
    title="Every protocol standard's document is complete",
    step=STEP,
    checks="each protocol standard an FPGA interface uses (not Unknown) for "
    "its document: number, title, revision and date.",
    why="the SDD's 2.2 lists the industry documents the interfaces follow.",
    fix="the Package window's [Standards] tab, or [Edit NAME…] in a port's "
    "Properties…, or `ha op define_interface_standard top=TOP name=NAME "
    "documentNumber=... title=... revision=... date=...`.",
    go="package",
)
def standards_are_complete(design: Design) -> Checked:
    documents: dict[str, list[str]] = {}
    for row in design.interface_rows:
        standard = row.standard
        if standard.get("name") == UNKNOWN:
            continue
        if standard.get("name") or standard.get("standardName"):
            documents.setdefault(standard_label(row), labelled_gaps(standard))
    found = [
        Finding(name, f"no {', no '.join(gaps)} yet", {"name": name})
        for name, gaps in documents.items()
        if gaps
    ]
    return counted(found, len(documents))


def labelled_gaps(standard: dict) -> list[str]:
    return [DOCUMENT_LABELS[name] for name in document_gaps(standard)]


def standard_label(row) -> str:
    name = row.standard.get("name")
    if name is None:  # an old port's own fields
        return f"{row.owner}.{row.owner_port}'s standard"
    return name


@rule(
    id="vendor_001",
    title="Every vendor part has its documents",
    step=STEP,
    checks="each vendor IP and each hardware part for vendor documents with "
    "a number, title, revision and date (the FPGA's device: device_003).",
    why="the SDD's 2.3 lists the vendor documents the design depends on.",
    fix="the part def window's [Datasheet] tab, or `ha op set_vendor_document "
    "def=DEF values='{...}'` (a new document; name=document_2 ... changes "
    "one it has).",
    go="part-def/datasheet",
)
def vendor_parts_have_documents(design: Design) -> Checked:
    """The FPGA's device documents are device_003's, in Select FPGA Device:
    the device is chosen there (the button LED trial, 2026-12-20, D1)."""
    facts = design.facts
    parts = [part for part in facts.vendor_parts if part.kind != "FpgaPart"]
    found = [
        Finding(part.name, problem, {"def": part.name})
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

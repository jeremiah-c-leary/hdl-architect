"""2.3 Vendor documents, written by `ha gen sdd` on every run (the user,
2026-12-14) from the part numbers and documents the model holds (each part
def window's [Datasheet] tab; core/vendor_document_ops.py): the FPGA's
device first, then each vendor IP, then each board part. A document two
parts share is listed once. A part with no documents yet gets a TBD row and
a warning, so the table never hides what is missing.
"""

from __future__ import annotations

from hdl_architect.sdd.facts import DesignFacts, Document, VendorPart

COLUMNS = ("Number", "Title", "Revision", "Date", "Source")
TO_BE_DECIDED = "TBD"


def vendor_table(facts: DesignFacts) -> tuple[str, list[str]]:
    """The table, as Markdown, and no problems: what its documents miss is
    the rule vendor_001's."""
    rows: list[tuple[str, ...]] = []
    for part in parts_in_order(facts):
        for row in rows_of(part, facts):
            if row not in rows:
                rows.append(row)
    return table(rows), []


def parts_in_order(facts: DesignFacts) -> list[VendorPart]:
    parts = list(facts.vendor_parts)
    if facts.fpga is not None:
        parts.insert(0, facts.fpga)
    return parts


def rows_of(part: VendorPart, facts: DesignFacts) -> list[tuple[str, ...]]:
    if not part.documents:
        return [missing_row(part, facts)]
    return [row_of(document) for document in part.documents]


def missing_row(part: VendorPart, facts: DesignFacts) -> tuple[str, ...]:
    """A TBD row naming the part (the FPGA by its device)."""
    name = facts.device if part.kind == "FpgaPart" and facts.device else part.name
    if part.part_number and part.part_number != name:
        name = f"{name} ({part.part_number})"
    kind = "product guide" if part.kind == "VendorIp" else "data sheet"
    return (TO_BE_DECIDED, f"{name} {kind}", TO_BE_DECIDED, TO_BE_DECIDED, "")


def row_of(document: Document) -> tuple[str, ...]:
    return (
        document.number or TO_BE_DECIDED,
        document.title or TO_BE_DECIDED,
        document.revision or TO_BE_DECIDED,
        document.date or TO_BE_DECIDED,
        document.source,
    )


def table(rows: list[tuple[str, ...]]) -> str:
    lines = [row_line(COLUMNS), row_line(tuple("---" for _ in COLUMNS))]
    lines += [row_line(tuple(escaped(cell) for cell in row)) for row in rows]
    return "\n".join(lines)


def row_line(cells: tuple[str, ...]) -> str:
    return "| " + " | ".join(cells) + " |"


def escaped(cell: str) -> str:
    """A cell's text, with the characters a pipe table cares about escaped."""
    return cell.replace("\\", "\\\\").replace("|", "\\|")

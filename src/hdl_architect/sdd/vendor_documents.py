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
WHERE = "its part def window's [Datasheet] tab"
FROM_LIBRARY = "the device library (HA's standard library: an admin adds them)"
REQUIRED = ("number", "title", "revision", "date")


def vendor_table(facts: DesignFacts) -> tuple[str, list[str]]:
    """The table, as Markdown, and what is missing from it."""
    rows: list[tuple[str, ...]] = []
    problems: list[str] = []
    for part in parts_in_order(facts):
        for row in rows_of(part, facts, problems):
            if row not in rows:
                rows.append(row)
    return table(rows), problems


def parts_in_order(facts: DesignFacts) -> list[VendorPart]:
    parts = list(facts.vendor_parts)
    if facts.fpga is not None:
        parts.insert(0, facts.fpga)
    return parts


def rows_of(
    part: VendorPart, facts: DesignFacts, problems: list[str]
) -> list[tuple[str, ...]]:
    if not part.documents:
        if part.kind == "FpgaPart":
            device = facts.device or "no device chosen"
            problems.append(
                f"2.3: {part.name}'s device ({device}) has no documents in "
                f"{FROM_LIBRARY}"
            )
        else:
            problems.append(f"2.3: {part.name} has no vendor documents yet ({WHERE})")
        return [missing_row(part, facts)]
    for document in part.documents:
        problems += gaps_of(part, document)
    return [row_of(document) for document in part.documents]


def missing_row(part: VendorPart, facts: DesignFacts) -> tuple[str, ...]:
    """A TBD row naming the part (the FPGA by its device)."""
    name = facts.device if part.kind == "FpgaPart" and facts.device else part.name
    if part.part_number and part.part_number != name:
        name = f"{name} ({part.part_number})"
    kind = "product guide" if part.kind == "VendorIp" else "data sheet"
    return (TO_BE_DECIDED, f"{name} {kind}", TO_BE_DECIDED, TO_BE_DECIDED, "")


def gaps_of(part: VendorPart, document: Document) -> list[str]:
    """A document without its number, title, revision or date. (No source
    is allowed: a Government document needs none.)"""
    named = document.title or document.number or "a document"
    missing = [field for field in REQUIRED if not getattr(document, field)]
    if not missing:
        return []
    return [f"2.3: {part.name}'s {named} has no {', '.join(missing)} ({WHERE})"]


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

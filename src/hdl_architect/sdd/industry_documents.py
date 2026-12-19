"""2.2 Industry documents: the writer's text, then a table HA writes on
every run of the industry standards the FPGA's interfaces follow (the
document of each standard a port picks: core/interface_standard_ops.py; the
user, 2026-12-15 and 2026-12-17). The standards come in 4.3's order; one two interfaces
share is listed once. An interface standard with no document (only its
short name) adds no row.
"""

from __future__ import annotations

from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.interfaces import InterfaceSection, Row
from hdl_architect.sdd.vendor_documents import TO_BE_DECIDED, table

FIELDS = ("documentNumber", "title", "revision", "date", "source")
CAPTION = "The industry standards of {top}'s interfaces (4.3)."


def industry_table(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """The table (nothing when no interface names a standard document), and
    no problems: a document's gaps are the rule standard_002's."""
    rows: list[tuple[str, ...]] = []
    for interface in InterfaceSection(model, top).rows():
        row = document_row(interface)
        if row is not None and row not in rows:
            rows.append(row)
    if not rows:
        return "", []
    return table(rows) + "\n\n: " + CAPTION.format(top=top), []


def document_row(interface: Row) -> tuple[str, ...] | None:
    standard = interface.standard
    if not (standard.get("documentNumber") or standard.get("title")):
        return None
    cells = [standard.get(name, "") for name in FIELDS]
    return tuple(cell or TO_BE_DECIDED for cell in cells[:-1]) + (cells[-1],)

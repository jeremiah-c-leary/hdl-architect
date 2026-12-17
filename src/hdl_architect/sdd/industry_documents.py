"""2.2 Industry documents: the writer's text, then a table HA writes on
every run of the industry standards the FPGA's interfaces follow (the
document of each standard a port picks: core/interface_standard_ops.py; the
user, 2026-12-15 and 2026-12-17). The standards come in 4.3's order; one two interfaces
share is listed once. An interface standard with no document (only its
short name) adds no row.
"""

from __future__ import annotations

from hdl_architect.core.interface_standard_ops import document_gaps
from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.interfaces import InterfaceSection, Row
from hdl_architect.sdd.vendor_documents import TO_BE_DECIDED, table

SECTION = "2.2"
FIELDS = ("documentNumber", "title", "revision", "date", "source")
CAPTION = "The industry standards of {top}'s interfaces (4.3)."


def industry_table(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """The table (nothing when no interface names a standard document), and
    what its documents are missing."""
    rows: list[tuple[str, ...]] = []
    problems: list[str] = []
    for interface in InterfaceSection(model, top).rows():
        row = document_row(interface)
        if row is None or row in rows:
            continue
        rows.append(row)
        problems += gaps_of(interface, top)
    if not rows:
        return "", problems
    return table(rows) + "\n\n: " + CAPTION.format(top=top), problems


def document_row(interface: Row) -> tuple[str, ...] | None:
    standard = interface.standard
    if not (standard.get("documentNumber") or standard.get("title")):
        return None
    cells = [standard.get(name, "") for name in FIELDS]
    return tuple(cell or TO_BE_DECIDED for cell in cells[:-1]) + (cells[-1],)


def gaps_of(interface: Row, top: str) -> list[str]:
    """A standard's document without its number, title, revision or date.
    (No source is allowed, as for a vendor's document.)"""
    standard = interface.standard
    missing = document_gaps(standard)
    if not missing:
        return []
    name = standard.get("name")
    if name is None:  # an old port's own fields: 4.3 says to migrate it
        where = f"{interface.owner}.{interface.owner_port}'s standard"
        fix = f"migrate it: ha op migrate_interface_standards top={top}"
    else:
        where = f"standard {name}"
        fix = f"[Edit {name}…] in a port's Properties…"
    return [f"{SECTION}: {where} has no {', '.join(missing)} ({fix})"]

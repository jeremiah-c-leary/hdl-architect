"""2.2 Industry documents: the writer's text, then a table HA writes on
every run of the industry standards the FPGA's interfaces follow (each
port's `@InterfaceStandard` document: core/interface_standard_ops.py; the
user, 2026-12-15). The standards come in 4.3's order; one two interfaces
share is listed once. An interface standard with no document (only its
short name) adds no row.
"""

from __future__ import annotations

from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.interfaces import InterfaceSection, Row
from hdl_architect.sdd.vendor_documents import TO_BE_DECIDED, table

SECTION = "2.2"
FIELDS = ("documentNumber", "title", "revision", "date", "source")
REQUIRED = ("documentNumber", "title", "revision", "date")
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
        problems += gaps_of(interface)
    if not rows:
        return "", problems
    return table(rows) + "\n\n: " + CAPTION.format(top=top), problems


def document_row(interface: Row) -> tuple[str, ...] | None:
    standard = interface.standard
    if not (standard.get("documentNumber") or standard.get("title")):
        return None
    cells = [standard.get(name, "") for name in FIELDS]
    return tuple(cell or TO_BE_DECIDED for cell in cells[:-1]) + (cells[-1],)


def gaps_of(interface: Row) -> list[str]:
    """A standard's document without its number, title, revision or date.
    (No source is allowed, as for a vendor's document.)"""
    standard = interface.standard
    missing = [name for name in REQUIRED if not standard.get(name)]
    if not missing:
        return []
    named = standard.get("title") or standard.get("documentNumber")
    where = f"{interface.owner}.{interface.owner_port}"
    return [
        f"{SECTION}: {where}'s standard {named} has no {', '.join(missing)} "
        f"(ha op set_interface_standard def={interface.owner} "
        f"port={interface.owner_port})"
    ]

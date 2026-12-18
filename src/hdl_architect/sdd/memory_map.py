"""Section 4.1's Memory map (the user, 2026-12-18, memory_maps-structure.md
Decided 1): one table per memory map, from its root (a processor's or a
bridge's manager port), each block at its address. A crossbar's blocks are
indented under it, as `ha report addresses` shows them:

    Memory map FPD_CSR_2: from PS.FPD_CSR_2, at 0xB000_0000.

    | Address                  | Size   | Part usage                 |
    | 0xB000_0000              | —      | ESC_WATCHDOG_DISCRETS_XBAR |
    | 0xB000_0000..0xB000_FFFF | 64 KiB |     DISCRETES              |

No Part def column (the user, 2026-12-18): the part usage says where the
block is; its 5.x says what it is.

The facts are the address report's (core/addresses.py); the registers in
each block are its 5.x's.
"""

from __future__ import annotations

from hdl_architect.core.addresses import (
    Block,
    MemoryMap,
    address_report_of,
    address_text,
    size_text,
    span_text,
)
from hdl_architect.core.model import _JsonModel
from hdl_architect.sdd.markdown import escaped

MAP_TABLE = "MapTable"  # full width, heading row shaded (word.py's MAP_TABLE)
LEAD = (
    "The memory maps of {top}: one per root (the manager port software "
    "reaches the FPGA through), each block at its address. A crossbar's "
    "blocks are indented under it. Each block's registers are in its "
    "paragraph of section 5."
)
NO_MAPS = (
    "The {top} has no memory map: no part has a memory map root (a manager "
    "port whose port def specializes MemoryMapRoot)."
)
HEADING = "| Address | Size | Part usage |"
DASHES = "|---|---|---|"
INDENT = "\u00a0" * 4  # a no-break space survives Markdown and Word
NO_SIZE = "—"
NOT_WIRED = "*its port is not wired to anything*"


def memory_map_markdown(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """The Memory map part, and the problems."""
    report = address_report_of(model, top)
    problems = [f"4.1: memory map: {problem}" for problem in report.problems]
    parts = ["## Memory map"]
    if not report.maps:
        return "\n\n".join(parts + [NO_MAPS.format(top=escaped(top))]), problems
    parts.append(LEAD.format(top=escaped(top)))
    for memory_map in report.maps:
        parts += map_parts(memory_map, top)
    return "\n\n".join(parts), problems


def map_parts(memory_map: MemoryMap, top: str) -> list[str]:
    """Its lead line and its table."""
    root = relative(memory_map.root, top)
    lead = (
        f"**{escaped(memory_map.name)}**: from {escaped(root)}, at "
        f"{address_text(memory_map.base)}."
    )
    if memory_map.top is None:
        return [lead, NOT_WIRED]
    rows = block_rows(memory_map.top, top, depth=0)
    caption = (
        f": Memory map {escaped(memory_map.name)}. " f'{{custom-style="{MAP_TABLE}"}}'
    )
    return [lead, "\n".join([HEADING, DASHES, *rows]), caption]


def block_rows(block: Block, top: str, depth: int) -> list[str]:
    """The block's row, then its children's, one level further in."""
    rows = [block_row(block, top, depth)]
    for child in block.children:
        rows += block_rows(child, top, depth + 1)
    return rows


def block_row(block: Block, top: str, depth: int) -> str:
    path = INDENT * depth + escaped(relative(block.path, top))
    return f"| {where(block)} | {size_of(block)} | {path} |"


def where(block: Block) -> str:
    if block.size is None:
        return address_text(block.base)
    return span_text(block)


def size_of(block: Block) -> str:
    return NO_SIZE if block.size is None else size_text(block.size)


def relative(path: str, top: str) -> str:
    """A path from the FPGA: "DroneControlFPGA.PS.csr" -> "PS.csr"."""
    prefix = f"{top}."
    return path[len(prefix) :] if path.startswith(prefix) else path

"""Memory Map: every register-bearing part reached by a memory map through
a window, and the windows fitting together."""

from __future__ import annotations

from hdl_architect.core.addresses import (
    REGISTERS,
    AddressReport,
    Block,
    address_report_of,
)
from hdl_architect.core.model import ModelError
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import (
    Checked,
    Finding,
    counted,
    not_applicable,
    rule,
)

STEP = "memory-map"
FIX = "HA 2's [Memory map]: set each window's offset and size."


def report_of(design: Design) -> AddressReport:
    return address_report_of(design.model, design.top)


def blocks_of(report: AddressReport) -> list[Block]:
    """Every block of every memory map, depth first."""
    found: list[Block] = []
    pending = [memory_map.top for memory_map in report.maps if memory_map.top]
    while pending:
        block = pending.pop()
        found.append(block)
        pending += block.children
    return found


def windowed(report: AddressReport) -> list[Block]:
    """The blocks reached through a crossbar's window that is set."""
    return [
        block
        for block in blocks_of(report)
        if block.via is not None and block.window_set and block.size is not None
    ]


def checked_report(design: Design):
    try:
        return report_of(design), ""
    except ModelError as error:
        return None, str(error)


NO_REGISTERS = "no part has registers (a subordinate bus port)"


def report_or_result(design: Design) -> tuple[AddressReport | None, Checked | None]:
    """The address report; or, instead, the result when it cannot be made
    (blocked) or there is nothing to check (no part has registers: the
    button LED trial, 2026-12-20, saw Memory Map ✓ with nothing in it)."""
    report, error = checked_report(design)
    if report is None:
        return None, Checked(0, blocked=error)
    if not has_registers(report):
        return None, not_applicable(NO_REGISTERS)
    return report, None


def has_registers(report: AddressReport) -> bool:
    if report.unreached:
        return True
    return any(block.role == REGISTERS for block in blocks_of(report))


@rule(
    id="address_001",
    title="Every register-bearing part has a window in a memory map",
    step=STEP,
    checks="each part with registers (a subordinate bus port) for a memory "
    "map reaching it, through a window that is set.",
    why="software reaches registers by address: the generated .rdl and the "
    "SDD's memory map need every block's window.",
    fix="wire its bus port to a crossbar or a root; then " + FIX,
    go="memory-map",
)
def register_parts_have_windows(design: Design) -> Checked:
    report, result = report_or_result(design)
    if result:
        return result
    registers = [block for block in blocks_of(report) if block.role == REGISTERS]
    found = [
        Finding(path, "no memory map reaches it", {"name": path})
        for path in report.unreached
    ]
    found += [
        Finding(block.path, "its window is not set yet", {"name": block.path})
        for block in registers
        if not block.window_set
    ]
    return counted(found, len(registers) + len(report.unreached))


@rule(
    id="address_002",
    title="No two windows overlap",
    step=STEP,
    checks="the windows of each crossbar against each other.",
    why="two blocks at one address: software would reach the wrong one.",
    fix=FIX,
    go="memory-map",
)
def windows_do_not_overlap(design: Design) -> Checked:
    report, result = report_or_result(design)
    if result:
        return result
    overlapping: dict[str, str] = {}
    for first, second in report.overlaps:
        overlapping.setdefault(first, f"overlaps {second}")
        overlapping.setdefault(second, f"overlaps {first}")
    found = [Finding(path, text, {"name": path}) for path, text in overlapping.items()]
    return counted(found, len(windowed(report)))


@rule(
    id="address_003",
    title="Every window fits inside its crossbar's",
    step=STEP,
    checks="each window against the window of the crossbar it is in.",
    why="a window past its crossbar's own cannot be reached.",
    fix=FIX,
    go="memory-map",
)
def windows_fit(design: Design) -> Checked:
    report, result = report_or_result(design)
    if result:
        return result
    found = [
        Finding(path, "its window ends outside its crossbar's", {"name": path})
        for path in dict.fromkeys(report.outside)
    ]
    return counted(found, len(windowed(report)))

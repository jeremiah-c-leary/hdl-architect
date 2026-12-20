"""Estimate and Select FPGA Device: a starting device chosen and every leaf
estimated in its family's resources (Estimate); the design fitting the device
within its margins, and the device's documents (Select FPGA Device)."""

from __future__ import annotations

from hdl_architect.core.design_facts import part_number_problem
from hdl_architect.core.model import ModelError
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.process.structure_rules import subsystems_are_broken_down
from hdl_architect.core.process.system_rules import document_problem
from hdl_architect.core.resources import (
    ESTIMATED,
    NOT_ESTIMATED,
    NoTargetDevice,
    ResourceReport,
    leaves,
    part_def,
    target_of,
    unqualified,
    walk_report,
)

NO_DEVICE = "no target device yet (device_001)"
# An FPGA or subsystem with no parts has nothing to estimate yet (the user,
# 2026-12-20: Estimate is not green on an empty FPGA; it waits for part_001).
NOT_BROKEN_DOWN = "the FPGA is not broken down into parts yet (part_001)"


def report_of(design: Design) -> ResourceReport | None:
    """The resource roll-up on the target device; None without one."""
    top = part_def(design.model, design.top)
    try:
        target = target_of(design.model, top)
    except NoTargetDevice:
        return None
    return walk_report(design.model, top, target)


@rule(
    id="estimate_001",
    title="Every leaf has an estimate",
    step="estimate",
    checks="each leaf part usage for an estimate in the target device's "
    "family (its resources: LUTs, flip-flops, ...), once the FPGA is "
    "broken down (part_001).",
    why="the FPGA's resources are the sum of its leaves': a leaf without an "
    "estimate counts as nothing, and the device may not fit.",
    fix="the part def window's [Attributes] tab, the estimate, or `ha op "
    'set_estimate def=DEF family=FAMILY values=\'{"lut": N, "ff": N}\'` '
    "(set_device names the family). Estimates are made outside HA; HA "
    "stores the counts and adds them up.",
    go="part-def/attributes",
)
def leaves_are_estimated(design: Design) -> Checked:
    try:
        report = report_of(design)
    except ModelError as error:
        return Checked(0, blocked=str(error))
    if report is None:
        return Checked(0, blocked=NO_DEVICE)
    if subsystems_are_broken_down(design).findings:
        return Checked(0, blocked=NOT_BROKEN_DOWN)
    blocks = [
        block
        for block in leaves(report.top)
        if block.status in (ESTIMATED, NOT_ESTIMATED)
    ]
    found = [
        Finding(block.path, "no estimate yet", {"def": block.definition})
        for block in blocks
        if block.status == NOT_ESTIMATED
    ]
    return counted(found, len(blocks))


@rule(
    id="device_001",
    title="The FPGA has a target device",
    step="estimate",
    checks="the FPGA part def for a target device from HA's device library: "
    "a starting one; Select FPGA Device confirms it fits (device_002).",
    why="estimates are counted in the device family's resources (LUTs, "
    "flip-flops, ...), so they need a device first (the button LED trial, "
    "2026-12-20); the margins and the vendor's documents come from it too.",
    fix="[Devices…] in HA 2's banner: choose one from a family, or `ha op "
    "set_device def=FPGA device=DEVICE` (ha new --list-devices).",
)
def fpga_has_a_device(design: Design) -> Checked:
    if design.facts.device:
        return Checked(1)
    return counted([Finding(design.top, "no target device yet")], 1)


@rule(
    id="device_002",
    title="The design fits its device within the margins",
    step="select-fpga-device",
    checks="each resource the design uses against the device's capacity "
    "less its margin.",
    why="the margins keep room for changes and for timing closure.",
    fix="[Devices…]: choose a larger device (`ha op set_device def=FPGA "
    "device=DEVICE`), or reduce the design.",
)
def design_fits_the_device(design: Design) -> Checked:
    try:
        report = report_of(design)
    except ModelError as error:
        return Checked(0, blocked=str(error))
    if report is None:
        return Checked(0, blocked=NO_DEVICE)
    target = report.target
    found = [
        Finding(f"{design.top} {name}", usage_text(report, name))
        for name in report.over_capacity() + report.over_budget()
    ]
    return counted(found, len(target.resource_names))


def usage_text(report: ResourceReport, name: str) -> str:
    target = report.target
    used = report.top.used[name]
    return (
        f"uses {used} of {target.capacity[name]} "
        f"(with its margin: {target.budget(name)})"
    )


@rule(
    id="device_004",
    title="The FPGA has its device's part number",
    step="select-fpga-device",
    checks="the FPGA part def's part number: the device's ordering code "
    "(package, speed and temperature grade), starting with the device's "
    "name (xc7a35ticsg324-1L for an XC7A35T).",
    why="ha scaffold gives it to Vivado as the part to build for (the top "
    "core's synth target; the user, 2026-12-20). The device alone has no "
    "package or speed grade.",
    fix="the FPGA part def window's [Datasheet] tab, Part number, or `ha op "
    "set_part_number def=FPGA number=CODE`.",
    go="part-def/datasheet",
)
def fpga_has_a_part_number(design: Design) -> Checked:
    facts = design.facts
    if not facts.device:
        return Checked(0, blocked=NO_DEVICE)
    if facts.fpga is None:
        return Checked(0)
    problem = part_number_problem(facts.fpga.part_number, unqualified(facts.device))
    found = [Finding(facts.fpga.name, problem, {"def": facts.fpga.name})]
    return counted(found if problem else [], 1)


@rule(
    id="device_003",
    title="The FPGA's device has its documents",
    step="select-fpga-device",
    checks="the FPGA part def for its device's vendor documents (data sheet, "
    "...) with a number, title, revision and date.",
    why="the SDD's 2.3 lists the vendor documents the design depends on; the "
    "device's come with the device, chosen in Estimate (device_001).",
    fix="the FPGA part def window's [Datasheet] tab, or `ha op "
    "set_vendor_document def=FPGA values='{...}'` (name=document_2 ... "
    "changes one it has); HA's device "
    "library gives most devices theirs.",
    go="part-def/datasheet",
)
def device_has_documents(design: Design) -> Checked:
    """Moved from vendor_001 (the button LED trial, 2026-12-20, D1): the
    device is chosen after Create System Model."""
    facts = design.facts
    if not facts.device:
        return Checked(0, blocked=NO_DEVICE)
    if facts.fpga is None:
        return Checked(0)
    problem = document_problem(facts.fpga, facts.device)
    found = [Finding(facts.fpga.name, problem, {"def": facts.fpga.name})]
    return counted(found if problem else [], 1)

"""Define Resets and Clock Domain Crossing (the rules that live in HA 2's
CDC window and problem line are added with slice 2b)."""

from __future__ import annotations

from hdl_architect.core.ops import short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule


@rule(
    id="reset_002",
    title="Every reset has a reset style",
    step="define-resets",
    checks="every reset where it starts (an FPGA pin, or a leaf's reset "
    "output) for its reset style: synchronous or asynchronous.",
    why="the scaffold's skeletons and the SDD's reset table need it, and "
    "the CDC review reads it.",
    fix="the owner's part def window, [Port usages] tab, Reset style.",
)
def resets_have_a_style(design: Design) -> Checked:
    starts = design.clock_nets.starts("reset")
    found = [
        Finding(start.place.path(), f"no reset style yet ({owner_of(design, start)})")
        for start in starts
        if not isinstance(start.usage.get("redefines", {}).get("synchronous"), bool)
    ]
    return counted(found, len(starts))


def owner_of(design: Design, start) -> str:
    """Whose part def window sets it: the FPGA's for a pin, else the leaf's."""
    if start.is_pin:
        return f"{design.top}'s part def window"
    part = start.place.end.split(".", 1)[0]
    owner = short(design.clock_nets.part_type(start.place.sheet, part))
    return f"{owner}'s part def window"


@rule(
    id="cdc_005",
    title="A part taking clocks of different groups is a ClockDomainCrossing part",
    step="clock-domain-crossing",
    checks="each leaf part whose ports are synchronous to clocks of "
    "different clock groups.",
    why="such a part crosses clock domains itself: marking it says it was "
    "designed to, and the CDC review then trusts it.",
    fix="its part def window: make it specialize ClockDomainCrossing (or "
    "split it at the crossing).",
)
def crossing_parts_are_marked(design: Design) -> Checked:
    cdc = design.cdc
    found = [
        Finding(
            part["part"],
            f"takes clocks of different groups ({', '.join(part['clocks'])}) but "
            f"{part['def_name']} is not a ClockDomainCrossing part",
        )
        for part in cdc.unmarked_parts()
    ]
    leaves = {".".join(chain) for chain, _ in cdc.leaves}
    return counted(found, len(leaves))

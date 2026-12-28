"""Which part defs a sheet may hold (the user, 2026-12-28; docs/
board-level-mockup.md, E):

    the system sheet (SystemPart)      the FPGA, HW parts, HW assemblies
    a HW assembly's sheet              HW parts, HW assemblies
    the FPGA's and each subsystem's    what goes inside the FPGA

A part def's place is found from its kinds (the part defs it specializes,
directly or not), so the functions take sets of names: the editor's model
(core.ops) and the loader's (core.model) both use them. `add_part` refuses
a part the sheet may not hold; `part_002` finds the ones placed before.
"""

from __future__ import annotations

SYSTEM = "system"
FPGA = "fpga"
BOARD = "board"
INSIDE = "inside"

BOARD_KINDS = {"HwPart", "HwAssembly"}
# what each sheet, by its own place, may hold
HOLDS = {
    SYSTEM: {FPGA, BOARD},
    BOARD: {BOARD},
    FPGA: {INSIDE},
    INSIDE: {INSIDE},
}
WHAT = {
    SYSTEM: "the system part def",
    FPGA: "the FPGA",
    BOARD: "a board part",
    INSIDE: "a part for inside the FPGA",
}
WHERE = {
    SYSTEM: "nowhere: it is the top of the design",
    FPGA: "on the system sheet",
    BOARD: "on the system sheet or a HW assembly's sheet",
    INSIDE: "on the FPGA's sheet or a subsystem's",
}


def place_of(generals: set[str]) -> str:
    """Where a part def of these kinds belongs."""
    if "SystemPart" in generals:
        return SYSTEM
    if "FpgaPart" in generals:
        return FPGA
    if BOARD_KINDS & generals:
        return BOARD
    return INSIDE


def misplaced(
    sheet: str, sheet_generals: set[str], part_def: str, part_generals: set[str]
) -> str | None:
    """Why `part_def` may not go on `sheet`'s sheet; None when it may."""
    part_place = place_of(part_generals)
    if part_place in HOLDS[place_of(sheet_generals)]:
        return None
    return (
        f"{part_def} is {WHAT[part_place]}: it goes {WHERE[part_place]}, not on "
        f"{sheet}'s sheet"
    )

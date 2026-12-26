"""A crossbar's windows as its generics (the user, 2026-12-24).

A crossbar IP takes its windows as generics, by a naming convention: for each
manager port P, `G_<P>_BASE` (the window's absolute byte address) and
`G_<P>_BITS` (its size in address bits: size = 2**bits). The scaffolder sets
them where the crossbar is a part, from the memory map, so the generics, the
crossbar's .rdl and the documents come from the same windows. How the IP maps
them onto its own logic is the IP's business, not HA's.

The base is absolute: a crossbar passes the full address on, so a crossbar
behind another one decodes the whole address too.

A crossbar part def with none of these generics is left alone (its decode is
written some other way). One with some but not all of them is reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core.addresses import CROSSBAR, AddressReport, Block
from hdl_architect.core.model import Instance

# The largest value a `natural` generic can hold (VHDL's integer is 32 bits,
# signed). A base above it needs a LogicVector generic (std_logic_vector).
LARGEST_NATURAL = 2**31 - 1


def base_generic(port: str) -> str:
    return f"G_{port}_BASE"


def bits_generic(port: str) -> str:
    return f"G_{port}_BITS"


@dataclass
class WindowGenerics:
    """The generic values for each crossbar part, by where it is a part:
    (the part def it is in, its part name) -> {generic: value}."""

    values: dict[tuple[str, str], dict[str, int]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def window_generics(report: AddressReport) -> WindowGenerics:
    """Every crossbar's window generics, from the memory maps."""
    found = WindowGenerics()
    for memory_map in report.maps:
        for crossbar in crossbars_in(memory_map.top):
            add_crossbar(found, crossbar)
    return found


def crossbars_in(block: Block | None) -> list[Block]:
    """The crossbars at or below `block`, parents first."""
    if block is None or block.role != CROSSBAR:
        return []
    found = [block]
    for child in block.children:
        found += crossbars_in(child)
    return found


def add_crossbar(found: WindowGenerics, crossbar: Block) -> None:
    """One crossbar's values; a part reached twice must get the same ones
    (a subsystem used twice at two addresses cannot: its VHDL is one file)."""
    if crossbar.sheet is None or crossbar.part is None:
        return
    values = crossbar_values(crossbar)
    where = (crossbar.sheet, crossbar.part)
    earlier = found.values.get(where)
    if earlier is not None and earlier != values:
        found.problems.append(
            f"{crossbar.sheet}.{crossbar.part}: its windows are at different "
            "addresses where it is used more than once; its generics can "
            "hold only one set"
        )
        return
    found.values[where] = values


def crossbar_values(crossbar: Block) -> dict[str, int]:
    """{generic: value} for the windows set on its manager ports."""
    values: dict[str, int] = {}
    for child in crossbar.children:
        if child.via is None or child.via.offset is None or child.size is None:
            continue
        port = child.via.port
        values[base_generic(port)] = child.base
        values[bits_generic(port)] = address_bits(child.size)
    return values


def address_bits(size: int) -> int:
    """A window's size in address bits: 256 -> 8. A size that is not a power
    of two is rounded up (the address checks report it already)."""
    return max(size - 1, 0).bit_length()


# ---------------------------------------------------------------- applying


def set_window_generics(container: Instance, found: WindowGenerics) -> list[str]:
    """Set the window generics of the crossbars that are parts of `container`;
    the problems found (a crossbar with some of the generics but not all)."""
    problems = []
    for child in container.children:
        values = found.values.get((container.definition, child.name))
        if values is None:
            continue
        problems += apply_values(container, child, values)
    return problems


def apply_values(container: Instance, child: Instance, values: dict) -> list[str]:
    """The values onto `child`'s generics; none of them declared: left alone
    (a crossbar without window generics, so no base is too large for one)."""
    missing = [name for name in values if name not in child.generics]
    if len(missing) == len(values):
        return []
    for name, value in values.items():
        if name in child.generics:
            child.generics[name] = value
    where = f"{container.definition}.{child.name}"
    declared = [name for name in values if name in child.generics]
    problems = [does_not_fit(where, child, name, values[name]) for name in declared]
    problems += [
        f"{where}: {child.definition} has no generic {name} for its window"
        for name in missing
    ]
    return [each for each in problems if each]


def does_not_fit(where: str, child: Instance, name: str, value: int) -> str | None:
    """A value its generic cannot hold: wider than a LogicVector's width, or
    above what a natural holds."""
    width = child.generic_widths.get(name)
    if width is not None:
        return too_wide(where, name, value, width)
    if value <= LARGEST_NATURAL:
        return None
    return (
        f"{where}: window base 0x{value:08X} is too large for {name} "
        "(a natural holds up to 0x7FFFFFFF): make it a LogicVector "
        "({:>> width = 32;}) in the crossbar's part def"
    )


def too_wide(where: str, name: str, value: int, width: int) -> str | None:
    if value < 2**width:
        return None
    return f"{where}: 0x{value:X} needs {value.bit_length()} bits; {name} has {width}"

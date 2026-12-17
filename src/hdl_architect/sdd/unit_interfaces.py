"""A unit's Interfaces table, in the SDD's 5.x, after its Symbol (the user,
2026-12-17; the drone trial's doc/sdd/section_5-structure.md, slice 4):

    ### Interfaces

    | Interface | Type                | Direction | Settings    | Clock |
    |-----------|---------------------|-----------|-------------|-------|
    | clk       | ClockIn             | Input     |             | --    |
    | rst       | ResetIn             | Input     | active high | clk   |
    | csr       | Axi4LiteSubordinate | BiDir     |             | clk   |

    : Interfaces of TIMESTAMP.

Every port of the unit, clocks, resets and sysrefs first (as on the
Symbol), then the port order. Type is the port's own port def (it says
"an AXI4-Lite subordinate"; no Protocol column: the user, 2026-12-17).
Direction and Settings are read as 4.3 reads them (sdd/interfaces.py).
Clock is the name of the unit's clock port the port is synchronous to,
"asynchronous", or "not set yet"; "--" for a clock port itself.
"""

from __future__ import annotations

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import short
from hdl_architect.drawing.symbol import is_global
from hdl_architect.sdd.interfaces import InterfaceSection, settings_of
from hdl_architect.sdd.markdown import escaped

SECTION = "5"
HEADING = "### Interfaces"
TABLE_HEADING = (
    "| Interface | Type | Direction | Settings | Clock |\n"
    "|-----------|------|-----------|----------|-------|"
)
NO_PORTS = "{unit} has no ports yet."
CLOCK_ITSELF = "--"
UNKNOWN = "?"
NO_PORT_DEF = (
    "5: {unit}.{port} has no port def yet, so its direction is not known "
    "(pick one in its part def window's [Port usages] tab)"
)


class UnitInterfaces:
    """The tables of every unit of one design; the warnings found on the way
    (a port def with no items, once each)."""

    def __init__(self, model: _JsonModel, top: str):
        self.facts = InterfaceSection(model, top, section=SECTION)

    @property
    def problems(self) -> list[str]:
        return self.facts.problems

    def blocks(self, unit: dict) -> list[str]:
        ports = ordered(unit.get("ports", []))
        if not ports:
            return [HEADING, NO_PORTS.format(unit=escaped(unit["name"]))]
        rows = [self.row(unit["name"], port) for port in ports]
        caption = f": Interfaces of {escaped(unit['name'])}."
        return [HEADING, "\n".join([TABLE_HEADING, *rows, "", caption])]

    def row(self, unit: str, port: dict) -> str:
        cells = [
            escaped(port["name"]),
            type_text(port),
            self.direction_text(unit, port),
            settings_of(port),
            self.clock_text(port),
        ]
        return "| " + " | ".join(cells) + " |"

    def direction_text(self, unit: str, port: dict) -> str:
        """As 4.3 reads it; "?" and a warning for a port with no port def."""
        if port.get("type"):
            return self.facts.direction_of(port)
        self.problems.append(NO_PORT_DEF.format(unit=unit, port=port["name"]))
        return UNKNOWN

    def clock_text(self, port: dict) -> str:
        if self.facts.cdc.category(port) == "clock":
            return CLOCK_ITSELF
        clock = self.facts.cdc.clock_named(port)
        if clock.kind == "sync":
            return escaped(clock.path)
        if clock.kind == "async":
            return "asynchronous"
        return "not set yet"


def ordered(ports: list[dict]) -> list[dict]:
    """Clocks, resets and sysrefs first, then the others, each in port order."""
    return [port for port in ports if is_global(port)] + [
        port for port in ports if not is_global(port)
    ]


def type_text(port: dict) -> str:
    """The port def; `~` before it on a conjugated port (the other side)."""
    name = escaped(short(port.get("type") or ""))
    return f"~{name}" if port.get("conjugated") and name else name

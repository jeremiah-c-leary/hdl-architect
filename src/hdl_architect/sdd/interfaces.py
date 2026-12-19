"""Section 4.3 of the SDD, Interface design: the FPGA's external interfaces,
one per FPGA port (agreed with the user 2026-12-15, section_4_3-structure.md
and section_4-outline.md's 4.3 part).

    ## 4.3 Interface design
    (the writer's text, if any)
    The lead.
    ### 4.3.1 Interface identification and diagrams
    The system sheet (Figure 1's picture), then a table: HW device (once, on
    its first row) | Interface (the FPGA port) | Type | Fixed.
    ### 4.3.2 Interface: ESC_1_COM
    Type, Direction, Clock, Settings, and the port's description.

Devices are in alphabetical order (numbers in order: ESC2 before ESC10),
each device's ports in the FPGA's port order; FPGA ports with nothing on
the system sheet come last, with a warning. Ports with no port def are
left out (DDR and BOOT_FLASH_QSPI in the drone: a candidate); a port marked
not in HDL that has one stays (the processor's reference clock and reset:
the user wanted them, R5).

Type is the general port def the port's def specializes (for the other
role, the one it mirrors; Clock, Reset or Sysref for those); Type and Fixed
come from the standard the port picks (`@UM10204 { fixed = true; }`, a
metadata def specializing InterfaceStandard: core/interface_standard_ops.py)
on the hardware part's port first (it owns the interface), then the FPGA's;
not said: the general port def and "?", with a warning. A port that still
carries the standard's fields itself (before 2026-12-17) is read as it is,
with a warning to migrate it.
Direction is the data and control flow: the items the port def and its
generals carry, turned round for the mirrored role; a clock or reset goes
the way its role does.
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.fpga_interfaces import (  # noqa: F401 (Row: 2.2, 5)
    SECTION,
    FpgaInterfaces,
    Row,
    natural,
)
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import GLOBAL, short
from hdl_architect.sdd.clock_tables import active_level, duty_cycle, frequency
from hdl_architect.sdd.facts import CONTEXT_FILE
from hdl_architect.sdd.markdown import described, escaped

SUBSECTION_LEVEL = 3  # "### 4.3.1 Interface identification and diagrams"
NOT_ON_SHEET = "(not on the system sheet)"
UNKNOWN = "?"
LEAD = (
    "The interfaces of {top} with the hardware on the system sheet, one per "
    "FPGA port. The interfaces between {top}'s own parts are in section 5."
)
NO_SHEET_LEAD = (
    "The interfaces of {top}, one per FPGA port. There is no system sheet "
    "yet, so the hardware at the other end of each is not known."
)
NO_PORTS = "{top} has no ports with an interface yet."
TABLE_HEADING = "| HW device | Interface | Type | Fixed |"
TABLE_DASHES = "|---|---|---|---|"
TABLE_STYLE = "GroupedTable"  # sdd/word.py: a line above each new device
DIRECTIONS = {
    frozenset({"out"}): "Output",
    frozenset({"in"}): "Input",
    frozenset({"in", "out"}): "BiDir",
}
TURNED = {"in": "out", "out": "in", "inout": "inout"}
SETTING_TEXTS = {
    "base": ("base", lambda value: hex_text(value)),
    "frequency_hz": ("frequency", frequency),
    "duty_cycle": ("duty cycle", duty_cycle),
    "active": ("active", active_level),
}


@dataclass
class InterfaceSection(FpgaInterfaces):
    """4.3's generated text, and the warnings found on the way."""

    # ------------------------------------------------------------ the text

    def markdown(self) -> str:
        rows = self.rows()
        blocks = [self.lead(), *self.identification(rows)]
        for number, row in enumerate(first_rows(rows), start=2):
            blocks += self.interface_blocks(f"{SECTION}.{number}", row)
        return "\n\n".join(blocks)

    def lead(self) -> str:
        text = LEAD if self.sheet else NO_SHEET_LEAD
        return text.format(top=escaped(self.top))

    def identification(self, rows: list[Row]) -> list[str]:
        title = "Interface identification and diagrams"
        blocks = [heading(f"{SECTION}.1", title)]
        if self.sheet:
            caption = f"Interfaces of {escaped(self.top)} with the hardware."
            blocks.append(f"![{caption}]({CONTEXT_FILE})")
        if rows:
            blocks.append(self.table(rows))
        else:
            blocks.append(NO_PORTS.format(top=escaped(self.top)))
        return blocks

    def table(self, rows: list[Row]) -> str:
        lines = [TABLE_HEADING, TABLE_DASHES]
        previous = None
        for row in rows:
            device = row.device or NOT_ON_SHEET
            shown = escaped(device) if device != previous else ""
            previous = device
            cells = [shown, escaped(row.port["name"]), self.type_of(row)]
            lines.append("| " + " | ".join(cells + [fixed_text(row)]) + " |")
        caption = f"The interfaces of {escaped(self.top)}, by HW device."
        lines += ["", f': {caption} {{custom-style="{TABLE_STYLE}"}}']
        return "\n".join(lines)

    def interface_blocks(self, number: str, row: Row) -> list[str]:
        port = row.port
        blocks = [heading(number, f"Interface: {port['name']}")]
        blocks.append("\\\n".join(self.fact_lines(row)))
        doc = (port.get("doc") or "").strip()
        if doc:
            blocks.append(described(doc))
        return blocks

    def fact_lines(self, row: Row) -> list[str]:
        port = row.port
        lines = [
            f"Type: {self.type_of(row)}",
            f"Direction: {self.direction_of(port)}",
        ]
        clock = self.clock_of(port)
        if clock:
            lines.append(f"Clock: {clock}")
        settings = settings_of(port)
        if settings:
            lines.append(f"Settings: {escaped(settings)}")
        return lines

    # ------------------------------------------------------------ the rows

    # ------------------------------------------------------------ the facts

    def type_of(self, row: Row) -> str:
        """The interface standard's name; not said: the general port def
        the port's def (or the one it mirrors) specializes, or its own name
        when it has none."""
        if row.standard.get("standardName"):
            return escaped(row.standard["standardName"])
        return self.general_type(row.port)

    def general_type(self, port: dict) -> str:
        category = GLOBAL.get(short(port["type"]))
        if category:
            return category[0].capitalize()  # Clock, Reset, Sysref
        role = self.cdc.base_port_def(port["type"])
        if role is None:
            return escaped(short(port["type"]))
        return escaped(self.most_general(role)["name"])

    def most_general(self, definition: dict) -> dict:
        seen = {definition["name"]}
        while definition.get("specializes"):
            general = self.cdc.port_def(definition["specializes"][0])
            if general is None or general["name"] in seen:
                break
            seen.add(general["name"])
            definition = general
        return definition

    def direction_of(self, port: dict) -> str:
        """Input, Output or BiDir, from the FPGA's side; "?" (and a warning)
        when the port def carries no items yet."""
        category = GLOBAL.get(short(port["type"]))
        if category:
            return "Input" if category[1] == "in" else "Output"
        directions = self.item_directions(port)
        if not directions:  # the rule port_002 warns
            return UNKNOWN
        if "inout" in directions:
            return "BiDir"
        return DIRECTIONS[frozenset(directions)]

    def item_directions(self, port: dict) -> set[str]:
        definition = self.cdc.port_def(port["type"])
        role = self.cdc.base_port_def(port["type"])
        if role is None:
            return set()
        found = {item.get("direction", "inout") for item in self.items_of(role)}
        if (definition is not role) != bool(port.get("conjugated")):
            found = {TURNED[direction] for direction in found}
        return found

    def clock_of(self, port: dict) -> str:
        """What the CDC window says: synchronous to a clock, asynchronous, or
        not set yet; nothing for a clock port itself."""
        if self.cdc.category(port) == "clock":
            return ""
        clock = self.cdc.clock_named(port)
        if clock.kind == "sync":
            return f"synchronous to {escaped(clock.path)}"
        if clock.kind == "async":
            return "asynchronous"
        return "not set yet"


def first_rows(rows: list[Row]) -> list[Row]:
    """Each port's first row, in the table's order (a port wired to two
    devices has one section)."""
    seen, found = set(), []
    for row in rows:
        if row.port["name"] not in seen:
            seen.add(row.port["name"])
            found.append(row)
    return found


def fixed_text(row: Row) -> str:
    fixed = row.standard.get("fixed")
    if fixed is None:
        return UNKNOWN
    return "Yes" if fixed else "No"


def settings_of(port: dict) -> str:
    """The port's own settings ("baud 115200, parity None, active high");
    its clock is on its own line."""
    values = port.get("redefines", {})
    shown = [setting(name, value) for name, value in values.items()]
    return ", ".join(text for text in shown if text)


def setting(name: str, value) -> str:
    """One setting as 4.1's clock and reset tables write it: "frequency 50
    MHz", "duty cycle 50 %", "active low"."""
    if name == "clock_port":
        return ""
    if name in SETTING_TEXTS:
        label, text = SETTING_TEXTS[name]
        return f"{label} {text(value)}"
    return f"{name} {setting_text(value)}"


def hex_text(value) -> str:
    """An address as HA 2 shows it (0xA000000000); anything else as it is."""
    if isinstance(value, int) and not isinstance(value, bool):
        return f"0x{value:X}"
    return setting_text(value)


def setting_text(value) -> str:
    if isinstance(value, dict) and "expr" in value:
        return str(value["expr"]).split("::")[-1]
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def heading(number: str, title: str) -> str:
    return f"{'#' * SUBSECTION_LEVEL} {number} {escaped(title)}"


def interfaces_markdown(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """4.3's generated text, and its problems."""
    section = InterfaceSection(model, top)
    text = section.markdown()
    return text, section.problems

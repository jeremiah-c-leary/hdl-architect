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
role, the one it mirrors; Clock, Reset or Sysref for those); Fixed is "?"
until the model can say it (slice 2: `metadata def InterfaceStandard`).
Direction is the data and control flow: the items the port def and its
generals carry, turned round for the mirrored role; a clock or reset goes
the way its role does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hdl_architect.core.cdc import Cdc
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import GLOBAL, short
from hdl_architect.sdd.clock_tables import active_level, duty_cycle, frequency
from hdl_architect.sdd.facts import CONTEXT_FILE, context_sheet
from hdl_architect.sdd.markdown import described, escaped

SECTION = "4.3"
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
    "frequency_hz": ("frequency", frequency),
    "duty_cycle": ("duty cycle", duty_cycle),
    "active": ("active", active_level),
}


@dataclass
class Row:
    """One line of the 4.3.1 table: an FPGA port and a device at its other
    end (None when nothing is)."""

    device: str | None
    port: dict


@dataclass
class InterfaceSection:
    """4.3's generated text, and the warnings found on the way."""

    model: _JsonModel
    top: str
    problems: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.cdc = Cdc(self.model, self.top)
        self.sheet = context_sheet(self.model, self.top)
        self.warned: set[str] = set()

    # ------------------------------------------------------------ the text

    def markdown(self) -> str:
        rows = self.rows()
        blocks = [self.lead(), *self.identification(rows)]
        for number, port in enumerate(ports_in_order(rows), start=2):
            blocks += self.interface_blocks(f"{SECTION}.{number}", port)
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
            cells = [shown, escaped(row.port["name"]), self.type_of(row.port)]
            lines.append("| " + " | ".join(cells + [UNKNOWN]) + " |")
        caption = f"The interfaces of {escaped(self.top)}, by HW device."
        lines += ["", f': {caption} {{custom-style="{TABLE_STYLE}"}}']
        return "\n".join(lines)

    def interface_blocks(self, number: str, port: dict) -> list[str]:
        blocks = [heading(number, f"Interface: {port['name']}")]
        blocks.append("\\\n".join(self.fact_lines(port)))
        doc = (port.get("doc") or "").strip()
        if doc:
            blocks.append(described(doc))
        return blocks

    def fact_lines(self, port: dict) -> list[str]:
        lines = [
            f"Type: {self.type_of(port)}",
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

    def rows(self) -> list[Row]:
        """The table's rows: devices in alphabetical order, then the ports
        with nothing on the system sheet."""
        ports = self.top_ports()
        ends = self.devices_by_port()
        found = []
        for device in sorted(devices_of(ends), key=natural):
            found += [
                Row(device, p) for p in ports if device in ends.get(p["name"], [])
            ]
        for port in ports:
            if not ends.get(port["name"]):
                found.append(Row(None, port))
                self.warn_not_on_sheet(port)
        return found

    def top_ports(self) -> list[dict]:
        return [port for port in self.cdc.ports_of(self.top) if port.get("type")]

    def devices_by_port(self) -> dict[str, list[str]]:
        """For each FPGA port, the parts at the other end of its wires on the
        system sheet."""
        if not self.sheet:
            return {}
        own = self.top_usages()
        found: dict[str, list[str]] = {}
        for wire in self.cdc.definition(self.sheet).get("connections", []):
            add_wire_end(found, wire["ends"], own)
        return found

    def top_usages(self) -> set[str]:
        parts = self.cdc.parts_of(self.sheet)
        return {part["name"] for part in parts if short(part["type"]) == self.top}

    def warn_not_on_sheet(self, port: dict) -> None:
        if not self.sheet:
            self.warn_once(
                "no sheet",
                f"{SECTION}: {self.top} has no system sheet yet (a SystemPart "
                "holding it, drawn in HA 2): the hardware at the other end of "
                "each interface is not known",
            )
            return
        self.problems.append(
            f"{SECTION}: {self.top}.{port['name']} is not connected to anything "
            f"on the system sheet ({self.sheet})"
        )

    # ------------------------------------------------------------ the facts

    def type_of(self, port: dict) -> str:
        """The general port def the port's def (or the one it mirrors)
        specializes; its own name when it has none."""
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
        if not directions:
            self.warn_no_items(port)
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

    def items_of(self, definition: dict) -> list[dict]:
        """The items of a port def and of every port def it specializes."""
        found, pending, seen = [], [definition], set()
        while pending:
            current = pending.pop()
            if current["name"] in seen:
                continue
            seen.add(current["name"])
            found += current.get("items", [])
            generals = [
                self.cdc.port_def(name) for name in current.get("specializes", [])
            ]
            pending += [general for general in generals if general]
        return found

    def warn_no_items(self, port: dict) -> None:
        name = short(port["type"])
        self.warn_once(
            name,
            f"{SECTION}: port def {name} has no items yet, so the direction of "
            "its interfaces is not known (its items: what it carries)",
        )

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

    def warn_once(self, key: str, text: str) -> None:
        if key not in self.warned:
            self.warned.add(key)
            self.problems.append(text)


def add_wire_end(found: dict[str, list[str]], ends: list[str], own: set[str]) -> None:
    """A wire from one of the FPGA's ports to a part on the system sheet."""
    first, second = (end.split(".", 1) for end in ends)
    for mine, other in ((first, second), (second, first)):
        if len(mine) == 2 and mine[0] in own and other[0] not in own:
            devices = found.setdefault(mine[1], [])
            if other[0] not in devices:
                devices.append(other[0])


def devices_of(ends: dict[str, list[str]]) -> set[str]:
    return {device for devices in ends.values() for device in devices}


def ports_in_order(rows: list[Row]) -> list[dict]:
    """Each port once, in the table's order (a port wired to two devices
    has one section)."""
    seen, found = set(), []
    for row in rows:
        if row.port["name"] not in seen:
            seen.add(row.port["name"])
            found.append(row.port)
    return found


def natural(name: str) -> list:
    """A sort key with numbers in order: ESC2 before ESC10."""
    parts = re.split(r"(\d+)", name.lower())
    return [int(part) if part.isdigit() else part for part in parts]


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

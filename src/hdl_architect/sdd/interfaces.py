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

import re
from dataclasses import dataclass, field

from hdl_architect.core.cdc import Cdc
from hdl_architect.core.interface_standard_ops import (
    has_own_fields,
    interface_standard,
    standard_defs,
)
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
UNSAID_LABELS = {"standardName": "standard", "fixed": "Fixed"}
SETTING_TEXTS = {
    "base": ("base", lambda value: hex_text(value)),
    "frequency_hz": ("frequency", frequency),
    "duty_cycle": ("duty cycle", duty_cycle),
    "active": ("active", active_level),
}


@dataclass
class Row:
    """One line of the 4.3.1 table: an FPGA port and a device at its other
    end (None when nothing is), with the device's own port there; and the
    interface standard that applies (the device's port's, else the FPGA
    port's), said where (`owner`.`owner_port`)."""

    device: str | None
    port: dict
    device_port: dict | None = None
    standard: dict = field(default_factory=dict)
    owner: str = ""
    owner_port: str = ""


@dataclass
class InterfaceSection:
    """4.3's generated text, and the warnings found on the way."""

    model: _JsonModel
    top: str
    problems: list[str] = field(default_factory=list)
    section: str = SECTION  # 5 reuses the facts (sdd/unit_interfaces.py)

    def __post_init__(self):
        self.cdc = Cdc(self.model, self.top)
        self.sheet = context_sheet(self.model, self.top)
        self.warned: set[str] = set()
        packages = [pkg for pkg, _ in self.model.packages.values()]
        self.standards = standard_defs(packages)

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

    def rows(self) -> list[Row]:
        """The table's rows: devices in alphabetical order, then the ports
        with nothing on the system sheet."""
        ports = self.top_ports()
        ends = self.devices_by_port()
        found = []
        for device in sorted(devices_of(ends), key=natural):
            for port in ports:
                found += self.rows_to(device, port, ends.get(port["name"], []))
        for port in ports:
            if not ends.get(port["name"]):
                found.append(self.with_standard(Row(None, port)))
                self.warn_not_on_sheet(port)
        return found

    def rows_to(self, device: str, port: dict, ends: list[tuple]) -> list[Row]:
        """A row for each of the port's wires to `device`."""
        found = []
        for other, other_port in ends:
            if other == device:
                row = Row(device, port, self.device_port(device, other_port))
                found.append(self.with_standard(row))
        return found

    def device_port(self, device: str, name: str) -> dict | None:
        ports = self.cdc.ports_of(self.cdc.part_type(self.sheet, device))
        return next((port for port in ports if port["name"] == name), None)

    def with_standard(self, row: Row) -> Row:
        """The standard the device's port says, else the FPGA port's; a
        warning when both say one and they differ, or when what 4.3 needs
        (the standard, Fixed) is not said."""
        own = self.standard_of(row.port, self.top)
        theirs = None
        if row.device_port:
            device_def = self.cdc.part_type(self.sheet, row.device) or row.device
            theirs = self.standard_of(row.device_port, device_def)
        if own and theirs and own != theirs:
            self.warn_differ(row)
        if theirs is not None or (own is None and row.device_port is not None):
            row.standard = theirs or {}
            row.owner = self.cdc.part_type(self.sheet, row.device) or row.device
            row.owner_port = row.device_port["name"]
        else:
            row.standard, row.owner, row.owner_port = (
                own or {},
                self.top,
                row.port["name"],
            )
        self.warn_unsaid(row)
        return row

    def standard_of(self, port: dict, owner: str) -> dict | None:
        """What the port's standard says; an old port's own fields warn."""
        if has_own_fields(port):
            self.warn_once(
                f"old {owner}.{port['name']}",
                f"{SECTION}: {owner}.{port['name']} carries its standard's fields "
                "itself (from before standards were defined once): run "
                f"`ha op migrate_interface_standards top={self.top}`",
            )
        return interface_standard(port, self.standards)

    def warn_differ(self, row: Row) -> None:
        self.problems.append(
            f"{SECTION}: {self.top}.{row.port['name']} and {row.device}."
            f"{row.device_port['name']} name different interface standards "
            "(4.3 shows the hardware part's)"
        )

    def warn_unsaid(self, row: Row) -> None:
        missing = [
            label for name, label in UNSAID_LABELS.items() if name not in row.standard
        ]
        if not missing:
            return
        where = f"{row.owner}.{row.owner_port}"
        said = " and no ".join(missing)
        self.warn_once(
            f"standard {where}",
            f"{SECTION}: {where} has no interface {said} yet (pick one in the "
            "port's Properties…, or ha op set_interface_standard "
            f"def={row.owner} port={row.owner_port} standard=NAME fixed=true)",
        )

    def top_ports(self) -> list[dict]:
        return [port for port in self.cdc.ports_of(self.top) if port.get("type")]

    def devices_by_port(self) -> dict[str, list[tuple]]:
        """For each FPGA port, the (part, its port) at the other end of each
        of its wires on the system sheet."""
        if not self.sheet:
            return {}
        own = self.top_usages()
        found: dict[str, list[tuple]] = {}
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
            f"{self.section}: port def {name} has no items yet, so the direction of "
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


def add_wire_end(found: dict[str, list[tuple]], ends: list[str], own: set[str]) -> None:
    """A wire from one of the FPGA's ports to a part's port on the system
    sheet."""
    first, second = (end.split(".", 1) for end in ends)
    for mine, other in ((first, second), (second, first)):
        if len(mine) == 2 and len(other) == 2 and mine[0] in own:
            if other[0] in own:
                continue
            devices = found.setdefault(mine[1], [])
            if tuple(other) not in devices:
                devices.append(tuple(other))


def devices_of(ends: dict[str, list[tuple]]) -> set[str]:
    return {device for devices in ends.values() for device, _ in devices}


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

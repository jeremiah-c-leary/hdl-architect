"""The FPGA's external interfaces, as the model gives them: each FPGA port
with the device at its other end on the system sheet, and the interface
standard that applies (the hardware part's port's first: it owns the
interface; else the FPGA port's). Moved out of the SDD's 4.3
(sdd/interfaces.py, which adds the text) so the process rules
(core/process_rules.py) read the same rows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hdl_architect.core.cdc import Cdc
from hdl_architect.core.design_facts import context_sheet
from hdl_architect.core.interface_standard_ops import (
    has_own_fields,
    interface_standard,
    standard_defs,
)
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import short

SECTION = "4.3"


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
class FpgaInterfaces:
    """The rows, and the warnings found on the way (prefixed by `section`)."""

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
        warning when both say one and they differ. (What 4.3 needs, the
        standard and Fixed, is the process rule standard_001's.)"""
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


def natural(name: str) -> list:
    """A sort key with numbers in order: ESC2 before ESC10."""
    parts = re.split(r"(\d+)", name.lower())
    return [int(part) if part.isdigit() else part for part in parts]

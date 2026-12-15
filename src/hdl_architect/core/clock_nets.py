"""The design's clocks and resets, for the SDD (a Python port of HA 2's
rules in editor/static/nets.js and cdcclocks.js, as drawing/sheet.py is of
its sheet drawing).

A net is plain SysML: on one sheet, the clock (or reset) ports joined by
binds and connects. Its source is a sheet input or a part's output.

A clock (or reset) of the design is one that starts in it: an input of the
FPGA (a pin), or an output of a leaf part, at any depth. One that only
passes through a subsystem is not one. Each is named by its path from the
FPGA ("ps_ref_clk", "PS.sys_clk_100mhz", "CLK_RST_CTRL.RST_SYNC_100M.rst_out").

What one feeds: the leaf inputs it reaches, following the wires down into
subsystems and up out of them. What drives an input: the clock (or reset)
of the design that reaches it, the same walk backwards.
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import GLOBAL, short
from hdl_architect.core.resources import part_generals

BOARD_KIND = "HwPart"
MAX_DEPTH = 12  # a part def that contains itself


@dataclass(frozen=True)
class Place:
    """An end on a sheet: `chain` the (sheet, part) steps from the FPGA."""

    chain: tuple[tuple[str, str], ...]
    sheet: str
    end: str  # "port" on the sheet's edge, or "part.port"

    def path(self) -> str:
        return ".".join([part for _, part in self.chain] + [self.end])

    def part_path(self) -> str:
        """The part's path ("CLK_RST_CTRL.RST_SYNC_100M"), for a part's port."""
        names = [part for _, part in self.chain]
        return ".".join(names + [self.end.split(".", 1)[0]])

    def port(self) -> str:
        return self.end.rpartition(".")[2]


@dataclass
class Start:
    """A clock or reset of the design: where it starts and its port usage."""

    place: Place
    usage: dict
    is_pin: bool


class ClockNets:
    """The clock and reset nets of the design under part def `top`."""

    def __init__(self, model: _JsonModel, top: str):
        self.model = model
        self.top = top
        self.nets_cache: dict[str, list[list[str]]] = {}

    # ---------------------------------------------------------- the model

    def definition(self, name: str) -> dict | None:
        entry = self.model.defs.entry(short(name), kinds=("partDefs",))
        return entry.definition if entry else None

    def is_sheet(self, name: str) -> bool:
        return bool((self.definition(name) or {}).get("parts"))

    def part_type(self, sheet: str, part: str) -> str:
        parts = self.definition(sheet).get("parts", [])
        return next(each["type"] for each in parts if each["name"] == part)

    def usage(self, sheet: str, end: str) -> dict | None:
        """The port usage an end names on `sheet`."""
        if "." in end:
            part, port = end.split(".", 1)
            return port_named(self.definition(self.part_type(sheet, part)), port)
        return port_named(self.definition(sheet), end)

    def info(self, sheet: str, end: str) -> tuple[str, bool] | None:
        """(category, is a source) of a clock, reset or SYSREF end, else None."""
        usage = self.usage(sheet, end)
        known = usage and GLOBAL.get(short(usage.get("type")))
        if not known:
            return None
        direction = known[1]
        if usage.get("conjugated"):
            direction = "out" if direction == "in" else "in"
        on_part = "." in end
        return known[0], (direction == "out") if on_part else (direction == "in")

    # ---------------------------------------------------------- nets

    def nets(self, sheet: str) -> list[list[str]]:
        """The sheet's nets, each the list of its ends."""
        if sheet not in self.nets_cache:
            self.nets_cache[sheet] = self.joined_ends(sheet)
        return self.nets_cache[sheet]

    def joined_ends(self, sheet: str) -> list[list[str]]:
        ends = self.global_ends(sheet)
        group = {end: end for end in ends}
        for wire in self.wires(sheet):
            first, second = wire
            if first in group and second in group and self.same_kind(sheet, wire):
                join(group, first, second)
        nets: dict[str, list[str]] = {}
        for end in ends:
            nets.setdefault(root_of(group, end), []).append(end)
        return list(nets.values())

    def global_ends(self, sheet: str) -> list[str]:
        definition = self.definition(sheet)
        ends = [port["name"] for port in definition.get("ports", [])]
        for part in definition.get("parts", []):
            part_def = self.definition(part["type"]) or {}
            ports = part_def.get("ports", [])
            ends += [f"{part['name']}.{port['name']}" for port in ports]
        return [end for end in ends if self.info(sheet, end)]

    def wires(self, sheet: str) -> list[tuple[str, str]]:
        definition = self.definition(sheet)
        wires = definition.get("connections", []) + definition.get("bindings", [])
        return [tuple(wire["ends"]) for wire in wires if len(wire["ends"]) == 2]

    def same_kind(self, sheet: str, wire: tuple[str, str]) -> bool:
        return self.info(sheet, wire[0])[0] == self.info(sheet, wire[1])[0]

    def net_of(self, place: Place) -> list[str]:
        return next(
            (net for net in self.nets(place.sheet) if place.end in net), [place.end]
        )

    # ---------------------------------------------------------- the starts

    def starts(self, category: str) -> list[Start]:
        """The design's clocks (or resets): the FPGA's pins, then each leaf's
        outputs, in the order of the parts, depth first."""
        pins = [
            Start(Place((), self.top, port["name"]), port, True)
            for port in self.definition(self.top).get("ports", [])
            if self.info(self.top, port["name"]) == (category, True)
        ]
        return pins + self.leaf_outputs(category, (), self.top)

    def leaf_outputs(self, category: str, chain: tuple, sheet: str) -> list[Start]:
        found = []
        for part in self.definition(sheet).get("parts", []):
            if self.is_sheet(part["type"]) and len(chain) < MAX_DEPTH:
                inner = chain + ((sheet, part["name"]),)
                found += self.leaf_outputs(category, inner, part["type"])
            elif not self.is_sheet(part["type"]) and not self.on_board(part):
                found += self.outputs_of(category, Place(chain, sheet, ""), part)
        return found

    def on_board(self, part: dict) -> bool:
        definition = self.definition(part["type"])
        return bool(definition) and BOARD_KIND in part_generals(self.model, definition)

    def outputs_of(self, category: str, level: Place, part: dict) -> list[Start]:
        found = []
        for port in (self.definition(part["type"]) or {}).get("ports", []):
            end = f"{part['name']}.{port['name']}"
            if self.info(level.sheet, end) == (category, True):
                found.append(Start(Place(level.chain, level.sheet, end), port, False))
        return found

    # ---------------------------------------------------------- what it feeds

    def feeds(self, place: Place) -> list[Place]:
        """The leaf inputs its net reaches, down into and up out of subsystems."""
        found: list[Place] = []
        self.walk_sinks(place, found, set())
        return found

    def walk_sinks(self, place: Place, found: list, seen: set) -> None:
        for end in self.net_of(place):
            step = Place(place.chain, place.sheet, end)
            if end == place.end or step in seen or self.info(place.sheet, end)[1]:
                continue
            seen.add(step)
            self.follow_sink(step, found, seen)

    def follow_sink(self, step: Place, found: list, seen: set) -> None:
        if "." not in step.end:
            if step.chain:  # a subsystem's output: on, on the sheet above
                (above, part), chain = step.chain[-1], step.chain[:-1]
                self.walk_sinks(Place(chain, above, f"{part}.{step.end}"), found, seen)
            return
        part, port = step.end.split(".", 1)
        part_def = self.part_type(step.sheet, part)
        if not self.is_sheet(part_def):
            found.append(step)
        elif len(step.chain) < MAX_DEPTH:
            chain = step.chain + ((step.sheet, part),)
            self.walk_sinks(Place(chain, part_def, port), found, seen)

    # ---------------------------------------------------------- what drives it

    def driver(self, place: Place) -> Place | None:
        """The clock (or reset) of the design that reaches the input at
        `place`: a pin or a leaf's output; None when nothing drives it."""
        for _ in range(4 * MAX_DEPTH):
            source = self.source_on_sheet(place)
            if source is None or self.is_start(source):
                return source
            place = self.next_sink(source)
        return None

    def is_start(self, place: Place) -> bool:
        """An FPGA pin, or a leaf's output."""
        if "." not in place.end:
            return not place.chain
        part = place.end.split(".", 1)[0]
        return not self.is_sheet(self.part_type(place.sheet, part))

    def next_sink(self, source: Place) -> Place:
        """A subsystem's input: its port on the sheet above. A subsystem's
        output: the same port, inside it."""
        if "." not in source.end:
            (above, part), chain = source.chain[-1], source.chain[:-1]
            return Place(chain, above, f"{part}.{source.end}")
        part, port = source.end.split(".", 1)
        chain = source.chain + ((source.sheet, part),)
        return Place(chain, self.part_type(source.sheet, part), port)

    def source_on_sheet(self, place: Place) -> Place | None:
        """The end that drives `place`'s net on its sheet."""
        for end in self.net_of(place):
            if end != place.end and self.info(place.sheet, end)[1]:
                return Place(place.chain, place.sheet, end)
        return None


def port_named(definition: dict | None, name: str) -> dict | None:
    ports = (definition or {}).get("ports", [])
    return next((port for port in ports if port["name"] == name), None)


def root_of(group: dict, end: str) -> str:
    while group[end] != end:
        end = group[end]
    return end


def join(group: dict, first: str, second: str) -> None:
    group[root_of(group, first)] = root_of(group, second)


def frequency_text(hertz) -> str | None:
    """As HA 2 prints it (nets.js fmtHz): "100 MHz"; None when not a number."""
    if not isinstance(hertz, (int, float)):
        return None
    for scale, unit in ((1e9, "GHz"), (1e6, "MHz"), (1e3, "kHz")):
        if hertz >= scale:
            return f"{round(hertz / scale, 3):g} {unit}"
    return f"{hertz:g} Hz"

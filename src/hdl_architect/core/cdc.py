"""The design's clock groups and clock domain crossings, for the SDD: a
Python port of HA 2's rules (editor/static/cdcclocks.js and
cdccrossings.js), as core/clock_nets.py is of its clock nets. HA 2 keeps
its own copy (the editor imports no generator code; the user, 2026-12-14);
tests/ha2/cdcagree.test.mjs checks that the two find the same crossings.

The clocks: each FPGA clock pin and each leaf part's clock output, at any
depth, traced back to its root (a pin or a source clock) through the
clock arcs (@DerivedFrom) and the wires.

A clock group (an attribute usage of the FPGA's part def typed ClockGroup):
its doc the justification, its `clocks` the paths of its clocks.

The crossings: the wires of every sheet, at every depth, are joined into
connections from end to end (a leaf part's port, or an FPGA pin). In a
connection the end that drives launches, the others capture. A launch and
a capture cross when their clocks are in different clock groups, or either
is asynchronous, or a clock is not known yet. A ClockDomainCrossing part
whose ports use two clocks has a crossing inside it, one for each pair.

What HA sees as a mitigation is a claim (the capture's part def is a
ClockDomainCrossing part; or its asynchronous port says how it copes); a
review (an attribute usage typed CdcReview) holds the architect's
justification.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.ops import GLOBAL, short
from hdl_architect.core.resources import part_generals
from hdl_architect.core.synchronous_ops import (
    derived_from,
    is_asynchronous,
    is_clock_output,
    synchronous_to,
)

BOARD_KIND = "HwPart"
CROSSING_PART = "ClockDomainCrossing"
CONTAINER_KINDS = {
    "SystemPart",
    "HwAssembly",
    "FpgaPart",
    "Fpga",
    "Subsystem",
    "ComponentSubsystem",
    "Container",
}
CLOCK_GROUP = "ClockGroup"
CDC_REVIEW = "CdcReview"
EXCLUDE_FROM_HDL = "ExcludeFromHdl"
CLOCK_SOURCE = "ClockSource"
ASYNCHRONOUS = "Asynchronous"
TO_REVIEW = "toReview"
MAX_DEPTH = 12


@dataclass
class Clock:
    """An end's clock: kind "sync" (path, group, domain), "async" or
    "unknown" (why)."""

    kind: str
    path: str = ""
    group: str = ""
    domain: str = ""
    why: str = ""


@dataclass
class End:
    """A port at the end of a connection: a leaf part's (its chain of part
    names from the FPGA) or an FPGA pin's."""

    path: str
    chain: tuple
    def_name: str
    port: dict
    is_pin: bool
    clock: Clock | None = None


@dataclass
class Claim:
    """Something that may make a crossing safe, for the architect to judge."""

    short: str
    text: str
    reason: str
    def_name: str = ""
    is_part: bool = False  # the capture's part def is a ClockDomainCrossing part


@dataclass
class Side:
    """A leaf part's ports on one of its clocks."""

    end: End
    inputs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)
    peers: dict = field(default_factory=dict)  # port name -> ends across


@dataclass
class Crossing:
    key: str
    launch: End
    capture: End
    via: list
    mitigations: list
    synchronized: dict | None = None  # {"clock": End, "reads": [End]}
    inside: dict | None = None  # {"part", "inputs", "outputs", "feeds", "reads"}
    status: str = TO_REVIEW
    review_doc: str = ""
    suggestion: str = ""
    problems: list = field(default_factory=list)


@dataclass
class ClockGroup:
    name: str
    doc: str
    clocks: list


@dataclass
class ClockRow:
    """One clock of the FPGA: its path, and the root it is traced to (or
    the problem that stopped the trace)."""

    path: str
    root: str | None
    problem: str | None


class Cdc:
    """The clock groups and crossings of the FPGA part def `top`."""

    def __init__(self, model: _JsonModel, top: str):
        self.model = model
        self.top = top
        self.groups = clock_groups(self.definition(top) or {})
        self.ends: dict[str, End] = {}
        self.parent: dict[str, str] = {}
        self.sets: dict[str, list[str]] = {}
        self.leaves: list[tuple[tuple, str]] = []
        self.build_graph()

    # ---------------------------------------------------------- the model

    def definition(self, name: str | None) -> dict | None:
        if not name:
            return None
        entry = self.model.defs.entry(short(name), kinds=("partDefs",))
        return entry.definition if entry else None

    def port_def(self, name: str | None) -> dict | None:
        if not name:
            return None
        entry = self.model.defs.entry(short(name), kinds=("portDefs",))
        return entry.definition if entry else None

    def parts_of(self, def_name: str) -> list[dict]:
        return (self.definition(def_name) or {}).get("parts", [])

    def part_type(self, sheet: str, part: str) -> str | None:
        found = [each for each in self.parts_of(sheet) if each["name"] == part]
        return short(found[0]["type"]) if found else None

    def ports_of(self, def_name: str | None) -> list[dict]:
        return (self.definition(def_name) or {}).get("ports", [])

    def generals(self, def_name: str | None) -> set[str]:
        definition = self.definition(def_name)
        return part_generals(self.model, definition) if definition else set()

    def is_sheet(self, def_name: str | None) -> bool:
        """As HA 2's isSheet: it has parts, or is a container kind."""
        definition = self.definition(def_name)
        if not definition or definition.get("isAbstract"):
            return False
        if definition.get("parts"):
            return True
        return bool(self.generals(def_name) & CONTAINER_KINDS)

    def is_leaf(self, def_name: str | None) -> bool:
        if self.is_sheet(def_name):
            return False
        return BOARD_KIND not in self.generals(def_name)

    def is_crossing_part(self, def_name: str | None) -> bool:
        return CROSSING_PART in self.generals(def_name)

    def base_port_def(self, type_name: str | None) -> dict | None:
        """The port def, or the one it mirrors (`conjugateOf`)."""
        definition = self.port_def(type_name)
        if definition and definition.get("conjugateOf"):
            return self.port_def(definition["conjugateOf"]) or definition
        return definition

    def parameter(self, type_name: str | None, name: str):
        """(declared, default) of a port def's parameter `name`."""
        definition = self.base_port_def(type_name)
        for attribute in (definition or {}).get("attributes", []):
            if attribute["name"] == name and "direction" not in attribute:
                return True, attribute.get("default")
        return False, None

    # ---------------------------------------------------------- port facts

    def category(self, port: dict) -> str | None:
        known = GLOBAL.get(short(port.get("type")))
        return known[0] if known else None

    def is_clock_end(self, end: End) -> bool:
        return self.category(end.port) == "clock"

    def pairable(self, port: dict) -> bool:
        if self.category(port) not in ("reset", "sysref"):
            return False
        return self.parameter(port.get("type"), "clock_port")[0]

    def is_async_reset(self, port: dict) -> bool:
        if self.category(port) != "reset":
            return False
        values = port.get("redefines", {})
        if "synchronous" in values:
            synchronous = values["synchronous"]
        else:
            synchronous = self.parameter(port.get("type"), "synchronous")[1]
        return not paired_clock(port) or synchronous is False

    def drives(self, end: End) -> bool:
        """A port def's own side drives (its mirror, `conjugateOf`, or a
        port written `conjugated`, receives); an FPGA pin the other way."""
        definition = self.port_def(end.port.get("type"))
        mirrored = bool(definition and definition.get("conjugateOf"))
        receives = mirrored != bool(end.port.get("conjugated"))
        return receives if end.is_pin else not receives

    # ---------------------------------------------------------- the connections

    def build_graph(self) -> None:
        for chain, sheet in self.sheet_levels(self.top, ()):
            self.add_level(chain, sheet)
        for path in list(self.parent):
            self.sets.setdefault(self.root(path), []).append(path)

    def sheet_levels(self, sheet: str, chain: tuple) -> list[tuple[tuple, str]]:
        levels = [(chain, sheet)]
        if len(chain) > MAX_DEPTH:
            return levels
        for part in self.parts_of(sheet):
            def_name = self.part_type(sheet, part["name"])
            if self.is_sheet(def_name):
                levels += self.sheet_levels(def_name, chain + (part["name"],))
        return levels

    def add_level(self, chain: tuple, sheet: str) -> None:
        if not chain:
            for port in self.ports_of(sheet):
                self.add_end(End(port_id(port), (), sheet, port, True))
        for part in self.parts_of(sheet):
            def_name = self.part_type(sheet, part["name"])
            if self.is_leaf(def_name):
                self.add_leaf(chain + (part["name"],), def_name)
        for first, second in self.wires_of(sheet):
            self.join(path_of(chain, first), path_of(chain, second))

    def add_leaf(self, chain: tuple, def_name: str) -> None:
        self.leaves.append((chain, def_name))
        for port in self.ports_of(def_name):
            path = ".".join(chain + (port_id(port),))
            self.add_end(End(path, chain, def_name, port, False))

    def add_end(self, end: End) -> None:
        self.ends[end.path] = end
        self.parent.setdefault(end.path, end.path)

    def wires_of(self, sheet: str) -> list[tuple[str, str]]:
        """The sheet's binds and connects whose two ends exist."""
        definition = self.definition(sheet) or {}
        wires = definition.get("connections", []) + definition.get("bindings", [])
        return [
            tuple(wire["ends"])
            for wire in wires
            if len(wire["ends"]) == 2
            and all(self.end_exists(sheet, end) for end in wire["ends"])
        ]

    def end_exists(self, sheet: str, text: str) -> bool:
        names = text.split(".")
        if len(names) == 1:
            return port_named(self.ports_of(sheet), names[0]) is not None
        if len(names) == 2:
            def_name = self.part_type(sheet, names[0])
            return def_name is not None and bool(
                port_named(self.ports_of(def_name), names[1])
            )
        return False

    def join(self, first: str, second: str) -> None:
        self.parent.setdefault(first, first)
        self.parent.setdefault(second, second)
        self.parent[self.root(first)] = self.root(second)

    def root(self, path: str) -> str:
        while self.parent[path] != path:
            path = self.parent[path]
        return path

    def members_of(self, path: str) -> list[str]:
        """The paths wired with `path` (itself too); only itself if unwired."""
        if path not in self.parent:
            return [path]
        return self.sets.get(self.root(path), [path])

    # ---------------------------------------------------------- an end's clock

    def with_clock(self, end: End) -> End:
        named = self.clock_named(end.port)
        if named.kind != "sync":
            return End(end.path, end.chain, end.def_name, end.port, end.is_pin, named)
        clock = self.clock_from(end, named.path)
        return End(end.path, end.chain, end.def_name, end.port, end.is_pin, clock)

    def clock_named(self, port: dict) -> Clock:
        """What the port says: Clock("sync", path=<its clock port's name>),
        or asynchronous, or not known."""
        if self.pairable(port):
            if self.category(port) == "reset" and self.is_async_reset(port):
                return Clock("async")
            name = paired_clock(port)
        elif is_asynchronous(port):
            return Clock("async")
        else:
            name = synchronous_to(port)
        return (
            Clock("sync", path=name) if name else Clock("unknown", why="no clock yet")
        )

    def clock_from(self, end: End, name: str) -> Clock:
        path = self.clock_path_of(end, name)
        if not path:
            return Clock("unknown", why=f"{name} is not connected")
        group = group_of(self.groups, path)
        return Clock("sync", path=path, group=group, domain=group or path)

    def clock_path_of(self, end: End, name: str) -> str | None:
        if end.is_pin:
            return name
        path = ".".join(end.chain + (name,))
        own = self.ends.get(path)
        if own and is_clock_output(own.port):
            return path
        if path not in self.parent:
            return None
        for member in self.sets.get(self.root(path), []):
            if self.is_clock_source(self.ends.get(member)):
                return member
        return None

    def is_clock_source(self, end: End | None) -> bool:
        if end is None or not self.is_clock_end(end):
            return False
        output = is_clock_output(end.port)
        return not output if end.is_pin else output

    # ---------------------------------------------------------- the crossings

    def crossings(self) -> list[Crossing]:
        reviews = reviews_of(self.definition(self.top) or {})
        found = self.wire_crossings() + self.inside_crossings()
        for crossing in found:
            self.add_review(crossing, reviews)
        return found

    def wire_crossings(self) -> list[Crossing]:
        found = []
        for members in self.sets.values():
            for launch, capture, via in self.pairs_of(members):
                crossing = self.crossing_of(launch, capture, via)
                if crossing:
                    found.append(crossing)
        return found

    def pairs_of(self, members: list[str]) -> list[tuple]:
        ends = [
            self.ends[path]
            for path in members
            if path in self.ends and not is_excluded(self.ends[path].port)
        ]
        if len(ends) < 2 or any(self.is_clock_end(end) for end in ends):
            return []
        via = sorted(
            (path for path in members if path not in self.ends),
            key=lambda path: len(path.split(".")),
        )
        drivers = [end for end in ends if self.drives(end)]
        launch = drivers[0] if drivers else ends[0]
        return [(launch, capture, via) for capture in ends if capture is not launch]

    def crossing_of(self, launch: End, capture: End, via: list) -> Crossing | None:
        launch, capture = self.with_clock(launch), self.with_clock(capture)
        if not crosses(launch.clock, capture.clock):
            return None
        return Crossing(
            key=f"{launch.path} -> {capture.path}",
            launch=launch,
            capture=capture,
            via=via,
            mitigations=self.mitigations_of(capture),
            synchronized=self.synchronized_of(capture),
        )

    def synchronized_here(self, capture: End) -> bool:
        """A CDC part synchronizes a wire into it where its port is
        asynchronous."""
        if not self.is_crossing_part(capture.def_name):
            return False
        return capture.clock.kind == "async"

    def synchronized_of(self, capture: End) -> dict | None:
        """Where a CDC part synchronizes the crossing: its clock side with
        wired outputs, and the ends that read them; none for a reset."""
        if capture.is_pin or not self.synchronized_here(capture):
            return None
        if self.category(capture.port) == "reset":
            return None
        sides = self.sides_of(capture.chain, capture.def_name)
        side = next((each for each in sides if each.outputs), None)
        if side is None:
            return None
        return {"clock": side.end, "reads": links_of(side, side.outputs)}

    # ---------------------------------------------------------- inside a part

    def sides_of(self, chain: tuple, def_name: str) -> list[Side]:
        """The part's data ports by clock, in the order of its ports."""
        sides: dict[str, Side] = {}
        for port in self.ports_of(def_name):
            if not self.is_data_through(port):
                continue
            members = self.members_of(".".join(chain + (port_id(port),)))
            if len(members) > 1:
                self.add_to_side(sides, port, self.peers_of(members), chain)
        return [
            self.side_end(chain, def_name, name, side) for name, side in sides.items()
        ]

    def is_data_through(self, port: dict) -> bool:
        if self.category(port) == "clock" or self.pairable(port):
            return False
        return not is_excluded(port)

    def add_to_side(self, sides: dict, port: dict, peers: list, chain: tuple) -> None:
        named = self.clock_named(port)
        if named.kind != "sync":
            return
        side = sides.setdefault(named.path, Side(end=None))
        is_output = self.drives(End("", chain, "", port, False))
        (side.outputs if is_output else side.inputs).append(port_id(port))
        side.peers[port_id(port)] = [
            peer for peer in peers if self.drives(peer) != is_output
        ]

    def peers_of(self, members: list[str]) -> list[End]:
        return [
            self.with_clock(self.ends[path]) for path in members if path in self.ends
        ]

    def side_end(self, chain: tuple, def_name: str, name: str, side: Side) -> Side:
        path = ".".join(chain + (name,))
        end = self.ends.get(path) or End(path, chain, def_name, {"name": name}, False)
        clocked = End(end.path, end.chain, end.def_name, end.port, end.is_pin)
        clocked.clock = self.clock_from(end, name)
        side.end = clocked
        return side

    def inside_crossings(self) -> list[Crossing]:
        found = []
        for chain, def_name in self.leaves:
            if self.is_crossing_part(def_name):
                found += self.inside_pairs(chain, def_name)
        return found

    def inside_pairs(self, chain: tuple, def_name: str) -> list[Crossing]:
        sides = self.sides_of(chain, def_name)
        found = []
        for first in [side for side in sides if side.inputs]:
            for second in [side for side in sides if side.outputs]:
                if second is not first and crosses(first.end.clock, second.end.clock):
                    found.append(self.inside_crossing(chain, def_name, (first, second)))
        return found

    def inside_crossing(self, chain: tuple, def_name: str, pair: tuple) -> Crossing:
        first, second = pair
        name = ".".join(chain)
        return Crossing(
            key=f"{first.end.path} -> {second.end.path}",
            launch=first.end,
            capture=second.end,
            via=[],
            mitigations=[self.part_claim(name, def_name)],
            inside={
                "part": name,
                "inputs": first.inputs,
                "outputs": second.outputs,
                "feeds": links_of(first, first.inputs),
                "reads": links_of(second, second.outputs),
            },
        )

    def unmarked_parts(self) -> list[dict]:
        """Leaf parts on clocks of different groups whose part def is not a
        ClockDomainCrossing part: {part, def_name, clocks}."""
        found = []
        for chain, def_name in self.leaves:
            if self.is_crossing_part(def_name):
                continue
            sides = self.sides_of(chain, def_name)
            domains = {
                side.end.clock.domain for side in sides if side.end.clock.kind == "sync"
            }
            if len(domains) > 1:
                clocks = [port_id(side.end.port) for side in sides]
                found.append(
                    {"part": ".".join(chain), "def_name": def_name, "clocks": clocks}
                )
        return found

    # ---------------------------------------------------------- claims and reviews

    def mitigations_of(self, capture: End) -> list[Claim]:
        if capture.is_pin:
            return []
        found = []
        if self.synchronized_here(capture):
            found.append(self.part_claim(".".join(capture.chain), capture.def_name))
        declared = self.declared_mitigation(capture)
        if declared:
            found.append(declared)
        elif is_asynchronous(capture.port):
            port = f"{capture.def_name}.{port_id(capture.port)}"
            text = f"{port} is asynchronous, but does not say how it copes"
            found.append(Claim("asynchronous port", text, ""))
        return found

    def part_claim(self, part: str, def_name: str) -> Claim:
        doc = ((self.definition(def_name) or {}).get("doc") or "").strip()
        text = f"{part} is a ClockDomainCrossing part ({def_name})"
        return Claim("CDC part", text, doc, def_name, is_part=True)

    def declared_mitigation(self, capture: End) -> Claim | None:
        if self.is_crossing_part(capture.def_name):
            return None
        said = mitigation_of(capture.port)
        if not said or not said[0]:
            return None
        kind, reason = said
        port = f"{capture.def_name}.{port_id(capture.port)}"
        return Claim(
            f"{kind} (by {capture.def_name})",
            f"{port} handles it ({kind})",
            reason.strip(),
            capture.def_name,
        )

    def add_review(self, crossing: Crossing, reviews: dict) -> None:
        status, doc = reviews.get(crossing.key, (TO_REVIEW, ""))
        crossing.status, crossing.review_doc = status, doc
        reasons = [claim.reason for claim in crossing.mitigations if claim.reason]
        crossing.suggestion = "\n".join(reasons)
        for end in (crossing.launch, crossing.capture):
            if end.clock.kind == "unknown":
                crossing.problems.append(f"{end.path}: {end.clock.why}")
        if status in ("mitigated", "notNeeded") and not doc.strip():
            crossing.problems.append("accepted without a justification")

    # ---------------------------------------------------------- the clocks

    def clock_rows(self) -> list[ClockRow]:
        """The FPGA's clocks, pins first, then by part in sheet order."""
        from hdl_architect.core.clock_nets import ClockNets

        nets = ClockNets(self.model, self.top)
        return [
            ClockRow(start.place.path(), *self.trace(nets, start.place))
            for start in nets.starts("clock")
        ]

    def trace(self, nets, place) -> tuple[str | None, str | None]:
        """(root, problem): back through clock arcs and wires to a pin or a
        source clock."""
        seen = set()
        for _ in range(8 * MAX_DEPTH):
            path = place.path()
            if path in seen:
                return None, f"a loop through {path}"
            seen.add(path)
            step = self.step_back(nets, place)
            if isinstance(step, tuple):
                return step
            place = step
        return None, f"too deep at {place.path()}"

    def step_back(self, nets, place):
        """The next place towards the root, or (root, problem)."""
        from hdl_architect.core.clock_nets import Place

        if "." not in place.end:
            if not place.chain:
                return place.path(), None
            (above, part), chain = place.chain[-1], place.chain[:-1]
            return self.driver_of(nets, Place(chain, above, f"{part}.{place.end}"))
        part, port = place.end.split(".", 1)
        def_name = nets.part_type(place.sheet, part)
        if nets.is_sheet(def_name):
            chain = place.chain + ((place.sheet, part),)
            return self.driver_of(nets, Place(chain, def_name, port))
        return self.through_leaf(nets, place, def_name)

    def through_leaf(self, nets, place, def_name: str):
        from hdl_architect.core.clock_nets import Place

        part, port_name = place.end.split(".", 1)
        port = port_named(self.ports_of(def_name), port_name) or {}
        if any(
            short(each["type"]) == CLOCK_SOURCE for each in port.get("metadata", [])
        ):
            return place.path(), None
        source = derived_from(port)
        inputs = [
            port_id(each)
            for each in self.ports_of(def_name)
            if self.category(each) == "clock" and not is_clock_output(each)
        ]
        if source not in inputs:
            return None, f"the clock arc of {place.path()} is not set"
        return self.driver_of(nets, Place(place.chain, place.sheet, f"{part}.{source}"))

    def driver_of(self, nets, place):
        source = nets.source_on_sheet(place)
        if source is None:
            return None, f"{place.path()} is not connected"
        return source


# ------------------------------------------------------------------ helpers


def port_named(ports: list[dict], name: str) -> dict | None:
    """The port whose identifier is `name`."""
    return next((port for port in ports if port_id(port) == name), None)


def port_id(port: dict) -> str:
    """A port usage's identifier, as wires name it: its short name, else its
    name (HA 2's portId)."""
    return port.get("shortName") or port["name"]


def path_of(chain: tuple, end_text: str) -> str:
    return ".".join(chain + tuple(end_text.split(".")))


def paired_clock(port: dict) -> str | None:
    value = port.get("redefines", {}).get("clock_port")
    return value if isinstance(value, str) else None


def is_excluded(port: dict) -> bool:
    return any(
        short(each["type"]) == EXCLUDE_FROM_HDL for each in port.get("metadata", [])
    )


def crosses(first: Clock, second: Clock) -> bool:
    """In different groups, either asynchronous, or a clock not known."""
    if first.kind != "sync" or second.kind != "sync":
        return True
    return first.domain != second.domain


def links_of(side: Side, ports: list[str]) -> list[End]:
    """The ends wired to `ports` on `side`."""
    return [end for port in ports for end in side.peers.get(port, [])]


def literal(value) -> str:
    """ "CdcStatus::needsFix" -> "needsFix" (a string or {"expr": ...})."""
    text = value.get("expr") if isinstance(value, dict) else value
    return str(text).split("::")[-1] if text else ""


def mitigation_of(port: dict) -> tuple[str, str] | None:
    """(kind, reason) its @Asynchronous says; None if it is not asynchronous."""
    for applied in port.get("metadata", []):
        if short(applied["type"]) == ASYNCHRONOUS:
            values = applied.get("values", {})
            return literal(values.get("mitigation")), values.get("reason") or ""
    return None


def clock_groups(definition: dict) -> list[ClockGroup]:
    found = []
    for attribute in definition.get("attributes", []):
        if short(attribute.get("type")) != CLOCK_GROUP:
            continue
        clocks = attribute.get("redefines", {}).get("clocks")
        found.append(
            ClockGroup(
                attribute["name"],
                attribute.get("doc") or "",
                clocks if isinstance(clocks, list) else [],
            )
        )
    return found


def group_of(groups: list[ClockGroup], path: str) -> str:
    return next((group.name for group in groups if path in group.clocks), "")


def reviews_of(definition: dict) -> dict[str, tuple[str, str]]:
    """The FPGA's CDC reviews by key: (status, doc)."""
    found = {}
    for attribute in definition.get("attributes", []):
        if short(attribute.get("type")) != CDC_REVIEW:
            continue
        values = attribute.get("redefines", {})
        key = f"{values.get('launch')} -> {values.get('capture')}"
        found[key] = (
            literal(values.get("status")) or TO_REVIEW,
            attribute.get("doc") or "",
        )
    return found


def group_problems(group: ClockGroup, rows: list[ClockRow]) -> list[str]:
    """No justification; clocks from different roots; clocks the FPGA has not."""
    problems = []
    if not group.doc.strip():
        problems.append("no justification yet: why are these clocks synchronous?")
    members = [row for row in rows if row.path in group.clocks]
    roots = sorted({row.root for row in members if row.root})
    if len(roots) > 1:
        problems.append(f"no common source: {', '.join(roots)}")
    known = {row.path for row in rows}
    unknown = [path for path in group.clocks if path not in known]
    if unknown:
        problems.append(f"not a clock of the FPGA: {', '.join(unknown)}")
    return problems

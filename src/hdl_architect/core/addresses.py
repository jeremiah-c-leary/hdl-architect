"""Memory maps (decision 14, 2026-11-27): where each block's registers are, from
each root.

The model (examples/fpga_one shows the shape):

- A memory-mapped bus's port def specializes the abstract port def
  MemoryMappedManager (`port def AxiLite :> MemoryMappedManager`). Its
  manager ports carry addresses; its subordinate ports (conjugated, or a
  `conjugateOf` port def) are what is addressed.
- A memory map starts at a root: the manager port of what addresses the
  design (a processor, a PCIe bridge). Its port def says so: it
  specializes the abstract port def MemoryMapRoot as well as its bus
  (`port def AxiLiteRoot :> AxiLite, MemoryMapRoot`; decided 2026-12-03,
  so an IP such as a processor comes with its roots). The port gives its
  map's name and the address its manager sees the map at, as values of
  MemoryMapRoot's attributes: `port csr : AxiLiteRoot { :>> map_name =
  "ps"; :>> base = 1073741824; }`. With no map_name, the map is named
  after the part and port (ps_csr). A design may have several roots.
- A crossbar says so: its part def specializes the abstract part def
  Crossbar as well as its kind (`part def AxiCrossbar1to2 :> VendorIp,
  Crossbar`; the kind says who owns its HDL, Crossbar what it does). Each
  wired manager port of a crossbar has an address window on its connection:
  `connect crossbar.m0 to csr.csr { attribute window : AddressWindow
  { :>> base = 0; :>> size = 4096; } }`. A window's base is an offset from
  the crossbar's own base, so a crossbar inside a subsystem is placed by
  the window above it (as SystemRDL's nested address maps are).
- Anything else reached is a leaf: its registers (its .rdl, the designer's)
  are in its window. A leaf with a manager port of its own (a DMA engine,
  say) has no windows on it: only a crossbar's manager ports do.

A subsystem is passed through: a window that reaches its port reaches what
that port is bound to inside it.

- A bus bridge says so too: its part def specializes the abstract part def
  BusBridge as well as its kind (`part def AxilClockConverter :> VendorIp,
  BusBridge`; the user, 2026-12-25: a vendor IP's CSR on its own clock needs
  one). It is passed through like a subsystem: a window that reaches its
  subordinate port reaches what its one manager port reaches, at the same
  address. It has no registers and no windows of its own; the same covers
  clock-domain, width and protocol converters.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.resources import part_def, part_generals, unqualified

MANAGER = "MemoryMappedManager"
CROSSBAR_DEF = "Crossbar"
BUS_BRIDGE_DEF = "BusBridge"
WINDOW = "AddressWindow"
ROOT = "MemoryMapRoot"

# What a block in a memory map is.
CROSSBAR = "crossbar"
REGISTERS = "registers"  # a leaf: its registers are in its window

# A port's role on a memory-mapped bus.
MANAGER_ROLE = "manager"
SUBORDINATE_ROLE = "subordinate"


@dataclass
class Via:
    """The connection a crossbar reaches a block over, where it is (for HA 2
    to edit its window): on part def `sheet`, between `ends`."""

    sheet: str
    ends: list[str]
    port: str  # the crossbar's manager port
    offset: int | None  # the window's base, from the crossbar's; None: not set
    size: int | None


@dataclass
class Block:
    """One block in a memory map, at its absolute address."""

    path: str  # FpgaOne.serial.regs
    definition: str
    base: int
    size: int | None  # None: reached with no window (straight from a root)
    role: str  # CROSSBAR or REGISTERS
    children: list[Block] = field(default_factory=list)
    sheet: str | None = None  # the part def it is a part of (its sheet)
    part: str | None = None  # its part name there
    via: Via | None = None  # None: reached straight from a root
    managers: list[str] = field(default_factory=list)  # a crossbar's, wired or not

    @property
    def window_set(self) -> bool:
        return self.via is None or self.via.offset is not None


@dataclass
class MemoryMap:
    """What one root reaches."""

    name: str
    root: str  # the root's port: FpgaOne.ps.csr
    base: int
    top: Block | None  # None: its port is not wired to anything
    port_def: str = ""  # the part def whose port is the root: ZynqPs
    port: str = ""  # that port: csr
    sheet: str = ""  # the part def the root's part is in: FpgaOne
    part: str | None = None  # that part: ps (None: the sheet's own port)
    has_base: bool = True  # False: its port gives no base (0 is used)


@dataclass
class AddressReport:
    maps: list[MemoryMap]
    problems: list[str]  # the map is wrong: the report fails
    warnings: list[str]  # worth a look, e.g. a window not aligned to its size
    flagged: list[str] = field(default_factory=list)  # blocks a problem is about
    unreached: list[str] = field(default_factory=list)  # blocks no map reaches
    unreached_places: list[tuple] = field(default_factory=list)  # (sheet, part)
    overlaps: list[tuple] = field(default_factory=list)  # (path, path)
    outside: list[str] = field(default_factory=list)  # windows past their crossbar's


@dataclass
class Place:
    """A part def where it is in the hierarchy: its parts' ends are refs
    there ("crossbar.m0"), its own ports' ends are bare ("csr")."""

    definition: dict
    path: str
    parent: Place | None = None
    part: str | None = None  # its part name in the parent


def address_report(search_path, top: str) -> AddressReport:
    """Every memory map of `top`, from each of its roots."""
    return address_report_of(_JsonModel(search_path), top)


def address_report_of(model: _JsonModel, top: str) -> AddressReport:
    """The same, for a model already read (the SDD's 4.1)."""
    report = AddressReport([], [], [])
    walk = MapWalk(model, report)
    top_place = Place(part_def(model, top), top)
    for root in walk.roots(top_place):
        report.maps.append(walk.memory_map(root))
    check_map_names(report)
    check_reached(walk, top_place, report)
    return report


def check_map_names(report: AddressReport) -> None:
    names = [memory_map.name for memory_map in report.maps]
    for name in sorted({name for name in names if names.count(name) > 1}):
        report.problems.append(f"two memory maps are named {name}")


def check_reached(walk: MapWalk, top: Place, report: AddressReport) -> None:
    """A block with a subordinate port that no map reaches: likely a wire
    missing. With no map at all, that is said once (no root), not per block."""
    if not report.maps:
        return
    reached = set(walk.bridges)
    for memory_map in report.maps:
        reached |= block_paths(memory_map.top)
    places = walk.unreached(top, reached)
    report.unreached = [place.path for place in places]
    report.unreached_places = [
        (place.parent.definition["name"], place.part) for place in places
    ]
    for path in report.unreached:
        report.warnings.append(f"{path}: no memory map reaches it")


def block_paths(block: Block | None) -> set[str]:
    if block is None:
        return set()
    found = {block.path}
    for child in block.children:
        found |= block_paths(child)
    return found


# ---------------------------------------------------------------- the walk


@dataclass
class Root:
    """A root's port, where it is, and what its MemoryMapRoot says."""

    place: Place
    ref: str  # its end in `place`: "ps.csr", or "csr" for the place's own
    name: str
    base: int
    port_def: str = ""  # the part def the port is on
    has_base: bool = True


@dataclass
class Hop:
    """Where a manager end leads over its wire: the subordinate end, and the
    window on the connection passed (None if there is none)."""

    place: Place
    ref: str
    window: dict | None
    ends: list[str] | None = None  # the connection's (None: over a binding)


class MapWalk:
    """Follows each root's bus through the hierarchy."""

    def __init__(self, model: _JsonModel, report: AddressReport):
        self.model = model
        self.report = report
        self.bridges: set[str] = set()  # the bus bridges passed through

    # ------------------------------------------------------------ the roots

    def roots(self, top: Place) -> list[Root]:
        """The top's own root ports, then its parts' (and theirs), in order."""
        found = [
            self.root(top, port_id(port), port, top.definition["name"])
            for port in top.definition.get("ports", [])
            if is_root_port(self.model, port)
        ]
        return found + self.part_roots(top)

    def part_roots(self, place: Place) -> list[Root]:
        found = []
        for part in place.definition.get("parts", []):
            definition = part_def(self.model, part["type"])
            for port in definition.get("ports", []):
                if is_root_port(self.model, port):
                    ref = f"{part['name']}.{port_id(port)}"
                    found.append(self.root(place, ref, port, definition["name"]))
            found += self.part_roots(self.inside(place, part))
        return found

    def root(self, place: Place, ref: str, port: dict, port_def: str) -> Root:
        values = port.get("redefines", {})
        name = values.get("map_name") or default_map_name(ref)
        if port_role(self.model, port) != MANAGER_ROLE:
            self.report.problems.append(
                f"{end_path(place, ref)}: a memory map root must be the manager "
                f"port of a memory-mapped bus (a port def :> {MANAGER})"
            )
        if "base" not in values:
            self.report.problems.append(
                f"memory map {name}: {end_path(place, ref)} has no base (the "
                "address its manager sees the map at)"
            )
        root = Root(place, ref, name, values.get("base", 0), port_def)
        root.has_base = "base" in values
        return root

    def memory_map(self, root: Root) -> MemoryMap:
        path = end_path(root.place, root.ref)
        port = root.ref.split(".")[-1]
        found = MemoryMap(root.name, path, root.base, None, root.port_def, port)
        found.has_base = root.has_base
        found.sheet = root.place.definition["name"]
        found.part = root.ref.split(".")[0] if "." in root.ref else None
        hop = self.hop(root.place, root.ref)
        if hop is None:
            self.report.problems.append(f"memory map {root.name}: {path} goes nowhere")
            return found
        size = window_size(hop.window)
        found.top = self.reached(hop, (root.base, size), set())
        return found

    # ------------------------------------------------------------ the wires

    def hop(self, place: Place, ref: str) -> Hop | None:
        """Where a manager end leads: over a connection, or through a
        binding into a part, or out to the part above."""
        for connection in place.definition.get("connections", []):
            if ref in connection["ends"]:
                far = other_end(connection, ref)
                window = window_attribute(connection)
                return Hop(place, far, window, list(connection["ends"]))
        for binding in place.definition.get("bindings", []):
            if ref in binding["ends"]:
                return self.through_binding(place, other_end(binding, ref))
        return None

    def through_binding(self, place: Place, far: str) -> Hop | None:
        """A part's port bound to this part def's own port: on, in the part
        above; else the binding leads into one of its parts."""
        if "." in far:
            return Hop(place, far, None)
        if place.parent is None:
            return None  # the top's own port: off the FPGA
        return self.hop(place.parent, f"{place.part}.{far}")

    # ------------------------------------------------------------ what is reached

    def reached(self, hop: Hop, window: tuple, seen: set) -> Block | None:
        """The block at a subordinate end, at (base, size): a subsystem's
        port leads inside it; a crossbar's windows lead on."""
        part_name, port_name = hop.ref.split(".", 1)
        part = find_part(hop.place.definition, part_name)
        place = self.inside(hop.place, part)
        key = (place.path, port_name)
        if key in seen:
            self.report.problems.append(f"{place.path}: the bus goes round in a loop")
            return None
        seen.add(key)  # on the way down: a loop comes back to it
        inner = bound_inside(place.definition, port_name)
        if inner is not None:
            found = self.reached(Hop(place, inner, hop.window, hop.ends), window, seen)
        else:
            found = self.block(place, port_name, (window, seen))
        seen.discard(key)  # reached again by another way is not a loop
        return found

    def block(self, place: Place, way_in: str, where: tuple) -> Block | None:
        (base, size), seen = where
        definition = place.definition["name"]
        if is_bus_bridge(self.model, place.definition):
            return self.through_bridge(place, way_in, where)
        hops = self.manager_hops(place, way_in)
        sheet = place.parent.definition["name"]
        if CROSSBAR_DEF not in part_generals(self.model, place.definition):
            self.refuse_windows(place, hops)
            return Block(
                place.path, definition, base, size, REGISTERS, [], sheet, place.part
            )
        crossbar = Block(
            place.path, definition, base, size, CROSSBAR, [], sheet, place.part
        )
        crossbar.managers = self.manager_ports(place, way_in)
        for manager, hop in hops:
            child = self.windowed(crossbar, (manager, hop), seen)
            if child is not None:
                crossbar.children.append(child)
        check_windows(crossbar, self.report)
        return crossbar

    def through_bridge(self, place: Place, way_in: str, where: tuple) -> Block | None:
        """What a bus bridge's one manager port reaches, in the same window."""
        window, seen = where
        self.bridges.add(place.path)
        managers = self.manager_ports(place, way_in)
        hops = self.manager_hops(place, way_in)
        self.refuse_windows(place, hops)
        if len(managers) != 1:
            self.report.problems.append(
                f"{place.path}: a bus bridge ({place.definition['name']} :> "
                f"{BUS_BRIDGE_DEF}) has one manager port; it has {len(managers)}"
            )
        if not hops:
            self.report.problems.append(
                f"{place.path}: the bus bridge goes nowhere (its manager port "
                "is not wired)"
            )
            return None
        return self.reached(hops[0][1], window, seen)

    def manager_hops(self, place: Place, way_in: str) -> list[tuple[str, Hop]]:
        """The part's wired manager ports, and where each leads."""
        hops = []
        for name in self.manager_ports(place, way_in):
            hop = self.hop(place.parent, f"{place.part}.{name}")
            if hop is not None:
                hops.append((name, hop))
        return hops

    def manager_ports(self, place: Place, way_in: str) -> list[str]:
        """The part's manager ports, wired or not (not the way in, nor roots)."""
        found = []
        for port in place.definition.get("ports", []):
            name = port_id(port)
            if name == way_in or is_root_port(self.model, port):
                continue
            if port_role(self.model, port) == MANAGER_ROLE:
                found.append(name)
        return found

    def refuse_windows(self, place: Place, hops: list[tuple[str, Hop]]) -> None:
        """A window from a part that is not a crossbar: it says nothing."""
        for manager, hop in hops:
            if hop.window is not None:
                self.report.problems.append(
                    f"{place.path}.{manager}: has an address window, but "
                    f"{place.definition['name']} is not a crossbar (a part def "
                    f":> {CROSSBAR_DEF})"
                )

    def windowed(self, crossbar: Block, wire: tuple, seen: set) -> Block | None:
        """What a crossbar's manager port reaches, in its window. With no
        window set it is still shown (at the crossbar's base, with no size),
        so HA 2 can draw the line to set it on."""
        manager, hop = wire
        values = (hop.window or {}).get("redefines", {})
        if hop.window is None:
            self.report.problems.append(
                f"{crossbar.path}.{manager}: no address window (every wired "
                "manager port of a crossbar needs one)"
            )
        offset = values.get("base") if hop.window is not None else None
        size = values.get("size")
        base = crossbar.base + (offset or 0)
        found = self.reached(hop, (base, size), seen)
        if found is not None and hop.ends is not None:
            found.via = Via(
                hop.place.definition["name"], hop.ends, manager, offset, size
            )
        return found

    def unreached(self, place: Place, reached: set) -> list[Place]:
        """The blocks under `place` with a subordinate port, not in `reached`;
        a subsystem is looked inside, not counted itself."""
        found = []
        for part in place.definition.get("parts", []):
            if not part.get("type"):
                continue
            inner = self.inside(place, part)
            if inner.definition.get("parts"):
                found += self.unreached(inner, reached)
            elif self.is_addressed(inner) and inner.path not in reached:
                found.append(inner)
        return found

    def is_addressed(self, place: Place) -> bool:
        return is_addressable(self.model, place.definition)

    def inside(self, place: Place, part: dict) -> Place:
        definition = part_def(self.model, part["type"])
        path = f"{place.path}.{part['name']}"
        return Place(definition, path, place, part["name"])


# ---------------------------------------------------------------- the checks


def check_windows(crossbar: Block, report: AddressReport) -> None:
    """A crossbar's windows: within its own, not overlapping, aligned."""
    placed = [c for c in crossbar.children if c.window_set and c.size is not None]
    for child in placed:
        check_inside(crossbar, child, report)
        check_aligned(crossbar, child, report)
    by_base = sorted(placed, key=lambda child: child.base)
    for first, second in zip(by_base, by_base[1:]):
        if first.base + first.size > second.base:
            report.problems.append(
                f"{crossbar.path}: the windows of {first.path} and {second.path} "
                f"overlap ({span_text(first)} and {span_text(second)})"
            )
            report.flagged += [first.path, second.path]
            report.overlaps.append((first.path, second.path))


def check_inside(crossbar: Block, child: Block, report: AddressReport) -> None:
    if crossbar.size is None or not crossbar.window_set:
        return
    if child.base + child.size > crossbar.base + crossbar.size:
        report.problems.append(
            f"{child.path}: its window ({span_text(child)}) ends outside "
            f"{crossbar.path}'s own ({span_text(crossbar)})"
        )
        report.flagged.append(child.path)
        report.outside.append(child.path)


def check_aligned(crossbar: Block, child: Block, report: AddressReport) -> None:
    """Many crossbars decode only a base that is a multiple of the size."""
    offset = child.base - crossbar.base
    if child.size and offset % child.size:
        report.warnings.append(
            f"{child.path}: its window's base ({address_text(child.base)}) is "
            f"not a multiple of its size ({size_text(child.size)})"
        )


# ---------------------------------------------------------------- the model


def is_addressable(model: _JsonModel, definition: dict) -> bool:
    """Has the part def a subordinate port on a memory-mapped bus?"""
    ports = definition.get("ports", [])
    return any(port_role(model, port) == SUBORDINATE_ROLE for port in ports)


def has_registers(model: _JsonModel, definition: dict) -> bool:
    """A leaf with registers of its own: addressable (a subordinate port on a
    memory-mapped bus), and neither a crossbar, a bus bridge nor a block with
    parts. Derived
    from the bus port, never stated (the user, 2026-12-07: no flag the
    architect sets). The one place every generator asks."""
    if definition.get("parts"):
        return False
    generals = part_generals(model, definition)
    if CROSSBAR_DEF in generals or BUS_BRIDGE_DEF in generals:
        return False
    return is_addressable(model, definition)


def is_bus_bridge(model: _JsonModel, definition: dict) -> bool:
    """Does the part def specialize BusBridge (directly or not)?"""
    return BUS_BRIDGE_DEF in part_generals(model, definition)


def port_role(model: _JsonModel, port: dict) -> str | None:
    """MANAGER_ROLE or SUBORDINATE_ROLE on a memory-mapped bus; None if the
    port is not on one."""
    if "type" not in port:
        return None
    name = port["type"]
    conjugated = bool(port.get("conjugated"))
    definition = port_def(model, name)
    if definition is not None and "conjugateOf" in definition:
        name = definition["conjugateOf"]
        conjugated = not conjugated
    if MANAGER not in port_generals(model, name):
        return None
    return SUBORDINATE_ROLE if conjugated else MANAGER_ROLE


def port_def(model: _JsonModel, name: str) -> dict | None:
    entry = model.defs.entry(name, kinds=("portDefs",))
    return entry.definition if entry is not None else None


def port_generals(model: _JsonModel, name: str) -> set[str]:
    """The names of a port def and of every port def it specializes,
    directly or not (the library's marks, such as MemoryMapRoot, by name)."""
    found: set[str] = set()
    seen: set[str] = set()
    pending = [name]
    while pending:
        entry = model.defs.entry(pending.pop(), kinds=("portDefs",))
        if entry is None or entry.qualified in seen:
            continue
        seen.add(entry.qualified)
        found.add(entry.name)
        pending += entry.definition.get("specializes", [])
    return found


def is_root_port(model: _JsonModel, port: dict) -> bool:
    """Is the port typed by a root's port def (one :> MemoryMapRoot)?"""
    if "type" not in port:
        return False
    return ROOT in port_generals(model, port["type"])


def default_map_name(ref: str) -> str:
    """A root's map name when its port gives none: its part and port, ps_csr."""
    return ref.replace(".", "_")


def window_attribute(connection: dict) -> dict | None:
    return typed_attribute(connection, WINDOW)


def typed_attribute(element: dict, type_name: str) -> dict | None:
    for attribute in element.get("attributes", []):
        if unqualified(attribute["type"]) == type_name:
            return attribute
    return None


def window_size(window: dict | None) -> int | None:
    if window is None:
        return None
    return window.get("redefines", {}).get("size")


def port_id(port: dict) -> str:
    """The identifier a port is referred to by (its shortName, if it has one)."""
    return port.get("shortName", port["name"])


def find_part(definition: dict, name: str) -> dict:
    for part in definition.get("parts", []):
        if part["name"] == name:
            return part
    raise KeyError(f"{definition['name']} has no part {name}")


def bound_inside(definition: dict, port_name: str) -> str | None:
    """The end inside a part def that its own port is bound to, if any."""
    for binding in definition.get("bindings", []):
        if port_name in binding["ends"]:
            far = other_end(binding, port_name)
            if "." in far:
                return far
    return None


def other_end(wire: dict, ref: str) -> str:
    first, second = wire["ends"]
    return second if first == ref else first


def end_path(place: Place, ref: str) -> str:
    return f"{place.path}.{ref}"


# ---------------------------------------------------------------- the text


def address_text(address: int) -> str:
    """0x4000_1000: hex, at least 8 digits, in groups of 4."""
    digits = f"{address:08X}"
    groups = []
    while digits:
        groups.insert(0, digits[-4:])
        digits = digits[:-4]
    return "0x" + "_".join(groups)


def size_text(size: int) -> str:
    """4 KiB, 1 MiB, ...; bytes if it is not a whole number of KiB."""
    for unit, scale in (("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if size >= scale and size % scale == 0:
            return f"{size // scale} {unit}"
    return f"{size} B"


def span_text(block: Block) -> str:
    end = block.base + block.size - 1
    return f"{address_text(block.base)}..{address_text(end)}"


# ---------------------------------------------------------------- for HA 2


def report_as_dict(report: AddressReport) -> dict:
    """The report as JSON for HA 2 (GET /api/addresses)."""
    return {
        "maps": [map_as_dict(memory_map) for memory_map in report.maps],
        "problems": report.problems,
        "warnings": report.warnings,
        "flagged": sorted(set(report.flagged)),
        "unreached": [
            {"path": path, "sheet": sheet, "part": part}
            for path, (sheet, part) in zip(report.unreached, report.unreached_places)
        ],
        "overlaps": [list(pair) for pair in report.overlaps],
    }


def map_as_dict(memory_map: MemoryMap) -> dict:
    top = memory_map.top
    return {
        "name": memory_map.name,
        "root": memory_map.root,
        "base": memory_map.base,
        "portDef": memory_map.port_def,
        "port": memory_map.port,
        "sheet": memory_map.sheet,
        "part": memory_map.part,
        "hasBase": memory_map.has_base,
        "top": block_as_dict(top) if top is not None else None,
    }


def block_as_dict(block: Block) -> dict:
    via = block.via
    return {
        "path": block.path,
        "definition": block.definition,
        "base": block.base,
        "size": block.size,
        "role": block.role,
        "sheet": block.sheet,
        "part": block.part,
        "windowSet": block.window_set,
        "via": None if via is None else {
            "sheet": via.sheet,
            "ends": via.ends,
            "port": via.port,
            "offset": via.offset,
            "size": via.size,
        },
        "managers": block.managers,
        "children": [block_as_dict(child) for child in block.children],
    }  # fmt: skip

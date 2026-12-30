"""Parts inside parts, for scenarios that go down and up the hierarchy (the
user, 2026-12-13: "I can see the sequence diagram going down and up the
hierarchy").

A part path names a part from the scenario's sheet down: "A.B.DAC_SPI" is
DAC_SPI in B in A (the feature chain `allocate goToRf.sendSpiWrite to
A.B.DAC_SPI.sendSpiWrite;`, SysON nestcheck-017). A port's wire is followed
to the part that takes what it carries: down through a part's binds when the
far end is a part with parts of its own, and up through the boundary when the
near end is bound to its container's port. Each frame edge passed is a
Crossing; the sequence view draws them.

The functions take `def_of(type reference, part def it is written in) -> part
def`, so the editor's operations and the report read the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

DefOf = Callable[[str, dict], dict | None]


@dataclass
class Crossing:
    """A frame edge passed: the part (path) whose boundary port it is."""

    frame: str
    port: str
    inward: bool


@dataclass
class Route:
    """Where a wire leads: a part's port (path, port), or the sheet's own
    port; neither when it has no one wire."""

    end: tuple[str, str] | None = None
    sheet_port: str | None = None
    crossings: list[Crossing] = field(default_factory=list)


def def_at(owner: dict, parts: list[str], def_of: DefOf) -> dict | None:
    """The part def of the part at `parts` (the sheet itself for [])."""
    current = owner
    for name in parts:
        part = find_part(current, name)
        if part is None:
            return None
        current = def_of(part["type"], current)
        if current is None:
            return None
    return current


def part_at(owner: dict, path: str, def_of: DefOf) -> dict | None:
    """The part usage a path names ("A.B.DAC_SPI")."""
    *outer, name = path.split(".")
    container = def_at(owner, outer, def_of)
    if container is None:
        return None
    return find_part(container, name)


def find_part(owner: dict, name: str) -> dict | None:
    return next((p for p in owner.get("parts", []) if p["name"] == name), None)


def wire_ends(owner: dict, here: str) -> list[str]:
    """The far ends of `owner`'s connections and binds at `here`."""
    found = []
    for wire in owner.get("connections", []) + owner.get("bindings", []):
        ends = wire["ends"]
        if here in ends:
            found.append(ends[1] if ends[0] == here else ends[0])
    return found


def trace(owner: dict, end: tuple, def_of: DefOf) -> Route:
    """Where a part's port (path, port) leads: up through its containers'
    boundaries, then down into the part at the far end. Nowhere (an empty
    Route) when it has no wire or leads to more than one place."""
    found = routes(owner, end, def_of)
    return found[0] if len(found) == 1 else Route()


def routes(owner: dict, end: tuple, def_of: DefOf) -> list[Route]:
    """Every place a part's port (path, port) leads: more than one where its
    wires fan out (a reset synchronizer's rst_out feeds every part; the
    button LED trial's J3, P1 2026-12-29)."""
    parts = end[0].split(".")
    return routes_up(owner, (parts, end[1]), Route(), def_of)


def routes_up(owner: dict, at: tuple, route: Route, def_of: DefOf) -> list[Route]:
    """From a part's port, over each of its wires in its container."""
    parts, port = at
    container = parts[:-1]
    inside = def_at(owner, container, def_of) or {}
    found = []
    for other in wire_ends(inside, f"{parts[-1]}.{port}"):
        found += route_to(owner, (container, other), copied(route), def_of)
    return found


def route_to(owner: dict, at: tuple, route: Route, def_of: DefOf) -> list[Route]:
    """Over one wire: down into a part, out to the sheet's own port, or up
    through the container's boundary."""
    container, other = at
    if "." in other:
        name, _, far_port = other.partition(".")
        return descend_all(owner, (container + [name], far_port), route, def_of)
    if not container:
        route.sheet_port = other
        return [route]
    route.crossings.append(Crossing(".".join(container), other, inward=False))
    return routes_up(owner, (container, other), route, def_of)


def copied(route: Route) -> Route:
    return Route(route.end, route.sheet_port, list(route.crossings))


def trace_from_sheet(owner: dict, port: str, def_of: DefOf) -> Route:
    """Where the sheet's own port leads, down to the part that takes it;
    nowhere (an empty Route) when it leads to more than one part."""
    found = routes_from_sheet(owner, port, def_of)
    return found[0] if len(found) == 1 else Route()


def routes_from_sheet(owner: dict, port: str, def_of: DefOf) -> list[Route]:
    """Every part the sheet's own port leads to, down to the part that takes
    it: more than one where its binds fan out (a subsystem's rst feeds every
    part inside; the P1 trial's ADC subsystem, 2026-12-29)."""
    found = []
    for end in wire_ends(owner, port):
        if "." in end:
            name, _, far_port = end.partition(".")
            found += descend_all(owner, ([name], far_port), Route(), def_of)
    return found


def descend_all(owner: dict, at: tuple, route: Route, def_of: DefOf) -> list[Route]:
    """Into a part with parts of its own, through its binds, to each part
    that has none (or that stops at a port bound to nothing inside): more
    than one where the binds fan out (a subsystem's rst feeds every part
    inside; the P1 trial's ADC, 2026-12-29)."""
    parts, port = at
    inside = def_at(owner, parts, def_of) or {}
    inner = [end for end in wire_ends(inside, port) if "." in end]
    if not inside.get("parts") or not inner:
        return [stop_at(at, route)]
    found = []
    for end in inner:
        name, _, far_port = end.partition(".")
        down = copied(route)
        down.crossings.append(Crossing(".".join(parts), port, inward=True))
        found += descend_all(owner, (parts + [name], far_port), down, def_of)
    return found


def stop_at(at: tuple, route: Route) -> Route:
    parts, port = at
    route.end = (".".join(parts), port)
    return route


def sheet_port_of(owner: dict, end: tuple, def_of: DefOf) -> str | None:
    """The sheet's own port a part's port (path, port) is wired to, through
    any containers' boundaries."""
    return trace(owner, end, def_of).sheet_port


def is_wired(owner: dict, source: tuple, target: tuple, def_of: DefOf) -> bool:
    """A wire leads from `source` (path, port; (None, port) for the sheet's
    own) to `target`, across any frames; or to a part with parts of its own
    it enters there (an action it performs itself, walked by its items)."""
    if source[0] is None:
        found = routes_from_sheet(owner, source[1], def_of)
    else:
        found = routes(owner, source, def_of)
    return any(leads_to(route, tuple(target)) for route in found)


def leads_to_part(route: Route, part: str) -> bool:
    """The route ends at the part (path), or enters it on the way."""
    entered = {c.frame for c in route.crossings if c.inward}
    return bool(route.end) and route.end[0] == part or part in entered


def leads_to(route: Route, target: tuple) -> bool:
    """The route ends at `target`, or enters it on the way (a part with
    parts of its own)."""
    entered = {(c.frame, c.port) for c in route.crossings if c.inward}
    return route.end == target or target in entered

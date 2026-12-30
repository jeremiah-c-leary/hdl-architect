"""A scenario as a tree of paths and branches (the user, 2026-12-12: "allow
the user to follow either branch until the end and then be able to come back
and continue the next branch ... Maybe it is a hierarchical tree so you can
see the entire path and its branches?").

Nothing here is stored. The tree is found from the scenario's order (0.17:
each step names the step it follows, `after`, and the scenario's accepts say
what comes in by the sheet's own ports), the leaves' Steps and the wires:

- A step's Steps fall into segments: a When (an accept) and the Thens and
  Ands (sends) after it, up to the next When. Its first segment runs when the
  step starts; each later one when what it waits for arrives.
- A path is a step that follows nothing, or one of the scenario's accepts:
  what comes in by a sheet port and continues the step that waits there.
- A segment's branches are the ports it sends on. Each leads over its wire to
  the sheet's own port (it ends), to a step that follows this one (walked),
  to a step that waits there (it continues it), or to a part nothing has
  walked yet (open: the walk can go on from there).
- After a segment, the step waits for its next When; from the top again when
  its Steps loop.

The item flows between steps, and to and from the sheet's ports, come from
the same tree (`flows`), for the sequence view.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core import part_paths
from hdl_architect.core.action_body import is_internal
from hdl_architect.core.actions import (
    DECOMPOSED,
    PERFORMED,
    ItemFlow,
    ItemPort,
    Step,
    handoff_text,
    own_item_type,
    unqualified,
)

ENDS = "ends"  # to the sheet's own port
WALKED = "walked"  # to a step that follows this one
CONTINUES = "continues"  # to a step that waits there
OPEN = "open"  # to a part nothing has walked yet
UNWIRED = "unwired"  # its port has no wire


@dataclass
class Send:
    item: str
    item_type: str | None
    port: str


@dataclass
class Segment:
    """A When (item def, port), or None at a start that sends first; and the
    sends up to the next When."""

    accept: tuple[str, str] | None
    sends: list[Send] = field(default_factory=list)
    internal: list[str] = field(default_factory=list)  # (0.22) its internal steps' text


@dataclass
class Leaf:
    step: Step
    part_def: dict
    segments: list[Segment]
    repeats: bool
    passes: bool = False  # no Steps of its own: it forwards what it takes


def segments_of(action: dict) -> list[Segment]:
    """The action def's Steps, cut before each When."""
    segments: list[Segment] = []
    for step in steps_in_order(action.get("steps", [])):
        if "accept" in step:
            segments.append(Segment((step["accept"], step["via"])))
            continue
        if not segments:
            segments.append(Segment(None))
        if is_internal(step):
            segments[-1].internal.append(step["doc"])
            continue
        send = step["send"]
        segments[-1].sends.append(Send(send, own_item_type(action, send), step["via"]))
    return segments


def steps_in_order(steps: list) -> list[dict]:
    """Every accept, send and (0.22) internal step, inside loops and forks too."""
    found = []
    for step in steps:
        inner = step.get("loop", step.get("fork"))
        if inner is not None:
            found += steps_in_order(inner)
        elif "accept" in step or "send" in step or is_internal(step):
            found.append(step)
    return found


def item_segments(step: Step) -> list[Segment]:
    """One segment from an action def without Steps: its first item in, and
    its items out (the part def's flows say their ports)."""
    ins = [item for item in step.items if item.direction == "in" and item.port]
    accept = (ins[0].item_type, ins[0].port) if ins else None
    sends = [
        Send(item.item, item.item_type, item.port)
        for item in step.items
        if item.direction == "out" and item.port
    ]
    return [Segment(accept, sends)]


def by_port(sends: list[Send]) -> list[tuple[str, list[Send]]]:
    """The sends grouped by the port they go on, in order."""
    groups: dict[str, list[Send]] = {}
    for send in sends:
        groups.setdefault(send.port, []).append(send)
    return list(groups.items())


def distinct(sends: list[Send]) -> list[Send]:
    """Each item once (a step that writes tuneMode twice sends one item)."""
    seen, found = set(), []
    for send in sends:
        if send.item not in seen:
            seen.add(send.item)
            found.append(send)
    return found


class ScenarioTree:
    """Builds the tree of one composed action def (a scenario) of `owner`."""

    def __init__(self, walk, owner: dict, action: dict, steps: list[Step]):
        self.walk, self.owner = walk, owner
        self.order = action.get("steps", [])
        self.leaves = {
            step.name: leaf for step in steps if (leaf := self.leaf(step)) is not None
        }
        self.fed: dict[str, int] = {}  # how many segments of each step have run
        self.waits: dict[str, dict] = {}  # what each step waits for now
        self.placed: set[str] = set()
        self.flows: list[ItemFlow] = []
        self.arrived: dict[str, str] = {}  # the kind of item each step was handed

    def leaf(self, step: Step) -> Leaf | None:
        if step.part is None or step.status not in (PERFORMED, DECOMPOSED):
            return None
        part_def, _ = self.walk.model.get(step.part_def, "partDefs", step.part_def)
        action = self.walk.action_def(step.action_def, part_def)
        own = segments_of(action)
        segments = own or item_segments(step)
        repeats = any("loop" in each for each in action.get("steps", []))
        return Leaf(step, part_def, segments, repeats, passes=not own)

    # ------------------------------------------------------------ the paths

    def build(self) -> dict:
        """{"paths": [...]}: in the order they were walked."""
        paths = []
        for entry in self.order:
            if "accept" in entry:
                paths.append(self.continued_path(entry))
            elif self.is_root(entry):
                paths.append(self.root_path(entry["action"]))
        for entry in self.order:
            if self.is_unplaced(entry):
                paths.append(self.unplaced_path(entry))
        return {"paths": paths}

    def is_root(self, entry: dict) -> bool:
        return "after" not in entry and entry.get("action") in self.leaves

    def is_unplaced(self, entry: dict) -> bool:
        name = entry.get("action")
        return name in self.leaves and name not in self.placed

    def root_path(self, name: str) -> dict:
        """A step that follows nothing: from the sheet's port wired to its
        first When, if one is; else it starts at its part."""
        self.placed.add(name)
        leaf = self.leaves[name]
        accept = leaf.segments[0].accept
        sheet_port = None
        if accept is not None:
            sheet_port = self.sheet_port((leaf.step.part, accept[1]))
        if sheet_port:
            self.from_sheet(sheet_port, leaf, accept)
        made = {
            "from": sheet_port,
            "continues": None,
            "crossings": self.crossings_from_sheet(sheet_port, leaf.step.part),
            "awaits": None if sheet_port else self.trace_back(leaf, accept),
        }
        made["node"] = self.node(name)
        return made

    def continued_path(self, entry: dict) -> dict:
        """What the sheet takes in by its port: it continues the step that
        waits for it there."""
        port = unqualified(entry["via"])
        name = self.waiting_for_sheet(port, entry["accept"])
        if name is None:
            self.walk.problem(
                f"{self.owner['name']}: the scenario takes "
                f"{unqualified(entry['accept'])} in by {port}, but no step waits "
                "for it there"
            )
            return {"from": port, "continues": None, "node": None}
        leaf = self.leaves[name]
        self.from_sheet(port, leaf, self.next_segment(leaf, wrap=True).accept)
        return {
            "from": port,
            "continues": name,
            "crossings": self.crossings_from_sheet(port, leaf.step.part),
            "node": self.node(name),
        }

    def unplaced_path(self, entry: dict) -> dict:
        """A step that follows one whose sends do not reach it."""
        name, after = entry["action"], entry["after"]
        self.placed.add(name)
        then = self.leaves[name].step
        if after in self.leaves:
            self.walk.problem(handoff_text(self.owner, self.leaves[after].step, then))
        else:
            self.walk.problem(
                f"{self.owner['name']}: {name} follows {after}, which is not a "
                "step of the scenario"
            )
        return {
            "from": None,
            "after": after,
            "continues": None,
            "node": self.node(name),
        }

    def waiting_for_sheet(self, port: str, item_type: str) -> str | None:
        """The started step whose next When takes the item by a port wired to
        the sheet's `port`."""
        for name, leaf in self.leaves.items():
            if not self.fed.get(name):
                continue
            accept = self.next_segment(leaf, wrap=True).accept
            if accept is None or not self.fits(item_type, accept[0]):
                continue
            if self.sheet_port((leaf.step.part, accept[1])) == port:
                return name
        return None

    # ------------------------------------------------------------ one segment

    def next_segment(self, leaf: Leaf, wrap: bool) -> Segment:
        """The segment that runs next; an empty one if its Steps are done."""
        ran = self.fed.get(leaf.step.name, 0)
        count = len(leaf.segments)
        if ran < count:
            return leaf.segments[ran]
        if wrap and leaf.repeats:
            return leaf.segments[ran % count]
        return Segment(None)

    def node(self, name: str) -> dict:
        """The step's next segment runs: what it sends, and what it waits for then."""
        leaf = self.leaves[name]
        ran = self.fed.get(name, 0)
        segment = self.next_segment(leaf, wrap=True)
        if name in self.waits:
            self.waits.pop(name)["continued"] = True
        self.fed[name] = ran + 1
        made = {
            "step": name,
            "part": leaf.step.part,
            "actionDef": leaf.step.action_def,
            "performedAs": leaf.step.performed_as,
            "again": ran >= len(leaf.segments),
            "accept": accept_dict(segment.accept),
            "internal": list(segment.internal),
            "wait": self.wait_after(leaf),
        }
        sends = self.passed_on(leaf, segment)
        made["branches"] = [
            self.branch(leaf, port, each) for port, each in by_port(sends)
        ]
        return made

    def passed_on(self, leaf: Leaf, segment: Segment) -> list[Send]:
        """What the segment sends. A step that forwards what it takes (a
        crossbar's ForwardWriteResponse: in and out the same item def, no
        Steps of its own) sends the kind it was handed: a block's
        RegisterWriteError stays an error through the crossbar to HOST (the
        P1 trial, 2026-12-29)."""
        kind = self.arrived.pop(leaf.step.name, None)
        if not (leaf.passes and kind and segment.accept):
            return segment.sends
        general = unqualified(segment.accept[0])
        if general not in self.walk.item_line(kind):
            return segment.sends
        return [self.as_kind(send, general, kind) for send in segment.sends]

    @staticmethod
    def as_kind(send: Send, general: str, kind: str) -> Send:
        if unqualified(send.item_type or "") != general:
            return send
        return Send(send.item, kind, send.port)

    def wait_after(self, leaf: Leaf) -> dict | None:
        """What the step waits for after this segment; None if it is done."""
        accept = self.next_segment(leaf, wrap=True).accept
        if accept is None:
            return None
        item_type, port = accept
        wait = {
            "item": unqualified(item_type),
            "port": port,
            "again": self.fed[leaf.step.name] >= len(leaf.segments),
            "from": self.senders((leaf.step.part, port)),
            "continued": False,
            "traceBack": self.trace_back(leaf, accept),
        }
        self.waits[leaf.step.name] = wait
        return wait

    # ------------------------------------------------------------ one branch

    def branch(self, leaf: Leaf, port: str, sends: list[Send]) -> dict:
        """Where the sends on one port go."""
        made = {
            "port": port,
            "items": [send.item for send in distinct(sends)],
            "state": UNWIRED,
            "to": None,
            "next": [],
        }
        reached = part_paths.routes(
            self.owner, (leaf.step.part, port), self.walk.def_of
        )
        if len(reached) > 1:
            return self.fan_out(leaf, made, (sends, reached))
        route = self.route((leaf.step.part, port))
        made["crossings"] = crossing_dicts(route.crossings)
        if route.sheet_port:
            made.update(state=ENDS, to=route.sheet_port)
            self.to_sheet(leaf, sends, route.sheet_port)
            return made
        if route.end is None:
            return made
        part, at_port = route.end
        made.update(state=OPEN, to=f"{part}.{at_port}")
        made["at"] = {"part": part, "port": at_port}
        made["arriving"] = self.arriving(leaf, sends[0])
        self.follow(leaf, made, sends)
        return made

    def fan_out(self, leaf: Leaf, made: dict, sent: tuple) -> dict:
        """The port feeds more than one part (a reset net): the branch is
        walked once a step at any of them takes what is sent (the user,
        2026-12-29: one is enough); until then it is open, and the walk
        picks the part (`fanOut`, each {part, port})."""
        sends, reached = sent
        ends = [route.end for route in reached if route.end is not None]
        made.update(state=OPEN, to=f"{len(ends)} parts", at=None)
        made["fanOut"] = [{"part": part, "port": port} for part, port in ends]
        made["arriving"] = self.arriving(leaf, sends[0])
        made["crossings"] = []
        for route in reached:
            if route.end is not None:
                self.follow_to(leaf, made, (sends, route))
        return made

    def follow_to(self, leaf: Leaf, made: dict, sent: tuple) -> None:
        """One of a fan-out's places: the steps there that take what is sent."""
        sends, route = sent
        part, at_port = route.end
        branch = {"at": {"part": part, "port": at_port}, "next": [], "state": OPEN}
        self.follow(leaf, branch, sends)
        if not branch["next"]:
            return
        if not made["next"]:
            made.update(at=branch["at"], to=f"{part}.{at_port}")
            made["crossings"] = crossing_dicts(route.crossings)
        made["next"] += branch["next"]
        made["state"] = branch["state"]

    # ------------------------------------------------------------ the wires

    def route(self, end: tuple) -> part_paths.Route:
        """Where a part's port leads, across frames (2026-12-13)."""
        return part_paths.trace(self.owner, end, self.walk.def_of)

    def sheet_port(self, end: tuple) -> str | None:
        return self.route(end).sheet_port

    def senders(self, end: tuple) -> list[str]:
        """Where what a When waits for comes from: the sheet's port, or a
        part's port (path.port)."""
        route = self.route(end)
        if route.sheet_port:
            return [route.sheet_port]
        if route.end:
            return [".".join(route.end)]
        return []

    # ------------------------------------------------------------ tracing back

    def trace_back(self, leaf: Leaf, accept: tuple | None) -> dict | None:
        """What a When waits for comes from a part nothing has picked an
        action for yet: that part, its port, and its action defs that send
        the item there (the user, 2026-12-12: "reaching back into the design
        asking for an action"). None from the sheet, a walked part, or no
        wire."""
        if accept is None:
            return None
        item_type, port = accept
        route = self.route((leaf.step.part, port))
        if route.end is None or self.has_step_on(route.end[0]):
            return None
        part, sender_port = route.end
        return {
            "part": part,
            "port": sender_port,
            "item": unqualified(item_type),
            "crossings": crossing_dicts(route.crossings),
            "choices": self.sending_actions(route.end, item_type),
        }

    def has_step_on(self, part: str) -> bool:
        return any(each.step.part == part for each in self.leaves.values())

    def sending_actions(self, end: tuple, item_type: str) -> list[dict]:
        """The part's action defs with Steps that send the item on the port."""
        found = part_paths.part_at(self.owner, end[0], self.walk.def_of)
        if found is None:
            return []
        definition, _ = self.walk.model.get(found["type"], "partDefs", found["type"])
        choices = []
        for perform in definition.get("performs", []):
            action = self.walk.action_def(perform["type"], definition)
            if self.sends_on(action, end[1], item_type):
                choices.append(
                    {"actionDef": action["name"], "performedAs": perform["name"]}
                )
        return choices

    def sends_on(self, action: dict, port: str, item_type: str) -> bool:
        return any(
            send.port == port and self.fits(send.item_type, item_type)
            for segment in segments_of(action)
            for send in segment.sends
        )

    def crossings_from_sheet(self, port: str | None, part: str) -> list[dict]:
        """The frame edges from the sheet's port down to the part the path
        starts at (one of several where the port fans out)."""
        if port is None:
            return []
        found = part_paths.routes_from_sheet(self.owner, port, self.walk.def_of)
        if len(found) == 1:
            return crossing_dicts(found[0].crossings)
        for route in found:
            if part_paths.leads_to_part(route, part):
                return crossing_dicts(route.crossings)
        return []

    def follow(self, leaf: Leaf, branch: dict, sends: list[Send]) -> None:
        """The steps the branch leads to: those that follow this one, else a
        step that waits there."""
        end = (branch["at"]["part"], branch["at"]["port"])
        for child in self.children_of(leaf.step.name):
            if self.reaches(child, end, sends):
                self.note_arrival(child, sends)
                self.placed.add(child)
                self.hand_off(leaf, sends, child)
                branch["next"].append(self.node(child))
                branch["state"] = WALKED
        if branch["next"]:
            return
        waiting = self.waiting_at(end, sends)
        if waiting is not None:
            self.note_arrival(waiting, sends)
            self.hand_off(leaf, sends, waiting)
            branch["next"].append(self.node(waiting))
            branch["state"] = CONTINUES

    def children_of(self, name: str) -> list[str]:
        return [
            entry["action"]
            for entry in self.order
            if entry.get("after") == name
            and entry["action"] in self.leaves
            and entry["action"] not in self.placed
        ]

    def note_arrival(self, name: str, sends: list[Send]) -> None:
        """The kind of item the step is handed, for a step that forwards it."""
        kinds = [send.item_type for send in sends if send.item_type]
        if kinds:
            self.arrived[name] = unqualified(kinds[0])

    def reaches(self, name: str, end: tuple, sends: list[Send]) -> bool:
        """The step starts with a When at `end` that takes what is sent."""
        leaf = self.leaves[name]
        accept = leaf.segments[0].accept
        if leaf.step.part != end[0] or accept is None or accept[1] != end[1]:
            return False
        return any(self.fits(send.item_type, accept[0]) for send in sends)

    def waiting_at(self, end: tuple, sends: list[Send]) -> str | None:
        """A started step at `end` whose next When takes what is sent (its
        Steps from the top again only by the sheet's accepts)."""
        for name, leaf in self.leaves.items():
            if leaf.step.part != end[0] or not self.fed.get(name):
                continue
            accept = self.next_segment(leaf, wrap=False).accept
            if accept is None or accept[1] != end[1]:
                continue
            if any(self.fits(send.item_type, accept[0]) for send in sends):
                return name
        return None

    def fits(self, sent: str | None, accepted: str | None) -> bool:
        """The item sent is the one accepted, or a kind of it (either way)."""
        if not sent or not accepted:
            return True
        return unqualified(accepted) in self.walk.item_line(sent) or (
            unqualified(sent) in self.walk.item_line(accepted)
        )

    def arriving(self, leaf: Leaf, send: Send) -> str | None:
        """The port's own item the send goes as, by its name on the port."""
        item = ItemPort(send.item, send.item_type or "", "out", send.port)
        return self.walk.carrying_item(leaf.part_def, item)

    # ------------------------------------------------------------ the flows

    def from_sheet(self, sheet_port: str, leaf: Leaf, accept: tuple | None) -> None:
        if accept is None:
            return
        item_type, port = accept
        made = ItemFlow(
            None, sheet_port, leaf.step.name, unqualified(item_type), item_type
        )
        made.source_end, made.target_end = (None, sheet_port), (leaf.step.part, port)
        made.wired = made.found = True
        self.flows.append(made)

    def to_sheet(self, leaf: Leaf, sends: list[Send], sheet_port: str) -> None:
        for send in distinct(sends):
            made = ItemFlow(
                leaf.step.name, send.item, None, sheet_port, send.item_type or ""
            )
            made.source_end = (leaf.step.part, send.port)
            made.target_end = (None, sheet_port)
            made.wired = made.found = True
            self.flows.append(made)

    def hand_off(self, leaf: Leaf, sends: list[Send], name: str) -> None:
        then = self.leaves[name]
        accept = self.next_segment(then, wrap=False).accept
        if accept is None:
            return
        for send in distinct(sends):
            made = ItemFlow(
                leaf.step.name,
                send.item,
                name,
                unqualified(accept[0]),
                send.item_type or "",
            )
            made.source_end = (leaf.step.part, send.port)
            made.target_end = (then.step.part, accept[1])
            made.wired = made.found = True
            self.flows.append(made)


def crossing_dicts(crossings: list[part_paths.Crossing]) -> list[dict]:
    """The frame edges an arrow crosses, for the sequence view."""
    return [
        {"frame": each.frame, "port": each.port, "inward": each.inward}
        for each in crossings
    ]


def accept_dict(accept: tuple | None) -> dict | None:
    if accept is None:
        return None
    return {"item": unqualified(accept[0]), "port": accept[1]}

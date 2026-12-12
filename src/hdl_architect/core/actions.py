"""Performed actions: what a part def does, step by step, and through which
ports. (HA 1 called these features and feature arcs.)

The model (examples/wifi_router shows it):

- A part def performs actions: `perform action readSensor : ReadSensor;`.
- A port declares the items it carries (`port temp_read : Axi4LiteSubordinate
  { in item request : TemperatureRequest; out item temperature : Temperature; }`),
  and the part def's flows say which port each of the action's items enters
  or leaves by: `flow from temp_read.request to readSensor.request;`,
  `flow from readSensor.temperature to temp_read.temperature;`.
- An action def with steps is composed: each step is allocated to a part of
  the part def that performs it, and that part's def must perform the step's
  action def. The allocation names the part's perform usage
  (`allocate readTemperature.readSensor to temp_if.readSensor;`), so a part
  that performs one action def several times (a crossbar forwarding to each
  of its managers) says which; an allocation to the part alone
  (`allocate readTemperature.readSensor to temp_if;`, before schema 0.12)
  means its first perform of the step's action def. A flow
  between steps on two parts travels on the wire between their ports; an item
  of the action itself enters or leaves at the sheet's edge, on a wire from
  the sheet's port to the step's part.
- A leaf whose action def has steps of its own (0.16: `accept : Assert via
  prepare_tune;`, `send tuneMode via dac_spi;`) says its ports there: its
  items are read from its accepts and sends, not from flows. A composed
  action def whose order is given (0.17: `first a then b;`) passes an item
  from one step to the next wherever the first sends on a port wired to a
  port the next accepts it on: the flows are found, not drawn.
- A step is "to break down" when its part is a roll-up block (with parts, or
  of a roll-up kind) and the step's action def has no steps yet: the design
  is described one level at a time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.port_items import loader_port_defs, port_items
from hdl_architect.core.resources import ROLL_UP_KINDS, part_generals

# A step's status: how far its part's side is described.
PERFORMED = "performed"  # a leaf performs it
DECOMPOSED = "decomposed"  # its action def has steps of its own, on parts
TO_BREAK_DOWN = "to break down"  # a roll-up block performs it, no steps yet
NOT_PERFORMED = "not performed"  # its part's def does not perform it
NOT_ALLOCATED = "not allocated"  # no part does it


@dataclass
class AllocatedStep:
    """A step's action def, and the perform usage its allocation names
    (None: the allocation names the part alone)."""

    action_def: str | None
    performed_as: str | None = None


@dataclass
class ItemPort:
    """An action's item and the port it enters or leaves by (None: not said)."""

    item: str
    item_type: str
    direction: str  # "in" or "out"
    port: str | None
    port_item: str | None = None  # the port's own item it travels as


# Where an item crosses a part's boundary: (part, port); (None, port) is the
# sheet's own port.
End = tuple[Optional[str], str]


@dataclass
class ItemFlow:
    """An item passing from one step to the next, or between a step and the
    edge (the action's own item, through the sheet's port). A step of None is
    the edge. `wired`: a wire carries it (True), none does (False), or it is
    not known (None: a port not said, or a step not allocated)."""

    source: str | None  # the step it leaves
    source_item: str  # its name there
    target: str | None  # the step it enters
    target_item: str  # its name there
    item_type: str
    source_end: End | None = None
    target_end: End | None = None
    wired: bool | None = None
    found: bool = False  # found from steps' ports and wires (0.17), not drawn


@dataclass
class Step:
    """One step of a composed action: who performs it, and how."""

    name: str
    action_def: str
    part: str | None
    part_def: str | None
    status: str
    items: list[ItemPort] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)  # when DECOMPOSED
    flows: list[ItemFlow] = field(default_factory=list)  # between those steps
    performed_as: str | None = None  # the part def's perform usage that does it


@dataclass
class PerformedAction:
    """An action a part def performs: its items' ports, and its steps."""

    owner: str  # the part def
    name: str  # the perform usage
    action_def: str
    items: list[ItemPort]
    steps: list[Step]
    flows: list[ItemFlow] = field(default_factory=list)  # between its steps


@dataclass
class ActionReport:
    actions: list[PerformedAction]
    problems: list[str]


def action_report(search_path, top: str) -> ActionReport:
    """Every action `top` performs, its steps all the way down, and problems."""
    model = _JsonModel(search_path)
    walk = ActionWalk(model)
    owner, _ = model.get(top, "partDefs", top)
    actions = [walk.performed(owner, perform) for perform in owner.get("performs", [])]
    return ActionReport(actions, walk.problems)


class ActionWalk:
    """Walks the performed actions and their steps, collecting problems."""

    def __init__(self, model: _JsonModel):
        self.model = model
        self.problems: list[str] = []

    def problem(self, text: str) -> None:
        if text not in self.problems:
            self.problems.append(text)

    # ------------------------------------------------------------ one action

    def performed(self, owner: dict, perform: dict) -> PerformedAction:
        action = self.action_def(perform["type"], owner)
        items = self.items_of(owner, perform["name"], action)
        steps = self.steps_of(owner, perform["name"], action)
        flows = self.flows_of(owner, perform["name"], action, steps)
        return PerformedAction(
            owner["name"], perform["name"], action["name"], items, steps, flows
        )

    def action_def(self, name: str, context: dict) -> dict:
        """The action def a reference means, read where it is written (a part
        def sees the action defs it owns first, 0.13)."""
        return self.model.resolve(name, "actionDefs", context).definition

    def items_of(self, owner: dict, perform_name: str, action: dict) -> list[ItemPort]:
        """The action's items, each with the port of `owner` it uses: from
        its steps when it has a body (0.16), else from `owner`'s flows."""
        if has_body(action):
            return self.body_items(owner, action)
        items = [
            item_port(owner, perform_name, parameter)
            for parameter in action.get("parameters", [])
        ]
        for item in items:
            self.check_item_port(owner, perform_name, item)
        return items

    def check_item_port(self, owner: dict, perform_name: str, item: ItemPort) -> None:
        if item.port is None:
            self.problem(no_port_text(owner["name"], perform_name, item))
        elif not carries(owner, item, loader_port_defs(self.model)):
            self.problem(
                f"{owner['name']}: port {item.port} does not carry "
                f"{item.direction} item {item.port_item}"
            )

    def body_items(self, owner: dict, action: dict) -> list[ItemPort]:
        """One item per accept and per send, with the port it names (once each)."""
        items: list[ItemPort] = []
        for step in body_steps_of(action.get("steps", [])):
            made = self.body_item(owner, action, step)
            if all(vars(made) != vars(other) for other in items):
                items.append(made)
        for item in items:
            self.check_item_port(owner, action["name"], item)
        return items

    def body_item(self, owner: dict, action: dict, step: dict) -> ItemPort:
        if "accept" in step:
            type_ = step["accept"]
            made = ItemPort(unqualified(type_), type_, "in", step["via"])
        else:
            type_ = own_item_type(action, step["send"])
            made = ItemPort(step["send"], type_, "out", step["via"])
        made.port_item = self.carrying_item(owner, made)
        return made

    def carrying_item(self, owner: dict, item: ItemPort) -> str | None:
        """The port's own item the action's item travels as (a SpiWrite as a
        SpiTransfer); None if the port carries no such item that way."""
        port = next(
            (u for u in owner.get("ports", []) if ident_of(u) == item.port), None
        )
        if port is None:
            return None
        line = self.item_line(item.item_type)
        for declared in port_items(loader_port_defs(self.model), port):
            if declared["direction"] == item.direction and (
                unqualified(declared.get("type")) in line
            ):
                return declared["name"]
        return None

    def item_line(self, type_: str | None) -> list[str]:
        """An item def and those it specializes, nearest first (bare names)."""
        line, pending = [], [type_] if type_ else []
        while pending:
            name = unqualified(pending.pop(0))
            if name in line:
                continue
            line.append(name)
            entry = self.model.defs.get(name)
            if entry is not None and entry[0] == "itemDefs":
                pending += entry[1].get("specializes", [])
        return line

    # ------------------------------------------------------------ its steps

    def steps_of(self, owner: dict, perform_name: str, action: dict) -> list[Step]:
        return [
            self.step(owner, perform_name, step, action)
            for step in action.get("actions", [])
        ]

    def step(self, owner: dict, perform_name: str, step: dict, action: dict) -> Step:
        where = f"{owner['name']}: {perform_name}.{step['name']}"
        step_ref = f"{perform_name}.{step['name']}"
        part = allocated_part(owner, step_ref)
        if part is None:
            self.problem(f"{where} is not allocated to a part")
            return Step(step["name"], step.get("type", ""), None, None, NOT_ALLOCATED)
        part_def_name = unqualified(part["type"])
        performed_as = allocated_perform_name(owner, step_ref)
        performance = self.performance_of(
            part["type"], AllocatedStep(step.get("type"), performed_as), action
        )
        if performance is None:
            self.problem(not_performed_text(where, part_def_name, step, performed_as))
            return Step(
                step["name"],
                step.get("type", ""),
                part["name"],
                part_def_name,
                NOT_PERFORMED,
            )
        return self.performed_step(step, part, performance)

    def performance_of(
        self, part_type: str, step: AllocatedStep, action: dict
    ) -> dict | None:
        """The part def's perform usage the step is allocated to, or None.
        The step's action def is read in the action that has the step, a
        perform's in its part def: owned action defs share names (0.13)."""
        definition, _ = self.model.get(part_type, "partDefs", part_type)

        def same(perform_type: str, step_type: str) -> bool:
            performed = self.model.resolve(perform_type, "actionDefs", definition)
            wanted = self.model.resolve(step_type, "actionDefs", action)
            return performed.qualified == wanted.qualified

        return perform_for_step(definition, step, same)

    def performed_step(self, step: dict, part: dict, perform: dict) -> Step:
        part_def, _ = self.model.get(part["type"], "partDefs", part["type"])
        action = self.action_def(perform["type"], part_def)
        made = Step(
            step["name"], action["name"], part["name"], part_def["name"], PERFORMED
        )
        made.performed_as = perform["name"]
        made.items = self.items_of(part_def, perform["name"], action)
        if action.get("actions"):
            made.status = DECOMPOSED
            inside = self.performed(part_def, perform)
            made.steps, made.flows = inside.steps, inside.flows
        elif self.is_roll_up(part_def):
            made.status = TO_BREAK_DOWN
        return made

    def is_roll_up(self, definition: dict) -> bool:
        if definition.get("parts"):
            return True
        return bool(ROLL_UP_KINDS & part_generals(self.model, definition))

    # ------------------------------------------------------------ flows and wires

    def flows_of(
        self, owner: dict, perform_name: str, action: dict, steps: list[Step]
    ) -> list[ItemFlow]:
        """Every item that moves between steps, or to or from the edge, and
        whether a wire carries it (a missing wire is a problem)."""
        by_name = {step.name: step for step in steps}
        flows = [
            self.step_flow(owner, flow, by_name) for flow in action.get("flows", [])
        ]
        if is_ordered(action):
            flows += self.found_flows(owner, action, by_name)
        for binding in action.get("bindings", []):
            flows.append(
                self.edge_flow(owner, (perform_name, action), binding, by_name)
            )
        return flows

    def found_flows(self, owner: dict, action: dict, by_name: dict) -> list[ItemFlow]:
        """The flows the order and the wires give (0.17): from each step to
        the next, and between a step and the sheet's own ports."""
        order = [
            by_name[s["action"]] for s in action["steps"] if s["action"] in by_name
        ]
        flows = []
        for index, step in enumerate(order):
            if index == 0:
                flows += self.from_sheet(owner, step)
            if index + 1 < len(order):
                flows += self.hand_off(owner, step, order[index + 1])
            flows += self.to_sheet(owner, step)
        return flows

    def hand_off(self, owner: dict, first: Step, then: Step) -> list[ItemFlow]:
        """What `first` sends that `then` accepts, over a wire between them."""
        found = [
            wired_flow((first, out), (then, inn))
            for out in step_items(first, "out")
            for inn in step_items(then, "in")
            if has_wire(owner, (first.part, out.port), (then.part, inn.port))
            and self.fits(out, inn)
        ]
        if not found and first.part and then.part:
            self.problem(handoff_text(owner, first, then))
        return found

    def fits(self, out: ItemPort, inn: ItemPort) -> bool:
        """The item sent is the one accepted, or a kind of it (either way)."""
        return unqualified(inn.item_type) in self.item_line(out.item_type) or (
            unqualified(out.item_type) in self.item_line(inn.item_type)
        )

    def from_sheet(self, owner: dict, step: Step) -> list[ItemFlow]:
        """The first step's accepts that come in by a wire from the sheet's port."""
        flows = []
        for inn in step_items(step, "in"):
            sheet_port = sheet_port_at(owner, (step.part, inn.port))
            if sheet_port:
                made = ItemFlow(None, sheet_port, step.name, inn.item, inn.item_type)
                made.source_end, made.target_end = (None, sheet_port), (
                    step.part,
                    inn.port,
                )
                made.wired = made.found = True
                flows.append(made)
        return flows

    def to_sheet(self, owner: dict, step: Step) -> list[ItemFlow]:
        """A step's sends that leave by a wire to the sheet's own port."""
        flows = []
        for out in step_items(step, "out"):
            sheet_port = sheet_port_at(owner, (step.part, out.port))
            if sheet_port:
                made = ItemFlow(step.name, out.item, None, sheet_port, out.item_type)
                made.source_end = (step.part, out.port)
                made.target_end = (None, sheet_port)
                made.wired = made.found = True
                flows.append(made)
        return flows

    def step_flow(self, owner: dict, flow: dict, by_name: dict) -> ItemFlow:
        source, _, source_item = flow["from"].partition(".")
        target, _, target_item = flow["to"].partition(".")
        made = ItemFlow(
            source,
            source_item,
            target,
            target_item,
            item_type_of(flow["from"], by_name),
        )
        made.source_end = end_of(flow["from"], by_name, "out")
        made.target_end = end_of(flow["to"], by_name, "in")
        if made.source_end is None or made.target_end is None:
            return made  # unknown, or no port said (reported)
        if made.source_end[0] == made.target_end[0]:
            made.wired = True  # within one part
            return made
        made.wired = has_wire(owner, made.source_end, made.target_end)
        if not made.wired:
            ends = f"{end_text(made.source_end)} to {end_text(made.target_end)}"
            self.problem(
                f"{owner['name']}: {source_item} ({flow['from']} -> {flow['to']}): "
                f"no wire from {ends}"
            )
        return made

    def edge_flow(
        self, owner: dict, performed: tuple, binding: dict, by_name: dict
    ) -> ItemFlow:
        """`bind step.item = actionItem`: between the sheet's port and the
        step's part, into the step if the action gets the item, else out."""
        perform_name, action = performed
        step_end, action_item = binding["ends"]
        step, _, step_item = step_end.partition(".")
        parameter = parameter_of(action, action_item)
        direction = parameter.get("direction", "in")
        made = ItemFlow(None, action_item, step, step_item, parameter.get("type", ""))
        sheet_end = port_end_for(owner, f"{perform_name}.{action_item}", direction)
        if sheet_end:
            made.source_end = (None, sheet_end.split(".")[0])
        made.target_end = end_of(step_end, by_name, direction)
        if direction == "out":
            made = reversed_flow(made)
        self.check_edge(owner, made, action_item)
        return made

    def check_edge(self, owner: dict, flow: ItemFlow, action_item: str) -> None:
        sheet_end, part_end = flow.source_end, flow.target_end
        if flow.source is not None:
            sheet_end, part_end = flow.target_end, flow.source_end
        if sheet_end is None or part_end is None:
            return
        flow.wired = has_wire(owner, sheet_end, part_end)
        if not flow.wired:
            self.problem(
                f"{owner['name']}: {action_item}: no wire from the sheet's "
                f"{sheet_end[1]} to {end_text(part_end)}"
            )


def has_body(action: dict) -> bool:
    """Whether an action def says its ports in steps of its own (0.16)."""
    return bool(body_steps_of(action.get("steps", [])))


def is_ordered(action: dict) -> bool:
    """Whether a composed action def gives its order as steps (0.17)."""
    steps = action.get("steps", [])
    return bool(steps) and all("action" in step for step in steps)


def body_steps_of(steps: list) -> list[dict]:
    """Every accept and send, inside loops and forks too, in order."""
    found = []
    for step in steps:
        if "loop" in step:
            found += body_steps_of(step["loop"])
        elif "fork" in step:
            found += body_steps_of(step["fork"])
        elif "accept" in step or "send" in step:
            found.append(step)
    return found


def own_item_type(action: dict, name: str) -> str | None:
    item = next((i for i in action.get("items", []) if i["name"] == name), None)
    return item.get("type") if item else None


def ident_of(port: dict) -> str:
    return port.get("shortName") or port["name"]


def step_items(step: Step, direction: str) -> list[ItemPort]:
    return [i for i in step.items if i.direction == direction and i.port]


def wired_flow(source: tuple, target: tuple) -> ItemFlow:
    """A flow found between two steps' items, over a wire."""
    (first, out), (then, inn) = source, target
    made = ItemFlow(first.name, out.item, then.name, inn.item, out.item_type)
    made.source_end, made.target_end = (first.part, out.port), (then.part, inn.port)
    made.wired = made.found = True
    return made


def sheet_port_at(owner: dict, end: tuple) -> str | None:
    """The sheet's own port wired to a part's port, if one is."""
    here = end_text(end)
    for wire in owner.get("connections", []) + owner.get("bindings", []):
        ends = wire["ends"]
        if here in ends:
            other = ends[1] if ends[0] == here else ends[0]
            if "." not in other:
                return other
    return None


def handoff_text(owner: dict, first: Step, then: Step) -> str:
    """Why nothing passes from one step to the next."""
    sends = step_items(first, "out")
    if not sends:
        return (
            f"{owner['name']}: {first.name} sends nothing, "
            f"so nothing reaches {then.name}"
        )
    out = sends[0]
    far = far_ends(owner, (first.part, out.port))
    where = ", ".join(far) if far else "no wire"
    return (
        f"{owner['name']}: {first.part} sends {unqualified(out.item_type)} on "
        f"{out.port}, which goes to {where}, not to what {then.part} "
        f"({then.name}) accepts"
    )


def far_ends(owner: dict, end: tuple) -> list[str]:
    here = end_text(end)
    found = []
    for wire in owner.get("connections", []) + owner.get("bindings", []):
        ends = wire["ends"]
        if here in ends:
            found.append(ends[1] if ends[0] == here else ends[0])
    return found


def reversed_flow(flow: ItemFlow) -> ItemFlow:
    """The same item flow, the other way (out of the step, to the edge)."""
    return ItemFlow(
        flow.target,
        flow.target_item,
        flow.source,
        flow.source_item,
        flow.item_type,
        flow.target_end,
        flow.source_end,
        flow.wired,
    )


def item_type_of(step_item: str, by_name: dict) -> str:
    step_name, _, item = step_item.partition(".")
    step = by_name.get(step_name)
    if step is None:
        return ""
    return next((i.item_type for i in step.items if i.item == item), "")


def parameter_of(action: dict, name: str) -> dict:
    return next((p for p in action.get("parameters", []) if p["name"] == name), {})


# ---------------------------------------------------------------- model lookups


def item_port(owner: dict, perform_name: str, parameter: dict) -> ItemPort:
    direction = parameter["direction"]
    item_ref = f"{perform_name}.{parameter['name']}"
    port_end = port_end_for(owner, item_ref, direction)
    made = ItemPort(parameter["name"], parameter.get("type"), direction, None)
    if port_end:
        made.port, _, made.port_item = port_end.partition(".")
    return made


def port_end_for(owner: dict, item_ref: str, direction: str) -> str | None:
    """The port end ("temp_read.request") an item enters by (`flow from
    port.item to item_ref`) or leaves by (`flow from item_ref to port.item`)."""
    for flow in owner.get("flows", []):
        if (
            direction == "in"
            and flow["to"] == item_ref
            and is_port_end(owner, flow["from"])
        ):
            return flow["from"]
        if (
            direction == "out"
            and flow["from"] == item_ref
            and is_port_end(owner, flow["to"])
        ):
            return flow["to"]
    return None


def is_port_end(owner: dict, end: str) -> bool:
    """Whether a flow end names one of `owner`'s ports (with or without an item)."""
    return end.split(".")[0] in port_names(owner)


def port_names(owner: dict) -> set[str]:
    return {usage.get("shortName") or usage["name"] for usage in owner.get("ports", [])}


def carries(owner: dict, item: ItemPort, port_def_of) -> bool:
    """Whether the port carries the item, in the item's direction (its own
    or its interface's)."""
    port = next(
        usage
        for usage in owner.get("ports", [])
        if (usage.get("shortName") or usage["name"]) == item.port
    )
    return any(
        declared["name"] == item.port_item and declared["direction"] == item.direction
        for declared in port_items(port_def_of, port)
    )


def allocation_target(owner: dict, step_ref: str) -> tuple[str, str | None] | None:
    """(part, perform usage) a step is allocated to: `allocate step_ref to
    part.perform;`, or (part, None) for `allocate step_ref to part;`."""
    for allocation in owner.get("allocations", []):
        if allocation["from"] == step_ref:
            part, _, perform = allocation["to"].partition(".")
            return part, perform or None
    return None


def allocated_part(owner: dict, step_ref: str) -> dict | None:
    """The part a step is allocated to."""
    target = allocation_target(owner, step_ref)
    if target is None:
        return None
    return find_part(owner, target[0])


def allocated_perform_name(owner: dict, step_ref: str) -> str | None:
    """The perform usage of the part a step is allocated to, if it names one."""
    target = allocation_target(owner, step_ref)
    if target is None:
        return None
    return target[1]


def same_by_name(perform_type: str, step_type: str) -> bool:
    """Two references to one action def, by name (for callers that cannot
    resolve: right while names are unique in the model)."""
    return unqualified(perform_type) == unqualified(step_type)


def perform_for_step(part_def: dict, step: AllocatedStep, same=same_by_name):
    """The part def's perform usage that does the step: the one its
    allocation names, else the first of the step's action def. `same(a, b)`
    says whether two references mean one action def."""
    if not step.action_def:
        return None
    for perform in part_def.get("performs", []):
        if is_performance(perform, step, same):
            return perform
    return None


def is_performance(perform: dict, step: AllocatedStep, same=same_by_name) -> bool:
    """Whether a perform usage is of the step's action def (and is the one
    its allocation names, if it names one)."""
    if not same(perform["type"], step.action_def):
        return False
    if step.performed_as is None:
        return True
    return perform["name"] == step.performed_as


def not_performed_text(
    where: str, part_def_name: str, step: dict, performed_as: str | None
) -> str:
    if performed_as is None:
        return f"{where}: {part_def_name} does not perform {step.get('type')}"
    return (
        f"{where}: {part_def_name} has no perform {performed_as} "
        f"of {step.get('type')}"
    )


def find_part(owner: dict, name: str) -> dict | None:
    return next((p for p in owner.get("parts", []) if p["name"] == name), None)


def end_of(step_item: str, by_name: dict, direction: str) -> tuple | None:
    """(part, port) where a step's item crosses its part's boundary."""
    step_name, _, item = step_item.partition(".")
    step = by_name.get(step_name)
    if step is None or step.part is None:
        return None
    port = next((i.port for i in step.items if i.item == item), None)
    if port is None:
        return None
    return (step.part, port)


def has_wire(owner: dict, end_a: tuple, end_b: tuple) -> bool:
    """A connection or binding of `owner` between two ends; (None, port) is
    the sheet's own port."""
    wanted = {end_text(end_a), end_text(end_b)}
    wires = owner.get("connections", []) + owner.get("bindings", [])
    return any(set(wire["ends"]) == wanted for wire in wires)


def end_text(end: tuple) -> str:
    part, port = end
    if part is None:
        return port
    return f"{part}.{port}"


def no_port_text(owner: str, perform_name: str, item: ItemPort) -> str:
    way = "enters" if item.direction == "in" else "leaves"
    return (
        f"{owner}: {perform_name}.{item.item} does not say which port it {way} by "
        f"(a flow between a port's item and {perform_name}.{item.item})"
    )


def unqualified(name: str | None) -> str:
    return (name or "").split("::")[-1]


# ---------------------------------------------------------------- as JSON


def report_as_dict(report: ActionReport) -> dict:
    """The report as JSON for HA 2 (GET /api/actions)."""
    return {
        "actions": [performed_as_dict(action) for action in report.actions],
        "problems": report.problems,
    }


def performed_as_dict(action: PerformedAction) -> dict:
    return {
        "owner": action.owner,
        "name": action.name,
        "actionDef": action.action_def,
        "items": [item_as_dict(item) for item in action.items],
        "steps": [step_as_dict(step) for step in action.steps],
        "flows": [flow_as_dict(flow) for flow in action.flows],
    }


def step_as_dict(step: Step) -> dict:
    return {
        "name": step.name,
        "actionDef": step.action_def,
        "part": step.part,
        "partDef": step.part_def,
        "performedAs": step.performed_as,
        "status": step.status,
        "items": [item_as_dict(item) for item in step.items],
        "steps": [step_as_dict(inner) for inner in step.steps],
        "flows": [flow_as_dict(flow) for flow in step.flows],
    }


def item_as_dict(item: ItemPort) -> dict:
    return {
        "item": item.item,
        "itemType": item.item_type,
        "direction": item.direction,
        "port": item.port,
        "portItem": item.port_item,
    }


def flow_as_dict(flow: ItemFlow) -> dict:
    """Ends as text: "part.port", or "port" for the sheet's own port."""
    return {
        "source": flow.source,
        "sourceItem": flow.source_item,
        "target": flow.target,
        "targetItem": flow.target_item,
        "itemType": flow.item_type,
        "sourceEnd": optional_end_text(flow.source_end),
        "targetEnd": optional_end_text(flow.target_end),
        "wired": flow.wired,
        "found": flow.found,
    }


def optional_end_text(end: End | None) -> str | None:
    if end is None:
        return None
    return end_text(end)

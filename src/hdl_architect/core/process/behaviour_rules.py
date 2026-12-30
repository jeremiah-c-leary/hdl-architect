"""Define Behaviour and Trace Requirements: the FPGA's scenarios described
and walked into steps, and every requirement reaching a part usage."""

from __future__ import annotations

from hdl_architect.core.cdc import port_id
from hdl_architect.core.actions import ActionWalk, performed_as_dict
from hdl_architect.core.gherkin import (
    expected_ways,
    gherkin_contexts,
    gherkin_rows,
    hard_block_parts,
    walk_ends,
)
from hdl_architect.core.model import ModelError
from hdl_architect.core.ops import short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.resources import part_def
from hdl_architect.core.trace_links import TraceLinks

WHERE_SCENARIOS = "HA 2's [Actions] window, the scenario's row"


def scenarios_of(design: Design) -> list[dict]:
    """The action defs the FPGA performs (its scenarios), each once."""
    found: dict[str, dict] = {}
    for perform in part_def(design.model, design.top).get("performs", []):
        name = short(perform["type"])
        entry = design.model.defs.entry(name, kinds=("actionDefs",))
        found.setdefault(name, entry.definition if entry else {"name": name})
    return list(found.values())


def readable(name: str) -> str:
    """ "software_arms_motors" -> "software arms motors" (as HA 2)."""
    return name.replace("_", " ")


@rule(
    id="scenario_001",
    title="Every scenario has a description",
    step="define-behaviour",
    checks="each scenario of the FPGA (an action def it performs) for a "
    "description.",
    why="the SDD's 4.2 opens each scenario with it; it says what the "
    "scenario is for before its steps say how.",
    fix=WHERE_SCENARIOS + ": Description.",
    go="actions",
)
def scenarios_are_described(design: Design) -> Checked:
    scenarios = scenarios_of(design)
    found = [
        Finding(
            readable(scenario["name"]), "no description yet", scenario_target(scenario)
        )
        for scenario in scenarios
        if not (scenario.get("doc") or "").strip()
    ]
    return counted(found, len(scenarios))


@rule(
    id="scenario_002",
    title="Every scenario has steps",
    step="define-behaviour",
    checks="each scenario of the FPGA for steps (walked in the sequence " "diagram).",
    why="the steps say which part does what, in order: the SDD's sequence "
    "diagrams and the requirements traced through scenarios need them.",
    fix=WHERE_SCENARIOS + ": [Walk] it in the sequence diagram.",
    go="actions",
)
def scenarios_have_steps(design: Design) -> Checked:
    scenarios = scenarios_of(design)
    found = [
        Finding(readable(scenario["name"]), "no steps yet", scenario_target(scenario))
        for scenario in scenarios
        if not scenario.get("actions")
    ]
    return counted(found, len(scenarios))


@rule(
    id="scenario_003",
    title="The design has at least one scenario",
    step="define-behaviour",
    checks="that the FPGA performs at least one scenario (an action def).",
    why="the scenarios are the design's behaviour: what it does, step by "
    "step, and what its requirements are traced through. With none, the "
    "other rules of this step have nothing to check.",
    fix=WHERE_SCENARIOS.replace(", the scenario's row", "")
    + ": + Scenario; or `ha op add_action sheet=TOP name=NAME`.",
    go="actions",
)
def design_has_a_scenario(design: Design) -> Checked:
    """The button LED trial (2026-12-20): Define Behaviour showed ✓ with no
    behaviour defined."""
    if scenarios_of(design):
        return Checked(1)
    target = {"sheet": design.top}  # the Actions window: the FPGA's scenarios
    return counted([Finding(design.top, "no scenarios yet", target)], 1)


WHERE_GHERKIN = WHERE_SCENARIOS + ": Properties…, Gherkin"


@rule(
    id="scenario_005",
    title="Every scenario has its Gherkin: a When and a Then",
    step="define-behaviour",
    checks="each scenario of the FPGA for a When row and a Then row in its " "Gherkin.",
    why="the When says what starts the scenario and the Then what is seen "
    "at the end, each at a port: what the walk joins and a test drives and "
    "checks.",
    fix=WHERE_GHERKIN + ": [+ When], [+ Then]; or `ha op set_gherkin`.",
    go="actions",
)
def scenarios_have_gherkin(design: Design) -> Checked:
    scenarios = scenarios_of(design)
    found = []
    for scenario in scenarios:
        keywords = {row["keyword"] for row in gherkin_rows(scenario)}
        missing = [k for k in ("When", "Then") if k not in keywords]
        if missing:
            text = f"no {' and no '.join(missing)} yet"
            found.append(
                Finding(readable(scenario["name"]), text, scenario_target(scenario))
            )
    return counted(found, len(scenarios))


@rule(
    id="scenario_006",
    title="Every Gherkin row's port carries its way",
    step="define-behaviour",
    checks="each row of each scenario's Gherkin: a When (and an And under "
    "it) names a port a stimulus can arrive by, a Then (and an And under "
    "it) a port a result can be seen at, or the FPGA itself; a Given's port, "
    "if any, is one of the FPGA's or a hard block's.",
    why="the port is where the walk starts or ends and where a test drives "
    "or checks; a port renamed or deleted since, or one that cannot carry "
    "that way, would leave the row pointing nowhere.",
    fix=WHERE_GHERKIN + ": the row's Context.",
    go="actions",
)
def gherkin_ports_carry(design: Design) -> Checked:
    contexts = gherkin_contexts(design.model, design.top)
    checked, found = 0, []
    for scenario in scenarios_of(design):
        rows = gherkin_rows(scenario)
        for number, (row, way) in enumerate(zip(rows, expected_ways(rows)), 1):
            checked += 1
            problem = row_problem(row, way, contexts)
            if problem:
                ref = f"{readable(scenario['name'])}, row {number} ({row['keyword']})"
                found.append(Finding(ref, problem, scenario_target(scenario)))
    return counted(found, checked)


@rule(
    id="scenario_004",
    title="Every walked scenario's walk matches its Gherkin",
    step="define-behaviour",
    checks="each walked scenario with Gherkin rows: each When's port (and an "
    "And's under it) is where a path of the walk starts, each Then's port "
    "(and an And's under it) where one ends; a scenario with (internal) Then "
    "rows has a walked step that does something internal (an internal step "
    "in its part's Steps). A Given and a row with no port are not checked.",
    why="the Gherkin says what the scenario is for and the walk how it is "
    "done: a walk that starts or ends elsewhere does something other than "
    "what the rows promise, and the SDD shows both side by side.",
    fix=WHERE_SCENARIOS + ": walk it on from the row's port in the sequence "
    "diagram, or change the row's Context in Properties….",
    go="actions",
)
def walks_match_gherkin(design: Design) -> Checked:
    hard_blocks = hard_block_parts(design.model, design.top)
    checked, found = 0, []
    for scenario, tree in walked_with_gherkin(design):
        starts, ends = walk_ends(tree, hard_blocks)
        rows = gherkin_rows(scenario)
        for number, (row, way) in enumerate(zip(rows, expected_ways(rows)), 1):
            if way is None or not row["context"]:
                continue
            checked += 1
            problem = walk_problem(row["context"], way, starts, ends)
            if problem:
                ref = f"{readable(scenario['name'])}, row {number} ({row['keyword']})"
                found.append(Finding(ref, problem, scenario_target(scenario)))
        internal = internal_rows(rows)
        if internal:
            checked += 1
            found += internal_problem(scenario, internal, tree)
    return counted(found, checked)


def internal_rows(rows: list[dict]) -> list[int]:
    """The numbers of the (internal) Then rows, and the Ands under them."""
    ways = expected_ways(rows)
    return [
        number
        for number, (row, way) in enumerate(zip(rows, ways), 1)
        if way == "out" and row["context"] == ""
    ]


def internal_problem(scenario: dict, numbers: list[int], tree: dict) -> list:
    """(internal) rows, but no walked step does anything internal (0.22)."""
    if walked_internal_steps(tree):
        return []
    ref = f"{readable(scenario['name'])}, row {numbers[0]} (internal)"
    text = (
        f"{len(numbers)} (internal) row(s), but no step of the walk does "
        "anything internal (an internal step in its part's Steps)"
    )
    return [Finding(ref, text, scenario_target(scenario))]


def walked_internal_steps(tree: dict) -> list[str]:
    """The text of every internal step the walk's nodes run, in order."""
    found = []
    for path in tree.get("paths", []):
        found += node_internal(path.get("node"))
    return found


def node_internal(node: dict | None) -> list[str]:
    if node is None:
        return []
    found = list(node.get("internal", []))
    for branch in node.get("branches", []):
        for child in branch.get("next", []):
            found += node_internal(child)
    return found


def walked_with_gherkin(design: Design) -> list[tuple[dict, dict]]:
    """Each scenario with rows and steps, and its walk's tree (once per
    action def: the first perform of it)."""
    owner = part_def(design.model, design.top)
    walk = ActionWalk(design.model)
    found, seen = [], set()
    for perform in owner.get("performs", []):
        name = short(perform["type"])
        entry = design.model.defs.entry(name, kinds=("actionDefs",))
        if entry is None or name in seen:
            continue
        seen.add(name)
        scenario = entry.definition
        if not gherkin_rows(scenario) or not scenario.get("actions"):
            continue
        action = performed_as_dict(walk.performed(owner, perform))
        if action.get("tree"):
            found.append((scenario, action["tree"]))
    return found


def walk_problem(context: str, way: str, starts: set, ends: set) -> str | None:
    if way == "in" and context not in starts:
        return f"no path of the walk starts at {context}"
    if way == "out" and context not in ends:
        return f"no path of the walk ends at {context}"
    return None


def row_problem(row: dict, way: str | None, contexts: dict) -> str | None:
    context = row["context"]
    if context is None:
        return None if way is None else "no port yet"
    if context == "":
        return None
    if context not in contexts:
        return f"{context} is not a port of the FPGA or of a hard block"
    if way is not None and way not in contexts[context]:
        seen = "a stimulus cannot arrive" if way == "in" else "a result cannot be seen"
        return f"{seen} at {context}"
    return None


@rule(
    id="item_001",
    title="Every item a part's actions use travels by a port",
    step="define-behaviour",
    checks="each item of each action a leaf part def performs for the port "
    "it comes in or goes out by.",
    why="an item that travels by no port cannot reach the part: the "
    "scenario's steps would not hold.",
    fix="the part def window's [Perform actions] tab: pick the item's port.",
    go="part-def/actions",
)
def items_travel_by_ports(design: Design) -> Checked:
    checked, found = 0, []
    for definition in design.part_defs:
        if definition.get("isAbstract") or definition.get("parts"):
            continue
        for perform, item in performed_items(design, definition):
            checked += 1
            if not item_port_end(definition, perform, item):
                ref = f"{definition['name']}.{perform['name']}.{item['name']}"
                target = {"def": definition["name"]}
                found.append(Finding(ref, "travels by no port", target))
    return counted(found, checked)


def performed_items(design: Design, definition: dict):
    """(perform, item) for each item of each action the part def performs
    (its own action defs first, 0.13)."""
    for perform in definition.get("performs", []):
        for item in performed_def(design, definition, perform).get("parameters", []):
            yield perform, item


def performed_def(design: Design, definition: dict, perform: dict) -> dict:
    try:
        return design.model.resolve(
            perform["type"], "actionDefs", definition
        ).definition
    except ModelError:
        return {}  # the schema check reports a reference that does not resolve


def item_port_end(definition: dict, perform: dict, item: dict) -> str:
    """The port end the item flows from (in) or to (out); "" if none (HA
    2's portitems.js itemPortEnd)."""
    ref = f"{perform['name']}.{item['name']}"
    ports = {port_id(port) for port in definition.get("ports", [])}
    for flow in definition.get("flows", []):
        end = flow_end(flow, ref, item.get("direction"))
        if end and end.split(".")[0] in ports:
            return end
    return ""


def flow_end(flow: dict, ref: str, direction: str | None) -> str | None:
    if direction == "in" and flow.get("to") == ref:
        return flow.get("from")
    if direction == "out" and flow.get("from") == ref:
        return flow.get("to")
    return None


def import_steps() -> str:
    """requirement_001's Fix: the steps, with ha.toml's settings to copy."""
    from hdl_architect.core.requirements_import import SETTINGS_EXAMPLE, indented

    return (
        "1. Export the requirements from your requirements tool as ReqIF, to\n"
        "   the file ha.toml's [requirements] names (ha new: requirements.reqif).\n"
        "2. Check ha.toml's id and text are your tool's attribute names\n"
        "   (ha import-requirements lists the file's if one is wrong). A design\n"
        "   made before ha new wrote them adds:\n"
        + indented(SETTINGS_EXAMPLE, "     ")
        + "\n3. Run: ha import-requirements"
    )


@rule(
    id="requirement_001",
    title="The design has requirements",
    step="import-requirements",
    checks="that the model holds at least one requirement.",
    why="the requirements are what the design is traced to (6) and what "
    "its scenarios satisfy.",
    fix=import_steps(),
)
def design_has_requirements(design: Design) -> Checked:
    if design.model.requirements:
        return Checked(1)
    return counted([Finding(design.top, "no requirements yet")], 1)


@rule(
    id="requirement_002",
    title="Every requirement reaches a part usage",
    step="trace-requirements",
    checks="each imported requirement for a part usage it reaches: "
    "allocated to it, to its part def, or to a scenario whose steps it "
    "performs.",
    why="a requirement no part meets is not designed for; the SDD's 6 "
    "traces each one.",
    fix="HA 2's Requirements mode: select the requirement, click the part.",
    go="requirements",
)
def requirements_reach_a_part(design: Design) -> Checked:
    if not design.model.requirements:
        # not ✓ with nothing traced (the button LED trial, 2026-12-20)
        return Checked(0, blocked="no requirements imported yet")
    trace = TraceLinks(design.model, design.top)
    found = [
        Finding(identifier, "reaches no part usage", {"name": name})
        for name, identifier in trace.identifiers.items()
        if not trace.reaches_a_part(name)
    ]
    return counted(found, len(trace.identifiers))


@rule(
    id="requirement_003",
    title="Every scenario traces to a requirement",
    step="trace-requirements",
    checks="each scenario of the FPGA (a perform usage) for a requirement "
    "allocated to it.",
    why="a scenario no requirement asks for is either a requirement the "
    "package is missing or behaviour nobody asked for: the trace runs both "
    "ways (requirement_002 is the other way).",
    fix="HA 2's Requirements mode: select the requirement, [+ Scenario…], "
    "pick the scenario. Or, if nothing asks for it, delete the scenario.",
    go="actions",
)
def scenarios_trace_to_a_requirement(design: Design) -> Checked:
    if not design.model.requirements:
        return Checked(0, blocked="no requirements imported yet")
    performs = part_def(design.model, design.top).get("performs", [])
    traced = traced_scenarios(design)
    found = [
        Finding(
            readable(short(perform["type"])),
            "traces to no requirement",
            perform_target(perform),
        )
        for perform in performs
        if perform["name"] not in traced
    ]
    return counted(found, len(performs))


def traced_scenarios(design: Design) -> set[str]:
    """The perform usages a requirement is allocated to."""
    requirements = {entry.requirement["name"] for entry in design.model.requirements}
    allocations = part_def(design.model, design.top).get("allocations", [])
    return {each["to"] for each in allocations if each["from"] in requirements}


def perform_target(perform: dict) -> dict:
    """Go opens the scenario's row, as the other scenario rules do."""
    return {"name": short(perform["type"])}


def scenario_target(scenario: dict) -> dict:
    return {"name": scenario["name"]}

"""Define Behaviour and Trace Requirements: the FPGA's scenarios described
and walked into steps, and every requirement reaching a part usage."""

from __future__ import annotations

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
)
def scenarios_are_described(design: Design) -> Checked:
    scenarios = scenarios_of(design)
    found = [
        Finding(readable(scenario["name"]), "no description yet")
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
)
def scenarios_have_steps(design: Design) -> Checked:
    scenarios = scenarios_of(design)
    found = [
        Finding(readable(scenario["name"]), "no steps yet")
        for scenario in scenarios
        if not scenario.get("actions")
    ]
    return counted(found, len(scenarios))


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
)
def requirements_reach_a_part(design: Design) -> Checked:
    trace = TraceLinks(design.model, design.top)
    found = [
        Finding(identifier, "reaches no part usage")
        for name, identifier in trace.identifiers.items()
        if not trace.reaches_a_part(name)
    ]
    return counted(found, len(trace.identifiers))

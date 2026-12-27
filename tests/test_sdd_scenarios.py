"""Section 4.2, Concept of execution (sdd/scenarios.py; the user,
2026-12-15): the FPGA's scenarios in their groups as numbered headings, no
table; a group's `doc` and a scenario's `doc` under their headings; "[no
steps yet]" and a warning; groups too deep for Markdown's six heading
levels join their parent's heading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.scenarios import scenarios_markdown

from rule_findings import findings

TOP = "SensorHubFpga"
FILE = "sensor_hub_fpga.json"


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    return tmp_path / "sysml"


def group(name: str, *inner, scenarios=(), doc: str = "") -> dict:
    package = {"name": name}
    if doc:
        package["doc"] = doc
    if inner:
        package["packages"] = list(inner)
    if scenarios:
        package["actionDefs"] = list(scenarios)
    return package


def scenario(name: str, doc: str = "", steps: bool = False) -> dict:
    definition = {"name": name}
    if doc:
        definition["doc"] = doc
    if steps:
        definition["actions"] = [{"name": "step", "type": name}]
    return definition


def with_scenarios(sysml: Path, groups: list[dict], loose=()) -> None:
    """The top's own scenario package holding `groups`; `loose` action defs
    straight in the file's package (filed nowhere). The top performs them
    all, in the order given."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    package = model["package"]
    package["packages"] = [group(f"{TOP}Scenarios", *groups)]
    package.setdefault("actionDefs", []).extend(loose)
    package["imports"].append({"name": "PartMetadata::*"})  # GherkinStep
    names = action_def_names(groups) + [d["name"] for d in loose]
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top["performs"] = [{"name": name.lower(), "type": name} for name in names]
    path.write_text(json.dumps(model, indent=2))


def action_def_names(groups: list[dict]) -> list[str]:
    names = []
    for each in groups:
        names += [d["name"] for d in each.get("actionDefs", [])]
        names += action_def_names(each.get("packages", []))
    return names


def section(sysml: Path) -> tuple[str, list[str]]:
    out = sysml.parent / "gen"
    out.mkdir(exist_ok=True)
    return scenarios_markdown(_JsonModel([sysml]), TOP, out)


def headings(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("#")]


def test_groups_and_scenarios_are_numbered_headings_in_the_model_s_order(design):
    with_scenarios(
        design,
        [
            group(
                "Initialization",
                group("Power Up", scenarios=[scenario("System_releases_reset")]),
                doc="From power up until the software is ready.",
            ),
            group("Operational", scenarios=[scenario("PPS_asserts")]),
        ],
    )
    text, _ = section(design)
    assert headings(text) == [
        "### 4.2.1 Initialization",
        "#### 4.2.1.1 Power Up",
        "##### 4.2.1.1.1 Scenario: System releases reset",
        "### 4.2.2 Operational",
        "#### 4.2.2.1 Scenario: PPS asserts",
    ]
    assert "### 4.2.1 Initialization\n\nFrom power up until the software" in text


def test_a_scenario_shows_its_description_and_says_when_it_has_no_steps(design):
    """Pps_asserts has steps but no order: walked before the sequence
    diagram, so it is not drawn."""
    with_scenarios(
        design,
        [
            group(
                "Operational",
                scenarios=[
                    scenario("Pps_asserts", doc="The GNSS pulse arrives.", steps=True),
                    scenario("Software_arms_motors"),
                ],
            )
        ],
    )
    text, problems = section(design)
    first, second = text.split("#### 4.2.1.2")
    assert "The GNSS pulse arrives." in first
    assert "no steps yet" not in first
    assert second.rstrip().endswith("\\[no steps yet\\]")
    assert problems == [
        "4.2: scenario Pps asserts was not walked in the sequence diagram: "
        "walk it again there to draw it",
    ]
    missing = ["Software arms motors: no description yet"]
    assert findings([design], TOP, "scenario_001") == missing
    assert findings([design], TOP, "scenario_002") == [
        "Software arms motors: no steps yet"
    ]
    assert "\\[not drawn: walked before the sequence diagram\\]" in first


def test_scenarios_filed_nowhere_come_after_the_groups(design):
    with_scenarios(
        design,
        [group("Operational", scenarios=[scenario("Pps_asserts")])],
        loose=[scenario("Loose_one")],
    )
    text, _ = section(design)
    assert headings(text)[-1] == "### 4.2.2 Scenario: Loose one"


def test_groups_too_deep_for_the_headings_join_their_parent_s(design):
    alarms = group("alarms", scenarios=[scenario("Software_sounds_the_alarm")])
    buzzer = group("buzzer", alarms, scenarios=[scenario("Software_enables_buzzer")])
    indicators = group("External Indicators", buzzer)
    with_scenarios(design, [group("status and control", indicators)])
    text, problems = section(design)
    assert headings(text) == [
        "### 4.2.1 status and control",
        "#### 4.2.1.1 External Indicators",
        "##### 4.2.1.1.1 buzzer",
        "###### 4.2.1.1.1.1 Scenario: Software enables buzzer",
        "##### 4.2.1.1.2 buzzer: alarms",
        "###### 4.2.1.1.2.1 Scenario: Software sounds the alarm",
    ]
    deeper = [p for p in problems if "deeper than the SDD's headings" in p]
    assert len(deeper) == 1


def test_a_design_without_scenarios_says_so(design):
    text, problems = section(design)
    assert text.endswith(f"{TOP} has no scenarios yet.")
    assert problems == [f"4.2: {TOP} has no scenarios yet (HA 2's action list)"]


def test_a_map_of_the_section_follows_the_lead(design):
    with_scenarios(
        design,
        [
            group(
                "Initialization",
                group("Power Up", scenarios=[scenario("System_releases_reset")]),
            )
        ],
    )
    text, _ = section(design)
    indent = " " * 4
    rows = [line for line in text.splitlines() if line.startswith("| 4.2")]
    assert rows == [
        "| 4.2.1 | **Initialization** |",
        f"| 4.2.1.1 | {indent}**Power Up** |",
        f"| 4.2.1.1.1 | {indent * 2}System releases reset |",
    ]
    assert text.index("| Section | Group or scenario |") < text.index("### 4.2.1")
    assert ": The scenarios of SensorHubFpga, by group (groups in bold)." in text


def test_a_description_keeps_its_line_breaks(design):
    """A Given/When/Then typed on separate lines stays on separate lines in
    Word (Markdown would join them), and a blank line starts a paragraph."""
    doc = "It arms.\n\nGiven:  ready\nWhen:  armed\nThen:  ARMED is high"
    with_scenarios(
        design,
        [group("Operational", scenarios=[scenario("Arms", doc=doc, steps=True)])],
    )
    text, _ = section(design)
    expected = "It arms.\n\nGiven:  ready\\\nWhen:  armed\\\nThen:  ARMED is high"
    assert expected in text


def gherkin_step(keyword: str, statement: str, context=None) -> dict:
    values = {"keyword": {"expr": f"GherkinKeyword::{keyword}"}, "statement": statement}
    if context is not None:
        values["context"] = context
    return {"type": "GherkinStep", "values": values}


def test_a_scenario_s_gherkin_is_a_table_under_its_description(design):
    """docs/scenario-gherkin.md, section 5: Keyword, Context, Statement; a
    Given names no port, "" is the FPGA itself."""
    buzzer = scenario("Software_enables_buzzer", doc="Through DISCRETES.")
    buzzer["metadata"] = [
        gherkin_step("Given", "The FPGA is out of reset"),
        gherkin_step("When", "Software writes BUZZER_EN = 1", "PS.FPD_CSR_2"),
        gherkin_step("Then", "The FPGA drives the buzzer on", "BUZZER"),
        gherkin_step("And", "The buzzer count | goes up", ""),
    ]
    with_scenarios(design, [group("Indicators", scenarios=[buzzer])])
    text, _ = section(design)
    after = text.split("Through DISCRETES.\n\n")[1]
    assert after.splitlines()[:8] == [
        "| Keyword | Context | Statement |",
        "|----------|------------------------|"
        "----------------------------------------------------|",
        "| Given |  | The FPGA is out of reset |",
        "| When | PS.FPD\\_CSR\\_2 | Software writes BUZZER\\_EN = 1 |",
        "| Then | BUZZER | The FPGA drives the buzzer on |",
        "| And | SensorHubFpga (internal) | The buzzer count \\| goes up |",
        "",
        ": The Gherkin of Software enables buzzer.",
    ]


def test_a_scenario_without_gherkin_has_no_table(design):
    with_scenarios(design, [group("Indicators", scenarios=[scenario("Quiet")])])
    text, _ = section(design)
    assert "| Keyword |" not in text

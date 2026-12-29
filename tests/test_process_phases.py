"""The process phases (process phases outline, slice 2): the phases in the
core, `ha check --phase NAME` and `ha check --phases`."""

from __future__ import annotations

import json

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.phase_text import is_green, phases_markdown
from hdl_architect.core.process.phases import PHASES, phase_named
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.rules import all_rules
from hdl_architect.core.process.steps import PROCESS, step_named

TOP = "HubFpga"
ORDER = [
    "bid",
    "architecture",
    "preliminary-design",
    "simulation",
    "build",
    "documentation",
]
ARCHITECTURE_SCENARIOS = {
    "scenario_003",
    "scenario_005",
    "scenario_006",
}


@pytest.fixture
def design(tmp_path, monkeypatch):
    """A new design (`ha new`): the FPGA on its system sheet, a device."""
    create_design(tmp_path, TOP, "XCZU1CG")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def results(folder) -> Results:
    return Results(Design(_JsonModel([str(folder / "sysml")]), TOP))


# ---------------------------------------------------------------- the phases


def test_the_phases_are_the_mockup_s_in_order():
    assert [each.slug for each in PHASES] == ORDER


def test_each_phase_includes_the_one_before_it():
    for before, after in zip(PHASES, PHASES[1:]):
        assert before.activities <= after.activities, after.name
        assert before.rules <= after.rules, after.name


def test_the_last_phase_counts_every_rule_and_activity():
    last = PHASES[-1]
    assert {each.id for each in all_rules()} == set(last.rules)
    assert all(last.has(each) for each in PROCESS.walk() if each is not PROCESS)


def test_bid_is_create_quote():
    bid = phase_named("bid")
    inside = {each.slug for each in step_named("create-quote").walk()}
    assert bid.activities == inside


def test_architecture_counts_only_the_described_scenarios():
    architecture = phase_named("architecture")
    behaviour = step_named("define-behaviour")
    scenarios = {each for each in architecture.rules if each.startswith("scenario")}
    assert scenarios == ARCHITECTURE_SCENARIOS
    assert "item_001" not in architecture.rules
    assert architecture.partial(behaviour)
    assert not phase_named("preliminary-design").partial(behaviour)


def test_a_sub_process_is_in_a_phase_when_an_activity_inside_is():
    architecture = phase_named("architecture")
    assert architecture.has(step_named("develop"))
    assert not architecture.has(step_named("document"))
    assert not architecture.has(step_named("trace-requirements"))


def test_a_phase_result_holds_only_its_activities_and_rules(design):
    result = results(design).of_phase(PROCESS, phase_named("architecture"))
    develop = next(each for each in result.steps if each.step.slug == "develop")
    inner = [each.step.slug for each in develop.steps]
    assert inner == ["import-requirements", "detail-architecture", "define-behaviour"]
    behaviour = develop.steps[-1]
    assert {each.rule.id for each in behaviour.rules} == ARCHITECTURE_SCENARIOS


def test_a_phase_needing_greyed_activities_is_never_green(design):
    simulation = results(design).of_phase(PROCESS, phase_named("simulation"))
    assert not is_green(simulation)


# ---------------------------------------------------------------- ha check --phase


def test_check_phase_says_what_is_left_and_fails_until_green(design, capsys):
    assert ha(["check", "--phase", "architecture"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("Architecture (phase): ")
    assert "to go" in out
    assert "Define Behaviour (task, in Develop)" in out
    assert "item_001" not in out
    assert "Trace Requirements" not in out


def test_check_phase_names_the_activities_ha_cannot_check(design, capsys):
    assert ha(["check", "--phase", "build"]) == 1
    heading = capsys.readouterr().out.splitlines()[0]
    assert "needs checks HA does not have yet (Scaffold Design, Implement, Build)" in (
        heading
    )


def test_check_phase_json_is_for_agents(design, capsys):
    assert ha(["check", "--phase", "architecture", "--json"]) == 1
    answer = json.loads(capsys.readouterr().out)
    assert answer["phase"] == "architecture"
    assert answer["green"] is False
    assert answer["needsChecks"] == []
    assert [each["activity"] for each in answer["activities"]] == [
        "create-quote",
        "develop",
    ]


def test_an_unknown_phase_is_refused(design, capsys):
    assert ha(["check", "--phase", "nope"]) == 2
    assert "the phases: bid, architecture" in capsys.readouterr().err


# ---------------------------------------------------------------- ha check --phases


def test_check_phases_is_the_table_indented_by_sub_process(design, capsys):
    assert ha(["check", "--phases"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == [
        "Bid",
        "Architecture",
        "Preliminary",
        "design",
        "Simulation",
        "Build",
        "Documentation",
    ]
    assert lines[1] == "Create Quote"
    clocks = next(each for each in lines if each.startswith("    Define Clocks"))
    assert clocks.split()[2] == "·"  # not in Bid
    behaviour = next(each for each in lines if each.startswith("  Define Behaviour"))
    assert "(3 rules)" in behaviour
    sdd = next(each for each in lines if each.startswith("    SDD"))
    assert sdd.split()[1:] == ["·"] * 5 + ["◌"]


def test_check_phases_json_gives_each_cell_and_its_rules(design, capsys):
    assert ha(["check", "--phases", "--json"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert [each["phase"] for each in answer["phases"]] == ORDER
    develop = answer["activities"][1]
    assert develop["cells"] == []
    behaviour = next(
        each for each in develop["activities"] if each["activity"] == "define-behaviour"
    )
    cells = {each["phase"]: each for each in behaviour["cells"]}
    assert cells["bid"]["mark"] == "·"
    assert cells["architecture"]["partial"] is True
    assert set(cells["architecture"]["rules"]) == ARCHITECTURE_SCENARIOS
    assert cells["preliminary-design"]["partial"] is False


# ---------------------------------------------------------------- docs/rules.md


def test_the_rules_doc_lists_what_each_phase_adds():
    text = phases_markdown()
    assert "### Architecture (`architecture`)" in text
    assert (
        "- Develop › Define Behaviour: scenario_003, scenario_005, scenario_006 "
        "(only these)"
    ) in text
    later = (
        "- Develop › Define Behaviour: item_001, scenario_001, scenario_002, "
        "scenario_004 "
    )
    assert later in text.replace("(the rest)", "")
    assert "- Develop › Document › SDD: needs checks HA does not have yet" in text


# ---------------------------------------------------------------- GET /api/process


def test_the_process_json_gives_each_phase_s_badges(design):
    from hdl_architect.core.process.phase_text import process_json

    answer = process_json(results(design))
    assert answer["activity"] == "process" and answer["activities"]
    assert [each["phase"] for each in answer["phases"]] == ORDER
    architecture = answer["phases"][1]
    assert "trace-requirements" not in architecture["activities"]
    behaviour = architecture["activities"]["define-behaviour"]
    assert behaviour["partial"] is True
    assert set(behaviour["rules"]) == ARCHITECTURE_SCENARIOS
    assert architecture["footer"].endswith("to go ?")

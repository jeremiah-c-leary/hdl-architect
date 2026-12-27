"""The process rules (the process outline, slice 2a, 2026-12-19): the
registry, the activities, `ha check --activity/--explain/--rules`, and
docs/rules.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.rules import all_rules
from hdl_architect.core.process.steps import PROCESS, step_named
from hdl_architect.core.process.text import rules_markdown
from rule_findings import findings

TOP = "HubFpga"
DOCS = Path(__file__).resolve().parents[1] / "docs" / "rules.md"


@pytest.fixture
def design(tmp_path, monkeypatch):
    """A new design (`ha new`): the FPGA on its system sheet, a device."""
    create_design(tmp_path, TOP, "XCZU1CG")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def no_device(tmp_path, monkeypatch):
    create_design(tmp_path, TOP)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def add_subsystem(folder: Path) -> None:
    """A subsystem Sense, as part usage SENSE of the FPGA, with no parts:
    as HA 2 draws it (--automatic: born with clk and rst)."""
    sysml = str(folder / "sysml")
    new_def = ["add-part-def", "Sense", "--kind", "Subsystem", "--top", TOP]
    new_def.append("--automatic")
    assert ha([*new_def, "--path", sysml]) == 0
    usage = ["add-part-usage", f"{TOP}.SENSE", "--def", "Sense"]
    assert ha([*usage, "--path", sysml]) == 0


def results(folder: Path):
    return Results(Design(_JsonModel([str(folder / "sysml")]), TOP))


# ---------------------------------------------------------------- the registry


def test_every_rule_has_an_id_by_topic_and_says_what_why_and_how():
    for each in all_rules():
        assert re.fullmatch(r"[a-z]+_\d{3}", each.id), each.id
        assert each.title and each.checks and each.why and each.fix, each.id


def test_every_rule_belongs_to_a_step_that_is_not_greyed():
    for each in all_rules():
        step = step_named(each.step)
        assert step is not None and not step.greyed and not step.steps, each.id


def test_the_steps_are_the_outline_s():
    assert [step.name for step in PROCESS.steps] == ["Create Quote", "Develop"]
    develop = step_named("develop")
    assert [step.name for step in develop.steps] == [
        "Import Requirements",
        "Detail Architecture",
        "Define Behaviour",
        "Trace Requirements",
        "Scaffold Design",
        "Implement",
        "Build",
        "Document",
    ]


def test_docs_rules_md_is_up_to_date():
    """Regenerate with: ha check --rules > docs/rules.md"""
    assert DOCS.read_text(encoding="utf-8") == rules_markdown()


# ---------------------------------------------------------------- results


def test_a_new_design_has_its_system_and_device(design):
    assert findings([design / "sysml"], TOP, "system_001") == []
    assert findings([design / "sysml"], TOP, "device_001") == []


def test_without_a_device_the_estimates_cannot_be_checked(no_device):
    assert findings([no_device / "sysml"], TOP, "device_001") == [
        "HubFpga: no target device yet"
    ]
    # Estimate starts with the device (the button LED trial, 2026-12-20, D2)
    estimate = results(no_device).of_step(step_named("estimate"))
    assert [each.rule.id for each in estimate.rules] == ["device_001", "estimate_001"]
    assert estimate.badge() == "1"
    assert rule_in(estimate, "estimate_001").checked.blocked.startswith(
        "no target device"
    )


def rule_in(step_result, rule_id: str):
    return next(each for each in step_result.rules if each.rule.id == rule_id)


def test_a_subsystem_without_parts_is_to_be_broken_down(design):
    add_subsystem(design)
    assert findings([design / "sysml"], TOP, "part_001") == ["Sense: no parts yet"]
    # (the FPGA has a part now, so only Sense is left to break down)
    assert "Sense: no description yet" in findings(
        [design / "sysml"], TOP, "description_001"
    )


def run_ha(folder: Path, *words: str) -> None:
    assert ha([*words, "--path", str(folder / "sysml")]) == 0


def found(folder: Path, rule_id: str) -> list[str]:
    return findings([folder / "sysml"], TOP, rule_id)


def test_unwired_clock_and_reset_inputs_are_on_no_net(design):
    add_subsystem(design)
    assert found(design, "clock_001") == ["HubFpga: SENSE.clk: on no net"]
    assert found(design, "reset_001") == ["HubFpga: SENSE.rst: on no net"]


def test_a_sheet_port_wired_to_nothing_inside_is_found(design):
    add_subsystem(design)
    run_ha(design, "add-port", "Sense.data_in", "--type", "BitIn")
    assert found(design, "port_003") == ["Sense.data_in: not wired inside"]


def test_a_port_with_two_clocks_to_choose_from_needs_one(design):
    add_subsystem(design)
    run_ha(design, "add-port", "Sense.clk_2", "--type", "ClockIn")
    run_ha(design, "add-port", "Sense.data_in", "--type", "BitIn")
    assert found(design, "clock_002") == [
        "Sense.data_in: not synchronous to a clock yet"
    ]


def test_clocks_go_in_groups_and_groups_say_why(design):
    run_ha(design, "add-port", f"{TOP}.sys_clk", "--type", "ClockIn")
    assert found(design, "cdc_001") == ["sys_clk: not in a clock group"]
    run_ha(design, "op", "add_clock_group", f"def={TOP}", "name=board")
    assert found(design, "cdc_002") == ["board: no justification yet"]


def test_an_item_of_a_part_s_own_action_travels_by_a_port(design):
    run_ha(design, "add-part-def", "Leaf", "--kind", "Rtl", "--top", TOP)
    run_ha(design, "add-part-usage", f"{TOP}.LEAF", "--def", "Leaf")
    run_ha(design, "op", "add_action_def", "def=Leaf", "name=Measure")
    item = ["action=Measure", "name=sample", "direction=in", "type=Level"]
    run_ha(design, "op", "add_action_item", *item)
    run_ha(design, "op", "add_perform", "def=Leaf", "action=Measure")
    assert found(design, "item_001") == ["Leaf.measure.sample: travels by no port"]


def test_an_fpga_port_and_a_hw_part_are_wired_on_the_system_sheet(design):
    run_ha(design, "add-port", f"{TOP}.led", "--type", "BitOut")
    run_ha(design, "add-part-def", "Led", "--kind", "HwPart", "--top", TOP)
    run_ha(design, "add-part-usage", f"{TOP}System.LED", "--def", "Led")
    unwired = ["HubFpga.led: not connected on the system sheet"]
    assert found(design, "system_002") == unwired
    assert found(design, "system_003") == ["HubFpgaSystem.LED: not wired to the FPGA"]
    run_ha(design, "add-port", "Led.anode", "--type", "BitIn")
    run_ha(design, "connect", "--sheet", f"{TOP}System", "FPGA.led", "LED.anode")
    assert found(design, "system_002") == []
    assert found(design, "system_003") == []


def test_an_empty_fpga_cannot_be_estimated_yet(design):
    estimate = results(design).of_step(step_named("estimate"))
    assert estimate.badge() == "?"
    assert rule_in(estimate, "estimate_001").checked.blocked.endswith("(part_001)")


def test_an_empty_system_is_not_done(design):
    assert found(design, "system_002") == ["HubFpga: no ports yet"]
    assert found(design, "system_003") == ["HubFpgaSystem: no HW parts yet"]


def test_a_standard_needs_its_document(design):
    run_ha(design, "add-port", f"{TOP}.led", "--type", "BitOut")
    run_ha(
        design,
        "op",
        "define_interface_standard",
        f"top={TOP}",
        "name=LVCMOS33",
        "standardName=LVCMOS 3.3 V",
    )
    run_ha(
        design,
        "op",
        "set_interface_standard",
        f"def={TOP}",
        "port=led",
        "standard=LVCMOS33",
        "fixed=true",
    )
    gaps = "LVCMOS33: no document number, no title, no revision, no date yet"
    assert found(design, "standard_002") == [gaps]


def test_a_hw_part_def_on_the_system_sheet_needs_a_description(design):
    run_ha(design, "add-part-def", "Led", "--kind", "HwPart", "--top", TOP)
    assert found(design, "description_002") == []
    run_ha(design, "add-part-usage", f"{TOP}System.LED", "--def", "Led")
    run_ha(design, "add-part-usage", f"{TOP}System.LED2", "--def", "Led")
    assert found(design, "description_002") == ["Led: no description yet"]
    run_ha(design, "op", "set_doc", "def=Led", "text=A green LED.")
    assert found(design, "description_002") == []


def test_a_reserved_word_is_not_a_legal_vhdl_name(design):
    run_ha(design, "add-port", f"{TOP}.process", "--type", "BitOut")
    reserved = ["HubFpga.process: is a VHDL reserved word (process)"]
    assert found(design, "name_001") == reserved


def test_a_new_design_has_no_requirements_yet(design):
    assert found(design, "requirement_001") == ["HubFpga: no requirements yet"]


def test_without_registers_the_memory_map_is_not_applicable(design, capsys):
    """The button LED trial (2026-12-20): Memory Map showed ✓ with nothing
    in it."""
    memory_map = results(design).of_step(step_named("memory-map"))
    assert memory_map.badge() == "NA"
    reasons = {each.checked.not_applicable for each in memory_map.rules}
    assert reasons == {"no part has registers (a subordinate bus port)"}
    ha(["check", "--activity", "memory-map"])
    assert "  – address_001  " in capsys.readouterr().out


def test_no_scenario_is_no_behaviour_yet(design):
    """Define Behaviour showed ✓ with no behaviour defined (the trial)."""
    assert found(design, "scenario_003") == ["HubFpga: no scenarios yet"]
    run_ha(design, "op", "add_action", f"sheet={TOP}", "name=PowerUp")
    assert found(design, "scenario_003") == []


def test_requirements_are_traced_once_imported(design):
    trace = results(design).of_step(step_named("trace-requirements"))
    assert trace.badge() == "?"
    assert rule_in(trace, "requirement_002").checked.blocked == (
        "no requirements imported yet"
    )


def test_go_opens_the_net_menu_of_a_port_on_no_net(design):
    add_subsystem(design)
    clocks = results(design).of_step(step_named("define-clocks"))
    finding = rule_in(clocks, "clock_001").checked.findings[0]
    assert finding.target == {"sheet": TOP, "part": "SENSE", "port": "clk"}
    assert rule_in(clocks, "clock_001").rule.go == "net-menu"


def test_a_sub_process_s_badge_sums_its_steps(design):
    add_subsystem(design)
    outcome = results(design)
    decompose = outcome.of_step(step_named("decompose-fpga"))
    quote = outcome.of_step(step_named("create-quote"))
    inner = sum(len(step.findings()) for step in quote.steps)
    assert len(quote.findings()) == inner >= len(decompose.findings()) > 0
    assert quote.badge() == str(inner)


def test_a_greyed_step_runs_no_rules(design):
    build = results(design).of_step(step_named("build"))
    assert build.rules == () and build.badge() == "–"


# ---------------------------------------------------------------- ha check


def test_check_activity_lists_the_activities_and_fails_with_findings(design, capsys):
    code = ha(["check", "--activity"])
    out = capsys.readouterr().out
    assert code == 1  # a new design's FPGA has no description and no parts yet
    lines = out.splitlines()
    assert lines[0] == "Create Quote (sub-process)"
    assert re.fullmatch(r"  Select FPGA Device +1", lines[4])  # device_004
    assert "  Detail Architecture (sub-process)" in out
    assert "    Define Resets" in out and re.search(r"\n  Build +–\n", out)


def test_step_is_the_deprecated_name_of_activity(design, capsys):
    """Decided 9 of the process phases: --step still works, but warns."""
    assert ha(["check", "--step", "decompose-fpga"]) == 1
    captured = capsys.readouterr()
    assert captured.err == "ha: --step is deprecated, use --activity\n"
    assert captured.out.startswith("Decompose FPGA (task, in Create Quote):")


def test_step_is_not_in_help(capsys):
    with pytest.raises(SystemExit):
        ha(["check", "--help"])
    out = capsys.readouterr().out
    assert "--activity" in out and "--step" not in out


def test_check_one_activity_lists_its_rules_and_findings(design, capsys):
    code = ha(["check", "--activity", "decompose-fpga"])
    out = capsys.readouterr().out
    assert code == 1
    assert out.startswith("Decompose FPGA (task, in Create Quote): 2 findings\n")
    assert "  ✗ description_001  Every part def has a description   " in out
    assert "        HubFpga: no description yet" in out
    assert "        HubFpga: no parts yet" in out


def test_check_an_activity_without_findings_exits_0(design, capsys):
    ha(["op", "set_part_number", f"def={TOP}", "number=xczu1cg-sbva484-1-e"])
    capsys.readouterr()
    assert ha(["check", "--activity", "select-fpga-device"]) == 0
    assert "no findings" in capsys.readouterr().out


def test_check_activity_json_is_for_agents(design, capsys):
    ha(["check", "--activity", "decompose-fpga", "--json"])
    result = json.loads(capsys.readouterr().out)
    description = result["rules"][0]
    assert (result["activity"], result["kind"]) == ("decompose-fpga", "task")
    assert (result["badge"], result["activities"]) == ("2", [])
    assert description["id"] == "description_001"
    assert description["findings"] == [
        {
            "element": "HubFpga",
            "detail": "no description yet",
            "target": {"def": "HubFpga"},
        }
    ]
    assert description["checked"] == description["passed"] + 1
    assert description["go"] == "part-def/partDef"
    assert result["purpose"].startswith("the FPGA broken down")


def test_every_rule_with_a_place_to_go_gives_its_findings_a_target(design):
    add_subsystem(design)
    run_ha(design, "add-port", "Sense.data_in", "--type", "BitIn")
    run_ha(design, "add-port", f"{TOP}.led", "--type", "BitOut")
    model = _JsonModel([str(design / "sysml")])
    for each in Results(Design(model, TOP)).of_step(PROCESS).all_rules():
        for finding in each.checked.findings:
            assert bool(finding.target) == bool(each.rule.go), each.rule.id


def test_every_step_says_what_it_is_for():
    assert all(step.purpose for step in PROCESS.walk() if step is not PROCESS)


def test_explain_says_what_a_rule_checks_and_where_to_fix_it(capsys):
    assert ha(["check", "--explain", "reset_002"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "reset_002: Every reset has a reset style"
    where = "Develop › Detail Architecture › Define Resets (task)"
    assert lines[1] == f"Activity: {where}"
    assert [line[:10] for line in lines[2:]] == [
        "Checks:   ",
        "Why:      ",
        "Fix:      ",
    ]


def test_unknown_steps_and_rules_are_refused(design, capsys):
    assert ha(["check", "--explain", "nothing_001"]) == 2
    assert ha(["check", "--activity", "nowhere"]) == 2
    err = capsys.readouterr().err
    assert "no rule nothing_001" in err and "no activity nowhere" in err


def test_check_path_still_checks_the_files(design, capsys):
    assert ha(["check", "--path", str(design / "sysml")]) == 0
    assert capsys.readouterr().out == "model ok\n"


def test_the_fpga_s_device_documents_are_checked_with_the_device(no_device):
    """The button LED trial (2026-12-20, D1): vendor_001 asked for the
    device's documents before the device is chosen; device_003 does, in
    Select FPGA Device, and waits for the device."""
    assert not any(
        "its device" in each
        for each in findings([no_device / "sysml"], TOP, "vendor_001")
    )
    select = results(no_device).of_step(step_named("select-fpga-device"))
    assert rule_in(select, "device_003").checked.blocked.startswith("no target device")


@pytest.mark.parametrize(
    "number, said",
    [
        ("", "no part number yet (the device's ordering code)"),
        ("xc7a35ticsg324-1L", "part number xc7a35ticsg324-1L is not a XCZU1CG"),
    ],
)
def test_the_fpga_needs_its_device_s_part_number(design, capsys, number, said):
    """device_004 (the user, 2026-12-20): Vivado builds for the part number,
    so it is checked before Scaffold Design."""
    if number:
        ha(["op", "set_part_number", f"def={TOP}", f"number={number}"])
    capsys.readouterr()
    assert ha(["check", "--activity", "select-fpga-device"]) == 1
    assert f"{TOP}: {said}" in capsys.readouterr().out

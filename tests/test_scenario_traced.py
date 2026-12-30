"""requirement_003 (the P1 trial, 2026-12-30): every scenario traces to a
requirement, the other way from requirement_002. A scenario no requirement
asks for is a missing requirement or behaviour nobody asked for."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.steps import step_named

from rule_findings import findings

TOP = "HubFpga"
FILE = "hub_fpga.json"
REQUIREMENTS = "hub_fpga_requirements.json"
RULE = "requirement_003"


def requirement(identifier: str) -> dict:
    return {"name": identifier.replace("-", "_"), "shortName": identifier}


def top_of(model: dict) -> dict:
    return next(d for d in model["package"]["partDefs"] if d["name"] == TOP)


@pytest.fixture
def design(tmp_path):
    """Two scenarios, SendFrame and LinkLost, and no requirements yet."""
    create_design(tmp_path, TOP, "XCZU1CG")
    sysml = tmp_path / "sysml"
    path = sysml / FILE
    model = json.loads(path.read_text())
    model["schemaVersion"] = "0.20"
    top = top_of(model)
    top["actionDefs"] = [{"name": "SendFrame"}, {"name": "LinkLost"}]
    top["performs"] = [
        {"name": "sendFrame", "type": "SendFrame"},
        {"name": "linkLost", "type": "LinkLost"},
    ]
    path.write_text(json.dumps(model, indent=2))
    return sysml


def import_requirements(sysml: Path) -> None:
    """HR-1, as `ha import-requirements` writes it, imported by the design."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    model["package"].setdefault("imports", []).append({"name": "HubRequirements::**"})
    path.write_text(json.dumps(model, indent=2))
    spec = {"name": "Spec", "requirements": [requirement("HR-1")]}
    document = {
        "schemaVersion": "0.19",
        "package": {"name": "HubRequirements", "packages": [spec]},
    }
    (sysml / REQUIREMENTS).write_text(json.dumps(document))


def allocate(sysml: Path, owner: str, target: str) -> None:
    path = sysml / FILE
    model = json.loads(path.read_text())
    found = next(d for d in model["package"]["partDefs"] if d["name"] == owner)
    found.setdefault("allocations", []).append({"from": "HR_1", "to": target})
    path.write_text(json.dumps(model, indent=2))


def untraced(sysml: Path) -> list[str]:
    return findings([sysml], TOP, RULE)


def checked(sysml: Path):
    trace = Results(Design(_JsonModel([str(sysml)]), TOP)).of_step(
        step_named("trace-requirements")
    )
    return next(each for each in trace.rules if each.rule.id == RULE).checked


def test_waits_for_the_requirements_to_be_imported(design):
    assert checked(design).blocked == "no requirements imported yet"


def test_a_scenario_no_requirement_is_allocated_to_is_a_finding(design):
    import_requirements(design)
    assert untraced(design) == [
        "SendFrame: traces to no requirement",
        "LinkLost: traces to no requirement",
    ]


def test_a_requirement_allocated_to_the_scenario_traces_it(design):
    import_requirements(design)
    allocate(design, TOP, "sendFrame")
    assert untraced(design) == ["LinkLost: traces to no requirement"]
    allocate(design, TOP, "linkLost")
    assert untraced(design) == []


def test_an_allocation_to_a_part_or_the_whole_fpga_traces_no_scenario(design):
    """Only an allocation to the scenario itself counts: SH-12 in P1 is
    allocated to the FPGA (`to self`), which no scenario satisfies."""
    import_requirements(design)
    allocate(design, TOP, "self")
    allocate(design, TOP, "sendFrame.step")
    assert len(untraced(design)) == 2


def test_the_finding_names_the_scenario_for_the_requirements_window(design):
    import_requirements(design)
    allocate(design, TOP, "sendFrame")
    (finding,) = checked(design).findings
    assert finding.target == {"name": "LinkLost"}

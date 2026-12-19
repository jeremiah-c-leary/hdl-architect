"""Section 6, Requirements traceability (sdd/traceability.py; the user,
2026-12-17/18): every leaf part usage with its requirements (none too), and
every requirement with the part usages it reaches: allocated to the part
usage, to its part def, or to a scenario whose steps the part performs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.traceability import traceability_markdown
from hdl_architect.sdd.word import TABLE, trace_widths

from rule_findings import findings

TOP = "SensorHubFpga"
FILE = "sensor_hub_fpga.json"
REQUIREMENTS = "sensor_hub_fpga_requirements.json"

DEFS = [
    {"name": "Uart", "specializes": ["Rtl"]},
    {"name": "Sync", "specializes": ["Rtl"]},
    {
        "name": "Comm",
        "specializes": ["Subsystem"],
        "parts": [
            {"name": "UART", "type": "Uart"},
            {"name": "RX_SYNC", "type": "Sync"},
        ],
    },
]
TOP_PARTS = [
    {"name": "COMM", "type": "Comm"},
    {"name": "PPS_SYNC", "type": "Sync"},
    {"name": "SPARE", "type": "Uart"},
]


def requirement(identifier: str) -> dict:
    return {"name": identifier.replace("-", "_"), "shortName": identifier}


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    sysml = tmp_path / "sysml"
    path = sysml / FILE
    model = json.loads(path.read_text())
    package = model["package"]
    package["partDefs"] += json.loads(json.dumps(DEFS))
    package.setdefault("imports", []).append({"name": "HubRequirements::**"})
    model["schemaVersion"] = "0.20"
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top["parts"] = TOP_PARTS
    top["actionDefs"] = [{"name": "SendFrame"}, {"name": "Lost"}]
    top["performs"] = [
        {"name": "sendFrame", "type": "SendFrame"},
        {"name": "lost", "type": "Lost"},
    ]
    top["allocations"] = [{"from": "sendFrame.out", "to": "COMM.UART.transmit"}]
    path.write_text(json.dumps(model, indent=2))
    spec = {"name": "Spec - Section 3", "requirements": []}
    spec["requirements"] = [requirement(i) for i in ("HR-1", "HR-2", "HR-3", "HR-4")]
    document = {
        "schemaVersion": "0.19",
        "package": {"name": "HubRequirements", "packages": [spec]},
    }
    (sysml / REQUIREMENTS).write_text(json.dumps(document))
    return sysml


def allocate(sysml: Path, owner: str, requirement: str, target: str) -> None:
    path = sysml / FILE
    model = json.loads(path.read_text())
    found = next(d for d in model["package"]["partDefs"] if d["name"] == owner)
    found.setdefault("allocations", []).append({"from": requirement, "to": target})
    path.write_text(json.dumps(model, indent=2))


def generated(sysml: Path) -> tuple[str, list[str]]:
    return traceability_markdown(_JsonModel([sysml]), TOP)


def unreached(sysml: Path) -> list[str]:
    """The rule requirement_002's findings (it used to be 6's warning)."""
    return findings([sysml], TOP, "requirement_002")


def table_rows(text: str, heading: str) -> list[str]:
    lines = text.splitlines()
    start = lines.index(heading) + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append(line)
    return rows


UNITS = "| Part usage | Requirement |"
BY_REQUIREMENT = "| Requirement | Part usage |"


def test_every_leaf_part_usage_is_listed_with_none_until_allocated(design):
    text, problems = generated(design)
    assert table_rows(text, UNITS) == [
        "| COMM.RX\\_SYNC | *none* |",
        "| COMM.UART | *none* |",
        "| PPS\\_SYNC | *none* |",
        "| SPARE | *none* |",
    ]
    assert table_rows(text, BY_REQUIREMENT)[0] == "| HR-1 | *not allocated* |"
    assert problems == []
    assert unreached(design) == [f"HR-{n}: reaches no part usage" for n in range(1, 5)]


def test_the_three_ways_a_requirement_reaches_a_part(design):
    allocate(design, TOP, "HR_1", "PPS_SYNC")
    allocate(design, "Sync", "HR_2", "self")
    allocate(design, TOP, "HR_3", "sendFrame")
    allocate(design, TOP, "HR_3", "COMM.UART")  # and directly: one row
    text, problems = generated(design)
    assert table_rows(text, UNITS) == [
        "| COMM.RX\\_SYNC | HR-2 |",
        "| COMM.UART | HR-3 |",
        "| PPS\\_SYNC | HR-1 |",
        "|  | HR-2 |",
        "| SPARE | *none* |",
    ]
    assert table_rows(text, BY_REQUIREMENT) == [
        "| HR-1 | PPS\\_SYNC |",
        "| HR-2 | COMM.RX\\_SYNC |",
        "|  | PPS\\_SYNC |",
        "| HR-3 | COMM.UART |",
        "| HR-4 | *not allocated* |",
    ]
    assert problems == []
    assert unreached(design) == ["HR-4: reaches no part usage"]


def test_a_scenario_with_no_steps_is_not_traced(design):
    allocate(design, TOP, "HR_1", "lost")
    text, problems = generated(design)
    rows = table_rows(text, BY_REQUIREMENT)
    assert rows[0] == "| HR-1 | *not traced*: lost has no steps |"
    assert "HR-1: reaches no part usage" in unreached(design)


def test_a_container_is_listed_only_when_allocated(design):
    allocate(design, TOP, "HR_1", "COMM")
    text, _ = generated(design)
    assert "| COMM | HR-1 |" in table_rows(text, UNITS)


def test_no_requirements_says_how_to_import_them(design):
    (design / REQUIREMENTS).unlink()
    path = design / FILE
    model = json.loads(path.read_text())
    model["package"]["imports"].remove({"name": "HubRequirements::**"})
    path.write_text(json.dumps(model))
    text, problems = generated(design)
    assert "ha import-requirements" in text
    assert problems == []


# ---------------------------------------------------------------- Word


def cell(text: str = "") -> str:
    run = f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>' if text else ""
    return f"<w:tc><w:tcPr /><w:p>{run}</w:p></w:tc>"


def test_word_narrows_the_requirement_column_and_fixes_the_layout():
    table = (
        '<w:tbl><w:tblPr><w:tblStyle w:val="TraceTable" />'
        '<w:tblW w:type="auto" w:w="0" /></w:tblPr>'
        "<w:tblGrid><w:gridCol /><w:gridCol /></w:tblGrid>"
        f"<w:tr>{cell('Requirement')}{cell('Part usage')}</w:tr>"
        f"<w:tr>{cell('HR-1')}{cell('COMM.UART')}</w:tr></w:tbl>"
    )
    fixed = trace_widths(TABLE.search(table))
    assert '<w:tblW w:w="5000" w:type="pct"/><w:tblLayout w:type="fixed"/>' in fixed
    assert fixed.count('<w:tcW w:w="800" w:type="pct"/>') == 2
    assert fixed.count('<w:tcW w:w="4200" w:type="pct"/>') == 2
    assert '<w:gridCol w:w="1497"/><w:gridCol w:w="7862"/>' in fixed

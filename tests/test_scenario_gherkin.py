"""A scenario's Gherkin (core/scenario_gherkin.py, docs/scenario-gherkin.md;
the user, 2026-12-27): rows of keyword, statement and the port each happens
on, stored as `@GherkinStep` metadata on the scenario's action def, in order.

The design: a new one (`ha new`) whose FPGA has a button in, an LED out and
an interrupt out, and a processor system (a hard block) whose AXI manager
port starts register writes and whose interrupt input takes the FPGA's.
"""

import json
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core import ops
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml
from rule_findings import findings

TOP = "HubFpga"
PERFORM = "button_lights_LED"

GIVEN = {"keyword": "Given", "statement": "The FPGA is out of reset"}
GIVEN_AND = {
    "keyword": "And",
    "statement": "SW has enabled outputs",
    "context": "PS.M_AXI",
}
WHEN = {
    "keyword": "When",
    "statement": "The user presses the button",
    "context": "BUTTON",
}
THEN = {"keyword": "Then", "statement": "The FPGA lights the LED", "context": "LED"}
COUNT = {"keyword": "And", "statement": "The press count goes up", "context": ""}
ROWS = [GIVEN, GIVEN_AND, WHEN, THEN, COUNT]


def ps_def() -> dict:
    return {
        "name": "Ps",
        "specializes": ["HardMacro"],
        "doc": "The processor system.",
        "ports": [
            {"name": "M_AXI", "type": "Axi4LiteManager"},
            {"name": "IRQ", "type": "BitIn"},
        ],
    }


def fpga_ports() -> list[dict]:
    return [
        {"name": "BUTTON", "type": "BitIn"},
        {"name": "LED", "type": "BitOut"},
        {"name": "INT", "type": "BitOut"},
        {"name": "GPIO", "type": "GpioPin"},
    ]


def gpio_pin() -> dict:
    """A bidirectional pin: its one item goes both ways."""
    return {
        "name": "GpioPin",
        "items": [{"name": "level", "direction": "inout", "type": "Level"}],
    }


@pytest.fixture
def folder(tmp_path, monkeypatch) -> Path:
    create_design(tmp_path, TOP, "XCZU1CG")
    monkeypatch.chdir(tmp_path)
    file = tmp_path / "sysml" / "hub_fpga.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    package = doc["package"]
    package["partDefs"].append(ps_def())
    package.setdefault("portDefs", []).append(gpio_pin())
    fpga = next(d for d in package["partDefs"] if d["name"] == TOP)
    fpga.setdefault("ports", []).extend(fpga_ports())
    fpga.setdefault("parts", []).append({"name": "PS", "type": "Ps"})
    write_model_file(file, doc)
    run("add_action", sheet=TOP, name="Button lights LED")
    return tmp_path


def run(operation: str, **args) -> int:
    words = ["op", operation]
    words += [f"{key}={json.dumps(value)}" for key, value in args.items()]
    return ha([*words, "--path", "sysml"])  # options last: Python 3.11's argparse


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder / "sysml"])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    @property
    def doc(self) -> dict:
        return next(iter(self.docs.values()))

    def scenario(self) -> dict:
        def_name = "Button_lights_LED"
        found = []

        def walk(package):
            found.extend(
                a for a in package.get("actionDefs", []) if a["name"] == def_name
            )
            for inner in package.get("packages", []):
                walk(inner)

        walk(self.doc["package"])
        return found[0]

    def save(self) -> None:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        _load_ir_json([self.folder / "sysml"], TOP)  # validates against the schema


def found(folder: Path, rule_id: str) -> list[str]:
    return findings([folder / "sysml"], TOP, rule_id)


def test_the_rows_are_gherkin_steps_in_order(folder):
    session = Session(folder)
    session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    session.save()
    applied = session.scenario()["metadata"]
    assert [m["type"] for m in applied] == ["GherkinStep"] * 5
    assert applied[2]["values"] == {
        "keyword": {"expr": "GherkinKeyword::When"},
        "statement": "The user presses the button",
        "context": "BUTTON",
    }
    assert "context" not in applied[0]["values"]  # a Given names none
    assert applied[4]["values"]["context"] == ""  # the FPGA itself
    assert session.doc["schemaVersion"] == "0.21"
    assert {"name": "PartMetadata::*"} in session.doc["package"]["imports"]
    lines, errors = sysml.package(session.doc["package"])
    text = "\n".join(lines)
    assert errors == []
    assert text.index("GherkinKeyword::Given") < text.index("GherkinKeyword::When")
    assert 'context = "PS.M_AXI";' in text


def test_the_report_gives_the_rows(folder):
    session = Session(folder)
    session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    session.save()
    report = report_as_dict(action_report([folder / "sysml"], TOP))
    scenario = next(a for a in report["actions"] if a["name"] == PERFORM)
    assert [row["keyword"] for row in scenario["gherkin"]] == [
        "Given",
        "And",
        "When",
        "Then",
        "And",
    ]
    assert scenario["gherkin"][0]["context"] is None


def test_new_rows_replace_the_old_and_none_removes_them(folder):
    session = Session(folder)
    session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=[WHEN])
    assert len(session.scenario()["metadata"]) == 1
    session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=[])
    assert "metadata" not in session.scenario()


@pytest.mark.parametrize(
    "rows, code",
    [
        ([{"keyword": "Whenever", "statement": "x"}], "bad_value"),
        ([{"keyword": "When", "statement": "x", "context": "NOPE"}], "not_found"),
        ([{"keyword": "When", "statement": "x", "context": "PS.NOPE"}], "not_found"),
        ("When x", "bad_request"),
    ],
)
def test_a_wrong_row_is_refused_and_changes_nothing(folder, rows, code):
    session = Session(folder)
    with pytest.raises(ops.OpError) as refused:
        session.run("set_gherkin", sheet=TOP, perform=PERFORM, rows=rows)
    assert refused.value.code == code
    assert "metadata" not in session.scenario()


def test_a_scenario_needs_a_when_and_a_then(folder):
    assert found(folder, "scenario_005") == [
        "Button lights LED: no When and no Then yet"
    ]
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=[GIVEN, WHEN])
    assert found(folder, "scenario_005") == ["Button lights LED: no Then yet"]
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    assert found(folder, "scenario_005") == []


def test_each_row_s_port_carries_its_way(folder):
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    assert found(folder, "scenario_006") == []
    wrong = [
        {"keyword": "When", "statement": "x", "context": "LED"},
        {"keyword": "And", "statement": "y"},
        {"keyword": "Then", "statement": "z", "context": "BUTTON"},
        # The hard block's interrupt input is where a result is seen,
        # its manager port where a stimulus starts.
        {"keyword": "And", "statement": "the PS is interrupted", "context": "PS.IRQ"},
    ]
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=wrong)
    assert found(folder, "scenario_006") == [
        "Button lights LED, row 1 (When): a stimulus cannot arrive at LED",
        "Button lights LED, row 2 (And): no port yet",
        "Button lights LED, row 3 (Then): a result cannot be seen at BUTTON",
    ]


def test_a_port_deleted_since_is_found(folder):
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=ROWS)
    file = folder / "sysml" / "hub_fpga.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    fpga = next(d for d in doc["package"]["partDefs"] if d["name"] == TOP)
    fpga["ports"] = [p for p in fpga["ports"] if p["name"] != "LED"]
    write_model_file(file, doc)
    assert found(folder, "scenario_006") == [
        "Button lights LED, row 4 (Then): LED is not a port of the FPGA or of a "
        "hard block"
    ]


def test_an_inout_port_carries_both_ways(folder):
    rows = [
        {"keyword": "When", "statement": "x", "context": "GPIO"},
        {"keyword": "Then", "statement": "y", "context": "GPIO"},
    ]
    run("set_gherkin", sheet=TOP, perform=PERFORM, rows=rows)
    assert found(folder, "scenario_006") == []


def test_properties_save_the_rows_with_a_new_name_in_one_op(folder):
    session = Session(folder)
    session.run(
        "set_action_properties",
        sheet=TOP,
        perform=PERFORM,
        name="Button press lights LED",
        gherkin=[WHEN, THEN],
    )
    session.save()
    renamed = [
        a
        for a in session.doc["package"]["packages"][0].get("actionDefs", [])
        if a["name"] == "Button_press_lights_LED"
    ]
    assert len(renamed[0]["metadata"]) == 2

"""Tracing back (slice 3, 2026-12-13; the user, 2026-12-12: "DAC_CTRL requires
someone else to do something... it is reaching back into the design asking
for an action").

The design (fixtures/scenario_trace): the sheet's go → DEBOUNCE → SEQ, whose
KickTune sends Assert to DAC_CTRL's prepare_tune; TIMER, inside the subsystem
TIMING, whose StartTimer starts with a send, fires Assert out through TIMING's
tick into DAC_CTRL's start_tune. DAC_CTRL's TuneDac waits for both. The
scenario starts at DAC_CTRL and traces back along both.
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "scenario_trace"
SHEET = "DacFpga"
PERFORM = "softwareTunesTheDac"


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, **args) -> ops.Result:
        return ops.run(
            self.model, operation, {"sheet": SHEET, "perform": PERFORM, **args}
        )

    @property
    def scenario(self) -> dict:
        doc = next(d for f, d in self.docs.items() if f.endswith("dac.json"))
        return doc["package"]["actionDefs"][0]

    def report(self) -> dict:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        _load_ir_json([self.folder], SHEET)  # validates against the schema
        return report_as_dict(action_report([self.folder], SHEET))

    def tree(self) -> dict:
        report = self.report()
        assert report["problems"] == []
        return report["actions"][0]["tree"]

    def start_at_dac(self) -> None:
        self.run(
            "walk_step",
            **{"from": {"step": None, "port": None}},
            at={"part": "DAC_CTRL", "port": None},
            action="TuneDac",
        )

    def trace_back(self, port: str, part: str, action: str) -> ops.Result:
        return self.run(
            "trace_back", step="tuneDac", port=port, part=part, action=action
        )


@pytest.fixture
def design(tmp_path) -> Session:
    shutil.copytree(FIXTURE, tmp_path / "scenario_trace")
    return Session(tmp_path / "scenario_trace")


def test_a_step_started_at_its_part_asks_who_sends_its_first_when(design):
    design.start_at_dac()
    path = design.tree()["paths"][0]
    assert path["from"] is None
    assert path["awaits"] == {
        "part": "SEQ",
        "port": "prepare",
        "item": "Assert",
        "crossings": [],
        "choices": [{"actionDef": "KickTune", "performedAs": "kickTune"}],
    }
    wait = path["node"]["wait"]
    assert (wait["item"], wait["port"]) == ("Assert", "start_tune")
    assert wait["traceBack"]["part"] == "TIMING.TIMER"
    assert wait["traceBack"]["crossings"] == [
        {"frame": "TIMING", "port": "tick", "inward": True}
    ]
    assert wait["traceBack"]["choices"] == [
        {"actionDef": "StartTimer", "performedAs": "startTimer"}
    ]


def test_tracing_back_the_first_when_puts_the_sender_first(design):
    design.start_at_dac()
    result = design.trace_back("prepare_tune", "SEQ", "KickTune")
    assert result.data == {"step": "kickTune"}
    assert design.scenario["steps"] == [
        {"action": "kickTune"},
        {"action": "tuneDac", "after": "kickTune"},
    ]
    path = design.tree()["paths"][0]
    assert path["from"] is None
    assert path["awaits"]["part"] == "DEBOUNCE"
    branch = path["node"]["branches"][0]
    assert (branch["state"], branch["next"][0]["step"]) == ("walked", "tuneDac")


def test_tracing_back_twice_reaches_the_sheet(design):
    design.start_at_dac()
    design.trace_back("prepare_tune", "SEQ", "KickTune")
    design.run(
        "trace_back", step="kickTune", port="go", part="DEBOUNCE", action="Debounce"
    )
    assert design.scenario["steps"] == [
        {"action": "debounce"},
        {"action": "kickTune", "after": "debounce"},
        {"action": "tuneDac", "after": "kickTune"},
    ]
    path = design.tree()["paths"][0]
    assert (path["from"], path["awaits"]) == ("go", None)


def test_tracing_back_a_later_when_continues_the_step(design):
    design.start_at_dac()
    design.trace_back("prepare_tune", "SEQ", "KickTune")
    design.trace_back("start_tune", "TIMING.TIMER", "StartTimer")
    assert design.scenario["steps"][-1] == {"action": "startTimer"}
    steps = design.report()["actions"][0]["steps"]
    timer = next(step for step in steps if step["name"] == "startTimer")
    assert timer["part"] == "TIMING.TIMER"
    paths = design.tree()["paths"]
    timer = paths[1]
    assert (timer["from"], timer["awaits"]) == (None, None)
    branch = timer["node"]["branches"][0]
    assert (branch["state"], branch["next"][0]["step"]) == ("continues", "tuneDac")
    tune = paths[0]["node"]["branches"][0]["next"][0]
    assert tune["wait"]["continued"] is True


def test_a_part_that_sends_nothing_there_is_refused(design):
    design.start_at_dac()
    with pytest.raises(ops.OpError, match="sends nothing"):
        design.trace_back("prepare_tune", "TIMING.TIMER", "StartTimer")


def test_removing_the_traced_back_step_asks_again(design):
    design.start_at_dac()
    design.trace_back("prepare_tune", "SEQ", "KickTune")
    design.trace_back("start_tune", "TIMING.TIMER", "StartTimer")
    design.run("remove_from_step", step="startTimer")
    wait = design.tree()["paths"][0]["node"]["branches"][0]["next"][0]["wait"]
    assert wait["traceBack"]["part"] == "TIMING.TIMER"

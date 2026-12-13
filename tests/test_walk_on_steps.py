"""The walk on leaves' steps (0.17, the user 2026-12-12: "build the walk on
Steps first"): when a part's action def says its ports in steps of its own,
the walk links no items. It adds the step, allocated to the part's perform,
and its place in the order (`first a then b;`); the core finds what passes
from one step to the next over the wires (core.actions).

The design (fixtures/walk_steps): the sheet's `go` port is bound to a
sequencer (SEQ) whose KickTune accepts an Assert on `go` and sends `kick` on
`prepare`; `prepare` is wired to the DAC controller's `prepare_tune`, whose
TuneDac accepts an Assert there and sends `tuneMode` on `dac_spi`, bound to
the sheet's own `dac_spi`.
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.generators import sysml

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "walk_steps"
SHEET = "DacFpga"
PERFORM = "softwareTunesTheDac"


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    @property
    def doc(self) -> dict:
        return next(d for f, d in self.docs.items() if f.endswith("dac.json"))

    @property
    def scenario(self) -> dict:
        return self.doc["package"]["actionDefs"][0]

    def saved(self):
        """Write the files and load them (which validates against the schema)."""
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        return _load_ir_json([self.folder], SHEET)

    def report(self) -> dict:
        self.saved()
        found = report_as_dict(action_report([self.folder], SHEET))
        return found


@pytest.fixture
def design(tmp_path) -> Session:
    shutil.copytree(FIXTURE, tmp_path / "walk_steps")
    return Session(tmp_path / "walk_steps")


def walk(session: Session, came_from: dict, at: dict, picked: tuple) -> str:
    action, exit_port = picked
    result = session.run(
        "walk_step",
        sheet=SHEET,
        perform=PERFORM,
        **{"from": came_from, "at": at},
        action=action,
        exit=exit_port,
    )
    return result.data["step"]


@pytest.fixture
def walked(design) -> Session:
    first = walk(
        design,
        {"step": None, "port": "go"},
        {"part": "SEQ", "port": "go"},
        ("KickTune", "prepare"),
    )
    walk(
        design,
        {"step": first, "port": "prepare"},
        {"part": "DAC_CTRL", "port": "prepare_tune"},
        ("TuneDac", "dac_spi"),
    )
    return design


def test_the_walk_stores_the_steps_and_their_order_and_links_no_items(walked):
    scenario = walked.scenario
    assert [a["name"] for a in scenario["actions"]] == ["kickTune", "tuneDac"]
    assert scenario["steps"] == [
        {"action": "kickTune"},
        {"action": "tuneDac", "after": "kickTune"},
    ]
    assert "flows" not in scenario and "bindings" not in scenario
    assert "parameters" not in scenario
    fpga = walked.doc["package"]["partDefs"][2]
    assert fpga["allocations"] == [
        {"from": f"{PERFORM}.kickTune", "to": "SEQ.kickTune"},
        {"from": f"{PERFORM}.tuneDac", "to": "DAC_CTRL.tuneDac"},
    ]
    assert "flows" not in fpga  # no item tied to a port: the steps say them
    assert walked.doc["schemaVersion"] == "0.17"
    walked.saved()
    lines, errors = sysml.package(walked.doc["package"])
    text = "\n".join(lines)
    assert errors == []
    assert "first start then kickTune;" in text
    assert "first kickTune then tuneDac;" in text
    assert "first tuneDac then done;" in text


def test_the_hand_offs_are_found_from_the_steps_and_the_wires(walked):
    report = walked.report()
    assert report["problems"] == []
    performed = report["actions"][0]
    steps = {step["name"]: step for step in performed["steps"]}
    assert [
        (i["item"], i["direction"], i["port"]) for i in steps["kickTune"]["items"]
    ] == [
        ("Assert", "in", "go"),
        ("kick", "out", "prepare"),
    ]
    found = [
        (flow["source"], flow["sourceItem"], flow["target"], flow["targetItem"])
        for flow in performed["flows"]
    ]
    assert found == [
        (None, "go", "kickTune", "Assert"),
        ("kickTune", "kick", "tuneDac", "Assert"),
        ("tuneDac", "tuneMode", None, "dac_spi"),
    ]
    assert all(flow["wired"] and flow["found"] for flow in performed["flows"])


def test_moving_a_step_in_the_list_keeps_what_it_follows(walked):
    walked.run("move_step", sheet=SHEET, perform=PERFORM, step="tuneDac", index=0)
    assert walked.scenario["steps"] == [
        {"action": "tuneDac", "after": "kickTune"},
        {"action": "kickTune"},
    ]
    assert walked.report()["problems"] == []


def test_a_step_that_follows_one_it_cannot_be_reached_from_is_flagged(walked):
    walked.scenario["steps"] = [
        {"action": "tuneDac"},
        {"action": "kickTune", "after": "tuneDac"},
    ]
    problems = walked.report()["problems"]
    assert (
        "DacFpga: DAC_CTRL sends DacSpiWrite on dac_spi, which goes to dac_spi, "
        "not to what SEQ (kickTune) accepts"
    ) in problems


def test_deleting_a_step_takes_it_out_of_the_order(walked):
    walked.run("delete_step", sheet=SHEET, perform=PERFORM, step="kickTune")
    assert walked.scenario["steps"] == [{"action": "tuneDac"}]
    walked.run("delete_step", sheet=SHEET, perform=PERFORM, step="tuneDac")
    assert "steps" not in walked.scenario
    walked.saved()


def test_a_copy_takes_over_the_perform_named_after_it_and_its_steps(walked):
    # The crossbar's case: forwardWriteM1 performs ForwardWriteM0 until
    # ForwardWriteM0 is copied as ForwardWriteM1 (the user, 2026-12-12).
    sequencer = walked.doc["package"]["partDefs"][1]
    sequencer["performs"].append({"name": "kickTuneB", "type": "KickTune"})
    fpga = walked.doc["package"]["partDefs"][2]
    fpga["allocations"][0]["to"] = "SEQ.kickTuneB"
    walked.model.reindex()
    notes = walked.run(
        "copy_action_def",
        **{"def": "Sequencer", "action": "KickTune", "name": "KickTuneB"},
    ).notes
    assert notes == [
        "Copied KickTune as KickTuneB.",
        "kickTuneB now performs KickTuneB, and the 1 scenario step(s) allocated "
        "to it are of it.",
    ]
    assert sequencer["performs"][1] == {"name": "kickTuneB", "type": "KickTuneB"}
    assert walked.scenario["actions"][0]["type"] == "Sequencer::KickTuneB"
    assert walked.report()["problems"] == []

"""The walk from a sheet's own port bound to more than one part (the P1
trial's ADC subsystem, 2026-12-29: its rst feeds the crossbar, the timer and
four channels). As at a part's port that fans out (test_walk_fan_out.py),
the walk takes a hop to any of them.

The design (ha2/fixtures/sheet_fan_out): the sheet's rst is bound to
LED_CTRL and LED_CTRL2 (LedOffOnReset), and SPARE (nothing).
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops, part_paths
from hdl_architect.core.action_ops import def_of, performance
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "sheet_fan_out"
SHEET = "ResetWalkFpga"
PERFORM = "resetTurnsLedOff"
FROM_RST = {"step": None, "port": "rst"}


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def walk(self, at: dict, action: str) -> str:
        args = {"sheet": SHEET, "perform": PERFORM, "from": FROM_RST, "at": at}
        result = ops.run(self.model, "walk_step", {**args, "action": action})
        return result.data["step"]

    def first_path(self) -> dict:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        report = report_as_dict(action_report([self.folder], SHEET))
        scenario = next(a for a in report["actions"] if a["name"] == PERFORM)
        return scenario["tree"]["paths"][0]

    def owner(self) -> dict:
        return performance(self.model, SHEET, PERFORM).owner


@pytest.fixture
def design(tmp_path) -> Session:
    shutil.copytree(FIXTURE, tmp_path / "sheet_fan_out")
    return Session(tmp_path / "sheet_fan_out")


def test_routes_from_sheet_lists_every_part_the_port_feeds(design):
    found = part_paths.routes_from_sheet(design.owner(), "rst", def_of(design.model))
    assert [route.end for route in found] == [
        ("LED_CTRL", "rst"),
        ("LED_CTRL2", "rst"),
        ("SPARE", "rst"),
    ]


def test_trace_from_sheet_still_finds_no_one_place(design):
    route = part_paths.trace_from_sheet(design.owner(), "rst", def_of(design.model))
    assert route.end is None


def test_a_walk_starts_at_any_of_them(design):
    step = design.walk({"part": "LED_CTRL2", "port": "rst"}, "LedOffOnReset")
    path = design.first_path()
    assert path["from"] == "rst"
    assert path["node"]["step"] == step
    assert path["node"]["part"] == "LED_CTRL2"


def test_a_part_it_is_not_bound_to_is_refused(design):
    with pytest.raises(ops.OpError, match="no wire"):
        design.walk({"part": "RST_SYNC", "port": "rst"}, "SyncReset")

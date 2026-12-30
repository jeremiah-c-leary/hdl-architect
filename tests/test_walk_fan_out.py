"""The walk at a port that feeds more than one part (the button LED trial's
J3; P1, 2026-12-29): a reset synchronizer's output feeds every part it
resets. The walk takes a hop to any of them; the scenario's tree keeps the
branch open, listing the parts (`fanOut`), until a step at one of them takes
what is sent (the user: one is enough).

The design (ha2/fixtures/reset_fan_out): rst -> RST_SYNC (SyncReset) ->
rst_sync -> LED_CTRL and LED_CTRL2 (LedOffOnReset), and SPARE (nothing).
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops, part_paths
from hdl_architect.core.action_ops import def_of, performance
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "reset_fan_out"
SHEET = "ResetWalkFpga"
PERFORM = "resetTurnsLedOff"
FAN_OUT = [
    {"part": "LED_CTRL", "port": "rst"},
    {"part": "LED_CTRL2", "port": "rst"},
    {"part": "SPARE", "port": "rst"},
]


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    def walk(self, came_from: dict, at: dict, action: str) -> str:
        args = {"from": came_from, "at": at}
        result = self.run(
            "walk_step", sheet=SHEET, perform=PERFORM, **args, action=action
        )
        return result.data["step"]

    def branch(self) -> dict:
        """The synchronizer's branch on rst_sync, in the scenario's tree."""
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        report = report_as_dict(action_report([self.folder], SHEET))
        scenario = next(a for a in report["actions"] if a["name"] == PERFORM)
        return scenario["tree"]["paths"][0]["node"]["branches"][0]

    def owner(self) -> dict:
        return performance(self.model, SHEET, PERFORM).owner


@pytest.fixture
def synchronized(tmp_path) -> Session:
    """The walk has passed the synchronizer: it is at the fan-out."""
    shutil.copytree(FIXTURE, tmp_path / "reset_fan_out")
    session = Session(tmp_path / "reset_fan_out")
    session.walk(
        {"step": None, "port": "rst"}, {"part": "RST_SYNC", "port": "rst"}, "SyncReset"
    )
    return session


def test_routes_lists_every_part_the_port_feeds(synchronized):
    owner = synchronized.owner()
    found = part_paths.routes(
        owner, ("RST_SYNC", "rst_sync"), def_of(synchronized.model)
    )
    assert [route.end for route in found] == [
        ("LED_CTRL", "rst"),
        ("LED_CTRL2", "rst"),
        ("SPARE", "rst"),
    ]


def test_trace_still_finds_no_one_place(synchronized):
    owner = synchronized.owner()
    route = part_paths.trace(
        owner, ("RST_SYNC", "rst_sync"), def_of(synchronized.model)
    )
    assert route.end is None


def test_the_open_branch_lists_the_fan_out(synchronized):
    branch = synchronized.branch()
    assert branch["state"] == "open"
    assert branch["at"] is None
    assert branch["fanOut"] == FAN_OUT


def test_a_hop_to_one_of_them_is_walked(synchronized):
    synchronized.walk(
        {"step": "syncReset", "port": "rst_sync"},
        {"part": "LED_CTRL2", "port": "rst"},
        "LedOffOnReset",
    )
    branch = synchronized.branch()
    assert branch["state"] == "walked"
    assert branch["at"] == {"part": "LED_CTRL2", "port": "rst"}
    assert [node["step"] for node in branch["next"]] == ["ledOffOnReset"]


def test_a_hop_to_a_part_it_does_not_feed_is_refused(synchronized):
    with pytest.raises(ops.OpError, match="no wire"):
        synchronized.walk(
            {"step": "syncReset", "port": "rst_sync"},
            {"part": "RST_SYNC", "port": "rst"},
            "SyncReset",
        )


# ---------------------------------------------------------------- into a subsystem

# ha2/fixtures/subsystem_fan_out: reset_fan_out with LED_CTRL and LED_CTRL2
# moved into the subsystem LEDS (ha op move_into), its led_ctrl_rst bound to
# both (the P1 trial's ADC, 2026-12-29: its rst feeds every part inside).
SUBSYSTEM = Path(__file__).parent / "ha2" / "fixtures" / "subsystem_fan_out"


@pytest.fixture
def through_subsystem(tmp_path) -> Session:
    shutil.copytree(SUBSYSTEM, tmp_path / "subsystem_fan_out")
    session = Session(tmp_path / "subsystem_fan_out")
    session.walk(
        {"step": None, "port": "rst"}, {"part": "RST_SYNC", "port": "rst"}, "SyncReset"
    )
    return session


def test_the_fan_out_goes_on_into_the_subsystem(through_subsystem):
    branch = through_subsystem.branch()
    assert branch["fanOut"] == [
        {"part": "SPARE", "port": "rst"},
        {"part": "LEDS.LED_CTRL", "port": "rst"},
        {"part": "LEDS.LED_CTRL2", "port": "rst"},
    ]


def test_a_hop_to_a_part_inside_is_walked(through_subsystem):
    through_subsystem.walk(
        {"step": "syncReset", "port": "rst_sync"},
        {"part": "LEDS.LED_CTRL2", "port": "rst"},
        "LedOffOnReset",
    )
    branch = through_subsystem.branch()
    assert branch["state"] == "walked"
    assert [node["part"] for node in branch["next"]] == ["LEDS.LED_CTRL2"]

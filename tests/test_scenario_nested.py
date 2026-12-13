"""A scenario down and up the hierarchy (the user, 2026-12-13: "That way I can
see the sequence diagram going down and up the hierarchy").

The design (fixtures/scenario_nested): go → SYNC → A, a subsystem holding
DAC_CTRL → B (a subsystem holding DAC_SPI) → RF. Each leaf has one When. The
walk places each step on its part by its path from the sheet (`allocate
goToRf.sendSpiWrite to A.B.DAC_SPI.sendSpiWrite;`, the feature chain SysON
resolved three deep, nestcheck-017); the tree says which frame edges each
arrow crosses.
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.generators import sysml

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "scenario_nested"
SHEET = "DacFpga"
PERFORM = "goToRf"


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    @property
    def doc(self) -> dict:
        return next(d for f, d in self.docs.items() if f.endswith("dac.json"))

    def part_def(self, name: str) -> dict:
        return next(d for d in self.doc["package"]["partDefs"] if d["name"] == name)

    def walk(self, came_from: tuple, at: tuple, action: str) -> str:
        args = {
            "sheet": SHEET,
            "perform": PERFORM,
            "from": {"step": came_from[0], "port": came_from[1]},
            "at": {"part": at[0], "port": at[1]},
            "action": action,
        }
        return ops.run(self.model, "walk_step", args).data["step"]

    def report(self) -> dict:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        _load_ir_json([self.folder], SHEET)  # validates against the schema
        return report_as_dict(action_report([self.folder], SHEET))


@pytest.fixture
def design(tmp_path) -> Session:
    shutil.copytree(FIXTURE, tmp_path / "scenario_nested")
    return Session(tmp_path / "scenario_nested")


def walked(design: Session) -> Session:
    design.walk((None, "go"), ("SYNC", "din"), "Synchronize")
    design.walk(("synchronize", "dout"), ("A.DAC_CTRL", "start"), "TuneDac")
    design.walk(("tuneDac", "cmd"), ("A.B.DAC_SPI", "cmd"), "SendSpiWrite")
    design.walk(("sendSpiWrite", "spi"), ("A.RF", "spi"), "ConfigureRf")
    return design


def test_each_step_is_allocated_by_its_part_path(design):
    walked(design)
    assert [a["to"] for a in design.part_def("DacFpga")["allocations"]] == [
        "SYNC.synchronize",
        "A.DAC_CTRL.tuneDac",
        "A.B.DAC_SPI.sendSpiWrite",
        "A.RF.configureRf",
    ]


def test_the_tree_goes_down_into_a_and_b_and_up_to_rf(design):
    report = walked(design).report()
    assert report["problems"] == []
    path = report["actions"][0]["tree"]["paths"][0]
    sync = path["node"]
    assert (sync["step"], sync["part"]) == ("synchronize", "SYNC")
    to_ctrl = sync["branches"][0]
    assert to_ctrl["state"] == "walked"
    assert to_ctrl["crossings"] == [{"frame": "A", "port": "start", "inward": True}]
    ctrl = to_ctrl["next"][0]
    assert ctrl["part"] == "A.DAC_CTRL"
    to_spi = ctrl["branches"][0]
    assert to_spi["crossings"] == [{"frame": "A.B", "port": "cmd", "inward": True}]
    spi = to_spi["next"][0]
    assert spi["part"] == "A.B.DAC_SPI"
    to_rf = spi["branches"][0]
    assert to_rf["crossings"] == [{"frame": "A.B", "port": "spi", "inward": False}]
    rf = to_rf["next"][0]
    assert (rf["step"], rf["part"], rf["branches"]) == ("configureRf", "A.RF", [])


def test_before_a_step_is_picked_the_arrival_is_open_at_the_inner_part(design):
    design.walk((None, "go"), ("SYNC", "din"), "Synchronize")
    branch = design.report()["actions"][0]["tree"]["paths"][0]["node"]["branches"][0]
    assert branch["state"] == "open"
    assert branch["at"] == {"part": "A.DAC_CTRL", "port": "start"}


def test_a_step_must_be_reached_by_a_wire_across_the_frames(design):
    design.walk((None, "go"), ("SYNC", "din"), "Synchronize")
    with pytest.raises(ops.OpError, match="no wire"):
        design.walk(("synchronize", "dout"), ("A.RF", "spi"), "ConfigureRf")


def test_the_sysml_text_allocates_through_the_parts(design):
    walked(design).report()
    text = "\n".join(sysml.package(design.doc["package"])[0])
    assert "allocate goToRf.sendSpiWrite to A.B.DAC_SPI.sendSpiWrite;" in text

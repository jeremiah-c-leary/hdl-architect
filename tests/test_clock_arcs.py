"""Clock arcs (the user, 2026-12-10, for the CDC window's clock groups): a
clock output of a leaf part def says the clock input it is derived from
(@DerivedFrom), or that a clock starts there (@ClockSource). Nothing is
chosen for the architect; renames and deletes of the input follow."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design
from hdl_architect.core.synchronous_ops import derived_from
from hdl_architect.generators import sysml

TOP = "DroneFpga"
PLL = "Pll"


@pytest.fixture
def folder(tmp_path):
    """A design whose part def Pll has a clock input refclk and two outputs."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    doc["package"]["imports"].append({"name": "PartMetadata::*"})
    doc["package"]["partDefs"].append(
        {
            "name": PLL,
            "specializes": ["Rtl"],
            "ports": [
                {"name": "refclk", "type": "ClockIn"},
                {"name": "clk_100", "type": "ClockOut"},
                {"name": "clk_33", "type": "ClockOut"},
            ],
        }
    )
    write_model_file(path, doc)
    return tmp_path


def run(folder, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    return result


def port(folder, name: str) -> dict:
    owner = ops.Model(read_model_files([folder])).part_def(PLL)[2]
    return next(usage for usage in owner["ports"] if usage["name"] == name)


def arc(folder, name: str, source: str | None) -> ops.Result:
    return run(folder, "set_clock_arc", {"def": PLL, "port": name, "source": source})


def test_nothing_is_chosen_for_a_new_clock_output(folder):
    run(folder, "add_port", {"def": PLL, "name": "clk_50", "type": "ClockOut"})
    assert "metadata" not in port(folder, "clk_50")


def test_derived_from_an_input_or_a_source(folder):
    arc(folder, "clk_100", "refclk")
    assert port(folder, "clk_100")["metadata"] == [
        {"type": "DerivedFrom", "values": {"clock": "refclk"}}
    ]
    arc(folder, "clk_100", None)
    assert port(folder, "clk_100")["metadata"] == [{"type": "ClockSource"}]
    check_model([folder])


def test_only_a_clock_input_of_the_def_and_only_on_a_clock_output(folder):
    with pytest.raises(ops.OpError, match="no clock input clk_33"):
        arc(folder, "clk_100", "clk_33")
    with pytest.raises(ops.OpError, match="not a clock output"):
        arc(folder, "refclk", None)


def test_renaming_the_input_updates_its_arcs(folder):
    arc(folder, "clk_100", "refclk")
    run(folder, "rename_port", {"def": PLL, "old": "refclk", "new": "ref"})
    assert derived_from(port(folder, "clk_100")) == "ref"


def test_deleting_the_input_leaves_its_arcs_undecided(folder):
    arc(folder, "clk_100", "refclk")
    arc(folder, "clk_33", None)
    result = run(folder, "delete_port", {"def": PLL, "port": "refclk"})
    assert "metadata" not in port(folder, "clk_100"), "not silently a source"
    assert port(folder, "clk_33")["metadata"] == [{"type": "ClockSource"}]
    assert any("clk_100: its clock arc" in note for note in result.notes)


def test_a_port_no_longer_a_clock_output_drops_its_arc(folder):
    arc(folder, "clk_100", "refclk")
    run(
        folder,
        "set_interface",
        {"ports": [{"def": PLL, "port": "clk_100"}], "type": "BitOut"},
    )
    assert "DerivedFrom" not in json.dumps(port(folder, "clk_100"))


def test_the_sysml_text_says_it(folder, tmp_path_factory):
    arc(folder, "clk_100", "refclk")
    arc(folder, "clk_33", None)
    out = tmp_path_factory.mktemp("sysml")
    assert sysml.main(["--path", str(folder / "sysml"), "--out", str(out)]) == 0
    text = "\n".join(f.read_text() for f in out.rglob("*.sysml"))
    assert "@DerivedFrom" in text and 'clock = "refclk"' in text
    assert "@ClockSource;" in text

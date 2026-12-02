"""A subsystem's only clock (or reset) input joining a net takes everything
of that kind inside it along, on down (HA 2's clocks and resets mode,
decided with the user 2026-12-02); two inputs: nothing inside changes."""

from __future__ import annotations

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files
from hdl_architect.core.new_design import create_design

TOP = "Top"


@pytest.fixture
def model(tmp_path):
    folder = tmp_path / "design"
    create_design(folder, TOP, "XCZU5EG")
    made = ops.Model(read_model_files([folder]))

    def run(operation, **args):
        return ops.run(made, operation, args)

    made.run = run
    run("add_part", sheet=TOP, name="src", kind="Rtl")
    run("add_port", **{"def": "Src", "name": "clk_out", "type": "ClockOut"})
    run("add_part", sheet=TOP, name="sub", kind="Subsystem")
    run("add_port", **{"def": "Sub", "name": "clk", "type": "ClockIn"})
    run("add_part", sheet="Sub", name="leaf", kind="Rtl")
    run("add_port", **{"def": "Leaf", "name": "clk", "type": "ClockIn"})
    run("add_part", sheet="Sub", name="inner", kind="Subsystem")
    run("add_port", **{"def": "Inner", "name": "clk", "type": "ClockIn"})
    run("add_part", sheet="Inner", name="deep", kind="Rtl")
    run("add_port", **{"def": "Deep", "name": "clk", "type": "ClockIn"})
    return made


def bindings(model, sheet):
    return [b["ends"] for b in model.part_def(sheet)[2].get("bindings", [])]


def test_one_clock_input_takes_everything_inside_along(model):
    result = model.run("assign_net", sheet=TOP, end="sub.clk", source="src.clk_out")
    assert ["clk", "leaf.clk"] in bindings(model, "Sub")
    assert ["clk", "inner.clk"] in bindings(model, "Sub")
    assert ["clk", "deep.clk"] in bindings(model, "Inner")  # on down
    assert "2 clock port(s) inside Sub followed." in result.notes
    assert "1 clock port(s) inside Inner followed." in result.notes


def test_two_clock_inputs_leave_the_inside_alone(model):
    model.run("add_port", **{"def": "Sub", "name": "clk_b", "type": "ClockIn"})
    result = model.run("assign_net", sheet=TOP, end="sub.clk", source="src.clk_out")
    assert bindings(model, "Sub") == []
    assert any("2 clock inputs" in note for note in result.notes)


def test_what_is_assigned_inside_already_stays(model):
    model.run("add_port", **{"def": "Leaf", "name": "clk_gen", "type": "ClockOut"})
    model.run("add_port", **{"def": "Deep", "name": "clk2", "type": "ClockIn"})
    model.run("assign_net", sheet="Inner", end="deep.clk", source="clk")
    model.run("assign_net", sheet=TOP, end="sub.clk", source="src.clk_out")
    assert ["clk", "deep.clk"] in bindings(model, "Inner")

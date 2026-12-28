"""Moving part usages into and out of a HW assembly or a subsystem (the
user, 2026-12-28; docs/board-level-mockup.md, D2 mockup)."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.move_parts import move_into, move_out
from hdl_architect.core.new_design import create_design
from rule_findings import findings

TOP = "SensorHubFpga"
SYSTEM = "SensorHubFpgaSystem"


@pytest.fixture
def design(tmp_path):
    """The system sheet: the FPGA, two alarms each wired to an FPGA port, two
    I2C parts on one FPGA bus, and an empty HW assembly ALARMS."""
    create_design(tmp_path, TOP, "XCZU1CG")
    path = tmp_path / "sysml" / "sensor_hub_fpga.json"
    doc = json.loads(path.read_text())
    defs = doc["package"]["partDefs"]
    by_name = {each["name"]: each for each in defs}
    by_name[TOP]["ports"] = [
        {"name": "alarm0_n", "type": "BitIn"},
        {"name": "alarm1_n", "type": "BitIn"},
        {"name": "i2c", "type": "BitIn"},
    ]
    defs += [
        hw("Opto", "out", "BitOut"),
        hw("Temp", "i2c", "BitOut"),
        {"name": "Alarms", "specializes": ["HwAssembly"]},
    ]
    system = by_name[SYSTEM]
    system["parts"] += [
        {"name": "A0", "type": "Opto"},
        {"name": "A1", "type": "Opto"},
        {"name": "T0", "type": "Temp"},
        {"name": "T1", "type": "Temp"},
        {"name": "ALARMS", "type": "Alarms"},
    ]
    system["connections"] = [
        {"ends": ["FPGA.alarm0_n", "A0.out"]},
        {"ends": ["FPGA.alarm1_n", "A1.out"]},
        {"ends": ["FPGA.i2c", "T0.i2c"]},
        {"ends": ["FPGA.i2c", "T1.i2c"]},
    ]
    path.write_text(json.dumps(doc, indent=2))
    return tmp_path / "sysml"


def hw(name: str, port: str, port_type: str) -> dict:
    return {
        "name": name,
        "specializes": ["HwPart"],
        "doc": "A board part.",
        "ports": [{"name": port, "type": port_type}],
    }


def model_of(design) -> ops.Model:
    return ops.Model(read_model_files([str(design)]))


def definition(model, name: str) -> dict:
    return model.part_def(name)[2]


def wires(sheet: dict, kind: str = "connections") -> list[list[str]]:
    return [wire["ends"] for wire in sheet.get(kind, [])]


def test_moving_in_splits_each_wire_at_a_new_edge_port(design):
    model = model_of(design)
    result = move_into(model, SYSTEM, ["A0", "A1"], "ALARMS")
    alarms = definition(model, "Alarms")
    assert [p["name"] for p in alarms["parts"]] == ["A0", "A1"]
    assert alarms["ports"] == [
        {"name": "a0_out", "type": "BitOut"},
        {"name": "a1_out", "type": "BitOut"},
    ]
    assert wires(alarms, "bindings") == [["a0_out", "A0.out"], ["a1_out", "A1.out"]]
    assert wires(definition(model, SYSTEM))[:2] == [
        ["FPGA.alarm0_n", "ALARMS.a0_out"],
        ["FPGA.alarm1_n", "ALARMS.a1_out"],
    ]
    assert result.notes == [
        "moved 2 part(s) into ALARMS; added 2 port(s) (a0_out, a1_out); "
        "rewired 2 wire(s)"
    ]


def test_a_bus_to_several_parts_that_move_gets_one_edge_port(design):
    model = model_of(design)
    move_into(model, SYSTEM, ["T0", "T1"], "ALARMS")
    alarms = definition(model, "Alarms")
    assert [p["name"] for p in alarms["ports"]] == ["t0_i2c"]
    assert wires(alarms, "bindings") == [["t0_i2c", "T0.i2c"], ["t0_i2c", "T1.i2c"]]
    assert ["FPGA.i2c", "ALARMS.t0_i2c"] in wires(definition(model, SYSTEM))
    assert len(wires(definition(model, SYSTEM))) == 3


def test_moving_out_makes_the_wire_direct_again(design):
    model = model_of(design)
    move_into(model, SYSTEM, ["A0", "A1"], "ALARMS")
    result = move_out(model, "Alarms", ["A1"])
    alarms = definition(model, "Alarms")
    assert [p["name"] for p in alarms["ports"]] == ["a0_out"]
    assert wires(alarms, "bindings") == [["a0_out", "A0.out"]]
    system = wires(definition(model, SYSTEM))
    assert ["FPGA.alarm1_n", "A1.out"] in system
    assert not [ends for ends in system if "ALARMS.a1_out" in ends]
    assert "removed 1 port(s) (a1_out)" in result.notes[0]


def test_an_edge_port_another_part_still_uses_stays(design):
    model = model_of(design)
    move_into(model, SYSTEM, ["T0", "T1"], "ALARMS")
    move_out(model, "Alarms", ["T1"])
    alarms = definition(model, "Alarms")
    assert [p["name"] for p in alarms["ports"]] == ["t0_i2c"]
    system = wires(definition(model, SYSTEM))
    assert ["FPGA.i2c", "ALARMS.t0_i2c"] in system
    assert ["FPGA.i2c", "T1.i2c"] in system


def test_the_rules_follow_the_moved_parts(design):
    model = model_of(design)
    move_into(model, SYSTEM, ["A0", "A1", "T0", "T1"], "ALARMS")
    for path, doc in model.docs.items():
        write_model_file(path, doc)
    assert findings([design], TOP, "system_003") == []
    assert findings([design], TOP, "part_002") == []


def test_refused_moves(design):
    model = model_of(design)
    with pytest.raises(ops.OpError, match="cannot move into itself"):
        move_into(model, SYSTEM, ["ALARMS"], "ALARMS")
    with pytest.raises(ops.OpError, match="is not a HW assembly or a subsystem"):
        move_into(model, SYSTEM, ["A1"], "A0")
    with pytest.raises(ops.OpError, match="the FPGA: it goes on the system sheet"):
        move_into(model, SYSTEM, ["FPGA"], "ALARMS")
    definition(model, SYSTEM)["parts"].append({"name": "MORE", "type": "Alarms"})
    with pytest.raises(ops.OpError, match="Alarms has 2 part usages"):
        move_into(model, SYSTEM, ["A0"], "ALARMS")


def test_a_subsystem_inside_the_fpga_too(design):
    """The FPGA's edge port bound to a block: the outer half stays a bind."""
    model = model_of(design)
    for name, kind in (("Blk", "Rtl"), ("Sub", "Subsystem")):
        ops.add_part_def(model, TOP, name, kind)
        ops.add_part(model, TOP, name.upper(), def_name=name)
    fpga = definition(model, TOP)
    fpga["bindings"] = [{"ends": ["alarm0_n", "BLK.clk"]}]
    move_into(model, TOP, ["BLK"], "SUB")
    assert wires(definition(model, TOP), "bindings") == [["alarm0_n", "SUB.blk_clk"]]
    assert wires(definition(model, "Sub"), "bindings") == [["blk_clk", "BLK.clk"]]
    assert {"name": "blk_clk", "type": "ClockIn"} in definition(model, "Sub")["ports"]

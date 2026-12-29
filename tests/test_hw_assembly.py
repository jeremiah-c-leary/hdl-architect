"""HW assemblies (the user, 2026-12-28; docs/board-level-mockup.md, D): a
group of HW parts on the board, outside the FPGA. It goes on the system
sheet (or in another assembly), holds HW parts, is born without a clock,
and the system rules follow wires through its edge ports."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files
from hdl_architect.core.new_design import create_design
from rule_findings import findings

TOP = "SensorHubFpga"
SYSTEM = "SensorHubFpgaSystem"


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    return tmp_path / "sysml"


def model_of(design) -> ops.Model:
    model = ops.Model(read_model_files([str(design)]))
    for name, kind in (("Alarms", "HwAssembly"), ("Opto", "HwPart"), ("Ctrl", "Rtl")):
        ops.add_part_def(model, TOP, name, kind)
    return model


def test_an_assembly_is_born_without_a_clock(design):
    model = model_of(design)
    assert "ports" not in model.part_def("Alarms")[2]


def test_it_goes_on_the_system_sheet_and_holds_hw_parts(design):
    model = model_of(design)
    ops.add_part(model, SYSTEM, "ALARMS", def_name="Alarms")
    ops.add_part(model, "Alarms", "A0", def_name="Opto")
    with pytest.raises(ops.OpError, match="a part for inside the FPGA"):
        ops.add_part(model, "Alarms", "CTRL", def_name="Ctrl")
    with pytest.raises(ops.OpError, match="Alarms is a board part"):
        ops.add_part(model, TOP, "ALARMS", def_name="Alarms")


def wired_design(design) -> None:
    """ALARMS on the system sheet: its a0 wired to the FPGA, a1 not; inside,
    A0 bound to a0 and A1 to a1."""
    path = design / "sensor_hub_fpga.json"
    doc = json.loads(path.read_text())
    defs = doc["package"]["partDefs"]
    by_name = {each["name"]: each for each in defs}
    by_name[TOP]["ports"] = [{"name": "alarm0_n", "type": "BitIn"}]
    defs.append(
        {
            "name": "Opto",
            "specializes": ["HwPart"],
            "ports": [{"name": "out", "type": "BitOut"}],
        }
    )
    defs.append(
        {
            "name": "Alarms",
            "specializes": ["HwAssembly"],
            "ports": [
                {"name": "a0", "type": "BitOut"},
                {"name": "a1", "type": "BitOut"},
            ],
            "parts": [{"name": "A0", "type": "Opto"}, {"name": "A1", "type": "Opto"}],
            "bindings": [{"ends": ["a0", "A0.out"]}, {"ends": ["a1", "A1.out"]}],
        }
    )
    system = by_name[SYSTEM]
    system["parts"].append({"name": "ALARMS", "type": "Alarms"})
    system["connections"] = [{"ends": ["FPGA.alarm0_n", "ALARMS.a0"]}]
    path.write_text(json.dumps(doc, indent=2))


def test_system_003_follows_the_wire_through_the_assembly(design):
    wired_design(design)
    assert findings([design], TOP, "system_003") == [
        f"{SYSTEM}.ALARMS.A1: not wired to the FPGA"
    ]
    assert findings([design], TOP, "system_002") == []
    assert findings([design], TOP, "part_002") == []


def test_the_hw_parts_inside_need_descriptions_too(design):
    wired_design(design)
    assert findings([design], TOP, "description_002") == ["Opto: no description yet"]


def test_standard_001_asks_the_hw_part_inside_not_the_assembly(design):
    """The user, 2026-12-28: an assembly's edge port only passes the
    interface on; the HW part inside owns it (and 4.3 shows that part)."""
    wired_design(design)
    assert findings([design], TOP, "standard_001") == [
        "Opto.out: no protocol standard and no Fixed yet"
    ]

"""Which part defs a sheet may hold (the user, 2026-12-28; docs/
board-level-mockup.md, E): add_part refuses a part on the wrong sheet, and
part_002 finds those placed before."""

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
    for name, kind in (("Ctrl", "Rtl"), ("Adc", "HwPart"), ("Sub", "Subsystem")):
        ops.add_part_def(model, TOP, name, kind)
    return model


def refusal(model, sheet: str, def_name: str) -> str:
    with pytest.raises(ops.OpError) as error:
        ops.add_part(model, sheet, "x", def_name=def_name)
    assert error.value.code == "wrong_sheet"
    return str(error.value)


def test_the_system_sheet_takes_hw_parts_and_refuses_fpga_blocks(design):
    model = model_of(design)
    assert ops.add_part(model, SYSTEM, "adc", def_name="Adc").data["type"] == "Adc"
    assert refusal(model, SYSTEM, "Ctrl") == (
        "Ctrl is a part for inside the FPGA: it goes on the FPGA's sheet or a "
        f"subsystem's, not on {SYSTEM}'s sheet"
    )
    assert "Sub is a part for inside the FPGA" in refusal(model, SYSTEM, "Sub")


def test_the_fpga_sheet_takes_blocks_and_refuses_board_parts(design):
    model = model_of(design)
    assert ops.add_part(model, TOP, "ctrl", def_name="Ctrl").data["type"] == "Ctrl"
    assert refusal(model, TOP, "Adc") == (
        "Adc is a board part: it goes on the system sheet or a HW assembly's "
        f"sheet, not on {TOP}'s sheet"
    )
    assert "goes nowhere: it is the top" in refusal(model, TOP, SYSTEM)


def test_a_new_part_def_of_a_kind_is_refused_too(design):
    model = model_of(design)
    with pytest.raises(ops.OpError, match="a board part"):
        ops.add_part(model, TOP, "led", kind="HwPart")


def test_part_002_finds_the_parts_placed_before(design):
    path = design / "sensor_hub_fpga.json"
    doc = json.loads(path.read_text())
    defs = doc["package"]["partDefs"]
    defs.append({"name": "Ctrl", "specializes": ["Rtl"]})
    defs.append({"name": "Adc", "specializes": ["HwPart"]})
    by_name = {each["name"]: each for each in defs}
    by_name[SYSTEM]["parts"].append({"name": "CTRL", "type": "Ctrl"})
    by_name[TOP]["parts"] = [{"name": "ADC", "type": "Adc"}]
    path.write_text(json.dumps(doc, indent=2))
    assert findings([design], TOP, "part_002") == [
        f"{SYSTEM}.CTRL: Ctrl is a part for inside the FPGA: it goes on the "
        f"FPGA's sheet or a subsystem's, not on {SYSTEM}'s sheet",
        f"{TOP}.ADC: Adc is a board part: it goes on the system sheet or a HW "
        f"assembly's sheet, not on {TOP}'s sheet",
    ]

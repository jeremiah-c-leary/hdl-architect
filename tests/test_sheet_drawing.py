"""hdl_architect.drawing: a sheet as SVG from the model and HA 2's layout,
placed and wired the way HA 2 draws it, with no browser."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.files import layout_file
from hdl_architect.core.new_design import create_design
from hdl_architect.drawing.sheet import STYLE_FILE, draw_sheet

STATIC = Path(STYLE_FILE).parent
# Column 0 starts after the edge band and the first gutter: 16 + 120 + 60.
FIRST_COLUMN = 196
# Column 1: after column 0 (170) and a gutter one wire wide (60 + 12).
SECOND_COLUMN = FIRST_COLUMN + 170 + 72


def run(*argv) -> None:
    assert ha(list(argv)) == 0


@pytest.fixture
def design(tmp_path):
    """SensorSystem (a SystemPart): FPGA and ADC, wired SPI to SPI."""
    create_design(tmp_path, "SensorFpga", "XCZU1CG")
    sysml = str(tmp_path / "sysml")
    run("add-port", "SensorFpga.adc", "--type", "Spi4WireController", "--path", sysml)
    for name, kind in (("SensorSystem", "SystemPart"), ("Adc", "HwPart")):
        run(
            "add-part-def", name, "--kind", kind, "--top", "SensorFpga", "--path", sysml
        )
    run("add-port", "Adc.spi", "--type", "Spi4WireTarget", "--path", sysml)
    run("add-part-usage", "SensorSystem.FPGA", "--def", "SensorFpga", "--path", sysml)
    run("add-part-usage", "SensorSystem.ADC", "--def", "Adc", "--path", sysml)
    run("connect", "--sheet", "SensorSystem", "FPGA.adc", "ADC.spi", "--path", sysml)
    return tmp_path


def lay_out(design, adc_y: float = 100, place_adc: bool = True) -> None:
    """FPGA in column 0, its port on the right; ADC in column 1, port left."""
    parts = {
        "FPGA": {
            "col": 0,
            "y": 100,
            "h": 120,
            "ports": {"adc": {"side": "right", "offset": 50}},
        },
        "ADC": {
            "col": 1,
            "y": adc_y,
            "h": 70,
            "ports": {"spi": {"side": "left", "offset": 50}},
        },
    }
    if not place_adc:
        del parts["ADC"]
    layout = {"sheets": {"SensorSystem": {"columns": 2, "edge": {}, "parts": parts}}}
    path = layout_file(design / "sysml" / "sensor_fpga.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(layout))


def test_a_level_wire_is_straight_between_the_ports(design):
    lay_out(design)
    drawing = draw_sheet([design / "sysml"], "SensorSystem")
    assert drawing.problems == []
    assert f'd="M{FIRST_COLUMN + 170},150 H{SECOND_COLUMN}"' in drawing.svg


def test_a_wire_between_heights_turns_in_front_of_the_port_facing_it(design):
    lay_out(design, adc_y=120)
    drawing = draw_sheet([design / "sysml"], "SensorSystem")
    turn = SECOND_COLUMN - 14
    path = f'd="M{FIRST_COLUMN + 170},150 H{turn} V170 H{SECOND_COLUMN}"'
    assert path in drawing.svg


def test_parts_take_their_kind_s_colour_and_ports_their_interface(design):
    lay_out(design)
    svg = draw_sheet([design / "sysml"], "SensorSystem").svg
    assert 'fill="#c96a61"' in svg  # FpgaPart
    assert 'fill="#7c5cc4"' in svg  # HwPart
    assert "adc · Spi4WireController" in svg
    assert "spi · Spi4WireTarget" in svg


def test_a_part_the_layout_does_not_place_is_left_out_and_named(design):
    lay_out(design, place_adc=False)
    drawing = draw_sheet([design / "sysml"], "SensorSystem")
    assert drawing.problems == [
        "SensorSystem.ADC has no place in the layout (open the sheet in HA 2 "
        "to place it): left out"
    ]
    assert ">ADC<" not in drawing.svg


def test_the_same_files_give_the_same_drawing(design):
    lay_out(design, adc_y=120)
    first = draw_sheet([design / "sysml"], "SensorSystem").svg
    assert draw_sheet([design / "sysml"], "SensorSystem").svg == first


def test_ha2_reads_the_same_sizes_and_colours():
    """One file for both drawings: HA 2's state.js imports it."""
    state = (STATIC / "state.js").read_text()
    assert 'import sheetStyle from "./sheet_style.json"' in state
    assert "export const GEOMETRY = sheetStyle.geometry;" in state
    assert "export const KIND_COLORS = sheetStyle.kindColors;" in state

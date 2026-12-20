"""The FPGA's pins file (flow/pins_file.py), written once by `ha scaffold`:
every pin TBD, the designer fills them in (the user, 2026-12-20)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hdl_architect.core.new_design import create_design
from hdl_architect.flow import pins_file, scaffold
from settings_file import set_part_number, set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
PORTS = [
    {"name": "clk", "type": "ClockIn"},
    {"name": "leds", "type": "BitsIn", "redefines": {"bits": 2}},
    {"name": "adc", "type": "Spi4WireTarget"},
]


@pytest.fixture
def design(tmp_path) -> Path:
    """A new design whose top has a clock, two bits and an SPI port."""
    folder = tmp_path / "design"
    create_design(folder, "Top", "XC7A35T")
    set_scaffold(
        folder / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "board"',
    )
    path = folder / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    top = next(p for p in doc["package"]["partDefs"] if p["name"] == "Top")
    top["ports"] = PORTS
    path.write_text(json.dumps(doc, indent=2))
    return folder


def scaffolded(design: Path) -> Path:
    scaffold.main(["--config", str(design / "ha.toml")])  # warns: adc_sdo unwired
    return design.parent / "ws" / "constraints"


def test_every_pin_gets_a_tbd_package_pin_and_iostandard(design):
    text = (scaffolded(design) / "top_pins.xdc").read_text()
    assert "# Pins of Top (XC7A35T)" in text
    assert "set_property PACKAGE_PIN TBD [get_ports clk]" in text
    assert "set_property IOSTANDARD  TBD [get_ports {leds[1]}]" in text
    assert "set_property PACKAGE_PIN TBD [get_ports adc_sclk]" in text
    assert "# clk : ClockIn (not wired on the system sheet)" in text


def test_the_synth_target_reads_it_through_its_own_core(design):
    folder = scaffolded(design)
    pins_core = yaml.safe_load((folder / "top_pins.core").read_text())
    assert pins_core["filesets"]["pins"]["files"] == ["top_pins.xdc"]
    top_core = design.parent / "ws" / "fpga" / "top" / "gen" / "top.core"
    core = yaml.safe_load(top_core.read_text().split("\n", 1)[1])
    assert core["filesets"]["pins"]["depend"] == ["acme:board:top_pins"]
    assert core["targets"]["synth"]["filesets"] == ["rtl", "pins"]
    assert "pins" not in core["targets"]["sim"]["filesets"]


def test_it_is_written_once_and_pins_added_or_removed_are_warned(design, capsys):
    xdc = scaffolded(design) / "top_pins.xdc"
    filled = xdc.read_text().replace("TBD [get_ports clk]", "E3 [get_ports clk]")
    xdc.write_text(filled.replace("{leds[1]}", "{leds[7]}"))
    capsys.readouterr()
    scaffold.main(["--config", str(design / "ha.toml")])
    assert "E3 [get_ports clk]" in xdc.read_text()
    said = capsys.readouterr().out
    assert "ok (yours)" in said
    assert "warning: constraints/top_pins.xdc: leds[1] is not in the pins file" in said
    assert "warning: constraints/top_pins.xdc: leds[7] is no longer a port" in said


def test_the_system_sheet_says_what_each_port_is_wired_to():
    system = {
        "name": "TopSystem",
        "parts": [{"name": "FPGA", "type": "Top"}, {"name": "OSC", "type": "Osc"}],
        "connections": [{"ends": ["OSC.clk", "FPGA.clk"]}],
    }
    assert pins_file.system_wiring([system], "Top") == {"clk": "OSC.clk"}
    assert pins_file.system_wiring([system, system], "Top") == {}


def test_synth_builds_for_the_fpga_s_part_number(design, capsys):
    """The [Datasheet] tab's part number (the user, 2026-12-20); without one,
    the project's fpga_part and a warning."""
    scaffolded(design)
    assert "Top: no part number yet" in capsys.readouterr().out
    set_part_number(design, "Top")
    scaffolded(design)
    top_core = design.parent / "ws" / "fpga" / "top" / "gen" / "top.core"
    core = yaml.safe_load(top_core.read_text().split("\n", 1)[1])
    vivado = core["targets"]["synth"]["tools"]["vivado"]
    assert vivado["part"] == "xc7a35ticsg324-1L"
    assert "part number" not in capsys.readouterr().out

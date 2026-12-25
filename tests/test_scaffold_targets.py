"""The targets of the top's core, written by `ha scaffold` (flow/scaffold.py):
`sim` (GHDL, Edalize's flow API), `questa` and `synth` (Vivado)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from hdl_architect.core.new_design import create_design
from hdl_architect.flow import scaffold
from settings_file import set_part_number, set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


@pytest.fixture
def targets(tmp_path) -> dict:
    """The targets of a new design's top core, once scaffolded."""
    design = tmp_path / "design"
    create_design(design, "Top")
    set_part_number(design, "Top")
    set_scaffold(
        design / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "drone"',
    )
    assert scaffold.main(["--config", str(design / "ha.toml")]) == 0
    top_core = tmp_path / "ws" / "fpga" / "top" / "gen" / "top.core"
    return yaml.safe_load(top_core.read_text().split("\n", 1)[1])["targets"]


def test_the_top_core_simulates_with_ghdl(targets):
    assert targets["sim"]["flow"] == "sim"
    assert targets["sim"]["flow_options"] == {"tool": "ghdl"}


def test_the_top_core_has_a_questa_target(targets):
    """The user, 2026-12-06: Questa, the simulator used at work. Edalize's flow
    API has no Questa tool, so this target uses its tool API. Its resolution
    is a picosecond, so a Verilog part's `timescale 1ns/1ps loads."""
    assert targets["questa"] == {
        "default_tool": "modelsim",
        "filesets": ["rtl"],
        "toplevel": "top",
        "tools": {"modelsim": {"vsim_options": ["-t", "ps"]}},
    }

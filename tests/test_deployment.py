"""The deployment diagram (drawing/deployment.py): every part usage and
where it is, each a rectangle coloured by its kind, each container a
frame."""

from __future__ import annotations

import re

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.drawing import deployment
from hdl_architect.drawing.deployment import deployment_svg
from hdl_architect.drawing.sheet import KIND_COLORS

TOP = "HubFpga"


@pytest.fixture
def design(tmp_path):
    """HubFpga with two Rtl leaves, a register file, and SENSE (a
    Subsystem) holding a leaf and CORE (a ComponentSubsystem) with a leaf."""
    create_design(tmp_path, TOP, "XCZU1CG")
    defs = (
        ("Tap", "Rtl"),
        ("Regs", "RegisterFile"),
        ("Sense", "Subsystem"),
        ("Core", "ComponentSubsystem"),
    )
    for name, kind in defs:
        run(tmp_path, "add-part-def", name, "--kind", kind, "--top", TOP)
    usages = (
        (f"{TOP}.TAP_A", "Tap"),
        (f"{TOP}.REGS", "Regs"),
        (f"{TOP}.TAP_B", "Tap"),
        (f"{TOP}.SENSE", "Sense"),
        ("Sense.SENSE_TAP", "Tap"),
        ("Sense.CORE", "Core"),
        ("Core.CORE_TAP", "Tap"),
    )
    for usage, definition in usages:
        run(tmp_path, "add-part-usage", usage, "--def", definition)
    return tmp_path


def run(design, *arguments: str) -> None:
    assert ha([*arguments, "--path", str(design / "sysml")]) == 0


def svg_of(design) -> str:
    return deployment_svg(_JsonModel([str(design / "sysml")]), TOP)


def texts(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def test_every_part_usage_is_drawn_once_in_its_frame(design):
    names = texts(svg_of(design))
    assert names == [
        TOP,
        "REGS",
        "TAP_A",
        "TAP_B",
        "SENSE",
        "SENSE_TAP",
        "CORE (component)",
        "CORE_TAP",
    ]


def test_leaves_come_by_kind_register_files_before_the_rest(design):
    names = texts(svg_of(design))
    assert names.index("REGS") < names.index("TAP_A") < names.index("TAP_B")


def test_each_rectangle_has_its_kind_s_colour(design):
    svg = svg_of(design)
    register_file = KIND_COLORS["RegisterFile"]
    assert svg.count(f'fill="{register_file}"') == 1


def test_a_component_subsystem_s_frame_is_dashed(design):
    svg = svg_of(design)
    assert svg.count("stroke-dasharray") == 1


def test_the_same_model_draws_the_same_picture(design):
    assert svg_of(design) == svg_of(design)


def test_the_top_s_subsystems_start_a_new_row_past_the_row_width(design, monkeypatch):
    run(design, "add-part-usage", f"{TOP}.SENSE_2", "--def", "Sense")
    wide = svg_of(design)
    monkeypatch.setattr(deployment, "ROW_WIDTH", 300)
    narrow = svg_of(design)
    width = lambda svg: float(re.search(r'width="([\d.]+)"', svg).group(1))  # noqa
    assert width(narrow) < width(wide)

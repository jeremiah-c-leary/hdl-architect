"""Section 4's Clock tree and Reset tree tables (sdd/clock_tables.py, on
core/clock_nets.py): one row per clock or reset that starts in the design,
with its settings; a reset's clock found through subsystems."""

from __future__ import annotations

import json
import re

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.clock_nets import ClockNets, Place
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.drawing.clock_tree import clock_tree_svg
from hdl_architect.sdd.clock_tables import active_level, clock_tables, duty_cycle
from rule_findings import findings

TOP = "HubFpga"


@pytest.fixture
def design(tmp_path):
    """ref_clk and rst_n pins into PLL (an Rtl making clk_out, derived from
    its clk, and rst_out, synchronous to clk_out), which feeds TAP_A on the
    top and SENSE_TAP inside SENSE (a Subsystem)."""
    create_design(tmp_path, TOP, "XCZU1CG")
    for name, kind in (("Pll", "Rtl"), ("Tap", "Rtl"), ("Sense", "Subsystem")):
        run(tmp_path, "add-part-def", name, "--kind", kind, "--top", TOP)
    usages = (
        (f"{TOP}.PLL", "Pll"),
        (f"{TOP}.TAP_A", "Tap"),
        (f"{TOP}.SENSE", "Sense"),
        ("Sense.SENSE_TAP", "Tap"),
    )
    for usage, definition in usages:
        run(tmp_path, "add-part-usage", usage, "--def", definition)
    for owner, port, port_def in (
        (TOP, "ref_clk", "ClockIn"),
        (TOP, "rst_n", "ResetIn"),
        ("Pll", "clk_out", "ClockOut"),
        ("Pll", "rst_out", "ResetOut"),
    ):
        op(tmp_path, "add_port", {"def": owner, "name": port, "type": port_def})
    op(tmp_path, "set_clock_arc", {"def": "Pll", "port": "clk_out", "source": "clk"})
    op(tmp_path, "pair_clock", {"def": "Pll", "port": "rst_out", "clock": "clk_out"})
    wires = (
        (TOP, "ref_clk", "PLL.clk"),
        (TOP, "rst_n", "PLL.rst"),
        (TOP, "PLL.clk_out", "TAP_A.clk"),
        (TOP, "PLL.clk_out", "SENSE.clk"),
        (TOP, "PLL.rst_out", "TAP_A.rst"),
        (TOP, "PLL.rst_out", "SENSE.rst"),
        ("Sense", "clk", "SENSE_TAP.clk"),
        ("Sense", "rst", "SENSE_TAP.rst"),
    )
    for sheet, source, sink in wires:
        op(tmp_path, "assign_net", {"sheet": sheet, "end": sink, "source": source})
    for source, hertz in (("ref_clk", "50000000"), ("PLL.clk_out", "100000000")):
        op(tmp_path, "set_frequency", {"sheet": TOP, "source": source, "hz": hertz})
    return tmp_path


def run(design, *arguments: str) -> None:
    """A command, guessing as HA 2 does (blocks born with clk and rst)."""
    sysml = str(design / "sysml")
    assert ha([*arguments, "--path", sysml, "--automatic"]) == 0


def op(design, name: str, values: dict) -> None:
    pairs = [f"{key}={value}" for key, value in values.items()]
    run(design, "op", name, *pairs)


def tables(design) -> tuple[str, list[str]]:
    out = design / "gen" / "doc" / "sdd"
    out.mkdir(parents=True, exist_ok=True)
    return clock_tables(model_of(design), TOP, out)


def model_of(design) -> _JsonModel:
    return _JsonModel([str(design / "sysml")])


def tree(design, category: str = "clock") -> str:
    return clock_tree_svg(model_of(design), TOP, category)


def texts(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def rows_under(markdown: str, heading: str) -> list[str]:
    part = markdown.split(f"## {heading}\n\n")[1].split("\n\n## ")[0]
    return [line for line in part.splitlines() if line.startswith("| ")][2:]


def test_each_clock_and_its_settings(design):
    markdown, _ = tables(design)
    assert rows_under(markdown, "Clock tree") == [
        "| ref\\_clk | 50 MHz | not set |",
        "| PLL.clk\\_out | 100 MHz | not set |",
    ]


def set_style(design, owner: str, synchronous: bool) -> None:
    settings = json.dumps({"synchronous": synchronous})
    op(
        design,
        "set_port_properties",
        {"def": owner, "port": "rst", "settings": settings},
    )


def test_each_reset_its_settings_and_its_clock(design):
    """A reset's style is its leaves': PLL's rst takes the pin's, the Taps'
    rst PLL's (the user, 2026-12-20)."""
    markdown, _ = tables(design)
    assert rows_under(markdown, "Reset tree") == [
        "| rst\\_n | high | not set |  |",
        "| PLL.rst\\_out | high | not set | PLL.clk\\_out |",
    ]
    set_style(design, "Pll", False)
    set_style(design, "Tap", True)
    markdown, _ = tables(design)
    assert rows_under(markdown, "Reset tree") == [
        "| rst\\_n | high | asynchronous |  |",
        "| PLL.rst\\_out | high | synchronous | PLL.clk\\_out |",
    ]


def test_leaves_that_differ_make_a_reset_mixed(design):
    run(design, "add-part-def", "Other", "--kind", "Rtl", "--top", TOP)
    run(design, "add-part-usage", f"{TOP}.OTHER", "--def", "Other")
    op(design, "assign_net", {"sheet": TOP, "end": "OTHER.rst", "source": "rst_n"})
    set_style(design, "Pll", False)
    set_style(design, "Other", True)
    markdown, _ = tables(design)
    assert rows_under(markdown, "Reset tree")[0] == "| rst\\_n | high | mixed |  |"


def test_a_reset_s_clock_is_found_through_a_subsystem(design):
    """SENSE_TAP's reset input is synchronous to its clk, which comes into
    SENSE from PLL.clk_out: the clock found from inside, through the edge."""
    nets = ClockNets(_JsonModel([str(design / "sysml")]), TOP)
    inside = Place(((TOP, "SENSE"),), "Sense", "SENSE_TAP.clk")
    assert nets.driver(inside).path() == "PLL.clk_out"


def test_an_input_nothing_drives_has_no_clock(design):
    op(design, "assign_net", {"sheet": "Sense", "end": "SENSE_TAP.clk"})
    nets = ClockNets(_JsonModel([str(design / "sysml")]), TOP)
    inside = Place(((TOP, "SENSE"),), "Sense", "SENSE_TAP.clk")
    assert nets.driver(inside) is None


def test_a_reset_with_no_reset_style_is_the_rule_reset_002_s(design):
    _, problems = tables(design)
    assert problems == []
    # asked of each leaf's reset input, not of the pin (the user, 2026-12-20)
    assert findings([design / "sysml"], TOP, "reset_002") == [
        "Pll.rst: no reset style yet",
        "Tap.rst: no reset style yet",
    ]


def test_a_design_with_no_clocks_says_so(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    markdown, problems = tables(tmp_path)
    assert "No clocks in the model yet." in markdown
    assert "No resets in the model yet." in markdown
    assert problems == []


@pytest.mark.parametrize(
    "value, printed",
    [(0.5, "50 %"), (50.0, "50 %"), (0.333, "33.3 %"), (None, "not set")],
)
def test_a_duty_cycle_is_printed_one_way(value, printed):
    assert duty_cycle(value) == printed


@pytest.mark.parametrize(
    "value, printed",
    [
        ("low", "low"),
        ("High", "high"),
        ({"expr": "ActiveLevel::low"}, "low"),
        (None, "high"),
    ],
)
def test_an_active_level_is_printed_one_way(value, printed):
    assert active_level(value) == printed


# ------------------------------------------------------------------ the trees


def test_the_tables_come_under_their_tree_pictures(design):
    markdown, _ = tables(design)
    out = design / "gen" / "doc" / "sdd"
    for category in ("clock", "reset"):
        name = f"sdd_{category}_tree.svg"
        assert f"![{category.capitalize()} tree of HubFpga.]({name})" in markdown
        assert (out / name).read_text() == tree(design, category)


def test_no_clocks_no_picture(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    markdown, _ = tables(tmp_path)
    assert "sdd_clock_tree.svg" not in markdown
    assert not (tmp_path / "gen" / "doc" / "sdd" / "sdd_clock_tree.svg").exists()


def test_the_tree_goes_pin_then_generator_then_what_takes_its_clock(design):
    assert texts(tree(design)) == [
        "ref_clk",
        "FPGA pin · 50 MHz",
        "PLL",
        "clk_out",
        "2 part usages",
        "TAP_A",
        "▾ SENSE",
        "SENSE_TAP",
    ]


def test_the_reset_tree_is_drawn_the_same_way(design):
    assert texts(tree(design, "reset")) == [
        "rst_n",
        "FPGA pin",
        "PLL",
        "rst_out",
        "2 part usages",
        "TAP_A",
        "▾ SENSE",
        "SENSE_TAP",
    ]


def test_a_part_on_two_clocks_is_its_own_group_with_a_line_from_each(design):
    """CDC takes PLL.clk_out and a second pin, slow_clk."""
    run(design, "add-part-def", "Cdc", "--kind", "Rtl", "--top", TOP)
    run(design, "add-part-usage", f"{TOP}.CDC", "--def", "Cdc")
    op(design, "add_port", {"def": TOP, "name": "slow_clk", "type": "ClockIn"})
    op(design, "add_port", {"def": "Cdc", "name": "clk_b", "type": "ClockIn"})
    for sink, source in (("CDC.clk", "PLL.clk_out"), ("CDC.clk_b", "slow_clk")):
        op(design, "assign_net", {"sheet": TOP, "end": sink, "source": source})
    svg = tree(design)
    names = texts(svg)
    assert "2 part usages" in names and "CDC" in names  # not in the stack
    lines = svg.count("<polyline")
    assert lines == 4  # into PLL, into the stack, and two into CDC


def test_a_generator_taking_its_own_clock_is_listed_in_that_clock_s_group(design):
    op(design, "add_port", {"def": "Pll", "name": "clk_fb", "type": "ClockIn"})
    op(
        design,
        "assign_net",
        {"sheet": TOP, "end": "PLL.clk_fb", "source": "PLL.clk_out"},
    )
    names = texts(tree(design))
    assert names[names.index("3 part usages") + 1] == "PLL (clk_fb)"


def test_the_same_model_draws_the_same_tree(design):
    assert tree(design) == tree(design)


def test_a_pin_s_reset_style_asks_for_no_sampling_clock(design):
    """The user, 2026-12-20: the FPGA's rst, synchronous by mistake, could
    pass Define Clocks or Define Resets but not both. Only a leaf's reset
    input is asked for a sampling clock."""
    settings = json.dumps({"synchronous": True})
    op(
        design,
        "set_port_properties",
        {"def": TOP, "port": "rst_n", "settings": settings},
    )
    assert findings([design / "sysml"], TOP, "clock_003") == []
    set_style(design, "Pll", True)
    op(design, "pair_clock", {"def": "Pll", "port": "rst", "clock": "null"})
    set_style(design, "Pll", True)
    assert findings([design / "sysml"], TOP, "clock_003") == [
        "Pll.rst: Reset style is synchronous but Synchronous to is (asynchronous): "
        "choose its clock, or make its Reset style asynchronous"
    ]

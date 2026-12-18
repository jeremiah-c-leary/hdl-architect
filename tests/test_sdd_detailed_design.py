"""Section 5, CSCI detailed design (sdd/detailed_design.py; the user,
2026-12-17): one 5.x per software unit, a leaf part def, in a flat list by
name; each with its description (its part usages are left out: 4.1 has
them)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.detailed_design import detailed_design_markdown

TOP = "SensorHubFpga"
FILE = "sensor_hub_fpga.json"

DEFS = [
    {
        "name": "Uart",
        "specializes": ["Rtl"],
        "doc": "Sends and receives bytes.",
        "ports": [
            {
                "name": "csr",
                "type": "Axi4LiteSubordinate",
                "metadata": [{"type": "SynchronousTo", "values": {"clock": "clk"}}],
            },
            {"name": "spare"},
            {"name": "clk", "type": "ClockIn"},
            {
                "name": "rst",
                "type": "ResetIn",
                "redefines": {"active": "Low", "clock_port": "clk"},
            },
        ],
    },
    {"name": "sync", "specializes": ["VendorIp"]},
    {
        "name": "Comm",
        "specializes": ["Subsystem"],
        "doc": "The links to the outside.",
        "parts": [
            {"name": "UART", "type": "Uart", "doc": "The telemetry link."},
            {"name": "RX_SYNC", "type": "sync"},
        ],
    },
]
TOP_PARTS = [
    {"name": "COMM", "type": "Comm"},
    {"name": "PPS_SYNC", "type": "sync", "doc": "Brings PPS into clk."},
]


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    sysml = tmp_path / "sysml"
    path = sysml / FILE
    model = json.loads(path.read_text())
    package = model["package"]
    package["partDefs"] += DEFS
    package.setdefault("imports", []).append({"name": "PartMetadata::*"})
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top["parts"] = TOP_PARTS
    path.write_text(json.dumps(model, indent=2))
    return sysml


def section(sysml: Path) -> str:
    text, problems = generated(sysml)
    assert problems == [NO_PORT_DEF, no_folder("sync"), no_folder("Uart")]
    return text


NO_TEXT = "\n\n\\[no design text yet\\]"  # the end of each 5.x here


def no_folder(unit: str) -> str:
    """No workspace in these tests: no unit has a folder (its design text is
    tests/test_sdd_designer_text.py's)."""
    return (
        f"5: {unit} has no folder yet, so no design text (ha scaffold makes the "
        "folder, and the file in it)"
    )


def generated(sysml: Path) -> tuple[str, list[str]]:
    out = sysml.parent / "out"
    out.mkdir(exist_ok=True)
    return detailed_design_markdown(_JsonModel([sysml]), TOP, out)


NO_PORT_DEF = (
    "5: Uart.spare has no port def yet, so its direction is not known "
    "(pick one in its part def window's [Port usages] tab)"
)


def headings(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("## ")]


def unit(text: str, heading: str) -> str:
    return text.split(f"{heading}\n\n")[1].split("\n## ")[0].strip()


def test_one_5_x_per_leaf_part_def_by_name_not_the_containers(design):
    assert headings(section(design)) == ["## 5.1 sync", "## 5.2 Uart"]


def test_a_unit_has_its_description_its_symbol_and_no_part_usages(design):
    """The user, 2026-12-17: leave the part usages out (4.1 has them)."""
    text = section(design)
    assert unit(text, "## 5.2 Uart").split("\n\n")[:3] == [
        "Sends and receives bytes.",
        "![Symbol of Uart.](sdd_symbol_Uart.svg)",
        "### Interfaces",
    ]
    assert "UART" not in text and "PPS" not in text


def test_a_unit_with_no_description_says_so(design):
    first = unit(section(design), "## 5.1 sync").split("\n\n")[0]
    assert first == "\\[no description yet\\]"


def test_each_unit_s_symbol_is_written_and_old_ones_go(design):
    out = design.parent / "out"
    out.mkdir()
    (out / "sdd_symbol_Gone.svg").write_text("<svg/>")
    section(design)
    assert sorted(path.name for path in out.glob("sdd_symbol_*.svg")) == [
        "sdd_symbol_Uart.svg",
        "sdd_symbol_sync.svg",
    ]


def test_a_design_with_no_leaves_says_so(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    text, problems = generated(tmp_path / "sysml")
    assert (text, problems) == ("SensorHubFpga has no leaf part defs yet.", [])


def test_the_interfaces_table_clocks_and_resets_first_then_port_order(design):
    """The user, 2026-12-17: Interface, Type, Direction, Settings, Clock; the
    port def says what it is (no Protocol column)."""
    part = unit(section(design), "## 5.2 Uart").split("### Interfaces\n\n")[1]
    part = part.removesuffix(NO_TEXT)
    assert part.split("\n") == [
        "| Interface | Type | Direction | Settings | Clock |",
        "|-----------|------|-----------|----------|-------|",
        "| clk | ClockIn | Input |  | -- |",
        "| rst | ResetIn | Input | active low | clk |",
        "| csr | Axi4LiteSubordinate | BiDir |  | clk |",
        "| spare |  | ? |  | not set yet |",
        "",
        ": Interfaces of Uart.",
    ]


def test_a_unit_with_no_ports_says_so(design):
    assert unit(section(design), "## 5.1 sync").endswith(
        "### Interfaces\n\nsync has no ports yet." + NO_TEXT
    )

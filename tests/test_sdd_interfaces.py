"""Section 4.3, Interface design (sdd/interfaces.py): the FPGA's external
interfaces, one per FPGA port, as agreed with the user 2026-12-15 (the
table by HW device, then one section per port: type, direction, clock,
settings, description)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.interfaces import interfaces_markdown
from hdl_architect.sdd.word import grouped_lines, TABLE

TOP = "SensorHubFpga"
FILE = "sensor_hub_fpga.json"

PORTS = [
    {"name": "ESC_10", "type": "BitOut", "doc": "Speed of motor ten."},
    {"name": "ESC_2", "type": "BitOut"},
    {"name": "ADC_SPI", "type": "Spi4WireController"},
    {
        "name": "ADC_DRDY",
        "type": "BitIn",
        "redefines": {"active": {"expr": "ActiveLevel::low"}},
        "metadata": [{"type": "Asynchronous"}],
    },
    {
        "name": "ref_clk",
        "type": "ClockIn",
        "redefines": {"frequency_hz": 50000000.0, "duty_cycle": 0.5},
    },
    {"name": "SPARE", "type": "BitOut"},
    {"name": "DDR", "metadata": [{"type": "ExcludeFromHdl"}]},
]
DEVICES = [
    ("ESC10", "Esc", "BitIn", "ESC_10"),
    ("ESC2", "Esc", "BitIn", "ESC_2"),
    ("ADC", "Adc", "Spi4WireTarget", "ADC_SPI"),
    ("ADC", "Adc", "BitOut", "ADC_DRDY"),
    ("CLK", "ClockChip", "ClockOut", "ref_clk"),
]


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    return tmp_path / "sysml"


def with_system(sysml: Path, system: bool = True) -> None:
    """The FPGA with PORTS; with `system`, a system sheet wiring each of
    DEVICES to its FPGA port (SPARE and DDR wired to nothing)."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    package = model["package"]
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top["ports"] = PORTS
    package["imports"].append({"name": "PartMetadata::*"})  # @Asynchronous
    if system:
        package["partDefs"] += hardware_defs() + [system_def()]
    path.write_text(json.dumps(model, indent=2))


def hardware_defs() -> list[dict]:
    ports: dict[str, list] = {}
    for _, definition, port_type, fpga_port in DEVICES:
        ports.setdefault(definition, []).append({"name": fpga_port, "type": port_type})
    return [
        {"name": name, "specializes": ["HwPart"], "ports": own}
        for name, own in ports.items()
    ]


def system_def() -> dict:
    devices = {usage: definition for usage, definition, _, _ in DEVICES}
    parts = [{"name": "FPGA", "type": TOP}]
    parts += [{"name": usage, "type": d} for usage, d in devices.items()]
    wires = [
        {"ends": [f"{usage}.{port}", f"FPGA.{port}"]} for usage, _, _, port in DEVICES
    ]
    return {
        "name": "SensorHub",
        "specializes": ["SystemPart"],
        "parts": parts,
        "connections": wires,
    }


def section(sysml: Path) -> tuple[str, list[str]]:
    return interfaces_markdown(_JsonModel([sysml]), TOP)


def table_rows(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("| ")][1:]


def interface(text: str, port: str) -> str:
    escaped = port.replace("_", "\\_")
    return text.split(f"Interface: {escaped}\n\n")[1].split("###")[0].strip()


def test_the_table_groups_ports_by_device_in_alphabetical_order(design):
    with_system(design)
    text, _ = section(design)
    assert "![Interfaces of SensorHubFpga with the hardware.](sdd_context.svg)" in text
    assert table_rows(text) == [
        "| ADC | ADC\\_SPI | SPI | ? |",
        "|  | ADC\\_DRDY | Discrete | ? |",
        "| CLK | ref\\_clk | Clock | ? |",
        "| ESC2 | ESC\\_2 | Discrete | ? |",  # numbers in order: 2 before 10
        "| ESC10 | ESC\\_10 | Discrete | ? |",
        "| (not on the system sheet) | SPARE | Discrete | ? |",
    ]
    assert '{custom-style="GroupedTable"}' in text


def test_a_port_with_nothing_on_the_system_sheet_is_warned_about(design):
    with_system(design)
    _, problems = section(design)
    assert problems == [
        "4.3: SensorHubFpga.SPARE is not connected to anything on the system "
        "sheet (SensorHub)"
    ]


def test_each_interface_has_its_section_in_the_table_s_order(design):
    with_system(design)
    text, _ = section(design)
    headings = [line for line in text.splitlines() if line.startswith("### ")]
    assert headings == [
        "### 4.3.1 Interface identification and diagrams",
        "### 4.3.2 Interface: ADC\\_SPI",
        "### 4.3.3 Interface: ADC\\_DRDY",
        "### 4.3.4 Interface: ref\\_clk",
        "### 4.3.5 Interface: ESC\\_2",
        "### 4.3.6 Interface: ESC\\_10",
        "### 4.3.7 Interface: SPARE",
    ]


def test_an_interface_says_its_type_direction_clock_and_settings(design):
    with_system(design)
    text, _ = section(design)
    assert interface(text, "ADC_SPI") == (
        "Type: SPI\\\nDirection: BiDir\\\nClock: not set yet"
    )  # write and read go out, readData comes in
    assert interface(text, "ADC_DRDY") == (
        "Type: Discrete\\\nDirection: Input\\\nClock: asynchronous\\\n"
        "Settings: active low"
    )  # BitIn mirrors BitOut: its items come in
    assert interface(text, "ref_clk") == (
        "Type: Clock\\\nDirection: Input\\\n"
        "Settings: frequency 50 MHz, duty cycle 50 %"
    )
    assert interface(text, "ESC_10").endswith("\n\nSpeed of motor ten.")


def test_without_a_system_sheet_every_port_is_listed_with_one_warning(design):
    with_system(design, system=False)
    text, problems = section(design)
    assert "There is no system sheet yet" in text
    assert "sdd_context.svg" not in text
    assert len(table_rows(text)) == 6
    assert problems == [
        "4.3: SensorHubFpga has no system sheet yet (a SystemPart holding it, "
        "drawn in HA 2): the hardware at the other end of each interface is "
        "not known"
    ]


def test_a_port_def_without_items_has_no_direction_and_one_warning(design):
    with_system(design)
    path = design / FILE
    model = json.loads(path.read_text())
    model["package"]["portDefs"] = [
        {
            "name": "Pwm",
            "doc": "A pulse train.",
            "attributes": [{"name": "val", "direction": "out", "type": "Logic"}],
        },
        {"name": "PwmIn", "doc": "Its other end.", "conjugateOf": "Pwm"},
    ]
    top = next(d for d in model["package"]["partDefs"] if d["name"] == TOP)
    top["ports"] = [{"name": "PWM_1", "type": "Pwm"}, {"name": "PWM_2", "type": "Pwm"}]
    path.write_text(json.dumps(model, indent=2))
    text, problems = section(design)
    assert "Type: Pwm\\\nDirection: ?" in interface(text, "PWM_1")
    no_items = [problem for problem in problems if "no items" in problem]
    assert no_items == [
        "4.3: port def Pwm has no items yet, so the direction of its "
        "interfaces is not known (its items: what it carries)"
    ]


def cell(text: str = "") -> str:
    run = f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>' if text else ""
    return f"<w:tc><w:tcPr /><w:p>{run}</w:p></w:tc>"


def row(first: str) -> str:
    return f"<w:tr>{cell(first)}{cell('x')}</w:tr>"


def test_word_draws_a_line_above_each_new_device_but_the_first():
    table = (
        '<w:tbl><w:tblPr><w:tblStyle w:val="GroupedTable" /></w:tblPr>'
        + row("HW device")
        + row("ADC")
        + row("")
        + row("ESC2")
        + "</w:tbl>"
    )
    fixed = grouped_lines(TABLE.search(table))
    rows = fixed.split("<w:tr>")[1:]
    assert ["<w:tcBorders>" in each for each in rows] == [False, False, False, True]
    assert rows[3].count("<w:tcBorders>") == 2  # every cell of the row


def test_an_fpga_without_ports_says_so_instead_of_an_empty_table(design):
    text, _ = section(design)
    assert "SensorHubFpga has no ports with an interface yet." in text
    assert "| HW device |" not in text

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
from hdl_architect.core.interface_standard_ops import is_standard, suggested_name
from hdl_architect.sdd.industry_documents import industry_table
from hdl_architect.sdd.interfaces import interfaces_markdown, setting
from hdl_architect.sdd.word import grouped_lines, TABLE
from rule_findings import findings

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
    package["partDefs"] = [d for d in package["partDefs"] if d["name"] != NEW_SYSTEM]
    if system:
        package["partDefs"] += hardware_defs() + [system_def()]
    path.write_text(json.dumps(model, indent=2))


NEW_SYSTEM = TOP + "System"  # the system `ha new` makes, replaced here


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


def not_about_standards(problems: list[str]) -> list[str]:
    return [problem for problem in problems if "interface standard" not in problem]


def with_standard(sysml: Path, definition: str, port: str, values: dict) -> None:
    """Part def `definition`'s port `port` picks a standard with these
    values (`fixed` stays on the port), defined once in the design's
    package: the one already there with the same values, or a new one
    named by suggested_name."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    pkg = model["package"]
    fields = {key: value for key, value in values.items() if key != "fixed"}
    name = standard_named(pkg, fields)
    owner = next(d for d in pkg["partDefs"] if d["name"] == definition)
    found = next(each for each in owner["ports"] if each["name"] == port)
    applied = {"type": name}
    if "fixed" in values:
        applied["values"] = {"fixed": values["fixed"]}
    found.setdefault("metadata", []).append(applied)
    model["schemaVersion"] = "0.18"
    path.write_text(json.dumps(model, indent=2))


def standard_named(pkg: dict, fields: dict) -> str:
    defs = pkg.setdefault("metadataDefs", [])
    for each in defs:
        if each["redefines"] == fields:
            return each["name"]
    name = suggested_name(fields)
    while any(each["name"] == name for each in defs):
        name += "_2"
    defs.append(
        {"name": name, "specializes": ["ProtocolStandard"], "redefines": fields}
    )
    return name


def with_old_standard(sysml: Path, definition: str, port: str, values: dict):
    """A port as written before 2026-12-17: the standard's fields on it."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    owner = next(d for d in model["package"]["partDefs"] if d["name"] == definition)
    found = next(each for each in owner["ports"] if each["name"] == port)
    applied = {"type": "ProtocolStandard", "values": values}
    found.setdefault("metadata", []).append(applied)
    path.write_text(json.dumps(model, indent=2))


SPI = {
    "standardName": "SPI mode 0",
    "documentNumber": "AN-SPI-1",
    "title": "SPI Block Guide",
    "revision": "4",
    "date": "2003-01-01",
    "source": "NXP",
    "fixed": True,
}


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
    assert not_about_standards(problems) == [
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
    assert not_about_standards(problems) == [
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
    assert not [problem for problem in problems if "no items" in problem]
    assert findings([design], TOP, "port_002") == ["Pwm: carries no items yet"]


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


def test_the_hardware_port_s_standard_gives_type_and_fixed(design):
    with_system(design)
    with_standard(design, "Adc", "ADC_SPI", SPI)
    with_standard(design, "Esc", "ESC_10", {"standardName": "DShot600", "fixed": False})
    text, problems = section(design)
    rows = table_rows(text)
    assert rows[0] == "| ADC | ADC\\_SPI | SPI mode 0 | Yes |"
    assert rows[4] == "| ESC10 | ESC\\_10 | DShot600 | No |"
    assert interface(text, "ADC_SPI").startswith("Type: SPI mode 0\\\n")
    assert not [problem for problem in problems if "Adc.ADC_SPI" in problem]


def test_without_one_on_the_hardware_port_the_fpga_port_s_is_read(design):
    with_system(design)
    with_standard(design, TOP, "SPARE", {"standardName": "GPIO 3.3 V"})
    text, problems = section(design)
    assert (
        table_rows(text)[-1] == "| (not on the system sheet) | SPARE | GPIO 3.3 V | ? |"
    )
    assert "SensorHubFpga.SPARE: no Fixed yet" in findings(
        [design], TOP, "standard_001"
    )


def test_one_finding_per_hardware_port_without_a_standard(design):
    with_system(design)
    _, problems = section(design)
    assert not [problem for problem in problems if "Esc.ESC_10" in problem]
    esc = [text for text in findings([design], TOP, "standard_001") if "ESC_10" in text]
    assert esc == ["Esc.ESC_10: no protocol standard and no Fixed yet"]


def test_two_different_standards_at_the_two_ends_are_warned_about(design):
    with_system(design)
    with_standard(design, "Adc", "ADC_SPI", SPI)
    with_standard(design, TOP, "ADC_SPI", {"standardName": "SPI mode 3"})
    text, problems = section(design)
    assert table_rows(text)[0].startswith("| ADC | ADC\\_SPI | SPI mode 0 |")
    assert (
        "4.3: SensorHubFpga.ADC_SPI and ADC.ADC_SPI name different interface "
        "standards (4.3 shows the hardware part's)"
    ) in problems


def test_2_2_lists_each_standard_s_document_once(design):
    with_system(design)
    with_standard(design, "Adc", "ADC_SPI", SPI)
    with_standard(design, "Adc", "ADC_DRDY", dict(SPI, date=""))
    with_standard(design, "Esc", "ESC_10", {"standardName": "DShot600"})
    text, problems = industry_table(_JsonModel([design]), TOP)
    assert text.splitlines()[2:4] == [
        "| AN-SPI-1 | SPI Block Guide | 4 | 2003-01-01 | NXP |",
        "| AN-SPI-1 | SPI Block Guide | 4 | TBD | NXP |",
    ]  # DShot600 names no document: no row
    assert problems == []
    assert findings([design], TOP, "standard_002") == [
        "AN_SPI_1_2: no date yet",
        "DShot600: no document number, no title, no revision, no date yet",
    ]  # a standard needs its document (the user, 2026-12-19)


def test_2_2_has_no_table_when_no_standard_names_a_document(design):
    with_system(design)
    assert industry_table(_JsonModel([design]), TOP) == ("", [])


def test_an_old_port_is_read_and_warned_to_be_migrated(design):
    with_system(design)
    with_old_standard(design, "Adc", "ADC_SPI", SPI)
    text, problems = section(design)
    assert table_rows(text)[0] == "| ADC | ADC\\_SPI | SPI mode 0 | Yes |"
    assert (
        "4.3: Adc.ADC_SPI carries its standard's fields itself (from before "
        "standards were defined once): run `ha op migrate_interface_standards "
        "top=SensorHubFpga`"
    ) in problems


def test_an_address_setting_is_shown_in_hex():
    assert setting("base", 0xA00000000) == "base 0xA00000000"


def picks(sysml: Path, definition: str, port: str, applied: dict) -> None:
    """Port `port` of `definition` carries `applied` as it is."""
    path = sysml / FILE
    model = json.loads(path.read_text())
    owner = next(d for d in model["package"]["partDefs"] if d["name"] == definition)
    found = next(each for each in owner["ports"] if each["name"] == port)
    found.setdefault("metadata", []).append(applied)
    model["schemaVersion"] = "0.18"
    path.write_text(json.dumps(model, indent=2))


def test_unknown_passes_standard_001_and_needs_no_document(design):
    """The user, 2026-12-28: picking Unknown is picking something; an empty
    pick fails. Unknown has no document to complete."""
    with_system(design)
    picks(
        design, "Esc", "ESC_10", {"type": "UnknownProtocol", "values": {"fixed": True}}
    )
    text, _ = section(design)
    assert "| ESC10 | ESC\\_10 | Unknown | Yes |" in table_rows(text)
    assert not [
        each for each in findings([design], TOP, "standard_001") if "ESC_10" in each
    ]
    assert findings([design], TOP, "standard_002") == []


def test_a_library_copy_on_the_old_name_is_still_read():
    """A design whose library copy predates the rename (InterfaceStandard):
    its standards still count as standards until `ha update-library`."""
    defs = {
        "InterfaceStandard": {"name": "InterfaceStandard"},
        "UM10204": {"name": "UM10204", "specializes": ["InterfaceStandard"]},
    }
    assert is_standard("UM10204", defs)

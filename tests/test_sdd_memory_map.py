"""Section 4.1's Memory map (sdd/memory_map.py; the user, 2026-12-18,
memory_maps-structure.md Decided 1): one table per root, a crossbar's
blocks indented under it, in a full-width table with its heading row
shaded; and 4.1's Clock domain crossing part holding the clock groups and
the crossings."""

from __future__ import annotations

from pathlib import Path

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.cdc_sections import cdc_sections
from hdl_architect.sdd.memory_map import INDENT, memory_map_markdown
from hdl_architect.sdd.word import MAP_TABLE_STYLE, TABLE, full_width

ROOT = Path(__file__).resolve().parents[1]
FPGA_ONE = ROOT / "examples" / "fpga_one"
FPGA_ONE_PATHS = [str(FPGA_ONE / p) for p in ("lib", "ip", "subsystems", "fpgas")]


def fpga_one() -> _JsonModel:
    return _JsonModel(FPGA_ONE_PATHS)


def test_one_table_per_root_with_the_crossbar_s_blocks_indented():
    text, problems = memory_map_markdown(fpga_one(), "FpgaOne")
    assert problems == []
    assert text.startswith("## Memory map\n\nThe memory maps of FpgaOne:")
    assert "**ps**: from ps.csr, at 0x4000_0000." in text
    rows = [line for line in text.splitlines() if line.startswith("| 0x")]
    assert rows == [
        "| 0x4000_0000 | — | crossbar |",
        f"| 0x4000_0000..0x4000_0FFF | 4 KiB | {INDENT}csr |",
        f"| 0x4000_1000..0x4000_1FFF | 4 KiB | {INDENT}serial.regs |",
    ]
    assert ': Memory map ps. {custom-style="MapTable"}' in text


def test_a_design_with_no_root_says_so(tmp_path):
    create_design(tmp_path, "BareFpga")
    text, problems = memory_map_markdown(_JsonModel([tmp_path / "sysml"]), "BareFpga")
    assert "The BareFpga has no memory map" in text
    assert problems == []


def test_clock_groups_and_crossings_sit_under_clock_domain_crossing():
    text, _ = cdc_sections(fpga_one(), "FpgaOne")
    headings = [line for line in text.splitlines() if line.startswith("#")]
    assert headings[:4] == [
        "## Clock domain crossing",
        "### Clock groups",
        "### Crossings",
        "#### tx to serial.tx\\_core.serial",
    ], "each crossing one level under Crossings"


def cell(text: str = "") -> str:
    run = f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>' if text else ""
    return f"<w:tc><w:tcPr /><w:p>{run}</w:p></w:tc>"


def test_word_spans_the_page_and_shades_the_heading_row():
    table = (
        '<w:tbl><w:tblPr><w:tblStyle w:val="MapTable" />'
        '<w:tblW w:type="auto" w:w="0" /></w:tblPr>'
        f"<w:tr>{cell('Address')}</w:tr><w:tr>{cell('0x0')}</w:tr></w:tbl>"
    )
    assert '<w:tblW w:w="5000" w:type="pct"/>' in full_width(TABLE.search(table))
    other = table.replace("MapTable", "Table")
    assert full_width(TABLE.search(other)) == other
    assert '<w:tblStylePr w:type="firstRow">' in MAP_TABLE_STYLE
    assert 'w:fill="D9D9D9"' in MAP_TABLE_STYLE

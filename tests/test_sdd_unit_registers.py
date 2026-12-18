"""A unit's Memory map in its 5.x (sdd/unit_registers.py; the user,
2026-12-18, memory_maps-structure.md Decided 2 to 4): PeakRDL-Markdown's
text for the unit's .rdl, with HA's few changes."""

from __future__ import annotations

from pathlib import Path

from hdl_architect.sdd.unit_registers import UnitRegisters

SPI_MASTER_RDL = """\
addrmap spi_master_regs {
    reg {
        name = "Control";
        desc = "Starts a transfer.";
        field { desc = "Write 1 to start."; sw = w; singlepulse; } start[0:0] = 0;
        field { name = "Divider"; sw = rw; hw = r; } divider[15:8] = 4;
    } control @ 0x0;
    reg {
        field { sw = rw; hw = rw; we; } data[7:0] = 0;
    } data @ 0x4;
};
"""


class FakeTexts:
    """DesignerTexts' one answer UnitRegisters needs: the unit's folder."""

    def __init__(self, folder: Path | None):
        self.folder = folder

    def folder_of(self, unit: dict) -> Path | None:
        return self.folder


def unit_folder(tmp_path: Path, rdl: str) -> Path:
    regs = tmp_path / "spi_master" / "regs"
    regs.mkdir(parents=True)
    (regs / "spi_master.rdl").write_text(rdl)
    return tmp_path / "spi_master"


def blocks(folder: Path | None) -> tuple[list[str], list[str]]:
    registers = UnitRegisters(FakeTexts(folder))
    found = registers.blocks({"name": "SPI_MASTER"})
    return found, registers.problems


def test_the_map_table_then_each_register_with_its_fields(tmp_path):
    found, problems = blocks(unit_folder(tmp_path, SPI_MASTER_RDL))
    assert problems == []
    heading, text = found
    assert heading == "### Memory map"
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines[:5] == [
        "|Offset|Identifier|",
        "|------|----------|",
        "|0x0|control|",
        "|0x4|data|",
        ': Memory map of SPI\\_MASTER. {custom-style="MapTable"}',
    ], "no map heading, no address bullets, no Name column"
    assert "#### Register:  Control" in lines
    assert "#### Register:  data" in lines, "the identifier when it has no name"
    assert ': Fields of Control. {custom-style="MapTable"}' in lines
    assert "**start**" in lines and "Write 1 to start." in lines
    assert not any("Absolute Address" in line or "<p>" in line for line in lines)


def test_a_unit_without_a_rdl_has_no_memory_map(tmp_path):
    assert blocks(tmp_path) == ([], [])
    assert blocks(None) == ([], [])


def test_a_rdl_that_does_not_compile_is_a_warning(tmp_path):
    found, problems = blocks(unit_folder(tmp_path, "addrmap broken {"))
    assert found == ["### Memory map", "\\[registers not shown: see the warnings\\]"]
    assert len(problems) == 1
    assert problems[0].startswith("5: SPI_MASTER's registers could not be read:")


def test_the_same_rdl_gives_the_same_text(tmp_path):
    folder = unit_folder(tmp_path, SPI_MASTER_RDL)
    assert blocks(folder) == blocks(folder)

"""Where a block's files go (the user, 2026-12-10): the model in sysml/, HA
2's drawings in ha/, the same for a design and an IP (core/files.py). A
model file outside a sysml/ folder keeps the layout of before."""

from __future__ import annotations

from pathlib import Path

from hdl_architect.core.files import block_folder, layout_file, model_file_in

BLOCK = Path("/ws/ip/spi/spi_master")


def test_a_model_file_in_sysml_belongs_to_the_folder_above():
    assert block_folder(BLOCK / "sysml" / "spi_master.json") == BLOCK


def test_its_drawing_is_in_ha():
    drawing = layout_file(BLOCK / "sysml" / "spi_master.json")
    assert drawing == BLOCK / "ha" / "spi_master.layout.json"


def test_a_library_under_sysml_is_the_designs_too():
    model_file = Path("/d/drone/sysml/library/port_defs.json")
    assert block_folder(model_file) == Path("/d/drone")
    assert layout_file(model_file) == Path("/d/drone/ha/library/port_defs.layout.json")


def test_the_layout_of_before_still_reads():
    model_file = BLOCK / "spi_master.json"
    assert block_folder(model_file) == BLOCK
    assert layout_file(model_file) == BLOCK / "spi_master.layout.json"


def test_a_new_blocks_model_file():
    assert model_file_in("ip/spi_master", "spi_master") == (
        "ip/spi_master/sysml/spi_master.json"
    )

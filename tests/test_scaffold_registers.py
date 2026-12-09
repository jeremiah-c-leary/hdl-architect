"""`ha scaffold` and registers (the user, 2026-12-07): a block has registers
when its part def has a subordinate port on a memory-mapped bus, derived,
never a flag. A new Rtl block with one gets a starter .rdl (an ID and a
scratchpad, decision 14) in its core; nothing is written in an existing one's
folder (a block the memory map reaches without one: test_scaffold_register_maps)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hdl_architect.flow import scaffold

pytest.importorskip("copier")

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
WIFI = ROOT / "examples" / "wifi_router"


@pytest.fixture
def workspace(tmp_path) -> Path:
    """The wifi router, scaffolded once into an empty workspace."""
    design = tmp_path / "wifi_router"
    shutil.copytree(WIFI, design)
    scaffold_it(design)
    return tmp_path / "ws"


def scaffold_it(design: Path) -> None:
    """Into tmp_path/ws (the example's own workspace is outside tmp_path).
    The wifi router's Control block has undriven outputs: warnings, exit 1."""
    settings = ["--config", str(design / "ha.toml")]
    places = ["--templates", str(TEMPLATES), "--ws", str(design.parent / "ws")]
    scaffold.main(settings + places)


def core_of(workspace: Path, entity: str) -> dict:
    text = (workspace / "components" / entity / f"{entity}.core").read_text()
    return yaml.safe_load(text.split("\n", 1)[1])


def test_a_block_with_a_bus_port_gets_a_starter_rdl(workspace):
    rdl = workspace / "components" / "uart" / "regs" / "uart.rdl"
    assert "addrmap uart_regs" in rdl.read_text()
    core = core_of(workspace, "uart")
    assert core["filesets"]["regs"] == {
        "files": ["regs/uart.rdl"],
        "file_type": "systemRDLSource",
    }
    assert "regs" in core["targets"]["default"]["filesets"]


def test_a_block_with_no_bus_port_gets_none(workspace):
    assert not (workspace / "components" / "rstsync" / "regs").exists()
    assert "regs" not in core_of(workspace, "rstsync")["filesets"]


def test_nothing_is_written_in_an_existing_blocks_folder(workspace, tmp_path):
    """Its folder is the designer's: no .rdl is added to it later."""
    rdl = workspace / "components" / "uart" / "regs" / "uart.rdl"
    core_file = workspace / "components" / "uart" / "uart.core"
    core = core_of(workspace, "uart")
    del core["filesets"]["regs"]
    core_file.write_text("CAPI=2:\n" + yaml.safe_dump(core, sort_keys=False))
    rdl.unlink()
    scaffold_it(tmp_path / "wifi_router")
    assert not rdl.exists()
    assert "regs" not in core_of(workspace, "uart")["filesets"]

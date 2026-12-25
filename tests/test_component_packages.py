"""Each entity has a component package in its own library (the user,
2026-12-25): gen/rtl/<entity>_comp_pkg.vhd, package <entity>_comp_pkg, beside
the entity and from the same ports. A container instantiates each part as
`component <lib>.<entity>_comp_pkg.<entity>`, so a VHDL configuration can
choose its architecture (the platform test), and the name never clashes with
the container's own: here Top has a port `uart_tx` and a part whose entity
is uart_tx. A core made before (no package listed) is reported."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import scaffold
from settings_file import set_part_number, set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


@pytest.fixture
def project(tmp_path) -> Path:
    design = tmp_path / "design"
    create_design(design, "Top")
    set_part_number(design, "Top")
    set_scaffold(
        design / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "drone"',
    )
    path = design / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    add_design(doc["package"]["partDefs"])
    write_model_file(path, doc)
    return tmp_path


def add_design(part_defs: list) -> None:
    top = part_defs[0]
    top["ports"] = [
        {"name": "clk", "type": "ClockIn"},
        {"name": "uart_tx", "type": "BitOut"},
    ]
    top["parts"] = [{"name": "tx", "type": "UartTx"}]
    top["connections"] = [
        {"ends": ["clk", "tx.clk"]},
        {"ends": ["uart_tx", "tx.txd"]},
    ]
    part_defs.append(
        {
            "name": "UartTx",
            "specializes": ["Rtl"],
            "ports": [
                {"name": "clk", "type": "ClockIn"},
                {"name": "txd", "type": "BitOut"},
            ],
        }
    )


def scaffold_it(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def leaf_folder(project: Path) -> Path:
    return project / "ws" / "components" / "uart_tx"


def read_core(path: Path) -> dict:
    return yaml.safe_load(path.read_text().split("\n", 1)[1])


def test_a_leaf_gets_its_component_package(project):
    assert scaffold_it(project) == 0
    package = leaf_folder(project) / "gen" / "rtl" / "uart_tx_comp_pkg.vhd"
    text = package.read_text()
    assert "package uart_tx_comp_pkg is" in text
    assert "  component uart_tx is" in text
    assert "txd : out   std_logic" in text
    core = read_core(leaf_folder(project) / "uart_tx.core")
    assert "gen/rtl/uart_tx_comp_pkg.vhd" in core["filesets"]["rtl"]["files"]


def test_the_container_instantiates_it_from_the_package(project):
    assert scaffold_it(project) == 0
    top = project / "ws" / "fpga" / "top" / "gen" / "rtl" / "top.vhd"
    text = top.read_text()
    assert "u_tx : component uart_tx_lib.uart_tx_comp_pkg.uart_tx" in text
    assert "component uart_tx is" not in text  # no declaration of its own


def test_a_core_without_the_package_is_reported(project, capsys):
    scaffold_it(project)
    core_file = leaf_folder(project) / "uart_tx.core"
    core_file.write_text(
        core_file.read_text().replace("gen/rtl/uart_tx_comp_pkg.vhd, ", "")
    )
    capsys.readouterr()
    assert scaffold_it(project) == 1
    out = capsys.readouterr().out
    assert "UartTx: its core does not list gen/rtl/uart_tx_comp_pkg.vhd" in out


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="needs GHDL")
def test_it_compiles_and_binds_beside_a_port_of_the_same_name(project):
    """GHDL: the leaf's files into uart_tx_lib, then the top; elaborated."""
    assert scaffold_it(project) == 0
    build = project / "build"
    build.mkdir()
    analyse(leaf_folder(project) / "uart_tx.core", build)
    analyse(project / "ws" / "fpga" / "top" / "gen" / "top.core", build)
    elaborate = ["ghdl", "-e", "--std=08", f"--workdir={build}", "-P" + str(build)]
    subprocess.run([*elaborate, "top"], check=True, cwd=build)


def analyse(core_file: Path, build: Path) -> None:
    fileset = read_core(core_file)["filesets"]["rtl"]
    library = fileset.get("logical_name", "work")
    files = [str(core_file.parent / name) for name in fileset["files"]]
    options = ["--std=08", f"--work={library}", f"--workdir={build}", "-P" + str(build)]
    subprocess.run(["ghdl", "-a", *options, *files], check=True, cwd=build)

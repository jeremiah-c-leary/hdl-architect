"""An IP in the platform register test (slice 3b; the user, 2026-12-25):
`ha scaffold-ip` writes its gen/rtl/<entity>_platform.vhd (`ha regs-ip` one
with registers), a wrapped IP's clocks and resets pass through (choice D),
and a design's configuration chooses `platform` for an IP whose core lists
it. The design and the IP are test_ip_scaffold's: `xbar : AxiXbar`."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hdl_architect.core.files import write_model_file
from hdl_architect.flow import register_vhdl
import test_ip_scaffold as base
from test_ip_scaffold import (
    CLOCK_AND_RESET,
    ENTITY,
    IP,
    ha_toml,
    ip_folder,
    scaffold_design,
    scaffold_ip,
)

project = base.project  # its fixture: design/, ip/ and ws/

RESET_LOW = {"name": "rst", "type": "ResetIn", "redefines": {"active": "low"}}


def set_ip(project: Path, kinds: list[str], ports: list[dict]) -> None:
    """The IP's part def: what it specializes, and its ports."""
    path = next((ip_folder(project) / "sysml").glob("*.json"))
    doc = json.loads(path.read_text())
    part_def = doc["package"]["partDefs"][0]
    part_def["specializes"] = kinds
    part_def["ports"] = ports
    write_model_file(path, doc)


def platform_file(project: Path) -> Path:
    return ip_folder(project) / "gen" / "rtl" / f"{ENTITY}_platform.vhd"


def ip_core(project: Path) -> dict:
    text = (ip_folder(project) / f"{ENTITY}.core").read_text()
    return yaml.safe_load(text.split("\n", 1)[1])


def needs_peakrdl() -> None:
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")


def clock_part() -> list:
    return [
        {"name": "clk", "type": "ClockIn"},
        dict(RESET_LOW),
        {"name": "clk_out", "type": "ClockOut"},
        {"name": "rst_out", "type": "ResetOut", "redefines": {"active": "high"}},
        {"name": "locked", "type": "BitOut"},
    ]


# ---------------------------------------------------------------- ha scaffold-ip


def test_an_rtl_ip_gets_an_empty_platform_and_its_fileset(project):
    assert scaffold_ip(project) == 0
    assert "nothing inside" in platform_file(project).read_text()
    core = ip_core(project)
    assert core["filesets"]["platform"]["files"] == [f"gen/rtl/{ENTITY}_platform.vhd"]
    assert "target_platform ? (platform)" in core["targets"]["default"]["filesets"]


def test_a_vendor_clock_part_passes_its_clock_and_reset_through(project):
    set_ip(project, ["VendorIp"], clock_part())
    assert scaffold_ip(project) == 0
    text = platform_file(project).read_text()
    assert "  clk_out <= clk;" in text
    assert "  rst_out <= not rst;" in text  # active low in, active high out
    assert "  locked <= '0';" in text


def test_an_rtl_clock_part_runs_as_it_is(project):
    set_ip(project, ["Rtl"], clock_part())
    assert scaffold_ip(project) == 0
    assert not platform_file(project).exists()
    assert "platform" not in ip_core(project)["filesets"]


def test_a_root_ip_gets_the_agent(project):
    root = {"name": "m0", "type": "Axi4LiteManagerRoot", "redefines": {"base": 0}}
    set_ip(project, ["VendorIp"], [*CLOCK_AND_RESET, root])
    assert scaffold_ip(project) == 0
    assert 'generic map (NAME => "axi_xbar_m0")' in platform_file(project).read_text()


def test_a_wrapped_ips_core_leaves_its_own_logic_out_of_the_test(project):
    set_ip(project, ["VendorIp"], list(CLOCK_AND_RESET))
    assert scaffold_ip(project) == 0
    default = ip_core(project)["targets"]["default"]["filesets"]
    assert default == ["!target_platform ? (rtl)", "target_platform ? (platform)"]
    platform = ip_core(project)["filesets"]["platform"]["files"]
    assert f"rtl/{ENTITY}_rtl.vhd" not in platform  # the wrapper: vendor IP inside


# ---------------------------------------------------------------- ha regs-ip


def wrapped_ip_with_registers(project: Path) -> None:
    bus = {"name": "csr", "type": "Axi4LiteSubordinate"}
    set_ip(project, ["VendorIp"], [{"name": "clk", "type": "ClockIn"}, RESET_LOW, bus])
    assert scaffold_ip(project) == 0
    assert register_vhdl.main_ip(["--config", ha_toml(project)]) == 0


def test_a_wrapped_ip_gets_its_register_block_for_the_test(project):
    needs_peakrdl()
    wrapped_ip_with_registers(project)
    text = platform_file(project).read_text()
    assert f"u_regs : entity work.{ENTITY}_regs" in text


# ---------------------------------------------------------------- in a design


def cfg_text(project: Path) -> str:
    gen = project / "ws" / "fpga" / "drone_fpga" / "gen" / "rtl"
    return (gen / "drone_fpga_platform_cfg.vhd").read_text()


def test_the_design_chooses_platform_for_an_ip_whose_core_lists_it(project):
    assert scaffold_ip(project) == 0
    scaffold_design(project)
    assert f"use entity {ENTITY}_lib.{ENTITY}(platform);" in cfg_text(project)


def test_an_ip_core_without_it_is_a_note(project, capsys):
    assert scaffold_ip(project) == 0
    core_file = ip_folder(project) / f"{ENTITY}.core"
    core_file.write_text(core_file.read_text().replace("_platform.vhd", "_x.vhd"))
    capsys.readouterr()
    scaffold_design(project)
    assert f"note: {IP}: its core does not list" in capsys.readouterr().out
    assert f"{ENTITY}(platform)" not in cfg_text(project)


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="needs GHDL")
def test_a_vendor_ip_elaborates_without_its_vendor_files(project):
    """GHDL: the IP's `platform` fileset alone (no wrapper, no vendor IP),
    the top, and configuration drone_fpga_platform."""
    needs_peakrdl()
    wrapped_ip_with_registers(project)
    bind_the_bus_to_the_top(project)
    scaffold_design(project)
    build = project / "build"
    build.mkdir()
    analyse(ip_folder(project) / f"{ENTITY}.core", build, ["platform"])
    top = project / "ws" / "fpga" / "drone_fpga" / "gen" / "drone_fpga.core"
    analyse(top, build, ["rtl", "platform"])
    run = ["ghdl", "-e", "--std=08", f"--workdir={build}", f"-P{build}"]
    result = subprocess.run(
        [*run, "drone_fpga_platform"], cwd=build, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def bind_the_bus_to_the_top(project: Path) -> None:
    path = project / "design" / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    top = doc["package"]["partDefs"][0]
    top["ports"].append({"name": "csr", "type": "Axi4LiteSubordinate"})
    top["bindings"].append({"ends": ["csr", "xbar.csr"]})
    write_model_file(path, doc)


def analyse(core_file: Path, build: Path, names: list[str]) -> None:
    filesets = yaml.safe_load(core_file.read_text().split("\n", 1)[1])["filesets"]
    for name in names:
        fileset = filesets[name]
        files = [str(core_file.parent / each) for each in fileset["files"]]
        library = fileset.get("logical_name", "work")
        options = ["--std=08", f"--work={library}", f"--workdir={build}", f"-P{build}"]
        subprocess.run(["ghdl", "-a", *options, *files], check=True, cwd=build)

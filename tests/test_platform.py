"""The platform register test's VHDL (flow/platform_vhdl.py and
flow/platform_scaffold.py; the user, 2026-12-25): each new leaf's
`architecture platform` (the agent on a root, its register block only, or
nothing inside; every other output '0'), and configuration <top>_platform,
which chooses it. The fabric (crossbars, clock and reset parts) keeps its own.

The design: Top has `host : Host`, a root (its `csr` is where the memory map
starts), wired to `xbar : Xbar` (a crossbar), whose window reaches `leaf :
Leaf` (registers). `sync : Sync` makes the reset."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import platform_vhdl, register_vhdl, scaffold
from settings_file import set_part_number, set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CLOCK = {"name": "clk", "type": "ClockIn"}
RESET = {"name": "rst_n", "type": "ResetIn", "redefines": {"active": "low"}}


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
    top["ports"] = [dict(CLOCK), {"name": "rst_in_n", "type": "ResetIn"}]
    top["parts"] = [
        {"name": name, "type": kind}
        for name, kind in (("sync", "Sync"), ("host", "Host"))
        + (("xbar", "Xbar"), ("leaf", "Leaf"))
    ]
    clocked = [
        {"ends": ["clk", f"{part}.clk"]} for part in ("sync", "host", "xbar", "leaf")
    ]
    resets = [
        {"ends": ["sync.rst_out", f"{part}.rst_n"]} for part in ("host", "xbar", "leaf")
    ]
    top["connections"] = (
        clocked
        + resets
        + [
            {"ends": ["rst_in_n", "sync.rst_in"]},
            {"ends": ["host.csr", "xbar.s0"]},
            {"ends": ["xbar.m0", "leaf.csr"], "attributes": window(0, 0x100)},
        ]
    )
    part_defs += [
        rtl("Sync", [dict(CLOCK), {"name": "rst_in", "type": "ResetIn"}, reset_out()]),
        rtl(
            "Host",
            [dict(CLOCK), dict(RESET), root("csr"), {"name": "led", "type": "BitOut"}],
        ),
        rtl(
            "Xbar",
            [
                dict(CLOCK),
                dict(RESET),
                port("s0", "Axi4LiteSubordinate"),
                port("m0", "Axi4LiteManager"),
            ],
            "Crossbar",
        ),
        rtl(
            "Leaf",
            [
                dict(CLOCK),
                dict(RESET),
                port("csr", "Axi4LiteSubordinate"),
                port("irq", "BitOut"),
            ],
        ),
    ]


def rtl(name: str, ports: list, *more: str) -> dict:
    return {"name": name, "specializes": ["Rtl", *more], "ports": ports}


def port(name: str, kind: str) -> dict:
    return {"name": name, "type": kind}


def root(name: str) -> dict:
    return {"name": name, "type": "Axi4LiteManagerRoot", "redefines": {"base": 0}}


def reset_out() -> dict:
    return {"name": "rst_out", "type": "ResetOut", "redefines": {"active": "low"}}


def window(base: int, size: int) -> list:
    values = {"base": base, "size": size}
    return [{"name": "window", "type": "AddressWindow", "redefines": values}]


def scaffold_it(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def components(project: Path) -> Path:
    return project / "ws" / "components"


def gen_rtl(project: Path, entity: str) -> Path:
    return components(project) / entity / "gen" / "rtl"


def read_core(path: Path) -> dict:
    return yaml.safe_load(path.read_text().split("\n", 1)[1])


# ---------------------------------------------------------------- ha scaffold


def test_a_root_gets_the_agent_on_its_root_port(project):
    scaffold_it(project)
    text = (gen_rtl(project, "host") / "host_platform.vhd").read_text()
    assert "architecture platform of host is" in text
    assert 'generic map (NAME => "host_csr")' in text
    assert "rst => not rst_n," in text  # the agent's reset is active high
    assert "awaddr => csr_awaddr," in text
    assert "  led <= '0';" in text


def test_the_fabric_keeps_its_own_architecture(project, capsys):
    scaffold_it(project)
    for entity in ("xbar", "sync"):
        assert not (gen_rtl(project, entity) / f"{entity}_platform.vhd").exists()
        core = read_core(components(project) / entity / f"{entity}.core")
        assert "platform" not in core["filesets"]
    assert "Sync: it makes a clock or a reset" in capsys.readouterr().out


def test_the_configuration_chooses_platform_for_the_rest(project):
    scaffold_it(project)
    cfg = project / "ws" / "fpga" / "top" / "gen" / "rtl" / "top_platform_cfg.vhd"
    text = cfg.read_text()
    assert "configuration top_platform of top is" in text
    assert "for u_host : host_lib.host_comp_pkg.host" in text
    assert "use entity leaf_lib.leaf(platform);" in text
    assert "u_xbar" not in text and "u_sync" not in text


def test_the_top_core_has_a_platform_target(project):
    scaffold_it(project)
    core = read_core(project / "ws" / "fpga" / "top" / "gen" / "top.core")
    assert core["filesets"]["platform"]["files"] == ["rtl/top_platform_cfg.vhd"]
    target = core["targets"]["platform"]
    assert target["toplevel"] == "top_platform"
    assert target["filesets"] == ["rtl", "platform"]


def test_a_new_leaf_core_builds_platform_only_for_that_target(project):
    scaffold_it(project)
    core = read_core(components(project) / "leaf" / "leaf.core")
    assert core["filesets"]["platform"]["files"] == ["gen/rtl/leaf_platform.vhd"]
    assert "target_platform ? (platform)" in core["targets"]["default"]["filesets"]


def test_a_core_without_the_platform_fileset_is_a_note_not_a_failure(project, capsys):
    scaffold_it(project)
    core_file = components(project) / "host" / "host.core"
    text = core_file.read_text().replace("gen/rtl/host_platform.vhd", "gen/rtl/x.vhd")
    core_file.write_text(text)
    capsys.readouterr()
    scaffold_it(project)
    out = capsys.readouterr().out
    assert "note: Host: its core does not list gen/rtl/host_platform.vhd" in out


# ---------------------------------------------------------------- ha regs


def test_a_register_leaf_gets_only_its_register_block(project):
    """PeakRDL itself, when installed."""
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")
    scaffold_it(project)
    assert register_vhdl.main(["--config", str(project / "design" / "ha.toml")]) == 0
    text = (gen_rtl(project, "leaf") / "leaf_platform.vhd").read_text()
    assert "u_regs : entity work.leaf_regs" in text
    assert "s_axil_awaddr => csr_awaddr(7 downto 0)," in text  # its 256-byte window
    assert "  irq <= '0';" in text


REGS = """
entity blk_regs is
    port (
        clk : in std_logic;
        arst_n : in std_logic;

        s_axil_awaddr : in std_logic_vector(3 downto 0);
        s_axil_rdata : out std_logic_vector(31 downto 0);

        hwif_in : in blk_regs_in_t;
        hwif_out : out blk_regs_out_t
    );
end entity blk_regs;
"""


def test_the_register_blocks_own_ports_are_read():
    ports = platform_vhdl.regs_ports(REGS)
    assert ports["arst_n"] == ("in", "std_logic")
    assert ports["s_axil_awaddr"] == ("in", "std_logic_vector(3 downto 0)")
    assert "hwif_in" in ports and "hwif_out" in ports


def test_hardware_inputs_are_a_signal_nothing_drives():
    declarations, maps = platform_vhdl.hwif_maps("blk", platform_vhdl.regs_ports(REGS))
    assert declarations == ["  signal hwif_in : blk_regs_in_t;"]
    assert maps == ["      hwif_in => hwif_in,", "      hwif_out => open,"]


# ---------------------------------------------------------------- GHDL


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="needs GHDL")
def test_the_configuration_elaborates(project):
    """GHDL: every core's files for the platform target, then configuration
    top_platform. The agent is SystemVerilog (slice 4): unbound here."""
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")
    scaffold_it(project)
    assert register_vhdl.main(["--config", str(project / "design" / "ha.toml")]) == 0
    build = project / "build"
    build.mkdir()
    for entity in ("sync", "host", "xbar", "leaf"):
        analyse(components(project) / entity / f"{entity}.core", build)
    analyse(project / "ws" / "fpga" / "top" / "gen" / "top.core", build)
    run = ["ghdl", "-e", "--std=08", f"--workdir={build}", f"-P{build}", "top_platform"]
    result = subprocess.run(run, cwd=build, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def analyse(core_file: Path, build: Path) -> None:
    """Its rtl and platform filesets, each into its library."""
    filesets = read_core(core_file)["filesets"]
    for name in ("rtl", "platform"):
        fileset = filesets.get(name, {})
        files = [str(core_file.parent / each) for each in fileset.get("files", [])]
        if not files:
            continue
        library = fileset.get("logical_name", "work")
        options = ["--std=08", f"--work={library}", f"--workdir={build}", f"-P{build}"]
        subprocess.run(["ghdl", "-a", *options, *files], check=True, cwd=build)

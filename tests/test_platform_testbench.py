"""The platform register test's files, from `ha scaffold` (flow/platform_testbench.py,
flow/platform_bfm.py; the user, 2026-12-25).

The design: Top has `cpu : Cpu` (a HardMacro, the root) wired to `xbar : Xbar`
(a Crossbar), whose windows reach `pll : Pll` (a CSR, a clock output and a
`locked` reset output), `a : Leaf` and `sub : Sub` (a Subsystem holding a
second `a : Leaf`)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import platform_bfm, platform_testbench, scaffold
from settings_file import set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CLOCK = {"name": "clk", "type": "ClockIn"}
RESET = {"name": "rst", "type": "ResetIn", "redefines": {"active": "low"}}
CSR = {"name": "csr", "type": "Axi4LiteSubordinate"}
TB = ":top_platform_tb:dut"


def make_project(tmp_path: Path, frequency: float | None = 50e6) -> Path:
    design = tmp_path / "design"
    create_design(design, "Top")
    set_scaffold(
        design / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "drone"',
    )
    path = design / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    add_design(doc["package"]["partDefs"], frequency)
    write_model_file(path, doc)
    return tmp_path


def add_design(part_defs: list, frequency: float | None) -> None:
    top = part_defs[0]
    top["parts"] = [
        {"name": name, "type": kind}
        for name, kind in (
            ("cpu", "Cpu"),
            ("xbar", "Xbar"),
            ("pll", "Pll"),
            ("a", "Leaf"),
            ("sub", "Sub"),
        )
    ]
    top["ports"] = top.get("ports", []) + ports()
    top["bindings"] = [
        {"ends": [pin, f"{part['name']}.{pin}"]}
        for part in top["parts"]
        for pin in ("clk", "rst")
    ]
    top["connections"] = [
        {"ends": ["cpu.m0", "xbar.s0"]},
        {"ends": ["xbar.m0", "pll.csr"], "attributes": window(0, 0x1000)},
        {"ends": ["xbar.m1", "a.csr"], "attributes": window(0x1000, 0x1000)},
        {"ends": ["xbar.m2", "sub.csr"], "attributes": window(0x2000, 0x1000)},
    ]
    part_defs += [cpu(), crossbar(), pll(frequency), leaf(), subsystem()]


def ports(*extra) -> list[dict]:
    return [dict(CLOCK), dict(RESET), *[dict(each) for each in extra]]


def cpu() -> dict:
    root = {"name": "m0", "type": "Axi4LiteManagerRoot"}
    return {"name": "Cpu", "specializes": ["HardMacro"], "ports": ports(root)}


def crossbar() -> dict:
    managers = [{"name": f"m{n}", "type": "Axi4LiteManager"} for n in range(3)]
    return {
        "name": "Xbar",
        "specializes": ["Rtl", "Crossbar"],
        "ports": ports({"name": "s0", "type": "Axi4LiteSubordinate"}, *managers),
    }


def pll(frequency: float | None) -> dict:
    clock = {"name": "clk_b", "type": "ClockOut"}
    if frequency is not None:
        clock["redefines"] = {"frequency_hz": frequency}
    locked = {"name": "locked", "type": "ResetOut", "redefines": {"active": "high"}}
    return {"name": "Pll", "specializes": ["Rtl"], "ports": ports(CSR, clock, locked)}


def leaf() -> dict:
    return {"name": "Leaf", "specializes": ["Rtl"], "ports": ports(CSR)}


def subsystem() -> dict:
    return {
        "name": "Sub",
        "specializes": ["Subsystem"],
        "ports": ports(CSR),
        "parts": [{"name": "a", "type": "Leaf"}],
        "bindings": [
            {"ends": ["csr", "a.csr"]},
            {"ends": ["clk", "a.clk"]},
            {"ends": ["rst", "a.rst"]},
        ],
    }


def window(base: int, size: int) -> list:
    values = {"base": base, "size": size}
    return [{"name": "window", "type": "AddressWindow", "redefines": values}]


def scaffold_it(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def top_gen(project: Path) -> Path:
    return project / "ws" / "fpga" / "top" / "gen"


def platform(project: Path) -> Path:
    return top_gen(project) / "tb" / "platform"


def top_core(project: Path) -> dict:
    import yaml

    return yaml.safe_load((top_gen(project) / "top.core").read_text())


def needs_peakrdl(*plugins) -> None:
    """`ha regs` makes every register file at once: it needs both plugins."""
    for plugin in plugins:
        if importlib.util.find_spec(plugin) is None:
            pytest.skip(f"{plugin} is not installed (the regs extra)")


@pytest.fixture
def project(tmp_path):
    project = make_project(tmp_path)
    scaffold_it(project)
    return project


# ---------------------------------------------------------------- the files


def test_each_part_def_gets_one_bfm_in_its_library(project):
    found = sorted(
        path.relative_to(platform(project) / "bfm").as_posix()
        for path in (platform(project) / "bfm").glob("*/*_bfm.vhd")
    )
    assert found == [
        "cpu_lib/cpu_bfm.vhd",
        "leaf_lib/leaf_bfm.vhd",
        "pll_lib/pll_bfm.vhd",
    ]


def test_a_bfm_has_its_own_copy_of_the_entity(project):
    here = platform(project) / "bfm" / "leaf_lib"
    original = project / "ws" / "components" / "leaf" / "gen" / "rtl"
    for name in ("leaf_ent.vhd", "leaf_comp_pkg.vhd"):
        assert (here / name).read_text() == (original / name).read_text()


def test_a_container_below_the_top_has_its_own_copy(project):
    here = platform(project) / "top" / "sub_lib"
    original = project / "ws" / "subsystems" / "sub" / "gen" / "rtl"
    for name in ("sub.vhd", "sub_comp_pkg.vhd"):
        assert (here / name).read_text() == (original / name).read_text()


def test_each_instance_gets_its_own_id_by_its_path(project):
    text = (platform(project) / "regs" / "platform_ids_pkg.vhd").read_text()
    for model_path, vhdl_path in (
        ("Top.pll", f"{TB}:u_pll:"),
        ("Top.a", f"{TB}:u_a:"),
        ("Top.sub.a", f"{TB}:u_sub:u_a:"),
    ):
        value = platform_bfm.instance_id(model_path)
        assert f'if path = "{vhdl_path}" then return x"{value:08X}"' in text
    assert "u_cpu" not in text  # the root has no CSR


def test_a_clock_output_runs_at_its_frequency(project):
    text = (platform(project) / "regs" / "platform_ids_pkg.vhd").read_text()
    assert f'path = "{TB}:u_pll:" and port_name = "clk_b" then return 20000 ps' in text


def test_a_clock_output_without_a_frequency_is_a_note(tmp_path, capsys):
    project = make_project(tmp_path, frequency=None)
    scaffold_it(project)
    out = capsys.readouterr().out
    assert "Top.pll.clk_b: no frequency in the model" in out


def test_the_register_block_is_fixed(project):
    text = (platform(project) / "regs" / "platform_regs.rdl").read_text()
    assert text == platform_bfm.PLATFORM_REGS_RDL


def test_the_files_are_the_same_every_run(project):
    before = contents(platform(project))
    scaffold_it(project)
    assert contents(platform(project)) == before


def contents(folder: Path) -> dict:
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_a_bfm_no_longer_made_is_removed(project):
    stale = platform(project) / "bfm" / "gone_lib" / "gone_bfm.vhd"
    stale.parent.mkdir()
    stale.write_text("old")
    scaffold_it(project)
    assert not stale.parent.exists()


# ---------------------------------------------------------------- the BFMs


def bfm_text(project: Path, entity: str) -> str:
    path = platform(project) / "bfm" / f"{entity}_lib" / f"{entity}_bfm.vhd"
    return path.read_text()


def test_a_csr_answers_with_the_platform_register_block(project):
    text = bfm_text(project, "leaf")
    assert "architecture bfm of leaf is" in text
    assert "u_csr : entity platform_lib.platform_regs" in text
    assert "rst => not rst," in text  # the model's reset is active low
    assert "s_axil_awaddr => csr_awaddr(2 downto 0)," in text
    assert "csr_hwif_in.id.id.next_q <= PLATFORM_ID;" in text


def test_the_root_holds_the_uvm_agent(project):
    text = bfm_text(project, "cpu")
    assert "u_m0_agent : component axil_root_bfm" in text
    assert 'generic map (NAME => "cpu_m0")' in text


def test_a_clock_output_is_made_and_locked_follows_the_reset(project):
    text = bfm_text(project, "pll")
    assert "clk_b_bfm <= not clk_b_bfm after period_of(pll'path_name" in text
    assert "    locked <= '1';" in text  # asserted (active high) ...
    assert "if rst = '0' then wait until not (rst = '0'); end if;" in text
    assert f"wait for {platform_bfm.RELEASE};" in text  # ... then released


# ---------------------------------------------------------------- the .core file


def test_the_top_core_file_has_the_platform_target(project):
    core = top_core(project)
    target = core["targets"]["platform"]
    assert target["filesets"] == [
        "platform_real",
        "platform_bfm",
        "platform_top",
        "platform_uvm",
        "platform_ini",
    ]
    assert target["toplevel"] == "top_platform_tb"
    depend = core["filesets"]["platform_real"]["depend"]
    assert depend == ["acme:drone:xbar", platform_testbench.VIP]


def test_questa_reads_the_tests_modelsim_ini(project):
    options = top_core(project)["targets"]["platform"]["tools"]["modelsim"]
    ini = "src/acme_drone_top_0.1.0/tb/platform/modelsim.ini"
    for each in ("vlog_options", "vcom_options", "vsim_options"):
        assert options[each][options[each].index("-modelsimini") + 1] == ini
    assert "-t" in options["vsim_options"]


def test_the_uvm_files_come_in_order(project):
    files = top_core(project)["filesets"]["platform_uvm"]["files"]
    assert files == [
        "tb/platform/uvm/cpu_platform_root_pkg.sv",
        "tb/platform/top_platform_test_pkg.sv",
        "tb/platform/top_platform_tb.sv",
    ]


def test_a_missing_vip_is_a_note(project, capsys):
    scaffold_it(project)
    assert f"needs the UVM VIP ({platform_testbench.VIP})" in capsys.readouterr().out


# ---------------------------------------------------------------- the test


def uvm_test_text(project) -> str:
    return (platform(project) / "top_platform_test_pkg.sv").read_text()


def test_the_test_checks_each_block_through_its_root(project):
    text = uvm_test_text(project)
    assert 'cpu_m0_agent = axil_agent("cpu_m0_agent", this);' in text
    assert "on_agent(m_cpu_platform_root.default_map, cpu_m0_agent);" in text
    value = platform_bfm.instance_id("Top.sub.a")
    assert f'check_id(m_cpu_platform_root.sub_a, "sub_a", 32\'h{value:08X});' in text


def test_each_scratchpad_is_read_back_at_both_ends(project):
    text = uvm_test_text(project)
    assert "write_scratch(m_cpu_platform_root.a, 32'h5C00_A501);" in text
    assert 'check_scratch(m_cpu_platform_root.a, "a", 32\'h5C00_A501);' in text
    assert "check_scratch(m_cpu_platform_root.a_top," in text


def test_a_stuck_reset_is_named(project):
    assert '        wait_reset(cpu_m0_agent, "cpu_m0");' in uvm_test_text(project)


# ---------------------------------------------------------------- the testbench


def tb_text(project) -> str:
    return (platform(project) / "top_platform_tb.sv").read_text()


def test_the_testbench_drives_the_tops_pins(project):
    text = tb_text(project)
    assert "  top dut (" in text
    assert "  always #5000ps clk = ~clk;  // clk" in text  # no frequency: 10 ns
    assert "  logic rst = 0;" in text  # active low: asserted
    assert "repeat (10) @(posedge clk); rst = 1;" in text
    assert '  initial run_test("top_platform_test");' in text


def test_a_clock_pin_without_a_frequency_is_a_note(tmp_path, capsys):
    project = make_project(tmp_path)
    scaffold_it(project)
    assert "Top.clk: no frequency in the model" in capsys.readouterr().out


def test_the_platform_files_are_inside_the_core_files_folder(project):
    core = top_core(project)
    for name in ("platform_bfm", "platform_top"):
        for entry in core["filesets"][name]["files"]:
            assert not scaffold.file_name(entry).startswith("..")


def test_the_top_comes_after_the_containers_below_it(project):
    files = [
        scaffold.file_name(e)
        for e in top_core(project)["filesets"]["platform_top"]["files"]
    ]
    assert files == [
        "tb/platform/top/sub_lib/sub_comp_pkg.vhd",
        "tb/platform/top/sub_lib/sub.vhd",
        "rtl/top.vhd",
    ]


def test_ha_regs_makes_the_register_block(project):
    needs_peakrdl("peakrdl_regblock_vhdl", "peakrdl_uvm")
    from hdl_architect.flow import register_vhdl

    register_vhdl.main(["--config", str(project / "design" / "ha.toml")])
    assert (platform(project) / "regs" / "platform_regs.vhd").is_file()


def test_ghdl_analyses_the_platform(project):
    """Every file of the platform's BFM and top filesets, in order."""
    if shutil.which("ghdl") is None:
        pytest.skip("GHDL is not installed")
    needs_peakrdl("peakrdl_regblock_vhdl", "peakrdl_uvm")
    from hdl_architect.flow import register_vhdl

    register_vhdl.main(["--config", str(project / "design" / "ha.toml")])
    core = top_core(project)
    work = project / "ghdl"
    work.mkdir()
    analyse_core(work, project / "ws" / "components" / "xbar" / "xbar.core")
    for name in ("platform_bfm", "platform_top"):
        for entry in core["filesets"][name]["files"]:
            analyse(work, top_gen(project), entry)


def analyse_core(work: Path, core_file: Path) -> None:
    """A fabric part (platform_real), from its own .core file."""
    import yaml

    rtl = yaml.safe_load(core_file.read_text())["filesets"]["rtl"]
    for name in rtl["files"]:
        entry = {name: {"logical_name": rtl["logical_name"]}}
        analyse(work, core_file.parent, entry)


def analyse(work: Path, gen: Path, entry) -> None:
    library = (
        entry[scaffold.file_name(entry)]["logical_name"]
        if isinstance(entry, dict)
        else "work"
    )
    command = ["ghdl", "-a", "--std=08", f"--work={library}", f"--workdir={work}"]
    command += [f"-P{work}", str(gen / scaffold.file_name(entry))]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_platform_test_names_its_testbench():
    class Top:
        definition = "SensorHubFpga"

    assert platform_testbench.testbench_name(Top) == "sensor_hub_fpga_platform_tb"


def test_each_space_has_its_platform_root(project):
    text = (platform(project) / "regs" / "cpu_platform_root.rdl").read_text()
    for line in (
        "addrmap cpu_platform_root {",
        "    platform_regs pll @ 0x0;",
        "    platform_regs pll_top @ 0xFF8;",
        "    platform_regs a @ 0x1000;",
        "    platform_regs a_top @ 0x1FF8;",
        "    platform_regs sub_a @ 0x2000;",
        "    platform_regs sub_a_top @ 0x2FF8;",
    ):
        assert line in text


def test_ha_regs_makes_the_platform_register_model(project):
    needs_peakrdl("peakrdl_regblock_vhdl", "peakrdl_uvm")
    from hdl_architect.flow import register_vhdl

    register_vhdl.main(["--config", str(project / "design" / "ha.toml")])
    model = platform(project) / "uvm" / "cpu_platform_root_pkg.sv"
    assert "package cpu_platform_root_pkg;" in model.read_text()


# ---------------------------------------------------------------- ELFWS


def test_the_elfws_parser_is_copied_next_to_the_test(project):
    copied = (platform(project) / "elfws_questa_sim.py").read_text()
    source = Path(platform_testbench.__file__).with_name("elfws_questa_sim.py")
    assert copied == source.read_text()


def test_questa_logs_the_run_for_elfws(project):
    options = top_core(project)["targets"]["platform"]["tools"]["modelsim"]
    vsim = options["vsim_options"]
    assert vsim[vsim.index("-l") + 1] == "platform_test.log"


LOG = """\
# vsim -c -modelsimini modelsim.ini top_platform_tb
# ** Note: (vsim-3812) Design is being optimized...
# ** Warning: NUMERIC_STD."=": metavalue detected, returning FALSE
#    Time: 0 ps  Iteration: 0  Instance: /top_platform_tb/dut/u_a/u_csr
# ** Warning: (vsim-3015) Port size does not match.
# UVM_INFO @ 0: reporter [RNTST] Running test top_platform_test...
# UVM_ERROR pkg.sv(49) @ 665000: uvm_test_top [PLATFORM] a: ID 1, expected 2
# ** Error: 2 UVM errors
#    Time: 2155 ns  Scope: axil_uvm_pkg.fail_on_uvm_errors
# UVM_ERROR :    1
"""


def test_the_parser_finds_each_warning_with_its_severity():
    pytest.importorskip("elfws")
    import importlib

    path = Path(platform_testbench.__file__).with_name("elfws_questa_sim.py")
    spec = importlib.util.spec_from_file_location("elfws_questa_sim", path)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    lines = LOG.splitlines(keepends=True)
    assert parser.is_logfile(lines)
    found = parser.extract_warnings(lines).get_warnings()
    assert [(w.get_id(), w.get_linenumber()) for w in found] == [
        ("Warning/NUMERIC_STD", 3),
        ("Warning/vsim-3015", 5),
        ("UVM_ERROR/PLATFORM", 7),
        ("Error/message", 8),
    ]
    assert found[0].get_message().endswith("Instance: /top_platform_tb/dut/u_a/u_csr")


def axil_root_port(name: str):
    from hdl_architect.core.model import Port, Signal

    widths = {"awaddr": 32, "awprot": 3, "wdata": 32, "wstrb": 4, "bresp": 2}
    widths |= {"araddr": 32, "arprot": 3, "rdata": 32, "rresp": 2}
    inward = {"awready", "wready", "bresp", "bvalid", "arready", "rdata"}
    inward |= {"rresp", "rvalid"}
    signals = [
        Signal(sig, "in" if sig in inward else "out", widths.get(sig))
        for sig in platform_bfm.AXIL_SIGNALS
    ]
    return Port(name, "Axi4LiteManagerRoot", False, signals)


def test_a_part_with_two_roots_declares_the_agent_once():
    from hdl_architect.core.model import Instance

    ports = [axil_root_port("m0"), axil_root_port("m1")]
    part = Instance("ps", "Ps", "HardMacro", {}, {}, {}, {}, ports, [], [])
    text = platform_bfm.bfm(part, {"m0", "m1"})
    assert text.count("component axil_root_bfm is") == 1
    assert "u_m0_agent : component axil_root_bfm" in text
    assert "u_m1_agent : component axil_root_bfm" in text


def one_bit_port(name: str, kind: str, direction: str):
    from hdl_architect.core.model import Port, Signal

    return Port(name, kind, False, [Signal("", direction, None)])


def processor(*ports):
    from hdl_architect.core.model import Instance

    roots = [axil_root_port("m0"), *ports]
    return Instance("ps", "Ps", "HardMacro", {}, {}, {}, {}, roots, [], [])


def test_a_root_without_a_reset_input_takes_the_parts_reset_output():
    reset_out = one_bit_port("sys_rst", "ResetOut", "out")
    text = platform_bfm.bfm(processor(reset_out), {"m0"})
    assert "      rst => sys_rst," in text


def test_a_root_with_no_reset_at_all_takes_the_bfms_own():
    text = platform_bfm.bfm(processor(), {"m0"})
    assert "  signal bfm_rst : std_logic := '1';" in text
    assert "  bfm_rst <= '0' after 100 ns;" in text
    assert "      rst => bfm_rst," in text


def test_the_test_names_each_spaces_model_by_its_package(project):
    text = uvm_test_text(project)
    assert "import cpu_platform_root_pkg" not in text
    assert "cpu_platform_root_pkg::cpu_platform_root m_cpu_platform_root;" in text
    assert 'block.get_reg_by_name("id").read(status, got);' in text


def test_the_test_waits_for_every_roots_reset_at_once(project):
    text = uvm_test_text(project)
    wait = text.index('        wait_reset(cpu_m0_agent, "cpu_m0");')
    assert text.rindex("      fork\n", 0, wait) < wait
    assert wait < text.index("      join\n", wait)


def test_each_root_takes_the_clock_its_synchronous_to_names():
    """A part with two bus clocks (a processor's two CSR ports)."""
    from hdl_architect.core.model import Instance

    clocks = [one_bit_port(f"clk_{n}", "ClockIn", "in") for n in (1, 2)]
    roots = [axil_root_port("m1"), axil_root_port("m2")]
    roots[0].synchronous_to, roots[1].synchronous_to = "clk_1", "clk_2"
    ports = [*clocks, *roots]
    part = Instance("ps", "Ps", "HardMacro", {}, {}, {}, {}, ports, [], [])
    text = platform_bfm.bfm(part, {"m1", "m2"})
    second = text[text.index("u_m2_agent") :]
    assert "      clk => clk_2," in second.split("port map", 1)[1][:80]

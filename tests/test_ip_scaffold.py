"""`ha scaffold-ip` (flow/ip_scaffold.py; the user, 2026-12-06): an IP drawn in
IP mode gets a core, an entity file and an architecture file in its own
folder. The entity follows the model every run; the core and the
architecture are written once, then the designer's. A design's `ha scaffold`
depends on the IP's core and never writes in the IP's folder."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import load_ir
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import ip_scaffold, register_vhdl, scaffold
from settings_file import set_part_number, set_scaffold

pytest.importorskip("copier")

TOP = "DroneFpga"
IP = "AxiXbar"
ENTITY = "axi_xbar"
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CLOCK_AND_RESET = [
    {"name": "clk", "type": "ClockIn"},
    {"name": "rst", "type": "ResetIn"},
]


@pytest.fixture
def project(tmp_path):
    """design/ (its top has `xbar : AxiXbar`), ip/ (the IP, made the way IP
    mode makes it) and ws/ (the design's workspace), with one ha.toml."""
    design = tmp_path / "design"
    create_design(design, TOP)
    set_part_number(design, TOP)
    set_scaffold(
        design / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "drone"\n'
        '\n[ip]\npaths = ["../ip"]',
    )
    create_ip(design, tmp_path / "ip")
    use_ip_in_top(design)
    return tmp_path


def create_ip(design: Path, ip_folder: Path) -> None:
    docs = read_model_files([design])
    result = ops.run(
        ops.Model(docs), "create_ip", {"name": IP, "folder": str(ip_folder)}
    )
    Path(result.data["file"]).parent.mkdir(parents=True)
    for changed in result.changed:
        write_model_file(changed, docs[changed])


def use_ip_in_top(design: Path) -> None:
    path = design / "sysml/drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    package["imports"].append({"name": f"{IP}Ip::*"})
    top = package["partDefs"][0]
    top["ports"] = [dict(port) for port in CLOCK_AND_RESET]
    top["parts"] = [{"name": "xbar", "type": IP}]
    top["bindings"] = [
        {"ends": [port["name"], f"xbar.{port['name']}"]} for port in CLOCK_AND_RESET
    ]
    write_model_file(path, doc)


def ha_toml(project: Path) -> str:
    return str(project / "design" / "ha.toml")


def scaffold_ip(project: Path, *names: str) -> int:
    return ip_scaffold.main([*names, "--config", ha_toml(project)])


def scaffold_design(project: Path) -> int:
    return scaffold.main(["--config", ha_toml(project)])


def ip_folder(project: Path) -> Path:
    return project / "ip" / ENTITY


def add_ip_port(project: Path, name: str) -> None:
    path = ip_folder(project) / "sysml" / f"{ENTITY}.json"
    doc = json.loads(path.read_text())
    doc["package"]["partDefs"][0]["ports"].append({"name": name, "type": "ResetIn"})
    write_model_file(path, doc)


# ---------------------------------------------------------------- ha scaffold-ip


def test_an_ip_gets_a_core_an_entity_and_an_architecture(project):
    assert scaffold_ip(project) == 0
    folder = ip_folder(project)
    core = (folder / f"{ENTITY}.core").read_text()
    assert f"name: acme:ip:{ENTITY}:0.1.0" in core
    files = (
        f"gen/rtl/{ENTITY}_ent.vhd, gen/rtl/{ENTITY}_comp_pkg.vhd, rtl/{ENTITY}_rtl.vhd"
    )
    assert f"[{files}]" in core
    entity = (folder / "gen" / "rtl" / f"{ENTITY}_ent.vhd").read_text()
    assert f"entity {ENTITY} is" in entity and "DO NOT EDIT" in entity
    architecture = (folder / "rtl" / f"{ENTITY}_rtl.vhd").read_text()
    assert f"architecture rtl of {ENTITY} is" in architecture


def test_the_entity_follows_the_model_and_the_rest_is_kept(project):
    scaffold_ip(project, IP)
    folder = ip_folder(project)
    architecture = folder / "rtl" / f"{ENTITY}_rtl.vhd"
    architecture.write_text("-- the designer's own\n")
    add_ip_port(project, "rst_b")
    assert scaffold_ip(project, IP) == 0
    assert "rst_b" in (folder / "gen" / "rtl" / f"{ENTITY}_ent.vhd").read_text()
    assert architecture.read_text() == "-- the designer's own\n"


def test_a_design_part_def_is_not_an_ip(project, capsys):
    assert scaffold_ip(project, TOP) == 1
    assert "is not an IP" in capsys.readouterr().err


def test_a_user_ip_gets_the_wrapper_too(project):
    """The user, 2026-12-09: one layout for vendor and user IP (the user is
    the vendor): the IP's HDL in vendor/, joined to the ports by the wrapper."""
    design = project / "design"
    docs = read_model_files([design, project / "ip"])
    args = {"name": "SPI_OLD", "folder": str(project / "ip"), "hasHdl": True}
    result = ops.run(ops.Model(docs), "create_ip", args)
    Path(result.data["file"]).parent.mkdir(parents=True)
    write_model_file(result.data["file"], docs[result.data["file"]])
    assert scaffold_ip(project, "SPI_OLD") == 0
    folder = project / "ip" / "spi_old"
    assert "(wrapped IP)" in (folder / "spi_old.core").read_text()
    assert (folder / "gen" / "rtl" / "spi_old_ent.vhd").is_file()
    assert (folder / "rtl" / "spi_old_rtl.vhd").is_file()
    assert (folder / "vendor").is_dir()


# ---------------------------------------------------------------- ha scaffold


def test_the_design_depends_on_the_ip_s_core(project):
    scaffold_ip(project)
    assert scaffold_design(project) == 0
    ws = project / "ws"
    assert not (ws / "components" / ENTITY).exists(), "nothing for the IP in the design"
    top_core = (ws / "fpga" / "drone_fpga" / "gen" / "drone_fpga.core").read_text()
    assert f"acme:ip:{ENTITY}" in top_core
    top_vhdl = (
        ws / "fpga" / "drone_fpga" / "gen" / "rtl" / "drone_fpga.vhd"
    ).read_text()
    assert f"component {ENTITY}_lib.{ENTITY}_comp_pkg.{ENTITY}" in top_vhdl
    assert f"[library.{ENTITY}]" in (ws / "fusesoc.conf").read_text()


def test_an_ip_without_a_core_says_to_run_scaffold_ip(project, capsys):
    assert scaffold_design(project) == 1
    assert f"run `ha scaffold-ip {IP}`" in capsys.readouterr().out
    assert not (project / "ws" / "components" / ENTITY).exists()


def test_an_ip_whose_entity_is_out_of_date_is_reported(project, capsys):
    scaffold_ip(project)
    add_ip_port(project, "rst_b")
    assert scaffold_design(project) == 1
    assert "its entity is out of date" in capsys.readouterr().out


# ------------------------------------------- vendor IP (HardMacro :> VendorIp)
# The user, 2026-12-06: "A hard macro is essentially a vendor IP. It is just
# hard silicon instead of using resources." "With hard macros, I need to go
# into the vendor tool and generate the IP and then I create a wrapper for it."


def add_hard_macro(project: Path, ports=("clk",)) -> None:
    """A design part def `PS : HardMacro`, a part `ps` of it in the top."""
    path = project / "design" / "sysml/drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    package["partDefs"] = [d for d in package["partDefs"] if d["name"] != "PS"]
    clock = {"name": "clk", "type": "ClockIn"}
    ps_ports = [clock] + [{"name": p, "type": "ResetIn"} for p in ports[1:]]
    package["partDefs"].append(
        {"name": "PS", "specializes": ["HardMacro"], "ports": ps_ports}
    )
    top = package["partDefs"][0]
    if not any(part["name"] == "ps" for part in top["parts"]):
        top["parts"].append({"name": "ps", "type": "PS"})
        top["bindings"].append({"ends": ["clk", "ps.clk"]})
    write_model_file(path, doc)


def test_a_hard_macro_is_a_vendor_ip(project):
    add_hard_macro(project)
    top = load_ir([project / "design", project / "ip"], TOP)
    ps = next(child for child in top.children if child.name == "ps")
    assert ps.kind == "HardMacro"
    assert ps.is_a("VendorIp")
    assert not ps.is_a("Rtl")


def test_a_design_s_hard_macro_gets_a_wrapper_in_vendor_ip(project):
    scaffold_ip(project)
    add_hard_macro(project)
    assert scaffold_design(project) == 0
    folder = project / "ws" / "vendor_ip" / "ps"
    core = (folder / "ps.core").read_text()
    assert "name: acme:drone:ps:0.1.0" in core
    assert "[gen/rtl/ps_ent.vhd, gen/rtl/ps_comp_pkg.vhd, rtl/ps_rtl.vhd]" in core
    top_vhdl = project / "ws" / "fpga" / "drone_fpga" / "gen" / "rtl" / "drone_fpga.vhd"
    assert "component ps_lib.ps_comp_pkg.ps" in top_vhdl.read_text()


def test_the_wrapper_s_entity_follows_the_model_and_the_rest_is_kept(project):
    scaffold_ip(project)
    add_hard_macro(project)
    scaffold_design(project)
    folder = project / "ws" / "vendor_ip" / "ps"
    (folder / "rtl" / "ps_rtl.vhd").write_text("-- the designer's own\n")
    add_hard_macro(project, ports=("clk", "rst_b"))
    scaffold_design(project)
    assert "rst_b" in (folder / "gen" / "rtl" / "ps_ent.vhd").read_text()
    assert (folder / "rtl" / "ps_rtl.vhd").read_text() == "-- the designer's own\n"


def test_a_vendor_ip_in_ip_mode_gets_the_vendor_wrapper(project):
    path = ip_folder(project) / "sysml" / f"{ENTITY}.json"
    doc = json.loads(path.read_text())
    doc["package"]["partDefs"][0]["specializes"] = ["VendorIp"]
    write_model_file(path, doc)
    assert scaffold_ip(project, IP) == 0
    core = (ip_folder(project) / f"{ENTITY}.core").read_text()
    assert "(wrapped IP)" in core
    assert f"name: acme:ip:{ENTITY}:0.1.0" in core


# ---------------------------------------------------------------- registers


def give_the_ip_a_bus_port(project: Path) -> None:
    """A subordinate port on a memory-mapped bus: the IP has registers."""
    path = next((ip_folder(project) / "sysml").glob("*.json"))
    doc = json.loads(path.read_text())
    part_def = doc["package"]["partDefs"][0]
    part_def.setdefault("ports", []).append(
        {"name": "csr", "type": "Axi4LiteSubordinate"}
    )
    write_model_file(path, doc)


def test_an_ip_with_a_bus_port_gets_a_starter_rdl(project):
    """The user, 2026-12-08: as a design's new Rtl block does (decision 16)."""
    give_the_ip_a_bus_port(project)
    assert scaffold_ip(project, IP) == 0
    rdl = ip_folder(project) / "regs" / f"{ENTITY}.rdl"
    assert f"addrmap {ENTITY}_regs" in rdl.read_text()
    core = (ip_folder(project) / f"{ENTITY}.core").read_text()
    assert f"files: [regs/{ENTITY}.rdl]" in core
    assert "filesets: [rtl, regs]" in core
    assert f"gen/rtl/{ENTITY}_regs.vhd, gen/rtl/{ENTITY}_ent.vhd" in core
    args = (ip_folder(project) / "regs" / f"{ENTITY}.args").read_text()
    assert "--cpuif axi4-lite-flat" in args


def test_an_ips_core_of_before_gets_no_rdl_beside_it(project):
    """Its core is the designer's: a .rdl it does not list would be clutter."""
    assert scaffold_ip(project, IP) == 0
    give_the_ip_a_bus_port(project)
    assert scaffold_ip(project, IP) == 0
    assert not (ip_folder(project) / "regs").exists()


def test_an_ip_made_before_gen_keeps_its_entity_in_rtl(project):
    """Its core (the designer's) lists rtl/<entity>_ent.vhd: it stays there."""
    assert scaffold_ip(project, IP) == 0
    folder = ip_folder(project)
    (folder / "gen" / "rtl" / f"{ENTITY}_ent.vhd").rename(
        folder / "rtl" / f"{ENTITY}_ent.vhd"
    )
    add_ip_port(project, "rst_b")
    assert scaffold_ip(project, IP) == 0
    assert "rst_b" in (folder / "rtl" / f"{ENTITY}_ent.vhd").read_text()
    assert not (folder / "gen" / "rtl" / f"{ENTITY}_ent.vhd").exists()


def test_a_vendor_ip_with_a_bus_port_gets_an_example_rdl(project):
    """The user, 2026-12-09: the example is in its core from the start."""
    path = ip_folder(project) / "sysml" / f"{ENTITY}.json"
    doc = json.loads(path.read_text())
    doc["package"]["partDefs"][0]["specializes"] = ["VendorIp"]
    write_model_file(path, doc)
    give_the_ip_a_bus_port(project)
    assert scaffold_ip(project, IP) == 0
    folder = ip_folder(project)
    assert "EXAMPLE" in (folder / "regs" / f"{ENTITY}.rdl").read_text()
    core = (folder / f"{ENTITY}.core").read_text()
    assert f"regs/{ENTITY}.rdl" in core
    assert "_regs.vhd" not in core  # its register logic is the IP's own


# ---------------------------------------------------------------- an IP comes built


def give_the_ip_registers(project: Path) -> None:
    """A bus port, and a reset that says its polarity (PeakRDL's reset)."""
    give_the_ip_a_bus_port(project)
    path = next((ip_folder(project) / "sysml").glob("*.json"))
    doc = json.loads(path.read_text())
    for port in doc["package"]["partDefs"][0]["ports"]:
        if port["name"] == "rst":
            port.setdefault("redefines", {})["active"] = "low"
    write_model_file(path, doc)


def ip_register_vhdl(project: Path) -> Path:
    return ip_folder(project) / "gen" / "rtl" / f"{ENTITY}_regs.vhd"


@pytest.fixture(params=["with PeakRDL", "without PeakRDL"])
def peakrdl_or_not(request, monkeypatch):
    """An IP not built is said with or without PeakRDL installed (CI has none)."""
    if request.param == "without PeakRDL":
        monkeypatch.setattr(register_vhdl, "peakrdl", lambda: None)


def test_a_design_never_builds_an_ips_registers(project, capsys, peakrdl_or_not):
    """The user, 2026-12-10: an IP comes built; the design only says so."""
    give_the_ip_registers(project)
    assert scaffold_ip(project, IP) == 0
    assert scaffold_design(project) != 0
    assert "the IP is not built" in capsys.readouterr().out
    assert register_vhdl.main(["--config", ha_toml(project)]) != 0
    said = capsys.readouterr().out
    assert f"run `ha regs-ip {IP}`" in said
    assert not ip_register_vhdl(project).exists()


def test_regs_ip_builds_it_in_its_own_folder(project, capsys):
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")
    give_the_ip_registers(project)
    assert scaffold_ip(project, IP) == 0
    assert register_vhdl.main_ip([IP, "--config", ha_toml(project)]) == 0
    assert "rst_n : in std_logic" in ip_register_vhdl(project).read_text()
    capsys.readouterr()
    scaffold_design(project)  # (warns of the bus port left unconnected)
    assert "not built" not in capsys.readouterr().out
    assert register_vhdl.main(["--config", ha_toml(project)]) == 0
    assert "warning" not in capsys.readouterr().out


def test_regs_ip_skips_ips_without_registers(project):
    assert scaffold_ip(project, IP) == 0
    assert register_vhdl.main_ip(["--config", ha_toml(project)]) == 0
    assert not (ip_folder(project) / "gen" / "rtl" / f"{ENTITY}_regs.vhd").exists()


VIP_CORE = """CAPI=2:
name: vip:hdl_architect:axil_uvm:0.1.0
filesets:
  rtl:
    files: [axil_root_bfm.sv]
    file_type: systemVerilogSource
"""


def add_vip(project: Path) -> Path:
    """A VIP folder beside the design, named in ha.toml's [vip] paths."""
    folder = project / "vip"
    (folder / "axil_uvm").mkdir(parents=True)
    (folder / "axil_uvm" / "axil_uvm.core").write_text(VIP_CORE)
    with open(ha_toml(project), "a", encoding="utf-8") as settings:
        settings.write('\n[vip]\npaths = ["../vip"]\n')
    return folder


def test_vip_paths_go_into_fusesoc_conf_not_copied(project):
    """[vip] (the user, 2026-12-30): the scaffold adds the folder to
    fusesoc.conf, so the VIP is found in place and nobody edits the file."""
    add_vip(project)
    scaffold_ip(project)
    scaffold_design(project)
    conf = (project / "ws" / "fusesoc.conf").read_text()
    assert "[library.vip]\nlocation = ../vip\n" in conf
    assert not (project / "ws" / "vip").exists()


def test_a_second_scaffold_keeps_one_vip_entry(project):
    add_vip(project)
    scaffold_ip(project)
    scaffold_design(project)
    scaffold_design(project)
    conf = (project / "ws" / "fusesoc.conf").read_text()
    assert conf.count("[library.vip]") == 1


def test_a_missing_vip_folder_is_a_warning(project, capsys):
    with open(ha_toml(project), "a", encoding="utf-8") as settings:
        settings.write('\n[vip]\npaths = ["../nowhere"]\n')
    scaffold_ip(project)
    assert scaffold_design(project) == 1
    assert "is not a folder" in capsys.readouterr().out

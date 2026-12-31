"""hdl_architect.flow.platform_testbench: the platform register test, from `ha
scaffold`, every run (the user, 2026-12-25).

The test proves the platform works right after scaffolding: every block with
a CSR is reached at its address through the real fabric, on a running clock,
out of reset. It needs no part's RTL and no vendor simulation library. All
its files are testbench files, in the top's gen/tb/platform/:

    bfm/<library>/<entity>_ent.vhd   each part def's entity and component
    bfm/<library>/<entity>_comp_pkg.vhd  package (as in its gen/rtl/: the same
                                     generator, from the same model)
    bfm/<library>/<entity>_bfm.vhd   a BFM per part def (flow/platform_bfm.py)
    top/<library>/<entity>.vhd       each container below the top, and its
    top/<library>/<entity>_comp_pkg.vhd  component package
    regs/platform_regs.rdl           the one register block (`ha regs` makes
                                     its VHDL beside it, library platform_lib)
    regs/platform_ids_pkg.vhd        each BFM instance's ID and clock periods
    regs/<space>_platform_root.rdl   each address space as the test sees it:
                                     every register block a platform_regs, at
                                     the bottom and the top of its window
    uvm/<space>_platform_root_pkg.sv its UVM register model (`ha regs`)
    <top>_platform_tb.sv             the testbench and the UVM test
    <top>_platform_test_pkg.sv       (flow/platform_sv.py)
    modelsim.ini                     Questa with UVM 1.2
    elfws_questa_sim.py              an ELFWS parser for the run's log,
                                     platform_test.log in the build folder
                                     (a copy of flow/elfws_questa_sim.py)

Run it with `fusesoc run --target platform <the top's .core name>`. It needs
the UVM VIP (vip:hdl_architect:axil_uvm, over OVIP), found through ha.toml's
[vip] paths.

What the test compiles, by each part's role in the model (first match):

1. a Crossbar, BusBridge or ClockDomainCrossing: all of it, from its own
   .core file (the platform's structure);
2. anything else: its entity and its BFM, in its library (its .core file's
   logical_name); a root's BFM holds the UVM agent.

The test's files are its own copies (FuseSoC deprecates a .core file naming
files outside its folder), so the test is self-contained in gen/tb/platform/.
The top's .core file gets a `platform` target with all of it. No part's own
RTL is compiled, and no part's folder or .core file says anything about the
platform.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from hdl_architect.core import addresses
from hdl_architect.core.model import Instance
from hdl_architect.core.resources import part_def
from hdl_architect.flow import component_subsystem, ip_scaffold, platform_bfm
from hdl_architect.flow import platform_sv, register_maps, scaffold
from hdl_architect.generators.vhdl import (
    component_package,
    component_package_name,
    entity_name,
    hdl_ports,
    structural,
)

TB_DIR = Path("tb") / "platform"
FABRIC = ("Crossbar", addresses.BUS_BRIDGE_DEF, "ClockDomainCrossing")
TARGET = "platform"
REGS_FILES = ("reg_utils.vhd", "platform_regs_pkg.vhd", "platform_regs.vhd")


VIP = "vip:hdl_architect:axil_uvm"


def testbench_name(top: Instance) -> str:
    return platform_sv.testbench_name(top)


@dataclass
class Plan:
    """What the platform test compiles, and how each part takes part."""

    top_gen: Path  # the top's gen/, where its .core file is
    top: Instance
    real: set[str] = field(default_factory=set)  # .core names compiled in full
    bfms: dict = field(default_factory=dict)  # (library, entity) -> (inst, roots)
    containers: dict = field(default_factory=dict)  # (library, entity) -> inst
    ids: list[tuple[str, int]] = field(default_factory=list)  # (VHDL path, ID)
    periods: list[tuple[str, str, str]] = field(default_factory=list)
    spaces: dict = field(default_factory=dict)  # space -> {block path: Block}
    roots: dict = field(default_factory=dict)  # space -> its first MemoryMap
    id_paths: set[str] = field(default_factory=set)  # model paths with an ID
    left_out: list[str] = field(default_factory=list)  # model paths, not tested
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- the plan


def plan_of(run, top_gen: Path) -> Plan:
    plan = Plan(top_gen, run.top)
    top = run.top
    visit(run, plan, top, (top.definition, f":{testbench_name(top)}:dut"))
    for memory_map in run.maps.report.maps:
        space = register_maps.space_name(memory_map)
        plan.roots.setdefault(space, memory_map)
        blocks = plan.spaces.setdefault(space, {})
        for block in register_blocks(memory_map.top):
            if block.path not in plan.left_out:
                blocks.setdefault(block.path, block)
    return plan


def register_blocks(block: addresses.Block | None) -> list[addresses.Block]:
    """The register blocks at or below `block`."""
    if block is None:
        return []
    if block.role == addresses.REGISTERS:
        return [block]
    return [found for child in block.children for found in register_blocks(child)]


def visit(run, plan: Plan, inst: Instance, paths: tuple[str, str]) -> None:
    """Each part below `inst`, by its role; containers first inside."""
    for child in inst.children:
        model_path = f"{paths[0]}.{child.name}"
        vhdl_path = f"{paths[1]}:u_{child.name.lower()}"
        if child.count != 1:
            leave_out(plan, model_path, f"{child.name}[{child.count}]: an array")
        elif any(child.is_a(role) for role in FABRIC):
            plan.real.add(scaffold.dependency(run, child))
        elif is_container(child):
            visit(run, plan, child, (model_path, vhdl_path))
            add_container(run, plan, child)
        else:
            add_part(run, plan, child, (model_path, vhdl_path))


def is_container(inst: Instance) -> bool:
    if component_subsystem.is_component_subsystem(inst):
        return False  # its own parts are in its folder: a BFM stands in for it
    return inst.kind in scaffold.CONTAINERS


def leave_out(plan: Plan, model_path: str, why: str) -> None:
    plan.left_out.append(model_path)
    plan.notes.append(f"{model_path}: not in the platform test ({why})")


def add_container(run, plan: Plan, inst: Instance) -> None:
    """A container below the top, in its library (children first: the dict
    keeps the order they are added in)."""
    found = run.cores.get(run.key(inst.definition))
    library = scaffold.logical_name(found[1]) if found else None
    if library is not None:
        plan.containers.setdefault((library, entity_name(inst.definition)), inst)


def add_part(run, plan: Plan, inst: Instance, paths: tuple[str, str]) -> None:
    """Its entity, in its library, and its BFM."""
    model_path, vhdl_path = paths
    found = scaffold.child_core(run, inst)
    if found is None:
        leave_out(plan, model_path, "no .core file found")
        return
    library = scaffold.logical_name(found[1])
    if library is None:
        leave_out(plan, model_path, "its .core file names no library")
        return
    plan.bfms[(library, entity_name(inst.definition))] = (inst, roots_of(run, inst))
    add_instance_facts(plan, inst, paths)


def roots_of(run, inst: Instance) -> set[str]:
    """Its ports a memory map starts from (port defs :> MemoryMapRoot)."""
    definition = part_def(run.model, inst.definition)
    return {
        addresses.port_id(port)
        for port in definition.get("ports", [])
        if addresses.is_root_port(run.model, port)
    }


def add_instance_facts(plan: Plan, inst: Instance, paths: tuple[str, str]) -> None:
    """Its ID (if it has a CSR) and its clock outputs' periods."""
    model_path, vhdl_path = paths
    full = f"{vhdl_path}:"
    ports = hdl_ports(inst)
    if any(platform_bfm.is_csr(port) for port in ports):
        plan.ids.append((full, platform_bfm.instance_id(model_path)))
        plan.id_paths.add(model_path)
    for port in platform_bfm.outputs_of(inst, "ClockOut"):
        period = platform_bfm.period_text(port.params.get("frequency_hz"))
        if period is None:
            plan.notes.append(
                f"{model_path}.{port.name}: no frequency in the model; the "
                f"platform test runs it at {platform_bfm.DEFAULT_PERIOD}"
            )
        else:
            plan.periods.append((full, port.name, period))
    for port in ports:
        if platform_bfm.is_unsupported_bus(port):
            plan.notes.append(
                f"{model_path}.{port.name}: the platform test has a register "
                "block for AXI4-Lite only: nothing answers on it"
            )


# ---------------------------------------------------------------- the files


def write_files(plan: Plan) -> None:
    """gen/tb/platform/: the register block's .rdl, the ID table and the
    BFMs; BFMs of before that are no longer made are removed."""
    folder = plan.top_gen / TB_DIR
    regs = folder / "regs"
    regs.mkdir(parents=True, exist_ok=True)
    write_if_changed(regs / "platform_regs.rdl", platform_bfm.PLATFORM_REGS_RDL)
    text = platform_bfm.ids_package(plan.ids, plan.periods)
    write_if_changed(regs / "platform_ids_pkg.vhd", text)
    write_roots(plan, regs)
    written = set()
    for (library, entity), (inst, roots) in sorted(plan.bfms.items()):
        here = folder / "bfm" / library
        written |= write_interface(here, inst)
        text = platform_bfm.bfm(inst, roots)
        written |= write_text(here / f"{entity}_bfm.vhd", text)
    for (library, entity), inst in plan.containers.items():
        here = folder / "top" / library
        written |= write_interface(here, inst)
        text, _ = structural(inst, component_packages=True)
        written |= write_text(here / f"{entity}.vhd", "\n".join(text))
    for each in ("bfm", "top"):
        remove_stale(folder / each, written)
    write_test(plan, folder)


def write_test(plan: Plan, folder: Path) -> None:
    """The testbench, the UVM test and modelsim.ini."""
    top = plan.top
    text = platform_sv.testbench(top, plan.notes)
    write_if_changed(folder / f"{platform_sv.testbench_name(top)}.sv", text)
    text = platform_sv.test(top, test_spaces(plan))
    write_if_changed(folder / f"{platform_sv.test_package(top)}.sv", text)
    write_if_changed(folder / "modelsim.ini", platform_sv.MODELSIM_INI)
    parser = (Path(__file__).parent / PARSER).read_text()  # not imported:
    # it needs ELFWS, which HA does not
    write_if_changed(folder / PARSER, parser)


PARSER = "elfws_questa_sim.py"
LOG = "platform_test.log"


def test_spaces(plan: Plan) -> list[platform_sv.Space]:
    """Each address space the test can reach: its root is a part's port."""
    spaces = []
    for space, blocks in plan.spaces.items():
        root = plan.roots[space]
        if root.part is None:
            plan.notes.append(
                f"address space {space}: its root {root.root} is the FPGA's own "
                "port; the platform test has no agent for it yet"
            )
            continue
        agent = f"{entity_name(root.port_def)}_{root.port}"
        found = platform_sv.Space(root_type(space), agent)
        found.blocks = test_blocks(plan, blocks)
        spaces.append(found)
    return spaces


def test_blocks(plan: Plan, blocks: dict) -> list[tuple[str, int, bool]]:
    """(name, ID, has a top view) of each block a BFM answers for."""
    found = []
    for block in blocks.values():
        if block.path not in plan.id_paths:
            plan.notes.append(
                f"{block.path}: not checked by the platform test (no BFM "
                "answers at its path: inside a ComponentSubsystem, or fabric)"
            )
            continue
        has_top = block.size is not None and block.size > 8
        value = platform_bfm.instance_id(block.path)
        found.append((block_name(block.path), value, has_top))
    return found


def write_roots(plan: Plan, regs: Path) -> None:
    """regs/<space>_platform_root.rdl per address space; old ones removed."""
    wanted = {}
    for space, blocks in plan.spaces.items():
        name = root_type(space)
        wanted[regs / f"{name}.rdl"] = root_text(name, blocks)
    for old in sorted(regs.glob(f"*{ROOT_SUFFIX}.rdl")):
        if old not in wanted:
            old.unlink()
    for path, text in wanted.items():
        write_if_changed(path, text)


ROOT_SUFFIX = "_platform_root"


def root_type(space: str) -> str:
    return f"{entity_name(space)}{ROOT_SUFFIX}"


def block_name(path: str) -> str:
    """A block's instance name in the root: its path below the top, Top.sub.a
    as sub_a."""
    return "_".join(path.split(".")[1:])


def root_text(name: str, blocks: dict) -> str:
    """Each block at its base, and again 8 bytes below its window's end (its
    top), so the test reads through the whole window."""
    lines = [
        "// Generated by ha scaffold, every run (the platform register test); do",
        "// not edit. The address space as the test sees it: every register block",
        "// answers with platform_regs (platform_regs.rdl).",
        f"addrmap {name} {{",
    ]
    for block in blocks.values():
        lines.append(f"    platform_regs {block_name(block.path)} @ 0x{block.base:X};")
        if block.size is not None and block.size > 8:
            top = block.base + block.size - 8
            lines.append(f"    platform_regs {block_name(block.path)}_top @ 0x{top:X};")
    return "\n".join(lines + ["};", ""])


def write_interface(folder: Path, inst: Instance) -> set[Path]:
    """Its component package, and a leaf's entity, as `ha scaffold` writes
    them (a container's entity is in its structural file)."""
    entity = entity_name(inst.definition)
    package = component_package_name(inst.definition)
    text = "\n".join(component_package(inst))
    written = write_text(folder / f"{package}.vhd", text)
    if not is_container(inst):
        text = "\n".join(ip_scaffold.entity_text(inst))
        written |= write_text(folder / f"{entity}_ent.vhd", text)
    return written


def write_text(path: Path, text: str) -> set[Path]:
    write_if_changed(path, text)
    return {path}


def write_if_changed(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_text() != text:
        path.write_text(text)


def remove_stale(folder: Path, written: set[Path]) -> None:
    for old in sorted(folder.glob("*/*.vhd")) if folder.is_dir() else []:
        if old not in written:
            old.unlink()
    for empty in sorted(folder.glob("*")) if folder.is_dir() else []:
        if empty.is_dir() and not any(empty.iterdir()):
            empty.rmdir()


# ---------------------------------------------------------------- the .core file


def bfm_files(plan: Plan) -> list:
    """platform_lib first (the register block, the ID table); then each
    part's entity, component package and BFM, in its library."""
    regs = TB_DIR / "regs"
    names = [*REGS_FILES, "platform_ids_pkg.vhd"]
    files = [in_library(regs / name, platform_bfm.PLATFORM_LIB) for name in names]
    for library, entity in sorted(plan.bfms):
        here = TB_DIR / "bfm" / library
        names = [f"{entity}_ent.vhd", f"{entity}_comp_pkg.vhd", f"{entity}_bfm.vhd"]
        files += [in_library(here / name, library) for name in names]
    return files


def top_files(plan: Plan, top: Instance) -> list:
    """Each container below the top, children first; then the top."""
    files = []
    for library, entity in plan.containers:
        here = TB_DIR / "top" / library
        names = [f"{entity}_comp_pkg.vhd", f"{entity}.vhd"]
        files += [in_library(here / name, library) for name in names]
    return files + [f"rtl/{entity_name(top.definition)}.vhd"]


def in_library(path: Path, library: str) -> dict:
    """A file entry of its own (no YAML anchors shared between entries)."""
    return {path.as_posix(): {"logical_name": library}}


def add_target(plan: Plan, core: dict, top: Instance) -> None:
    """The top's .core file: the filesets the platform test compiles, and its
    `platform` target (Questa, -t ps)."""
    sets = core["filesets"]
    sets["platform_real"] = {"depend": sorted(plan.real) + [VIP]}
    names = ["platform_real"]
    sets["platform_bfm"] = {"files": bfm_files(plan), "file_type": "vhdlSource-2008"}
    sets["platform_top"] = {
        "files": top_files(plan, top),
        "file_type": "vhdlSource-2008",
    }
    sets["platform_uvm"] = {
        "files": uvm_files(plan),
        "file_type": "systemVerilogSource",
    }
    sets["platform_ini"] = {"files": [(TB_DIR / "modelsim.ini").as_posix()]}
    sets["platform_ini"]["file_type"] = "user"
    names += ["platform_bfm", "platform_top", "platform_uvm", "platform_ini"]
    core["targets"][TARGET] = {
        "description": "The platform register test (Questa, UVM 1.2)",
        "default_tool": "modelsim",
        "filesets": names,
        "toplevel": platform_sv.testbench_name(top),
        "tools": {"modelsim": modelsim_options(core)},
    }


def uvm_files(plan: Plan) -> list[str]:
    """Each space's register model (`ha regs`), the test, the testbench."""
    files = [TB_DIR / "uvm" / f"{root_type(space)}_pkg.sv" for space in plan.spaces]
    files.append(TB_DIR / f"{platform_sv.test_package(plan.top)}.sv")
    files.append(TB_DIR / f"{platform_sv.testbench_name(plan.top)}.sv")
    return [path.as_posix() for path in files]


UVM_SOURCE = "+incdir+$::env(MODEL_TECH)/../verilog_src/uvm-1.2/src"


def modelsim_options(core: dict) -> dict:
    """Questa with the test's modelsim.ini (UVM 1.2), which FuseSoC copies to
    src/<the .core name>/ in the build folder."""
    folder = core["name"].replace(":", "_")
    ini = ["-modelsimini", f"src/{folder}/{(TB_DIR / 'modelsim.ini').as_posix()}"]
    return {
        "vlog_options": ["-sv", "-timescale=1ns/1ps", *ini, UVM_SOURCE],
        "vcom_options": ini,
        "vsim_options": ["-c", *ini, "-l", LOG, "-onfinish", "stop", "-t", "ps"]
        + ["-dpicpppath", "/usr/bin/gcc"],
    }


def scaffold_platform_test(run, top_gen: Path, core: dict) -> None:
    """The platform test's files and target, for the top (every run)."""
    plan = plan_of(run, top_gen)
    write_files(plan)
    add_target(plan, core, run.top)
    run.notes += [note for note in plan.notes if note not in run.notes]
    if VIP not in run.cores:
        run.notes.append(
            f"the platform test needs the UVM VIP ({VIP}): add its folder "
            "to ha.toml's [vip] paths"
        )
    regs = top_gen / TB_DIR / "regs"
    if not (regs / "platform_regs.vhd").is_file():
        run.notes.append(
            "the platform test's register block is not made yet: run `ha regs`"
        )


# ---------------------------------------------------------------- ha regs


REGS_OPTIONS = [
    "--top", "platform_regs", "--copy-utils-pkg", "--default-reset", "rst",
    "--addr-width", "3", "--cpuif", "axi4-lite-flat",
]  # fmt: skip


def regs_rdl(top_gen: Path) -> Path:
    return top_gen / TB_DIR / "regs" / "platform_regs.rdl"


def make_models(tool: str, rdl: Path, shown_from: Path) -> list[str]:
    """`ha regs`: each space's platform register model, into ../uvm/."""
    problems = []
    for root in sorted(rdl.parent.glob(f"*{ROOT_SUFFIX}.rdl")):
        out = rdl.parent.parent / "uvm" / f"{root.stem}_pkg.sv"
        out.parent.mkdir(exist_ok=True)
        command = [tool, "uvm", str(rdl), str(root), "--top", root.stem]
        result = subprocess.run(
            command + ["-o", str(out)], capture_output=True, text=True
        )
        if result.returncode != 0:
            said = (result.stderr or result.stdout).strip().splitlines()
            problems.append(f"{root.name}: PeakRDL-uvm failed: {' / '.join(said[-3:])}")
            continue
        shown = scaffold.shown_path(out, shown_from)
        print(f"{root.stem:22} {shown:40} the platform test's register model")
    return problems


def make_regs(tool: str, rdl: Path, shown: str) -> list[str]:
    """`ha regs`: the platform test's register block, beside its .rdl (the
    same every design: 3 address bits, so it repeats through its window)."""
    command = [tool, "regblock-vhdl", str(rdl), "-o", str(rdl.parent), *REGS_OPTIONS]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        said = (result.stderr or result.stdout).strip().splitlines()
        return [f"platform_regs: PeakRDL failed: {' / '.join(said[-3:])}"]
    print(f"{'platform_regs':22} {shown:40} the platform test's register block")
    return []

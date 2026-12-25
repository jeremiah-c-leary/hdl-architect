"""hdl_architect.flow.register_vhdl: `ha regs` and `ha regs-ip`, each
block's register VHDL.

    ha regs                    a design's own blocks (run where ha.toml is)
    ha regs-ip [DEF ...]       an IP's (default: every IP under [ip] paths)

Decision 19 (the user, 2026-12-08). A block with registers has its SystemRDL
in regs/<entity>.rdl and PeakRDL's options (the bus interface) in
regs/<entity>.args, both the designer's. `ha regs` runs `peakrdl
regblock-vhdl` on each, into the block's gen/rtl/ (derived output, never
edited): <entity>_regs.vhd, <entity>_regs_pkg.vhd and reg_utils.vhd, the
files its core lists. The reset style comes from the model: the block's reset
port (`active`, `synchronous`): every reset port says its polarity (the
user, 2026-12-08), so a block whose reset port does not is a warning, not a
guess.

Run it after `ha scaffold`, by hand or as a flow step. PeakRDL owns the
register logic; this only finds each block's files and passes them on.
A wrapped IP (VendorIp, HardMacro, UserIp) has registers of its own, which
its .rdl describes: its register VHDL is only for the platform register
test, which runs it without the vendor's logic (its core's `platform`
fileset lists it; the user, 2026-12-25).

An IP comes built (the user, 2026-12-10): a design uses it and never changes
it, as `ha scaffold` never writes in an IP's folder. So `ha regs` skips every
IP (a part def whose model file is under [ip] paths) and only warns when an
IP's core lists register VHDL that is not there; `ha regs-ip` builds an IP's,
as `ha scaffold-ip` scaffolds it.

The address width is the block's window, from the memory map (the sensor hub
trial, 2026-12-24): PeakRDL otherwise decodes only the bits its registers
need, so the rest of the window aliases onto them (0x8 read the ID at 0x0).
`--addr-width` is passed before the designer's .args, which may override it.
A block reached straight from a root (no window), or by windows of different
sizes, gets none (the second is a warning). An IP has no window of its own.

Then each address space's UVM register model, by PeakRDL-uvm, into the
gen/uvm/ of the container holding its root (flow/register_model.py).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from hdl_architect.core import addresses
from hdl_architect.core.model import (
    Instance,
    ModelError,
    _JsonModel,
    literal_name,
    load_ir,
)
from hdl_architect.core.resources import part_def
from hdl_architect.flow import component_subsystem, ip_scaffold, register_maps
from hdl_architect.flow import platform_scaffold, platform_vhdl, register_model
from hdl_architect.flow.crossbar_generics import address_bits
from hdl_architect.flow import scaffold
from hdl_architect.generators.vhdl import entity_name

INSTALL = "pip install -e '.[regs]' (peakrdl, peakrdl-regblock-vhdl)"


@dataclass
class Block:
    """One block's register VHDL: what PeakRDL is given, and where it writes."""

    inst: Instance
    rdl: Path
    out: Path  # the block's gen/rtl/
    reset: str  # PeakRDL's --default-reset
    address_bits: int | None = None  # PeakRDL's --addr-width: its window
    is_root: bool = False  # the platform test drives it: no register platform


@dataclass
class Design:
    """What finding the blocks needs: the model and the workspace's cores."""

    top: Instance
    model: _JsonModel
    settings: scaffold.Settings
    cores: dict  # vendor:library:name -> (core file, core)
    prefix: str  # vendor:library
    composite_of: dict  # a ComponentSubsystem's own part def -> its definition
    window_sizes: dict  # part def -> the sizes of the windows reaching it


def main(argv=None) -> int:
    settings = scaffold.load_settings(parse_args(argv))
    if isinstance(settings, int):
        return settings
    try:
        design = load_design(settings)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    blocks, problems = find_blocks(design)
    models = register_model.register_models(design)
    return build(blocks, models, problems, settings.workspace)


def peakrdl() -> str | None:
    """PeakRDL's command, if installed (the regs extra)."""
    return shutil.which("peakrdl")


def build(blocks: list[Block], models: list, problems: list[str], shown: Path) -> int:
    """PeakRDL for each block, then each address space's register model,
    then every problem (found without PeakRDL, e.g. an IP not built, even
    when it is not installed)."""
    tool = peakrdl()
    for block in blocks if tool else []:
        problems += make_vhdl(tool, block, shown)
    for model in models if tool else []:
        problems += register_model.make_model(tool, model, shown)
    for problem in problems:
        print(f"warning: {problem}")
    if (blocks or models) and tool is None:
        print(f"error: PeakRDL is not installed: {INSTALL}", file=sys.stderr)
        return 2
    return 1 if problems else 0


def parse_args(argv) -> argparse.Namespace:
    """The options `ha scaffold` takes (the same ha.toml settings)."""
    args = scaffold.parse_args(argv)
    args.templates = args.templates or "."  # not used here; the settings need one
    return args


def load_design(settings: scaffold.Settings) -> Design:
    answers_file = settings.workspace / ".copier-answers.yml"
    if not answers_file.is_file():
        raise ModelError(f"{settings.workspace}: no workspace yet (run ha scaffold)")
    answers = yaml.safe_load(answers_file.read_text())
    top = load_ir(settings.paths, settings.top)
    composites = component_subsystem.own_parts_by_composite(top, settings.ip_paths)
    return Design(
        top=top,
        model=_JsonModel(settings.paths),
        settings=settings,
        cores=scaffold.find_cores(settings.workspace),
        prefix=f"{answers['vendor']}:{answers['library']}",
        composite_of={
            part.definition: composite
            for composite, parts in composites.items()
            for part in parts
        },
        window_sizes=window_sizes(
            addresses.address_report(settings.paths, settings.top)
        ),
    )


def window_sizes(report: addresses.AddressReport) -> dict[str, set[int]]:
    """Each register block's part def: the sizes of the windows reaching it."""
    found: dict[str, set[int]] = {}
    for memory_map in report.maps:
        for block in register_blocks(memory_map.top):
            if block.size is not None:
                found.setdefault(block.definition, set()).add(block.size)
    return found


def register_blocks(block: addresses.Block | None) -> list[addresses.Block]:
    """The register blocks at or below `block`."""
    if block is None:
        return []
    if block.role == addresses.REGISTERS:
        return [block]
    return [found for child in block.children for found in register_blocks(child)]


# ---------------------------------------------------------------- the blocks


def find_blocks(design: Design) -> tuple[list[Block], list[str]]:
    """Each block with registers once, with its files; problems for the rest."""
    blocks, problems, seen = [], [], set()
    for inst in design.top.walk_post():
        if inst.identity in seen or not has_registers(design, inst):
            continue
        seen.add(inst.identity)
        if is_ip(design, inst):
            problems += ip_problems(inst)
            continue
        found = block_of(design, inst)
        if isinstance(found, Block):
            found.is_root = bool(platform_scaffold.typed_roots(design.model, inst))
            problems += set_address_bits(design, found)
            blocks.append(found)
        elif found:
            problems.append(f"{inst.definition}: {found}")
    return blocks, problems


def set_address_bits(design: Design, block: Block) -> list[str]:
    """Its --addr-width, from its window; a problem if its windows differ."""
    sizes = design.window_sizes.get(block.inst.definition, set())
    if len(sizes) > 1:
        shown = ", ".join(f"0x{size:X}" for size in sorted(sizes))
        return [
            f"{block.inst.definition}: its windows differ in size ({shown}), "
            "so its address width is left to PeakRDL (it may alias)"
        ]
    if sizes:
        block.address_bits = address_bits(sizes.pop())
    return []


def is_ip(design: Design, inst: Instance) -> bool:
    return inst.kind == "UserIp" or scaffold.is_ip_part(inst, design.settings.ip_paths)


def ip_problems(inst: Instance) -> list[str]:
    """An IP is never built from a design: only told about if it is not built."""
    found = scaffold.user_ip_core(inst)
    return scaffold.ip_not_built(inst, found) if found else []


def has_registers(design: Design, inst: Instance) -> bool:
    definition = part_def(design.model, inst.definition)
    return addresses.has_registers(design.model, definition)


def block_of(design: Design, inst: Instance) -> Block | str | None:
    """Its Block; else what is missing (None: nothing to do yet)."""
    found = holding_core(design, inst)
    if found is None:
        return "no core yet (run ha scaffold first)"
    return block_in(inst, found)


def block_in(inst: Instance, found: tuple[Path, dict]) -> Block | str:
    """The Block of a block whose core is `found`; else what is missing."""
    rdl = rdl_of(inst, *found)
    if rdl is None:
        return f"its core lists no .rdl defining {type_name(inst)}"
    if not rdl.with_suffix(".args").is_file() and not register_maps.cpuif_of(inst):
        return f"no {rdl.with_suffix('.args').name} to say its bus interface (--cpuif)"
    reset = reset_style(inst)
    if reset is None:
        return "its reset port does not say its polarity (active: low or high)"
    out = found[0].parent / "gen" / "rtl"
    return Block(inst, rdl, out, reset)


def holding_core(design: Design, inst: Instance) -> tuple[Path, dict] | None:
    """Its own core, or its ComponentSubsystem's."""
    holder = design.composite_of.get(inst.definition, inst.definition)
    return design.cores.get(f"{design.prefix}:{entity_name(holder)}")


def rdl_of(inst: Instance, core_file: Path, core: dict) -> Path | None:
    """The .rdl its core lists that defines addrmap <entity>_regs."""
    for name in scaffold.rdl_names(core):
        path = core_file.parent / name
        if path.is_file() and register_maps.defines_addrmap(
            path.read_text(), type_name(inst)
        ):
            return path
    return None


def type_name(inst: Instance) -> str:
    return register_maps.leaf_type_name(inst.definition)


# ---------------------------------------------------------------- ha regs-ip


def main_ip(argv=None) -> int:
    args = parse_ip_args(argv)
    try:
        settings = ip_scaffold.load_settings(args.config)
        names = args.definitions or ip_scaffold.ip_part_defs(settings["ip_paths"])
        found = [ip_block(settings, name) for name in names]
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    problems = [each for each in found if isinstance(each, str)]
    blocks = [each for each in found if isinstance(each, Block)]
    return build(blocks, [], problems, Path.cwd())


def parse_ip_args(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ha regs-ip",
        description="Build an IP's register VHDL (PeakRDL) into its own "
        "gen/rtl/ (default: every IP under [ip] paths). A design's `ha regs` "
        "never writes in an IP's folder.",
    )
    parser.add_argument("definitions", nargs="*", help="the IPs' part defs")
    parser.add_argument(
        "--config", help="settings file (default: ha.toml here or in a parent)"
    )
    return parser.parse_args(argv)


def ip_block(settings: dict, name: str) -> Block | str | None:
    """An IP's Block; else what is missing (None: no registers to build)."""
    if not ip_scaffold.has_registers(settings, name):
        return None
    ip = load_ir(settings["model_paths"], name)
    found = scaffold.user_ip_core(ip)
    if found is None:
        return f"{ip.definition}: no core yet (run `ha scaffold-ip {ip.definition}`)"
    block = block_in(ip, found)
    if not isinstance(block, Block):
        return f"{ip.definition}: {block}"
    model = _JsonModel(settings["model_paths"])
    block.is_root = bool(platform_scaffold.typed_roots(model, ip))
    return block


# ---------------------------------------------------------------- the reset


def reset_style(inst: Instance) -> str | None:
    """PeakRDL's reset style from the block's reset port; None if it does not
    say its polarity."""
    for port in inst.ports:
        if "Reset" in (port.declared or port.type) and port.params.get("active"):
            return style_of(port.params)
    return None


def style_of(params: dict) -> str:
    """rst, rst_n, arst or arst_n."""
    name = "arst" if params.get("synchronous") is False else "rst"
    if literal_name(params.get("active")) == "low":
        name += "_n"
    return name


# ---------------------------------------------------------------- PeakRDL


def make_vhdl(tool: str, block: Block, ws: Path) -> list[str]:
    """Run PeakRDL for one block; its problems, if any."""
    block.out.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(command(tool, block), capture_output=True, text=True)
    shown = scaffold.shown_path(block.out, ws)
    if result.returncode != 0:
        said = (result.stderr or result.stdout).strip().splitlines()
        return [f"{block.inst.definition}: PeakRDL failed: {' / '.join(said[-3:])}"]
    width = f", {block.address_bits} address bits" if block.address_bits else ""
    print(f"{block.inst.definition:22} {shown:40} reset {block.reset}{width}")
    return write_platform(block)


def write_platform(block: Block) -> list[str]:
    """Its platform architecture, beside its register block (the platform
    test): only the block on its bus port. A ComponentSubsystem's parts and
    a block its core does not ask for are left out."""
    core_file = block.out.parent.parent / f"{entity_name(block.inst.definition)}.core"
    if not core_file.is_file() or block.is_root:
        return []
    if not platform_scaffold.in_platform(block.inst):
        return []
    bus = platform_vhdl.bus_port(block.inst)
    regs = block.out / f"{type_name(block.inst)}.vhd"
    if bus is None or not regs.is_file():
        return []
    text, problem = platform_vhdl.regs_platform(block.inst, bus, regs.read_text())
    if problem:  # the platform test is optional: a note, not a failure
        print(f"note: {block.inst.definition}: no platform architecture: {problem}")
        return []
    name = platform_vhdl.platform_file_name(block.inst.definition)
    platform_vhdl.write_if_changed(block.out / name, text)
    return []


def command(tool: str, block: Block) -> list[str]:
    """The reset and the address width first, so the designer's .args may
    override them."""
    args = [tool, "regblock-vhdl", str(block.rdl), "--top", type_name(block.inst)]
    args += ["-o", str(block.out), "--copy-utils-pkg", "--default-reset", block.reset]
    if block.address_bits is not None:
        args += ["--addr-width", str(block.address_bits)]
    options = block.rdl.with_suffix(".args")
    if options.is_file():
        return args + ["-f", str(options)]
    cpuif = register_maps.cpuif_of(block.inst)
    return args + (["--cpuif", cpuif] if cpuif else [])


if __name__ == "__main__":
    sys.exit(main())

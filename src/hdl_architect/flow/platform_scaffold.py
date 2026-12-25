"""hdl_architect.flow.platform_scaffold: what `ha scaffold` writes for the
platform register test (flow/platform_vhdl.py; slice 3a).

For each new leaf (the design's own Rtl or RegisterFile with a core):
- a part that makes a clock or a reset keeps its own architecture (fabric;
  a warning: one from the IP library is meant for that);
- a crossbar keeps its own (it is what the test tests);
- a root: gen/rtl/<entity>_platform.vhd, the agent on its root port;
- a part with registers: left to `ha regs`, which writes it beside its
  register block;
- any other part: an empty one.
Its core must list the file in a `platform` fileset, chosen by the default
target when the build's target is `platform` ("target_platform ? (platform)":
FuseSoC builds a dependency's default target, with the top's target as a
flag); a core without it is reported.

For the top: gen/rtl/<top>_platform_cfg.vhd and the core's `platform` target
(Questa: the agent is SystemVerilog).

The run (`run`) is flow/scaffold.py's Run; this module does not import it.
"""

from __future__ import annotations

from pathlib import Path

from hdl_architect.core import addresses
from hdl_architect.core.model import Instance
from hdl_architect.core.resources import part_def
from hdl_architect.flow import platform_vhdl
from hdl_architect.flow.platform_vhdl import (
    configuration,
    configuration_file_name,
    configuration_name,
    platform_file_name,
)

FABRIC_PORT_TYPES = ("ClockOut", "ResetOut")


def scaffold_leaf(run, inst: Instance, folder: Path, core: dict) -> None:
    """A new leaf's part in the platform test."""
    if inst.is_a("Crossbar"):
        return
    if makes_clock_or_reset(inst):
        note(
            run,
            f"{inst.definition}: it makes a clock or a reset, so the platform "
            "test runs its own architecture (a part from the IP library is "
            "meant for that)",
        )
        return
    run.platform_defs.add(inst.definition)
    check_fileset(run, inst, core)
    roots = root_ports(run, inst)
    if not roots and has_registers(run, inst):
        return  # `ha regs` writes it, beside its register block
    text = leaf_text(run, inst, roots)
    platform_vhdl.write_if_changed(platform_path(inst, folder), text)


def platform_path(inst: Instance, folder: Path) -> Path:
    return folder / "gen" / "rtl" / platform_file_name(inst.definition)


def leaf_text(run, inst: Instance, roots: list) -> str:
    """The agent on its root port; empty if it has none (or two)."""
    if len(roots) > 1:
        run.warn(f"{inst.definition}: the platform test drives one root a part")
    if not roots:
        return platform_vhdl.empty_platform(inst)
    text, problem = platform_vhdl.root_platform(inst, roots[0])
    if problem:
        run.warn(f"{inst.definition}: no agent in the platform test: {problem}")
        return platform_vhdl.empty_platform(inst)
    return text


def in_platform(inst: Instance) -> bool:
    """Whether the test runs it as `platform` (the template's answer): not
    the fabric, which keeps its own architecture (and gets no fileset: a
    VHDL file without a design unit does not compile in GHDL)."""
    return not inst.is_a("Crossbar") and not makes_clock_or_reset(inst)


def makes_clock_or_reset(inst: Instance) -> bool:
    return any(
        kind in (port.declared or port.type)
        for port in inst.ports
        for kind in FABRIC_PORT_TYPES
    )


def root_ports(run, inst: Instance) -> list:
    """Its ports a memory map starts from."""
    names = {
        memory_map.port
        for memory_map in run.maps.report.maps
        if memory_map.port_def == inst.definition
    }
    return [port for port in inst.ports if port.name in names]


def has_registers(run, inst: Instance) -> bool:
    definition = part_def(run.model, inst.definition)
    return addresses.has_registers(run.model, definition)


def check_fileset(run, inst: Instance, core: dict) -> None:
    """A core made before the platform test does not list the file."""
    name = platform_file_name(inst.definition)
    listed = {
        Path(entry if isinstance(entry, str) else next(iter(entry))).name
        for fileset in core.get("filesets", {}).values()
        for entry in fileset.get("files", [])
    }
    if name not in listed:
        note(
            run,
            f"{inst.definition}: its core does not list gen/rtl/{name} (the "
            "platform test): add a `platform` fileset with it (and its "
            'logical_name), and "target_platform ? (platform)" to its default '
            "target's filesets",
        )


def note(run, text: str) -> None:
    """Worth knowing, not a problem: the platform test is optional."""
    if text not in run.notes:
        run.notes.append(text)


# ---------------------------------------------------------------- the top


def write_configuration(run, gen: Path) -> str:
    """gen/rtl/<top>_platform_cfg.vhd; its name, for the core."""
    name = configuration_file_name(run.top)
    text = configuration(run.top, run.platform_defs)
    platform_vhdl.write_if_changed(gen / "rtl" / name, text)
    return f"rtl/{name}"


def add_target(run, core: dict, configuration_file: str) -> None:
    """The top core's `platform` fileset and target."""
    core["filesets"]["platform"] = {
        "files": [configuration_file],
        "file_type": "vhdlSource-2008",
    }
    core["targets"]["platform"] = {
        "description": "The platform register test (Questa)",
        "default_tool": "modelsim",
        "filesets": ["rtl", "platform"],
        "toplevel": configuration_name(run.top),
        "tools": {"modelsim": {"vsim_options": ["-t", "ps"]}},
    }

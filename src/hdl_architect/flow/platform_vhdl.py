"""hdl_architect.flow.platform_vhdl: the platform register test's VHDL (the
user, 2026-12-25; slice 3a).

The test runs the design's fabric for real (its crossbars, and the parts that
make its clocks and resets) and every other part as `architecture platform`:

- a root (a port a memory map starts from): the UVM agent on that port,
  `axil_root_bfm` (ws/vip/axil_uvm), named <entity>_<port> for the test;
- a part with registers: only its register block, <entity>_regs, on its bus
  port (written by `ha regs`, from the register block PeakRDL made);
- a wrapped IP (vendor or user) that makes a clock or a reset: its clock and
  reset inputs passed through to its outputs, so the vendor's logic and
  simulation libraries are never needed (the user, 2026-12-25, choice D);
- any other part: nothing inside.

Every output the architecture does not drive is '0' (an inout: 'Z').

`ha scaffold` writes each new leaf's gen/rtl/<entity>_platform.vhd (`ha regs`
those with registers) and the top's gen/rtl/<top>_platform_cfg.vhd:
configuration <top>_platform, which chooses `platform` for each such part,
all the way down. Every other part keeps its default binding.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core.model import Instance, Port
from hdl_architect.generators.vhdl import (
    component_package_name,
    entity_name,
    hdl_ports,
    library_of,
    vhdl_type,
)

PLATFORM = "platform"
ROOT_PORT_TYPES = {"Axi4LiteManager"}
BFM_SIGNALS = (
    "awaddr awprot awvalid awready wdata wstrb wvalid wready bresp bvalid "
    "bready araddr arprot arvalid arready rdata rresp rvalid rready"
).split()


def platform_file_name(definition: str) -> str:
    return f"{entity_name(definition)}_platform.vhd"


def configuration_file_name(top: Instance) -> str:
    return f"{entity_name(top.definition)}_platform_cfg.vhd"


def configuration_name(top: Instance) -> str:
    return f"{entity_name(top.definition)}_platform"


# ---------------------------------------------------------------- what drives


@dataclass
class Drive:
    """The outputs an architecture drives: {signal name: actual}; the rest
    are tied off."""

    lines: list[str]  # its statements (instances), before the tie-offs
    driven: set[str]  # the entity's signal names they drive
    declarations: list[str]  # signals and components, before `begin`
    clauses: list[str]  # library and use clauses


def hdl_signals(inst: Instance) -> list[tuple[str, object]]:
    """(name, signal) of every signal of its entity's ports."""
    return [pair for port in hdl_ports(inst) for pair in port.hdl_names()]


def tie_offs(inst: Instance, driven: set[str]) -> list[str]:
    """`<name> <= '0';` for each output nothing drives; 'Z' for an inout."""
    out = []
    for name, sig in hdl_signals(inst):
        if name in driven or sig.direction == "in":
            continue
        value = "'Z'" if sig.direction == "inout" else "'0'"
        if vhdl_type(sig) != "std_logic":
            value = f"(others => {value})"
        out.append(f"  {name} <= {value};")
    return out


def architecture(inst: Instance, drive: Drive, why: str) -> str:
    entity = entity_name(inst.definition)
    lines = [
        "-- Generated from the model every run (the platform register test);",
        "-- do not edit.",
        f"-- {inst.definition}'s platform architecture: {why}",
        "",
        "library ieee;",
        "use ieee.std_logic_1164.all;",
        *drive.clauses,
        "",
        f"architecture {PLATFORM} of {entity} is",
        *drive.declarations,
        "begin",
        "",
        *drive.lines,
        *tie_offs(inst, drive.driven),
        "",
        "end architecture;",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- the parts


def empty_platform(inst: Instance) -> str:
    return architecture(inst, Drive([], set(), [], []), "nothing inside.")


def pass_through_platform(inst: Instance) -> str:
    """Each clock output driven by its first clock input, each reset output
    by its first reset input (inverted if their active levels differ)."""
    lines, driven = [], set()
    for port in hdl_ports(inst):
        source = pass_source(inst, port)
        if source is not None:
            lines.append(f"  {single_name(port)} <= {source};")
            driven.add(single_name(port))
    drive = Drive(lines + [""] if lines else [], driven, [], [])
    why = "its clock and reset inputs passed through."
    return architecture(inst, drive, why)


def pass_source(inst: Instance, port: Port) -> str | None:
    kind = port.declared or port.type
    if "ClockOut" in kind:
        clock = first_port(inst, "Clock")
        return single_name(clock) if clock else None
    if "ResetOut" in kind:
        reset = first_port(inst, "Reset")
        return same_level(reset, port) if reset else None
    return None


def same_level(reset: Port, out: Port) -> str:
    """The reset input, as `out`'s active level wants it."""
    name = single_name(reset)
    wanted = active_level(out) or active_level(reset)
    return name if active_level(reset) == wanted else f"not {name}"


def active_level(port: Port) -> str:
    return str(port.params.get("active", "")).split(".")[-1]


def first_port(inst: Instance, base_type: str) -> Port | None:
    """Its first input port whose type names `base_type` (Clock, Reset)."""
    found = [
        port
        for port in hdl_ports(inst)
        if base_type in (port.declared or port.type) and is_input(port)
    ]
    return found[0] if found else None


def is_input(port: Port) -> bool:
    return all(sig.direction == "in" for sig in port.signals)


def single_name(port: Port) -> str:
    return port.hdl_names()[0][0]


def root_platform(inst: Instance, port: Port) -> tuple[str | None, str | None]:
    """The agent on `port`; None and a problem if it cannot be."""
    clock = first_port(inst, "Clock")
    reset = first_port(inst, "Reset")
    if clock is None or reset is None:
        return None, "it needs a clock and a reset input for the agent"
    names = {sig.name: name for name, sig in port.hdl_names()}
    if set(names) != set(BFM_SIGNALS):
        return None, f"its root {port.name} is not an AXI4-Lite port the agent knows"
    agent = f"{entity_name(inst.definition)}_{port.name}"
    maps = [
        f"      clk => {single_name(clock)},",
        f"      rst => {active_high(reset)},",
    ]
    maps += [f"      {sig} => {names[sig]}," for sig in BFM_SIGNALS]
    maps[-1] = maps[-1].rstrip(",")
    lines = [
        f"  {port.name}_agent : component axil_root_bfm",
        f'    generic map (NAME => "{agent}")',
        "    port map (",
        *maps,
        "    );",
        "",
    ]
    drive = Drive(lines, set(names.values()), bfm_component(), [])
    why = f"the UVM agent {agent} on its root {port.name}."
    return architecture(inst, drive, why), None


def active_high(reset: Port) -> str:
    name = single_name(reset)
    return f"not {name}" if active_level(reset) == "low" else name


def bfm_component() -> list[str]:
    """axil_root_bfm's component (ws/vip/axil_uvm, SystemVerilog)."""
    return [
        "  component axil_root_bfm is",
        "    generic (NAME : string);",
        "    port (",
        "      clk, rst : in std_logic;",
        "      awaddr  : out std_logic_vector(31 downto 0);",
        "      awprot  : out std_logic_vector(2 downto 0);",
        "      awvalid : out std_logic;",
        "      awready : in  std_logic;",
        "      wdata   : out std_logic_vector(31 downto 0);",
        "      wstrb   : out std_logic_vector(3 downto 0);",
        "      wvalid  : out std_logic;",
        "      wready  : in  std_logic;",
        "      bresp   : in  std_logic_vector(1 downto 0);",
        "      bvalid  : in  std_logic;",
        "      bready  : out std_logic;",
        "      araddr  : out std_logic_vector(31 downto 0);",
        "      arprot  : out std_logic_vector(2 downto 0);",
        "      arvalid : out std_logic;",
        "      arready : in  std_logic;",
        "      rdata   : in  std_logic_vector(31 downto 0);",
        "      rresp   : in  std_logic_vector(1 downto 0);",
        "      rvalid  : in  std_logic;",
        "      rready  : out std_logic",
        "    );",
        "  end component;",
    ]


# ---------------------------------------------------------------- a register block

PORT_LINE = re.compile(r"^\s*(\w+)\s*:\s*(in|out)\s+(.+?);?\s*$")
WIDTH = re.compile(r"\((\d+)\s+downto\s+0\)")


def regs_ports(regs_vhdl: str) -> dict[str, tuple[str, str]]:
    """{port: (direction, type)} of the entity in PeakRDL's <entity>_regs.vhd."""
    start = regs_vhdl.index(" port (")
    body = regs_vhdl[start : regs_vhdl.index("end entity", start)]
    found = {}
    for line in body.splitlines():
        match = PORT_LINE.match(line)
        if match:
            found[match[1]] = (match[2], match[3].rstrip(";").strip())
    return found


def regs_platform(
    inst: Instance, bus: Port, regs_vhdl: str
) -> tuple[str | None, str | None]:
    """Only its register block on `bus`; None and a problem if it cannot be."""
    ports = regs_ports(regs_vhdl)
    clock = first_port(inst, "Clock")
    reset = first_port(inst, "Reset")
    reset_name = next((name for name in ports if "rst" in name), None)
    if clock is None or reset is None or reset_name is None:
        return None, "its register block needs its clock and reset inputs"
    signals = {sig.name: name for name, sig in bus.hdl_names()}
    maps = [
        f"      clk => {single_name(clock)},",
        f"      {reset_name} => {single_name(reset)},",
    ]
    for name, (_, kind) in ports.items():
        if not name.startswith("s_axil_"):
            continue
        signal = name.removeprefix("s_axil_")
        if signal not in signals:
            return None, f"its bus port {bus.name} has no {signal} for {name}"
        maps.append(f"      {name} => {actual(signals[signal], kind)},")
    entity = entity_name(inst.definition)
    declarations, extra = hwif_maps(entity, ports)
    maps += extra
    maps[-1] = maps[-1].rstrip(",")
    lines = [
        f"  u_regs : entity work.{entity}_regs",
        "    port map (",
        *maps,
        "    );",
        "",
    ]
    clauses = [f"use work.{entity}_regs_pkg.all;"] if declarations else []
    drive = Drive(lines, set(signals.values()), declarations, clauses)
    why = f"only its register block, {entity}_regs, on {bus.name}."
    return architecture(inst, drive, why), None


def actual(signal: str, kind: str) -> str:
    """The bus signal, sliced to the register block's address width."""
    match = WIDTH.search(kind)
    if match and signal.endswith(("awaddr", "araddr")):
        return f"{signal}({match[1]} downto 0)"
    return signal


def hwif_maps(entity: str, ports: dict) -> tuple[list[str], list[str]]:
    """hwif_out: open. hwif_in: a signal nothing drives (its fields read as
    undefined; the register model treats them as volatile)."""
    declarations, maps = [], []
    if "hwif_in" in ports:
        declarations.append(f"  signal hwif_in : {entity}_regs_in_t;")
        maps.append("      hwif_in => hwif_in,")
    if "hwif_out" in ports:
        maps.append("      hwif_out => open,")
    return declarations, maps


def bus_port(inst: Instance) -> Port | None:
    found = [port for port in inst.ports if port.declared == "Axi4LiteSubordinate"]
    return found[0] if found else None


# ---------------------------------------------------------------- the configuration


def configuration(top: Instance, platform_defs: set[str]) -> str:
    """configuration <top>_platform: `platform` for each part def in
    `platform_defs`, through every container; the rest keep their binding."""
    libraries = sorted(libraries_below(top))
    lines = [
        "-- Generated from the model every run (the platform register test);",
        "-- do not edit.",
        "",
        *(f"library {lib};" for lib in libraries),
        "",
        f"configuration {configuration_name(top)} of {entity_name(top.definition)} is",
        "  for structural",
        *block_lines(top, platform_defs, "    "),
        "  end for;",
        "end configuration;",
        "",
    ]
    return "\n".join(lines)


def libraries_below(inst: Instance) -> set[str]:
    found = set()
    for child in inst.children:
        if library_of(child):
            found.add(library_of(child))
        found |= libraries_below(child)
    return found


def block_lines(inst: Instance, platform_defs: set[str], indent: str) -> list[str]:
    lines = []
    for child in inst.children:
        lines += child_lines(child, platform_defs, indent)
    return lines


def child_lines(child: Instance, platform_defs: set[str], indent: str) -> list[str]:
    lib = library_of(child)
    if lib is None:
        return []
    entity = entity_name(child.definition)
    component = f"{lib}.{component_package_name(child.definition)}.{entity}"
    if child.definition in platform_defs:
        return [
            f"{indent}for u_{child.name} : {component}",
            f"{indent}  use entity {lib}.{entity}({PLATFORM});",
            f"{indent}end for;",
        ]
    inner = block_lines(child, platform_defs, indent + "    ")
    if not inner:
        return []
    return [
        f"{indent}for u_{child.name} : {component}",
        f"{indent}  use entity {lib}.{entity}(structural);",
        f"{indent}  for structural",
        *inner,
        f"{indent}  end for;",
        f"{indent}end for;",
    ]


def write_if_changed(path: Path, text: str) -> None:
    if path.is_file() and path.read_text() == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)

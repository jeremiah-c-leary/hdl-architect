"""hdl_architect.flow.register_model: each address space's UVM register
model, for `ha regs` (the platform test, slice 2; the user, 2026-12-25).

`ha scaffold` writes `<space>_root.rdl` into the gen/regs/ of the container
whose sheet holds the space's root: an addrmap placing everything that root
reaches at its real address. `ha regs` gives it, with every .rdl it names, to
`peakrdl uvm`, into that container's gen/uvm/:

    gen/uvm/<space>_ral_pkg.sv      package <space>_ral_pkg

PeakRDL-uvm owns the register model; this only finds the files. SystemRDL
types must be defined before they are used, so the files go in the order of
the cores that list them: every part's before its container's (the blocks'
own .rdl, then each sheet's crossbars, then the space). An IP's .rdl comes
from the IP's own core.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core.model import Instance
from hdl_architect.flow import scaffold
from hdl_architect.generators.vhdl import entity_name

ROOT_SUFFIX = "_root.rdl"


@dataclass
class RegisterModel:
    """One address space's register model: its files, in compile order."""

    root: Path  # gen/regs/<space>_root.rdl
    rdl: list[Path]  # every .rdl it needs, root last
    out: Path  # gen/uvm/<space>_ral_pkg.sv

    @property
    def top(self) -> str:
        return self.root.name.removesuffix(".rdl")


def register_models(design) -> list[RegisterModel]:
    """One per address space in the design (none before `ha scaffold`)."""
    order = rdl_order(design)
    roots = [path for path in order if path.name.endswith(ROOT_SUFFIX)]
    return [model_of(root, order) for root in roots]


def model_of(root: Path, order: list[Path]) -> RegisterModel:
    space = root.name.removesuffix(ROOT_SUFFIX)
    needed = [path for path in order[: order.index(root)] if is_type(path)]
    out = root.parent.parent / "uvm" / f"{space}_ral_pkg.sv"
    return RegisterModel(root, needed + [root], out)


def is_type(path: Path) -> bool:
    """Every .rdl but another space's root, which nothing places."""
    return not path.name.endswith(ROOT_SUFFIX)


def rdl_order(design) -> list[Path]:
    """Every .rdl the cores list, each once: a part's before its container's."""
    order: list[Path] = []
    for inst in design.top.walk_post():
        for path in core_rdl(design, inst):
            if path not in order:
                order.append(path)
    return order


def core_rdl(design, inst: Instance) -> list[Path]:
    """The .rdl files the core holding `inst` lists, that are there."""
    found = core_of(design, inst)
    if found is None:
        return []
    core_file, core = found
    paths = [(core_file.parent / name).resolve() for name in scaffold.rdl_names(core)]
    return [path for path in paths if path.is_file()]


def core_of(design, inst: Instance) -> tuple[Path, dict] | None:
    """An IP's own core; else the workspace's: its own, or its
    ComponentSubsystem's."""
    if scaffold.is_ip_part(inst, design.settings.ip_paths):
        return scaffold.user_ip_core(inst)
    holder = design.composite_of.get(inst.definition, inst.definition)
    return design.cores.get(f"{design.prefix}:{entity_name(holder)}")


def make_model(tool: str, model: RegisterModel, shown_from: Path) -> list[str]:
    """Run PeakRDL-uvm for one space; its problems, if any."""
    model.out.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(command(tool, model), capture_output=True, text=True)
    if result.returncode != 0:
        said = (result.stderr or result.stdout).strip().splitlines()
        return [f"{model.root.name}: PeakRDL-uvm failed: {' / '.join(said[-3:])}"]
    shown = scaffold.shown_path(model.out, shown_from)
    print(f"{model.top:22} {shown:40} UVM register model")
    return []


def command(tool: str, model: RegisterModel) -> list[str]:
    files = [str(path) for path in model.rdl]
    return [tool, "uvm", *files, "--top", model.top, "-o", str(model.out)]

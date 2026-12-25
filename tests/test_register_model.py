"""`ha regs` writes each address space's UVM register model
(flow/register_model.py; the platform test, slice 2, the user 2026-12-25):
PeakRDL-uvm on the space's <space>_root.rdl and every .rdl it names, in the
order of the cores (a part's before its container's), into the container's
gen/uvm/. The design is test_scaffold_register_maps.py's: one space, cpu."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from hdl_architect.flow import register_vhdl
from hdl_architect.flow.register_model import RegisterModel, command, model_of
from test_scaffold_register_maps import project  # noqa: F401


def needs_peakrdl_uvm() -> None:
    if importlib.util.find_spec("peakrdl_uvm") is None:
        pytest.skip("PeakRDL-uvm is not installed (the regs extra)")


def test_a_space_takes_the_files_before_it_without_other_roots():
    order = [Path(name) for name in ("a.rdl", "x_root.rdl", "xbar.rdl", "cpu_root.rdl")]
    model = model_of(
        Path("gen/regs/cpu_root.rdl"), order[:3] + [Path("gen/regs/cpu_root.rdl")]
    )
    assert model.rdl == [Path("a.rdl"), Path("xbar.rdl"), Path("gen/regs/cpu_root.rdl")]
    assert model.out == Path("gen/uvm/cpu_ral_pkg.sv")
    assert model.top == "cpu_root"


def test_the_command_names_the_space_as_the_top():
    model = RegisterModel(
        Path("r/cpu_root.rdl"),
        [Path("a.rdl"), Path("r/cpu_root.rdl")],
        Path("u/cpu_ral_pkg.sv"),
    )
    assert command("peakrdl", model) == [
        "peakrdl", "uvm", "a.rdl", "r/cpu_root.rdl",
        "--top", "cpu_root", "-o", "u/cpu_ral_pkg.sv",
    ]  # fmt: skip


def test_every_space_gets_its_register_model(project):  # noqa: F811
    """PeakRDL-uvm itself: each register at its address from the root."""
    needs_peakrdl_uvm()
    assert register_vhdl.main(["--config", str(project / "design" / "ha.toml")]) == 0
    model = project / "ws" / "fpga" / "top" / "gen" / "uvm" / "cpu_ral_pkg.sv"
    text = model.read_text()
    assert "package cpu_ral_pkg;" in text
    assert "add_submap(this.m0.default_map, 'h80000000)" in text  # the crossbar
    assert "add_submap(this.b.default_map, 'h1000)" in text  # its second window
    assert "add_submap(this.m1.default_map, 'h90000000)" in text  # c, from the root


def test_the_register_model_is_the_same_every_run(project):  # noqa: F811
    needs_peakrdl_uvm()
    config = ["--config", str(project / "design" / "ha.toml")]
    model = project / "ws" / "fpga" / "top" / "gen" / "uvm" / "cpu_ral_pkg.sv"
    assert register_vhdl.main(config) == 0
    first = model.read_text()
    assert register_vhdl.main(config) == 0
    assert model.read_text() == first

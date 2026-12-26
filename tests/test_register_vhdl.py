"""`ha regs` (flow/register_vhdl.py; decision 19, the user 2026-12-08): each
block's register VHDL, by PeakRDL, from its regs/<entity>.rdl and .args,
into its gen/rtl/. The reset style comes from the model."""

from __future__ import annotations

import importlib.util
from types import SimpleNamespace

import pytest

from hdl_architect.core.model import Port
from hdl_architect.flow import register_vhdl
from hdl_architect.flow.register_vhdl import Block, command, reset_style, style_of
from test_scaffold_register_maps import project  # noqa: F401


@pytest.mark.parametrize(
    "params, style",
    [
        ({"active": "high"}, "rst"),
        ({"active": "Low"}, "rst_n"),
        ({"active": "high", "synchronous": False}, "arst"),
        ({"active": "low", "synchronous": False}, "arst_n"),
        ({"active": "low", "synchronous": True}, "rst_n"),
    ],
)
def test_the_reset_style_from_the_ports_attributes(params, style):
    assert style_of(params) == style


def holder(name, active=None):
    params = {"active": active} if active else {}
    port = Port("rst", "ResetOut", True, params=params, declared="ResetIn")
    return SimpleNamespace(definition=name, ports=[port])


def test_a_reset_port_that_does_not_say_its_polarity_is_not_guessed():
    """The user, 2026-12-08: every reset port says its polarity."""
    assert reset_style(holder("Regs", "low")) == "rst_n"
    assert reset_style(holder("Regs")) is None


def test_the_designers_options_come_after_the_reset(tmp_path):
    """So the .args may override the reset style too."""
    rdl = tmp_path / "leaf.rdl"
    rdl.write_text("")
    rdl.with_suffix(".args").write_text("--cpuif apb4-flat\n")
    block = Block(holder("Leaf"), rdl, tmp_path / "gen" / "rtl", "rst_n")
    line = command("peakrdl", block)
    assert line.index("--default-reset") < line.index("-f")
    assert line[-1] == str(rdl.with_suffix(".args"))


def test_every_block_gets_its_register_vhdl(project):  # noqa: F811
    """PeakRDL itself, when installed: the files each core lists."""
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")
    config = str(project / "design" / "ha.toml")
    assert register_vhdl.main(["--config", config]) == 0
    regs = project / "ws" / "components" / "leaf" / "gen" / "rtl" / "leaf_regs.vhd"
    assert "rst_n : in std_logic" in regs.read_text()  # from its reset port
    for name in ("leaf", "other"):
        gen = project / "ws" / "components" / name / "gen" / "rtl"
        for file in ("reg_utils.vhd", f"{name}_regs_pkg.vhd", f"{name}_regs.vhd"):
            assert (gen / file).is_file()


def test_a_wrapped_ips_registers_are_its_own():
    """The user, 2026-12-09: a VendorIp's or UserIp's .rdl describes register
    logic the IP already has; PeakRDL never makes it."""
    for kind in ("VendorIp", "UserIp"):
        inst = SimpleNamespace(is_a=lambda name, kind=kind: name == kind)
        assert register_vhdl.block_of(None, inst) is None


def test_the_window_is_the_address_width_before_the_designers_options(tmp_path):
    """The sensor hub trial (2026-12-24): PeakRDL otherwise decodes only the
    bits its registers need, and the rest of the window aliases onto them."""
    rdl = tmp_path / "leaf.rdl"
    rdl.write_text("")
    rdl.with_suffix(".args").write_text("--cpuif apb4-flat\n")
    block = Block(holder("Leaf"), rdl, tmp_path / "gen" / "rtl", "rst_n", 12)
    line = command("peakrdl", block)
    assert line[line.index("--addr-width") + 1] == "12"
    assert line.index("--addr-width") < line.index("-f")


def test_no_window_no_address_width(tmp_path):
    block = Block(holder("Leaf"), tmp_path / "leaf.rdl", tmp_path, "rst_n")
    assert "--addr-width" not in command("peakrdl", block)


def a_design(sizes: dict) -> SimpleNamespace:
    return SimpleNamespace(window_sizes=sizes)


def test_one_window_size_sets_the_address_bits(tmp_path):
    block = Block(holder("Leaf"), tmp_path / "leaf.rdl", tmp_path, "rst_n")
    assert register_vhdl.set_address_bits(a_design({"Leaf": {0x100}}), block) == []
    assert block.address_bits == 8


def test_windows_of_different_sizes_are_reported(tmp_path):
    """Its register VHDL is one file: it can have only one address width."""
    block = Block(holder("Leaf"), tmp_path / "leaf.rdl", tmp_path, "rst_n")
    design = a_design({"Leaf": {0x100, 0x1000}})
    problems = register_vhdl.set_address_bits(design, block)
    assert problems == [
        "Leaf: its windows differ in size (0x100, 0x1000), so its address "
        "width is left to PeakRDL (it may alias)"
    ]
    assert block.address_bits is None


def test_each_block_decodes_its_whole_window(project):  # noqa: F811
    """PeakRDL itself, when installed: Leaf's windows are 4 KiB (12 bits);
    Other is reached straight from a root, so PeakRDL sizes it (3 bits)."""
    if importlib.util.find_spec("peakrdl_regblock_vhdl") is None:
        pytest.skip("PeakRDL's regblock-vhdl is not installed (the regs extra)")
    assert register_vhdl.main(["--config", str(project / "design" / "ha.toml")]) == 0
    components = project / "ws" / "components"
    leaf = (components / "leaf" / "gen" / "rtl" / "leaf_regs.vhd").read_text()
    other = (components / "other" / "gen" / "rtl" / "other_regs.vhd").read_text()
    assert "s_axil_awaddr : in std_logic_vector(11 downto 0)" in leaf
    assert "s_axil_awaddr : in std_logic_vector(2 downto 0)" in other

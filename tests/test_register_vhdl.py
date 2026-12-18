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

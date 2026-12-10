"""A clocked process per clock input in a new leaf's architecture (the user,
2026-12-10): its form follows the reset paired with the clock (synchronous),
else an unpaired one (asynchronous), else none; `active` gives the level."""

import shutil
import subprocess

import pytest

from hdl_architect.core.model import Port, Signal
from hdl_architect.generators.vhdl import clock_processes


def clock(name="clk", direction="in"):
    return Port(name, "ClockOut", direction == "in", [Signal("clk", direction, None)])


def reset(name="rst", **params):
    return Port(name, "ResetOut", True, [Signal("rst", "in", None)], dict(params))


def test_a_reset_paired_with_the_clock_gives_the_synchronous_form():
    text = "\n".join(clock_processes([clock(), reset(clock_port="clk")]))
    assert "clk_process : process (clk)\n" in text
    assert "    if rising_edge(clk) then\n      if rst = '1' then" in text
    assert "(synchronous, active high; the model doesn't say, so high)" in text


def test_an_unpaired_reset_gives_the_asynchronous_form():
    text = "\n".join(clock_processes([clock(), reset(synchronous=False)]))
    assert "clk_process : process (clk, rst)" in text
    assert "    if rst = '1' then\n      -- TODO: reset values\n    elsif" in text
    assert "(asynchronous, active high;" in text


def test_said_to_be_asynchronous_though_paired():
    text = "\n".join(
        clock_processes([clock(), reset(clock_port="clk", synchronous=False)])
    )
    assert "process (clk, rst)" in text


def test_active_low_tests_0_whatever_its_case():
    text = "\n".join(clock_processes([clock(), reset(clock_port="clk", active="Low")]))
    assert "if rst = '0' then" in text
    assert "(synchronous, active low)." in text


def test_no_reset_gives_a_plain_clocked_process():
    text = "\n".join(clock_processes([clock()]))
    assert "-- clk: no reset." in text
    assert "if rising_edge(clk) then\n      -- TODO: logic" in text


def test_one_process_per_clock_input_none_for_a_clock_output():
    ports = [
        clock("clk_a"),
        clock("clk_b"),
        clock("clk_gen", "out"),
        reset("rst_a", clock_port="clk_a"),
        reset("rst_b", clock_port="clk_b"),
    ]
    text = "\n".join(clock_processes(ports))
    assert "clk_a_process" in text and "if rst_a = '1'" in text
    assert "clk_b_process" in text and "if rst_b = '1'" in text
    assert "clk_gen_process" not in text


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="GHDL is not installed")
def test_ghdl_analyses_each_form(tmp_path):
    ports = [
        clock("clk_s"),
        clock("clk_a"),
        clock("clk_n"),
        reset("rst_s", clock_port="clk_s", active="low"),
        reset("rst_a", synchronous=False),
    ]
    vhdl = tmp_path / "leaf.vhd"
    vhdl.write_text(
        "\n".join(
            [
                "library ieee;",
                "use ieee.std_logic_1164.all;",
                "entity leaf is",
                "  port (clk_s, clk_a, clk_n, rst_s, rst_a : in std_logic);",
                "end entity leaf;",
                "architecture rtl of leaf is",
                "begin",
                *clock_processes(ports),
                "end architecture rtl;",
                "",
            ]
        )
    )
    run = subprocess.run(
        ["ghdl", "-a", "--std=08", f"--workdir={tmp_path}", str(vhdl)],
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr

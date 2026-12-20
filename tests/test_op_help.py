"""`ha op NAME --help` (core/op_help.py): every written help names exactly
the operation's arguments, and its example uses them; refusals point to it.
The agent trials (2026-12-13) guessed every argument shape."""

import json
import shlex

import pytest

from hdl_architect.cli import DEFAULTS_TO_TOP
from hdl_architect.cli import main as ha
from hdl_architect.core import op_help, ops
from hdl_architect.core.new_design import create_design

WRITTEN = sorted(op_help.HELP)


@pytest.mark.parametrize("name", WRITTEN)
def test_a_written_help_names_exactly_the_operation_s_arguments(name):
    _, required, optional = ops.operations()[name]
    written = [argument.name for argument in op_help.HELP[name].arguments]
    assert sorted(written) == sorted(required + optional)


@pytest.mark.parametrize("name", WRITTEN)
def test_a_written_example_runs_that_operation_with_its_arguments(name):
    _, required, optional = ops.operations()[name]
    words = shlex.split(op_help.HELP[name].example)
    assert words[:3] == ["ha", "op", name]
    keys = [word.partition("=")[0] for word in words[3:]]
    assert set(keys) <= set(required + optional)
    assert set(required) - set(DEFAULTS_TO_TOP) <= set(keys)


def test_op_help_explains_one_operation(capsys):
    assert ha(["op", "set_windows", "--help"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: ha op set_windows sheet=SHEET windows=JSON\n")
    assert '"ends": [A, B], "base": N, "size": N' in out
    assert "Example:\n  ha op set_windows sheet=" in out


def test_an_operation_without_written_help_still_shows_its_arguments(capsys):
    unwritten = sorted(set(ops.operations()) - set(op_help.HELP))[0]
    assert ha(["op", unwritten, "-h"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"usage: ha op {unwritten} ")
    assert f"No help is written for {unwritten} yet" in out


def test_help_for_an_unknown_operation_is_an_error(capsys):
    assert ha(["op", "no_such_op", "--help"]) == 2
    assert "no operation 'no_such_op'" in capsys.readouterr().err


def test_the_list_gives_each_written_operation_s_summary(capsys):
    assert ha(["op", "--list"]) == 0
    out = capsys.readouterr().out
    assert op_help.HELP["set_windows"].summary in out
    assert "ha op NAME --help" in out


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, "OhFpga")
    return str(tmp_path / "sysml")


def test_a_refused_argument_points_to_the_help(design, capsys):
    argv = ["op", "set_windows", "sheet=OhFpga", 'windows=[{"part": "A"}]']
    assert ha(argv + ["--path", design]) == 1
    assert capsys.readouterr().err.rstrip().endswith("(ha op set_windows --help)")


def test_a_misshapen_argument_is_refused_not_a_traceback(design, capsys):
    """signals must be a list; a number reached the operation's code and
    ended in a Python traceback (TypeError)."""
    argv = ["op", "add_interface", "top=OhFpga", "family=F", "driver=D"]
    assert ha(argv + ["mirror=M", "signals=5", "--path", design]) == 1
    err = capsys.readouterr().err
    assert err.startswith("refused (bad_request): add_interface: an argument")
    assert "(ha op add_interface --help)" in err


def test_connect_refuses_a_clock_and_names_the_op_that_joins_it(tmp_path, capsys):
    """The button LED trial (2026-12-19): the refusal did not say what to use."""
    create_design(tmp_path, "Board", "XC7A35T")
    path = ["--path", str(tmp_path / "sysml")]
    assert ha(["add-port", "Board.clk", "--type", "ClockIn", *path]) == 0
    assert ha(["add-part-def", "Osc", "--kind", "HwPart", "--top", "Board", *path]) == 0
    assert ha(["add-port", "Osc.OUT", "--type", "ClockOut", *path]) == 0
    assert ha(["add-part-usage", "BoardSystem.OSC", "--def", "Osc", *path]) == 0
    capsys.readouterr()
    wire = ["connect", "--sheet", "BoardSystem", "FPGA.clk", "OSC.OUT"]
    assert ha([*wire, *path]) == 1
    refusal = capsys.readouterr().err
    assert "ha op assign_net sheet=BoardSystem end=FPGA.clk source=OSC.OUT" in refusal


def board_with_an_oscillator(tmp_path) -> list[str]:
    create_design(tmp_path, "Board", "XC7A35T")
    path = ["--path", str(tmp_path / "sysml")]
    assert ha(["add-part-def", "Osc", "--kind", "HwPart", "--top", "Board", *path]) == 0
    assert ha(["add-port", "Osc.OUT", "--type", "ClockOut", *path]) == 0
    assert ha(["add-part-usage", "BoardSystem.OSC", "--def", "Osc", *path]) == 0
    return path


def test_connect_new_to_a_clock_says_to_add_the_port_first(tmp_path, capsys):
    """The button LED trial (2026-12-20): the suggested assign_net named the
    new port, which did not exist; the refusal now adds it first, and the
    two commands it names work as given."""
    path = board_with_an_oscillator(tmp_path)
    capsys.readouterr()
    a = json.dumps({"new": "FPGA", "name": "clk100"})
    wire = ["op", "connect_new", "sheet=BoardSystem", f"a={a}", "b=OSC.OUT"]
    assert ha([*wire, *path]) == 1
    refusal = capsys.readouterr().err
    first = "ha op new_port def=Board name=clk100 type=ClockIn"
    then = "ha op assign_net sheet=BoardSystem end=FPGA.clk100 source=OSC.OUT"
    assert first in refusal and then in refusal
    assert ha([*first.split()[1:], *path]) == 0
    assert ha([*then.split()[1:], *path]) == 0


def test_a_reset_given_its_clocking_gets_no_pairing_note(tmp_path, capsys):
    """The button LED trial (2026-12-20): synchronous=false was noted back."""
    create_design(tmp_path, "Board", "XC7A35T")
    path = ["--path", str(tmp_path / "sysml")]
    assert ha(["op", "add_part", "sheet=Board", "name=SYNC", "kind=Rtl", *path]) == 0
    settings = json.dumps({"synchronous": False})
    new = ["op", "new_port", "def=SYNC", "name=rst_n", "type=ResetIn"]
    capsys.readouterr()
    assert ha([*new, f"settings={settings}", *path]) == 0
    assert "Reset style" not in capsys.readouterr().out


def test_ha_check_alone_reads_ha_toml(tmp_path, monkeypatch, capsys):
    """The button LED trial (2026-12-20): `ha check` asked for --path."""
    create_design(tmp_path, "Board", "XC7A35T")
    monkeypatch.chdir(tmp_path)
    assert ha(["check"]) == 0
    assert "model ok" in capsys.readouterr().out


def test_set_synchronous_to_has_help(capsys):
    """The button LED trial (2026-12-20, D3)."""
    assert ha(["op", "set_synchronous_to", "--help"]) == 0
    out = capsys.readouterr().out
    assert "asynchronous" in out and "ha op set_synchronous_to def=" in out


# The ops the button LED trial's agent found without help (2026-12-20, I4,
# I6, I7).
TRIAL_OPS = (
    "add_clock_group",
    "set_clock_group",
    "set_clock_group_doc",
    "set_cdc_review",
    "set_port_mitigation",
    "set_clock_domain_crossing",
    "add_part_action",
    "set_action_properties",
    "allocate_requirement",
    "remove_requirement_allocation",
)


@pytest.mark.parametrize("name", TRIAL_OPS)
def test_the_trial_s_operations_have_written_help(name):
    assert name in op_help.HELP


def test_top_defaults_to_the_design_s_top(tmp_path, monkeypatch, capsys):
    """allocate_requirement and others took no default top, though sheet
    has one (the trial's agent: "missing top")."""
    create_design(tmp_path, "Board", "XC7A35T")
    monkeypatch.chdir(tmp_path)  # its ha.toml names the top
    assert ha(["op", "allocate_requirement", "requirement=R1", "to=X"]) == 1
    err = capsys.readouterr().err
    assert "missing top" not in err and "no requirement R1" in err


def test_a_leaf_s_new_reset_asks_for_its_reset_style(tmp_path, capsys):
    """The note called a new reset asynchronous, and reset_002 then said it
    had no Reset style yet (the trial, I3)."""
    create_design(tmp_path, "Board", "XC7A35T")
    path = ["--path", str(tmp_path / "sysml")]
    assert ha(["op", "add_part", "sheet=Board", "name=SYNC", "kind=Rtl", *path]) == 0
    capsys.readouterr()
    new_reset = ["op", "new_port", "def=SYNC", "name=rst", "type=ResetIn"]
    assert ha([*new_reset, *path]) == 0
    out = capsys.readouterr().out
    assert "SYNC.rst has no Reset style yet" in out and "asynchronous;" not in out
    on_the_fpga = ["op", "new_port", "def=Board", "name=rst", "type=ResetIn"]
    assert ha([*on_the_fpga, *path]) == 0
    assert "Reset style" not in capsys.readouterr().out


def test_a_new_scenario_names_the_package_it_is_filed_in(tmp_path, monkeypatch, capsys):
    """add_action named two packages for one action def (the trial, I5)."""
    create_design(tmp_path, "Board", "XC7A35T")
    monkeypatch.chdir(tmp_path)
    assert ha(["op", "add_action", "name=Power up"]) == 0
    out = capsys.readouterr().out
    assert "[ADDED]   package BoardScenarios" in out
    assert "New action def Power_up in package BoardSys::BoardScenarios." in out
    assert "in package BoardSys." not in out

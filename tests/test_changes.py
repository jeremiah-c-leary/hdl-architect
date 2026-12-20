"""What a command changed, as classified lines (core/changes.py; the user,
2026-12-13, after two agent trials: "agents would like feedback on what is
happening after they give a command"; "The agent shouldn't be surprised").

Each command prints one [ADDED] / [CHANGED] / [REMOVED] line per element it
changed, [OPEN] for ports it left unconnected, [NOTE] for the operation's
notes; an automatic choice says why and how to change it. --json gives the
same entries.
"""

import json
import shutil
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core import changes

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "dac_body"


@pytest.fixture
def design(tmp_path, monkeypatch) -> Path:
    shutil.copytree(FIXTURE, tmp_path / "dac")
    monkeypatch.chdir(tmp_path / "dac")
    return tmp_path / "dac"


def run(capsys, *argv) -> list[str]:
    """The lines a command printed, without the `wrote` line; guessing as
    HA 2 does (--automatic), so the automatic choices are shown."""
    assert ha([*argv, "--automatic"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1].startswith("wrote ")
    return lines[:-1]


def add_block(capsys, sheet_part="DacFpga.TEMP_MON", def_name="TEMPMON"):
    """A part def of kind Rtl and one part usage of it (two commands)."""
    made = run(capsys, "add-part-def", def_name, "--kind", "Rtl")
    used = run(capsys, "add-part-usage", sheet_part, "--def", def_name)
    return made, used


def test_add_part_def_and_usage_say_what_they_made_and_chose(design, capsys):
    made, used = add_block(capsys)
    reason = "(automatic: every new block starts with a clock and a reset)"
    assert made == [
        "[ADDED]   part def TEMPMON :> Rtl",
        f"[ADDED]   port TEMPMON.clk : ClockIn  {reason}",
        "          to change it: ha delete-port TEMPMON.clk",
        f"[ADDED]   port TEMPMON.rst : ResetIn  (clock_port = clk)  {reason}",
        "          to change it: ha delete-port TEMPMON.rst",
    ]
    assert used == [
        "[ADDED]   part DacFpga.TEMP_MON : TEMPMON",
        "[OPEN]    TEMP_MON.clk, TEMP_MON.rst are not connected  (in DacFpga)",
    ]


def test_a_new_port_says_its_clock_was_chosen(design, capsys):
    add_block(capsys)
    lines = run(capsys, "add-port", "TEMPMON.alarm", "--type", "BitOut")
    # the clock marking's metadata def is imported: a change, so a line
    assert lines[0] == "[ADDED]   import PartMetadata::*  (in DacSys)"
    assert lines[1:4] == [
        "[ADDED]   port TEMPMON.alarm : BitOut",
        "[ADDED]   @SynchronousTo on TEMPMON.alarm  (clock = clk)  "
        "(automatic: clk is TEMPMON's only clock)",
        "          to change it: ha op set_synchronous_to def=TEMPMON port=alarm "
        "clock=null (asynchronous), or clock=<another clock port>",
    ]
    assert lines[4].startswith("[OPEN]    TEMP_MON.clk, TEMP_MON.rst, TEMP_MON.alarm")


def test_json_carries_the_same_entries(design, capsys):
    assert (
        ha(["add-part-def", "TEMPMON", "--kind", "Rtl", "--json", "--automatic"]) == 0
    )
    printed = json.loads(capsys.readouterr().out)
    clock = printed["changes"][1]
    assert clock == {
        "change": "added",
        "element": "port",
        "ref": "TEMPMON.clk",
        "text": "port TEMPMON.clk : ClockIn",
        "automatic": True,
        "reason": "every new block starts with a clock and a reset",
        "howToChange": "ha delete-port TEMPMON.clk",
    }
    argv = ["add-part-usage", "DacFpga.TEMP_MON", "--def", "TEMPMON", "--json"]
    assert ha(argv) == 0
    assert json.loads(capsys.readouterr().out)["open"][0]["ports"] == ["clk", "rst"]
    assert len(printed["wrote"]) == 1


def test_a_rename_is_one_change_and_its_wire_follows(design, capsys):
    lines = run(capsys, "rename-port", "DacController.dac_spi", "spi")
    assert lines == [
        "[CHANGED] port DacController.spi : Spi4WireController  "
        "(renamed: dac_spi → spi)",
        "[CHANGED] bind dac_spi = DAC_CTRL.spi  (in DacFpga)  "
        "(ends: dac_spi, DAC_CTRL.dac_spi → dac_spi, DAC_CTRL.spi)",
    ]


def test_deleting_a_part_lists_what_went(design, capsys):
    lines = run(capsys, "delete-part", "DacFpga.DAC_CTRL")
    assert lines[0] == "[REMOVED] part DacFpga.DAC_CTRL : DacController"
    assert "[REMOVED] bind prepare_tune = DAC_CTRL.prepare_tune  (in DacFpga)" in lines
    assert lines[-1] == "[NOTE]    Removed 4 wire(s) to DAC_CTRL."


def test_a_refusal_changes_nothing_and_says_why(design, capsys):
    assert ha(["delete-part", "DacFpga.NOPE", "--json"]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["refused"]["code"] == "not_found"


def test_a_window_shows_its_addresses():
    sheet = {
        "name": "Top",
        "connections": [{"ends": ["xbar.a", "b.regs"]}],
    }
    before = {"f": {"package": {"name": "P", "partDefs": [sheet]}}}
    after = json.loads(json.dumps(before))
    window = {"name": "window", "type": "AddressWindow"}
    window["redefines"] = {"base": 0x1000, "size": 0x1000}
    after["f"]["package"]["partDefs"][0]["connections"][0]["attributes"] = [window]
    made = changes.report(before, after, ([], []))
    assert changes.as_lines(made) == [
        "[ADDED]   window on xbar.a ↔ b.regs  (in Top): 0x1000–0x1FFF (4 KiB)"
    ]


def test_nothing_changed_prints_no_lines():
    docs = {"f": {"package": {"name": "P", "comments": [{"body": "a"}]}}}
    made = changes.report(docs, json.loads(json.dumps(docs)), ([], []))
    assert changes.as_lines(made) == []


def test_a_boolean_is_shown_as_sysml_writes_it():
    """The button LED trial (2026-12-20): `synchronous = False`."""
    from hdl_architect.core.changes import shown

    assert shown(True) == "true" and shown(False) == "false"


def test_an_enum_value_change_names_its_setting():
    """The button LED trial (2026-12-20, D4): `expr: none → ActiveLevel::low`."""
    from hdl_architect.core.changes import field_changes

    before = {"redefines": {}}
    after = {"redefines": {"active": {"expr": "ActiveLevel::low"}}}
    assert field_changes(before, after) == ["active: none → ActiveLevel::low"]


def test_the_commands_guess_nothing_unless_asked(tmp_path, monkeypatch, capsys):
    """The user, 2026-12-20: the agent kept undoing the guesses (a reset
    synchronizer's rst paired with clk, its input made synchronous). The ha
    commands make none by default; --automatic guesses as HA 2 does."""
    from hdl_architect.core.new_design import create_design

    create_design(tmp_path, "GuessFpga")
    monkeypatch.chdir(tmp_path)
    capsys.readouterr()
    assert ha(["add-part-def", "Bare", "--kind", "Rtl", "--top", "GuessFpga"]) == 0
    assert "Bare.clk" not in capsys.readouterr().out
    assert ha(["add-port", "Bare.clk", "--type", "ClockIn"]) == 0
    assert ha(["add-port", "Bare.din", "--type", "BitIn"]) == 0
    assert "automatic" not in capsys.readouterr().out  # no only-clock guess
    guess = ["add-part-def", "Ready", "--kind", "Rtl", "--top", "GuessFpga"]
    assert ha([*guess, "--automatic"]) == 0
    assert "port Ready.clk : ClockIn  (automatic" in capsys.readouterr().out

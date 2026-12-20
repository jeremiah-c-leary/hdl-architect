"""BitsOut and BitsIn (the library's Discrete family, 2026-12-13): a group
of signals that belong together is one port with a `bits` setting; signals
that are independent stay one BitOut or BitIn each (the user's rule)."""

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import check_model, load_ir
from hdl_architect.core.new_design import create_design
from hdl_architect.generators.vhdl import skeleton


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, "VdFpga")
    sysml = str(tmp_path / "sysml")
    commands = [
        ["op", "new_port", "def=VdFpga", "name=alarms", "type=BitsIn"],
        ["add-part-def", "ALARMBANK", "--kind", "Rtl", "--top", "VdFpga"],
        ["add-part-usage", "VdFpga.ALARM_BANK", "--def", "ALARMBANK"],
        ["op", "new_port", "def=ALARMBANK", "name=alarms", "type=BitsIn"],
        ["op", "new_port", "def=ALARMBANK", "name=enables", "type=BitsOut"],
        ["connect", "--sheet", "VdFpga", "alarms", "ALARM_BANK.alarms"],
    ]
    settings = {"alarms": '{"bits": 8}', "enables": '{"bits": 4}'}
    for argv in commands:
        named = [word for word in argv if word.startswith("name=")]
        if named:
            argv = argv + [f"settings={settings[named[0][5:]]}"]
        assert ha(argv + ["--path", sysml]) == 0
    return tmp_path


def signal_of(ports, name):
    port = next(port for port in ports if port.name == name)
    return port.signals[0]


def test_a_vector_port_is_one_signal_as_wide_as_its_bits(design):
    check_model([design])
    top = load_ir([design], "VdFpga")
    block = top.children[0]
    assert signal_of(top.ports, "alarms").width == 8
    assert signal_of(block.ports, "alarms").direction == "in"
    assert (signal_of(block.ports, "enables").width) == 4
    assert signal_of(block.ports, "enables").direction == "out"


def test_its_hdl_is_a_std_logic_vector(design):
    text = "\n".join(skeleton(load_ir([design], "VdFpga").children[0]))
    assert "alarms  : in    std_logic_vector(7 downto 0)" in text
    assert "enables : out   std_logic_vector(3 downto 0)" in text


def test_the_vectors_are_listed_in_the_discrete_family(design, capsys):
    capsys.readouterr()
    assert ha(["add-port", "--list", "--path", str(design / "sysml")]) == 0
    discrete = capsys.readouterr().out.split("\nDiscrete  ")[1].split("\n\n")[0]
    roles = [line for line in discrete.splitlines()[1:] if line[2] != " "]
    assert [line.split()[0] for line in roles] == [
        "BitOut",
        "BitIn",
        "BitsOut",
        "BitsIn",
    ]

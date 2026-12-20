"""Trial 6 (2026-12-13): connect_new gave a new block port the pin's
interface (BitsIn) but not its settings (bits = 8); ha check said "model
ok" and ha ir failed without naming the port."""

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import ModelError, check_model, load_ir
from hdl_architect.core.new_design import create_design


@pytest.fixture
def sysml(tmp_path):
    create_design(tmp_path, "CnFpga")
    path = str(tmp_path / "sysml")
    commands = [
        ["op", "new_port", "def=CnFpga", "name=alarm", "type=BitsIn"],
        ["add-part-def", "DiscreteIo", "--kind", "Rtl", "--top", "CnFpga"],
        ["add-part-usage", "CnFpga.DIO", "--def", "DiscreteIo"],
    ]
    commands[0].append('settings={"bits": 8}')
    for argv in commands:
        assert ha(argv + ["--path", path]) == 0
    return path


def connect_new_pin(sysml):
    argv = ["op", "connect_new", "sheet=CnFpga", "a=alarm"]
    return ha(argv + ['b={"new": "DIO", "name": "alarm"}', "--path", sysml])


def test_the_new_port_takes_the_pin_s_settings(sysml, tmp_path, capsys):
    capsys.readouterr()
    assert connect_new_pin(sysml) == 0
    out = capsys.readouterr().out
    assert (
        "[ADDED]   port DiscreteIo.alarm : BitsIn  (bits = 8)  "
        "(automatic: bits = 8, as the port it is wired to)"
    ) in out
    check_model([tmp_path])
    block = load_ir([tmp_path], "CnFpga").children[0]
    alarm = next(port for port in block.ports if port.name == "alarm")
    assert alarm.signals[0].width == 8


def test_check_names_a_vector_port_without_its_size(sysml, tmp_path):
    argv = ["op", "new_port", "def=DiscreteIo", "name=enable", "type=BitsOut"]
    assert ha(argv + ["--path", sysml]) == 0
    with pytest.raises(ModelError, match="DiscreteIo.enable: bits has no value"):
        check_model([tmp_path])
    with pytest.raises(ModelError, match="enable: bits has no value"):
        load_ir([tmp_path], "CnFpga")


def test_an_enum_setting_is_noted_as_its_literal(tmp_path, capsys):
    """The button LED trial (2026-12-20): the note showed a raw dict,
    active = {'expr': 'ActiveLevel::high'}."""
    create_design(tmp_path, "CnFpga")
    path = ["--path", str(tmp_path / "sysml")]
    commands = [
        ["op", "new_port", "def=CnFpga", "name=btn", "type=BitIn"],
        ["add-part-def", "Debounce", "--kind", "Rtl", "--top", "CnFpga"],
        ["add-part-usage", "CnFpga.DB", "--def", "Debounce"],
    ]
    commands[0].append('settings={"active": "high"}')
    for argv in commands:
        assert ha(argv + path) == 0
    capsys.readouterr()
    argv = ["op", "connect_new", "sheet=CnFpga", "a=btn"]
    assert ha(argv + ['b={"new": "DB", "name": "btn"}', *path]) == 0
    out = capsys.readouterr().out
    assert "automatic: active = ActiveLevel::high, as the port" in out
    assert "{'expr'" not in out

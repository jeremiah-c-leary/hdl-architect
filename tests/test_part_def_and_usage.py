"""ha add-part-def and ha add-part-usage (the user, 2026-12-13): a part def
and each part usage of it are separate steps, as in SysML, so identical
blocks are one def; add-part-usage has no --kind. Trial 5 made four ADC
part defs with the old one-step add-part."""

import json

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import check_model, load_ir
from hdl_architect.core.new_design import create_design


@pytest.fixture
def sysml(tmp_path):
    create_design(tmp_path, "SpFpga")
    return str(tmp_path / "sysml")


def test_one_part_def_and_four_part_usages(sysml, tmp_path):
    assert (
        ha(
            [
                "add-part-def",
                "AdcSpi",
                "--kind",
                "Rtl",
                "--top",
                "SpFpga",
                "--path",
                sysml,
            ]
        )
        == 0
    )
    for index in range(4):
        usage = ["add-part-usage", f"SpFpga.ADC{index}", "--def", "AdcSpi"]
        assert ha(usage + ["--path", sysml]) == 0
    check_model([tmp_path])
    top = load_ir([tmp_path], "SpFpga")
    assert [child.definition for child in top.children] == ["AdcSpi"] * 4
    package = json.loads((tmp_path / "sysml" / "sp_fpga.json").read_text())
    names = [d["name"] for d in package["package"]["partDefs"]]
    assert names == ["SpFpga", "SpFpgaSystem", "AdcSpi"]


def test_a_part_def_name_already_taken_is_refused(sysml, capsys):
    assert (
        ha(
            [
                "add-part-def",
                "AdcSpi",
                "--kind",
                "Rtl",
                "--top",
                "SpFpga",
                "--path",
                sysml,
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        ha(
            [
                "add-part-def",
                "AdcSpi",
                "--kind",
                "Rtl",
                "--top",
                "SpFpga",
                "--path",
                sysml,
            ]
        )
        == 1
    )
    assert "already a definition named AdcSpi" in capsys.readouterr().err


def test_an_unknown_kind_is_refused_and_names_the_list(sysml, capsys):
    assert (
        ha(
            [
                "add-part-def",
                "AdcSpi",
                "--kind",
                "Rlt",
                "--top",
                "SpFpga",
                "--path",
                sysml,
            ]
        )
        == 1
    )
    assert "(ha add-part-def --list)" in capsys.readouterr().err


def test_a_part_usage_takes_no_kind(sysml):
    usage = ["add-part-usage", "SpFpga.ADC0", "--kind", "Rtl", "--path", sysml]
    with pytest.raises(SystemExit):
        ha(usage)


def test_the_old_add_part_names_the_two_commands(capsys):
    assert ha(["add-part", "SpFpga.ADC0", "--kind", "Rtl"]) == 2
    err = capsys.readouterr().err
    assert "ha add-part-def NAME --kind K" in err
    assert "ha add-part-usage SHEET.PART --def NAME" in err

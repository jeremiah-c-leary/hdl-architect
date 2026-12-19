"""The standard library's device families (AMD Artix-7 and Zynq UltraScale+),
and choosing a first device when the library has more than one family."""

from __future__ import annotations

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import ModelError
from hdl_architect.core.new_design import create_design
from hdl_architect.core.resources import device_fits, family_comparisons
from hdl_architect.editor.server import Store

TOP = "BuildIdFpga"

# AMD DS180 v2.6.1, Table 4: slices (4 LUTs, 8 flip-flops each, note 1),
# DSP48E1 slices, 36 Kb block RAMs, GTPs; checked again here
DS180 = {
    "XC7A12T": (2000, 40, 20, 2),
    "XC7A35T": (5200, 90, 50, 4),
    "XC7A100T": (15850, 240, 135, 8),
    "XC7A200T": (33650, 740, 365, 16),
}


def expected_capacity(slices, dsp, bram, gtp) -> dict:
    return {
        "lut": slices * 4,
        "ff": slices * 8,
        "bram36": bram,
        "dsp48": dsp,
        "gtp": gtp,
    }


def test_the_artix7_devices_have_the_data_sheet_s_capacity(tmp_path):
    create_design(tmp_path, TOP, "XC7A35T")
    report, fits = device_fits([tmp_path], TOP)
    assert report.target.family == "Artix7Resources"
    assert [fit.device for fit in fits][0] == "XC7A12T"
    assert len(fits) == 8
    capacity = {fit.device: fit.capacity for fit in fits}
    for device, counts in DS180.items():
        assert capacity[device] == expected_capacity(*counts), device


def test_with_no_target_every_family_is_compared_by_vendor(tmp_path):
    create_design(tmp_path, TOP)
    comparisons = family_comparisons([tmp_path], TOP)
    families = [(c.vendor, c.report.target.family) for c in comparisons]
    assert families == [
        ("AMD", "Artix7Resources"),
        ("AMD", "ZynqUltraScalePlusResources"),
    ]
    assert all(c.report.target.device == "" for c in comparisons)
    with pytest.raises(ModelError, match="2 device families"):
        device_fits([tmp_path], TOP)


def test_the_server_sends_each_family_with_its_own_resources(tmp_path):
    create_design(tmp_path, TOP)
    sent = Store([tmp_path]).devices(TOP)
    assert sent["target"] == ""
    artix, zynq = sent["families"]
    assert (artix["vendor"], artix["family"]) == ("AMD", "Artix7")
    assert artix["resourceNames"] == ["lut", "ff", "bram36", "dsp48", "gtp"]
    assert artix["smallestFit"] == "XC7A12T"
    assert zynq["family"] == "ZynqUltraScalePlus"
    assert len(zynq["devices"]) == 25


def test_with_a_target_every_family_is_sent_and_the_target_s_marked(tmp_path):
    """So that HA 2 can change the family: the target's open, the others not."""
    create_design(tmp_path, TOP, "XC7A35T")
    sent = Store([tmp_path]).devices(TOP)
    assert sent["target"] == "XC7A35T"
    marked = [(family["family"], family["isTarget"]) for family in sent["families"]]
    assert marked == [("Artix7", True), ("ZynqUltraScalePlus", False)]


def test_the_devices_report_with_a_target_lists_its_family_only(tmp_path, capsys):
    create_design(tmp_path, TOP, "XC7A35T")
    assert ha(["report", "devices", "--path", str(tmp_path), "--top", TOP]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Device fit (Artix7), smallest first")
    assert "XC7A35T (target)" in out
    assert "ZynqUltraScalePlus" not in out


def test_the_devices_report_with_no_target_lists_every_family(tmp_path, capsys):
    create_design(tmp_path, TOP)
    assert ha(["report", "devices", "--path", str(tmp_path), "--top", TOP]) == 0
    out = capsys.readouterr().out
    assert out.startswith("No target device yet: every family in the library")
    assert "== AMD ==" in out
    assert "Device fit (Artix7), smallest first" in out
    assert "Device fit (ZynqUltraScalePlus), smallest first" in out

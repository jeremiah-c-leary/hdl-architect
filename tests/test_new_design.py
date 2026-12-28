"""core.new_design and `ha new`: a new design's first files."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import new_design
from hdl_architect.core.addresses import address_report
from hdl_architect.core.config import load
from hdl_architect.core.model import ModelError, check_model, load_ir
from hdl_architect.core.new_design import NewDesignError, create_design


def test_creates_settings_library_and_an_empty_fpga(tmp_path):
    folder = tmp_path / "drone"
    written = create_design(folder, "DroneGncFpga", "XCZU3EG")
    assert written == [
        "ha.toml",
        "sysml/library/fpga_devices.json",
        "sysml/library/part_kinds.json",
        "sysml/library/part_metadata.json",
        "sysml/library/port_defs.json",
        "sysml/drone_gnc_fpga.json",
        "ha/drone_gnc_fpga.layout.json",
    ]
    for name in written:
        assert (folder / name).is_file()
    top = json.loads((folder / "sysml" / "drone_gnc_fpga.json").read_text())
    fpga = top["package"]["partDefs"][0]
    assert fpga["specializes"] == ["FpgaPart"]
    assert fpga["attributes"][0] == {
        "name": "device",
        "type": "XCZU3EG",
        "doc": "The target device.",
    }


def test_a_new_design_with_a_device_keeps_its_family_s_margins(tmp_path):
    """The bid trial (2026-12-13): a new design had no resourceMargins, so
    its reports showed a 0% margin. With a device it gets its family's
    defaults; the user chose this over the report assuming them."""
    from hdl_architect.core.resources import resource_report

    create_design(tmp_path, "DroneGncFpga", "XCZU3EG")
    top = json.loads((tmp_path / "sysml" / "drone_gnc_fpga.json").read_text())
    assert top["package"]["partDefs"][0]["attributes"][1] == {
        "name": "resourceMargins",
        "type": "ZynqUltraScalePlusMargins",
    }
    margins = resource_report([tmp_path], "DroneGncFpga").target.margins
    assert (margins["lut"], margins["gth"]) == (30, 0)


def test_a_new_design_without_a_device_gets_margins_with_it(tmp_path, capsys):
    from hdl_architect.cli import main as ha

    create_design(tmp_path, "DroneGncFpga")
    top_file = tmp_path / "sysml" / "drone_gnc_fpga.json"
    assert (
        "attributes" not in json.loads(top_file.read_text())["package"]["partDefs"][0]
    )
    argv = ["op", "set_device", "def=DroneGncFpga", "device=XCZU2CG"]
    assert ha(argv + ["--path", str(tmp_path / "sysml")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1].startswith(
        "[ADDED]   attribute DroneGncFpga.resourceMargins : "
        "ZynqUltraScalePlusMargins  (automatic: a target device brings its "
        "family's default margins: lut 30%"
    )
    assert ha(argv[:-1] + ["device=XCZU3EG", "--path", str(tmp_path / "sysml")]) == 0
    attributes = json.loads(top_file.read_text())["package"]["partDefs"][0][
        "attributes"
    ]
    assert [a["name"] for a in attributes] == ["device", "resourceMargins"]


def test_the_new_design_is_a_valid_model(tmp_path):
    create_design(tmp_path, "DroneGncFpga", "XCZU3EG")
    check_model([tmp_path])
    assert load_ir([tmp_path], "DroneGncFpga").children == []
    assert address_report([tmp_path], "DroneGncFpga").maps == []


def test_ha_toml_names_the_top(tmp_path):
    create_design(tmp_path, "DroneGncFpga")
    settings, _ = load(tmp_path / "ha.toml")
    assert settings["model"]["top"] == "DroneGncFpga"
    assert settings["model"]["paths"] == [str((tmp_path / "sysml").resolve())]


def test_ha_toml_has_every_section_ready(tmp_path):
    """The user, 2026-12-20: ha.toml comes with the scaffold and requirements
    keys already, so nobody has to find out what to put there."""
    folder = tmp_path / "button_led"
    create_design(folder, "ButtonLedFpga")
    settings, _ = load(folder / "ha.toml")
    assert settings["scaffold"]["workspace"] == str((folder / "ws").resolve())
    assert settings["scaffold"]["project"] == "button_led"
    assert "templates" not in settings["scaffold"]  # left out: HA's own
    assert settings["requirements"]["id"] == "External ID"
    assert settings["requirements"]["text"] == "Requirement Text"
    text = (folder / "ha.toml").read_text(encoding="utf-8")
    assert '# templates = "..."' in text


def test_device_can_be_set_later(tmp_path):
    create_design(tmp_path, "DroneGncFpga")
    top = json.loads((tmp_path / "sysml" / "drone_gnc_fpga.json").read_text())
    assert "attributes" not in top["package"]["partDefs"][0]
    check_model([tmp_path])


@pytest.mark.parametrize(
    "name, file",
    [
        ("DroneGncFpga", "drone_gnc_fpga.json"),
        ("Fpga", "fpga.json"),
        ("DroneGNCFpga", "drone_gnc_fpga.json"),
        ("drone_fpga", "drone_fpga.json"),
    ],
)
def test_top_file_name(name, file):
    assert new_design.top_file_name(name) == file


@pytest.mark.parametrize("name", ["", "2fast", "has space", "double__under", "x_"])
def test_refuses_a_bad_name(tmp_path, name):
    with pytest.raises(NewDesignError) as caught:
        create_design(tmp_path, name)
    assert caught.value.code == "bad_name"
    assert list(tmp_path.iterdir()) == []


def test_refuses_an_unknown_device(tmp_path):
    with pytest.raises(NewDesignError) as caught:
        create_design(tmp_path, "DroneGncFpga", "XC7Z020")
    assert caught.value.code == "unknown_device"


def test_refuses_a_folder_with_a_model(tmp_path):
    create_design(tmp_path, "DroneGncFpga")
    (tmp_path / "ha.toml").unlink()  # the model files alone are enough
    with pytest.raises(NewDesignError) as caught:
        create_design(tmp_path, "Other")
    assert caught.value.code == "not_new"


def test_refuses_a_folder_with_settings(tmp_path):
    (tmp_path / "ha.toml").write_text("[model]\n")
    with pytest.raises(NewDesignError) as caught:
        create_design(tmp_path, "DroneGncFpga")
    assert caught.value.code == "not_new"


def test_devices_are_the_concrete_ones():
    devices = new_design.devices()
    assert "XCZU3EG" in devices
    assert "ZynqUltraScalePlusDevice" not in devices  # a family, abstract
    assert "FpgaDevice" not in devices
    assert devices == sorted(devices)


def test_the_standard_library_is_a_valid_model():
    check_model([new_design.STANDARD_LIBRARY])


def test_no_model_says_how_to_start_one(tmp_path):
    with pytest.raises(ModelError, match="start a design with `ha new`"):
        check_model([tmp_path])


# ---------------------------------------------------------------- ha new


def test_ha_new(tmp_path, capsys):
    folder = tmp_path / "drone"
    assert new_design.main([str(folder), "--top", "DroneGncFpga"]) == 0
    out = capsys.readouterr().out
    assert "created" in out and "drone_gnc_fpga.json" in out
    assert f"next: cd {folder}" in out and "ha check --activity" in out


def test_ha_new_twice_is_an_error(tmp_path, capsys):
    new_design.main([str(tmp_path), "--top", "DroneGncFpga"])
    assert new_design.main([str(tmp_path), "--top", "DroneGncFpga"]) == 1
    assert "already has an ha.toml" in capsys.readouterr().err


def test_ha_new_lists_devices(capsys):
    assert new_design.main(["--list-devices"]) == 0
    assert "XCZU3EG" in capsys.readouterr().out.split()


def test_a_new_design_has_a_system_holding_the_fpga(tmp_path):
    """The user, 2026-12-18 (section 6, Decided 12): the system sheet is
    there from the start, drawn, so `satisfy` and the SDD have the FPGA's
    one part usage, and the board's parts have a place to go."""
    create_design(tmp_path, "DroneGncFpga")
    top = json.loads((tmp_path / "sysml" / "drone_gnc_fpga.json").read_text())
    system = top["package"]["partDefs"][1]
    assert system["name"] == "DroneGncFpgaSystem"
    assert system["specializes"] == ["SystemPart"]
    assert system["parts"] == [{"name": "FPGA", "type": "DroneGncFpga"}]
    layout = json.loads((tmp_path / "ha" / "drone_gnc_fpga.layout.json").read_text())
    assert layout["sheets"]["DroneGncFpgaSystem"]["parts"]["FPGA"]["col"] == 1


# ---------------------------------------------------------------- the project's name


def test_ha_new_names_the_project(tmp_path, capsys):
    folder = tmp_path / "design"
    args = [str(folder), "--top", "SensorHubFpga", "--project", "sensor_hub"]
    assert new_design.main(args) == 0
    settings, _ = load(str(folder / "ha.toml"))
    assert settings["scaffold"]["project"] == "sensor_hub"
    assert 'project "' not in capsys.readouterr().out


def test_without_a_project_the_folder_names_it_and_says_so(tmp_path, capsys):
    folder = tmp_path / "design"
    assert new_design.main([str(folder), "--top", "SensorHubFpga"]) == 0
    settings, _ = load(str(folder / "ha.toml"))
    assert settings["scaffold"]["project"] == "design"
    out = capsys.readouterr().out
    assert 'project "design" (the folder\'s name; ha new --project NAME' in out


def test_refuses_a_bad_project_name(tmp_path):
    with pytest.raises(NewDesignError) as raised:
        create_design(tmp_path / "x", "HubFpga", project="sensor hub")
    assert raised.value.code == "bad_project"
    assert not (tmp_path / "x").exists()

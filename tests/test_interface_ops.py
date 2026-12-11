"""core.interface_ops: a new port in one step, a port's settings and
@ExcludeFromHdl, and new interfaces in the design's own package; and what
the loader and generators make of @ExcludeFromHdl."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import (
    ModelError,
    check_model,
    load_ir,
    snake_name,
    to_dict,
)
from hdl_architect.core.new_design import create_design
from hdl_architect.core.ops import OpError
from hdl_architect.generators.sysml import main as gen_sysml
from hdl_architect.generators.vhdl import entity_block, structural

TOP = "DroneFpga"


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP)
    return tmp_path


def run(folder: Path, name: str, args: dict) -> ops.Result:
    """Run an operation on the files, and write what it changed."""
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for fid in result.changed:
        write_model_file(fid, docs[fid])
    return result


def top_ports(folder: Path) -> dict:
    doc = json.loads((folder / "sysml/drone_fpga.json").read_text())
    return {p["name"]: p for p in doc["package"]["partDefs"][0].get("ports", [])}


DSHOT = {
    "top": TOP,
    "family": "MotorControl",
    "familyDoc": "Motor commands.",
    "driver": "DshotOut",
    "mirror": "DshotIn",
    "doc": "DShot600 to an ESC.",
    "signals": [{"name": "sig", "direction": "out"}],
}


# ---------------------------------------------------------------- the library


def test_library_families_are_abstract_and_roles_specialize_them(design):
    docs = read_model_files([design])
    model = ops.Model(docs)
    assert model.port_defs["SPI"][2]["isAbstract"]
    assert model.port_defs["Spi4WireController"][2]["specializes"] == ["SPI"]
    assert model.port_defs["Axi4LiteManager"][2]["specializes"] == [
        "AXI4Lite",
        "MemoryMappedManager",
    ]


# ---------------------------------------------------------------- new_port


def test_new_port_with_settings_and_doc(design):
    run(
        design,
        "new_port",
        {
            "def": TOP,
            "name": "imu_drdy",
            "type": "BitIn",
            "settings": {"active": "high"},
            "doc": "IMU data ready.",
        },
    )
    port = top_ports(design)["imu_drdy"]
    assert port["type"] == "BitIn"
    assert port["redefines"] == {"active": {"expr": "ActiveLevel::high"}}
    assert port["doc"] == "IMU data ready."
    check_model([design])


def test_new_port_untyped(design):
    run(design, "new_port", {"def": TOP, "name": "later"})
    assert "type" not in top_ports(design)["later"]


def test_new_clock_port_goes_through_add_global_port(design):
    run(
        design,
        "new_port",
        {
            "def": TOP,
            "name": "clk",
            "type": "ClockIn",
            "settings": {"frequency_hz": 5e7},
        },
    )
    port = top_ports(design)["clk"]
    assert port["type"] == "ClockIn"
    assert port["redefines"]["frequency_hz"] == 5e7


def test_new_port_excluded_from_hdl_imports_the_metadata(design):
    run(
        design,
        "new_port",
        {"def": TOP, "name": "ddr", "type": "BitOut", "excludeFromHdl": True},
    )
    assert top_ports(design)["ddr"]["metadata"] == [{"type": "ExcludeFromHdl"}]
    doc = json.loads((design / "sysml/drone_fpga.json").read_text())
    assert {"name": "PartMetadata::*"} in doc["package"]["imports"]
    check_model([design])


# ---------------------------------------------------------------- set_port_properties


def test_settings_are_checked_and_none_removes_one(design):
    run(design, "new_port", {"def": TOP, "name": "d", "type": "BitIn"})
    run(
        design,
        "set_port_properties",
        {"def": TOP, "port": "d", "settings": {"active": "Low", "differential": True}},
    )
    assert top_ports(design)["d"]["redefines"] == {
        "active": {"expr": "ActiveLevel::low"},
        "differential": True,
    }
    run(
        design,
        "set_port_properties",
        {"def": TOP, "port": "d", "settings": {"active": None, "differential": None}},
    )
    assert "redefines" not in top_ports(design)["d"]


@pytest.mark.parametrize(
    "settings, code",
    [
        ({"nope": 1}, "unknown_setting"),
        ({"differential": "yes"}, "bad_value"),
        ({"active": ""}, "bad_value"),
    ],
)
def test_bad_settings_are_refused(design, settings, code):
    run(design, "new_port", {"def": TOP, "name": "d", "type": "BitIn"})
    with pytest.raises(OpError) as caught:
        run(
            design,
            "set_port_properties",
            {"def": TOP, "port": "d", "settings": settings},
        )
    assert caught.value.code == code


def test_exclude_from_hdl_on_and_off(design):
    run(design, "new_port", {"def": TOP, "name": "q", "type": "BitOut"})
    run(
        design, "set_port_properties", {"def": TOP, "port": "q", "excludeFromHdl": True}
    )
    assert top_ports(design)["q"]["metadata"] == [{"type": "ExcludeFromHdl"}]
    run(
        design,
        "set_port_properties",
        {"def": TOP, "port": "q", "excludeFromHdl": False},
    )
    assert "metadata" not in top_ports(design)["q"]


# ---------------------------------------------------------------- add_interface


def test_add_interface_makes_the_design_package_and_a_family(design):
    result = run(design, "add_interface", DSHOT)
    assert result.changed == [str(design / "sysml" / "drone_fpga_interfaces.json")]
    package = json.loads((design / "sysml" / "drone_fpga_interfaces.json").read_text())[
        "package"
    ]
    assert package["name"] == "DroneFpgaInterfaces"
    family, driver, mirror = package["portDefs"]
    assert family == {
        "name": "MotorControl",
        "doc": "Motor commands.",
        "isAbstract": True,
    }
    assert driver["specializes"] == ["MotorControl"]
    assert driver["attributes"] == [
        {"name": "sig", "direction": "out", "type": "Logic"}
    ]
    assert mirror["conjugateOf"] == "DshotOut"
    run(design, "new_port", {"def": TOP, "name": "esc1", "type": "DshotOut"})
    check_model([design])


def test_add_interface_in_a_library_family_with_a_setting_and_a_vector(design):
    spec = {
        **DSHOT,
        "family": "UART",
        "driver": "SbusOut",
        "mirror": "SbusIn",
        "signals": [{"name": "data", "direction": "out", "width": 4}],
        "settings": [{"name": "inverted", "type": "Boolean", "default": True}],
    }
    run(design, "add_interface", spec)
    package = json.loads((design / "sysml" / "drone_fpga_interfaces.json").read_text())[
        "package"
    ]
    driver = package["portDefs"][0]
    assert driver["specializes"] == ["UART"]
    assert driver["attributes"] == [
        {"name": "inverted", "type": "Boolean", "default": True},
        {
            "name": "data",
            "direction": "out",
            "type": "LogicVector",
            "redefines": {"width": 4},
        },
    ]
    run(design, "new_port", {"def": TOP, "name": "rc", "type": "SbusIn"})
    check_model([design])
    port = load_ir([design], TOP).ports[0]
    assert port.signals[0].direction == "in" and port.signals[0].width == 4


def test_a_second_interface_goes_in_the_same_package(design):
    run(design, "add_interface", DSHOT)
    run(design, "add_interface", {**DSHOT, "driver": "PwmOut", "mirror": "PwmIn"})
    package = json.loads((design / "sysml" / "drone_fpga_interfaces.json").read_text())[
        "package"
    ]
    assert [d["name"] for d in package["portDefs"]] == [
        "MotorControl",
        "DshotOut",
        "DshotIn",
        "PwmOut",
        "PwmIn",
    ]


@pytest.mark.parametrize(
    "change, code",
    [
        ({"driver": "BitOut"}, "taken"),
        ({"driver": "2bad"}, "bad_name"),
        ({"mirror": "DshotOut"}, "bad_name"),
        ({"signals": []}, "bad_request"),
        ({"signals": [{"name": "s", "direction": "sideways"}]}, "bad_value"),
        ({"signals": [{"name": "s", "direction": "out", "width": 0}]}, "bad_value"),
        ({"settings": [{"name": "x", "type": "Colour"}]}, "bad_value"),
        ({"settings": [{"name": "sig", "type": "Boolean"}]}, "bad_name"),
    ],
)
def test_bad_interfaces_are_refused(design, change, code):
    with pytest.raises(OpError) as caught:
        run(design, "add_interface", {**DSHOT, **change})
    assert caught.value.code == code
    assert not (design / "sysml" / "drone_fpga_interfaces.json").exists()


# ---------------------------------------------------------------- the HDL


def excluded_design(design: Path) -> Path:
    run(design, "new_port", {"def": TOP, "name": "led", "type": "BitOut"})
    run(
        design,
        "new_port",
        {"def": TOP, "name": "ddr", "type": "BitOut", "excludeFromHdl": True},
    )
    return design


def test_the_ir_marks_an_excluded_port(design):
    ports = to_dict(load_ir([excluded_design(design)], TOP))["ports"]
    assert "exclude_from_hdl" not in ports[0]
    assert ports[1]["exclude_from_hdl"] is True


def test_the_entity_leaves_an_excluded_port_out(design):
    text = "\n".join(entity_block(load_ir([excluded_design(design)], TOP)))
    assert "led" in text
    assert "ddr :" not in text
    assert "not in this entity (@ExcludeFromHdl): ddr" in text


def test_a_bind_to_an_excluded_port_becomes_an_internal_signal(design):
    excluded_design(design)
    run(design, "add_part", {"sheet": TOP, "name": "startup", "kind": "HardMacro"})
    run(design, "new_port", {"def": "Startup", "name": "pins", "type": "BitOut"})
    run(design, "connect", {"sheet": TOP, "a": "ddr", "b": "startup.pins"})
    lines, problems = structural(load_ir([design], TOP))
    text = "\n".join(lines)
    assert "signal ddr" in text
    assert "pins => ddr" in text
    assert not [problem for problem in problems if "ddr" in problem]


def test_sysml_text_shows_the_metadata(design, tmp_path_factory):
    excluded_design(design)
    out = tmp_path_factory.mktemp("sysml")
    assert gen_sysml(["--path", str(design), "--out", str(out)]) == 0
    text = (out / "DroneFpgaSys.sysml").read_text()
    assert "@ExcludeFromHdl;" in text


# ---------------------------------------------------------------- group A fixes


def test_an_excluded_port_needs_no_interface(design):
    run(design, "new_port", {"def": TOP, "name": "ddr", "excludeFromHdl": True})
    run(design, "new_port", {"def": TOP, "name": "led", "type": "BitOut"})
    instance = load_ir([design], TOP)
    assert [p.name for p in instance.ports] == ["ddr", "led"]
    assert instance.ports[0].signals == []
    text = "\n".join(entity_block(instance))
    assert "ddr :" not in text and "led" in text


def test_an_untyped_port_that_is_not_excluded_still_stops_the_hdl(design):
    run(design, "new_port", {"def": TOP, "name": "later"})
    with pytest.raises(ModelError, match="has no port def yet"):
        load_ir([design], TOP)


@pytest.mark.parametrize(
    "name, instance",
    [
        ("DroneControlFPGA", "drone_control_fpga"),
        ("FpgaOne", "fpga_one"),
        ("WifiPacketRouterFpga", "wifi_packet_router_fpga"),
    ],
)
def test_instance_names_keep_acronyms_whole(name, instance):
    assert snake_name(name) == instance


def test_check_refuses_a_setting_the_interface_does_not_have(design):
    run(design, "new_port", {"def": TOP, "name": "d", "type": "BitIn"})
    path = design / "sysml/drone_fpga.json"
    doc = json.loads(path.read_text())
    doc["package"]["partDefs"][0]["ports"][0]["redefines"] = {"actve": "low"}
    write_model_file(path, doc)
    with pytest.raises(ModelError, match="'actve' is not an attribute of BitIn"):
        check_model([design])


def test_check_finds_settings_through_the_mirror_and_specializations(design):
    run(
        design,
        "add_interface",
        {**DSHOT, "settings": [{"name": "rate", "type": "Integer"}]},
    )
    run(design, "new_port", {"def": TOP, "name": "e", "type": "DshotIn"})
    run(
        design,
        "set_port_properties",
        {"def": TOP, "port": "e", "settings": {"rate": 600}},
    )
    check_model([design])

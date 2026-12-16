"""A port's interface standard (core/interface_standard_ops.py; the user,
2026-12-15; the SDD's 4.3): @InterfaceStandard on the port, typed by the
library's metadata def: the standard's short name, its document and
whether the interface is fixed. `standardName`, not `standard`: that is a
SysML keyword (found by the SysON check, 2026-12-15)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml as sysml_text

TOP = "SensorHubFpga"
DDR = [
    "standardName=DDR4-2400",
    "documentNumber=JESD79-4C",
    "title=DDR4 SDRAM Standard",
    "revision=C",
    "date=2020-06-01",
    "source=JEDEC",
    "fixed=true",
]


@pytest.fixture
def sysml(tmp_path):
    """A new design with a board part, Ddr, and its port FPGA."""
    create_design(tmp_path, TOP, "XCZU1CG")
    folder = str(tmp_path / "sysml")
    add = ["add-part-def", "Ddr", "--kind", "HwPart", "--top", TOP]
    assert ha(add + ["--path", folder]) == 0
    assert ha(["add-port", "Ddr.FPGA", "--type", "BitIn", "--path", folder]) == 0
    return folder


def set_standard(sysml, *fields: str) -> int:
    words = ["def=Ddr", "port=FPGA", *fields]
    return ha(["op", "set_interface_standard", *words, "--path", sysml])


def model_file(sysml) -> dict:
    return json.loads((Path(sysml) / "sensor_hub_fpga.json").read_text())


def ddr_port(sysml) -> dict:
    definitions = model_file(sysml)["package"]["partDefs"]
    ddr = next(d for d in definitions if d["name"] == "Ddr")
    return ddr["ports"][0]


def test_the_standard_is_set_as_metadata_on_the_port(sysml):
    assert set_standard(sysml, *DDR) == 0
    assert ddr_port(sysml)["metadata"] == [
        {
            "type": "InterfaceStandard",
            "values": {
                "standardName": "DDR4-2400",
                "documentNumber": "JESD79-4C",
                "title": "DDR4 SDRAM Standard",
                "revision": "C",
                "date": "2020-06-01",
                "source": "JEDEC",
                "fixed": True,
            },
        }
    ]
    imports = [each["name"] for each in model_file(sysml)["package"]["imports"]]
    assert "PartMetadata::*" in imports


def test_every_field_is_set_at_once_and_none_takes_it_off(sysml):
    assert set_standard(sysml, *DDR) == 0
    assert set_standard(sysml, "standardName=DDR4-3200", "fixed=no") == 0
    values = ddr_port(sysml)["metadata"][0]["values"]
    assert values == {"standardName": "DDR4-3200", "fixed": False}
    assert set_standard(sysml) == 0
    assert "metadata" not in ddr_port(sysml)


def test_a_wrong_field_or_fixed_value_is_refused(sysml, capsys):
    assert set_standard(sysml, "standard=DDR4") != 0
    assert "unknown standard (takes def, port, standardName?" in capsys.readouterr().err
    assert set_standard(sysml, "fixed=maybe") != 0
    assert "'maybe' is not true or false" in capsys.readouterr().err
    assert "metadata" not in ddr_port(sysml)


def test_the_sysml_text_says_it_on_the_port(sysml):
    assert set_standard(sysml, "standardName=DDR4-2400", "fixed=true") == 0
    text = "\n".join(sysml_text.package(model_file(sysml)["package"])[0])
    assert (
        "port FPGA : BitIn {\n"
        '            @InterfaceStandard { standardName = "DDR4-2400"; fixed = true; }'
    ) in text


def window_save(sysml, standard: dict) -> None:
    """What the Properties… window's Save sends: set_port_properties."""
    docs = read_model_files([Path(sysml)])
    args = {"def": "Ddr", "port": "FPGA", "doc": "Memory", "standard": standard}
    result = ops.run(ops.Model(docs), "set_port_properties", args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])


def test_the_port_window_s_save_carries_the_standard_too(sysml):
    """set_port_properties takes `standard`: the same fields, all at once;
    {} takes it off."""
    window_save(sysml, {"standardName": "DDR4-2400", "fixed": "true"})
    values = ddr_port(sysml)["metadata"][0]["values"]
    assert values == {"standardName": "DDR4-2400", "fixed": True}
    window_save(sysml, {})
    assert "metadata" not in ddr_port(sysml)

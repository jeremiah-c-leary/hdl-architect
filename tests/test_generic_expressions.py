"""A part usage gives a generic a value; an expression (an FPGA attribute's
name) is refused by the model check, not left to crash `ha scaffold`'s VHDL
(sensor hub trial C1, issue 8)."""

import json
from pathlib import Path

import pytest

from hdl_architect.core.files import write_model_file
from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.new_design import create_design

TOP = "HubFpga"


def design(tmp_path: Path, value) -> Path:
    create_design(tmp_path, TOP, "XCZU1CG")
    file = tmp_path / "sysml" / "hub_fpga.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    package = doc["package"]
    package["partDefs"].append(
        {
            "name": "Debounce",
            "specializes": ["Rtl"],
            "doc": "Filters a button.",
            "attributes": [{"name": "filter_clks", "type": "Integer", "default": 16}],
        }
    )
    fpga = next(d for d in package["partDefs"] if d["name"] == TOP)
    attribute = {"name": "alarm_filter_clks", "type": "Integer", "default": 8}
    fpga.setdefault("attributes", []).append(attribute)
    part = {"name": "DEB", "type": "Debounce", "redefines": {"filter_clks": value}}
    fpga.setdefault("parts", []).append(part)
    write_model_file(file, doc)
    return tmp_path / "sysml"


def test_a_generic_given_an_expression_is_refused_with_what_to_write(tmp_path):
    sysml = design(tmp_path, {"expr": "alarm_filter_clks"})
    with pytest.raises(ModelError) as refused:
        _JsonModel([str(sysml)])
    assert (
        "HubFpga.DEB: filter_clks = alarm_filter_clks: a generic's value must "
        "be a number" in str(refused.value)
    )


def test_a_generic_given_a_number_is_fine(tmp_path):
    _JsonModel([str(design(tmp_path, 8))])

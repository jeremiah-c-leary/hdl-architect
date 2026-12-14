"""A part's vendor facts (core/vendor_document_ops.py; the user, 2026-12-14):
the part number of a board part, a vendor IP or the FPGA, and its vendor
documents, one attribute usage typed VendorDocument each."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.new_design import create_design

SHEET = {
    "documentNumber": "DS-0001",
    "title": "Adc data sheet",
    "revision": "B",
    "date": "2026-01-01",
}


@pytest.fixture
def sysml(tmp_path):
    """A new design (SensorHubFpga) with a board part, Adc."""
    create_design(tmp_path, "SensorHubFpga", "XCZU1CG")
    folder = str(tmp_path / "sysml")
    add = ["add-part-def", "Adc", "--kind", "HwPart", "--top", "SensorHubFpga"]
    assert ha(add + ["--path", folder]) == 0
    return folder


def op(sysml, operation, **arguments) -> int:
    words = [f"{key}={value}" for key, value in arguments.items()]
    return ha(["op", operation, *words, "--path", sysml])


def adc(sysml) -> dict:
    model = json.loads((Path(sysml) / "sensor_hub_fpga.json").read_text())
    return next(d for d in model["package"]["partDefs"] if d["name"] == "Adc")


def documents(sysml) -> list[dict]:
    attributes = adc(sysml).get("attributes", [])
    return [a for a in attributes if a["type"] == "VendorDocument"]


def test_the_part_number_is_set_and_taken_out(sysml):
    assert op(sysml, "set_part_number", **{"def": "Adc", "number": "EX-ADC8"}) == 0
    assert adc(sysml)["redefines"] == {"partNumber": "EX-ADC8"}
    assert op(sysml, "set_part_number", **{"def": "Adc", "number": ""}) == 0
    assert "redefines" not in adc(sysml)


def test_each_new_document_gets_its_own_name(sysml):
    for _ in range(2):
        values = json.dumps(SHEET)
        assert op(sysml, "set_vendor_document", **{"def": "Adc", "values": values}) == 0
    assert [d["name"] for d in documents(sysml)] == ["document", "document_2"]
    assert documents(sysml)[0]["redefines"] == SHEET


def test_a_document_emptied_of_every_field_is_removed(sysml):
    op(sysml, "set_vendor_document", **{"def": "Adc", "values": json.dumps(SHEET)})
    empty = json.dumps({field: "" for field in SHEET})
    arguments = {"def": "Adc", "name": "document", "values": empty}
    assert op(sysml, "set_vendor_document", **arguments) == 0
    assert documents(sysml) == []


def test_only_a_part_with_a_vendor_has_them(sysml, capsys):
    rtl = ["add-part-def", "Filter", "--kind", "Rtl", "--top", "SensorHubFpga"]
    assert ha(rtl + ["--path", sysml]) == 0
    assert op(sysml, "set_part_number", **{"def": "Filter", "number": "X"}) != 0
    assert "has no part number or vendor documents" in capsys.readouterr().err


def test_an_unknown_field_is_refused(sysml, capsys):
    values = json.dumps({"pages": "12"})
    assert op(sysml, "set_vendor_document", **{"def": "Adc", "values": values}) != 0
    assert "pages: not a field of a vendor document" in capsys.readouterr().err


def test_a_design_with_an_older_library_is_told_so(sysml, capsys):
    kinds_file = Path(sysml) / "library" / "part_kinds.json"
    kinds = json.loads(kinds_file.read_text())
    for definition in kinds["package"]["partDefs"]:
        definition.pop("attributes", None)
    kinds_file.write_text(json.dumps(kinds))
    assert op(sysml, "set_part_number", **{"def": "Adc", "number": "X"}) != 0
    assert "the design's copy of the library is older" in capsys.readouterr().err


def test_the_fpga_has_a_part_number_but_its_documents_are_its_device_s(sysml, capsys):
    number = {"def": "SensorHubFpga", "number": "XCZU1CG-1SBVA484E"}
    assert op(sysml, "set_part_number", **number) == 0
    values = json.dumps(SHEET)
    assert (
        op(sysml, "set_vendor_document", **{"def": "SensorHubFpga", "values": values})
        != 0
    )
    assert "its documents are its device's" in capsys.readouterr().err


def test_a_document_left_on_the_fpga_can_still_be_removed(sysml):
    model_file = Path(sysml) / "sensor_hub_fpga.json"
    model = json.loads(model_file.read_text())
    fpga = next(d for d in model["package"]["partDefs"] if d["name"] == "SensorHubFpga")
    leftover = {"name": "document", "type": "VendorDocument"}
    fpga.setdefault("attributes", []).append({**leftover, "redefines": {"title": "T"}})
    model_file.write_text(json.dumps(model))
    empty = json.dumps({field: "" for field in (*SHEET, "source")})
    arguments = {"def": "SensorHubFpga", "name": "document", "values": empty}
    assert op(sysml, "set_vendor_document", **arguments) == 0
    model = json.loads(model_file.read_text())
    fpga = next(d for d in model["package"]["partDefs"] if d["name"] == "SensorHubFpga")
    assert all(a["type"] != "VendorDocument" for a in fpga.get("attributes", []))

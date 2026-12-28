"""Interface standards (core/interface_standard_ops.py; the user, 2026-12-15
and 2026-12-17; the SDD's 4.3 and 2.2): each standard is defined once, a
metadata def specializing ProtocolStandard with its document's values
(schema 0.18), and a hardware part's port picks it by name, with Fixed
beside it. `standardName`, not `standard`: a SysML keyword (SysON check,
2026-12-15). Ports from before carry the fields themselves; the migration
turns them into standards defined once."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core import ops
from hdl_architect.core.def_report import definitions_report, level_by_folders
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.interface_standard_ops import suggested_name
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml as sysml_text

TOP = "SensorHubFpga"
I2C = {
    "standardName": "I2C",
    "documentNumber": "UM10204",
    "title": "I2C-bus specification and user manual",
    "revision": "7.0",
    "date": "2021-10-01",
    "source": "NXP",
}


@pytest.fixture
def sysml(tmp_path):
    """A new design with two board parts, Baro and Mag, each with a port FPGA."""
    create_design(tmp_path, TOP, "XCZU1CG")
    folder = str(tmp_path / "sysml")
    for name in ("Baro", "Mag"):
        add = ["add-part-def", name, "--kind", "HwPart", "--top", TOP]
        assert ha(add + ["--path", folder]) == 0
        port = ["add-port", f"{name}.FPGA", "--type", "BitIn", "--path", folder]
        assert ha(port) == 0
    return folder


def op(sysml, name: str, *words: str) -> int:
    return ha(["op", name, *words, "--path", sysml])


def define_i2c(sysml) -> int:
    words = [f"{key}={value}" for key, value in I2C.items()]
    return op(sysml, "define_interface_standard", f"top={TOP}", "name=UM10204", *words)


def pick(sysml, definition: str, *words: str) -> int:
    where = [f"def={definition}", "port=FPGA"]
    return op(sysml, "set_interface_standard", *where, *words)


def model_file(sysml) -> dict:
    return json.loads((Path(sysml) / "sensor_hub_fpga.json").read_text())


def interfaces_file(sysml) -> dict:
    return json.loads((Path(sysml) / "sensor_hub_fpga_interfaces.json").read_text())


def port_of(sysml, definition: str) -> dict:
    definitions = model_file(sysml)["package"]["partDefs"]
    return next(d for d in definitions if d["name"] == definition)["ports"][0]


def test_a_standard_is_defined_once_in_the_interfaces_package(sysml):
    assert define_i2c(sysml) == 0
    doc = interfaces_file(sysml)
    assert doc["schemaVersion"] == "0.18"
    assert doc["package"]["metadataDefs"] == [
        {"name": "UM10204", "specializes": ["ProtocolStandard"], "redefines": I2C}
    ]
    assert "PartMetadata::*" in [each["name"] for each in doc["package"]["imports"]]


def test_two_ports_pick_it_by_name_each_with_fixed(sysml):
    assert define_i2c(sysml) == 0
    assert pick(sysml, "Baro", "standard=UM10204", "fixed=true") == 0
    assert pick(sysml, "Mag", "standard=UM10204") == 0
    assert port_of(sysml, "Baro")["metadata"] == [
        {"type": "UM10204", "values": {"fixed": True}}
    ]
    assert port_of(sysml, "Mag")["metadata"] == [{"type": "UM10204"}]


def test_editing_a_standard_changes_it_for_every_port(sysml):
    assert define_i2c(sysml) == 0
    edit = ["name=UM10204", "standardName=I2C", "revision=6.0"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *edit) == 0
    values = interfaces_file(sysml)["package"]["metadataDefs"][0]["redefines"]
    assert values == {**I2C, "revision": "6.0"}  # the others are kept


def test_an_edit_changes_only_the_fields_it_names_and_empty_clears(sysml):
    """The button LED trial (2026-12-20): an edit naming one field cleared
    the others. HA 2 sends every field, "" for an empty one."""
    assert define_i2c(sysml) == 0
    edit = ["name=UM10204", "source="]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *edit) == 0
    values = interfaces_file(sysml)["package"]["metadataDefs"][0]["redefines"]
    assert "source" not in values and values["title"] == I2C["title"]


def test_a_new_standard_is_shown_with_its_values(sysml, capsys):
    capsys.readouterr()
    assert define_i2c(sysml) == 0
    out = capsys.readouterr().out
    assert "[ADDED]   metadata def UM10204 :> ProtocolStandard  (" in out
    assert "revision = 7.0, date = 2021-10-01" in out


@pytest.mark.parametrize("date", ["2007-09", "2007", "2021-10-01"])
def test_a_date_may_be_a_month_or_a_year(sysml, date):
    words = ["name=JESD8C_01", "standardName=LVCMOS33", f"date={date}"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *words) == 0


def test_a_date_that_is_not_a_date_is_refused(sysml, capsys):
    words = ["name=JESD8C_01", "standardName=LVCMOS33", "date=Sept 2007"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *words) != 0
    assert "write YYYY-MM-DD" in capsys.readouterr().err


def test_none_takes_it_off_and_wrong_ones_are_refused(sysml, capsys):
    assert define_i2c(sysml) == 0
    assert pick(sysml, "Baro", "standard=UM10204") == 0
    assert pick(sysml, "Baro") == 0
    assert "metadata" not in port_of(sysml, "Baro")
    capsys.readouterr()
    assert pick(sysml, "Baro", "standard=NoSuch") != 0
    assert "no interface standard NoSuch" in capsys.readouterr().err
    assert pick(sysml, "Baro", "standard=UM10204", "fixed=maybe") != 0
    assert "'maybe' is not true or false" in capsys.readouterr().err
    bad = ["name=JESD8C.01", "standardName=LVCMOS"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *bad) != 0
    assert "JESD8C.01 becomes JESD8C_01" in capsys.readouterr().err


def test_the_name_suggested_is_the_document_number():
    assert suggested_name({"documentNumber": "JESD8C.01"}) == "JESD8C_01"
    assert suggested_name({"documentNumber": "AN-1248"}) == "AN_1248"
    named = {"standardName": "DShot600", "documentNumber": "N/A"}
    assert suggested_name(named) == "DShot600"


def test_the_sysml_text_defines_it_once_and_the_port_picks_it(sysml):
    assert define_i2c(sysml) == 0
    assert pick(sysml, "Baro", "standard=UM10204", "fixed=true") == 0
    interfaces = "\n".join(sysml_text.package(interfaces_file(sysml)["package"])[0])
    assert "metadata def UM10204 :> ProtocolStandard {" in interfaces
    assert 'attribute :>> revision = "7.0";' in interfaces
    design = "\n".join(sysml_text.package(model_file(sysml)["package"])[0])
    assert "@UM10204 { fixed = true; }" in design


def write_old_port(sysml, definition: str, values: dict) -> None:
    """A port as written before 2026-12-17: the fields on the port."""
    path = Path(sysml) / "sensor_hub_fpga.json"
    doc = json.loads(path.read_text())
    owner = next(d for d in doc["package"]["partDefs"] if d["name"] == definition)
    applied = {"type": "ProtocolStandard", "values": values}
    owner["ports"][0]["metadata"] = [applied]
    if "PartMetadata::*" not in [each["name"] for each in doc["package"]["imports"]]:
        doc["package"]["imports"].append({"name": "PartMetadata::*"})
    path.write_text(json.dumps(doc, indent=2))


def test_the_migration_merges_identical_old_ports_into_one_standard(sysml):
    write_old_port(sysml, "Baro", dict(I2C, fixed=True))
    write_old_port(sysml, "Mag", dict(I2C, fixed=False))
    assert op(sysml, "migrate_interface_standards", f"top={TOP}") == 0
    defs = interfaces_file(sysml)["package"]["metadataDefs"]
    assert [d["name"] for d in defs] == ["UM10204"]
    assert defs[0]["redefines"] == I2C
    assert port_of(sysml, "Baro")["metadata"] == [
        {"type": "UM10204", "values": {"fixed": True}}
    ]
    assert port_of(sysml, "Mag")["metadata"] == [
        {"type": "UM10204", "values": {"fixed": False}}
    ]
    assert op(sysml, "migrate_interface_standards", f"top={TOP}") == 0


def window_save(sysml, standard: dict) -> None:
    """What the Properties… window's Save sends: set_port_properties."""
    docs = read_model_files([Path(sysml)])
    args = {"def": "Baro", "port": "FPGA", "doc": "Pressure", "standard": standard}
    result = ops.run(ops.Model(docs), "set_port_properties", args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])


def test_the_port_window_s_save_carries_the_pick_and_fixed(sysml):
    assert define_i2c(sysml) == 0
    window_save(sysml, {"standard": "UM10204", "fixed": "true"})
    assert port_of(sysml, "Baro")["metadata"] == [
        {"type": "UM10204", "values": {"fixed": True}}
    ]
    window_save(sysml, {"standard": "", "fixed": None})
    assert "metadata" not in port_of(sysml, "Baro")


def test_a_standard_is_deleted_only_when_no_port_picks_it(sysml, capsys):
    assert define_i2c(sysml) == 0
    assert pick(sysml, "Baro", "standard=UM10204") == 0
    capsys.readouterr()
    assert op(sysml, "delete_interface_standard", "name=UM10204") != 0
    assert "picked by Baro.FPGA" in capsys.readouterr().err
    assert pick(sysml, "Baro") == 0
    assert op(sysml, "delete_interface_standard", "name=UM10204") == 0
    assert "metadataDefs" not in interfaces_file(sysml)["package"]


def report_row(sysml, name: str) -> dict:
    docs = read_model_files([Path(sysml)])
    report = definitions_report(ops.Model(docs), level_by_folders([]))
    return next(row for row in report["definitions"] if row["name"] == name)


def test_the_package_window_s_report_marks_a_standard_and_its_gaps(sysml):
    fields = ["name=AN_1248", "standardName=SPI", "documentNumber=AN-1248"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *fields) == 0
    assert pick(sysml, "Baro", "standard=AN_1248") == 0
    row = report_row(sysml, "AN_1248")
    assert row["standard"] is True
    assert row["usedBy"][0]["where"].endswith("Baro.FPGA")
    assert row["problems"] == [
        "no title, no revision, no date yet (the SDD's 2.2 lists its document)"
    ]
    assert row["deletable"] and not row["unused"]


def test_rename_carries_the_ports_with_it(sysml):
    assert define_i2c(sysml) == 0
    assert pick(sysml, "Baro", "standard=UM10204", "fixed=true") == 0
    assert op(sysml, "rename_def", "old=UM10204", "new=I2cBus") == 0
    assert port_of(sysml, "Baro")["metadata"] == [
        {"type": "I2cBus", "values": {"fixed": True}}
    ]


@pytest.mark.parametrize("name", ["SpiSboa621", "I2cUm10204"])
def test_a_library_standard_is_picked_with_its_document_complete(sysml, name):
    """The P1 review, 2026-12-28: the library gives every design SPI's and
    I2C's documents, so an agent picks one instead of guessing."""
    assert pick(sysml, "Baro", f"standard={name}", "fixed=true") == 0
    assert report_row(sysml, name)["level"] == "Library"


def test_a_library_standard_is_neither_edited_nor_deleted(sysml, capsys):
    capsys.readouterr()
    edit = ["name=SpiSboa621", "standardName=SPI", "title=Mine"]
    assert op(sysml, "define_interface_standard", f"top={TOP}", *edit) != 0
    assert "is a library standard" in capsys.readouterr().err
    assert op(sysml, "delete_interface_standard", "name=I2cUm10204") != 0
    assert "is a library standard" in capsys.readouterr().err

"""`ha import-requirements`: a ReqIF file into the model (SDD section 6,
slice 2). The ReqIF files here are written small, in the shape of the
user's example (requirements_with_headings.reqif)."""

from __future__ import annotations

import json

import pytest

from hdl_architect import cli
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.requirements_import import (
    ImportStopped,
    Mapping,
    imported_package,
    name_from_id,
    readable,
)
from hdl_architect.core.reqif import read

TOP = "DroneFpga"
OUTPUT = "drone_requirements.json"
MAPPING = Mapping("External ID", "Requirement Text")
ATTRIBUTES = {"External ID": "a-id", "Requirement Text": "a-text", "Source": "a-src"}


def string_value(name: str, text: str) -> str:
    return (
        f'<ATTRIBUTE-VALUE-STRING THE-VALUE="{text}"><DEFINITION>'
        f"<ATTRIBUTE-DEFINITION-STRING-REF>{ATTRIBUTES[name]}"
        "</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>"
    )


def xhtml_value(name: str, xhtml: str) -> str:
    return (
        "<ATTRIBUTE-VALUE-XHTML><DEFINITION><ATTRIBUTE-DEFINITION-XHTML-REF>"
        f"{ATTRIBUTES[name]}</ATTRIBUTE-DEFINITION-XHTML-REF></DEFINITION>"
        f"<THE-VALUE>{xhtml}</THE-VALUE></ATTRIBUTE-VALUE-XHTML>"
    )


def requirement(key: str, identifier: str, text: str) -> str:
    values = string_value("External ID", identifier) + text
    values += string_value("Source", "DGNC-SYS-001")
    return spec_object(key, identifier, "t-req", values)


def heading(key: str, title: str) -> str:
    return spec_object(key, title, "t-head", "")


def spec_object(key: str, long_name: str, kind: str, values: str) -> str:
    return (
        f'<SPEC-OBJECT IDENTIFIER="{key}" LONG-NAME="{long_name}">'
        f"<TYPE><SPEC-OBJECT-TYPE-REF>{kind}</SPEC-OBJECT-TYPE-REF></TYPE>"
        f"<VALUES>{values}</VALUES></SPEC-OBJECT>"
    )


def node(key: str, *children: str) -> str:
    inner = f"<CHILDREN>{''.join(children)}</CHILDREN>" if children else ""
    return (
        f"<SPEC-HIERARCHY><OBJECT><SPEC-OBJECT-REF>{key}</SPEC-OBJECT-REF></OBJECT>"
        f"{inner}</SPEC-HIERARCHY>"
    )


def reqif(objects: list[str], tree: list[str]) -> str:
    definitions = "".join(
        f'<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="{key}" LONG-NAME="{name}"/>'
        for name, key in ATTRIBUTES.items()
    )
    return (
        '<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/20110401/reqif.xsd" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml"><CORE-CONTENT><REQ-IF-CONTENT>'
        '<SPEC-TYPES><SPEC-OBJECT-TYPE IDENTIFIER="t-req" LONG-NAME="Requirement">'
        f"<SPEC-ATTRIBUTES>{definitions}</SPEC-ATTRIBUTES></SPEC-OBJECT-TYPE>"
        '<SPEC-OBJECT-TYPE IDENTIFIER="t-head" LONG-NAME="Heading"/></SPEC-TYPES>'
        f"<SPEC-OBJECTS>{''.join(objects)}</SPEC-OBJECTS>"
        '<SPECIFICATIONS><SPECIFICATION LONG-NAME="DGNC-SYS-001 Section 5">'
        f"<CHILDREN>{''.join(tree)}</CHILDREN></SPECIFICATION></SPECIFICATIONS>"
        "</REQ-IF-CONTENT></CORE-CONTENT></REQ-IF>"
    )


def text(words: str) -> str:
    return string_value("Requirement Text", words)


def with_headings() -> str:
    objects = [
        heading("h1", "Motor control and safety"),
        requirement("r10", "FC-10", text("The motors send stopped unless armed.")),
        requirement("r11", "FC-11", text("Arming needs two steps.")),
        heading("h2", "RC monitoring"),
        requirement("r14", "FC-14", text("Flag RC lost after 100 ms.")),
    ]
    return reqif(
        objects, [node("h1", node("r10"), node("r11")), node("h2", node("r14"))]
    )


def imported(tmp_path, content: str):
    path = tmp_path / "in.reqif"
    path.write_text(content, encoding="utf-8")
    return imported_package(read(path), MAPPING, TOP)


# ---------------------------------------------------------------- the package


def test_requirements_under_headings_come_in_flat_in_document_order(tmp_path):
    result = imported(tmp_path, with_headings())
    (specification,) = result.package["packages"]
    assert result.package["name"] == "DroneFpgaRequirements"
    assert specification["name"] == "DGNC-SYS-001 Section 5"
    assert specification["requirements"] == [
        {
            "name": "FC_10",
            "shortName": "FC-10",
            "doc": "The motors send stopped unless armed.",
        },
        {"name": "FC_11", "shortName": "FC-11", "doc": "Arming needs two steps."},
        {"name": "FC_14", "shortName": "FC-14", "doc": "Flag RC lost after 100 ms."},
    ]
    assert result.count == 3


def test_what_is_left_out_is_said_once(tmp_path):
    notes = imported(tmp_path, with_headings()).notes
    assert notes == [
        "attributes not read: Source",
        "2 object(s) with no External ID: Motor control and safety, RC monitoring",
    ]


def test_an_xhtml_text_keeps_its_words_and_says_what_it_lost(tmp_path):
    xhtml = (
        "<xhtml:div><xhtml:p>The <xhtml:b>FPGA</xhtml:b>'s motors</xhtml:p>"
        "<xhtml:p>stop.</xhtml:p><xhtml:object data='a.png'/>"
        "<xhtml:table><xhtml:tr><xhtml:td>1</xhtml:td></xhtml:tr></xhtml:table>"
        "</xhtml:div>"
    )
    words = xhtml_value("Requirement Text", xhtml)
    content = reqif([requirement("r10", "FC-10", words)], [node("r10")])
    result = imported(tmp_path, content)
    found = result.package["packages"][0]["requirements"][0]
    assert found["doc"] == "The FPGA's motors stop. 1"
    assert "FC-10: its text has a picture; HA keeps the words" in result.notes
    assert "FC-10: its text has a table; HA keeps the words" in result.notes


@pytest.mark.parametrize(
    "identifier, name",
    [("FC-10", "FC_10"), ("SYS.1.2", "SYS_1_2"), ("1.2", "R_1_2"), (" A--b ", "A_b")],
)
def test_a_name_is_made_from_the_id(identifier, name):
    assert name_from_id(identifier) == name


# ---------------------------------------------------------------- stops


def test_a_requirement_under_a_requirement_stops_the_import(tmp_path):
    objects = [
        requirement("r10", "FC-10", text("Parent.")),
        requirement("r11", "FC-11", text("Child.")),
    ]
    content = reqif(objects, [node("r10", node("r11"))])
    with pytest.raises(ImportStopped, match="FC-11 is under requirement FC-10"):
        imported(tmp_path, content)


def test_an_id_used_twice_stops_the_import(tmp_path):
    objects = [
        requirement("r10", "FC-10", text("One.")),
        requirement("r11", "FC-10", text("Two.")),
    ]
    with pytest.raises(ImportStopped, match="the ID FC-10 is used twice"):
        imported(tmp_path, reqif(objects, [node("r10"), node("r11")]))


def test_a_mapped_attribute_the_file_lacks_stops_the_import(tmp_path):
    path = tmp_path / "in.reqif"
    path.write_text(with_headings(), encoding="utf-8")
    stop = 'no attribute "Ext ID" \\(ha.toml \\[requirements\\] id\\)'
    with pytest.raises(ImportStopped, match=stop) as stopped:
        imported_package(read(path), Mapping("Ext ID", "Requirement Text"), TOP)
    # the file's own names, to choose from (the button LED trial, 2026-12-20)
    assert "Its requirements have:\n  External ID" in str(stopped.value)


# ---------------------------------------------------------------- the command


@pytest.fixture
def design(tmp_path, monkeypatch):
    document = {"schemaVersion": "0.19", "package": design_package()}
    (tmp_path / "drone.json").write_text(json.dumps(document), encoding="utf-8")
    (tmp_path / "in.reqif").write_text(with_headings(), encoding="utf-8")
    (tmp_path / "ha.toml").write_text(SETTINGS, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def design_package() -> dict:
    system = {"name": "DroneSystem", "parts": [{"name": "fpga", "type": TOP}]}
    return {"name": "DroneSys", "partDefs": [{"name": TOP}, system]}


SETTINGS = """
[model]
paths = ["."]
top = "DroneFpga"

[requirements]
file = "in.reqif"
id = "External ID"
text = "Requirement Text"
"""


def test_the_command_writes_the_file_next_to_the_design(design, capsys):
    assert cli.main(["import-requirements"]) == 0
    said = capsys.readouterr().out
    assert f"wrote {design / OUTPUT}: 3 requirement(s) in 1 specification(s)" in said
    model = _JsonModel([design])
    assert [entry.identifier for entry in model.requirements] == [
        "FC-10",
        "FC-11",
        "FC-14",
    ]


def test_importing_again_changes_nothing(design, capsys):
    cli.main(["import-requirements"])
    before = (design / OUTPUT).read_text(encoding="utf-8")
    assert cli.main(["import-requirements"]) == 0
    assert "unchanged:" in capsys.readouterr().out
    assert (design / OUTPUT).read_text(encoding="utf-8") == before


def test_a_stop_writes_nothing(design, capsys):
    (design / "in.reqif").write_text("<notreqif/>", encoding="utf-8")
    assert cli.main(["import-requirements"]) == 1
    assert "not a ReqIF file" in capsys.readouterr().err
    assert not (design / OUTPUT).exists()


def test_without_a_model_it_says_what_ha_toml_needs(design, capsys):
    (design / "ha.toml").write_text('[model]\npaths = ["."]\n', encoding="utf-8")
    assert cli.main(["import-requirements"]) == 1
    assert "needs ha.toml with [model] paths and top" in capsys.readouterr().err


def test_without_requirements_settings_it_shows_them_to_copy(design, capsys):
    """The user, 2026-12-20: present the answer, don't make them look."""
    model = '[model]\npaths = ["."]\ntop = "DroneFpga"\n'
    (design / "ha.toml").write_text(model, encoding="utf-8")
    assert cli.main(["import-requirements"]) == 1
    lines = capsys.readouterr().err.splitlines()
    assert lines[0].startswith("error: ha.toml has no [requirements]; add")
    assert lines[1] == "  [requirements]"
    assert lines[2].startswith('  file = "requirements.reqif"')
    assert lines[-1] == "nothing written"


def test_a_partial_requirements_section_names_what_is_missing(design, capsys):
    settings = (design / "ha.toml").read_text(encoding="utf-8")
    without_text = "\n".join(
        line for line in settings.splitlines() if not line.startswith("text")
    )
    (design / "ha.toml").write_text(without_text, encoding="utf-8")
    assert cli.main(["import-requirements"]) == 1
    assert "ha.toml [requirements] has no text; add" in capsys.readouterr().err


@pytest.mark.parametrize(
    "written, name",
    [
        ("DGNC-SYS-001 Revision B — Section 5", "DGNC-SYS-001 Revision B - Section 5"),
        ("Café's  spec\n", "Cafes spec"),
    ],
)
def test_a_specification_name_becomes_plain_ascii(written, name):
    assert readable(written) == name


def test_a_file_not_exported_yet_says_where_it_goes(design, capsys):
    """ha new names requirements.reqif before there is one (2026-12-20)."""
    (design / "in.reqif").unlink()
    assert cli.main(["import-requirements"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: no in.reqif yet (")
    assert "export your requirements tool's ReqIF to it" in err

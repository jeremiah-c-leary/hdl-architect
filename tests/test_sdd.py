"""The SDD (DI-IPSC-81435A): `ha scaffold-sdd` writes doc/sdd/ with starting
text from the model, which is then the writer's; `ha gen sdd` puts it under
the DID's headings in build/sdd/sdd.md and sdd.docx, with the title page
from sdd_config.yaml and the system sheet drawn as sdd_context.svg."""

from __future__ import annotations

import json
import re
import zipfile

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.files import layout_file
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd import generate, scaffold
from hdl_architect.sdd.did import TAILORED_OUT
from hdl_architect.sdd.facts import design_settings, sdd_root
from settings_file import set_scaffold

FAMILY = "ZynqUltraScalePlusResources"  # the XCZU1CG's resources def

FILLED = {
    "title": "Software Design Document (SDD) for the Sensor Hub FPGA",
    "subtitle": "Volume 1: the design",
    "document_number": "LI-SDD-0042",
    "revision": "A",
    "date": "2026-12-13",
    "security_marking": "UNCLASSIFIED",
    "prepared_for": "Lorem Ipsum Program Office",
    "prepared_by": "Dolor Sit Engineering",
    "distribution_statement": "DISTRIBUTION STATEMENT A.",
}
LINK = "../../build/sdd/sdd_context.svg"
SECTION_1 = f"""\
# 1 Scope

## 1.1 Identification

Version 0.1.0.

## 1.2 System overview

The sensor hub reads four ADCs.

![Figure 1. The hub.]({LINK})

After the figure.

## 1.3 Document overview

No privacy considerations.
"""
SECTION_2 = """\
# 2 Referenced documents

## 2.1 Government documents

| Number | Title | Revision | Date |
|---|---|---|---|
| DI-IPSC-81435A | Software Design Description | A | 1999-12-15 |

## 2.2 Industry documents

| Number | Title | Revision | Date | Source |
|---|---|---|---|---|
| IEEE 1076-2019 | VHDL Language Reference Manual | 2019 | 2019-12-23 | IEEE |

## 2.3 Vendor documents

The vendors' documents, from the model.
"""
ADC_SHEET = {
    "documentNumber": "DS-0001",
    "title": "Adc data sheet",
    "revision": "B",
    "date": "2026-01-01",
    "source": "Example Devices",
}
DEVICE_ROWS = (
    "| DS891 | Zynq UltraScale+ MPSoC Data Sheet: Overview | 1.11.1 | 2025-03-18 "
    "| AMD, docs.amd.com/v/u/en-US/ds891-zynq-ultrascale-plus-overview |\n"
    "| DS925 | Zynq UltraScale+ MPSoC Data Sheet: DC and AC Switching "
    "Characteristics | 1.30 | 2026-07-09 "
    "| AMD, docs.amd.com/r/en-US/ds925-zynq-ultrascale-plus |\n"
    "| UG1085 | Zynq UltraScale+ Device Technical Reference Manual | 2.6 "
    "| 2026-10-28 | AMD, docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm |\n"
)
SECTION_3 = """\
# 3 CSCI-wide design decisions

Decisions for the whole hub.

## Industry-standard interfaces

AXI4-Lite throughout.

### Versions

AXI4-Lite as in the 2.2 specification.

## Vendor IP

None.
"""
SECTION_4 = """\
# 4 CSCI architectural design

The hub samples four ADCs and reports over AXI4-Lite.

| Mode | Rate |
|---|---|
| normal | 1 kHz |

## 4.1 CSCI components

The components.

## 4.2 Concept of execution

Sample, then report.

## 4.3 Interface design

AXI4-Lite.
"""
TOP_DESCRIPTION = "The sensor hub's FPGA: samples the ADCs."


@pytest.fixture
def design(tmp_path):
    """A new design (top SensorHubFpga on the XCZU1CG)."""
    create_design(tmp_path, "SensorHubFpga", "XCZU1CG")
    return tmp_path


def scaffold_sdd(design) -> None:
    assert scaffold.main(["--config", str(design / "ha.toml")]) == 0


def sdd_folder(design):
    """doc/sdd/: in the workspace that ha.toml names (a new design's ws/)."""
    return root(design) / "doc" / "sdd"


def out_folder(design):
    """build/sdd/, beside doc/sdd/: what ha gen sdd writes."""
    return root(design) / "build" / "sdd"


def root(design):
    return sdd_root(design_settings(str(design / "ha.toml")))


def section_file(design):
    return sdd_folder(design) / "sdd-section_1-Scope.md"


def section_2_file(design):
    return sdd_folder(design) / "sdd-section_2-Referenced_documents.md"


def section_3_file(design):
    return sdd_folder(design) / "sdd-section_3-CSCI-wide_design_decisions.md"


def section_4_file(design):
    return sdd_folder(design) / "sdd-section_4-CSCI_architectural_design.md"


def describe(design, part_def: str, text: str) -> None:
    sysml = str(design / "sysml")
    assert (
        ha(["op", "set_doc", f"def={part_def}", f"text={text}", "--path", sysml]) == 0
    )


def add_system_sheet(design) -> None:
    """SensorHub (a SystemPart) with the FPGA and an ADC (a HwPart) on it,
    placed in the layout."""
    sysml = str(design / "sysml")
    add_def = ["add-part-def", "SensorHub", "--kind", "SystemPart"]
    assert ha(add_def + ["--top", "SensorHubFpga", "--path", sysml]) == 0
    usage = ["add-part-usage", "SensorHub.FPGA", "--def", "SensorHubFpga"]
    assert ha(usage + ["--path", sysml]) == 0
    board_part = ["add-part-def", "Adc", "--kind", "HwPart", "--top", "SensorHubFpga"]
    assert ha(board_part + ["--path", sysml]) == 0
    assert ha(["add-part-usage", "SensorHub.ADC", "--def", "Adc", "--path", sysml]) == 0
    place = {"col": 0, "y": 80, "h": 100}
    beside = {"col": 1, "y": 80, "h": 100}
    sheet = {"columns": 2, "edge": {}, "parts": {"FPGA": place, "ADC": beside}}
    add_layouts(design, {"SensorHub": sheet, "SensorHubFpga": empty_sheet()})


def empty_sheet(*parts: str) -> dict:
    """A sheet layout with `parts` one under the other."""
    places = {
        part: {"col": 0, "y": 80 + 120 * row, "h": 100}
        for row, part in enumerate(parts)
    }
    return {"columns": 1, "edge": {}, "parts": places}


def add_layouts(design, sheets: dict) -> None:
    """Add (or replace) these sheets in the model file's layout."""
    path = layout_file(design / "sysml" / "sensor_hub_fpga.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    layout = json.loads(path.read_text()) if path.is_file() else {"sheets": {}}
    layout["sheets"].update(sheets)
    path.write_text(json.dumps(layout))


def fill_in(design, tailored: str = "[]") -> None:
    add_system_sheet(design)
    scaffold_sdd(design)
    config = sdd_folder(design) / "sdd_config.yaml"
    text = config.read_text()
    for key, value in FILLED.items():
        text = re.sub(rf"^  {key}: .*$", f'  {key}: "{value}"', text, flags=re.M)
    config.write_text(text.replace("tailored: []", f"tailored: {tailored}"))
    section_file(design).write_text(SECTION_1)
    section_2_file(design).write_text(SECTION_2)
    section_3_file(design).write_text(SECTION_3)
    section_4_file(design).write_text(SECTION_4)
    add_document(design, "Adc", ADC_SHEET)
    describe(design, "SensorHubFpga", TOP_DESCRIPTION)
    add_scenario(design)


def add_scenario(design) -> None:
    """One scenario, filed in a group, with its description, walked in the
    sequence diagram onto one step of a leaf (4.2 warns about a design
    without one, and draws it)."""
    sysml = str(design / "sysml")
    add_leaf = ["add-part-def", "Leaf", "--kind", "Rtl", "--top", "SensorHubFpga"]
    assert ha(add_leaf + ["--path", sysml]) == 0
    usage = ["add-part-usage", "SensorHubFpga.leaf", "--def", "Leaf"]
    assert ha(usage + ["--path", sysml]) == 0
    path = design / "sysml" / "sensor_hub_fpga.json"
    model = json.loads(path.read_text())
    package = model["package"]
    sample = {
        "name": "Software_samples_the_adcs",
        "doc": "The software asks for one sample of each ADC.",
    }
    operational = {"name": "Operational", "actionDefs": [sample]}
    own = {"name": "SensorHubFpgaScenarios", "packages": [operational]}
    package.setdefault("packages", []).append(own)
    for definition in package["partDefs"]:
        if definition["name"] == "Leaf":
            definition["actionDefs"] = [{"name": "Sample"}]
            definition["performs"] = [{"name": "sample", "type": "Sample"}]
        if definition["name"] == "SensorHubFpga":
            perform = {"name": "software_samples_the_adcs", "type": sample["name"]}
            definition.setdefault("performs", []).append(perform)
    path.write_text(json.dumps(model, indent=2))
    walk = [
        "op",
        "walk_step",
        "sheet=SensorHubFpga",
        "perform=software_samples_the_adcs",
        'from={"step": null, "port": null}',
        'at={"part": "leaf", "port": null}',
        "action=Sample",
        "performedAs=sample",
    ]
    assert ha(walk + ["--path", sysml]) == 0
    order_steps(path, "Software_samples_the_adcs", ["sample"])
    fill_in_leaf(design)


def fill_in_leaf(design) -> None:
    """What 4.1 asks of the leaf: its place on the sheet, description,
    library (a workspace core) and resource estimate."""
    add_layouts(design, {"SensorHubFpga": empty_sheet("leaf")})
    describe(design, "Leaf", "Samples the ADCs.")
    set_scaffold(design / "ha.toml", 'workspace = "ws"')
    core = design / "ws" / "leaf" / "leaf.core"
    core.parent.mkdir(parents=True)
    core.write_text(
        "CAPI=2:\nname: hub:lib:leaf:1.0.0\nfilesets:\n  rtl:\n"
        "    files: [leaf.vhd]\n    logical_name: hub_lib\n"
    )
    values = json.dumps({"lut": 40, "ff": 30})
    estimate = ["op", "set_estimate", "def=Leaf", f"family={FAMILY}"]
    sysml = str(design / "sysml")
    assert ha(estimate + [f"values={values}", "--path", sysml]) == 0
    text = design / "ws" / "leaf" / "doc" / "sdd" / "leaf.md"  # 5.x's (designer)
    text.parent.mkdir(parents=True)
    text.write_text("# Block diagram\n\nOne sampler per ADC.\n")


def order_steps(path, scenario: str, steps: list[str]) -> None:
    """The scenario's order (0.17), as the walk writes it for steps whose
    action defs have Steps of their own (Sample has none)."""
    model = json.loads(path.read_text())
    for definition in model["package"]["packages"][-1]["packages"][0]["actionDefs"]:
        if definition["name"] == scenario:
            definition["steps"] = [{"action": step} for step in steps]
    path.write_text(json.dumps(model, indent=2))


def add_document(design, part_def: str, values: dict) -> None:
    sysml = str(design / "sysml")
    document = ["op", "set_vendor_document", f"def={part_def}"]
    assert ha(document + [f"values={json.dumps(values)}", "--path", sysml]) == 0


def run_gen(design, capsys) -> tuple[int, str, str]:
    code = generate.main(["--config", str(design / "ha.toml")])
    out, err = capsys.readouterr()
    markdown = (out_folder(design) / "sdd.md").read_text()
    return code, markdown, err


def test_the_scaffold_starts_section_1_from_the_model(design, capsys):
    add_system_sheet(design)
    scaffold_sdd(design)
    section = section_file(design).read_text()
    assert section.startswith("# 1 Scope\n")
    figure = f"![Figure 1. The SensorHubFpga and the parts it connects to.]({LINK})"
    after_figure = section.split(figure)[1].split("## 1.3")[0]
    assert after_figure.count("\n\n") == 3  # two paragraphs after the figure
    assert "* Section 4 gives the CSCI architectural design" in section
    assert "describes the design of the SensorHubFpga.\n" in section


def test_the_scaffold_never_overwrites_the_writer_s_files(design, capsys):
    scaffold_sdd(design)
    section_file(design).write_text("mine")
    scaffold_sdd(design)
    assert section_file(design).read_text() == "mine"
    assert "kept" in capsys.readouterr().out


def test_without_a_system_sheet_the_scaffold_says_how_to_add_the_figure(design):
    without_system(design)
    scaffold_sdd(design)
    section = section_file(design).read_text()
    assert "No system sheet yet" in section
    outside_comments = re.sub(r"<!--.*?-->", "", section, flags=re.S)
    assert LINK not in outside_comments


def without_system(design) -> None:
    """Take out the system part def `ha new` makes."""
    path = design / "sysml" / "sensor_hub_fpga.json"
    model = json.loads(path.read_text())
    part_defs = model["package"]["partDefs"]
    model["package"]["partDefs"] = [d for d in part_defs if "System" not in d["name"]]
    path.write_text(json.dumps(model))


def test_a_fresh_scaffold_makes_a_draft_that_says_what_is_missing(design, capsys):
    scaffold_sdd(design)
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "title_page.document_number is empty" in err
    assert "1.1 still has the scaffold's filler text" in err
    assert err.count("1.2 still has") == 1
    assert "Document number: \\[not set: document number\\]" in markdown
    assert "* Section 7 holds notes, acronyms and terms." in markdown


def test_a_filled_in_sdd_has_no_warnings_and_its_word_file_repeats(design, capsys):
    fill_in(design)
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, "")
    assert "title: Software Design Document (SDD) for the Sensor Hub FPGA\n" in (
        markdown
    )
    assert "subtitle: 'Volume 1: the design'" in markdown
    expected = (
        "## 1.2 System overview\n\nThe sensor hub reads four ADCs.\n\n"
        "![Figure 1. The hub.](sdd_context.svg)\n\nAfter the figure."
    )
    assert expected in markdown
    out = out_folder(design)
    assert (out / "sdd_context.svg").is_file()
    first = (out / "sdd.docx").read_bytes()
    with zipfile.ZipFile(out / "sdd.docx") as word:
        assert "UNCLASSIFIED" in word.read("word/header1.xml").decode()
        assert "LI-SDD-0042    Rev A" in word.read("word/footer1.xml").decode()
        assert any(name.endswith(".svg") for name in word.namelist())
    run_gen(design, capsys)
    assert (out / "sdd.docx").read_bytes() == first


def test_a_picture_that_is_not_there_is_named(design, capsys):
    fill_in(design)
    section_file(design).write_text(SECTION_1.replace(LINK, "missing.svg"))
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "1.2: no picture missing.svg (yet)" in err


def test_a_tailored_paragraph_keeps_its_heading(design, capsys):
    fill_in(design, tailored='["1.3"]')
    code, markdown, err = run_gen(design, capsys)
    assert f"## 1.3 Document overview\n\n{TAILORED_OUT}" in markdown
    assert "No privacy considerations." not in markdown
    assert "1.3 is tailored out: its hand-written text is left out" in err


def test_a_typo_in_the_settings_is_an_error(design, capsys):
    scaffold_sdd(design)
    config = sdd_folder(design) / "sdd_config.yaml"
    config.write_text(config.read_text().replace("cdrl_item", "cdrl"))
    assert generate.main(["--config", str(design / "ha.toml")]) == 1
    assert "title_page: unknown key 'cdrl'" in capsys.readouterr().err


def test_hand_text_under_an_unknown_number_is_left_out(design, capsys):
    fill_in(design)
    section_file(design).write_text(SECTION_1 + "\n## 1.4 Extra\n\nStray text.\n")
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "1.4 is not a paragraph of this section" in err
    assert "Stray text." not in markdown


def test_the_scaffold_starts_the_title_off_and_the_writer_owns_it(design):
    scaffold_sdd(design)
    config = (sdd_folder(design) / "sdd_config.yaml").read_text()
    starting = 'title: "Software Design Description (SDD) for the SensorHubFpga"'
    assert starting in config
    assert 'subtitle: ""' in config


def test_the_scaffold_starts_section_2_with_three_tables(design):
    add_system_sheet(design)
    scaffold_sdd(design)
    section = section_2_file(design).read_text()
    assert section.startswith("# 2 Referenced documents\n")
    government = "| DI-IPSC-81435A | Data Item Description: Software Design "
    assert government + "Description (SDD) | A | 1999-12-15 |" in section
    assert "| Number | Title | Revision | Date | Source |" in section
    vendor = section.split("## 2.3 Vendor documents")[1]
    assert "HA writes this table on every run" in vendor
    assert "|" not in vendor  # the table is HA's, not the writer's


def test_2_3_lists_each_part_s_documents_from_the_model(design, capsys):
    fill_in(design)
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, "")
    assert markdown.index("# 1 Scope") < markdown.index("# 2 Referenced documents")
    expected = (
        "## 2.3 Vendor documents\n\nThe vendors' documents, from the model.\n\n"
        "| Number | Title | Revision | Date | Source |\n"
        "| --- | --- | --- | --- | --- |\n"
        + DEVICE_ROWS
        + "| DS-0001 | Adc data sheet | B | 2026-01-01 | Example Devices |"
    )
    assert expected in markdown


def test_a_part_with_no_documents_is_a_tbd_row_and_a_warning(design, capsys):
    fill_in(design)
    sysml = str(design / "sysml")
    remove = ["op", "set_vendor_document", "def=Adc", "name=document"]
    everything = json.dumps({field: "" for field in ADC_SHEET})
    assert ha(remove + [f"values={everything}", "--path", sysml]) == 0
    assert (
        ha(["op", "set_part_number", "def=Adc", "number=EX-ADC8", "--path", sysml]) == 0
    )
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "| TBD | Adc (EX-ADC8) data sheet | TBD | TBD |  |" in markdown
    assert "vendor_001: Adc: no vendor documents yet" in err


def test_a_hand_written_2_3_table_is_named(design, capsys):
    fill_in(design)
    hand_table = SECTION_2 + "\n| Number | Title |\n|---|---|\n| X | Y |\n"
    section_2_file(design).write_text(hand_table)
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "2.3 has a table of its own: HA writes this paragraph's table" in err


def test_the_scaffold_starts_section_3_with_example_decisions(design):
    add_system_sheet(design)
    scaffold_sdd(design)
    section = section_3_file(design).read_text()
    assert section.startswith("# 3 CSCI-wide design decisions\n")
    for title in ("Industry-standard interfaces", "Vendor IP", "Company IP"):
        assert f"\n## {title}\n" in section
    assert "\n## 3." not in section  # HA numbers them, not the writer


def test_ha_numbers_the_decisions_in_their_order(design, capsys):
    fill_in(design)
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, "")
    expected = (
        "# 3 CSCI-wide design decisions\n\nDecisions for the whole hub.\n\n"
        "## 3.1 Industry-standard interfaces\n\nAXI4-Lite throughout.\n\n"
        "### Versions\n\nAXI4-Lite as in the 2.2 specification.\n\n"
        "## 3.2 Vendor IP\n\nNone."
    )
    assert expected in markdown


def test_a_decision_left_as_filler_is_named(design, capsys):
    fill_in(design)
    section_3_file(design).write_text(SECTION_3.replace("None.", "TBD."))
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "3.2 Vendor IP still has the scaffold's filler text" in err


def test_a_decision_numbered_by_hand_is_left_out(design, capsys):
    fill_in(design)
    numbered = SECTION_3 + "\n## 3.9 Stray\n\nStray decision.\n"
    section_3_file(design).write_text(numbered)
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "3.9 is left out: HA numbers this section's paragraphs" in err
    assert "Stray decision." not in markdown


def add_subsystems(design) -> None:
    """Inside the top: SENSE (a Subsystem) holding FILTER (another
    Subsystem) holding a leaf; and a second FILTER usage in the top."""
    sysml = ["--path", str(design / "sysml")]
    top = ["--top", "SensorHubFpga"]
    for name in ("Sense", "Filter"):
        assert ha(["add-part-def", name, "--kind", "Subsystem", *top, *sysml]) == 0
    assert ha(["add-part-def", "Tap", "--kind", "Rtl", *top, *sysml]) == 0
    usages = (
        ("SensorHubFpga.SENSE", "Sense"),
        ("Sense.FILTER", "Filter"),
        ("Filter.TAP", "Tap"),
        ("SensorHubFpga.SPARE_FILTER", "Filter"),
    )
    for usage, definition in usages:
        assert ha(["add-part-usage", usage, "--def", definition, *sysml]) == 0
    add_layouts(
        design,
        {
            "SensorHubFpga": empty_sheet("SENSE", "SPARE_FILTER"),
            "Sense": empty_sheet("FILTER"),
            "Filter": empty_sheet("TAP"),
        },
    )


def test_the_scaffold_starts_section_4_with_its_introduction(design):
    scaffold_sdd(design)
    section = section_4_file(design).read_text()
    assert section.startswith("# 4 CSCI architectural design\n")
    words = " ".join(section.split())
    assert "HA writes the CSCI's components, from the model, in 4.1." in words
    assert "then the block diagrams (how the parts are connected" in words
    for number in ("4.1 CSCI components", "4.2 Concept of", "4.3 Interface"):
        assert f"## {number}" in section
    assert "\nb. Show the static" in section  # the DID's list, one item a line


def test_4_1_has_the_writer_s_text_then_the_deployment_and_block_diagrams(
    design, capsys
):
    fill_in(design)
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, "")  # a table in the prose is fine here
    expected = (
        "# 4 CSCI architectural design\n\n"
        "The hub samples four ADCs and reports over AXI4-Lite.\n\n"
        "| Mode | Rate |\n|---|---|\n| normal | 1 kHz |\n\n"
        "## 4.1 CSCI components\n\n"
        "The components.\n\n"
        "### Deployment diagram\n\n"
        "The deployment diagram shows every part usage in the design and where "
        "it is: each subsystem is a frame holding its part usages, and each "
        "part usage is coloured by its kind, as in the block diagrams. A dashed "
        "frame is a component subsystem.\n\n"
        "![Deployment diagram of SensorHubFpga.](sdd_deployment.svg)\n\n"
        "### Block diagram\n\n"
        "The block diagrams show how the parts are connected: the top level "
        "first, then each subsystem inside it. Under each diagram, each part "
        "def in it is described once, with the part usages (the boxes) that "
        "are of it.\n\n"
        "#### SensorHubFpga block diagram\n\n"
        "The sensor hub's FPGA: samples the ADCs.\n\n"
        "![Block diagram of SensorHubFpga.](sdd_block_SensorHubFpga.svg)\n\n"
        "##### Leaf\n\n"  # the part fill_in walks its scenario on
    )
    assert expected in markdown
    assert (out_folder(design) / "sdd_block_SensorHubFpga.svg").is_file()
    assert (out_folder(design) / "sdd_deployment.svg").is_file()


def test_each_sheet_has_its_diagram_then_each_part_def_on_it_once(design, capsys):
    fill_in(design)
    add_subsystems(design)
    describe(design, "Sense", "Senses.")
    code, markdown, err = run_gen(design, capsys)
    introduction = markdown.split("### Block diagram")[1].split("### Clock tree")[0]
    headings = re.findall(r"^#+ .*$", introduction, flags=re.M)
    assert headings == [
        "#### SensorHubFpga block diagram",
        "##### Leaf",  # the part fill_in walks its scenario on
        "##### Sense",
        "##### Filter",
        "#### Sense block diagram",
        "##### Filter",
        "#### Filter block diagram",
        "##### Tap",
    ]
    sense = introduction.split("##### Sense\n\n")[1].split("#####")[0]
    assert sense == (
        "Part usage: SENSE\n\nSenses.\n\n"
        "- Development status: New development, autogenerated\n"
        "- Library: \\[not scaffolded yet\\]\n"
        "- Resources (the sum of its parts): none\n\n"
    )
    sense_sheet = introduction.split("#### Sense block diagram\n\n")[1]
    assert sense_sheet.startswith("Senses.\n\n![Block diagram of Sense.]")
    filter_sheet = introduction.split("#### Filter block diagram\n\n")[1]
    assert filter_sheet.startswith("\\[no description yet\\]\n\n![")
    top_filter = introduction.split("##### Filter\n\n")[1].split("####")[0]
    assert top_filter.startswith("Part usage: SPARE\\_FILTER\n\n")
    assert err.count("description_001: Filter: no description yet") == 1
    assert "description_001: Tap: no description yet" in err
    assert "description_001: Sense:" not in err
    out = out_folder(design)
    names = sorted(picture.name for picture in out.glob("sdd_block_*.svg"))
    assert names == [
        "sdd_block_Filter.svg",
        "sdd_block_Sense.svg",
        "sdd_block_SensorHubFpga.svg",
    ]


def test_part_usages_of_one_part_def_share_its_entry(design, capsys):
    fill_in(design)
    add_subsystems(design)
    sysml = ["--path", str(design / "sysml")]
    assert ha(["add-part-usage", "Sense.TAP_2", "--def", "Tap", *sysml]) == 0
    assert ha(["add-part-usage", "Sense.TAP_3", "--def", "Tap", *sysml]) == 0
    usage_doc = ["op", "set_part_doc", "sheet=Sense", "part=TAP_3", "text=Spare."]
    assert ha(usage_doc + sysml) == 0
    add_layouts(design, {"Sense": empty_sheet("FILTER", "TAP_2", "TAP_3")})
    describe(design, "Tap", "Taps the signal.")
    code, markdown, err = run_gen(design, capsys)
    sense = markdown.split("#### Sense block diagram")[1].split("\n#### ")[0]
    tap = sense.split("##### Tap\n\n")[1]
    assert tap.startswith("Part usages: TAP\\_2, TAP\\_3\n\nTaps the signal.\n\n- ")
    assert tap.endswith("\n\nTAP\\_3: Spare.\n")


def test_a_block_diagram_of_a_part_def_no_longer_used_is_removed(design, capsys):
    fill_in(design)
    old = out_folder(design) / "sdd_block_Gone.svg"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text("<svg/>")
    run_gen(design, capsys)
    assert not old.exists()


def test_section_4_s_introduction_needs_no_text(design, capsys):
    fill_in(design)
    section_4_file(design).write_text(SECTION_4.split("The hub")[0] + "## 4.1 X\n\nY\n")
    code, markdown, err = run_gen(design, capsys)
    assert "4: no text" not in err
    assert "# 4 CSCI architectural design\n\n## 4.1 CSCI components" in markdown


def test_a_sheet_never_opened_in_ha_2_is_named_not_drawn(design, capsys):
    fill_in(design)
    add_subsystems(design)
    path = layout_file(design / "sysml" / "sensor_hub_fpga.json")
    layout = json.loads(path.read_text())
    del layout["sheets"]["Filter"]
    path.write_text(json.dumps(layout))
    code, markdown, err = run_gen(design, capsys)
    assert code == 1
    assert "4.1: no block diagram of Filter: Filter has no layout yet" in err
    assert "##### Filter" in markdown
    assert "\\[no block diagram yet\\]" in markdown
    assert not (out_folder(design) / "sdd_block_Filter.svg").exists()


def test_the_resource_table_is_small_lined_right_aligned_and_headed_centred(
    design, capsys
):
    """The user, 2026-12-15: 8 pt so the numbers do not wrap, a line between
    rows, the numbers right aligned and their headings centred."""
    fill_in(design)
    run_gen(design, capsys)
    with zipfile.ZipFile(out_folder(design) / "sdd.docx") as word:
        document = word.read("word/document.xml").decode()
        styles = word.read("word/styles.xml").decode()
    style = re.search(r'<w:style [^>]*w:styleId="SmallTable".*?</w:style>', styles)
    assert '<w:sz w:val="16"' in style.group(0)
    assert "<w:insideH " in style.group(0)
    tables = re.findall(r"<w:tbl>.*?</w:tbl>", document, flags=re.S)
    small = [table for table in tables if 'w:val="SmallTable"' in table]
    assert len(small) == 1
    rows = re.findall(r"<w:tr[ >].*?</w:tr>", small[0], flags=re.S)
    assert re.findall(r'<w:jc w:val="(\w+)"', rows[0]) == ["center"] * 7
    assert set(re.findall(r'<w:jc w:val="(\w+)"', rows[1])) == {"right"}
    others = [table for table in tables if table not in small]
    assert not any('w:val="center"' in table for table in others)


def test_figures_and_their_captions_are_centred_table_captions_not(design, capsys):
    """The user, 2026-12-17: "center the symbol" (5.x's Symbols are narrow)."""
    fill_in(design)
    run_gen(design, capsys)
    with zipfile.ZipFile(out_folder(design) / "sdd.docx") as word:
        styles = word.read("word/styles.xml").decode()
    for name, centred in (("Figure", True), ("ImageCaption", True), ("Caption", False)):
        style = re.search(
            rf'<w:style [^>]*w:styleId="{name}".*?</w:style>', styles, flags=re.S
        )
        assert ('<w:jc w:val="center"' in style.group(0)) is centred, name


def test_4_2_has_the_writer_s_text_then_the_fpga_s_scenarios(design, capsys):
    fill_in(design)
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, "")
    part = markdown.split("## 4.2 Concept of execution\n\n")[1].split("## 4.3")[0]
    assert part.startswith("Sample, then report.\n\nHow the parts of SensorHubFpga")
    assert "### 4.2.1 Operational\n\n#### 4.2.1.1 Scenario: Software samples" in part
    assert "The software asks for one sample of each ADC." in part
    picture = "sdd_scenario_software_samples_the_adcs.svg"
    assert f"![Sequence diagram of Software samples the adcs.]({picture})" in part
    drawn = (out_folder(design) / picture).read_text()
    assert ">1 sample</text>" in drawn and ">leaf</text>" in drawn


# ---------------------------------------------------------------- section 7


def section_7_file(design):
    return sdd_folder(design) / "sdd-section_7-Notes.md"


def test_the_scaffold_starts_section_7_with_acronyms_and_terms(design):
    """Section 7 is written by hand for now (section_7-structure.md,
    Decided 1): the scaffold starts it with real rows, not filler."""
    scaffold_sdd(design)
    section = section_7_file(design).read_text()
    assert section.startswith("# 7 Notes\n")
    assert "## Acronyms and abbreviations" in section
    assert "| CSCI | Computer Software Configuration Item |" in section
    assert "## Terms and definitions" in section
    assert "| Software unit |" in section


def test_ha_numbers_section_7_and_sorts_its_acronyms(design, capsys):
    fill_in(design)
    section_7_file(design).write_text(
        "# 7 Notes\n\nBackground.\n\n"
        "## Acronyms and abbreviations\n\n"
        "| Acronym | Meaning |\n|---|---|\n"
        "| TBD | To Be Determined |\n| GNSS | Global Navigation Satellite System |\n"
        "| fpga | Field-Programmable Gate Array |\n\n"
        "## Terms and definitions\n\n"
        "| Term | Definition |\n|---|---|\n| Zeta | last |\n| Alpha | first |\n"
    )
    code, markdown, err = run_gen(design, capsys)
    assert (code, err) == (0, ""), "TBD in the acronym table is not filler"
    expected = (
        "# 7 Notes\n\nBackground.\n\n"
        "## 7.1 Acronyms and abbreviations\n\n"
        "| Acronym | Meaning |\n|---|---|\n"
        "| fpga | Field-Programmable Gate Array |\n"
        "| GNSS | Global Navigation Satellite System |\n| TBD | To Be Determined |\n\n"
        "## 7.2 Terms and definitions\n\n"
        "| Term | Definition |\n|---|---|\n| Zeta | last |\n| Alpha | first |"
    )
    assert expected in markdown, "terms keep the writer's order"


def test_tbd_outside_the_acronym_table_is_still_filler(design, capsys):
    fill_in(design)
    section_7_file(design).write_text("# 7 Notes\n\nThe program name is TBD.\n")
    code, _, err = run_gen(design, capsys)
    assert code == 1
    assert "sdd-section_7-Notes.md: 7 still has the scaffold's filler text" in err

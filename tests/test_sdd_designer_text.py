"""A unit's own design text in the SDD's 5.x (sdd/designer_text.py; the
user, 2026-12-17): <unit's folder>/doc/sdd/<entity>.md, written once by
`ha scaffold` (its templates) or `ha scaffold-sdd` (a block made before),
shown after the generated parts with its headings moved under the 5.x."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.designer_text import (
    STARTER,
    DesignerTexts,
    headings_down,
    missing_files,
    starter_text,
)
from hdl_architect.sdd.units import Places

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = [
    ROOT / "templates" / "rtl-block" / "doc" / "sdd" / "{{ entity }}.md.jinja",
    ROOT / "templates" / "vendor-ip" / "doc" / "sdd" / "{{ entity }}.md.jinja",
]
UART = {"name": "Uart", "specializes": ["Rtl"]}
CORE = "CAPI=2:\nname: acme:drone:uart:1.0.0\n"


@pytest.fixture
def design(tmp_path):
    """A design with a Uart, and a workspace where the Uart has its core."""
    create_design(tmp_path / "design", "SensorHubFpga", "XCZU1CG")
    path = tmp_path / "design" / "sysml" / "sensor_hub_fpga.json"
    model = json.loads(path.read_text())
    model["package"]["partDefs"].append(UART)
    path.write_text(json.dumps(model))
    folder = tmp_path / "ws" / "components" / "uart"
    folder.mkdir(parents=True)
    (folder / "uart.core").write_text(CORE)
    return tmp_path


def texts_of(design: Path, ip_paths=()) -> tuple[DesignerTexts, dict]:
    model = _JsonModel([design / "design" / "sysml"])
    places = Places(list(ip_paths), design / "ws")
    uart, _ = model.get("Uart", "partDefs", "Uart")
    return DesignerTexts(model, places), uart


def text_file(design: Path) -> Path:
    return design / "ws" / "components" / "uart" / "doc" / "sdd" / "uart.md"


def write_text(design: Path, text: str) -> Path:
    path = text_file(design)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_templates_start_the_same_text_as_scaffold_sdd():
    for template in TEMPLATES:
        assert template.read_text() == STARTER.replace("{name}", "{{ name }}")


def test_the_file_is_in_the_unit_s_core_folder(design):
    texts, uart = texts_of(design)
    assert texts.path_of(uart) == text_file(design)


def test_its_headings_move_under_the_5_x_and_its_pictures_are_linked(design):
    picture = text_file(design).parent / "uart_block.svg"
    picture.parent.mkdir(parents=True)
    picture.write_text("<svg/>")
    write_text(design, "# Block diagram\n\n![Inside.](uart_block.svg)\n\n## Rx\n")
    texts, uart = texts_of(design)
    out = design / "design" / "gen" / "doc" / "sdd"
    out.mkdir(parents=True)
    assert texts.blocks(uart, out) == [
        "### Block diagram\n\n"
        "![Inside.](../../../../ws/components/uart/doc/sdd/uart_block.svg)\n\n"
        "#### Rx"
    ]
    assert texts.problems == []


def test_a_code_block_s_lines_are_not_headings():
    text = "# Logic\n\n```\n# a comment, not a heading\n```\n###### Deepest"
    assert headings_down(text) == (
        "### Logic\n\n```\n# a comment, not a heading\n```\n###### Deepest"
    )


def test_the_starter_text_is_shown_and_its_filler_warned_about(design):
    path = write_text(design, starter_text("Uart"))
    texts, uart = texts_of(design)
    shown = texts.blocks(uart, design)[0]
    assert "### Block diagram" in shown and "### Description" in shown
    assert texts.problems == [
        "5: Uart's design text still has the scaffold's filler text "
        f"(Lorem ipsum ...): {path}"
    ]


def test_a_picture_not_found_is_warned_about(design):
    path = write_text(design, "![Inside.](gone.svg)")
    texts, uart = texts_of(design)
    texts.blocks(uart, design)
    assert texts.problems == [f"5: Uart: no picture gone.svg (yet), in {path}"]


def test_no_file_says_so_and_scaffold_sdd_writes_it_once(design):
    texts, uart = texts_of(design)
    assert texts.blocks(uart, design) == ["\\[no design text yet\\]"]
    assert texts.problems == [
        f"5: Uart has no design text yet: {text_file(design)} "
        "(ha scaffold-sdd starts one)"
    ]
    assert missing_files(texts, [uart]) == {text_file(design): starter_text("Uart")}
    write_text(design, "mine")
    assert missing_files(texts, [uart]) == {}


def test_no_folder_yet_says_so_and_nothing_is_written(design):
    (design / "ws" / "components" / "uart" / "uart.core").unlink()
    texts, uart = texts_of(design)
    assert texts.blocks(uart, design) == ["\\[no design text yet\\]"]
    assert "5: Uart has no folder yet" in texts.problems[0]
    assert missing_files(texts, [uart]) == {}


def test_an_ip_s_file_is_in_its_own_folder_and_never_written(design):
    texts, uart = texts_of(design, ip_paths=[design / "design"])
    path = design / "design" / "doc" / "sdd" / "uart.md"
    assert texts.path_of(uart) == path
    texts.blocks(uart, design)
    assert texts.problems == [f"5: Uart has no design text yet: {path}"]
    assert missing_files(texts, [uart]) == {}

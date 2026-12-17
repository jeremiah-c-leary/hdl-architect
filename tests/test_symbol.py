"""A part def's Symbol (drawing/symbol.py; the user, 2026-12-17): the block
alone, its ports' names on short lines outside it; the sides its layout
gives (else the left); clocks and resets first; no port types, no kind."""

from __future__ import annotations

import json
import re
from pathlib import Path

from hdl_architect.core.files import layout_file
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.drawing.symbol import symbol_svg

DEFINITION = {
    "name": "Stamp",
    "specializes": ["Rtl"],
    "ports": [
        {"name": "out1", "type": "BitOut"},
        {"name": "clk", "type": "ClockIn"},
        {"name": "csr", "type": "BitIn"},
        {"name": "rst", "type": "ResetIn"},
        {"name": "spare"},
    ],
}
LAYOUT = {"ports": {"Stamp": {"csr": {"side": "right", "offset": 50}}}}


def drawn(tmp_path: Path, layout: dict | None = LAYOUT) -> str:
    """Stamp, added to a new design, its layout as given, drawn."""
    folder = tmp_path / "design"
    if not folder.exists():
        create_design(folder, "SensorHubFpga", "XCZU1CG")
        add_stamp(folder / "sysml", layout)
    model_file = folder / "sysml" / "sensor_hub_fpga.json"
    model = _JsonModel([folder / "sysml"])
    definition, _ = model.get("Stamp", "partDefs", "Stamp")
    return symbol_svg(model, definition, model_file)


def add_stamp(sysml: Path, layout: dict | None) -> None:
    path = sysml / "sensor_hub_fpga.json"
    document = json.loads(path.read_text())
    document["package"]["partDefs"].append(DEFINITION)
    path.write_text(json.dumps(document))
    layout_path = layout_file(path)
    old = json.loads(layout_path.read_text()) if layout_path.is_file() else {}
    old.setdefault("ports", {}).update((layout or {}).get("ports", {}))
    layout_path.parent.mkdir(parents=True, exist_ok=True)
    layout_path.write_text(json.dumps(old))


def texts(svg: str) -> list[tuple[str, str]]:
    """(text-anchor, text) of every label: "end" is left of the box."""
    return re.findall(r'text-anchor="(\w+)"[^>]*>([^<]*)</text>', svg)


def test_names_only_clocks_and_resets_first_sides_from_the_layout(tmp_path):
    assert texts(drawn(tmp_path)) == [
        ("middle", "Stamp"),
        ("end", "clk"),
        ("end", "rst"),
        ("end", "out1"),
        ("end", "spare"),
        ("start", "csr"),
    ]


def test_no_port_types_and_no_kind(tmp_path):
    svg = drawn(tmp_path)
    for word in ("ClockIn", "BitOut", "Rtl"):
        assert word not in svg


def test_with_no_layout_every_port_is_on_the_left(tmp_path):
    anchors = {anchor for anchor, _ in texts(drawn(tmp_path, layout=None))[1:]}
    assert anchors == {"end"}


def test_a_port_with_no_port_def_has_a_hollow_square(tmp_path):
    assert drawn(tmp_path).count('fill="#ffffff" stroke="#2b2f36"') == 1


def test_the_same_model_draws_the_same_bytes(tmp_path):
    assert drawn(tmp_path) == drawn(tmp_path)


def test_the_box_is_in_the_middle_of_the_picture(tmp_path):
    svg = drawn(tmp_path)
    width = float(re.search(r'<svg [^>]*width="([\d.]+)"', svg).group(1))
    box = re.search(r'<rect x="([\d.]+)" y="\d+" width="([\d.]+)"', svg)
    left, box_width = float(box.group(1)), float(box.group(2))
    assert abs(left - (width - left - box_width)) < 0.01

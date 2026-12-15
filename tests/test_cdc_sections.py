"""Section 4's Clock groups and Clock domain crossings (the user,
2026-12-14): the groups as a list with their justifications; each crossing
from where the signal starts to the part usage that uses it, past its
synchronizer, with its connection, mitigation and justification.

The crossings themselves are HA 2's rules (core/cdc.py; agreement:
tests/ha2/cdcagree.test.mjs)."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core.files import write_model_file
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.sdd.cdc_sections import cdc_sections

TOP = "DroneFpga"
GROUP = {
    "name": "MAIN",
    "type": "ClockGroup",
    "redefines": {"clocks": ["clk_pin"]},
    "doc": "The board's one oscillator.",
}
REVIEW = {
    "name": "sync_DISC_IN",
    "type": "CdcReview",
    "redefines": {
        "launch": "pps_pin",
        "capture": "sync.DISC_IN",
        "status": {"expr": "CdcStatus::mitigated"},
    },
    "doc": "Two flops settle it.",
}


def clocked(port: dict) -> dict:
    """`port`, synchronous to clk."""
    values = {"clock": "clk"}
    return {**port, "metadata": [{"type": "SynchronousTo", "values": values}]}


def asynchronous(port: dict) -> dict:
    return {**port, "metadata": [{"type": "Asynchronous"}]}


SYNC = {
    "name": "Sync",
    "doc": "Synchronizes a discrete into a clock domain.",
    "specializes": ["Rtl", "ClockDomainCrossing"],
    "ports": [
        {"name": "clk", "type": "ClockIn"},
        asynchronous({"name": "DISC_IN", "type": "BitIn"}),
        clocked({"name": "disc_out", "type": "BitOut"}),
    ],
}
RESET_SYNC = {
    "name": "RstSync",
    "doc": "Synchronizes a reset's release.",
    "specializes": ["Rtl", "ClockDomainCrossing"],
    "ports": [
        {"name": "clk", "type": "ClockIn"},
        {"name": "rst", "type": "ResetIn"},
        {"name": "rst_out", "type": "ResetOut", "redefines": {"clock_port": "clk"}},
    ],
}
CTRL = {
    "name": "Ctrl",
    "specializes": ["Rtl"],
    "ports": [
        {"name": "clk", "type": "ClockIn"},
        {"name": "rst", "type": "ResetIn", "redefines": {"clock_port": "clk"}},
        clocked({"name": "pps", "type": "BitIn"}),
    ],
}
SENSE = {
    "name": "Sense",
    "specializes": ["Subsystem"],
    "ports": [
        {"name": "clk", "type": "ClockIn"},
        {"name": "rst", "type": "ResetIn", "redefines": {"clock_port": "clk"}},
        clocked({"name": "pps", "type": "BitIn"}),
    ],
    "parts": [{"name": "ctrl", "type": "Ctrl"}],
    "bindings": [
        {"ends": ["clk", "ctrl.clk"]},
        {"ends": ["rst", "ctrl.rst"]},
        {"ends": ["pps", "ctrl.pps"]},
    ],
}
WIRES = [
    ("clk_pin", "sync.clk"),
    ("clk_pin", "rsync.clk"),
    ("clk_pin", "sense.clk"),
    ("pps_pin", "sync.DISC_IN"),
    ("rst_pin", "rsync.rst"),
]
CONNECTIONS = [("sync.disc_out", "sense.pps"), ("rsync.rst_out", "sense.rst")]


@pytest.fixture
def folder(tmp_path):
    """Pin pps_pin goes through synchronizer sync into subsystem sense's
    part ctrl; rst_pin through reset synchronizer rsync. One clock group,
    one review."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    if {"name": "PartMetadata::*"} not in package["imports"]:
        package["imports"].append({"name": "PartMetadata::*"})
    package["partDefs"] += [SYNC, RESET_SYNC, CTRL, SENSE]
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top.setdefault("ports", []).extend(
        [
            {"name": "clk_pin", "type": "ClockIn"},
            asynchronous({"name": "pps_pin", "type": "BitIn"}),
            {"name": "rst_pin", "type": "ResetIn"},
        ]
    )
    top.setdefault("parts", []).extend(
        [
            {"name": "sync", "type": "Sync"},
            {"name": "rsync", "type": "RstSync"},
            {"name": "sense", "type": "Sense"},
        ]
    )
    top.setdefault("bindings", []).extend({"ends": list(each)} for each in WIRES)
    top.setdefault("connections", []).extend(
        {"ends": list(each)} for each in CONNECTIONS
    )
    top.setdefault("attributes", []).extend([GROUP, REVIEW])
    write_model_file(path, doc)
    return tmp_path


def edit_top(folder, change) -> None:
    path = folder / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    change(next(d for d in doc["package"]["partDefs"] if d["name"] == TOP))
    write_model_file(path, doc)


def sections(folder) -> tuple[str, list[str]]:
    return cdc_sections(_JsonModel([folder]), TOP)


def part_of(text: str, heading: str) -> str:
    """The text under `heading`, to the next heading."""
    after = text.split(heading + "\n", 1)[1]
    return after.split("\n#", 1)[0]


def test_each_group_has_its_justification_and_its_clocks(folder):
    text, problems = sections(folder)
    groups = part_of(text, "## Clock groups")
    assert "**MAIN**: The board's one oscillator.\n\n- clk\\_pin" in groups
    assert "Not in a clock group" not in groups
    assert not [each for each in problems if "clock group" in each]


def test_a_clock_in_no_group_is_listed_last_and_warned(folder):
    edit_top(folder, lambda top: top["attributes"].remove(GROUP))
    text, problems = sections(folder)
    groups = part_of(text, "## Clock groups")
    assert "**Not in a clock group**\n\n- clk\\_pin" in groups
    assert any("clock clk_pin is in no clock group" in each for each in problems)


def test_a_group_without_a_justification_says_so(folder):
    def drop_doc(top):
        next(a for a in top["attributes"] if a["name"] == "MAIN").pop("doc")

    edit_top(folder, drop_doc)
    text, problems = sections(folder)
    assert "**MAIN**: \\[no justification yet\\]" in text
    assert any("clock group MAIN: no justification yet" in each for each in problems)


def test_a_crossing_runs_past_its_synchronizer_to_the_part_that_uses_it(folder):
    text, _ = sections(folder)
    table = part_of(text, "## Clock domain crossings")
    assert "| pps\\_pin | sense.ctrl.pps |" in table
    heading = "### pps\\_pin to sense.ctrl.pps"
    assert part_of(text, heading).strip().splitlines() == [
        "- From: pps\\_pin, asynchronous",
        "- To: sense.ctrl.pps, on clk\\_pin",
        "- Connection: BitIn, 1 bit",
        "- Mitigation: sync, a Sync: Synchronizes a discrete into a clock domain.",
        "- Justification: Two flops settle it.",
    ]


def test_a_reset_synchronizer_names_its_reset_and_how_many_it_feeds(folder):
    text, _ = sections(folder)
    table = part_of(text, "## Clock domain crossings")
    row = "| rst\\_pin | rsync.rst\\_out (1 part usage; see the Reset tree) |"
    assert row in table
    lines = part_of(text, "### rst\\_pin to rsync.rst\\_out").strip().splitlines()
    assert lines[1] == (
        "- To: rsync.rst\\_out (1 part usage; see the Reset tree), on clk\\_pin"
    )


def test_a_crossing_without_a_justification_says_so(folder):
    text, problems = sections(folder)
    lines = part_of(text, "### rst\\_pin to rsync.rst\\_out").strip().splitlines()
    assert lines[-1] == "- Justification: \\[no justification yet\\]"
    assert any(
        "crossing rst_pin to rsync.rst_out: no justification yet" in each
        for each in problems
    )


def test_a_vector_crossing_gives_its_bits(folder):
    def widen(top):
        pin = next(p for p in top["ports"] if p["name"] == "pps_pin")
        pin["type"], pin["redefines"] = "BitsIn", {"bits": 8}

    edit_top(folder, widen)
    text, _ = sections(folder)
    assert "- Connection: BitsIn, 8 bits" in text


def test_nothing_that_mitigates_it_is_a_warning(folder):
    def unwire(top):
        top["bindings"].remove({"ends": ["pps_pin", "sync.DISC_IN"]})
        top["bindings"].append({"ends": ["pps_pin", "sense.pps"]})
        top["connections"].remove({"ends": ["sync.disc_out", "sense.pps"]})

    edit_top(folder, unwire)
    text, problems = sections(folder)
    assert "| pps\\_pin | sense.ctrl.pps |" in text
    assert "- Mitigation: none" in part_of(text, "### pps\\_pin to sense.ctrl.pps")
    assert any("nothing mitigates it" in each for each in problems)


def test_no_crossings(tmp_path):
    create_design(tmp_path, TOP)
    text, problems = sections(tmp_path)
    assert "No clocks in the model yet." in text
    assert "No clock domain crossings in the model." in text
    assert problems == []


def test_the_same_model_gives_the_same_text(folder):
    assert sections(folder) == sections(folder)

"""The SDD's copy of HA 2's sequence diagram (drawing/sequence.py; the
scene itself is checked against HA 2's by tests/ha2/sequenceagree.test.mjs):
the gaps are drawn as ◌ and named for the warnings (the user, 2026-12-15:
"The reader needs to see the gap")."""

from __future__ import annotations

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.new_design import create_design
from hdl_architect.drawing.sequence import gaps_of, scene_of, sequence_svg

TOP = "SensorHubFpga"


def node(step: str, part: str, branches: list) -> dict:
    return {
        "step": step,
        "part": part,
        "actionDef": step.capitalize(),
        "accept": None,
        "wait": None,
        "branches": branches,
    }


def branch(state: str, items: list[str], at: dict | None = None, **more) -> dict:
    return {"port": "out", "state": state, "items": items, "at": at, "next": [], **more}


def scenario(*branches) -> dict:
    """One step on `ps`, its sends as `branches`."""
    first = node("write", "ps", list(branches))
    tree = {"paths": [{"node": first, "crossings": []}]}
    return {"name": "software_writes", "steps": [{"name": "write"}], "tree": tree}


def test_an_item_nothing_takes_yet_is_a_gap():
    action = scenario(branch("open", ["registerWrite"], {"part": "xbar", "port": "s0"}))
    scene = scene_of(action, {})
    assert [lane.id for lane in scene.lanes] == ["ps", "xbar"]
    assert gaps_of(scene) == ["nothing takes registerWrite at xbar yet"]


def test_an_unwired_send_is_a_gap():
    action = scenario(branch("unwired", ["level"]))
    assert gaps_of(scene_of(action, {})) == ["level from ps.out has no wire"]


def test_the_gap_is_drawn_as_an_open_circle(tmp_path):
    create_design(tmp_path, TOP, "XCZU1CG")
    model = _JsonModel([tmp_path / "sysml"])
    action = scenario(branch("open", ["registerWrite"], {"part": "xbar", "port": "s0"}))
    drawn = sequence_svg(model, TOP, action)
    assert 'stroke-dasharray="2 2"' in drawn  # the ◌
    assert ">registerWrite</text>" in drawn
    assert ">1 write</text>" in drawn

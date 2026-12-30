"""Internal steps (schema 0.22; the user, 2026-12-29): something a part does
inside itself, with no port, written as the text of an action step:
`then action storeTheSample { doc /* store the sample */ }`. On the DAC
tune of tests/test_action_body.py (fixture ha2/fixtures/dac_body)."""

import shutil

import pytest

from hdl_architect.core.action_body import body_problems
from hdl_architect.core.scenario_tree import segments_of
from hdl_architect.generators import sysml
from test_action_body import ACTION, FIXTURE, Session, with_items


@pytest.fixture
def dac(tmp_path) -> Session:
    shutil.copytree(FIXTURE.parent, tmp_path / "dac")
    return Session(tmp_path / "dac")


REMEMBER = "remember the tune is started"
STEPS = [
    {
        "loop": [
            {"accept": "Assert", "via": "prepare_tune"},
            {"send": "tuneMode", "via": "dac_spi"},
            {"doc": REMEMBER},
            {"accept": "Deassert", "via": "start_tune"},
            {
                "fork": [
                    {"send": "stopWrite", "via": "dac_spi"},
                    {"doc": "forget the tune"},
                ]
            },
        ]
    }
]


def text_of(session) -> str:
    session.saved()  # validates the file against the schema
    return "\n".join(sysml.package(session.doc["package"])[0])


def test_an_internal_step_is_an_action_with_its_text(dac):
    with_items(dac)
    dac.body(STEPS)
    assert dac.doc["schemaVersion"] == "0.22"
    text = text_of(dac)
    assert "                then action rememberTheTuneIsStarted {" in text
    assert f"                    doc /* {REMEMBER} */" in text
    assert "                action forgetTheTune {" in text
    assert "                first forgetTheTune then join1;" in text


def test_an_internal_step_is_no_problem_and_survives_a_port_deleted(dac):
    with_items(dac)
    dac.body(STEPS)
    problems = [p["text"] for p in body_problems(dac.model, ACTION)]
    assert not any("internal" in text for text in problems), problems
    dac.run("delete_port", **{"def": "DacController", "port": "start_tune"})
    loop = dac.action["steps"][0]["loop"]
    assert {"doc": REMEMBER} in loop


def test_an_empty_text_is_refused(dac):
    with_items(dac)
    assert dac.refused("set_action_body", action=ACTION, steps=[{"doc": ""}]) == (
        "bad_step"
    )


def test_the_tree_carries_the_internal_steps_with_their_segment(dac):
    with_items(dac)
    dac.body(STEPS)
    segments = segments_of(dac.action)
    assert segments[0].internal == [REMEMBER]
    assert segments[1].internal == ["forget the tune"]
    assert [send.item for send in segments[1].sends] == ["stopWrite"]

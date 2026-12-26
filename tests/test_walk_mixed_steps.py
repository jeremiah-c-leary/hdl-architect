"""The walk where the drone's crossbar swap stopped it (the user, 2026-12-26):

- Several part defs each own an action def of the same name (every crossbar
  IP owns a ForwardWrite). The walk sends the bare name; it means the one
  the arriving part's def owns, not an ambiguous one.
- A step that sends from steps of its own (the PS's `send registerWrite via
  FPD_CSR_2`) leads to a part whose action def has parameters (the
  crossbar's ForwardWrite, its items tied to ports by flows). There is no
  item to link, so the step joins the order and the hand-off is found over
  the wire.

The design is fixtures/walk_steps, changed here: the DAC controller also
forwards the kick (ForwardKick, by parameters: prepare_tune in, transmit
out), and a second controller def owns a TuneDac of its own.
"""

import pytest

from test_walk_on_steps import Session, design, walk

_ = design  # a fixture, used by name


def forward_kick() -> dict:
    return {
        "name": "ForwardKick",
        "parameters": [
            {"name": "kick", "direction": "in", "type": "Assert"},
            {"name": "kick_2", "direction": "out", "type": "Assert"},
        ],
    }


def kick_flows() -> list[dict]:
    return [
        {"from": "prepare_tune.assertion", "to": "forwardKick.kick"},
        {"from": "forwardKick.kick_2", "to": "transmit.assertion"},
    ]


def other_controller(controller: dict) -> dict:
    """Another def that owns a TuneDac too (not on the sheet)."""
    other = {key: controller[key] for key in ("specializes", "ports")}
    other["name"] = "OtherController"
    other["actionDefs"] = [dict(controller["actionDefs"][0], doc="Not this one.")]
    other["performs"] = [{"name": "tuneDac", "type": "TuneDac"}]
    return other


@pytest.fixture
def mixed(design) -> Session:
    part_defs = design.doc["package"]["partDefs"]
    controller = part_defs[0]
    part_defs.append(other_controller(controller))
    controller["actionDefs"].append(forward_kick())
    controller["performs"].append({"name": "forwardKick", "type": "ForwardKick"})
    controller["flows"] = kick_flows()
    design.saved()
    return Session(design.folder)


def kick_first(session: Session) -> str:
    return walk(
        session,
        {"step": None, "port": "go"},
        {"part": "SEQ", "port": "go"},
        ("KickTune", "prepare"),
    )


def test_a_bare_name_means_the_action_def_of_the_part_it_arrives_at(mixed):
    first = kick_first(mixed)
    walk(
        mixed,
        {"step": first, "port": "prepare"},
        {"part": "DAC_CTRL", "port": "prepare_tune"},
        ("TuneDac", "dac_spi"),
    )
    assert [a["type"] for a in mixed.scenario["actions"]] == [
        "Sequencer::KickTune",
        "DacController::TuneDac",
    ]
    assert mixed.report()["problems"] == []


def test_a_step_that_sends_from_its_steps_leads_to_one_with_parameters(mixed):
    first = kick_first(mixed)
    walk(
        mixed,
        {"step": first, "port": "prepare"},
        {"part": "DAC_CTRL", "port": "prepare_tune"},
        ("ForwardKick", "transmit"),
    )
    assert mixed.scenario["steps"] == [
        {"action": "kickTune"},
        {"action": "forwardKick", "after": "kickTune"},
    ]
    assert "flows" not in mixed.scenario  # nothing to link: found over the wire
    report = mixed.report()
    assert report["problems"] == []
    found = [
        (flow["source"], flow["sourceItem"], flow["target"], flow["wired"])
        for flow in report["actions"][0]["flows"]
    ]
    assert ("kickTune", "kick", "forwardKick", True) in found

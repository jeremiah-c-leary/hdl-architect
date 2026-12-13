"""A port carries an item under its own name (agent trial, 2026-12-13).

The trial's scenario took two Asserts in, by prepare_tune and by start_tune.
Its second item was named assertion_2 (its first `assertion` was taken), and
saying which port it comes in by made the FPGA's start_tune pin carry a new
`in item assertion_2 : Assert`, beside the `assertion` its interface (BitIn)
already has. The pin changed although nothing about the pin was asked.
Now the port's own item that fits (direction, item def) carries it.
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "dac_body"
SHEET = "DacFpga"


@pytest.fixture
def model(tmp_path) -> ops.Model:
    shutil.copytree(FIXTURE, tmp_path / "dac")
    model = ops.Model(read_model_files([tmp_path / "dac"]))
    ops.run(model, "add_action", {"sheet": SHEET, "name": "SoftwareTunesTheDac"})
    return model


def scenario_item(model, name: str, direction: str, type_: str) -> None:
    args = {"action": "SoftwareTunesTheDac", "name": name}
    ops.run(model, "add_action_item", {**args, "direction": direction, "type": type_})


def came_in_by(model, item: str, port: str) -> None:
    via = {"def": SHEET, "perform": "softwareTunesTheDac", "item": item, "port": port}
    ops.run(model, "set_item_port", via)


def sheet(model) -> dict:
    return model.part_def(SHEET)[2]


def port(model, name: str) -> dict:
    return next(each for each in sheet(model)["ports"] if each["name"] == name)


def test_a_differently_named_item_uses_the_ports_own_item(model):
    scenario_item(model, "assertion_2", "in", "Assert")
    came_in_by(model, "assertion_2", "start_tune")
    assert "items" not in port(model, "start_tune")
    assert {
        "from": "start_tune.assertion",
        "to": "softwareTunesTheDac.assertion_2",
    } in sheet(model)["flows"]


def test_the_item_def_picks_the_ports_item(model):
    scenario_item(model, "stopped", "in", "Deassert")
    came_in_by(model, "stopped", "start_tune")
    assert "items" not in port(model, "start_tune")
    flow = sheet(model)["flows"][-1]
    assert flow["from"] == "start_tune.deassertion"


def test_an_item_the_port_cannot_carry_is_still_added(model):
    scenario_item(model, "word", "in", "SpiWrite")
    came_in_by(model, "word", "start_tune")
    assert port(model, "start_tune")["items"] == [
        {"name": "word", "direction": "in", "type": "SpiWrite"}
    ]

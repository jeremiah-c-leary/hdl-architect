"""A leaf action def's body (core.action_body, schema 0.16): the user's DAC
tune (2026-12-11), written through ops.run as HA 2's Action defs tab does,
on a small design of its own (tests/ha2/fixtures/dac_body): a DAC
controller with two discrete inputs (BitIn), a discrete output (BitOut) and
an SPI port, on the library's port and item defs; DacSpiWrite :> SpiWrite
has the address and data (the library's SpiWrite has none)."""

import json
import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.action_body import body_problems
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.generators import sysml

DAC = "DacController"
ACTION = "TuneDac"

# The design, shared with the browser test (tests/ha2/actionbody.test.mjs).
FIXTURE = Path(__file__).resolve().parent / "ha2" / "fixtures" / "dac_body" / "dac.json"

# The user's Gherkin (When, Then, And; it repeats), as SysML steps.
STEPS = [
    {
        "loop": [
            {"accept": "Assert", "via": "prepare_tune"},
            {"send": "tuneMode", "via": "dac_spi"},
            {"send": "bandSelect", "via": "dac_spi"},
            {"send": "frequency", "via": "dac_spi"},
            {"accept": "Assert", "via": "start_tune"},
            {"send": "startWrite", "via": "dac_spi"},
            {"accept": "Deassert", "via": "start_tune"},
            {
                "fork": [
                    {"send": "stopWrite", "via": "dac_spi"},
                    {"send": "transmitOff", "via": "transmit"},
                ]
            },
        ]
    }
]

ITEMS = [  # name, item def, values (the user typed hex: 0xA4, 0x5676)
    ("tuneMode", "DacSpiWrite", {"address": 0x0F, "data": 0x4}),
    ("bandSelect", "DacSpiWrite", {"address": 0x05, "data": 0x1}),
    ("frequency", "DacSpiWrite", {"address": 0xA4, "data": 0x5676}),
    ("startWrite", "DacSpiWrite", {"address": 0x06, "data": 0x1}),
    ("stopWrite", "DacSpiWrite", {"address": 0x06, "data": 0x0}),
    ("transmitOff", "Deassert", {}),
]


class Session:
    """The model file of one scratch copy, edited by operations."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    def refused(self, operation: str, /, **args) -> str:
        with pytest.raises(ops.OpError) as refusal:
            self.run(operation, **args)
        return refusal.value.code

    @property
    def doc(self) -> dict:
        return next(doc for file, doc in self.docs.items() if file.endswith("dac.json"))

    @property
    def action(self) -> dict:
        return self.doc["package"]["partDefs"][0]["actionDefs"][0]

    def body(self, steps=STEPS) -> ops.Result:
        return self.run("set_action_body", action=ACTION, steps=steps)

    def saved(self):
        """Write the file and load it (which validates it against the schema)."""
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        return _load_ir_json([self.folder], DAC)


@pytest.fixture
def dac(tmp_path) -> Session:
    shutil.copytree(FIXTURE.parent, tmp_path / "dac")
    return Session(tmp_path / "dac")


def with_items(session: Session) -> Session:
    for name, type_, values in ITEMS:
        session.run("add_body_item", action=ACTION, type=type_, name=name)
        if values:
            session.run("set_body_item", action=ACTION, item=name, values=values)
    return session


def tuned(session: Session) -> Session:
    with_items(session)
    session.body()
    return session


def test_the_dac_tune_is_written_as_the_file_and_the_text_have_it(dac):
    tuned(dac)
    assert dac.doc["schemaVersion"] == "0.16"
    assert dac.action["items"][2] == {
        "name": "frequency",
        "type": "DacSpiWrite",
        "values": {"address": 164, "data": 22134},
    }, "decimal in the file"
    assert dac.action["steps"] == STEPS
    dac.saved()
    text = "\n".join(sysml.package(dac.doc["package"])[0])
    assert "            item frequency : DacSpiWrite {" in text
    assert "                attribute :>> address = 164;" in text
    assert "            then loop {" in text
    assert "                then accept : Assert via prepare_tune;" in text
    assert "                then send tuneMode via dac_spi;" in text
    assert "                then fork fork1;" in text
    assert (
        "                action sendTransmitOff send transmitOff via transmit;" in text
    )
    assert "                first sendStopWrite then join1;" in text
    assert body_problems(dac.model, ACTION) == []


def test_no_steps_is_no_body(dac):
    tuned(dac)
    dac.body(steps=[])
    assert "steps" not in dac.action


def test_an_item_is_named_after_its_item_def_and_its_values_checked(dac):
    first = dac.run("add_body_item", action=ACTION, type="DacSpiWrite")
    second = dac.run("add_body_item", action=ACTION, type="DacSpiWrite")
    assert (first.data["name"], second.data["name"]) == ("dacSpiWrite", "dacSpiWrite2")
    item = dict(action=ACTION, item="dacSpiWrite")
    assert dac.refused("set_body_item", **item, values={"length": 1}) == "not_found"
    assert dac.refused("set_body_item", **item, values={"data": -1}) == "bad_value"
    assert dac.refused("set_body_item", **item, values={"data": "4"}) == "bad_value"
    assert dac.refused("set_body_item", **item, name="dacSpiWrite2") == "exists"
    assert dac.refused("add_body_item", action=ACTION, type="Nothing") == "not_found"
    dac.run("set_body_item", **item, values={"data": 4, "address": 15})
    dac.run("set_body_item", **item, values={"data": None})
    assert dac.action["items"][0]["values"] == {"address": 15}
    changed = dac.run("set_body_item", **item, type="Assert")
    assert changed.notes == ["Dropped address: Assert has no such attribute."]
    assert dac.action["items"][0] == {"name": "dacSpiWrite", "type": "Assert"}


def test_renaming_or_deleting_an_item_follows_into_the_steps(dac):
    tuned(dac)
    dac.run("set_body_item", action=ACTION, item="stopWrite", name="writeStop")
    fork = dac.action["steps"][0]["loop"][-1]["fork"]
    assert fork[0] == {"send": "writeStop", "via": "dac_spi"}
    deleted = dac.run("delete_body_item", action=ACTION, item="writeStop")
    assert deleted.notes == ["Removed 1 step(s) that sent writeStop."]
    last = dac.action["steps"][0]["loop"][-1]
    assert last == {
        "send": "transmitOff",
        "via": "transmit",
    }, "a fork of one is its step"


def test_a_port_renamed_or_deleted_follows_into_the_steps(dac):
    tuned(dac)
    dac.run("rename_port", **{"def": DAC, "old": "start_tune", "new": "tune"})
    loop = dac.action["steps"][0]["loop"]
    assert loop[4] == {"accept": "Assert", "via": "tune"}
    deleted = dac.run("delete_port", **{"def": DAC, "port": "tune"})
    assert "Removed 2 step(s) of TuneDac that used tune." in deleted.notes
    assert len(dac.action["steps"][0]["loop"]) == 6


def test_an_item_def_renamed_follows_into_the_whens(dac):
    tuned(dac)
    dac.run("rename_def", old="Assert", new="Asserted")
    assert dac.action["steps"][0]["loop"][0] == {
        "accept": "Asserted",
        "via": "prepare_tune",
    }
    dac.saved()


def test_steps_that_cannot_be_written_are_refused(dac):
    with_items(dac)
    before = json.dumps(dac.doc)
    bad = [
        [{"fork": [{"send": "tuneMode", "via": "dac_spi"}]}],  # a fork of one
        [{"send": "tuneMode"}],  # no port
        [{"send": "tuneMode", "accept": "Assert", "via": "dac_spi"}],
        [{"loop": [{"when": "Assert", "via": "prepare_tune"}]}],  # HA's word
        [{"send": "nothing", "via": "dac_spi"}],
        [{"loop": [{"accept": "Nothing", "via": "prepare_tune"}]}],
        [{"send": "tuneMode", "via": "no_port"}],
    ]
    codes = [dac.refused("set_action_body", action=ACTION, steps=s) for s in bad]
    assert codes == ["bad_step"] * 4 + ["not_found"] * 3
    assert json.dumps(dac.doc) == before


def test_problems_are_flagged_not_refused(dac):
    """The mockup's ⚠: a port that does not carry the item that way, an item
    no step sends, a loop with no accept. A step is found by its path."""
    with_items(dac)
    dac.body(
        steps=[
            {"send": "tuneMode", "via": "transmit"},
            {"loop": [{"accept": "Assert", "via": "dac_spi"}]},
        ]
    )
    problems = body_problems(dac.model, ACTION)
    assert problems[:2] == [
        {"step": [0], "text": "transmit carries no DacSpiWrite out."},
        {"step": [1, 0], "text": "dac_spi carries no Assert in."},
    ]
    assert {"step": None, "text": "No step sends frequency."} in problems
    dac.body(steps=[{"loop": [{"send": "tuneMode", "via": "dac_spi"}]}])
    assert {
        "step": None,
        "text": "A loop with no accept: it would run again and again at once.",
    } in body_problems(dac.model, ACTION)


def test_an_action_def_of_no_part_def_has_no_body(dac):
    dac.doc["package"]["actionDefs"] = [{"name": "Loose"}]
    dac.model.reindex()
    assert dac.refused("add_body_item", action="Loose", type="Assert") == "not_owned"


def test_a_copy_has_everything_but_the_name_and_is_performed_under_its_name(dac):
    # The user, 2026-12-12: the crossbar forwards to each manager in an action
    # def of its own: copy, change the port; the perform follows by itself.
    tuned(dac)
    dac.run("copy_action_def", **{"def": DAC, "action": ACTION, "name": "TuneDacFast"})
    owner = dac.doc["package"]["partDefs"][0]
    original, made = owner["actionDefs"]
    assert made["name"] == "TuneDacFast"
    assert {**made, "name": ACTION} == original
    made["steps"][0]["loop"][0]["via"] = "start_tune"
    assert original["steps"] == STEPS, "a copy, not the same steps"
    assert owner["performs"] == [
        {"name": "tuneDac", "type": ACTION},
        {"name": "tuneDacFast", "type": "TuneDacFast"},
    ]
    dac.saved()
    assert (
        dac.refused("copy_action_def", **{"def": DAC, "action": ACTION, "name": ACTION})
        == "exists"
    )
    assert (
        dac.refused("copy_action_def", **{"def": DAC, "action": ACTION, "name": "9x"})
        != ""
    )

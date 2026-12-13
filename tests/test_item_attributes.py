"""An item def's attributes, by operation (agent trial, 2026-12-13).

The trial could not say "a DAC write carries a register address and a data
value": no operation gave an item def attributes, and the library's item
defs have none, so no item could have values. add_item_attribute and
delete_item_attribute say it; a library item def is refused, with how to
make a kind of it instead.
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.generators import sysml

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "dac_body"


class Design:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    def item_def(self, name: str) -> dict:
        return self.model.item_defs.get(name)[2]

    def save(self) -> None:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        _load_ir_json([self.folder], "DacFpga")  # validates against the schema


@pytest.fixture
def design(tmp_path) -> Design:
    shutil.copytree(FIXTURE, tmp_path / "dac")
    made = Design(tmp_path / "dac")
    made.run("add_item_def", top="DacFpga", name="DacWrite", specializes="SpiWrite")
    return made


def test_a_kind_of_spi_write_gets_an_address_and_data(design):
    design.run("add_item_attribute", **{"def": "DacWrite", "name": "address"})
    result = design.run(
        "add_item_attribute", **{"def": "DacWrite", "name": "data", "doc": "16 bits"}
    )
    assert result.notes == ["DacWrite now has attribute data (a whole number)."]
    assert design.item_def("DacWrite")["attributes"] == [
        {"name": "address", "type": "ScalarValues::Integer"},
        {"name": "data", "type": "ScalarValues::Integer", "doc": "16 bits"},
    ]
    design.save()


def test_an_item_of_it_takes_values(design):
    design.run("add_item_attribute", **{"def": "DacWrite", "name": "address"})
    design.run("add_body_item", action="TuneDac", type="DacWrite", name="tuneMode")
    design.run(
        "set_body_item", action="TuneDac", item="tuneMode", values={"address": 15}
    )
    design.save()
    tune = design.model.action_defs.get("TuneDac")[2]
    assert tune["items"][0]["values"] == {"address": 15}
    doc = next(doc for file, doc in design.docs.items() if file.endswith("dac.json"))
    text = "\n".join(sysml.package(doc["package"])[0])
    assert "item tuneMode : DacWrite {" in text
    assert "attribute :>> address = 15;" in text


def test_the_librarys_item_def_is_refused_with_what_to_do(design):
    with pytest.raises(ops.OpError, match="make a kind of it"):
        design.run("add_item_attribute", **{"def": "RegisterWrite", "name": "address"})


def test_a_name_taken_by_a_kind_of_it_or_its_general_is_refused(design):
    design.run("add_item_attribute", **{"def": "DacWrite", "name": "address"})
    with pytest.raises(ops.OpError, match="already has"):
        design.run("add_item_attribute", **{"def": "DacWrite", "name": "address"})
    design.run(
        "add_item_def", top="DacFpga", name="DacStartWrite", specializes="DacWrite"
    )
    with pytest.raises(ops.OpError, match="already has"):
        design.run("add_item_attribute", **{"def": "DacStartWrite", "name": "address"})


def test_deleting_it_drops_the_values(design):
    design.run("add_item_attribute", **{"def": "DacWrite", "name": "address"})
    design.run("add_body_item", action="TuneDac", type="DacWrite", name="tuneMode")
    design.run(
        "set_body_item", action="TuneDac", item="tuneMode", values={"address": 15}
    )
    result = design.run(
        "delete_item_attribute", **{"def": "DacWrite", "name": "address"}
    )
    assert result.notes == [
        "Removed DacWrite's attribute address.",
        "Dropped its value from TuneDac.tuneMode.",
    ]
    assert "attributes" not in design.item_def("DacWrite")
    tune = design.model.action_defs.get("TuneDac")[2]
    assert "values" not in tune["items"][0]
    design.save()

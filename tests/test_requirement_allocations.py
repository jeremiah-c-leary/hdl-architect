"""Allocating requirements (schema 0.20; SDD section 6, slice 3): to a
scenario or a part usage, written in the FPGA part def, or to a part def
(`to self`, every usage), written in the part def; the file that holds the
allocation imports the requirements recursively (`Root::**`)."""

from __future__ import annotations

import copy
import json

import pytest

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.ops import Model, OpError, run
from hdl_architect.generators import sysml

TOP = "DroneFpga"
DESIGN = "drone.json"
SHARED = "library/shared.json"
REQUIREMENTS = "drone_requirements.json"
IMPORT = {"name": "DroneRequirements::**"}


def requirement(identifier: str) -> dict:
    return {"name": identifier.replace("-", "_"), "shortName": identifier}


def requirements_package() -> dict:
    spec = {"name": "Spec A - Section 5", "requirements": []}
    spec["requirements"] = [requirement("FC-14"), requirement("FC-20")]
    return {"name": "DroneRequirements", "packages": [spec]}


def design_package() -> dict:
    top = {
        "name": TOP,
        "parts": [{"name": "sensors", "type": "Sensors"}],
        "performs": [{"name": "receiverLost", "type": "ReceiverLost"}],
        "allocations": [{"from": "receiverLost.raise", "to": "sensors.sync.lost"}],
    }
    sensors = {"name": "Sensors", "parts": [{"name": "sync", "type": "Sync"}]}
    return {
        "name": "DroneSys",
        "imports": [{"name": "Shared::*"}],
        "partDefs": [top, sensors],
        "actionDefs": [{"name": "ReceiverLost"}],
    }


def shared_package() -> dict:
    return {"name": "Shared", "partDefs": [{"name": "Sync"}]}


def documents() -> dict:
    found = {}
    for file, package in (
        (DESIGN, design_package()),
        (SHARED, shared_package()),
        (REQUIREMENTS, requirements_package()),
    ):
        found[file] = {"schemaVersion": "0.19", "package": package}
    return found


@pytest.fixture
def model():
    return Model(documents())


def allocate(model, **target):
    return run(
        model, "allocate_requirement", {"top": TOP, "requirement": "FC_14", **target}
    )


def remove(model, **target):
    arguments = {"top": TOP, "requirement": "FC_14", **target}
    return run(model, "remove_requirement_allocation", arguments)


def definition(model, name):
    return model.part_def(name)[2]


def requirement_allocations(model, name):
    found = definition(model, name).get("allocations", [])
    return [each for each in found if each["from"].startswith("FC_")]


# ---------------------------------------------------------------- allocating


def test_a_scenario_is_allocated_in_the_fpga_part_def(model):
    result = allocate(model, to="receiverLost")
    assert result.changed == [DESIGN]
    assert requirement_allocations(model, TOP) == [
        {"from": "FC_14", "to": "receiverLost"}
    ]


def test_a_part_usage_is_named_by_its_path_from_the_fpga(model):
    allocate(model, to="sensors.sync")
    assert requirement_allocations(model, TOP) == [
        {"from": "FC_14", "to": "sensors.sync"}
    ]


def test_a_part_def_takes_its_own_allocation_to_self(model):
    allocate(model, **{"def": "Sensors"})
    assert requirement_allocations(model, "Sensors") == [
        {"from": "FC_14", "to": "self"}
    ]


def test_the_design_file_imports_the_requirements_once_and_is_0_20(model):
    allocate(model, to="receiverLost")
    allocate(model, to="sensors")
    package = model.docs[DESIGN]["package"]
    assert package["imports"].count(IMPORT) == 1
    assert model.docs[DESIGN]["schemaVersion"] == "0.20"


def test_allocating_twice_changes_nothing(model):
    allocate(model, to="receiverLost")
    assert allocate(model, to="receiverLost").changed == []


def test_a_shared_part_def_is_refused(model):
    with pytest.raises(OpError) as refused:
        allocate(model, **{"def": "Sync"})
    assert refused.value.code == "not_in_design"
    assert "allocate the requirement to its part usages" in refused.value.message


@pytest.mark.parametrize("target", ["nothing", "sensors.nothing", "receiverLost.x"])
def test_a_target_that_is_not_there_is_refused(model, target):
    with pytest.raises(OpError) as refused:
        allocate(model, to=target)
    assert refused.value.code == "not_found"


def test_an_unknown_requirement_is_refused(model):
    arguments = {"top": TOP, "requirement": "FC_99", "to": "receiverLost"}
    with pytest.raises(OpError) as refused:
        run(model, "allocate_requirement", arguments)
    assert "ha import-requirements" in refused.value.message


def test_no_target_is_refused(model):
    with pytest.raises(OpError) as refused:
        allocate(model)
    assert refused.value.code == "bad_request"


# ---------------------------------------------------------------- taking off


def test_taking_off_leaves_the_steps_allocations(model):
    allocate(model, to="receiverLost")
    remove(model, to="receiverLost")
    assert requirement_allocations(model, TOP) == []
    assert definition(model, TOP)["allocations"] == [
        {"from": "receiverLost.raise", "to": "sensors.sync.lost"}
    ]


def test_taking_off_the_last_one_removes_the_list(model):
    allocate(model, **{"def": "Sensors"})
    remove(model, **{"def": "Sensors"})
    assert "allocations" not in definition(model, "Sensors")


def test_taking_off_what_is_not_there_changes_nothing(model):
    assert remove(model, to="receiverLost").changed == []


# ---------------------------------------------------------------- the files


def write_model(folder, docs) -> None:
    for file, document in docs.items():
        path = folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")


def test_the_model_and_the_sysml_text_take_the_allocations(tmp_path, model):
    allocate(model, to="receiverLost")
    run(
        model,
        "allocate_requirement",
        {"top": TOP, "requirement": "FC_20", "def": "Sensors"},
    )
    write_model(tmp_path / "model", model.docs)
    _JsonModel([tmp_path / "model"])  # loads: the schema and the import
    out = tmp_path / "sysml"
    sysml.main(["--path", str(tmp_path / "model"), "--out", str(out)])
    text = (out / "DroneSys.sysml").read_text(encoding="utf-8")
    assert "private import DroneRequirements::**;" in text
    assert "allocate FC_14 to receiverLost;" in text
    assert "allocate FC_20 to self;" in text


def test_a_recursive_import_of_no_package_is_an_error(tmp_path):
    docs = copy.deepcopy(documents())
    docs[DESIGN]["schemaVersion"] = "0.20"
    docs[DESIGN]["package"]["imports"].append({"name": "Nowhere::**"})
    write_model(tmp_path, docs)
    with pytest.raises(ModelError, match=r"import Nowhere::\*\*: no such package"):
        _JsonModel([tmp_path])


def test_a_requirement_is_named_by_its_id_as_well(model):
    """The button LED trial (2026-12-20): requirement_002's finding says the
    ID (FC-14), and the allocation took only the name (FC_14)."""
    arguments = {"top": TOP, "requirement": "FC-14", "to": "receiverLost"}
    run(model, "allocate_requirement", arguments)
    assert {"from": "FC_14", "to": "receiverLost"} in requirement_allocations(
        model, TOP
    )
    run(model, "remove_requirement_allocation", arguments)
    assert requirement_allocations(model, TOP) == []

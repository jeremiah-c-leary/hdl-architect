"""The Package window's [Delete] and [Unused only] (the user, 2026-12-06):
delete_part_def (core/def_refs.py) deletes a part def nothing uses, with the
action defs it owns; the report says which definitions [Delete] is for and
which nothing uses (core/def_report.py)."""

from __future__ import annotations

import pytest

from hdl_architect.core import ops
from hdl_architect.core.def_report import definitions_report, level_by_folders


def package_file(sysml_package: dict) -> dict:
    return {"schemaVersion": "0.14", "package": sysml_package}


@pytest.fixture
def model():
    """A design with an FPGA, a crossbar it uses, and an old crossbar nothing
    uses (it performs the design's Forward and owns a Flush); an IP block."""
    design = {
        "name": "Top",
        "actionDefs": [{"name": "Forward"}, {"name": "Spare"}],
        "partDefs": [
            {
                "name": "Fpga",
                "specializes": ["FpgaPart"],
                "parts": [{"name": "xbar", "type": "NewXbar"}],
            },
            {"name": "NewXbar"},
            {
                "name": "OldXbar",
                "actionDefs": [{"name": "Flush"}],
                "performs": [
                    {"name": "forward", "type": "Forward"},
                    {"name": "flush", "type": "Flush"},
                ],
            },
        ],
    }
    docs = {
        "library/part_kinds.json": package_file(
            {"name": "PartKinds", "partDefs": [{"name": "FpgaPart"}]}
        ),
        "ip/blk/blk.json": package_file(
            {"name": "BlkIp", "partDefs": [{"name": "Blk"}]}
        ),
        "design/top.json": package_file(
            {**design, "imports": [{"name": "PartKinds::*"}]}
        ),
    }
    return ops.Model(docs)


def run(model, operation: str, **args) -> ops.Result:
    return ops.run(model, operation, args)


def refused(model, operation: str, **args) -> str:
    with pytest.raises(ops.OpError) as refusal:
        run(model, operation, **args)
    return refusal.value.code


def report(model) -> dict:
    found = definitions_report(model, level_by_folders(["ip"]))
    return {row["qualified"]: row for row in found["definitions"]}


def test_an_unused_part_def_is_deleted_with_the_action_defs_it_owns(model):
    run(model, "delete_part_def", name="OldXbar")
    rows = report(model)
    assert "Top::OldXbar" not in rows
    assert "Top::OldXbar::Flush" not in rows
    assert rows["Top::Forward"]["unused"], "what it performed is now unused"


def test_a_part_def_in_use_the_fpga_and_the_librarys_are_refused(model):
    assert refused(model, "delete_part_def", name="NewXbar") == "in_use"
    assert refused(model, "delete_part_def", name="Fpga") == "top"
    assert refused(model, "delete_part_def", name="FpgaPart") == "library"
    assert refused(model, "delete_part_def", name="Forward") == "not_part_def"


def test_the_report_says_which_delete_is_for_and_which_are_unused(model):
    rows = report(model)
    assert rows["Top::OldXbar"]["deletable"] and rows["Top::OldXbar"]["unused"]
    assert rows["Top::Spare"]["unused"]
    assert rows["Top::NewXbar"]["deletable"]
    assert not rows["Top::NewXbar"]["unused"], "the FPGA uses it"
    assert not rows["Top::Forward"]["unused"], "OldXbar performs it"
    for never in ("Top::Fpga", "BlkIp::Blk", "PartKinds::FpgaPart"):
        assert not rows[never]["deletable"], never
        assert not rows[never]["unused"], never
    owned = rows["Top::OldXbar::Flush"]
    assert not owned["deletable"], "an owned action def goes with its part def"


def test_an_unused_part_def_is_not_a_problem(model):
    assert rows_problems(model, "Top::OldXbar") == []


def rows_problems(model, qualified: str) -> list[str]:
    return report(model)[qualified]["problems"]

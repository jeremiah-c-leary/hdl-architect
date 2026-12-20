"""CDC reviews (the user, 2026-12-11, the CDC window's [Crossings] tab):
attribute usages of the FPGA's part def typed by the library's CdcReview;
the doc is the justification, `launch` and `capture` the crossing's ends
(paths from the FPGA), `status` a CdcStatus. No review: to review. Renames
follow; a delete takes the review with it."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.cdc_review_ops import reviews_of
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml

TOP = "DroneFpga"
LEAF = "Ctrl"
LAUNCH = "pps_pin"
CAPTURE = "ctrl.pps"


@pytest.fixture
def folder(tmp_path):
    """The FPGA has an input pin pps_pin; part ctrl (a Ctrl) has input pps."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    package["partDefs"].append(
        {
            "name": LEAF,
            "specializes": ["Rtl"],
            "ports": [{"name": "pps", "type": "BitIn"}],
        }
    )
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top.setdefault("parts", []).append({"name": "ctrl", "type": LEAF})
    top.setdefault("ports", []).append({"name": LAUNCH, "type": "BitIn"})
    write_model_file(path, doc)
    return tmp_path


def run(folder, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    return result


def reviews(folder) -> list[dict]:
    owner = ops.Model(read_model_files([folder])).part_def(TOP)[2]
    return reviews_of(owner)


def review(folder, status=None, doc=None, launch=LAUNCH, capture=CAPTURE):
    args = {"def": TOP, "launch": launch, "capture": capture, "status": status}
    if doc is not None:
        args["doc"] = doc
    return run(folder, "set_cdc_review", args)


def test_a_review_records_status_and_justification(folder):
    review(folder, "needsFix", "Add a synchronizer.")
    assert reviews(folder) == [
        {
            "name": "ctrl_pps",
            "type": "CdcReview",
            "doc": "Add a synchronizer.",
            "redefines": {
                "launch": LAUNCH,
                "capture": CAPTURE,
                "status": {"expr": "CdcStatus::needsFix"},
            },
        }
    ]
    check_model([folder])


def test_one_review_per_crossing_and_free_names(folder):
    review(folder, "needsFix")
    review(folder, "mitigated")
    review(folder, "notNeeded", launch="other")
    found = reviews(folder)
    assert [r["name"] for r in found] == ["ctrl_pps", "ctrl_pps_2"]
    assert found[0]["redefines"]["status"] == {"expr": "CdcStatus::mitigated"}


def test_to_review_again_takes_the_record_out(folder):
    review(folder, "notNeeded", "Oversampled.")
    review(folder, None, "Oversampled.")
    assert "status" not in reviews(folder)[0]["redefines"]
    review(folder, None, "")
    assert reviews(folder) == []


def test_only_cdc_statuses(folder):
    with pytest.raises(ops.OpError):
        review(folder, "fine")


def test_renames_follow_and_a_delete_takes_the_review(folder):
    review(folder, "needsFix")
    run(folder, "rename_part", {"sheet": TOP, "old": "ctrl", "new": "gnss"})
    run(folder, "rename_port", {"def": LEAF, "old": "pps", "new": "pps_in"})
    run(folder, "rename_port", {"def": TOP, "old": LAUNCH, "new": "GNSS_PPS"})
    values = reviews(folder)[0]["redefines"]
    assert (values["launch"], values["capture"]) == ("GNSS_PPS", "gnss.pps_in")
    result = run(folder, "delete_part", {"sheet": TOP, "name": "gnss"})
    assert reviews(folder) == []
    assert any("CDC review of GNSS_PPS -> gnss.pps_in" in n for n in result.notes)


def test_the_sysml_text_says_it(folder, tmp_path_factory):
    review(folder, "needsFix", "Add a synchronizer.")
    out = tmp_path_factory.mktemp("sysml")
    assert sysml.main(["--path", str(folder / "sysml"), "--out", str(out)]) == 0
    text = "\n".join(f.read_text() for f in out.rglob("*.sysml"))
    assert "attribute ctrl_pps : CdcReview {" in text
    assert "attribute :>> status = CdcStatus::needsFix;" in text
    assert 'attribute :>> capture = "ctrl.pps";' in text
    assert "enum def CdcStatus {" in text


def test_a_review_says_what_it_now_records(folder):
    """The button LED trial (2026-12-20): the output did not show the
    justification was saved."""
    notes = review(folder, "mitigated", "Two flip-flops.").notes
    assert notes == [f"{LAUNCH} -> {CAPTURE}: mitigated. Why: Two flip-flops."]
    assert review(folder, None, "").notes == [
        f"{LAUNCH} -> {CAPTURE}: to review again."
    ]

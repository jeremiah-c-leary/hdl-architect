"""CDC reviews (the user, 2026-12-11, the CDC window's [Crossings] tab): the
architect's verdict on one clock domain crossing, and why.

HA 2 finds the crossings (a connection whose two ends are in different clock
groups, or either end asynchronous); the model keeps only what the architect
decided. A review is an attribute usage of the FPGA's part def, typed by the
library's `attribute def CdcReview`; its doc is the justification, `launch`
and `capture` the crossing's two ends (paths from the FPGA), `status` one of
`enum def CdcStatus`:

    part def DroneControlFPGA {
        attribute EXTERNAL_SENSOR_SUBSYSTEM_GNSS_CTRL_GNSS_PPS : CdcReview {
            doc /* Async pin into a flop clocked by clk: add a synchronizer. */
            attribute :>> launch = "GNSS_PPS";
            attribute :>> capture = "EXTERNAL_SENSOR_SUBSYSTEM.GNSS_CTRL.GNSS_PPS";
            attribute :>> status = CdcStatus::needsFix;
        }
    }

No review: the crossing is still to review. Its name is never shown; it is
made from the capture path. Renaming a part or a port renames its paths;
deleting one deletes the reviews of its crossings (with a note). (Checked in
SysON 2026-12-11: docs/history/schema-notes.md.)
"""

from __future__ import annotations

import re

from hdl_architect.core.ops import Model, OpError, Result, short

CDC_REVIEW = "CdcReview"
CDC_STATUS = "CdcStatus"
LAUNCH = "launch"
CAPTURE = "capture"
STATUS = "status"
STATUSES = ("mitigated", "notNeeded", "needsFix")


# ---------------------------------------------------------------- reading


def is_review(attribute: dict) -> bool:
    return short(attribute.get("type")) == CDC_REVIEW


def reviews_of(owner: dict) -> list[dict]:
    return [a for a in owner.get("attributes", []) if is_review(a)]


def ends_of(review: dict) -> tuple[str, str]:
    values = review.get("redefines") or {}
    return values.get(LAUNCH, ""), values.get(CAPTURE, "")


def review_of(owner: dict, launch: str, capture: str) -> dict | None:
    wanted = (launch, capture)
    return next((r for r in reviews_of(owner) if ends_of(r) == wanted), None)


def reviews_everywhere(model: Model):
    """(file, part def name, review) for every CDC review in the model."""
    for name, (file, _, owner) in model.part_defs.items():
        for review in reviews_of(owner):
            yield file, name, review


# ---------------------------------------------------------------- the operation


def set_cdc_review(
    model: Model,
    def_name: str,
    launch: str,
    capture: str,
    status: str | None,
    doc: str | None = None,
) -> Result:
    """Record the review of the crossing `launch` -> `capture` (paths from
    part def `def_name`, the FPGA): its `status` (a CdcStatus literal, or
    None: to review) and, if given, its justification. A review with neither
    is taken out: the crossing is to review again."""
    file, pkg, owner = model.part_def(def_name)
    check_status(status)
    review = review_of(owner, launch, capture)
    if review is None:
        review = new_review(model, pkg, owner, launch, capture)
    set_status(review, status)
    if doc is not None:
        set_doc(review, doc)
    if not review.get("doc") and STATUS not in review["redefines"]:
        remove_review(owner, review)
        return Result({file}, [f"{launch} -> {capture}: to review again."])
    return Result({file}, [review_note(launch, capture, review)])


def review_note(launch: str, capture: str, review: dict) -> str:
    """What the review now says, its justification too (the button LED
    trial, 2026-12-20: the output did not show the doc was saved)."""
    status = review["redefines"].get(STATUS, {}).get("expr", "to review")
    why = review.get("doc") or "(no justification yet)"
    return f"{launch} -> {capture}: {short(status)}. Why: {why}"


def check_status(status: str | None) -> None:
    if status is not None and status not in STATUSES:
        raise OpError(
            "bad_value",
            f"{status!r} is not a CDC status ({', '.join(STATUSES)})",
        )


def new_review(model: Model, pkg: dict, owner: dict, launch: str, capture: str):
    ensure_library_import(model, pkg, CDC_REVIEW)
    review = {
        "name": free_name(owner, capture),
        "type": CDC_REVIEW,
        "redefines": {LAUNCH: launch, CAPTURE: capture},
    }
    owner.setdefault("attributes", []).append(review)
    return review


def free_name(owner: dict, capture: str) -> str:
    """The capture path as a name ("SUB.ctrl.pps" -> "SUB_ctrl_pps"), with
    "_2", "_3", ... when the capture has more than one launch."""
    base = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_]", "_", capture)).strip("_")
    if not base or not base[0].isalpha():
        base = f"cdc_{base}"
    taken = {a["name"] for a in owner.get("attributes", [])}
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    return name


def set_status(review: dict, status: str | None) -> None:
    if status is None:
        review["redefines"].pop(STATUS, None)
    else:
        review["redefines"][STATUS] = {"expr": f"{CDC_STATUS}::{status}"}


def set_doc(review: dict, doc: str) -> None:
    if doc.strip():
        review["doc"] = doc.strip()
    else:
        review.pop("doc", None)


def remove_review(owner: dict, review: dict) -> None:
    owner["attributes"].remove(review)
    if not owner["attributes"]:
        del owner["attributes"]


def ensure_library_import(model: Model, pkg: dict, def_name: str) -> None:
    """Make the library's attribute def `def_name` visible in package `pkg`."""
    entry = model.attribute_defs.get(def_name)
    if entry is None:
        raise OpError("not_found", f"no attribute def {def_name} in the model")
    if entry[1] is pkg:
        return
    owner = model.package_name[id(entry[1])]
    names = {i["name"] for i in pkg.get("imports", [])}
    if f"{owner}::*" not in names and f"{owner}::{def_name}" not in names:
        pkg.setdefault("imports", []).append({"name": f"{owner}::*"})


# ---------------------------------------------------------------- with other edits
# (core/clock_group_ops.py calls these: one walk over the paths of the FPGA)


def edit_review_paths(model: Model, edit_one) -> set[str]:
    """Each review's two paths, edited by `edit_one(top, path)`."""
    changed = set()
    for file, top, review in reviews_everywhere(model):
        values = review["redefines"]
        for key in (LAUNCH, CAPTURE):
            edited = edit_one(top, values.get(key, ""))
            if edited != values.get(key, ""):
                values[key] = edited
                changed.add(file)
    return changed


def forget_reviews(model: Model, names_it) -> tuple[set[str], list[str]]:
    """Delete the reviews with a path `names_it(top, path)` says is gone."""
    changed, notes = set(), []
    for file, top, review in list(reviews_everywhere(model)):
        launch, capture = ends_of(review)
        if names_it(top, launch) or names_it(top, capture):
            remove_review(model.part_def(top)[2], review)
            changed.add(file)
            notes.append(f"The CDC review of {launch} -> {capture} is gone with it.")
    return changed, notes


CDC_REVIEW_OPERATIONS = {
    "set_cdc_review": (
        lambda m, a: set_cdc_review(
            m, a["def"], a["launch"], a["capture"], a.get("status"), a.get("doc")
        ),
        ["def", "launch", "capture"],
        ["status", "doc"],
    ),
}

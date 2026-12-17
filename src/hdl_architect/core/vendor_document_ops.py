"""A part's vendor facts (the user, 2026-12-14: the part def window's
[Datasheet] tab): its part number, and the vendor's documents about it.

A board part (HwPart), a vendor IP (VendorIp, HardMacro) and the FPGA
(FpgaPart) have a part number; the first two have documents too. The FPGA's
documents are its device's, in the device library (fpga_devices.json: on
the family's device def, or the device's own), added by an admin.

The part number is the kind's `partNumber`, given a value in the part def;
each document is an attribute usage typed by the library's
`attribute def VendorDocument`:

    part def IMU2 :> HwPart {
        attribute :>> partNumber = "EX-IMU6";
        attribute document : VendorDocument {
            attribute :>> documentNumber = "EX-IMU6-DS";
            attribute :>> title = "EX-IMU6 6-axis IMU data sheet";
            attribute :>> revision = "C";
            attribute :>> date = "2026-03-01";
            attribute :>> source = "Example Devices, example.com/imu6";
        }
    }

The SDD lists the documents in 2.3 (sdd/vendor_documents.py).
"""

from __future__ import annotations

from hdl_architect.core.cdc_review_ops import ensure_library_import
from hdl_architect.core.ops import Model, OpError, Result, _part_generals, short

VENDOR_DOCUMENT = "VendorDocument"
PART_NUMBER = "partNumber"
FIELDS = ("documentNumber", "title", "revision", "date", "source")
VENDOR_KINDS = ("HwPart", "VendorIp", "FpgaPart")  # have a part number
DOCUMENT_KINDS = ("HwPart", "VendorIp")  # the FPGA's come from its device
DOCUMENT_NAME = "document"


# ---------------------------------------------------------------- reading


def is_document(attribute: dict) -> bool:
    return short(attribute.get("type")) == VENDOR_DOCUMENT


def documents_of(owner: dict) -> list[dict]:
    return [a for a in owner.get("attributes", []) if is_document(a)]


def document_named(owner: dict, name: str) -> dict:
    for document in documents_of(owner):
        if document["name"] == name:
            return document
    raise OpError("not_found", f"{owner['name']} has no vendor document {name}")


# ---------------------------------------------------------------- the operations


def set_part_number(model: Model, def_name: str, number: str) -> Result:
    """The part def's part number; empty takes it out."""
    file, _, owner = vendor_part_def(model, def_name)
    if not declares_part_number(model, def_name):
        raise OpError(
            "old_library",
            f"no kind of {def_name} declares {PART_NUMBER}: the design's copy "
            "of the library is older (run `ha update-library` in the design's "
            "folder)",
        )
    values = owner.setdefault("redefines", {})
    if number.strip():
        values[PART_NUMBER] = number.strip()
    else:
        values.pop(PART_NUMBER, None)
    if not values:
        del owner["redefines"]
    return Result({file})


def set_vendor_document(
    model: Model, def_name: str, name: str | None, values: dict
) -> Result:
    """Set the fields `values` gives of the document `name` (None: a new
    one). A document left with no field filled in is taken out."""
    file, pkg, owner = vendor_part_def(model, def_name)
    if not set(DOCUMENT_KINDS) & _part_generals(model, def_name) and not (
        name and is_removal(values)
    ):
        raise OpError(
            "bad_kind",
            f"{def_name} is the FPGA: its documents are its device's, in the "
            "device library",
        )
    check_fields(values)
    if name:
        document = document_named(owner, name)
    else:
        document = new_document(model, pkg, owner)
    for field, value in values.items():
        set_field(document, field, value)
    if not document["redefines"]:
        remove_document(owner, document)
    return Result({file}, data={"name": document["name"]})


def is_removal(values: dict) -> bool:
    """Every field emptied: takes a document out (allowed on the FPGA too,
    to clear one saved before its documents moved to the device library)."""
    return set(values) == set(FIELDS) and not any(
        str(value or "").strip() for value in values.values()
    )


def vendor_part_def(model: Model, def_name: str) -> tuple[str, dict, dict]:
    """The part def, if it is a kind with vendor facts."""
    file, pkg, owner = model.part_def(def_name)
    if not set(VENDOR_KINDS) & _part_generals(model, def_name):
        raise OpError(
            "bad_kind",
            f"{def_name} is not a board part, a vendor IP or the FPGA: "
            "it has no part number or vendor documents",
        )
    return file, pkg, owner


def declares_part_number(model: Model, def_name: str) -> bool:
    """Whether a part def `def_name` specializes declares `partNumber`."""
    for general in _part_generals(model, def_name):
        entry = model.part_defs.get(general)
        attributes = entry[2].get("attributes", []) if entry else []
        if any(attribute["name"] == PART_NUMBER for attribute in attributes):
            return True
    return False


def check_fields(values: dict) -> None:
    unknown = sorted(set(values) - set(FIELDS))
    if unknown:
        raise OpError(
            "bad_value",
            f"{', '.join(unknown)}: not a field of a vendor document "
            f"({', '.join(FIELDS)})",
        )


def new_document(model: Model, pkg: dict, owner: dict) -> dict:
    ensure_library_import(model, pkg, VENDOR_DOCUMENT)
    document = {"name": free_name(owner), "type": VENDOR_DOCUMENT, "redefines": {}}
    owner.setdefault("attributes", []).append(document)
    return document


def free_name(owner: dict) -> str:
    """document, document_2, document_3, ...: never shown."""
    taken = {a["name"] for a in owner.get("attributes", [])}
    name, number = DOCUMENT_NAME, 2
    while name in taken:
        name, number = f"{DOCUMENT_NAME}_{number}", number + 1
    return name


def set_field(document: dict, field: str, value) -> None:
    text = str(value or "").strip()
    if text:
        document["redefines"][field] = text
    else:
        document["redefines"].pop(field, None)


def remove_document(owner: dict, document: dict) -> None:
    owner["attributes"].remove(document)
    if not owner["attributes"]:
        del owner["attributes"]


VENDOR_DOCUMENT_OPERATIONS = {
    "set_part_number": (
        lambda m, a: set_part_number(m, a["def"], a.get("number") or ""),
        ["def"],
        ["number"],
    ),
    "set_vendor_document": (
        lambda m, a: set_vendor_document(
            m, a["def"], a.get("name"), a.get("values") or {}
        ),
        ["def"],
        ["name", "values"],
    ),
}

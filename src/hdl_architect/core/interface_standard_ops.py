"""A port's interface standard (the user, 2026-12-15; the SDD's 4.3): the
standard its interface follows, that standard's document, and whether the
interface is fixed. Metadata on the port, typed by the library's
`metadata def InterfaceStandard`:

    part def DDR :> HwPart {
        port FPGA {
            @InterfaceStandard {
                standardName = "DDR4-2400"; documentNumber = "JESD79-4C";
                title = "DDR4 SDRAM Standard"; revision = "C";
                fixed = true;
            }
        }
    }

Set on a hardware part's port, which owns the interface; it may be set on
any port. The operation sets all the fields at once (what the port window
sends): a field left out or empty is not set; nothing set takes the
metadata off.
"""

from __future__ import annotations

from hdl_architect.core.interface_ops import ensure_metadata_import, metadata_package
from hdl_architect.core.ops import Model, OpError, Result, _port, short

INTERFACE_STANDARD = "InterfaceStandard"
TEXT_FIELDS = ("standardName", "documentNumber", "title", "revision", "date", "source")
FIXED = "fixed"
YES = {True, "true", "yes", "1"}
NO = {False, "false", "no", "0"}


# ---------------------------------------------------------------- reading


def interface_standard(port: dict) -> dict | None:
    """The port's InterfaceStandard values ({} when applied with none), or
    None when it has none."""
    for applied in port.get("metadata", []):
        if short(applied["type"]) == INTERFACE_STANDARD:
            return dict(applied.get("values") or {})
    return None


# ---------------------------------------------------------------- the operation


def set_interface_standard(
    model: Model, def_name: str, port_name: str, fields: dict
) -> Result:
    """Say the standard of part def `def_name`'s port `port_name`, its
    document and whether it is fixed; no field set takes it off."""
    file, pkg, _, port = _port(model, def_name, port_name)
    apply_standard(model, pkg, port, fields)
    return Result({file})


def apply_standard(model: Model, pkg: dict, port: dict, fields: dict) -> None:
    """Replace the port's @InterfaceStandard with `fields` (also used by
    set_port_properties: the port's Properties… window saves it with the
    description and settings, one undo step)."""
    check_library(model)
    values = checked_values(fields)
    remove_standard(port)
    if values:
        ensure_metadata_import(model, pkg, INTERFACE_STANDARD)
        applied = {"type": INTERFACE_STANDARD, "values": values}
        port.setdefault("metadata", []).append(applied)


def checked_values(fields: dict) -> dict:
    """The fields to keep, in the metadata def's order: the text ones that
    are not empty, and fixed as a Boolean."""
    unknown = set(fields) - set(TEXT_FIELDS) - {FIXED}
    if unknown:
        raise OpError(
            "bad_field",
            f"{', '.join(sorted(unknown))}: not a field of InterfaceStandard "
            f"({', '.join(TEXT_FIELDS + (FIXED,))})",
        )
    values = {}
    for name in TEXT_FIELDS:
        text = str(fields.get(name) or "").strip()
        if text:
            values[name] = text
    fixed = fixed_value(fields.get(FIXED))
    if fixed is not None:
        values[FIXED] = fixed
    return values


def fixed_value(value) -> bool | None:
    """true/false (also yes/no); None or empty when not said."""
    if value is None or value == "":
        return None
    key = value.lower() if isinstance(value, str) else value
    if key in YES:
        return True
    if key in NO:
        return False
    raise OpError("bad_value", f"fixed: {value!r} is not true or false")


def check_library(model: Model) -> None:
    if metadata_package(model, INTERFACE_STANDARD) is None:
        raise OpError(
            "old_library",
            "no InterfaceStandard: the design's copy of the library is older "
            "(run `ha update-library` in the design's folder)",
        )


def remove_standard(port: dict) -> None:
    kept = [
        applied
        for applied in port.get("metadata", [])
        if short(applied["type"]) != INTERFACE_STANDARD
    ]
    if kept:
        port["metadata"] = kept
    else:
        port.pop("metadata", None)


INTERFACE_STANDARD_OPERATIONS = {
    "set_interface_standard": (
        lambda m, a: set_interface_standard(
            m,
            a["def"],
            a["port"],
            {key: a[key] for key in TEXT_FIELDS + (FIXED,) if key in a},
        ),
        ["def", "port"],
        list(TEXT_FIELDS + (FIXED,)),
    ),
}

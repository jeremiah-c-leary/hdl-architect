"""A part def's resource estimates in every device family the model has, for
the Estimate tab of HA 2's part def window (the user, 2026-12-06: "We could
have multiple vendor estimates and having it in its own tab allows us to
display the data in a more efficient manner").

A family is an attribute def specializing FpgaResources (core/resources.py),
not abstract. Its vendor is the abstract attribute def between them, if any
(`AMDResources`: `ZynqUltraScalePlusResources :> AMDResources :>
FpgaResources`). A leaf has its own estimate in each family, or none; a
roll-up block is the sum of its parts in each family (read only).
"""

from __future__ import annotations

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.resources import (
    RESOURCES_ROOT,
    SUM_OF_PARTS,
    TO_BREAK_DOWN,
    HierarchyWalk,
    Target,
    attribute_def,
    generals,
    inherited_attributes,
    part_def,
    target_of,
    unqualified,
    with_zeros,
)

VENDOR_SUFFIX = "Resources"


def estimate_table(search_path, def_name: str, top: str) -> dict:
    """{def, rollUp, target, families}: each family with its vendor, its
    resources, the part def's own estimate (or None) and what it uses."""
    model = _JsonModel(search_path)
    definition = part_def(model, def_name)
    rows = [family_row(model, definition, family) for family in families(model)]
    return {
        "def": def_name,
        "rollUp": any(row["rollUp"] for row in rows),
        "target": target_or_none(model, top),
        "families": rows,
    }


def families(model: _JsonModel) -> list[str]:
    """Every concrete attribute def specializing FpgaResources, by its
    short name (as estimates are typed)."""
    found = {
        unqualified(name)
        for name, entry in model.defs.items()
        if entry[0] == "attributeDefs" and is_family(model, name, entry[1])
    }
    return sorted(found)


def is_family(model: _JsonModel, name: str, definition: dict) -> bool:
    if name == RESOURCES_ROOT or definition.get("isAbstract"):
        return False
    return RESOURCES_ROOT in generals(model, name)


def family_row(model: _JsonModel, definition: dict, family: str) -> dict:
    names = [each["name"] for each in inherited_attributes(model, family)]
    walk = HierarchyWalk(model, counting_in(family, names), [])
    block = walk.block(definition, path=definition["name"])
    return {
        "family": family,
        "label": family.removesuffix(VENDOR_SUFFIX),
        "vendor": vendor_of(model, family),
        "resources": resources_of(model, family),
        "estimate": walk.estimate_of(definition),
        "used": block.used,
        "rollUp": block.status in (SUM_OF_PARTS, TO_BREAK_DOWN),
    }


def counting_in(family: str, names: list[str]) -> Target:
    """A target with no device: only to count in `family`'s resources."""
    zeros = with_zeros({}, names)
    return Target(
        device="",
        family=family,
        resource_names=names,
        capacity=zeros,
        margins=zeros,
    )


def vendor_of(model: _JsonModel, family: str) -> str:
    """The abstract attribute def between the family and FpgaResources
    (`AMDResources` -> "AMD"); "" if none."""
    for name in generals(model, family)[1:]:
        definition = attribute_def(model, name)
        if name != RESOURCES_ROOT and definition.get("isAbstract"):
            return name.removesuffix(VENDOR_SUFFIX)
    return ""


def resources_of(model: _JsonModel, family: str) -> list[dict]:
    return [
        {"name": each["name"], "doc": each.get("doc", "")}
        for each in inherited_attributes(model, family)
    ]


def target_or_none(model: _JsonModel, top: str) -> dict | None:
    """The FPGA's target device, its family and capacity; None without one."""
    try:
        target = target_of(model, part_def(model, top))
    except ModelError:
        return None
    return {
        "device": target.device,
        "family": target.family,
        "capacity": target.capacity,
    }

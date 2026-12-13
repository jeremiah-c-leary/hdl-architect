"""Resource estimates: each block's estimate, rolled up the hierarchy, and the
FPGA's total against its target device's capacity.

The model (examples/wifi_router/fpga_devices.json shows the shape):

- A device family's resources are an attribute def specializing
  FpgaResources: `attribute def ZynqUltraScalePlusResources :> FpgaResources`
  with one attribute per resource (lut, ff, ...).
- A device is an attribute def specializing FpgaDevice, with an attribute
  typed by its family's resources (its capacity) and values for it.
- The FPGA part def names its target device: `attribute device : XCZU9EG;`.
- The FPGA may keep a margin of each resource free:
  `attribute resourceMargins : ZynqUltraScalePlusMargins { :>> bram36 = 20; }`
  (a FpgaResourceMargins specialization: percent per resource, with
  defaults); its budget for a resource is capacity * (100 - margin) / 100.
- A block's estimate is an attribute typed by the family's resources:
  `attribute zynqUltraScalePlusEstimate : ZynqUltraScalePlusResources {...}`.

Roll-up blocks (with parts, or of a roll-up kind: Subsystem, FpgaPart, ...)
are the sum of their parts and may not have an estimate of their own: a
subsystem is broken down, never estimated. Leaves (Rtl, VendorIp, ...) carry
the estimates; a leaf without one is "not estimated" (counted as zero, and
listed), and a roll-up block without parts is "to break down".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hdl_architect.core.model import ModelError, _JsonModel

DEVICE_ROOT = "FpgaDevice"
RESOURCES_ROOT = "FpgaResources"
MARGINS_ROOT = "FpgaResourceMargins"
ROLL_UP_KINDS = {"SystemPart", "FpgaPart", "Fpga", "Subsystem", "Container"}

# How a block's resources are known.
ESTIMATED = "estimated"  # a leaf with an estimate
NOT_ESTIMATED = "not estimated"  # a leaf without one
SUM_OF_PARTS = "sum of parts"  # a roll-up block with parts
TO_BREAK_DOWN = "to break down"  # a roll-up block without parts yet


@dataclass
class BlockUse:
    """One block in the hierarchy and the resources it uses."""

    path: str
    definition: str
    used: dict[str, int]
    status: str  # ESTIMATED, NOT_ESTIMATED, SUM_OF_PARTS or TO_BREAK_DOWN
    children: list[BlockUse] = field(default_factory=list)


@dataclass
class Target:
    """The FPGA's target device, its family's resources, and its capacity."""

    device: str
    family: str  # the family's resources def
    resource_names: list[str]
    capacity: dict[str, int]
    margins: dict[str, int]  # percent to keep free; 0 without margins

    def budget(self, name: str) -> int:
        """What the design may use of a resource: capacity less its margin."""
        return budget_of(self.capacity[name], self.margins[name])


def budget_of(capacity: int, margin: int) -> int:
    return capacity * (100 - margin) // 100


# How much of one resource a design uses on a device.
WITHIN_BUDGET = "ok"
IN_MARGIN = "margin"
PAST_DEVICE = "over"


def level_of(used: int, capacity: int, budget: int) -> str:
    if used > capacity:
        return PAST_DEVICE
    if used > budget:
        return IN_MARGIN
    return WITHIN_BUDGET


@dataclass
class ResourceReport:
    target: Target
    top: BlockUse
    problems: list[str]  # model errors: an estimate on a roll-up block

    def not_estimated(self) -> list[str]:
        return self.paths_with_status(NOT_ESTIMATED)

    def to_break_down(self) -> list[str]:
        return self.paths_with_status(TO_BREAK_DOWN)

    def paths_with_status(self, status: str) -> list[str]:
        return [block.path for block in leaves(self.top) if block.status == status]

    def over_capacity(self) -> list[str]:
        """The resources the FPGA needs more of than its device has."""
        return [
            name
            for name in self.target.resource_names
            if self.top.used[name] > self.target.capacity[name]
        ]

    def over_budget(self) -> list[str]:
        """The resources past their margin, but still within the device."""
        target = self.target
        return [
            name
            for name in target.resource_names
            if target.budget(name) < self.top.used[name] <= target.capacity[name]
        ]


def leaves(block: BlockUse) -> list[BlockUse]:
    if not block.children:
        return [block]
    return [leaf for child in block.children for leaf in leaves(child)]


class NoTargetDevice(ModelError):
    """The FPGA names no target device yet (HA 2 then offers to choose one)."""


def resource_report(search_path, top: str) -> ResourceReport:
    """Roll the estimates up from the leaves of `top` and find its target."""
    model = _JsonModel(search_path)
    top_definition = part_def(model, top)
    target = target_of(model, top_definition)
    return walk_report(model, top_definition, target)


def walk_report(
    model: _JsonModel, top_definition: dict, target: Target
) -> ResourceReport:
    """The roll-up of `top_definition`, counted in `target`'s family."""
    problems: list[str] = []
    walk = HierarchyWalk(model, target, problems)
    top_use = walk.block(top_definition, path=top_definition["name"])
    return ResourceReport(target, top_use, problems)


# ---------------------------------------------------------------- the target device


def target_of(model: _JsonModel, fpga: dict) -> Target:
    device = device_attribute(model, fpga)
    capacity_attribute = family_attribute(model, device)
    family = unqualified(capacity_attribute["type"])
    names = resource_names(model, family)
    capacity = inherited_values(model, device).get(capacity_attribute["name"], {})
    return Target(
        device=device,
        family=family,
        resource_names=names,
        capacity=with_zeros(capacity, names),
        margins=with_zeros(margins_of(model, fpga), names),
    )


def margins_of(model: _JsonModel, fpga: dict) -> dict[str, int]:
    """The FPGA's margins: its margins def's defaults, then its own values."""
    for attribute in fpga.get("attributes", []):
        type_name = unqualified(attribute["type"])
        if specializes(model, type_name, MARGINS_ROOT):
            margins = default_values(model, type_name)
            margins.update(attribute.get("redefines", {}))
            return margins
    return {}


def default_values(model: _JsonModel, name: str) -> dict:
    """The defaults of an attribute def's attributes, inherited ones included."""
    return {
        attribute["name"]: attribute["default"]
        for attribute in inherited_attributes(model, name)
        if "default" in attribute
    }


def device_attribute(model: _JsonModel, fpga: dict) -> str:
    """The name of the device the FPGA part def targets."""
    for attribute in fpga.get("attributes", []):
        type_name = unqualified(attribute["type"])
        if specializes(model, type_name, DEVICE_ROOT):
            return type_name
    raise NoTargetDevice(
        f"{fpga['name']} has no target device: choose one with "
        f"`ha op set_device def={fpga['name']} device=<device>` "
        "(ha report devices lists them), or Devices… in HA 2"
    )


def family_attribute(model: _JsonModel, device: str) -> dict:
    """The device's attribute typed by its family's resources: its capacity."""
    for attribute in inherited_attributes(model, device):
        if specializes(model, unqualified(attribute["type"]), RESOURCES_ROOT):
            return attribute
    raise ModelError(
        f"device {device} has no capacity: an attribute typed by a "
        f"{RESOURCES_ROOT} specialization"
    )


def resource_names(model: _JsonModel, family: str) -> list[str]:
    return [attribute["name"] for attribute in inherited_attributes(model, family)]


# ---------------------------------------------------------------- the roll-up


class HierarchyWalk:
    """Walks the part hierarchy, summing each block's resources."""

    def __init__(self, model: _JsonModel, target: Target, problems: list[str]):
        self.model = model
        self.target = target
        self.problems = problems

    def block(self, definition: dict, path: str) -> BlockUse:
        if self.is_roll_up(definition):
            return self.roll_up(definition, path)
        return self.leaf(definition, path)

    def is_roll_up(self, definition: dict) -> bool:
        if concrete_parts(definition):
            return True
        return bool(ROLL_UP_KINDS & part_generals(self.model, definition))

    def roll_up(self, definition: dict, path: str) -> BlockUse:
        self.refuse_own_estimate(definition, path)
        parts = concrete_parts(definition)
        children = [self.part(part, path) for part in parts]
        used = self.zeros()
        for child, part in zip(children, parts):
            add_into(used, child.used, part_count(part))
        status = SUM_OF_PARTS if parts else TO_BREAK_DOWN
        return BlockUse(path, definition["name"], used, status, children)

    def refuse_own_estimate(self, definition: dict, path: str) -> None:
        if self.estimate_of(definition) is None:
            return
        self.problems.append(
            f"{path} ({definition['name']}) may not have an estimate: it is a "
            "roll-up block, the sum of its parts. Break it down, and estimate "
            "the parts."
        )

    def part(self, part: dict, parent_path: str) -> BlockUse:
        definition = part_def(self.model, part["type"])
        return self.block(definition, path=f"{parent_path}.{part['name']}")

    def leaf(self, definition: dict, path: str) -> BlockUse:
        estimate = self.estimate_of(definition)
        if estimate is None:
            return BlockUse(path, definition["name"], self.zeros(), NOT_ESTIMATED)
        used = with_zeros(estimate, self.target.resource_names)
        return BlockUse(path, definition["name"], used, ESTIMATED)

    def estimate_of(self, definition: dict) -> dict | None:
        """The block's estimate in the target's family, or None."""
        for attribute in definition.get("attributes", []):
            if unqualified(attribute["type"]) == self.target.family:
                return attribute.get("redefines", {})
        return None

    def zeros(self) -> dict[str, int]:
        return with_zeros({}, self.target.resource_names)


def concrete_parts(definition: dict) -> list[dict]:
    return [part for part in definition.get("parts", []) if not part.get("isAbstract")]


def part_count(part: dict) -> int:
    multiplicity = part.get("multiplicity")
    if isinstance(multiplicity, int):
        return multiplicity
    return 1


def add_into(total: dict[str, int], used: dict[str, int], count: int) -> None:
    for name in total:
        total[name] += used[name] * count


def with_zeros(values: dict, names: list[str]) -> dict[str, int]:
    return {name: values.get(name, 0) for name in names}


# ---------------------------------------------------------------- model lookups


def part_def(model: _JsonModel, name: str) -> dict:
    definition, _ = model.get(name, "partDefs", name)
    return definition


def part_generals(model: _JsonModel, definition: dict) -> set[str]:
    """The names of a part def and of every part def it specializes,
    directly or not (kinds such as Subsystem are found by name)."""
    found = {definition["name"]}
    seen: set[str] = set()
    pending = list(definition.get("specializes", []))
    while pending:
        entry = model.defs.entry(pending.pop(), kinds=("partDefs",))
        if entry is None or entry.qualified in seen:
            continue
        seen.add(entry.qualified)
        found.add(entry.name)
        pending += entry.definition.get("specializes", [])
    return found


def attribute_def(model: _JsonModel, name: str) -> dict | None:
    entry = model.defs.get(name)
    if entry is None or entry[0] != "attributeDefs":
        return None
    return entry[1]


def generals(model: _JsonModel, name: str) -> list[str]:
    """An attribute def and every def it specializes, nearest first."""
    chain: list[str] = []
    pending = [name]
    while pending:
        current = pending.pop(0)
        definition = attribute_def(model, current)
        if current in chain or definition is None:
            continue
        chain.append(current)
        pending += [unqualified(n) for n in definition.get("specializes", [])]
    return chain


def specializes(model: _JsonModel, name: str, general: str) -> bool:
    return general in generals(model, name)


def inherited_attributes(model: _JsonModel, name: str) -> list[dict]:
    """The attributes of an attribute def and of the defs it specializes."""
    found = []
    for definition_name in reversed(generals(model, name)):
        found += attribute_def(model, definition_name).get("attributes", [])
    return found


def inherited_values(model: _JsonModel, name: str) -> dict:
    """The values an attribute def and its generals give; the nearest wins."""
    values: dict = {}
    for definition_name in reversed(generals(model, name)):
        values.update(attribute_def(model, definition_name).get("redefines", {}))
    return values


def unqualified(name: str) -> str:
    return name.split("::")[-1]


# ---------------------------------------------------------------- for HA 2


def report_as_dict(report: ResourceReport) -> dict:
    """The report as JSON for HA 2: the target, and each part def's totals (the
    same wherever the def is used)."""
    target = report.target
    return {
        "device": target.device,
        "family": target.family,
        "resourceNames": target.resource_names,
        "capacity": target.capacity,
        "margins": target.margins,
        "budget": {name: target.budget(name) for name in target.resource_names},
        "levels": target_levels(report),
        "top": report.top.definition,
        "definitions": totals_by_definition(report.top),
        "tree": block_as_dict(report.top),
        "notEstimated": report.not_estimated(),
        "toBreakDown": report.to_break_down(),
        "problems": report.problems,
    }


def target_levels(report: ResourceReport) -> dict[str, str]:
    """Each resource's level on the target: within budget, in margin, past it."""
    target = report.target
    return {
        name: level_of(
            report.top.used[name], target.capacity[name], target.budget(name)
        )
        for name in target.resource_names
    }


def block_as_dict(block: BlockUse) -> dict:
    """One block of the hierarchy, with its parts, for the utilization view."""
    return {
        "name": block.path.rsplit(".", 1)[-1],
        "path": block.path,
        "definition": block.definition,
        "used": block.used,
        "status": block.status,
        "children": [block_as_dict(child) for child in block.children],
    }


def totals_by_definition(block: BlockUse) -> dict:
    totals = {block.definition: {"used": block.used, "status": block.status}}
    for child in block.children:
        totals.update(totals_by_definition(child))
    return totals


# ---------------------------------------------------------------- other devices

FITS = "fits"
USES_MARGIN = "uses margin"
DOES_NOT_FIT = "does not fit"


@dataclass
class DeviceFit:
    """The design on one device of its family: each resource's level, and a verdict."""

    device: str
    capacity: dict[str, int]
    budget: dict[str, int]
    levels: dict[str, str]  # WITHIN_BUDGET, IN_MARGIN or PAST_DEVICE

    def verdict(self) -> str:
        if PAST_DEVICE in self.levels.values():
            return DOES_NOT_FIT
        if IN_MARGIN in self.levels.values():
            return USES_MARGIN
        return FITS


def device_fits(search_path, top: str) -> tuple[ResourceReport, list[DeviceFit]]:
    """The design against every device of its target's family, smallest first.
    With no target yet, against every device of the library's one family, so
    that a first target can be chosen (its report's target device is "")."""
    model = _JsonModel(search_path)
    top_definition = part_def(model, top)
    report = walk_report(
        model, top_definition, comparison_target(model, top_definition)
    )
    devices = family_devices(model, report.target.family)
    fits = [device_fit(model, report, device) for device in devices]
    return report, sorted(fits, key=lambda fit: (size_of(fit), fit.device))


def comparison_target(model: _JsonModel, fpga: dict) -> Target:
    """The FPGA's target, or, if it has none yet, an empty one in the only family."""
    try:
        return target_of(model, fpga)
    except NoTargetDevice:
        return untargeted(model, fpga)


def untargeted(model: _JsonModel, fpga: dict) -> Target:
    """No device yet: the library's one family, with no capacity of its own."""
    family = only_family(model)
    names = resource_names(model, family)
    return Target(
        device="",
        family=family,
        resource_names=names,
        capacity=with_zeros({}, names),
        margins=with_zeros(margins_of(model, fpga), names),
    )


def only_family(model: _JsonModel) -> str:
    """The family of every device in the library; an error if none or several."""
    families = sorted(
        {
            unqualified(family_attribute(model, name)["type"])
            for name in all_devices(model)
        }
    )
    if len(families) == 1:
        return families[0]
    found = ", ".join(families) if families else "none"
    raise ModelError(
        f"cannot offer devices to choose from: the device library has one family "
        f"per design, and has {found}. Set the device with "
        "`ha op set_device def=<FPGA> device=<device>`."
    )


def all_devices(model: _JsonModel) -> list[str]:
    """Every device (non-abstract FpgaDevice specialization) in the library."""
    return [
        entry[1]["name"]  # the library's devices: one name each, written bare
        for name, entry in model.defs.items()
        if entry[0] == "attributeDefs"
        and not entry[1].get("isAbstract")
        and specializes(model, name, DEVICE_ROOT)
    ]


def family_devices(model: _JsonModel, family: str) -> list[str]:
    """The devices of a family."""
    return [
        name
        for name in all_devices(model)
        if unqualified(family_attribute(model, name)["type"]) == family
    ]


def device_fit(model: _JsonModel, report: ResourceReport, device: str) -> DeviceFit:
    target = report.target
    capacity_name = family_attribute(model, device)["name"]
    values = inherited_values(model, device).get(capacity_name, {})
    capacity = with_zeros(values, target.resource_names)
    budget = {
        name: budget_of(capacity[name], target.margins[name])
        for name in target.resource_names
    }
    levels = {
        name: level_of(report.top.used[name], capacity[name], budget[name])
        for name in target.resource_names
    }
    return DeviceFit(device, capacity, budget, levels)


def size_of(fit: DeviceFit) -> list[int]:
    """Devices compare by their capacity, resource by resource."""
    return list(fit.capacity.values())


def smallest_fit(fits: list[DeviceFit]) -> str | None:
    """The first device (smallest first) the design fits within its budgets."""
    fitting = [fit.device for fit in fits if fit.verdict() == FITS]
    if not fitting:
        return None
    return fitting[0]


def device_fits_as_dict(report: ResourceReport, fits: list[DeviceFit]) -> dict:
    """The device comparison as JSON for HA 2."""
    target = report.target
    return {
        "top": report.top.definition,
        "target": target.device,
        "family": target.family,
        "resourceNames": target.resource_names,
        "margins": target.margins,
        "used": report.top.used,
        "smallestFit": smallest_fit(fits),
        "devices": [fit_as_dict(fit) for fit in fits],
        "toBreakDown": report.to_break_down(),
        "notEstimated": report.not_estimated(),
    }


def fit_as_dict(fit: DeviceFit) -> dict:
    return {
        "device": fit.device,
        "capacity": fit.capacity,
        "budget": fit.budget,
        "levels": fit.levels,
        "verdict": fit.verdict(),
    }

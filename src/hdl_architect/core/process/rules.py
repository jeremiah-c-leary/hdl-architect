"""What a process rule is, the registry of them, and running one.

A rule has an ID by topic (`port_001`), kept when it moves to another step
or shows in several (Decided 2), and says what it checks, why, and where to
fix it: `ha check --explain <id>` prints that, and docs/rules.md lists them
all. Its check reads the model (a Design) and says how many elements it
checked and which of them fail, one finding per element, so a step's window
can say "14 of 16" (Decided 3). A rule that cannot check yet (the estimates
before a device is chosen) says why instead: the step's badge shows ?.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import import_module
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from hdl_architect.core.process.design import Design

TOPIC_MODULES = (
    "system_rules",
    "structure_rules",
    "resource_rules",
    "clock_rules",
    "address_rules",
    "behaviour_rules",
)


@dataclass(frozen=True)
class Finding:
    """One element that fails a rule: its path or name, and what is wrong."""

    element: str
    detail: str
    # where HA 2's [Go] opens it, for the rule's `go`: def, port, sheet,
    # part or name (only what that place needs)
    target: dict = field(default_factory=dict, compare=False)

    def text(self) -> str:
        return f"{self.element}: {self.detail}"


@dataclass(frozen=True)
class Checked:
    """What a rule's check found: how many elements it checked and which of
    them fail; or, when it cannot check yet, why not."""

    count: int
    findings: tuple[Finding, ...] = ()
    blocked: str = ""
    # why the rule does not apply to this design (no part has registers);
    # a step whose rules all say so shows NA
    not_applicable: str = ""

    @property
    def passed(self) -> int:
        return self.count - len(self.findings)


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    step: str  # the slug of the step it belongs to (steps.py)
    checks: str
    why: str
    fix: str
    check: Callable[[Design], Checked] = field(compare=False, repr=False)
    go: str = ""  # where a finding is fixed in HA 2 (GO_PLACES); "" for none


# Where a finding's [Go] opens in HA 2, and what its target says.
GO_PLACES = {
    "properties": "the port's Properties… (def, port)",
    "part-def/partDef": "the part def window, [Part def] (def)",
    "part-def/attributes": "the part def window, [Attributes] (def)",
    "part-def/datasheet": "the part def window, [Datasheet] (def)",
    "part-def/ports": "the part def window, [Port usages] (def, port)",
    "part-def/actions": "the part def window, [Perform actions] (def)",
    "sheet": "the sheet, the part selected (sheet, part)",
    "net-menu": "the sheet, the port's net menu open (sheet, part, port)",
    "package": "the Package window on a definition (name)",
    "cdc/clockGroups": "the CDC window, [Clock groups]",
    "cdc/crossings": "the CDC window, [Crossings]",
    "memory-map": "the Memory map window",
    "actions": "the Actions window",
    "requirements": "Requirements mode, the requirement selected (name)",
}


REGISTRY: dict[str, Rule] = {}


def rule(**fields) -> Callable:
    """Register the decorated check as a rule: rule(id=..., title=..., ...)."""

    def register(check: Callable[[Design], Checked]) -> Callable:
        if fields["id"] in REGISTRY:
            raise ValueError(f"two rules are named {fields['id']}")
        if fields.get("go", "") not in ("", *GO_PLACES):
            raise ValueError(f"{fields['id']}: no place {fields['go']}")
        REGISTRY[fields["id"]] = Rule(check=check, **fields)
        return check

    return register


def all_rules() -> list[Rule]:
    """Every rule, in ID order (their modules are imported on first use)."""
    for name in TOPIC_MODULES:
        import_module(f"hdl_architect.core.process.{name}")
    return sorted(REGISTRY.values(), key=lambda each: id_order(each.id))


def id_order(rule_id: str) -> tuple[str, int]:
    topic, _, number = rule_id.rpartition("_")
    return topic, int(number)


def rule_named(rule_id: str) -> Rule | None:
    return {each.id: each for each in all_rules()}.get(rule_id)


def rules_of_step(slug: str) -> list[Rule]:
    return [each for each in all_rules() if each.step == slug]


def run(rule_: Rule, design: Design) -> Checked:
    """The rule's result on the design."""
    return rule_.check(design)


def counted(found: list[Finding], count: int) -> Checked:
    """A result from the findings and the number of elements checked."""
    return Checked(count, tuple(found))


def not_applicable(reason: str) -> Checked:
    """The rule does not apply to this design, and why."""
    return Checked(0, not_applicable=reason)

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

    def text(self) -> str:
        return f"{self.element}: {self.detail}"


@dataclass(frozen=True)
class Checked:
    """What a rule's check found: how many elements it checked and which of
    them fail; or, when it cannot check yet, why not."""

    count: int
    findings: tuple[Finding, ...] = ()
    blocked: str = ""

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


REGISTRY: dict[str, Rule] = {}


def rule(**fields) -> Callable:
    """Register the decorated check as a rule: rule(id=..., title=..., ...)."""

    def register(check: Callable[[Design], Checked]) -> Callable:
        if fields["id"] in REGISTRY:
            raise ValueError(f"two rules are named {fields['id']}")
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

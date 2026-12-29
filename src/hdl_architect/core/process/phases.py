"""The phases of the design process (process phases, Decided 4; outline
P1): Bid, Architecture, Preliminary design, Simulation, Build and
Documentation. A phase is a gate: the activities, and sometimes only some
of an activity's rules, that must be green before the design moves on.
Each phase adds to the one before it, so a phase never needs less than
the phases before it. HA does not record which phase a design is in
(Decided 5).
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.process.rules import all_rules, rule_named
from hdl_architect.core.process.steps import Step, slug_of, step_named


@dataclass(frozen=True)
class Phase:
    slug: str
    name: str
    added: tuple[str, ...]  # what it adds: activity slugs and rule ids
    activities: frozenset[str]  # every activity in it, this phase's and before
    rules: frozenset[str]  # every rule it counts, this phase's and before

    def has(self, step: Step) -> bool:
        """The activity is in the phase, or (a sub-process) holds one that is."""
        return step.slug in self.activities or any(map(self.has, step.steps))

    def partial(self, step: Step) -> bool:
        """The phase counts only some of the task's rules."""
        own = rules_of(step.slug)
        return self.has(step) and any(each not in self.rules for each in own)


def rules_of(slug: str) -> list[str]:
    return [each.id for each in all_rules() if each.step == slug]


def build(adds: list[tuple[str, tuple[str, ...]]]) -> tuple[Phase, ...]:
    """The phases from what each adds, each holding all before it."""
    phases, activities, rules = [], frozenset(), frozenset()
    for name, added in adds:
        for each in added:
            activities, rules = add(each, activities, rules)
        phases.append(Phase(slug_of(name), name, added, activities, rules))
    return tuple(phases)


def add(name: str, activities: frozenset, rules: frozenset) -> tuple:
    """Add an activity (with everything inside it) or one rule."""
    found = rule_named(name)
    if found is not None:
        return activities | {found.step}, rules | {found.id}
    inner = [each.slug for each in step_named(name).walk()]
    whole = [rule_id for slug in inner for rule_id in rules_of(slug)]
    return activities | set(inner), rules | set(whole)


# What each phase adds to the one before (the mockup's section 3, agreed by
# the owner 2026-12-27). Architecture counts only the scenarios described
# (with Gherkin); Preliminary design adds the rest of Define Behaviour.
# scenario_001 (descriptions) moved to Preliminary design (the owner,
# 2026-12-29): the Gherkin rows say enough for now; decided later.
PHASES = build(
    [
        ("Bid", ("create-quote",)),
        (
            "Architecture",
            (
                "import-requirements",
                "detail-architecture",
                "scenario_003",
                "scenario_005",
                "scenario_006",
            ),
        ),
        ("Preliminary design", ("define-behaviour", "trace-requirements")),
        ("Simulation", ("scaffold-design", "implement")),
        ("Build", ("build",)),
        ("Documentation", ("document",)),
    ]
)


def phase_named(slug: str) -> Phase | None:
    return next((each for each in PHASES if each.slug == slug), None)

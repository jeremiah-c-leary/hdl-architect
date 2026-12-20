"""A step's results: its rules' results, and its badge (Decided 8: a
sub-process counts each finding once)."""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Rule, rules_of_step, run
from hdl_architect.core.process.steps import Step

NO_RULES = "–"  # greyed, or no rules yet
DONE = "✓"
UNKNOWN = "?"  # a rule cannot check yet
NOT_APPLICABLE = "NA"  # no rule applies to this design (no registers)


@dataclass(frozen=True)
class RuleResult:
    rule: Rule
    checked: Checked


@dataclass(frozen=True)
class StepResult:
    step: Step
    rules: tuple[RuleResult, ...]
    steps: tuple[StepResult, ...]

    def all_rules(self) -> list[RuleResult]:
        inner = [each for step in self.steps for each in step.all_rules()]
        return list(self.rules) + inner

    def findings(self) -> set[tuple[str, str]]:
        """Each failing (rule, element) once, however many steps show it."""
        return {
            (result.rule.id, finding.element)
            for result in self.all_rules()
            for finding in result.checked.findings
        }

    def badge(self) -> str:
        results = self.all_rules()
        if not results:
            return NO_RULES
        if self.findings():
            return str(len(self.findings()))
        if any(result.checked.blocked for result in results):
            return UNKNOWN
        if all(result.checked.not_applicable for result in results):
            return NOT_APPLICABLE
        return DONE


class Results:
    """Runs each rule once, however many steps ask for it."""

    def __init__(self, design: Design):
        self.design = design
        self.cache: dict[str, Checked] = {}

    def of_rule(self, rule_: Rule) -> RuleResult:
        if rule_.id not in self.cache:
            self.cache[rule_.id] = run(rule_, self.design)
        return RuleResult(rule_, self.cache[rule_.id])

    def of_step(self, step: Step) -> StepResult:
        rules = (
            () if step.greyed else tuple(map(self.of_rule, rules_of_step(step.slug)))
        )
        return StepResult(step, rules, tuple(map(self.of_step, step.steps)))

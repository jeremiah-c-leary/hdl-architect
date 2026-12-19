"""Tests' helper: one process rule's findings on a model, as text."""

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import rule_named, run


def findings(paths, top: str, rule_id: str) -> list[str]:
    """`rule_id`'s findings ("element: detail") on the model at `paths`."""
    model = _JsonModel([str(path) for path in paths])
    checked = run(rule_named(rule_id), Design(model, top))
    return [finding.text() for finding in checked.findings]

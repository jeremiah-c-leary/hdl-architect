"""The phases as text and JSON: `ha check --phase NAME` (one phase's
activities and rules), `ha check --phases` (every activity by every
phase: the table) and the Phases section of docs/rules.md."""

from __future__ import annotations

from hdl_architect.core.process.phases import PHASES, Phase, rules_of
from hdl_architect.core.process.results import Results, StepResult
from hdl_architect.core.process.steps import PROCESS, Step, path_to
from hdl_architect.core.process.text import INDENT, step_json, step_lines

OUTSIDE = "·"  # the activity is not in the phase
NO_CHECKS = "◌"  # HA has no rules for the activity yet
NEEDS = "needs checks HA does not have yet"
GAP = 2  # spaces between the table's columns


# ---------------------------------------------------------------- one phase


def greyed(result: StepResult) -> list[Step]:
    """The activities in the phase HA has no rules for."""
    own = [result.step] if result.step.greyed else []
    return own + [each for inner in result.steps for each in greyed(inner)]


def blocked(result: StepResult) -> list[Step]:
    """The tasks with a rule that cannot check yet."""
    own = [result.step] if any(each.checked.blocked for each in result.rules) else []
    return own + [each for inner in result.steps for each in blocked(inner)]


def is_green(result: StepResult) -> bool:
    return not (result.findings() or blocked(result) or greyed(result))


def status(result: StepResult) -> str:
    """ "10 to go; needs checks HA does not have yet (Implement)", or "done"."""
    count = len(result.findings())
    parts = [f"{count} to go"] if count else []
    if blocked(result):
        parts.append(f"can't check yet ({names(blocked(result))})")
    if greyed(result):
        parts.append(f"{NEEDS} ({names(greyed(result))})")
    return "; ".join(parts) or "done"


def names(steps: list[Step]) -> str:
    return ", ".join(each.name for each in steps)


def phase_lines(result: StepResult, phase: Phase) -> list[str]:
    """The phase's heading, then each of its activities' rules and findings."""
    lines = [f"{phase.name} (phase): {status(result)}"]
    for inner in result.steps:
        lines += ["", *step_lines(inner)]
    return lines


def phase_summary(result: StepResult, phase: Phase) -> dict:
    return {
        "phase": phase.slug,
        "name": phase.name,
        "green": is_green(result),
        "status": status(result),
        "findings": len(result.findings()),
        "blocked": [each.slug for each in blocked(result)],
        "needsChecks": [each.slug for each in greyed(result)],
    }


def phase_badges(result: StepResult, phase: Phase) -> dict:
    """Each activity in the phase by slug: its badge and findings there, and
    the rules the phase counts (HA 2's PROCESS pane dims the others)."""
    found = {}
    for inner in result.steps:
        found[inner.step.slug] = {
            "badge": inner.badge(),
            "findings": len(inner.findings()),
            "partial": phase.partial(inner.step),
            "rules": [each.rule.id for each in inner.rules],
        }
        found.update(phase_badges(inner, phase))
    return found


def process_json(results: Results) -> dict:
    """GET /api/process: the whole process (`ha check --activity --json`)
    and each phase's summary and badges (outline P2: HA 2 never works the
    phases out for itself)."""
    phases = []
    for phase in PHASES:
        result = results.of_phase(PROCESS, phase)
        summary = {**phase_summary(result, phase), "footer": footer(result)}
        phases.append({**summary, "activities": phase_badges(result, phase)})
    return {**step_json(results.of_step(PROCESS)), "phases": phases}


def phase_json(result: StepResult, phase: Phase) -> dict:
    activities = [step_json(inner) for inner in result.steps]
    return {**phase_summary(result, phase), "activities": activities}


# ---------------------------------------------------------------- the table


def rows(step: Step = PROCESS, depth: int = 0) -> list[tuple[int, Step]]:
    """Every activity with its depth, sub-processes before their own."""
    found = []
    for inner in step.steps:
        found += [(depth, inner), *rows(inner, depth + 1)]
    return found


def mark(results: Results, step: Step, phase: Phase) -> str:
    """A task's cell: ✓, a number of findings, ? or NA (its badge), · not
    in the phase, ◌ no rules yet."""
    if not phase.has(step):
        return OUTSIDE
    if step.greyed:
        return NO_CHECKS
    return results.of_phase(step, phase).badge()


def counted(step: Step, phase: Phase) -> list[str]:
    """The task's rules the phase counts."""
    if not phase.has(step):
        return []
    return [each for each in rules_of(step.slug) if each in phase.rules]


def cell_text(results: Results, step: Step, phase: Phase) -> str:
    """The cell, saying how many rules count when the phase takes only some."""
    text = mark(results, step, phase)
    if phase.partial(step):
        return f"{text} ({len(counted(step, phase))} rules)"
    return text


def footer(result: StepResult) -> str:
    """ "done", "10 to go", and ◌ or ? when not green for those reasons."""
    if is_green(result):
        return "done"
    count = len(result.findings())
    parts = [f"{count} to go"] if count else []
    parts += [NO_CHECKS] if greyed(result) else []
    parts += ["?"] if blocked(result) else []
    return " ".join(parts)


def table_lines(results: Results) -> list[str]:
    """The activities by the phases (process phases, section 2)."""
    labels = [INDENT * depth + step.name for depth, step in rows()]
    columns = [table_column(results, phase) for phase in PHASES]
    lines = []
    for index, label in enumerate(["", *labels, "", ""]):
        cells = [column[index] for column in columns]
        lines.append(table_line(label, labels, cells))
    return lines + ["", LEGEND]


def table_column(results: Results, phase: Phase) -> list[str]:
    """A phase's column: its name, a cell per row, a rule, its footer."""
    cells = [
        "" if step.steps else cell_text(results, step, phase) for _, step in rows()
    ]
    end = footer(results.of_phase(PROCESS, phase))
    width = max(len(text) for text in [phase.name, end, *cells])
    return [each.ljust(width) for each in [phase.name, *cells, "─" * width, end]]


def table_line(label: str, labels: list[str], cells: list[str]) -> str:
    width = max(map(len, labels)) + GAP
    return (label.ljust(width) + (" " * GAP).join(cells)).rstrip()


LEGEND = (
    f"✓ done   a number: findings   ? can't check yet   {OUTSIDE} not in the "
    f"phase   {NO_CHECKS} HA has no rules yet ({NEEDS})"
)


def table_json(results: Results) -> dict:
    """The table for agents: each phase's summary, and each activity's cells."""
    phases = [phase_summary(results.of_phase(PROCESS, each), each) for each in PHASES]
    return {"phases": phases, "activities": row_json(results, PROCESS)}


def row_json(results: Results, step: Step) -> list[dict]:
    return [
        {
            "activity": inner.slug,
            "kind": inner.kind,
            "name": inner.name,
            "cells": [] if inner.steps else cells_json(results, inner),
            "activities": row_json(results, inner),
        }
        for inner in step.steps
    ]


def cells_json(results: Results, step: Step) -> list[dict]:
    return [
        {
            "phase": phase.slug,
            "mark": mark(results, step, phase),
            "partial": phase.partial(step),
            "rules": counted(step, phase),
        }
        for phase in PHASES
    ]


# ---------------------------------------------------------------- docs/rules.md

PHASES_LEAD = """## Phases

Each phase adds to the one before it: a phase counts everything the
phases before it count. Run `ha check --phase <name>` for one phase
(exit 1 until it is green), `ha check --phases` for every activity by
every phase."""


def phases_markdown() -> str:
    blocks = [PHASES_LEAD]
    previous = None
    for phase in PHASES:
        blocks.append(phase_section(phase, previous))
        previous = phase
    return "\n\n".join(blocks)


def phase_section(phase: Phase, previous: Phase | None) -> str:
    lead = f"Adds to {previous.name}:" if previous else "Holds:"
    added = [step for _, step in rows() if new_rules(step, phase, previous)]
    items = [f"- {added_line(step, phase, previous)}" for step in added]
    return f"### {phase.name} (`{phase.slug}`)\n\n{lead}\n\n" + "\n".join(items)


def new_rules(step: Step, phase: Phase, previous: Phase | None) -> list[str]:
    """The task's rules this phase adds; a greyed task it adds, ["◌"]."""
    if step.steps or not phase.has(step):
        return []
    if previous is not None and previous.has(step) and step.greyed:
        return []
    before = counted(step, previous) if previous else []
    added = [each for each in counted(step, phase) if each not in before]
    return [NO_CHECKS] if step.greyed else added


def added_line(step: Step, phase: Phase, previous: Phase | None) -> str:
    where = " › ".join(each.name for each in path_to(step.slug))
    if step.greyed:
        return f"{where}: {NEEDS}"
    rules = ", ".join(new_rules(step, phase, previous))
    if phase.partial(step):
        return f"{where}: {rules} (only these)"
    if previous is not None and previous.has(step):
        return f"{where}: {rules} (the rest)"
    return f"{where}: {rules}"

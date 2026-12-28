"""The design process and its rules (the process outline, agreed with the
user 2026-12-19: the drone design's doc/process/process-outline.md).

- steps.py: the activities, as HA 2's PROCESS pane draws them (BPMN: tasks,
  and sub-processes that hold activities and fold).
- phases.py: the phases (Bid ... Documentation), each the activities and
  rules that must be green before the design moves on.
- rules.py: what a rule is, the registry, and running one.
- design.py: what the rules read from the model, read once.
- *_rules.py: the rules, by topic. Each rule checks the model only (never
  the workspace, tool results or CI: Decided 13, 14); HA 2, `ha check
  --activity` and the SDD's warnings all run these same rules.
- text.py: the rules and their results as text, JSON and docs/rules.md.
- phase_text.py: the phases as text and JSON (`ha check --phase`,
  `--phases`) and docs/rules.md's Phases section.
"""

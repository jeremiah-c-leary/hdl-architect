"""reset_003: a register block's reset says its polarity, so `ha check`
agrees with `ha regs`, which never guesses one (the user, 2026-12-08;
sensor hub trial C1, issue 7: the check was green, then `ha regs` refused
all five register blocks)."""

import json

from rule_findings import findings
from test_scaffold_register_maps import make_project, add_memory_map
from hdl_architect.core.files import write_model_file


def with_polarity(tmp_path, active):
    """The register-map project, its Leaf's reset given `active` (or not)."""
    project = make_project(tmp_path, add_memory_map)
    path = project / "design" / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    leaf = next(d for d in doc["package"]["partDefs"] if d["name"] == "Leaf")
    reset = next(p for p in leaf["ports"] if p["type"] == "ResetIn")
    reset.setdefault("redefines", {}).pop("active", None)
    if active:
        reset["redefines"]["active"] = {"expr": f"ActiveLevel::{active}"}
    write_model_file(path, doc)
    return [project / "design" / "sysml"]


def test_a_register_block_whose_reset_says_no_polarity_is_found(tmp_path):
    found = findings(with_polarity(tmp_path, None), "Top", "reset_003")
    assert "Leaf.rst: no polarity yet (active low or high)" in found


def test_a_register_block_whose_reset_says_high_is_fine(tmp_path):
    found = findings(with_polarity(tmp_path, "high"), "Top", "reset_003")
    assert not any(line.startswith("Leaf.") for line in found)

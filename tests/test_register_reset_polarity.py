"""reset_003: a register block's reset says its polarity, so `ha check`
agrees with `ha regs`, which never guesses one (the user, 2026-12-08;
sensor hub trial C1, issue 7: the check was green, then `ha regs` refused
all five register blocks). reset_004: the resets on one reset tree have
the same polarity (the owner, 2026-12-27)."""

import json

from rule_findings import findings
from test_scaffold_register_maps import make_project, add_memory_map
from hdl_architect.cli import main as cli
from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design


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


# ---------------------------------------------------------------- reset_004

TOP = "HubFpga"
WIRES = (("A.rst", "rst_n"), ("B.rst", "rst_n"), ("PS.rst", "ps_rst"))


def two_trees(folder, levels: dict) -> list:
    """Pin rst_n resets A (Leaf) and B (Other); pin ps_rst resets the hard
    macro PS (Ps): two reset trees. `levels`: (part def, port) -> level."""
    create_design(folder, TOP, "XCZU1CG")
    sysml = ["--path", str(folder / "sysml")]
    for name, kind in (("Leaf", "Rtl"), ("Other", "Rtl"), ("Ps", "HardMacro")):
        ha(sysml, "add-part-def", name, "--kind", kind, "--top", TOP, "--automatic")
    for usage, definition in (("A", "Leaf"), ("B", "Other"), ("PS", "Ps")):
        ha(sysml, "add-part-usage", f"{TOP}.{usage}", "--def", definition)
    for pin in ("rst_n", "ps_rst"):
        ha(sysml, "add-port", f"{TOP}.{pin}", "--type", "ResetIn")
    for end, source in WIRES:
        ha(sysml, "op", "assign_net", f"sheet={TOP}", f"end={end}", f"source={source}")
    for (definition, port), level in levels.items():
        set_level(sysml, definition, port, level)
    return [folder / "sysml"]


def set_level(sysml, definition, port, level) -> None:
    settings = json.dumps({"active": {"expr": f"ActiveLevel::{level}"}})
    words = ["op", "set_port_properties", f"def={definition}", f"port={port}"]
    ha(sysml, *words, f"settings={settings}")


def ha(sysml, *words) -> None:
    assert cli([*words, *sysml]) == 0, words


def test_a_hard_macro_on_its_own_tree_may_differ(tmp_path):
    """The owner, 2026-12-27: "the reset going to the PS is its own tree and
    can be a different polarity than the resets out of the synchronizers"."""
    levels = {("Leaf", "rst"): "high", ("Other", "rst"): "high", ("Ps", "rst"): "low"}
    assert findings(two_trees(tmp_path, levels), TOP, "reset_004") == []


def test_opposite_polarities_on_one_tree_are_found_both_on_a_tie(tmp_path):
    levels = {("Leaf", "rst"): "high", ("Other", "rst"): "low"}
    tie = "on the reset tree of rst_n (as many of its inputs are active low as high)"
    assert findings(two_trees(tmp_path, levels), TOP, "reset_004") == [
        f"Leaf.rst: active high, {tie}",
        f"Other.rst: active low, {tie}",
    ]


def test_the_source_s_polarity_decides(tmp_path):
    """A reset pin that says its level: the inputs that differ from it."""
    levels = {("Leaf", "rst"): "high", ("Other", "rst"): "low", (TOP, "rst_n"): "low"}
    assert findings(two_trees(tmp_path, levels), TOP, "reset_004") == [
        "Leaf.rst: active high, on the reset tree of rst_n (its source is active low)"
    ]

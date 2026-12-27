"""Reading a scenario's Gherkin rows (the `@GherkinStep` metadata usages on
its action def, in order). Kept apart from core/scenario_gherkin.py, which
changes them, so the reports can read the rows without the operations.
"""

from __future__ import annotations

GHERKIN_STEP = "GherkinStep"
GHERKIN_KEYWORD = "GherkinKeyword"
KEYWORDS = ("Given", "When", "Then", "And")


def is_gherkin_step(applied: dict) -> bool:
    return applied.get("type", "").split("::")[-1] == GHERKIN_STEP


def gherkin_rows(definition: dict) -> list[dict]:
    """The scenario's rows in order: {"keyword", "statement", "context"}
    (context None on a row that names none)."""
    return [
        row_of(applied)
        for applied in definition.get("metadata", [])
        if is_gherkin_step(applied)
    ]


def row_of(applied: dict) -> dict:
    values = applied.get("values") or {}
    keyword = values.get("keyword")
    text = keyword.get("expr") if isinstance(keyword, dict) else keyword
    return {
        "keyword": str(text or "").split("::")[-1],
        "statement": values.get("statement", ""),
        "context": values.get("context"),
    }


# ---------------------------------------------------------------- the ports


HARD_BLOCK = "HardMacro"
TURNED = {"in": "out", "out": "in"}


def gherkin_contexts(model, top: str) -> dict[str, set]:
    """The ports a row of the FPGA's scenarios may name, each with the ways
    its items go seen from the FPGA's logic ("in": a stimulus arrives there,
    "out": a result is seen there): the FPGA's own ports, then each hard
    block's on its sheet (`PS.FPD_CSR_1`; the owner, 2026-12-27). `model` is
    core.model's loader."""
    from hdl_architect.core.port_items import loader_port_defs, port_items
    from hdl_architect.core.resources import part_def, part_generals

    port_def_of = loader_port_defs(model)
    owner = part_def(model, top)
    found = {}
    for port in owner.get("ports", []):
        found[port["name"]] = ways(port_def_of, port, port_items)
    for part in owner.get("parts", []):
        block = part_def(model, part["type"])
        if HARD_BLOCK not in part_generals(model, block):
            continue
        for port in block.get("ports", []):
            # Seen from the other side: what the PS sends arrives in the logic.
            seen = ways(port_def_of, port, port_items)
            found[f"{part['name']}.{port['name']}"] = {TURNED[w] for w in seen}
    return found


def ways(port_def_of, port: dict, port_items) -> set:
    found = set()
    for item in port_items(port_def_of, port):
        found |= both_ways(item["direction"])
    return found


def both_ways(direction: str) -> set:
    """An inout item (a bidirectional pin) goes in and out."""
    return {"in", "out"} if direction == "inout" else {direction}


def expected_ways(rows: list[dict]) -> list[str | None]:
    """For each row, the way its port must carry: "in" for a When and an
    And under it, "out" for a Then and an And under it; None for a Given and
    the Ands under it (any port, or none)."""
    found, current = [], None
    for row in rows:
        keyword = row["keyword"]
        if keyword == "Given":
            current = None
        elif keyword == "When":
            current = "in"
        elif keyword == "Then":
            current = "out"
        found.append(current)
    return found


# ---------------------------------------------------------------- the walk


def hard_block_parts(model, top: str) -> set[str]:
    """The names of the top's part usages that are hard blocks (the PS)."""
    from hdl_architect.core.resources import part_def, part_generals

    found = set()
    for part in part_def(model, top).get("parts", []):
        if HARD_BLOCK in part_generals(model, part_def(model, part["type"])):
            found.add(part["name"])
    return found


def walk_ends(tree: dict, hard_blocks: set[str]) -> tuple[set, set]:
    """Where a walked scenario's paths start and end, as Gherkin rows name
    ports (core/scenario_tree.py's tree):
    - starts: a sheet port an item comes in by; a hard block's port a step
      of it sends on (the PS starts a write);
    - ends: a sheet port an item leaves by; a hard block's port an item
      arrives at (an interrupt reaches the PS)."""
    starts, ends = set(), set()
    for path in tree.get("paths", []):
        if path.get("from"):
            starts.add(path["from"])
        visit(path.get("node"), hard_blocks, starts, ends)
    return starts, ends


def visit(node: dict | None, hard_blocks: set[str], starts: set, ends: set) -> None:
    if node is None:
        return
    at_hard_block = node["part"] in hard_blocks
    if at_hard_block and node.get("accept"):
        ends.add(f"{node['part']}.{node['accept']['port']}")
    for branch in node.get("branches", []):
        if at_hard_block:
            starts.add(f"{node['part']}.{branch['port']}")
        if branch.get("state") == "ends":
            ends.add(branch["to"])
        elif branch.get("at") and branch["at"]["part"] in hard_blocks:
            ends.add(branch["to"])
        for child in branch.get("next", []):  # the steps it leads to
            visit(child, hard_blocks, starts, ends)

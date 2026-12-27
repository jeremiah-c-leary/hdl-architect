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

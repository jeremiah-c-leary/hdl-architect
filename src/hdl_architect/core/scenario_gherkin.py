"""A scenario's Gherkin (the user, 2026-12-27; docs/scenario-gherkin.md):
its Given/When/Then as rows, each with the port it happens on, instead of
free text in its description.

Each row is a metadata usage of the library's `metadata def GherkinStep` on
the scenario's action def, in order:

    action def Software_enables_buzzer {
        @GherkinStep {
            keyword = GherkinKeyword::Given; statement = "The FPGA is out of reset";
        }
        @GherkinStep {
            keyword = GherkinKeyword::When; statement = "Software writes BUZZER_EN = 1";
            context = "PS.FPD_CSR_2";
        }
        @GherkinStep {
            keyword = GherkinKeyword::Then; statement = "The buzzer sounds";
            context = "BUZZER";
        }
        @GherkinStep {
            keyword = GherkinKeyword::And; statement = "The buzzer count goes up";
            context = "";
        }
    }

The Gherkin says what the scenario is for, independent of the block diagram;
its walked steps say how. A row's context is a port of the FPGA (`BUZZER`) or
of a hard block on its sheet (`PS.FPD_CSR_2`), as connections name their
ends; "" is the FPGA itself (a counter increments); a Given has none.
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core import action_ops
from hdl_architect.core.action_body import version_of
from hdl_architect.core.cdc_review_ops import ensure_library_import
from hdl_architect.core.gherkin import (
    GHERKIN_KEYWORD,
    GHERKIN_STEP,
    KEYWORDS,
    both_ways,
    is_gherkin_step,
)
from hdl_architect.core.ops import Model, OpError, Result, _part_generals, ident, short
from hdl_architect.core.port_items import ops_port_defs, port_items

GHERKIN_SCHEMA_VERSION = "0.21"
HARD_BLOCK = "HardMacro"
INTERNAL = ""


@dataclass
class Context:
    """A port a row may name: `name` as the row writes it, and which ways
    its items go seen from the FPGA's logic ("in": a stimulus can arrive
    there, "out": a result can be seen there)."""

    name: str
    ways: set


# ---------------------------------------------------------------- reading


def contexts_of(model: Model, sheet: str) -> dict[str, Context]:
    """The ports a row of the sheet's scenarios may name: the sheet's own,
    then each hard block's on it (the owner, 2026-12-27: not other part
    usages, so the Gherkin stays independent of the block diagram)."""
    owner = model.part_def(sheet)[2]
    port_def_of = ops_port_defs(model)
    found = {}
    for port in ports_of(model, owner):
        name = ident(port)
        found[name] = Context(name, item_ways(port_def_of, port))
    for part in owner.get("parts", []):
        if HARD_BLOCK not in _part_generals(model, short(part["type"])):
            continue
        block = model.part_def(short(part["type"]))[2]
        for port in ports_of(model, block):
            name = f"{part['name']}.{ident(port)}"
            # A hard block's port is seen from the other side: what the PS
            # sends arrives in the FPGA's logic.
            found[name] = Context(name, turned(item_ways(port_def_of, port)))
    return found


def ports_of(model: Model, owner: dict) -> list[dict]:
    """The part def's ports, and those of the part defs it specializes."""
    found = []
    for name in sorted(_part_generals(model, owner["name"])):
        found += model.part_defs[name][2].get("ports", [])
    return found


def item_ways(port_def_of, port: dict) -> set:
    found = set()
    for item in port_items(port_def_of, port):
        found |= both_ways(item["direction"])
    return found


def turned(ways: set) -> set:
    return {{"in": "out", "out": "in"}.get(way, way) for way in ways}


# ---------------------------------------------------------------- the operation


def set_gherkin(model: Model, sheet: str, perform: str, rows: list) -> Result:
    """The scenario's Gherkin is these rows, in order (all of them: HA 2
    sends the whole list whenever a field is left)."""
    owner = model.part_def(sheet)[2]
    the_perform = action_ops.find_perform(owner, perform)
    file, _, definition = action_ops.action_def(model, the_perform["type"], owner)
    check_library(model)
    contexts = contexts_of(model, sheet)
    made = [applied_row(row, contexts) for row in check_rows(rows)]
    kept = [m for m in definition.get("metadata", []) if not is_gherkin_step(m)]
    definition["metadata"] = kept + made
    if not definition["metadata"]:
        del definition["metadata"]
    if made:
        # In the file's package: a nested package (a scenario group) has no imports.
        ensure_library_import(model, model.docs[file]["package"], GHERKIN_KEYWORD)
        uses_gherkin(model, file)
    return Result({file}, [f"{definition['name']}: {len(made)} Gherkin rows."])


def check_rows(rows) -> list[dict]:
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise OpError(
            "bad_request",
            'rows is a list of {"keyword", "statement", "context"?}, for example '
            'rows=\'[{"keyword": "When", "statement": "The user presses the '
            'button", "context": "BUTTON"}]\'',
        )
    for row in rows:
        if row.get("keyword") not in KEYWORDS:
            raise OpError(
                "bad_value",
                f"{row.get('keyword')!r} is not a Gherkin keyword "
                f"({', '.join(KEYWORDS)})",
            )
    return rows


def applied_row(row: dict, contexts: dict[str, Context]) -> dict:
    values = {
        "keyword": {"expr": f"{GHERKIN_KEYWORD}::{row['keyword']}"},
        "statement": str(row.get("statement") or ""),
    }
    context = row.get("context")
    if context is not None:
        check_context(context, contexts)
        values["context"] = context
    return {"type": GHERKIN_STEP, "values": values}


def check_context(context: str, contexts: dict[str, Context]) -> None:
    if context == INTERNAL or context in contexts:
        return
    raise OpError(
        "not_found",
        f"{context!r} is not a port of the FPGA or of a hard block on its "
        f'sheet ({", ".join(sorted(contexts)) or "none"}; "" is the FPGA itself)',
    )


def check_library(model: Model) -> None:
    if GHERKIN_KEYWORD not in model.attribute_defs:
        raise OpError(
            "old_library",
            "no GherkinKeyword: the design's copy of the library is older "
            "(run `ha update-library` in the design's folder)",
        )


def uses_gherkin(model: Model, file: str) -> None:
    """A file with a scenario's Gherkin is schema 0.21 at least."""
    doc = model.docs[file]
    if version_of(doc["schemaVersion"]) < version_of(GHERKIN_SCHEMA_VERSION):
        doc["schemaVersion"] = GHERKIN_SCHEMA_VERSION


GHERKIN_OPERATIONS = {
    "set_gherkin": (
        lambda m, a: set_gherkin(m, a["sheet"], a["perform"], a["rows"]),
        ["sheet", "perform", "rows"],
        [],
    ),
}
GHERKIN_OPERATIONS = {
    name: (action_ops.tracked(call), required, optional)
    for name, (call, required, optional) in GHERKIN_OPERATIONS.items()
}

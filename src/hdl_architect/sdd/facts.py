"""What the SDD takes from the model (core/design_facts.py, shared with the
process rules), and where its files are.

doc/sdd/          the hand-written files (ha scaffold-sdd), next to ha.toml
gen/doc/sdd/      what ha gen sdd writes (sdd.md, sdd.docx, sdd_context.svg)
"""

from __future__ import annotations

import os
from pathlib import Path

from hdl_architect.core.design_facts import (  # noqa: F401 (the SDD's names)
    DesignFacts,
    DesignSettings,
    Document,
    VendorPart,
    context_sheet,
    design_facts,
    design_settings,
)

FOLDER = Path("doc") / "sdd"
OUTPUT = Path("gen") / "doc" / "sdd"
CONTEXT_FILE = "sdd_context.svg"
# The context diagram as the hand-written files see it (a Markdown preview of
# doc/sdd/sdd-section_1-Scope.md shows it once ha gen sdd has drawn it).
CONTEXT_FROM_FOLDER = Path(os.path.relpath(OUTPUT / CONTEXT_FILE, FOLDER)).as_posix()

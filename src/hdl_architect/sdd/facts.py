"""What the SDD takes from the model (core/design_facts.py, shared with the
process rules), and where its files are.

doc/sdd/          the hand-written files (ha scaffold-sdd)
build/sdd/        what ha gen sdd writes (sdd.md, sdd.docx, sdd_context.svg);
                  built, not committed (the user, 2026-12-31)

Both are in the workspace (ha.toml's [scaffold] workspace), or next to
ha.toml when there is none.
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
OUTPUT = Path("build") / "sdd"
WAIVERS = "sdd_waivers.yaml"  # ELFWS waivers for ha gen sdd's warnings, in FOLDER
CONTEXT_FILE = "sdd_context.svg"
# The context diagram as the hand-written files see it (a Markdown preview of
# doc/sdd/sdd-section_1-Scope.md shows it once ha gen sdd has drawn it).
CONTEXT_FROM_FOLDER = Path(os.path.relpath(OUTPUT / CONTEXT_FILE, FOLDER)).as_posix()


def sdd_root(design: DesignSettings) -> Path:
    """Where doc/sdd/ and build/sdd/ are: the workspace, else beside ha.toml."""
    return design.workspace or design.folder

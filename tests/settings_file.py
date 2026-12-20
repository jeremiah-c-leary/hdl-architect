"""Tests' changes to a design's ha.toml. `ha new` writes every section
(2026-12-20), so a test replaces a section rather than adding a second one
(TOML refuses a section twice)."""

from __future__ import annotations

import json
from pathlib import Path

from hdl_architect.core.new_design import top_file_name


def set_scaffold(settings: Path, text: str) -> None:
    """Replace ha.toml's [scaffold] section by `text` (its keys' lines)."""
    replace_section(settings, "scaffold", text)


def replace_section(settings: Path, name: str, text: str) -> None:
    kept, skipping = [], False
    for line in settings.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            skipping = line.split("#")[0].strip() == f"[{name}]"
        if not skipping:
            kept.append(line)
    kept += ["", f"[{name}]", text.rstrip("\n")]
    settings.write_text("\n".join(kept) + "\n", encoding="utf-8")


def set_part_number(design: Path, top: str, number: str = "xc7a35ticsg324-1L"):
    """Give a new design's FPGA its part number (the [Datasheet] tab's), so
    `ha scaffold` has a part for Vivado and does not warn."""
    path = design / "sysml" / top_file_name(top)
    document = json.loads(path.read_text(encoding="utf-8"))
    part_defs = document["package"]["partDefs"]
    fpga = next(each for each in part_defs if each["name"] == top)
    fpga.setdefault("redefines", {})["partNumber"] = number
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

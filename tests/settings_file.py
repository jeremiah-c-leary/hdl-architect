"""Tests' changes to a design's ha.toml. `ha new` writes every section
(2026-12-20), so a test replaces a section rather than adding a second one
(TOML refuses a section twice)."""

from __future__ import annotations

from pathlib import Path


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

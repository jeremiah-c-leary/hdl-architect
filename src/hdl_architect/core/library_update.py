"""`ha update-library`: bring a design's copy of HA's standard library up to
date (the user, 2026-12-17, after losing a day to an old library/ folder).

`ha new` copies HA's library (src/hdl_architect/library/*.json) into the
design's library folder; later HA versions add to it (a new metadata def, a
kind's new attribute), and the design's copy falls behind. This finds each
library folder of the design (a folder named `library` under a model path
that holds at least one of HA's library files) and, for each of HA's files:

    missing here      copied in                         [ADDED]
    different here    copied over; the old one kept     [UPDATED]
                      beside it as NAME.json.old (.old.1, ... if taken),
                      which no model loader reads
    the same          left alone

A file HA's library does not have is left alone. With --check nothing is
written: the differences are listed and the exit code is 1 if there are any
(a CI gate).
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from hdl_architect.core.new_design import library_files

LIBRARY = "library"
SKIPPED_FOLDERS = {"gen", "node_modules", "__pycache__"}


@dataclass(frozen=True)
class Change:
    """One library file to change: [ADDED] or [UPDATED]."""

    kind: str
    target: Path
    source: Path


def library_folders(model_paths: list[Path]) -> list[Path]:
    """The design's library folders, each once, in path order."""
    names = {source.name for source in library_files()}
    found: list[Path] = []
    for root in model_paths:
        for folder in folders_named_library(Path(root)):
            holds_ours = any((folder / name).is_file() for name in names)
            if holds_ours and folder.resolve() not in found:
                found.append(folder.resolve())
    return found


def folders_named_library(root: Path) -> list[Path]:
    if root.name == LIBRARY:
        return [root]
    found = []
    for folder in sorted(root.rglob(LIBRARY)):
        if folder.is_dir() and not skipped(folder.relative_to(root)):
            found.append(folder)
    return found


def skipped(relative: Path) -> bool:
    parts = relative.parts[:-1]
    return any(part in SKIPPED_FOLDERS or part.startswith(".") for part in parts)


def changes_for(folder: Path) -> list[Change]:
    """What updating this library folder changes, file by file."""
    found = []
    for source in library_files():
        target = folder / source.name
        if not target.is_file():
            found.append(Change("ADDED", target, source))
        elif not filecmp.cmp(source, target, shallow=False):
            found.append(Change("UPDATED", target, source))
    return found


def apply(change: Change) -> Path | None:
    """Copy the file in; the old one is kept first. Returns where it went."""
    kept = None
    if change.kind == "UPDATED":
        kept = free_name(change.target)
        change.target.rename(kept)
    shutil.copyfile(change.source, change.target)
    return kept


def free_name(target: Path) -> Path:
    """NAME.json.old, or NAME.json.old.1, .old.2 ... when taken."""
    kept = target.with_name(target.name + ".old")
    number = 1
    while kept.exists():
        kept = target.with_name(f"{target.name}.old.{number}")
        number += 1
    return kept


def change_line(change: Change, kept: Path | None, base: Path) -> str:
    where = shown(change.target, base)
    if change.kind == "ADDED":
        return f"[ADDED] {where}"
    if kept is None:
        return f"[UPDATED] {where} (differs from HA's)"
    return f"[UPDATED] {where} (the old copy is kept as {shown(kept, base)})"


def shown(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- the command


def main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    paths = model_paths(args)
    if paths is None:
        return 2
    folders = library_folders(paths)
    if not folders:
        print("error: no library folder found (one `ha new` made)", file=sys.stderr)
        return 1
    return report(folders, args.check)


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ha update-library",
        description="Copy HA's standard library into the design's library "
        "folder: missing files added, different ones replaced (the old copy "
        "kept as NAME.json.old). Settings from ha.toml ([model] paths).",
    )
    ap.add_argument("--path", action="append", dest="paths", metavar="DIR")
    ap.add_argument("--config", help="settings file (default: ha.toml here or above)")
    ap.add_argument(
        "--check",
        action="store_true",
        help="change nothing: list the differences, exit 1 if there are any",
    )
    return ap


def model_paths(args) -> list[Path] | None:
    from hdl_architect.core import config
    from hdl_architect.core.model import ModelError

    try:
        cfg, _ = config.load(args.config)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return None
    paths = args.paths or cfg.get("model", {}).get("paths")
    if not paths:
        print("error: need --path (or [model] paths in ha.toml)", file=sys.stderr)
        return None
    return [Path(path) for path in paths]


def report(folders: list[Path], check: bool) -> int:
    base = Path.cwd().resolve()
    changed = 0
    for folder in folders:
        for change in changes_for(folder):
            kept = None if check else apply(change)
            print(change_line(change, kept, base))
            changed += 1
    print(summary(folders, changed, check, base))
    return 1 if check and changed else 0


def summary(folders: list[Path], changed: int, check: bool, base: Path) -> str:
    where = ", ".join(shown(folder, base) for folder in folders)
    if not changed:
        return f"{where}: up to date with HA's library"
    if check:
        return f"{where}: {changed} file(s) differ (ha update-library copies them)"
    return f"{where}: {changed} file(s) copied from HA's library; reload HA 2"

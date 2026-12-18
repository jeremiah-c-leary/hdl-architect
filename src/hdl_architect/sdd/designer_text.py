"""A unit's own design text, written by its designer, in the SDD's 5.x after
the generated parts (the user, 2026-12-17; the drone trial's
doc/sdd/section_5-structure.md, slice 5): how the part works is the
designer's to tell the reader.

    <the unit's folder>/doc/sdd/<entity>.md

The unit's folder is the one its core is in (a company IP's: its own
folder). `ha scaffold` writes the file once with a new block's folder
(templates/*/doc/sdd/); `ha scaffold-sdd` writes it for a block made before
that has none (never an IP's, never over a file). Its starting text is
STARTER: two headings, Block diagram and Description, with the scaffold's
filler (Lorem ipsum ...) under each.

Its headings move down to fit under the 5.x ("# Block diagram" becomes
"### Block diagram"); its pictures are linked from the output folder. A
warning when the unit has no folder yet, no file, a picture not found, or
the filler is still there.
"""

from __future__ import annotations

import re
from pathlib import Path

from hdl_architect.core.model import _JsonModel
from hdl_architect.generators.vhdl import entity_name
from hdl_architect.sdd.markdown import relinked_pictures
from hdl_architect.sdd.starting_text import FILLER_AFTER, FILLER_BEFORE, FILLER_STARTS
from hdl_architect.sdd.units import (
    Places,
    block_folder,
    in_ip_paths,
    workspace_cores,
)

SECTION = "5"
STARTER = (
    "<!--\n"
    "{name}'s design text: the SDD's 5.x shows it after the generated parts\n"
    "(description, Symbol, Interfaces), its headings moved under the 5.x.\n"
    "It is yours: HA never changes it. Replace the filler text.\n"
    "-->\n"
    "\n"
    "# Block diagram\n"
    "\n" + "\n".join(FILLER_BEFORE) + "\n"
    "\n"
    "# Description\n"
    "\n" + "\n".join(FILLER_AFTER[0]) + "\n"
)
LEVELS_DOWN = 2  # "#" under "## 5.x" is "###"
HEADING = re.compile(r"^(#{1,6})(?=\s)")
FENCE = re.compile(r"^\s*(```|~~~)")
NOT_YET = "\\[no design text yet\\]"
NO_FOLDER = (
    "5: {unit} has no folder yet, so no design text (ha scaffold makes the "
    "folder, and the file in it)"
)
NO_FILE = "5: {unit} has no design text yet: {path}"
NO_FILE_FIX = " (ha scaffold-sdd starts one)"
FILLER_LEFT = (
    "5: {unit}'s design text still has the scaffold's filler text "
    "(Lorem ipsum ...): {path}"
)
NO_PICTURE = "5: {unit}: no picture {link} (yet), in {path}"


class DesignerTexts:
    """Where each unit's design text is, and what the 5.x shows of it."""

    def __init__(self, model: _JsonModel, places: Places):
        self.model = model
        self.places = places
        self.cores = workspace_cores(places.workspace)
        self.problems: list[str] = []

    def is_ip(self, unit: dict) -> bool:
        return in_ip_paths(self.model_file(unit), self.places.ip_paths)

    def model_file(self, unit: dict) -> Path:
        return Path(self.model.entry_of(unit).file).resolve()

    def folder_of(self, unit: dict) -> Path | None:
        """The unit's folder: its core's (an IP's own); None before scaffold."""
        if self.is_ip(unit):
            return block_folder(self.model_file(unit))
        core = self.cores.get(entity_name(unit["name"]))
        if core is None or core.file is None:
            return None
        return core.file.parent

    def path_of(self, unit: dict) -> Path | None:
        folder = self.folder_of(unit)
        if folder is None:
            return None
        return folder / "doc" / "sdd" / f"{entity_name(unit['name'])}.md"

    def blocks(self, unit: dict, out: Path) -> list[str]:
        """The design text, under the 5.x; a note where there is none."""
        name = unit["name"]
        path = self.path_of(unit)
        if path is None:
            self.problems.append(NO_FOLDER.format(unit=name))
            return [NOT_YET]
        if not path.is_file():
            fix = "" if self.is_ip(unit) else NO_FILE_FIX
            self.problems.append(NO_FILE.format(unit=name, path=path) + fix)
            return [NOT_YET]
        return [self.included(name, path, out)]

    def included(self, name: str, path: Path, out: Path) -> str:
        text = path.read_text(encoding="utf-8").strip()
        if any(filler in text for filler in FILLER_STARTS):
            self.problems.append(FILLER_LEFT.format(unit=name, path=path))
        text, missing = relinked_pictures(text, path.parent, out)
        self.problems += [
            NO_PICTURE.format(unit=name, link=link, path=path) for link in missing
        ]
        return headings_down(text)


def headings_down(text: str) -> str:
    """Every heading LEVELS_DOWN levels deeper (none deeper than ######);
    lines inside a fenced code block are left as they are."""
    lines, fenced = [], False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        lines.append(line if fenced else deeper(line))
    return "\n".join(lines)


def deeper(line: str) -> str:
    match = HEADING.match(line)
    if match is None:
        return line
    level = min(len(match.group(1)) + LEVELS_DOWN, 6)
    return "#" * level + line[match.end() :]


def starter_text(name: str) -> str:
    return STARTER.format(name=name)


def missing_files(texts: DesignerTexts, units: list[dict]) -> dict[Path, str]:
    """`ha scaffold-sdd`: the starting file of each unit made before there
    was one; none for an IP (its folder is not the design's) or a unit with
    no folder yet."""
    found = {}
    for unit in units:
        path = None if texts.is_ip(unit) else texts.path_of(unit)
        if path is not None and not path.exists():
            found[path] = starter_text(unit["name"])
    return found

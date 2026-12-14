"""The hand-written parts of a section: its file in doc/sdd/ (did.SECTION_FILES).

Each part starts with a heading that carries the DID paragraph number
(`## 1.2 System overview`); the number says where the text goes, and the
generator writes the DID's own heading. HTML comments (the scaffold's
guidance) are dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from hdl_architect.sdd.did import SECTION_FILES
from hdl_architect.sdd.starting_text import FILLER_STARTS, TO_BE_DECIDED

HEADING = re.compile(r"^#+\s+(\d+(?:\.\d+)*)\b.*$")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FILLERS = (*FILLER_STARTS, TO_BE_DECIDED)  # what the scaffold leaves the writer


@dataclass
class HandText:
    """The text under each paragraph number, and what looks wrong."""

    parts: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def text(self, number: str) -> str:
        return self.parts.get(number, "")


def section_file(folder: Path, section: str) -> Path:
    return folder / SECTION_FILES[section]


def read_hand_text(folder: Path, section: str, known: set[str]) -> HandText:
    """The parts of the section's file; an absent file has none."""
    path = section_file(folder, section)
    if not path.is_file():
        return HandText(problems=[f"{path.name}: no such file"])
    text = COMMENT.sub("", path.read_text(encoding="utf-8"))
    hand = split_by_heading(text, path.name)
    hand.problems += unknown_numbers(hand, known, path.name)
    hand.problems += filler_left(hand, path.name)
    return hand


def split_by_heading(text: str, name: str) -> HandText:
    hand = HandText()
    number, lines = None, []
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            keep(hand, number, lines, name)
            number, lines = match.group(1), []
        else:
            lines.append(line)
    keep(hand, number, lines, name)
    return hand


def keep(hand: HandText, number: str | None, lines: list[str], name: str) -> None:
    body = "\n".join(lines).strip()
    if number is None:
        if body:
            hand.problems.append(f"{name}: text before the first heading is left out")
        return
    if number in hand.parts:
        hand.problems.append(f"{name}: {number} appears twice; the second is used")
    hand.parts[number] = body


def unknown_numbers(hand: HandText, known: set[str], name: str) -> list[str]:
    return [
        f"{name}: {number} is not a paragraph of this section; its text is left out"
        for number in hand.parts
        if number not in known
    ]


def filler_left(hand: HandText, name: str) -> list[str]:
    return [
        f"{name}: {number} still has the scaffold's filler text (Lorem ipsum ... "
        "or TBD)"
        for number, body in hand.parts.items()
        if any(filler in body for filler in FILLERS)
    ]

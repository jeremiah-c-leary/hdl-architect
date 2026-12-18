"""The hand-written parts of a section: its file in doc/sdd/
(did.section_file_name).

Each part starts with a heading that carries the DID paragraph number
(`## 1.2 System overview`); the number says where the text goes, and the
generator writes the DID's own heading. HTML comments (the scaffold's
guidance) are dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from hdl_architect.sdd.did import NUMBERED_BY_HA, section_file_name
from hdl_architect.sdd.starting_text import FILLER_STARTS, TO_BE_DECIDED

HEADING = re.compile(r"^#+\s+(\d+(?:\.\d+)*)\b.*$")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
SUBHEADING = re.compile(r"^##[ \t]+(.*?)[ \t]*$", re.M)  # a writer-titled paragraph
FILLERS = (*FILLER_STARTS, TO_BE_DECIDED)  # what the scaffold leaves the writer


@dataclass
class HandText:
    """The text under each paragraph number, and what looks wrong."""

    parts: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def text(self, number: str) -> str:
        return self.parts.get(number, "")


def section_file(folder: Path, section: str) -> Path:
    return folder / section_file_name(section)


def read_hand_text(folder: Path, section: str, known: set[str]) -> HandText:
    """The parts of the section's file; an absent file has none."""
    path = section_file(folder, section)
    if not path.is_file():
        return HandText(problems=[f"{path.name}: no such file"])
    text = COMMENT.sub("", path.read_text(encoding="utf-8"))
    hand = split_by_heading(text, path.name)
    if section in NUMBERED_BY_HA:
        hand.problems += numbered_by_hand(hand, section, path.name)
        hand.problems += filler_left_in_subparagraphs(hand, section, path.name)
        return hand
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


def numbered_by_hand(hand: HandText, section: str, name: str) -> list[str]:
    return [
        f"{name}: {number} is left out: HA numbers this section's paragraphs, "
        'so give it a "## Title" heading without the number'
        for number in hand.parts
        if number != section
    ]


def filler_left_in_subparagraphs(hand: HandText, section: str, name: str) -> list:
    """One warning per writer-titled paragraph still holding filler."""
    return [
        f"{name}: {where} still has the scaffold's filler text (Lorem ipsum ... "
        "or TBD)"
        for where, body in subparagraphs(section, hand.text(section))
        if any(filler in without_acronym_rows(body) for filler in FILLERS)
    ]


def without_acronym_rows(text: str) -> str:
    """`text` without its acronym tables: "TBD" there is an acronym, not
    something left to decide."""
    kept, in_table = [], False
    for line in text.split("\n"):
        in_table = bool(ACRONYM_HEADING.match(line)) or (
            in_table and line.lstrip().startswith("|")
        )
        if not in_table:
            kept.append(line)
    return "\n".join(kept)


def subparagraphs(section: str, text: str) -> list[tuple[str, str]]:
    """The text before the first "##" heading, then each "##" paragraph, as
    (its number and title, its text): ("3", ...), ("3.1 Vendor IP", ...)."""
    pieces = SUBHEADING.split(text)
    found = [(section, pieces[0])]
    for index in range(1, len(pieces), 2):
        number = f"{section}.{index // 2 + 1}"
        found.append((f"{number} {pieces[index]}", pieces[index + 1]))
    return found


ACRONYM_HEADING = re.compile(r"^\|\s*Acronym\s*\|", re.I)


def with_acronyms_sorted(text: str) -> str:
    """`text` with each acronym table's rows in alphabetical order (the DID's
    7 asks for an alphabetical listing); the writer adds rows anywhere."""
    lines = text.split("\n")
    for start, line in enumerate(lines):
        if ACRONYM_HEADING.match(line):
            sort_table_rows(lines, start + 2)
    return "\n".join(lines)


def sort_table_rows(lines: list[str], first: int) -> None:
    """Sort the table rows from `first` to the first line that is not a row."""
    end = first
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    lines[first:end] = sorted(lines[first:end], key=first_cell)


def first_cell(row: str) -> str:
    return row.strip().strip("|").split("|")[0].strip().casefold()


def numbered(section: str, text: str) -> str:
    """`text` with HA's number in each "##" heading: "## 3.1 Vendor IP"."""
    count = 0

    def with_number(match: re.Match) -> str:
        nonlocal count
        count += 1
        return f"## {section}.{count} {match.group(1)}"

    return SUBHEADING.sub(with_number, text)

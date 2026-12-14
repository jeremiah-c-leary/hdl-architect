"""Section 1's starting text: what `ha scaffold-sdd` writes into
doc/sdd/sdd_section_1.md, from the model where it can. Written once; from
then on the text is the writer's, and HA does not update it.

The text is written one sentence per line (the writer's style, 2026-12-13):
a change to one sentence is a change to one line.
"""

from __future__ import annotations

import re

from hdl_architect.sdd.did import DID
from hdl_architect.sdd.facts import CONTEXT_FROM_FOLDER, DesignFacts

# Filler paragraphs, each a list of sentences; their first words tell the
# generator a paragraph still holds the scaffold's filler.
FILLER_BEFORE = [
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod "
    "tempor incididunt ut labore et dolore magna aliqua.",
    "Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi "
    "ut aliquip ex ea commodo consequat.",
]
FILLER_AFTER = [
    [
        "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum "
        "dolore eu fugiat nulla pariatur.",
        "Excepteur sint occaecat cupidatat non proident, sunt in culpa qui "
        "officia deserunt mollit anim id est laborum.",
    ],
    [
        "Sed ut perspiciatis unde omnis iste natus error sit voluptatem "
        "accusantium doloremque laudantium.",
        "Nemo enim ipsam voluptatem quia voluptas sit aspernatur aut odit aut "
        "fugit.",
    ],
]
FILLER_STARTS = ("Lorem ipsum", "Duis aute irure", "Sed ut perspiciatis")
TO_BE_DECIDED = "TBD"
# The DID itself (its page 1: number, title, approval date 19991215).
DID_DOCUMENT = (
    DID,
    "Data Item Description: Software Design Description (SDD)",
    "A",
    "1999-12-15",
)
INDUSTRY_FILLER = ("Lorem-001", "Lorem ipsum dolor sit amet", "A", "TBD", "Lorem ipsum")
DOCUMENT_COLUMNS = ("Number", "Title", "Revision", "Date")
SOURCED_COLUMNS = (*DOCUMENT_COLUMNS, "Source")
DOCUMENT_KIND = {
    "device": "data sheet",
    "VendorIp": "product guide",
    "HwPart": "data sheet",
}
CONTENTS = [
    "Section 1 identifies the system and the CSCI.",
    "Section 2 lists the documents referenced.",
    "Section 3 gives the CSCI-wide design decisions.",
    "Section 4 gives the CSCI architectural design: its components, its "
    "concept of execution and its interfaces.",
    "Section 5 gives the detailed design of each software unit.",
    "Section 6 traces the software units to the requirements they meet.",
    "Section 7 holds notes, acronyms and terms.",
]
SENTENCE_END = re.compile(r"(?<=[.;:])\s+(?=[A-Z])")


def starting_text(section: str, facts: DesignFacts) -> dict[str, str]:
    """The starting text of each paragraph of `section`, by number."""
    return {"1": section_1_text, "2": section_2_text}[section](facts)


def section_1_text(facts: DesignFacts) -> dict[str, str]:
    """The starting text of each paragraph of section 1, by number."""
    return {
        "1.1": lines(FILLER_BEFORE),
        "1.2": system_overview(facts),
        "1.3": document_overview(facts),
    }


def system_overview(facts: DesignFacts) -> str:
    """Filler, the context diagram, then more filler to write around it."""
    parts = [lines(FILLER_BEFORE)]
    if facts.context_sheet:
        parts.append(context_figure(facts))
    else:
        parts.append(
            "<!--\nNo system sheet yet (a SystemPart with the FPGA on it).\n"
            "Once there is one, ha gen sdd draws it as "
            "gen/doc/sdd/sdd_context.svg; show it with\n"
            f"![Figure 1. ...]({CONTEXT_FROM_FOLDER})\n-->"
        )
    parts += [lines(paragraph) for paragraph in FILLER_AFTER]
    return "\n\n".join(parts)


def context_figure(facts: DesignFacts) -> str:
    caption = f"Figure 1. The {facts.top} and the parts it connects to."
    return f"![{caption}]({CONTEXT_FROM_FOLDER})"


def document_overview(facts: DesignFacts) -> str:
    purpose = (
        "This Software Design Description (SDD) describes the design of the "
        f"{facts.top}."
    )
    contents = "\n".join(f"* {item}" for item in CONTENTS)
    security = (
        "The document's security marking and distribution statement are on its "
        "title page."
    )
    return "\n\n".join([purpose, contents, security])


def section_2_text(facts: DesignFacts) -> dict[str, str]:
    """The three tables: the DID itself, industry filler, the vendor parts."""
    return {
        "2.1": table(DOCUMENT_COLUMNS, [DID_DOCUMENT]),
        "2.2": table(SOURCED_COLUMNS, [INDUSTRY_FILLER]),
        "2.3": table(SOURCED_COLUMNS, vendor_rows(facts)),
    }


def vendor_rows(facts: DesignFacts) -> list[tuple[str, ...]]:
    """One row per vendor document: the device's, then each vendor part's."""
    named = [(part.name, part.kind) for part in facts.vendor_parts]
    if facts.device:
        named.insert(0, (facts.device, "device"))
    if not named:
        named = [(TO_BE_DECIDED, "device")]
    return [vendor_row(name, kind) for name, kind in named]


def vendor_row(name: str, kind: str) -> tuple[str, ...]:
    title = f"{name} {DOCUMENT_KIND[kind]}"
    return (TO_BE_DECIDED, title, TO_BE_DECIDED, TO_BE_DECIDED, TO_BE_DECIDED)


def table(columns: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    """A Markdown pipe table."""
    table_lines = [row_line(columns), row_line(tuple("---" for _ in columns))]
    table_lines += [row_line(row) for row in rows]
    return "\n".join(table_lines)


def row_line(cells: tuple[str, ...]) -> str:
    return "| " + " | ".join(cells) + " |"


def lines(sentences: list[str]) -> str:
    """A paragraph, one sentence per line."""
    return "\n".join(sentences)


def sentence_lines(text: str) -> str:
    """`text` with each sentence starting a line of its own."""
    return SENTENCE_END.sub("\n", text)

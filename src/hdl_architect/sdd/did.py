"""DI-IPSC-81435A, the data item description (DID) of the Software Design
Description: the paragraphs HA writes so far, each with what the DID asks
for, in the DID's own words."""

from __future__ import annotations

from dataclasses import dataclass

DID = "DI-IPSC-81435A"
TAILORED_OUT = "This paragraph has been tailored out."


@dataclass(frozen=True)
class Paragraph:
    number: str
    title: str
    asks: str
    written_by_hand: bool
    note: str = ""  # a word to the writer, in the scaffolded file


SECTION_1 = (
    Paragraph(
        "1",
        "Scope",
        "This section shall be divided into the following paragraphs.",
        written_by_hand=False,
    ),
    Paragraph(
        "1.1",
        "Identification",
        "This paragraph shall contain a full identification of the system and "
        "the software to which this document applies, including, as applicable, "
        "identification number(s), title(s), abbreviation(s), version number(s), "
        "and release number(s).",
        written_by_hand=True,
        note="Name the system and the CSCI here, with their numbers, "
        "abbreviations, version and release.",
    ),
    Paragraph(
        "1.2",
        "System overview",
        "This paragraph shall briefly state the purpose of the system and the "
        "software to which this document applies. It shall describe the general "
        "nature of the system and software; summarize the history of system "
        "development, operation, and maintenance; identify the project sponsor, "
        "acquirer, user, developer, and support agencies; identify current and "
        "planned operating sites; and list other relevant documents.",
        written_by_hand=True,
        note="Figure 1 is HA's drawing of the system sheet (ha gen sdd redraws "
        "it every run): move its line among your paragraphs, or change its "
        "caption.",
    ),
    Paragraph(
        "1.3",
        "Document overview",
        "This paragraph shall summarize the purpose and contents of this "
        "document and shall describe any security or privacy considerations "
        "associated with its use.",
        written_by_hand=True,
        note="HA wrote the purpose and contents to start you off; edit them "
        "as you like, and write the security or privacy considerations.",
    ),
)

SECTIONS = {"1": SECTION_1}

SECTION_TITLES = {
    "1": "Scope",
    "2": "Referenced documents",
    "3": "CSCI-wide design decisions",
    "4": "CSCI architectural design",
    "5": "CSCI detailed design",
    "6": "Requirements traceability",
    "7": "Notes",
}


def paragraph_numbers() -> set[str]:
    """Every paragraph number HA writes so far."""
    return {
        paragraph.number for paragraphs in SECTIONS.values() for paragraph in paragraphs
    }

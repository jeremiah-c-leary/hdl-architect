"""DI-IPSC-81435A, the data item description (DID) of the Software Design
Description: the paragraphs HA writes so far, each with what the DID asks
for, in the DID's own words, and the name of each section's hand-written file."""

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
    generated: bool = False  # HA writes it every run, after any hand text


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

# The DID gives section 2 no paragraphs; 4.e allows "multiple paragraphs and
# subparagraphs", and these three keep the government, industry and vendor
# lists apart (each a table).
SECTION_2 = (
    Paragraph(
        "2",
        "Referenced documents",
        "This section shall list the number, title, revision, and date of all "
        "documents referenced in this document. This section shall also "
        "identify the source for all documents not available through normal "
        "Government stocking activities.",
        written_by_hand=False,
    ),
    Paragraph(
        "2.1",
        "Government documents",
        "",
        written_by_hand=True,
        note="Specifications, standards, handbooks and other Government "
        "documents. One row per document this SDD references.",
    ),
    Paragraph(
        "2.2",
        "Industry documents",
        "",
        written_by_hand=True,
        note="Industry standards and specifications. Give the source of each: "
        "they are not available through Government stocking activities.",
    ),
    Paragraph(
        "2.3",
        "Vendor documents",
        "",
        written_by_hand=False,
        generated=True,
        note="HA writes this table on every run, from the model: the FPGA's "
        "device, then each vendor IP and board part the design uses. Give a "
        "part its part number and documents in its part def window's "
        "[Datasheet] tab. Text you write here comes before the table.",
    ),
)

# Section 3's paragraphs are the writer's: one per decision, numbered by HA
# (3.1, 3.2, ...) in the order the file gives them. The text under the
# section's own heading comes first.
SECTION_3 = (
    Paragraph(
        "3",
        "CSCI-wide design decisions",
        "This section shall be divided into paragraphs as needed to present "
        "CSCI-wide design decisions, that is, decisions about the CSCI's "
        "behavioral design (how it will behave, from a user's point of view, "
        "in meeting its requirements, ignoring internal implementation) and "
        "other decisions affecting the selection and design of the software "
        "units that make up the CSCI. If all such decisions are explicit in "
        "the CSCI requirements or are deferred to the design of the CSCI's "
        "software units, this section shall so state. Design decisions that "
        "respond to requirements designated critical, such as those for "
        "safety, security, or privacy, shall be placed in separate paragraphs. "
        "If a design decision depends upon system states or modes, this "
        "dependency shall be indicated. Design conventions needed to "
        "understand the design shall be presented or referenced.",
        written_by_hand=True,
        note="HA numbers the decisions 3.1, 3.2, ... in the order they appear "
        "here. Delete an example, or add a decision under its own "
        '"## Title" heading (no number), without renumbering anything.',
    ),
)

SECTIONS = {"1": SECTION_1, "2": SECTION_2, "3": SECTION_3}
# Sections whose "##" headings HA numbers itself.
NUMBERED_BY_HA = {"3"}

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


def section_file_name(section: str) -> str:
    """The hand-written file of a section, named after the DID's title:
    sdd-section_2-Referenced_documents.md."""
    title = SECTION_TITLES[section].replace(" ", "_")
    return f"sdd-section_{section}-{title}.md"

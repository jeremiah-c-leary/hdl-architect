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
    generated_table: bool = False  # HA's part is a table: a hand one is wrong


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
        written_by_hand=False,
        generated=True,
        note="Industry standards and specifications. Give the source of each: "
        "they are not available through Government stocking activities. HA "
        "adds a table after your text, on every run: the standards the FPGA's "
        "interfaces follow (each port's interface standard, as in 4.3). List "
        "here the other industry documents this SDD references.",
    ),
    Paragraph(
        "2.3",
        "Vendor documents",
        "",
        written_by_hand=False,
        generated=True,
        generated_table=True,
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

# Section 4's introduction (the text under "4", before 4.1) needs no text
# (the user, 2026-12-15: no "[not written yet]" there); any the writer
# writes is shown. 4.1 is what HA draws from
# the model (the user, 2026-12-15: everything generated moves from the
# introduction to 4.1, in the order built; "We are free to adjust the DID
# content as we see fit"). Its asks a (units), b ("consists of") and c
# (purpose) are the deployment and block diagrams; c's allocated
# requirements belong in section 6 (Requirements traceability); d, e
# (resource estimates) and f are done too. 4.2 is the FPGA's scenarios
# (the user, 2026-12-15; sdd/scenarios.py). 4.3 is the FPGA's external
# interfaces, one per FPGA port (sdd/interfaces.py).
SECTION_4 = (
    Paragraph(
        "4",
        "CSCI architectural design",
        "This section shall be divided into the following paragraphs to "
        "describe the CSCI architectural design. If part or all of the design "
        "depends upon system states or modes, this dependency shall be "
        "indicated. If design information falls into more than one paragraph, "
        "it may be presented once and referenced from the other paragraphs. "
        "Design conventions needed to understand the design shall be "
        "presented or referenced.",
        written_by_hand=False,
        note="No text is needed here (the user, 2026-12-15): HA writes the "
        "CSCI's components, from the model, in 4.1. Any text you write here "
        "comes before 4.1.",
    ),
    Paragraph(
        "4.1",
        "CSCI components",
        "This paragraph shall: a. Identify the software units that make up "
        "the CSCI. Each software unit shall be assigned a project-unique "
        'identifier. b. Show the static (such as "consists of") '
        "relationship(s) of the software units. c. State the purpose of each "
        "software unit and identify the CSCI requirements and CSCI-wide "
        "design decisions allocated to it. d. Identify each software unit's "
        "development status/type (such as new development, existing design or "
        "software to be reused as is, existing design or software to be "
        "reengineered, software to be developed for reuse, software planned "
        "for Build N, etc.) For existing design or software, the description "
        "shall provide identifying information, such as name, version, "
        "documentation references, library, etc. e. Describe the CSCI's (and "
        "as applicable, each software unit's) planned utilization of computer "
        "hardware resources (such as processor capacity, memory capacity, "
        "input/output device capacity, auxiliary storage capacity, and "
        "communications/network equipment capacity). [...] f. Identify the "
        "program library in which the software that implements each software "
        "unit is to be placed.",
        written_by_hand=False,
        generated=True,
        note="HA writes this paragraph on every run, from the model, after "
        "any text of yours: the deployment diagram (every part usage and "
        "where it is), then the block diagrams (how the parts are connected: "
        "the top level, then every subsystem inside it, each followed by the "
        "description of each part def on it), then the clock and reset "
        "trees and tables (each clock and reset, and its settings), then the "
        "clock groups (each with its justification) and the clock domain "
        "crossings (each from where its signal starts to the part usage that "
        "uses it, and how it is made safe). "
        "Give each part def its description in its part def window's [Part "
        "def] tab, and each clock group and crossing its justification in the "
        "CDC window.",
    ),
    Paragraph(
        "4.2",
        "Concept of execution",
        "This paragraph shall describe the concept of execution among the "
        "software units. It shall include diagrams and descriptions showing "
        "the dynamic relationship of the software units, that is, how they "
        "will interact during CSCI operation, including, as applicable, flow "
        "of execution control, data flow, dynamically controlled sequencing, "
        "state transition diagrams, priorities among units, handling of "
        "interrupts, timing/sequencing relationships, exception handling, "
        "concurrent execution, dynamic allocation/deallocation, dynamic "
        "creation/deletion of objects, processes, tasks, and other aspects of "
        "dynamic behavior.",
        written_by_hand=False,
        generated=True,
        note="HA writes this paragraph on every run, from the model, after "
        "any text of yours: the FPGA's scenarios, in the groups they are "
        "filed in, as numbered headings (each group, then each scenario with "
        "its description and its sequence diagram, as HA 2 draws it with every "
        "frame open; each ◌ is drawn and warned about). Give a scenario its "
        "description in its Properties… "
        "(Description); file and order the groups in HA 2's action list. "
        "Only the FPGA's scenarios; state machines belong in the detailed "
        "design (the user, 2026-12-15).",
    ),
    Paragraph(
        "4.3",
        "Interface design",
        "This paragraph shall be divided into the following subparagraphs to "
        "describe the interface characteristics of the software units. It "
        "shall include both interfaces among the software units and their "
        "interfaces with external entities such as systems, configuration "
        "items, and users. If part or all of this information is contained in "
        "Interface Design Descriptions (IDDs), in section 5 of the SDD, or "
        "elsewhere, these sources may be referenced.",
        written_by_hand=False,
        generated=True,
        note="HA writes this paragraph on every run, from the model, after "
        "any text of yours: the FPGA's external interfaces, one per FPGA port "
        "(4.3.1: the system sheet and a table by HW device; then each "
        "interface: its type, direction, clock, settings and description). "
        "The interfaces between the FPGA's own parts belong in section 5 (the "
        "user, 2026-12-15). Wire each FPGA port to its hardware on the system "
        "sheet; describe a port in the FPGA's Port usages.",
    ),
)

# Section 5 (the user, 2026-12-17; sdd/detailed_design.py): one 5.x per
# software unit, a leaf part def, a flat list. HA writes the 5.x headings
# itself, so 5 is one generated paragraph.
SECTION_5 = (
    Paragraph(
        "5",
        "CSCI detailed design",
        "This section shall be divided into the following paragraphs to "
        "describe each software unit of the CSCI. If part or all of the design "
        "depends upon system states or modes, this dependency shall be "
        "indicated. If design information falls into more than one paragraph, "
        "it may be presented once and referenced from the other paragraphs. "
        "Design conventions needed to understand the design shall be "
        "presented or referenced. Interface characteristics of software units "
        "may be described here, in Section 4, or in Interface Design "
        "Descriptions (IDDs). Software units that are databases, or that are "
        "used to access or manipulate databases, may be described here or in "
        "Database Design Descriptions (DBDDs).",
        written_by_hand=False,
        generated=True,
        note="HA writes this section on every run, from the model, after any "
        "text of yours: one 5.x per software unit (each leaf part def, IPs "
        "included, by name), with its description. Give each part def its "
        "description in its part def window's [Part def] tab. A unit's own "
        "design text (its block "
        "diagram, how it works) belongs in a Markdown file next to its code.",
    ),
)

# Section 6 (the user, 2026-12-17; sdd/traceability.py): the DID's two
# lists, each a table HA writes every run.
SECTION_6 = (
    Paragraph(
        "6",
        "Requirements traceability",
        "This section shall contain: a. Traceability from each software unit "
        "identified in this SDD to the CSCI requirements allocated to it. "
        "(Alternatively, this traceability may be provided in 4.1.) "
        "b. Traceability from each CSCI requirement to the software units to "
        "which it is allocated.",
        written_by_hand=False,
        generated=True,
        generated_table=True,
        note="HA writes this section on every run, from the model, after any "
        "text of yours: a table of each part usage's requirements, and one of "
        "each requirement's part usages. Allocate the requirements in HA 2's "
        "Requirements mode.",
    ),
)

SECTION_7 = (
    Paragraph(
        "7",
        "Notes",
        "This section shall contain any general information that aids in "
        "understanding this document (e.g., background information, glossary, "
        "rationale). This section shall include an alphabetical listing of all "
        "acronyms, abbreviations, and their meanings as used in this document "
        "and a list of any terms and definitions needed to understand this "
        "document.",
        written_by_hand=True,
        note='HA numbers the "##" headings 7.1, 7.2, ... and sorts the '
        'acronym table (the one whose first column is "Acronym"), so add '
        "rows in any order. Written by hand for now (section_7-structure.md, "
        "Decided 1).",
    ),
)

SECTIONS = {
    "1": SECTION_1,
    "2": SECTION_2,
    "3": SECTION_3,
    "4": SECTION_4,
    "5": SECTION_5,
    "6": SECTION_6,
    "7": SECTION_7,
}
# Sections whose "##" headings HA numbers itself.
NUMBERED_BY_HA = {"3", "7"}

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

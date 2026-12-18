"""The SDD as one Markdown file (Pandoc's Markdown): the front matter from
sdd_config.yaml, then each section from its hand-written doc/sdd/ file under
the DID's numbered headings. A picture the hand text links to (relative to
its file) is linked from the output folder instead, so the same line works in
both."""

from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

from hdl_architect.sdd.did import NUMBERED_BY_HA, SECTIONS, TAILORED_OUT, Paragraph
from hdl_architect.sdd.hand_text import HandText, numbered, section_file
from hdl_architect.sdd.hand_text import with_acronyms_sorted
from hdl_architect.sdd.settings import FIELDS, SddSettings

TABLE_LINE = re.compile(r"^\s*\|", re.M)
PICTURE = re.compile(r"(!\[[^\]]*\]\()([^)\s]+)(\))")
MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|~^$])")
PAGE_BREAK = '```{=openxml}\n<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n```'
CONTENTS_FIELD = (
    "```{=openxml}\n"
    '<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
    '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u '
    "</w:instrText></w:r>"
    '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
    "<w:r><w:t>Word fills in the table of contents when it opens the "
    "document (or press F9 on this line).</w:t></w:r>"
    '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>\n'
    "```"
)
TITLE_BLOCK = ("title", "subtitle")  # Pandoc's own title block shows these
TITLE_PAGE_ORDER = (
    ("document_number", "Document number"),
    ("volume", "Volume"),
    ("revision", "Revision"),
    ("date", "Date"),
    ("contract_number", "Contract number"),
    ("cdrl_item", "CDRL item"),
    ("prepared_for", "Prepared for"),
    ("prepared_by", "Prepared by"),
)

NOTES = "7"  # the section whose acronym tables HA sorts


class SddMarkdown:
    """One SDD, from its settings and each section's hand text, written into
    the folder `out`."""

    def __init__(
        self,
        settings: SddSettings,
        hands: dict[str, HandText],
        out: Path,
        generated: dict[str, str] | None = None,
    ):
        self.settings = settings
        self.hands = hands
        self.out = out
        self.generated = generated or {}  # paragraph number: HA's text
        self.problems: list[str] = []

    def text(self) -> str:
        blocks = [self.metadata(), self.title_page(), PAGE_BREAK]
        blocks += [self.contents(), PAGE_BREAK, *self.sections()]
        return "\n\n".join(blocks) + "\n"

    # ------------------------------------------------------------ front matter

    def value(self, section: str, key: str) -> str:
        """The value, or a visible "not set" in its place."""
        given = self.settings.get(section, key)
        if given:
            return escaped(given)
        return f"\\[not set: {FIELDS[section][key][0]}\\]"

    def metadata(self) -> str:
        """Pandoc's title block, and the values as Word document properties."""
        fields = {"title": self.value("title_page", "title")}
        if self.settings.get("title_page", "subtitle"):
            fields["subtitle"] = self.value("title_page", "subtitle")
        for key, value in self.settings.values["title_page"].items():
            if value and key not in TITLE_BLOCK:
                fields["sdd-" + key.replace("_", "-")] = value
        dumped = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)
        return f"---\n{dumped}---"

    def title_page(self) -> str:
        lines = [
            f"{label}: {self.value('title_page', key)}"
            for key, label in TITLE_PAGE_ORDER
            if self.shown_on_title_page(key)
        ]
        address = self.settings.get("title_page", "prepared_by_address")
        if address:
            lines.append(address_lines(address))
        return "\n\n".join(
            [
                styled("Title Page", "\n\n".join(lines)),
                styled(
                    "Distribution Statement",
                    self.value("title_page", "distribution_statement"),
                ),
            ]
        )

    def shown_on_title_page(self, key: str) -> bool:
        required = FIELDS["title_page"][key][1]
        return required or bool(self.settings.get("title_page", key))

    def contents(self) -> str:
        return styled("TOC Heading", "Table of contents") + "\n\n" + CONTENTS_FIELD

    # ---------------------------------------------------------------- sections

    def sections(self) -> list[str]:
        return [
            self.paragraph(section, paragraph)
            for section, paragraphs in SECTIONS.items()
            for paragraph in paragraphs
        ]

    def paragraph(self, section: str, paragraph: Paragraph) -> str:
        level = "#" * (paragraph.number.count(".") + 1)
        heading = f"{level} {paragraph.number} {paragraph.title}"
        if paragraph.number in self.settings.tailored:
            return self.tailored(section, paragraph, heading)
        return "\n\n".join([heading, *self.hand_part(section, paragraph)])

    def tailored(self, section: str, paragraph: Paragraph, heading: str) -> str:
        if self.hands[section].text(paragraph.number):
            self.problems.append(
                f"{paragraph.number} is tailored out: its hand-written text is "
                "left out"
            )
        return f"{heading}\n\n{TAILORED_OUT}"

    def hand_part(self, section: str, paragraph: Paragraph) -> list[str]:
        text = self.hands[section].text(paragraph.number)
        if text and section in NUMBERED_BY_HA:
            text = numbered(section, text)
        if text and section == NOTES:
            text = with_acronyms_sorted(text)
        if paragraph.generated:
            return self.with_generated(section, paragraph, text)
        if text:
            return [self.with_pictures(paragraph.number, text)]
        if not paragraph.written_by_hand:
            return []
        name = section_file(self.settings.folder, section).name
        self.problems.append(f"{paragraph.number}: no text in {name} yet")
        return ["\\[not written yet\\]"]

    def with_generated(self, section: str, paragraph: Paragraph, text: str) -> list:
        """The writer's text, then HA's. The writer's is a warning when it is
        missing from a paragraph that needs it (section 4's introduction), or
        holds a table where HA writes the table (2.3)."""
        name = section_file(self.settings.folder, section).name
        if paragraph.generated_table and TABLE_LINE.search(text):
            self.problems.append(
                f"{name}: {paragraph.number} has a table of its own: HA writes "
                "this paragraph's table, so delete yours"
            )
        if text:
            parts = [self.with_pictures(paragraph.number, text)]
        elif paragraph.written_by_hand:
            self.problems.append(f"{paragraph.number}: no text in {name} yet")
            parts = ["\\[not written yet\\]"]
        else:
            parts = []
        return parts + [self.generated.get(paragraph.number, "")]

    def with_pictures(self, number: str, text: str) -> str:
        """Each picture linked from the output folder; a missing one named."""
        text, missing = relinked_pictures(text, self.settings.folder, self.out)
        self.problems += [f"{number}: no picture {link} (yet)" for link in missing]
        return text


def relinked_pictures(text: str, folder: Path, out: Path) -> tuple[str, list[str]]:
    """`text`, written in `folder`, with each picture linked from `out`; and
    the links of the pictures not found."""
    missing: list[str] = []

    def relinked(match: re.Match) -> str:
        link = match.group(2)
        if "://" in link or Path(link).is_absolute():
            return match.group(0)
        picture = (folder / link).resolve()
        if not picture.is_file():
            missing.append(link)
        moved = Path(os.path.relpath(picture, out.resolve())).as_posix()
        return match.group(1) + moved + match.group(3)

    return PICTURE.sub(relinked, text), missing


def escaped(text: str) -> str:
    """`text` as literal Markdown: no character means anything."""
    return MARKDOWN_SPECIAL.sub(r"\\\1", text)


def described(text: str) -> str:
    """A description from the model as its writer typed it: each blank line
    starts a new paragraph, and each other line break stays a line break
    (Markdown would join the lines into one, as in a Given/When/Then)."""
    paragraphs = re.split(r"\n\s*\n", text.strip())
    return "\n\n".join(kept_lines(paragraph) for paragraph in paragraphs)


def kept_lines(paragraph: str) -> str:
    """One paragraph's lines, one Markdown hard line break per line."""
    lines = [escaped(line.strip()) for line in paragraph.splitlines()]
    return "\\\n".join(line for line in lines if line)


def address_lines(address: str) -> str:
    """A multi-line address, one Markdown hard line break per line."""
    return "\\\n".join(escaped(line.strip()) for line in address.splitlines())


def styled(style: str, body: str) -> str:
    """A Pandoc div whose paragraphs take the Word style `style`."""
    return f'::: {{custom-style="{style}"}}\n{body}\n:::'

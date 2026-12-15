"""The SDD as a Word file: Pandoc turns the Markdown into .docx, styled by a
reference document (a Word template).

With no template of the user's, HA makes one from Pandoc's own: its styles,
plus a header with the security marking and a footer with the document
number, revision, volume, date and page number (DID 4.c). Word fills in the
table of contents when it opens the file (updateFields).

The output is the same, byte for byte, for the same input: the zip entries
carry a fixed time and Pandoc takes its timestamps from SOURCE_DATE_EPOCH.
"""

from __future__ import annotations

import datetime
import io
import os
import re
import subprocess
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pypandoc

W_NAMESPACE = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PART_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
HEADER_ID, FOOTER_ID = "rIdSddHeader", "rIdSddFooter"


def convert(markdown: Path, docx: Path, reference: Path, date: str) -> None:
    """Run Pandoc: `markdown` to `docx`, styled by `reference`."""
    environment = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch_of(date)))
    command = [pypandoc.get_pandoc_path(), str(markdown), "--from", "markdown"]
    command += ["--reference-doc", str(reference), "--output", str(docx)]
    command += ["--resource-path", str(markdown.parent)]  # its pictures
    result = subprocess.run(command, env=environment, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"pandoc failed: {result.stderr.strip()}")
    rewrite_part(docx, "word/document.xml", with_centred_headings)


def rewrite_part(docx: Path, name: str, change) -> None:
    """Apply `change` to one part of the Word file; every part keeps its
    place and its date, so the file stays the same for the same model."""
    with zipfile.ZipFile(docx) as source:
        parts = [(item, source.read(item.filename)) for item in source.infolist()]
    with zipfile.ZipFile(docx, "w", zipfile.ZIP_DEFLATED) as target:
        for item, data in parts:
            target.writestr(item, change(data) if item.filename == name else data)


def with_centred_headings(data: bytes) -> bytes:
    """In each small table, the heading row's right-aligned cells centred
    (the user, 2026-12-15: the headings over the numbers). Pandoc aligns a
    whole column, so this is done in the Word file."""
    return TABLE.sub(centred_heading, data.decode("utf-8")).encode("utf-8")


def centred_heading(table: re.Match) -> str:
    text = table.group(0)
    if f'<w:tblStyle w:val="{SMALL_TABLE}"' not in text:
        return text
    heading = ROW.search(text)
    if heading is None:
        return text
    centred = RIGHT.sub('<w:jc w:val="center" />', heading.group(0))
    return text[: heading.start()] + centred + text[heading.end() :]


def epoch_of(date: str) -> int:
    """The document's date as seconds since 1970 (0 when not an ISO date)."""
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError:
        return 0
    moment = datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.UTC)
    return int(moment.timestamp())


def pandoc_reference() -> bytes:
    """Pandoc's own reference.docx."""
    command = [pypandoc.get_pandoc_path(), "--print-default-data-file"]
    result = subprocess.run(command + ["reference.docx"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError("pandoc could not print its reference.docx")
    return result.stdout


def write_reference(path: Path, header: str, footer: str) -> None:
    """HA's plain template: Pandoc's, plus a header, a footer and updateFields."""
    source = zipfile.ZipFile(io.BytesIO(pandoc_reference()))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = changed_part(item.filename, source.read(item.filename))
            add_part(target, item.filename, data)
        add_part(target, "word/header1.xml", header_part(header))
        add_part(target, "word/footer1.xml", footer_part(footer))


def add_part(target: zipfile.ZipFile, name: str, data: bytes) -> None:
    entry = zipfile.ZipInfo(name, date_time=FIXED_TIME)
    entry.compress_type = zipfile.ZIP_DEFLATED
    target.writestr(entry, data)


def changed_part(name: str, data: bytes) -> bytes:
    changes = {
        "word/document.xml": section_with_header_and_footer,
        "word/_rels/document.xml.rels": relationships_with_header_and_footer,
        "[Content_Types].xml": types_with_header_and_footer,
        "word/settings.xml": settings_that_update_fields,
        "word/styles.xml": styles_with_small_table,
    }
    change = changes.get(name)
    return change(data) if change else data


def section_with_header_and_footer(data: bytes) -> bytes:
    references = (
        f'<w:sectPr xmlns:r="{RELATIONSHIPS}">'
        f'<w:headerReference w:type="default" r:id="{HEADER_ID}"/>'
        f'<w:footerReference w:type="default" r:id="{FOOTER_ID}"/>'
    )
    return data.replace(b"<w:sectPr>", references.encode(), 1)


def relationships_with_header_and_footer(data: bytes) -> bytes:
    added = (
        f'<Relationship Type="{RELATIONSHIPS}/header" Id="{HEADER_ID}" '
        'Target="header1.xml" />'
        f'<Relationship Type="{RELATIONSHIPS}/footer" Id="{FOOTER_ID}" '
        'Target="footer1.xml" />'
    )
    return data.replace(b"</Relationships>", added.encode() + b"</Relationships>")


def types_with_header_and_footer(data: bytes) -> bytes:
    added = (
        '<Override PartName="/word/header1.xml" '
        f'ContentType="{PART_TYPE}.header+xml"/>'
        '<Override PartName="/word/footer1.xml" '
        f'ContentType="{PART_TYPE}.footer+xml"/>'
    )
    return data.replace(b"</Types>", added.encode() + b"</Types>")


def settings_that_update_fields(data: bytes) -> bytes:
    """Word updates the fields (the table of contents) when it opens the file."""
    return data.replace(
        b"</w:settings>", b'<w:updateFields w:val="true"/></w:settings>', 1
    )


# A table style for wide tables of numbers (the user, 2026-12-15: the
# resource estimates at 8 pt, so its columns need not wrap; a line between
# rows, so a row is easy to follow). A Markdown table
# takes it from its caption: `: Caption. {custom-style="SmallTable"}`.
SMALL_TABLE = "SmallTable"
TABLE = re.compile(r"<w:tbl>.*?</w:tbl>", re.S)
ROW = re.compile(r"<w:tr[ >].*?</w:tr>", re.S)
RIGHT = re.compile(r'<w:jc w:val="right"\s*/>')
ROW_LINE = '<w:{edge} w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
SMALL_TABLE_STYLE = (
    f'<w:style w:type="table" w:customStyle="1" w:styleId="{SMALL_TABLE}">'
    '<w:name w:val="Small table"/><w:basedOn w:val="Table"/>'
    '<w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr>'
    "<w:tblPr><w:tblBorders>"  # a thin line under each row (the user, 2026-12-15)
    + ROW_LINE.format(edge="bottom")
    + ROW_LINE.format(edge="insideH")
    + "</w:tblBorders></w:tblPr></w:style>"
)


def styles_with_small_table(data: bytes) -> bytes:
    return data.replace(b"</w:styles>", SMALL_TABLE_STYLE.encode() + b"</w:styles>", 1)


def header_part(text: str) -> bytes:
    paragraph = centred_paragraph(text_run(text))
    return xml_part("w:hdr", paragraph)


def footer_part(text: str) -> bytes:
    runs = text_run(text + "    Page ") + page_number_field()
    return xml_part("w:ftr", centred_paragraph(runs))


def xml_part(root: str, body: str) -> bytes:
    xml = f'<?xml version="1.0" encoding="UTF-8"?><{root} {W_NAMESPACE}>{body}</{root}>'
    return xml.encode()


def centred_paragraph(runs: str) -> str:
    return f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr>{runs}</w:p>'


def text_run(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def page_number_field() -> str:
    return (
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        '<w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        "<w:r><w:t>1</w:t></w:r>"
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
    )

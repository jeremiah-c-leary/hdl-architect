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
    rewrite_part(docx, "word/document.xml", with_table_fixes)


def rewrite_part(docx: Path, name: str, change) -> None:
    """Apply `change` to one part of the Word file; every part keeps its
    place and its date, so the file stays the same for the same model."""
    with zipfile.ZipFile(docx) as source:
        parts = [(item, source.read(item.filename)) for item in source.infolist()]
    with zipfile.ZipFile(docx, "w", zipfile.ZIP_DEFLATED) as target:
        for item, data in parts:
            target.writestr(item, change(data) if item.filename == name else data)


def with_table_fixes(data: bytes) -> bytes:
    """What Pandoc cannot say for a table: the small tables' headings
    centred, the grouped tables' lines between groups, and the trace
    tables' column widths."""
    text = TABLE.sub(centred_heading, data.decode("utf-8"))
    text = TABLE.sub(grouped_lines, text)
    text = TABLE.sub(full_width, text)
    return TABLE.sub(trace_widths, text).encode("utf-8")


def centred_heading(table: re.Match) -> str:
    """In each small table, the heading row's right-aligned cells centred
    (the user, 2026-12-15: the headings over the numbers). Pandoc aligns a
    whole column, so this is done in the Word file."""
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
    styles = SMALL_TABLE_STYLE + GROUPED_TABLE_STYLE + TRACE_TABLE_STYLE
    styles += MAP_TABLE_STYLE
    data = data.replace(b"</w:styles>", styles.encode() + b"</w:styles>", 1)
    return centred_figures(data)


# Figures and their captions centred (the user, 2026-12-17: the SDD's
# Symbols are narrow, and sat at the left). Pandoc's Figure and Image
# Caption styles have no alignment; Captioned Figure is based on Figure.
# Table captions (Caption) are left as they are.
CENTRED_STYLES = ("Figure", "ImageCaption")
CENTRE = '<w:pPr><w:jc w:val="center"/></w:pPr>'


def centred_figures(data: bytes) -> bytes:
    text = data.decode("utf-8")
    for style in CENTRED_STYLES:
        text = centred_style(text, style)
    return text.encode("utf-8")


def centred_style(text: str, style: str) -> str:
    """The style, with its paragraphs centred (it has no pPr of its own)."""
    pattern = re.compile(rf'(<w:style [^>]*w:styleId="{style}".*?)(</w:style>)', re.S)
    return pattern.sub(rf"\g<1>{CENTRE}\g<2>", text, count=1)


# A table whose rows come in groups, the group's name in the first cell of
# its first row only (4.3.1: each HW device's interfaces; the user,
# 2026-12-15: a line between devices, none inside one). A Markdown table
# takes it from its caption: `: Caption. {custom-style="GroupedTable"}`.
GROUPED_TABLE = "GroupedTable"
GROUPED_TABLE_STYLE = (
    f'<w:style w:type="table" w:customStyle="1" w:styleId="{GROUPED_TABLE}">'
    '<w:name w:val="Grouped table"/><w:basedOn w:val="Table"/></w:style>'
)
CELL = re.compile(r"<w:tc>.*?</w:tc>", re.S)
TEXT_RUN = re.compile(r"<w:t[ >]")
EMPTY_CELL_PROPERTIES = "<w:tcPr />"
LINE_ABOVE = (
    "<w:tcPr><w:tcBorders>" + ROW_LINE.format(edge="top") + "</w:tcBorders></w:tcPr>"
)


def grouped_lines(table: re.Match) -> str:
    """A line above each row that starts a group, but the first."""
    text = table.group(0)
    if not any(f'<w:tblStyle w:val="{style}"' in text for style in GROUPED_STYLES):
        return text
    rows = ROW.findall(text)
    for row in rows[2:]:  # the heading row, then the first group
        if starts_group(row):
            text = text.replace(row, row.replace(EMPTY_CELL_PROPERTIES, LINE_ABOVE), 1)
    return text


def starts_group(row: str) -> bool:
    """Its first cell has text."""
    first = CELL.search(row)
    return bool(first and TEXT_RUN.search(first.group(0)))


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


# Section 6's tables (the user, 2026-12-18, in Word): grouped like
# GroupedTable, at 10 pt, the Requirement column just wide enough for an
# ID, so the Part usage paths get the rest of the line and do not wrap.
# Pandoc gives every column the same width; this sets them in the Word file.
TRACE_TABLE = "TraceTable"
GROUPED_STYLES = (GROUPED_TABLE, TRACE_TABLE)
TRACE_TABLE_STYLE = (
    f'<w:style w:type="table" w:customStyle="1" w:styleId="{TRACE_TABLE}">'
    '<w:name w:val="Trace table"/><w:basedOn w:val="Table"/>'
    '<w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>'
)
NARROW_HEADING = ">Requirement<"
FULL_WIDTH_PCT = 5000  # a Word percentage is in fiftieths of a percent
NARROW_PCT = 800  # 16 %: the user's 1531 of 9469
TEXT_WIDTH_DXA = 9360  # 6.5 in, for the grid: Word sizes the table by percent
TABLE_WIDTH = re.compile(r"<w:tblW [^>]*/>")
GRID = re.compile(r"<w:tblGrid>.*?</w:tblGrid>", re.S)
CELL_WIDTH = re.compile(r"<w:tcW [^>]*/>")


def trace_widths(table: re.Match) -> str:
    """A trace table: fixed layout, its Requirement column narrow."""
    text = table.group(0)
    if f'<w:tblStyle w:val="{TRACE_TABLE}"' not in text:
        return text
    widths = column_widths(ROW.search(text).group(0))
    fixed = f'<w:tblW w:w="{FULL_WIDTH_PCT}" w:type="pct"/>'
    if "<w:tblLayout " not in text:
        fixed += '<w:tblLayout w:type="fixed"/>'
    text = TABLE_WIDTH.sub(fixed, text, count=1)
    text = GRID.sub(grid_text(widths), text, count=1)
    return ROW.sub(lambda row: row_with_widths(row.group(0), widths), text)


def column_widths(heading: str) -> list[int]:
    """Each column's share, in fiftieths of a percent."""
    cells = CELL.findall(heading)
    narrow = [NARROW_HEADING in cell for cell in cells]
    wide = (FULL_WIDTH_PCT - NARROW_PCT * sum(narrow)) // max(1, narrow.count(False))
    return [NARROW_PCT if is_narrow else wide for is_narrow in narrow]


def grid_text(widths: list[int]) -> str:
    columns = "".join(
        f'<w:gridCol w:w="{width * TEXT_WIDTH_DXA // FULL_WIDTH_PCT}"/>'
        for width in widths
    )
    return f"<w:tblGrid>{columns}</w:tblGrid>"


def row_with_widths(row: str, widths: list[int]) -> str:
    cells = CELL.findall(row)
    for cell, width in zip(cells, widths):
        sized = f'<w:tcW w:w="{width}" w:type="pct"/>'
        row = row.replace(cell, with_cell_width(cell, sized), 1)
    return row


def with_cell_width(cell: str, sized: str) -> str:
    if CELL_WIDTH.search(cell):
        return CELL_WIDTH.sub(sized, cell, count=1)
    if EMPTY_CELL_PROPERTIES in cell:
        return cell.replace(EMPTY_CELL_PROPERTIES, f"<w:tcPr>{sized}</w:tcPr>", 1)
    return cell.replace("<w:tcPr>", f"<w:tcPr>{sized}", 1)


# A table that spans the page with its heading row shaded (the user,
# 2026-12-18, memory_maps-structure.md: the memory maps of 4.1 and of each
# unit). The shading is the style's, for its first row (Pandoc marks the
# heading row with tblLook firstRow); the width is each table's own.
MAP_TABLE = "MapTable"
SHADE = "D9D9D9"
MAP_TABLE_STYLE = (
    f'<w:style w:type="table" w:customStyle="1" w:styleId="{MAP_TABLE}">'
    '<w:name w:val="Map table"/><w:basedOn w:val="Table"/>'
    "<w:tblPr><w:tblBorders>"
    + ROW_LINE.format(edge="bottom")
    + ROW_LINE.format(edge="insideH")
    + "</w:tblBorders></w:tblPr>"
    '<w:tblStylePr w:type="firstRow"><w:tcPr>'
    f'<w:shd w:val="clear" w:color="auto" w:fill="{SHADE}"/>'
    "</w:tcPr></w:tblStylePr></w:style>"
)
TABLE_WIDTH = re.compile(r"<w:tblW [^>]*/>")
PAGE_WIDE = f'<w:tblW w:w="{FULL_WIDTH_PCT}" w:type="pct"/>'


def full_width(table: re.Match) -> str:
    """A map table across the whole text width."""
    text = table.group(0)
    if f'<w:tblStyle w:val="{MAP_TABLE}"' not in text:
        return text
    return TABLE_WIDTH.sub(PAGE_WIDE, text, count=1)

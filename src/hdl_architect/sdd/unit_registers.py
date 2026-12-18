"""A unit's Memory map in its 5.x (the user, 2026-12-18,
memory_maps-structure.md Decided 2 to 4): its registers, as PeakRDL-Markdown
writes them from the unit's own .rdl, adjusted to fit the SDD. HA never
describes registers itself (CLAUDE.md: SystemRDL and PeakRDL own them).

    <the unit's folder>/regs/<entity>.rdl

Only a unit with that file has a Memory map; it goes after the unit's
Interfaces and before its designer's text (Block diagram, Description).

What HA changes in PeakRDL's Markdown, and nothing else:

- no heading for the map and no address bullets (4.1's memory map says
  where the block is): its summary table sits under "### Memory map",
  captioned "Memory map of <unit>";
- each register's heading is "#### Register:  <Name>" (its identifier when
  it has no name), its field table captioned "Fields of <Name>";
- each field's heading becomes a bold line (not in the table of contents);
- no Name column (the Identifier is what software uses);
- every table in the MapTable style (full width, heading row shaded).
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

from hdl_architect.generators.vhdl import entity_name
from hdl_architect.sdd.designer_text import DesignerTexts
from hdl_architect.sdd.markdown import escaped

HEADING = "### Memory map"
MAP_TABLE = "MapTable"
NO_NAME = "—"  # PeakRDL's cell for a register or field with no name
NOT_INSTALLED = (
    "5: {unit} has registers ({path}) but PeakRDL-Markdown is not installed "
    '(pip install -e ".[sdd]")'
)
NOT_READ = "5: {unit}'s registers could not be read: {error}"
NOT_SHOWN = "\\[registers not shown: see the warnings\\]"

GENERATED_COMMENT = re.compile(r"<!---?.*?-->\s*", re.S)
ADDRESS_BULLET = re.compile(r"(?m)^- (Absolute Address|Base Offset|Size): .*\n")
PARAGRAPH_TAGS = re.compile(r"<p>(.*?)</p>", re.S)
MAP_HEADING = re.compile(r"^#+ .* address map$")
REGISTER_HEADING = re.compile(r"^#+ (\w+) register$")
FIELD_HEADING = re.compile(r"^#+ (\w+) field$")
OTHER_HEADING = re.compile(r"^(#+) ")
TABLE_ROW = re.compile(r"^\s*\|")


class UnitRegisters:
    """Each unit's Memory map part, and what went wrong."""

    def __init__(self, texts: DesignerTexts):
        self.texts = texts
        self.problems: list[str] = []

    def rdl_of(self, unit: dict) -> Path | None:
        folder = self.texts.folder_of(unit)
        if folder is None:
            return None
        path = folder / "regs" / f"{entity_name(unit['name'])}.rdl"
        return path if path.is_file() else None

    def blocks(self, unit: dict) -> list[str]:
        """The Memory map part; none for a unit without a .rdl."""
        path = self.rdl_of(unit)
        if path is None:
            return []
        name = unit["name"]
        try:
            markdown = peakrdl_markdown(path)
        except ImportError:
            self.problems.append(NOT_INSTALLED.format(unit=name, path=path))
            return [HEADING, NOT_SHOWN]
        except Exception as error:  # the compiler's own message names the line
            self.problems.append(NOT_READ.format(unit=name, error=one_line(error)))
            return [HEADING, NOT_SHOWN]
        return [HEADING, for_the_sdd(markdown, name)]


def peakrdl_markdown(path: Path) -> str:
    """PeakRDL-Markdown's text for one .rdl (its last addrmap)."""
    from peakrdl_markdown import MarkdownExporter
    from systemrdl import RDLCompiler

    compiler = RDLCompiler()
    compiler.compile_file(str(path))
    root = compiler.elaborate()
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "regs.md"
        MarkdownExporter().export(root.top, str(output))
        return output.read_text(encoding="utf-8")


def one_line(error: Exception) -> str:
    return " ".join(str(error).split()) or type(error).__name__


# ------------------------------------------------------------------ the changes


def for_the_sdd(markdown: str, unit: str) -> str:
    """PeakRDL's Markdown with HA's changes (the module's docstring)."""
    text = GENERATED_COMMENT.sub("", markdown)
    text = ADDRESS_BULLET.sub("", text)
    text = PARAGRAPH_TAGS.sub(r"\1", text)
    names = register_names(text)
    lines = headings_changed(text.splitlines(), names)
    return "\n".join(captioned_tables(lines, unit, names)).strip()


def register_names(text: str) -> dict[str, str]:
    """{identifier: name} from the map's summary table (Offset | Identifier
    | Name); the identifier where a register has no name."""
    names = {}
    for line in text.splitlines():
        cells = cells_of(line)
        if len(cells) == 3 and cells[0].lower().startswith("0x"):
            identifier, name = cells[1], cells[2]
            names[identifier] = identifier if name in ("", NO_NAME) else name
    return names


def headings_changed(lines: list[str], names: dict[str, str]) -> list[str]:
    changed = []
    for line in lines:
        if MAP_HEADING.match(line):
            continue
        changed.append(heading_of(line, names))
    return changed


def heading_of(line: str, names: dict[str, str]) -> str:
    register = REGISTER_HEADING.match(line)
    if register:
        identifier = register.group(1)
        return f"#### Register:  {escaped(names.get(identifier, identifier))}"
    field = FIELD_HEADING.match(line)
    if field:
        return f"**{escaped(field.group(1))}**"
    other = OTHER_HEADING.match(line)
    if other:  # a register file or array: one level under Memory map
        return "#" * max(len(other.group(1)) + 1, 4) + line[other.end() - 1 :]
    return line


def captioned_tables(lines: list[str], unit: str, names: dict) -> list[str]:
    """Each table without its Name column, captioned: the first is the
    map's summary, each later one the fields of the register above it."""
    out, table, register = [], [], None
    for line in lines + [""]:
        if TABLE_ROW.match(line):
            table.append(line)
            continue
        if table:
            out += without_name_column(table)
            out += ["", caption(unit, register), ""]
            table = []
        if line.startswith("#### Register:  "):
            register = line[len("#### Register:  ") :]
        out.append(line)
    return out


def caption(unit: str, register: str | None) -> str:
    what = (
        f"Memory map of {escaped(unit)}"
        if register is None
        else (f"Fields of {register}")
    )
    return f': {what}. {{custom-style="{MAP_TABLE}"}}'


def without_name_column(table: list[str]) -> list[str]:
    heading = cells_of(table[0])
    if "Name" not in heading:
        return table
    index = heading.index("Name")
    return [row_without(line, index) for line in table]


def row_without(line: str, index: int) -> str:
    cells = cells_of(line)
    del cells[index]
    return "|" + "|".join(cells) + "|"


def cells_of(line: str) -> list[str]:
    if not TABLE_ROW.match(line):
        return []
    return [cell.strip() for cell in line.strip().strip("|").split("|")]

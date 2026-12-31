"""`ha gen sdd`: the Software Design Description (DI-IPSC-81435A).

Reads the model (ha.toml's [model] paths and top) and the hand-written
doc/sdd/ files (`ha scaffold-sdd` creates them; in the workspace, or next to
ha.toml when there is none), and writes these, in build/sdd/ beside them:

    build/sdd/sdd.md           the document as Markdown
    build/sdd/sdd.docx         the same, as Word (through Pandoc)
    build/sdd/sdd_context.svg  the system sheet (Figure 1), redrawn every run
    build/sdd/sdd_deployment.svg  section 4.1's deployment diagram, every run
    build/sdd/sdd_block_*.svg  section 4.1's block diagrams, redrawn every run
    build/sdd/sdd_clock_tree.svg, sdd_reset_tree.svg  section 4.1's trees
    build/sdd/sdd_symbol_*.svg  section 5's Symbols, one per unit

So far: the front matter (title page, table of contents, header and footer),
sections 1 to 3, and section 4.1 with its deployment and block diagrams,
its clock and reset trees, clock groups and clock domain crossings, the
units' status, library and resources; section 4.2 with the FPGA's
scenarios in their groups; section 4.3 with the FPGA's external interfaces,
one per FPGA port; section 5 with one 5.x per software unit (each leaf part
def, with its description); section 6 with the requirements traced to the
part usages, both ways.
Every empty value the DID asks for, every paragraph still holding the
scaffold's filler or a TBD, and every picture not found is a warning; the
files are written anyway and the exit code is 1, so CI can tell a draft
from a finished document.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.drawing.sheet import SheetDrawing
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import rule_named, run
from hdl_architect.sdd import word
from hdl_architect.sdd.architecture import components
from hdl_architect.sdd.did import SECTIONS
from hdl_architect.sdd.facts import (
    CONTEXT_FILE,
    FOLDER,
    OUTPUT,
    design_facts,
    design_settings,
    sdd_root,
)
from hdl_architect.sdd.detailed_design import detailed_design_markdown
from hdl_architect.sdd.hand_text import read_hand_text
from hdl_architect.sdd.industry_documents import industry_table
from hdl_architect.sdd.interfaces import interfaces_markdown
from hdl_architect.sdd.markdown import SddMarkdown
from hdl_architect.sdd.scenarios import scenarios_markdown
from hdl_architect.sdd.settings import SddSettings, load_settings
from hdl_architect.sdd.traceability import traceability_markdown
from hdl_architect.sdd.units import Places
from hdl_architect.sdd.vendor_documents import vendor_table

# The rules whose findings leave a gap in the SDD, in the SDD's order.
SDD_RULES = (
    "vendor_001",  # 2.3
    "standard_002",  # 2.2
    "description_001",  # 4.1, 5.x
    "reset_002",  # 4.1
    "cdc_005",  # 4.1
    "scenario_001",  # 4.2
    "scenario_002",  # 4.2
    "standard_001",  # 4.3
    "port_001",  # 4.3, 5.x
    "port_002",  # 4.3, 5.x
    "requirement_002",  # 6
)


def main(argv=None) -> int:
    args = parse_arguments(argv)
    try:
        design = design_settings(args.config)
        settings = load_settings(sdd_root(design) / FOLDER)
        model = _JsonModel(design.paths)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    out = Path(args.out) if args.out else sdd_root(design) / OUTPUT
    out.mkdir(parents=True, exist_ok=True)
    facts = design_facts(model, design.top, design.ip_paths)
    problems = draw_context(model, design.top, out)
    table, table_problems = vendor_table(facts)
    places = Places(design.ip_paths, design.workspace)
    diagrams, diagram_problems = components(model, design.top, out, places)
    scenarios, scenario_problems = scenarios_markdown(model, design.top, out)
    interfaces, interface_problems = interfaces_markdown(model, design.top)
    standards, standard_problems = industry_table(model, design.top)
    detailed, detailed_problems = detailed_design_markdown(
        model, design.top, out, places
    )
    traceability, trace_problems = traceability_markdown(model, design.top)
    generated = {
        "2.2": standards,
        "2.3": table,
        "4.1": diagrams,
        "4.2": scenarios,
        "4.3": interfaces,
        "5": detailed,
        "6": traceability,
    }
    problems += write_sdd(settings, out, generated)
    problems += table_problems + diagram_problems + scenario_problems
    problems += interface_problems + standard_problems + detailed_problems
    problems += trace_problems + rule_problems(model, design.top)
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    return 1 if problems else 0


def rule_problems(model: _JsonModel, top: str) -> list[str]:
    """The process rules whose findings leave a gap in the SDD (the process
    outline's Decided 8), as warnings named by rule: "reset_002: ps_rst_n:
    no reset style yet". `ha check --explain <id>` says where to fix one."""
    design = Design(model, top)
    found = []
    for rule_id in SDD_RULES:
        checked = run(rule_named(rule_id), design)
        found += [f"{rule_id}: {finding.text()}" for finding in checked.findings]
    return found


def parse_arguments(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ha gen sdd",
        description="The Software Design Description (DI-IPSC-81435A), as "
        "Markdown and Word, from the model and the hand-written doc/sdd/ files. "
        "Each gap is a line `warning: <section or rule>: <text>` on stderr.",
    )
    parser.add_argument("--config", help="settings file (default: ha.toml)")
    parser.add_argument("--out", help="output folder (default: build/sdd)")
    return parser.parse_args(argv)


def draw_context(model: _JsonModel, top: str, out: Path) -> list[str]:
    """sdd_context.svg: the system sheet; none (and an old one removed) when
    no SystemPart holds the top."""
    picture = out / CONTEXT_FILE
    sheet = design_facts(model, top).context_sheet
    if sheet is None:
        picture.unlink(missing_ok=True)
        return []
    drawing = SheetDrawing(model, sheet).drawing()
    picture.write_text(drawing.svg, encoding="utf-8")
    print(f"wrote {picture}", flush=True)
    return [f"{CONTEXT_FILE}: {problem}" for problem in drawing.problems]


def write_sdd(settings: SddSettings, out: Path, generated: dict[str, str]) -> list[str]:
    """Write sdd.md and sdd.docx in `out`; the problems found on the way."""
    hands = {
        section: read_hand_text(
            settings.folder, section, {paragraph.number for paragraph in paragraphs}
        )
        for section, paragraphs in SECTIONS.items()
    }
    document = SddMarkdown(settings, hands, out, generated)
    markdown = out / "sdd.md"
    markdown.write_text(document.text(), encoding="utf-8")
    write_word(settings, markdown, out / "sdd.docx")
    print(f"wrote {markdown}\nwrote {out / 'sdd.docx'}", flush=True)
    hand_problems = [problem for hand in hands.values() for problem in hand.problems]
    return settings.missing() + hand_problems + document.problems


def write_word(settings: SddSettings, markdown: Path, docx: Path) -> None:
    date = settings.get("title_page", "date")
    template = settings.reference_doc()
    if template:
        word.convert(markdown, docx, template, date)
        return
    with tempfile.TemporaryDirectory() as folder:
        reference = Path(folder) / "reference.docx"
        word.write_reference(reference, header_text(settings), footer_text(settings))
        word.convert(markdown, docx, reference, date)


def header_text(settings: SddSettings) -> str:
    return settings.get("title_page", "security_marking")


def footer_text(settings: SddSettings) -> str:
    """Document number, revision, volume and date (DID 4.c), those that are set."""
    labels = (("", "document_number"), ("Rev ", "revision"), ("Vol ", "volume"))
    labels += (("", "date"),)
    parts = [
        label + settings.get("title_page", key)
        for label, key in labels
        if settings.get("title_page", key)
    ]
    return "    ".join(parts)


if __name__ == "__main__":
    sys.exit(main())

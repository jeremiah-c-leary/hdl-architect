"""`ha scaffold-sdd`: the hand-written files of the SDD, in doc/sdd/.

    doc/sdd/sdd_config.yaml   the title page, Word template, tailoring
    doc/sdd/<section file>    one per section (did.section_file_name), with
                              starting text from the model
    doc/sdd/sdd_waivers.yaml  ELFWS waivers for ha gen sdd's warnings (the
                              workspace's `doit sdd` checks its log with them)
    <unit's folder>/doc/sdd/<entity>.md
                              each software unit's design text, for a unit
                              scaffolded before `ha scaffold` wrote it (not
                              an IP's: its folder is not the design's)

The folder is in the workspace (ha.toml's [scaffold] workspace), or next to
ha.toml when there is none. A file that is already there is never
overwritten: it belongs to the person writing the SDD (delete it to start
again from the model).
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.sdd.designer_text import DesignerTexts, missing_files
from hdl_architect.sdd.detailed_design import units_of
from hdl_architect.sdd.did import (
    DID,
    NUMBERED_BY_HA,
    SECTION_TITLES,
    SECTIONS,
    Paragraph,
)
from hdl_architect.sdd.facts import (
    FOLDER,
    WAIVERS,
    DesignFacts,
    design_facts,
    design_settings,
    sdd_root,
)
from hdl_architect.sdd.hand_text import section_file
from hdl_architect.sdd.settings import FIELDS, FILE_NAME
from hdl_architect.sdd.starting_text import sentence_lines, starting_text
from hdl_architect.sdd.units import Places

WAIVER_TEXT = """\
# ELFWS waivers for `ha gen sdd`'s warnings. Yours: `ha scaffold-sdd` writes
# this file once and never again. `doit sdd` runs ha gen sdd, then ELFWS on
# its log with these rules: a warning no rule matches fails it. Each warning
# is `warning: <id>: <text>`, where <id> is a section ("4.2") or a process
# rule ("scenario_001"); quote a section, or YAML reads it as a number. Waive
# only what this document will not fill in, each rule with a justification
# (comment); the rest is still to write. `elfws check-rules <this file>`
# checks it. For example:
#
#   suppress:
#     rules:
#       "4.2":
#         - msg: "nothing takes pulse at ADC\\.CH[1-3] yet"
#           comment: each scenario follows one channel; the others are alike
suppress:
  rules: {}
"""

CONFIG_HEADER = f"""\
# The Software Design Description's settings ({DID}): what the SDD needs
# that is not in the model. `ha gen sdd` reads this file.
# Leave a value empty ("") when it does not apply; `ha gen sdd` warns about
# the empty values the DID asks for.
"""
CONFIG_COMMENTS = {
    "title_page": "the title page (DID 4.a), and the header and footer of\n"
    "# every page (DID 4.c). The title and subtitle are yours to write: HA\n"
    "# only started the title off",
    "document": "reference_doc: your Word template (styles, page size, header,\n"
    "# footer), relative to this file; empty: HA's plain one",
}
TAILORED_COMMENT = (
    "# DID paragraphs tailored out (DID 4.d): each keeps its number and title,\n"
    '# followed by "This paragraph has been tailored out." e.g. ["1.3"]\n'
)
KEEP_NUMBERS = """\
`ha gen sdd` puts each part under the DID's heading, in the DID's order: keep
the "## {section}.N" headings, as the number says where the text goes."""
HA_NUMBERS = """\
`ha gen sdd` numbers the "##" headings itself, in the order they appear."""
SECTION_HEADER = """\
# {section} {title}
<!--
Section {section} of the Software Design Description ({did}).
HA wrote the starting text from the model; it is yours now, and HA does not
change it.
{headings}
Replace the filler text (Lorem ipsum ...) and every TBD.

{asks}
-->
"""


def main(argv=None) -> int:
    args = parse_arguments(argv)
    try:
        design = design_settings(args.config)
        model = _JsonModel(design.paths)
        facts = design_facts(model, design.top, design.ip_paths)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for path, text in scaffold_files(sdd_root(design) / FOLDER, facts).items():
        print(write_once(path, text))
    for path, text in designer_files(model, design).items():
        print(write_once(path, text))
    print("next: fill them in, then ha gen sdd")
    return 0


def parse_arguments(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ha scaffold-sdd",
        description="Create the hand-written files of the Software Design "
        "Description in doc/sdd/, in the workspace (or next to ha.toml when "
        "there is none). Existing files are kept.",
    )
    parser.add_argument("--config", help="settings file (default: ha.toml)")
    return parser.parse_args(argv)


def scaffold_files(folder: Path, facts: DesignFacts) -> dict[Path, str]:
    return {
        folder / FILE_NAME: config_text(facts),
        folder / WAIVERS: WAIVER_TEXT,
        **{
            section_file(folder, section): section_text(
                section, paragraphs, starting_text(section, facts)
            )
            for section, paragraphs in SECTIONS.items()
        },
    }


def designer_files(model: _JsonModel, design) -> dict[Path, str]:
    """Each unit's own design text (sdd/designer_text.py), for a unit whose
    folder was made before `ha scaffold` wrote one."""
    texts = DesignerTexts(model, Places(design.ip_paths, design.workspace))
    return missing_files(texts, units_of(model, design.top))


def write_once(path: Path, text: str) -> str:
    if path.exists():
        return f"kept {path} (already there)"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return f"wrote {path}"


def config_text(facts: DesignFacts) -> str:
    starting = {"title": f"Software Design Description (SDD) for the {facts.top}"}
    blocks = [CONFIG_HEADER]
    for section, keys in FIELDS.items():
        lines = [f"# {CONFIG_COMMENTS[section]}", f"{section}:"]
        lines += [f'  {key}: "{starting.get(key, "")}"' for key in keys]
        blocks.append("\n".join(lines) + "\n")
    blocks.append(TAILORED_COMMENT + "tailored: []\n")
    return "\n".join(blocks)


def section_text(
    section: str, paragraphs: tuple[Paragraph, ...], starting: dict[str, str]
) -> str:
    whole = paragraphs[0]  # the section's own paragraph: "3", not "3.1"
    guidance = [comment_text(f'DID: "{whole.asks}"')]
    if whole.note:
        guidance.append(comment_text(whole.note))
    header = SECTION_HEADER.format(
        section=section,
        title=SECTION_TITLES[section],
        did=DID,
        headings=(
            HA_NUMBERS
            if section in NUMBERED_BY_HA
            else KEEP_NUMBERS.format(section=section)
        ),
        asks="\n\n".join(guidance),
    )
    parts = [header]
    if section in starting:
        parts.append(starting[section] + "\n")
    parts += [
        paragraph_text(paragraph, starting.get(paragraph.number, ""))
        for paragraph in paragraphs[1:]
        if paragraph.written_by_hand or paragraph.generated
    ]
    return "\n".join(parts)


def paragraph_text(paragraph: Paragraph, starting: str) -> str:
    guidance = []
    if paragraph.asks:
        guidance.append(comment_text(f'DID: "{paragraph.asks}"'))
    if paragraph.note:
        guidance.append(comment_text(paragraph.note))
    comment = "<!--\n" + "\n\n".join(guidance) + "\n-->\n\n" if guidance else ""
    text = f"## {paragraph.number} {paragraph.title}\n\n{comment}{starting}"
    return text.rstrip("\n") + "\n"


def comment_text(text: str) -> str:
    """One sentence per line, each wrapped at 76 characters."""
    sentences = sentence_lines(text).splitlines()
    return "\n".join(textwrap.fill(sentence, width=76) for sentence in sentences)

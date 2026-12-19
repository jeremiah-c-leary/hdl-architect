"""Legal VHDL names (rule name_001, the process outline, 2026-12-19): what
a name must be to go into the generated VHDL as it is.

A basic identifier (IEEE 1076-2008, 15.4.2): a letter, then letters,
digits and single underscores, not ending in one; and not a reserved word
(15.10). The words below were checked on 2026-12-19: each is refused as a
signal name by GHDL (--std=08) or by Questa 2023.3 (vcom -2008). GHDL
accepts the PSL words assume_guarantee, fairness and strong; Questa
refuses them, so they stay.
"""

from __future__ import annotations

import re

RESERVED = frozenset("""
    abs access after alias all and architecture array assert assume
    assume_guarantee attribute begin block body buffer bus case component
    configuration constant context cover default disconnect downto else elsif
    end entity exit fairness file for force function generate generic group
    guarded if impure in inertial inout is label library linkage literal loop
    map mod nand new next nor not null of on open or others out package
    parameter port postponed procedure process property protected pure range
    record register reject release rem report restrict restrict_guarantee
    return rol ror select sequence severity shared signal sla sll sra srl
    strong subtype then to transport type unaffected units until use variable
    vmode vprop vunit wait when while with xnor xor
    """.split())

LETTERS_DIGITS_UNDERSCORES = re.compile(r"[A-Za-z0-9_]*")


def name_problem(name: str) -> str:
    """Why `name` is not a legal VHDL basic identifier; "" if it is."""
    if not LETTERS_DIGITS_UNDERSCORES.fullmatch(name):
        return "has characters VHDL does not allow (only letters, digits, _)"
    if not name[:1].isalpha():
        return "does not start with a letter"
    if "__" in name:
        return "has two underscores together"
    if name.endswith("_"):
        return "ends with an underscore"
    if name.lower() in RESERVED:
        return f"is a VHDL reserved word ({name.lower()})"
    return ""


def prefix_problem(name: str) -> str:
    """As name_problem, for a name the generator always adds to (a part
    usage: `u_<name>`, `<name>_<port>`): a reserved word is fine there."""
    problem = name_problem(name)
    return "" if problem.startswith("is a VHDL reserved word") else problem

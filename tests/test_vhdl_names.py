"""What a legal VHDL name is (core/vhdl_names.py, rule name_001)."""

import pytest

from hdl_architect.core.vhdl_names import RESERVED, name_problem, prefix_problem


@pytest.mark.parametrize("name", ["sense", "data_in", "Clk2", "u1_x", "view"])
def test_legal_names(name):
    assert name_problem(name) == ""


@pytest.mark.parametrize(
    "name, problem",
    [
        ("UART CSR", "has characters VHDL does not allow (only letters, digits, _)"),
        ("2nd", "does not start with a letter"),
        ("_x", "does not start with a letter"),
        ("data__in", "has two underscores together"),
        ("data_", "ends with an underscore"),
        ("Process", "is a VHDL reserved word (process)"),
        ("strong", "is a VHDL reserved word (strong)"),
    ],
)
def test_illegal_names(name, problem):
    assert name_problem(name) == problem


def test_a_prefixed_name_may_be_a_reserved_word_but_must_be_legal():
    assert prefix_problem("process") == ""
    assert prefix_problem("data__in") == "has two underscores together"


def test_vhdl_2008_has_115_reserved_words():
    assert len(RESERVED) == 115

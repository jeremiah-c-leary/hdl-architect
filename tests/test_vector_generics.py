"""A LogicVector attribute on a part def is a vector generic: in VHDL a
std_logic_vector(width - 1 downto 0), its value written as a literal of that
width (core/model.py, generators/vhdl.py)."""

from __future__ import annotations

import pytest

from hdl_architect.core.model import ModelError, is_generic, vector_width
from hdl_architect.generators.vhdl import generic_type, generic_value


def vector(width) -> dict:
    return {"name": "G_BASE", "type": "LogicVector", "redefines": {"width": width}}


def test_a_logic_vector_attribute_is_a_generic():
    assert is_generic(vector(32))


def test_its_vhdl_type_is_a_std_logic_vector_of_its_width():
    assert generic_type("LogicVector", 32) == "std_logic_vector(31 downto 0)"


def test_a_width_of_whole_hex_digits_is_written_in_hex():
    assert generic_value(0xB000_0000, "LogicVector", 32) == 'x"B0000000"'


def test_another_width_is_written_as_bits():
    assert generic_value(5, "LogicVector", 6) == '"000101"'


def test_its_width_is_read_from_the_redefinition():
    assert vector_width("Xbar", vector(40)) == 40


@pytest.mark.parametrize("width", [None, 0, {"expr": "addr_width"}])
def test_a_vector_without_a_whole_number_width_is_an_error(width):
    attribute = vector(width)
    if width is None:
        attribute.pop("redefines")
    with pytest.raises(ModelError, match="Xbar.G_BASE: a LogicVector attribute"):
        vector_width("Xbar", attribute)

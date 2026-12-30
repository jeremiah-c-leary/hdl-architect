"""A register write's or read's answer comes in two kinds (the P1 trial,
2026-12-29): done (AXI OKAY) or refused (SLVERR, DECERR). With one item def
for both, a scenario's walk could not tell a block that accepts a write from
one that refuses it: the steps differed only by an item's name. Each kind
fits its general item def, the one the ports carry, but not the other kind.
"""

from pathlib import Path

import pytest

from hdl_architect.core.actions import ActionWalk
from hdl_architect.core.model import _JsonModel

LIBRARY = Path(__file__).parents[1] / "src" / "hdl_architect" / "library"


@pytest.fixture(scope="module")
def walk() -> ActionWalk:
    return ActionWalk(_JsonModel([LIBRARY]))


@pytest.mark.parametrize(
    "kind, general",
    [
        ("RegisterWriteOkay", "RegisterWriteResponse"),
        ("RegisterWriteError", "RegisterWriteResponse"),
        ("RegisterReadOkay", "RegisterReadData"),
        ("RegisterReadError", "RegisterReadData"),
    ],
)
def test_each_kind_is_its_general_item(walk, kind, general):
    assert walk.item_line(kind) == [kind, general]


@pytest.mark.parametrize(
    "okay, error",
    [
        ("RegisterWriteOkay", "RegisterWriteError"),
        ("RegisterReadOkay", "RegisterReadError"),
    ],
)
def test_done_and_refused_are_not_each_other(walk, okay, error):
    assert error not in walk.item_line(okay)
    assert okay not in walk.item_line(error)

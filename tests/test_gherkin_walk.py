"""scenario_004: a walked scenario's walk matches its Gherkin
(docs/scenario-gherkin.md, section 4): each When's port is where a path of
the walk starts, each Then's where one ends.

The design is the DAC tune of test_scenario_tree.py, walked: its paths start
at the sheet's prepare_tune and start_tune and end at dac_spi.
"""

import shutil
from pathlib import Path

import pytest

from rule_findings import findings
from test_scenario_tree import FIXTURE, PERFORM, SHEET, Session, walked

LIBRARY = Path(__file__).parents[1] / "src" / "hdl_architect" / "library"


@pytest.fixture
def design(tmp_path) -> Session:
    folder = tmp_path / "scenario_tree"
    shutil.copytree(FIXTURE, folder)
    # The fixture's library copy is older than GherkinStep (`ha update-library`).
    shutil.copy(LIBRARY / "part_metadata.json", folder / "library")
    return Session(folder)


def with_rows(design: Session, rows: list[dict]) -> list[str]:
    walked(design).run("set_gherkin", sheet=SHEET, perform=PERFORM, rows=rows)
    design.report()  # saves and validates
    return findings([design.folder], SHEET, "scenario_004")


def test_a_walk_from_the_when_s_port_to_the_then_s_matches(design):
    rows = [
        {"keyword": "Given", "statement": "The DAC is idle"},
        {
            "keyword": "When",
            "statement": "Software prepares",
            "context": "prepare_tune",
        },
        {"keyword": "And", "statement": "then starts", "context": "start_tune"},
        {"keyword": "Then", "statement": "The DAC is written", "context": "dac_spi"},
    ]
    assert with_rows(design, rows) == []


INTERNAL_ROWS = [
    {"keyword": "When", "statement": "Software prepares", "context": "prepare_tune"},
    {"keyword": "Then", "statement": "The DAC is written", "context": "dac_spi"},
    {"keyword": "And", "statement": "A count goes up", "context": ""},
]


def test_an_internal_row_needs_a_walked_step_that_does_something_inside(design):
    assert with_rows(design, INTERNAL_ROWS) == [
        "SoftwareTunesTheDac, row 3 (internal): 1 (internal) row(s), but no step "
        "of the walk does anything internal (an internal step in its part's Steps)"
    ]


def test_an_internal_step_of_a_walked_part_answers_it(design):
    steps = [
        {"accept": "Assert", "via": "enable"},
        {"doc": "count the tunes"},
        {"accept": "Deassert", "via": "enable"},
    ]
    design.run("set_action_body", action="RfOn", steps=steps)
    assert with_rows(design, INTERNAL_ROWS) == []


def test_a_row_the_walk_does_not_reach_is_found(design):
    rows = [
        {"keyword": "When", "statement": "Software starts", "context": "start_tune"},
        {
            "keyword": "Then",
            "statement": "Seen at the wrong end",
            "context": "start_tune",
        },
        {"keyword": "And", "statement": "no port yet"},
    ]
    assert with_rows(design, rows) == [
        "SoftwareTunesTheDac, row 2 (Then): no path of the walk ends at " "start_tune"
    ]


def test_a_scenario_not_walked_yet_is_not_checked(design):
    design.run(
        "set_gherkin",
        sheet=SHEET,
        perform=PERFORM,
        rows=[{"keyword": "When", "statement": "x", "context": "start_tune"}],
    )
    design.report()
    assert findings([design.folder], SHEET, "scenario_004") == []


def test_a_hard_block_starts_by_sending_and_ends_by_taking_in():
    """The PS's step sends a write on FPD_CSR (a start); an interrupt
    reaches the PS's IRQ, walked or still open (an end)."""
    from hdl_architect.core.gherkin import walk_ends

    irq = {"port": "IRQ", "state": "open", "to": "PS.IRQ", "next": []}
    irq["at"] = {"part": "PS", "port": "IRQ"}
    leaf = {"part": "CTRL", "accept": None, "branches": [irq]}
    write = {"port": "FPD_CSR", "state": "walked", "to": "CTRL.S", "next": [leaf]}
    ps = {"part": "PS", "accept": None, "branches": [write]}
    tree = {"paths": [{"from": None, "node": ps}]}
    assert walk_ends(tree, {"PS"}) == ({"PS.FPD_CSR"}, {"PS.IRQ"})

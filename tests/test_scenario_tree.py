"""A scenario as a tree of paths and branches (0.17, the user 2026-12-12:
"allow the user to follow either branch until the end and then be able to
come back and continue the next branch").

The design (fixtures/scenario_tree) is the user's DAC tune: TuneDac waits for
an Assert on prepare_tune and writes three registers on dac_spi; waits for an
Assert on start_tune and sends startWrite on dac_spi and transmitOn on
transmit (a fork); waits for a Deassert on start_tune and sends stopWrite and
transmitOff the same way; and loops. Its transmit goes to the RF front end,
whose RfOn waits for an Assert and then a Deassert on enable.

The walk, as in the sequence-diagram mockup:
1. prepare_tune → DAC_CTRL: TuneDac. Its later Whens are wired to the
   sheet's start_tune, so the sheet takes their items in (two accepts): its
   whole conversation, three paths; transmit is open on two of them.
2. transmit → RF: RfOn, after tuneDac (the open branch walked); tuneDac's
   transmitOff continues rfOn by itself (the wire and RfOn's second When say
   so).
"""

import shutil
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.actions import action_report, report_as_dict
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import _load_ir_json
from hdl_architect.generators import sysml

FIXTURE = Path(__file__).parent / "ha2" / "fixtures" / "scenario_tree"
SHEET = "DacFpga"
PERFORM = "softwareTunesTheDac"


class Session:
    def __init__(self, folder: Path):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    @property
    def doc(self) -> dict:
        return next(d for f, d in self.docs.items() if f.endswith("dac.json"))

    @property
    def scenario(self) -> dict:
        return self.doc["package"]["actionDefs"][0]

    def report(self) -> dict:
        for file, doc in self.docs.items():
            write_model_file(Path(file), doc)
        _load_ir_json([self.folder], SHEET)  # validates against the schema
        return report_as_dict(action_report([self.folder], SHEET))

    def tree(self) -> dict:
        report = self.report()
        assert report["problems"] == []
        return report["actions"][0]["tree"]

    def walk(self, came_from: tuple, at: tuple, action: str) -> str:
        result = self.run(
            "walk_step",
            sheet=SHEET,
            perform=PERFORM,
            **{
                "from": {"step": came_from[0], "port": came_from[1]},
                "at": {"part": at[0], "port": at[1]},
            },
            action=action,
        )
        return result.data["step"]

    def continue_from_sheet(self, port: str, item: str) -> None:
        self.run("continue_step", sheet=SHEET, perform=PERFORM, port=port, item=item)


@pytest.fixture
def design(tmp_path) -> Session:
    shutil.copytree(FIXTURE, tmp_path / "scenario_tree")
    return Session(tmp_path / "scenario_tree")


def prepared(design: Session) -> Session:
    design.walk((None, "prepare_tune"), ("DAC_CTRL", "prepare_tune"), "TuneDac")
    return design


def walked(design: Session) -> Session:
    prepared(design).walk(("tuneDac", "transmit"), ("RF", "enable"), "RfOn")
    return design


def shape(node: dict) -> list:
    """A node as [step, accept, wait, [(port, state, [next...])...]] to compare."""
    accept = node["accept"] and f"{node['accept']['item']} on {node['accept']['port']}"
    wait = node["wait"] and (
        f"{node['wait']['item']} on {node['wait']['port']}"
        + (" again" if node["wait"]["again"] else "")
        + (" (continued)" if node["wait"]["continued"] else "")
    )
    branches = [
        (b["port"], b["state"], [shape(each) for each in b["next"]])
        for b in node["branches"]
    ]
    return [node["step"], accept, wait, branches]


def test_picking_an_action_takes_in_what_it_waits_for_on_the_sheet(design):
    paths = prepared(design).tree()["paths"]
    assert design.scenario["steps"] == [
        {"action": "tuneDac"},
        {"accept": "Assert", "via": "DacFpga::start_tune"},
        {"accept": "Deassert", "via": "DacFpga::start_tune"},
    ]
    assert [(p["from"], p["continues"]) for p in paths] == [
        ("prepare_tune", None),
        ("start_tune", "tuneDac"),
        ("start_tune", "tuneDac"),
    ]
    assert shape(paths[0]["node"]) == [
        "tuneDac",
        "Assert on prepare_tune",
        "Assert on start_tune (continued)",
        [("dac_spi", "ends", [])],
    ]
    assert paths[0]["node"]["branches"][0]["items"] == [
        "tuneMode",
        "bandSelect",
        "frequency",
    ]


def test_the_sheet_continues_the_step_and_its_fork_leaves_a_branch_open(design):
    paths = prepared(design).tree()["paths"]
    assert shape(paths[1]["node"]) == [
        "tuneDac",
        "Assert on start_tune",
        "Deassert on start_tune (continued)",
        [("dac_spi", "ends", []), ("transmit", "open", [])],
    ]
    assert shape(paths[2]["node"])[2] == "Assert on prepare_tune again"
    open_branch = paths[1]["node"]["branches"][1]
    assert open_branch["at"] == {"part": "RF", "port": "enable"}
    assert open_branch["arriving"] is not None


def test_the_whole_walk_is_a_tree_and_a_wire_continues_a_waiting_step(design):
    paths = walked(design).tree()["paths"]
    assert design.scenario["steps"][3] == {"action": "rfOn", "after": "tuneDac"}
    rf_on = ["rfOn", "Assert on enable", "Deassert on enable (continued)", []]
    assert shape(paths[1]["node"])[3] == [
        ("dac_spi", "ends", []),
        ("transmit", "walked", [rf_on]),
    ]
    assert shape(paths[2]["node"]) == [
        "tuneDac",
        "Deassert on start_tune",
        "Assert on prepare_tune again",
        [
            ("dac_spi", "ends", []),
            ("transmit", "continues", [["rfOn", "Deassert on enable", None, []]]),
        ],
    ]


def test_the_tree_gives_the_sequence_its_flows(design):
    flows = walked(design).report()["actions"][0]["flows"]
    found = [
        (f["source"], f["sourceItem"], f["target"], f["targetItem"]) for f in flows
    ]
    assert (None, "start_tune", "tuneDac", "Deassert") in found
    assert ("tuneDac", "transmitOn", "rfOn", "Assert") in found
    assert ("tuneDac", "transmitOff", "rfOn", "Deassert") in found
    assert ("tuneDac", "stopWrite", None, "dac_spi") in found


def test_the_text_is_a_tree_of_successions_and_the_sheets_accepts(design):
    walked(design).report()
    text = "\n".join(sysml.package(design.doc["package"])[0])
    assert "        first start then tuneDac;" in text
    assert "        first tuneDac then rfOn;" in text
    assert "        first rfOn then done;" in text
    assert "        accept : Assert via DacFpga::start_tune;" in text
    assert "        accept : Deassert via DacFpga::start_tune;" in text


def test_nothing_waiting_for_what_the_sheet_takes_in_is_a_problem(design):
    prepared(design).continue_from_sheet("start_tune", "Deassert")
    report = design.report()
    assert report["problems"] == [
        "DacFpga: the scenario takes Deassert in by start_tune, but no step waits "
        "for it there"
    ]


def test_deleting_a_step_keeps_the_ones_after_it_on_the_tree(design):
    walked(design)
    design.run("delete_step", sheet=SHEET, perform=PERFORM, step="tuneDac")
    order = design.scenario["steps"]
    assert {"action": "rfOn"} in order, "a path of its own now"
    assert [entry.get("accept") for entry in order if "accept" in entry] == [
        "Assert",
        "Deassert",
    ], "the sheet's accepts stay (continuing nothing, they are flagged)"


# ------------------------------------------------------------ taking a pick back
# (the user, 2026-12-13: "Remove this step and what follows" in the sequence)


def remove_from(design: Session, step: str) -> ops.Result:
    return design.run("remove_from_step", sheet=SHEET, perform=PERFORM, step=step)


def test_removing_the_last_step_opens_its_arrivals_again(design):
    result = remove_from(walked(design), "rfOn")
    assert result.data["removed"] == ["rfOn"]
    assert design.scenario["steps"] == [
        {"action": "tuneDac"},
        {"accept": "Assert", "via": "DacFpga::start_tune"},
        {"accept": "Deassert", "via": "DacFpga::start_tune"},
    ]
    assert [a["name"] for a in design.scenario["actions"]] == ["tuneDac"]
    states = [
        b["state"]
        for path in design.tree()["paths"]
        for b in path["node"]["branches"]
        if b["port"] == "transmit"
    ]
    assert states == ["open", "open"]


def allocations(design: Session) -> list[dict]:
    return [
        a for d in design.doc["package"]["partDefs"] for a in d.get("allocations", [])
    ]


def test_removing_a_step_takes_its_followers_and_its_sheet_accepts(design):
    assert len(allocations(walked(design))) == 2
    result = remove_from(design, "tuneDac")
    assert result.data["removed"] == ["tuneDac", "rfOn"]
    assert result.notes == [
        "Removed tuneDac, rfOn, and 2 thing(s) the sheet took in for them."
    ]
    assert "steps" not in design.scenario
    assert "actions" not in design.scenario
    assert allocations(design) == []
    assert design.report()["problems"] == []


def test_removing_a_step_not_in_the_order_says_so(design):
    with pytest.raises(ops.OpError, match="not a step"):
        remove_from(prepared(design), "nothing")

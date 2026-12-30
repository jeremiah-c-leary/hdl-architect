"""A step that forwards what it takes passes on the kind it was handed (the
P1 trial, 2026-12-29): a block's RegisterWriteError goes back through a
crossbar's ForwardWriteResponse, whose item is the general
RegisterWriteResponse, and must still be an error at HOST, so that only
HOST's RefuseWrite takes it, not its AcceptWrite.

The rule, on the scenario tree's own pieces: a Leaf with no Steps of its own
(`passes`), whose segment takes and sends the same item def.
"""

from types import SimpleNamespace

from hdl_architect.core.scenario_tree import Leaf, ScenarioTree, Segment, Send

GENERAL = "RegisterWriteResponse"
ERROR = "RegisterWriteError"
OKAY = "RegisterWriteOkay"
LINES = {ERROR: [ERROR, GENERAL], OKAY: [OKAY, GENERAL], GENERAL: [GENERAL]}


def tree() -> ScenarioTree:
    made = ScenarioTree.__new__(ScenarioTree)
    made.walk = SimpleNamespace(item_line=lambda name: LINES.get(name, [name]))
    made.arrived = {}
    return made


def forwarding(passes: bool = True) -> tuple[Leaf, Segment]:
    segment = Segment((GENERAL, "M0"), [Send("registerWriteResponse_2", GENERAL, "S0")])
    step = SimpleNamespace(name="forwardWriteResponseM0")
    return Leaf(step, {}, [segment], repeats=False, passes=passes), segment


def test_a_forward_passes_on_the_error_it_was_handed():
    walk, (leaf, segment) = tree(), forwarding()
    walk.note_arrival(leaf.step.name, [Send("slverr", ERROR, "s_axil")])
    sent = walk.passed_on(leaf, segment)
    assert [send.item_type for send in sent] == [ERROR]


def test_handed_the_general_item_it_sends_it_as_it_was():
    walk, (leaf, segment) = tree(), forwarding()
    walk.note_arrival(leaf.step.name, [Send("response", GENERAL, "s_axil")])
    assert walk.passed_on(leaf, segment) == segment.sends


def test_a_step_with_steps_of_its_own_sends_what_its_steps_say():
    walk, (leaf, segment) = tree(), forwarding(passes=False)
    walk.note_arrival(leaf.step.name, [Send("slverr", ERROR, "s_axil")])
    assert walk.passed_on(leaf, segment) == segment.sends


def test_the_kind_passed_on_fits_only_the_wait_for_it():
    walk, (leaf, segment) = tree(), forwarding()
    walk.note_arrival(leaf.step.name, [Send("slverr", ERROR, "s_axil")])
    sent = walk.passed_on(leaf, segment)[0].item_type
    assert walk.fits(sent, ERROR)
    assert not walk.fits(sent, OKAY)

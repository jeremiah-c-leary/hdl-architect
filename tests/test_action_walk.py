"""The walk (core.action_walk): a composite action def built by following
the data through the sheet, one action def at each part. The data is the
user's seven rows for ReadTemperature (2026-11-26): made once with hops, so
their action defs know their ports; then the actions are deleted and the
same path is walked again, picking those action defs."""

import copy

from test_action_hops import click_through
from test_action_links import PERFORM, TOP, Session, start_over, succession, wifi

_ = wifi  # a fixture, used by name

# The walk: where it arrives (part, port), the action def picked there, and
# the exit it leaves by.
WALK = [
    (("ethernet", "eth_rgmii"), "ReceiveFrame", "Interrupt"),
    (("Control", "eth_int"), "ReadFrame", "ethernet"),
    (("ethernet", "cmd"), "RxFrameReq", "cmd"),
    (("Control", "ethernet"), "RequestTemp", "temp_if"),
    (("temp_if", "temp_read"), "ReturnTemp", "temp_read"),
    (("Control", "temp_if"), "ForwardTemp", "ethernet"),
    (("ethernet", "cmd"), "TransmitFrame", "eth_rgmii"),
]


def walked(wifi) -> Session:
    """The seven action defs, made once; then no actions, and the walk."""
    session = Session(wifi)
    start_over(session)
    click_through(session)
    actions = session.action_def("ReadTemperature")["actions"]
    for step in [action["name"] for action in actions]:
        session.run("delete_step", sheet=TOP, perform=PERFORM, step=step)
    came_from = {"step": None, "port": "eth_rgmii"}
    for (part, port), action, exit_port in WALK:
        result = walk_to(session, came_from, (part, port), (action, exit_port))
        came_from = {"step": result.data["step"], "port": exit_port}
    return session


def walk_to(session: Session, came_from: dict, at: tuple, picked: tuple):
    action, exit_port = picked
    return session.run(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": came_from},
        at={"part": at[0], "port": at[1]},
        action=action,
        exit=exit_port,
    )


def test_walking_the_path_gives_the_seven_rows_again(wifi):
    session = walked(wifi)
    read_temperature = session.action_def("ReadTemperature")
    assert [action["name"] for action in read_temperature["actions"]] == [
        "receiveFrame",
        "readFrame",
        "rxFrameReq",
        "requestTemp",
        "returnTemp",
        "forwardTemp",
        "transmitFrame",
    ]
    assert read_temperature["flows"] == [
        succession("receiveFrame.int", "readFrame.int"),
        succession("readFrame.axi4liteRead", "rxFrameReq.axi4liteRead"),
        succession("rxFrameReq.ethPacket", "requestTemp.ethPacket"),
        succession("requestTemp.axi4liteRead", "returnTemp.axi4liteRead"),
        succession("returnTemp.tempReading", "forwardTemp.tempReading"),
        succession("forwardTemp.tempEthPacket", "transmitFrame.tempEthPacket"),
    ]
    assert read_temperature["bindings"] == [
        {"ends": ["receiveFrame.ethPacket", "ethPacket"]},
        {"ends": ["transmitFrame.tempEthPacket_2", "tempEthPacket"]},
    ]
    report = session.report()
    unwired = [flow for flow in report.actions[0].flows if flow.wired is not True]
    assert unwired == []


def test_a_walk_needs_a_wire_and_a_way_in_and_a_refusal_changes_nothing(wifi):
    session = walked(wifi)
    before = copy.deepcopy(session.docs)
    came_from = {"step": "transmitFrame", "port": "eth_rgmii"}
    no_wire = session.refused(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": came_from},
        at={"part": "Control", "port": "eth_int"},
        action="ReadFrame",
    )
    assert no_wire == "no_wire"
    assert session.docs == before
    came_from = {"step": "receiveFrame", "port": "Interrupt"}
    no_way_in = session.refused(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": came_from},
        at={"part": "Control", "port": "eth_int"},
        action="ForwardTemp",  # it comes in by temp_if
    )
    assert no_way_in == "no_line"


# ---------------------------------------------------------------- one action
# def, performed more than once (a crossbar forwards to each manager)


def with_second_read_frame(wifi) -> Session:
    """The seven rows walked; then Control performs ReadFrame a second time,
    defined first (as Actions… on Control does it): in by eth_int, out by
    temp_if instead of ethernet."""
    session = walked(wifi)
    session.run(
        "add_part_action",
        **{"def": "Control"},
        action="ReadFrame",
        name="readFrameToTempIf",
        ports={"int": "eth_int", "axi4liteRead": "temp_if"},
    )
    return session


def walk_second_path(session: Session, performed_as: str | None):
    """From the sheet's eth_rgmii again: ReceiveFrame, then ReadFrame at
    Control leaving by temp_if."""
    first = session.run(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": {"step": None, "port": "eth_rgmii"}},
        at={"part": "ethernet", "port": "eth_rgmii"},
        action="ReceiveFrame",
        exit="Interrupt",
    )
    args = {"performedAs": performed_as} if performed_as else {}
    return session.run(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": {"step": first.data["step"], "port": "Interrupt"}},
        at={"part": "Control", "port": "eth_int"},
        action="ReadFrame",
        exit="temp_if",
        **args,
    )


def test_the_step_is_allocated_to_the_perform_usage_picked(wifi):
    session = with_second_read_frame(wifi)
    result = walk_second_path(session, "readFrameToTempIf")
    step = result.data["step"]
    allocations = session.part_def(TOP)["allocations"]
    assert {"from": f"{PERFORM}.readFrame", "to": "Control.readFrame"} in allocations
    assert {"from": f"{PERFORM}.{step}", "to": "Control.readFrameToTempIf"} in (
        allocations
    )
    report = session.report()
    steps = {step.name: step for step in report.actions[0].steps}
    exits = {
        name: [item.port for item in steps[name].items if item.direction == "out"]
        for name in ("readFrame", step)
    }
    assert exits == {"readFrame": ["ethernet"], step: ["temp_if"]}
    assert steps[step].performed_as == "readFrameToTempIf"


def test_the_walk_makes_no_actions_and_a_wrong_perform_usage_is_refused(wifi):
    session = walked(wifi)
    before = copy.deepcopy(session.docs)
    refused = session.refused(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": {"step": None, "port": "eth_rgmii"}},
        at={"part": "ethernet", "port": "eth_rgmii"},
        action="NewThing",
        exit="Interrupt",
    )
    assert refused == "not_performed"  # define first: nothing made on the way
    wrong = session.refused(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": {"step": None, "port": "eth_rgmii"}},
        at={"part": "ethernet", "port": "eth_rgmii"},
        action="ReceiveFrame",
        exit="Interrupt",
        performedAs="transmitFrame",
    )
    assert wrong == "not_performed"
    assert session.docs == before

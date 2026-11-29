"""The walk (core.action_walk): a composite action def built by following
the data through the sheet, one action def at each part. The data is the
user's seven rows for ReadTemperature (2026-11-26): made once with hops, so
their action defs know their ports; then the actions are deleted and the
same path is walked again, picking those action defs."""

import copy

from hdl_architect.generators import sysml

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


# A bid: the path only, every action def new, no item defs yet.
SKETCH = [
    (("ethernet", "eth_rgmii"), "ReceiveFrame", "Interrupt"),
    (("Control", "eth_int"), "ReadFrame", "temp_if"),
    (("temp_if", "temp_read"), "ReturnTemp", "temp_read"),
    (("Control", "temp_if"), "ForwardTemp", "ethernet"),
    (("ethernet", "cmd"), "TransmitFrame", "eth_rgmii"),
]


def sketched(wifi) -> Session:
    session = Session(wifi)
    start_over(session)
    came_from = {"step": None, "port": "eth_rgmii"}
    for (part, port), action, exit_port in SKETCH:
        result = session.run(
            "walk_step",
            sheet=TOP,
            perform=PERFORM,
            **{"from": came_from},
            at={"part": part, "port": port},
            action=action,
            exit=exit_port,
            newItems=True,
        )
        came_from = {"step": result.data["step"], "port": exit_port}
    return session


def test_new_action_defs_get_untyped_items_named_after_their_ports(wifi):
    session = sketched(wifi)
    assert session.action_def("ReturnTemp")["parameters"] == [
        {"name": "temp_read", "direction": "in"},
        {"name": "temp_read_2", "direction": "out"},
    ]
    temp_if = session.part_def("TempSensorInterface")
    temp_read = next(u for u in temp_if["ports"] if u["name"] == "temp_read")
    assert {"name": "temp_read", "direction": "in"} in temp_read["items"]
    read_temperature = session.action_def("ReadTemperature")
    assert read_temperature["flows"] == [
        succession("receiveFrame.Interrupt", "readFrame.eth_int"),
        succession("readFrame.temp_if", "returnTemp.temp_read"),
        succession("returnTemp.temp_read_2", "forwardTemp.temp_if"),
        succession("forwardTemp.ethernet", "transmitFrame.cmd"),
    ]
    assert read_temperature["bindings"] == [
        {"ends": ["receiveFrame.eth_rgmii", "eth_rgmii"]},
        {"ends": ["transmitFrame.eth_rgmii", "eth_rgmii_2"]},
    ]


def test_the_sketch_reads_back_valid_and_wired_and_prints_untyped(wifi):
    session = sketched(wifi)
    report = session.report()  # writes the files: each is validated
    unwired = [flow for flow in report.actions[0].flows if flow.wired is not True]
    assert unwired == []
    text = "\n".join(sysml.item({"direction": "in", "name": "temp_read"}, ""))
    assert text == "in item temp_read;"


# ---------------------------------------------------------------- one action
# def, performed more than once (a crossbar forwards to each manager)


def walked_twice_through_control(wifi) -> Session:
    """The sketch, then a second path: ReceiveFrame again, and at Control
    ReadFrame again, this time leaving by ethernet."""
    session = sketched(wifi)
    came_from = {"step": None, "port": "eth_rgmii"}
    result = session.run(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": came_from},
        at={"part": "ethernet", "port": "eth_rgmii"},
        action="ReceiveFrame",
        exit="Interrupt",
        performedAs="receiveFrame",
    )
    came_from = {"step": result.data["step"], "port": "Interrupt"}
    session.last = session.run(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": came_from},
        at={"part": "Control", "port": "eth_int"},
        action="ReadFrame",
        exit="ethernet",
        newItems=True,
    )
    return session


def test_another_exit_of_an_action_def_is_another_perform_usage(wifi):
    session = walked_twice_through_control(wifi)
    assert "Control now also performs readFrameToEthernet : ReadFrame." in (
        session.last.notes
    )
    control = session.part_def("Control")
    read_frames = [p for p in control["performs"] if p["type"] == "ReadFrame"]
    assert [p["name"] for p in read_frames] == ["readFrame", "readFrameToEthernet"]
    assert session.action_def("ReadFrame")["parameters"] == [
        {"name": "eth_int", "direction": "in"},
        {"name": "temp_if", "direction": "out"},
    ]
    allocations = session.part_def(TOP)["allocations"]
    assert {"from": "readTemperature.readFrame", "to": "Control.readFrame"} in (
        allocations
    )
    assert {
        "from": "readTemperature.readFrame_2",
        "to": "Control.readFrameToEthernet",
    } in allocations


def test_the_report_follows_each_step_to_its_own_perform_usage(wifi):
    session = walked_twice_through_control(wifi)
    report = session.report()
    steps = {step.name: step for step in report.actions[0].steps}
    assert steps["readFrame"].performed_as == "readFrame"
    assert steps["readFrame_2"].performed_as == "readFrameToEthernet"
    exits = {
        name: [item.port for item in steps[name].items if item.direction == "out"]
        for name in ("readFrame", "readFrame_2")
    }
    assert exits == {"readFrame": ["temp_if"], "readFrame_2": ["ethernet"]}


def test_a_perform_usage_of_another_action_def_is_refused(wifi):
    session = sketched(wifi)
    before = copy.deepcopy(session.docs)
    refused = session.refused(
        "walk_step",
        sheet=TOP,
        perform=PERFORM,
        **{"from": {"step": None, "port": "eth_rgmii"}},
        at={"part": "ethernet", "port": "eth_rgmii"},
        action="ReceiveFrame",
        exit="Interrupt",
        performedAs="transmitFrame",
    )
    assert refused == "not_performed"
    assert session.docs == before

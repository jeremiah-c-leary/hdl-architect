"""A part def's actions, defined first (core.part_actions, interface items
in core.port_items and core.interface_ops), as HA 2's Actions… on a part
does them: on a new design (`ha new`), whose library's interfaces carry the
standard protocols' items, with a TIMESTAMP block like the drone's."""

from __future__ import annotations

import copy

import pytest

from hdl_architect.core import action_ops, ops
from hdl_architect.core.actions import action_report
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.core.port_items import interface_items, ops_port_defs
from hdl_architect.generators import sysml

TOP = "DroneFpga"


class Design:
    def __init__(self, folder):
        self.folder = folder
        self.docs = read_model_files([folder])
        self.model = ops.Model(self.docs)

    def run(self, operation: str, /, **args) -> ops.Result:
        return ops.run(self.model, operation, args)

    def refused(self, operation: str, /, **args) -> str:
        with pytest.raises(ops.OpError) as refusal:
            self.run(operation, **args)
        return refusal.value.code

    def part_def(self, name: str) -> dict:
        return self.model.part_def(name)[2]

    def action_def(self, name: str) -> dict:
        return self.model.action_defs[name][2]

    def save(self) -> None:
        for file, doc in self.docs.items():
            write_model_file(file, doc)


@pytest.fixture
def design(tmp_path):
    """A new design: TIMESTAMP with a register port and two timestamp
    outputs (a design's own interface, its items set here), and a PS."""
    folder = tmp_path / "drone"
    create_design(folder, TOP, "XCZU5EG")
    made = Design(folder)
    made.run(
        "add_interface",
        top=TOP,
        family="Time",
        driver="TimeStampSource",
        mirror="TimeStampSink",
        signals=[
            {"name": "time", "direction": "out", "type": "LogicVector", "width": 64}
        ],
    )
    made.run(
        "set_interface_items",
        **{"def": "TimeStampSource"},
        items=[{"name": "time", "direction": "out", "type": "TimeStamp"}],
    )
    made.run("add_part", sheet=TOP, name="timestamp", kind="Rtl")
    for port, type_ in (
        ("csr", "Axi4LiteSubordinate"),
        ("timestamp0", "TimeStampSource"),
        ("timestamp1", "TimeStampSource"),
    ):
        made.run("add_port", **{"def": "Timestamp", "name": port, "type": type_})
    return made


def test_an_interface_carries_its_familys_items_and_the_mirror_swaps_them(design):
    port_def_of = ops_port_defs(design.model)
    names = lambda items: [(i["direction"], i["name"]) for i in items]  # noqa: E731
    assert names(interface_items(port_def_of, "Axi4LiteManager")) == [
        ("out", "write"),
        ("in", "writeResponse"),
        ("out", "readRequest"),
        ("in", "readData"),
    ]
    assert names(interface_items(port_def_of, "Axi4LiteSubordinate")) == [
        ("in", "write"),
        ("out", "writeResponse"),
        ("in", "readRequest"),
        ("out", "readData"),
    ]
    assert names(interface_items(port_def_of, "TimeStampSink")) == [("in", "time")]
    assert "TimeStamp" in design.model.item_defs  # made next to the interface
    taken = [{"name": "time", "direction": "out", "type": "Time"}]  # the family
    assert (
        design.refused("set_interface_items", **{"def": "TimeStampSource"}, items=taken)
        == "exists"
    )


def test_an_action_is_defined_port_first_from_what_the_port_carries(design):
    design.run("add_part_action", **{"def": "Timestamp", "action": "EnableCounter"})
    for direction, port_item in (("in", "write"), ("out", "writeResponse")):
        design.run(
            "add_action_line",
            **{"def": "Timestamp"},
            perform="enableCounter",
            direction=direction,
            port="csr",
            portItem=port_item,
        )
    assert design.action_def("EnableCounter")["parameters"] == [
        {"name": "write", "direction": "in", "type": "RegisterWrite"},
        {"name": "writeResponse", "direction": "out", "type": "RegisterWriteResponse"},
    ]
    timestamp = design.part_def("Timestamp")
    assert timestamp["flows"] == [
        {"from": "csr.write", "to": "enableCounter.write"},
        {"from": "enableCounter.writeResponse", "to": "csr.writeResponse"},
    ]
    csr = next(port for port in timestamp["ports"] if port["name"] == "csr")
    assert "items" not in csr  # the interface carries them


def test_one_action_def_on_two_ports_is_two_perform_usages(design):
    design.run(
        "add_part_action",
        **{"def": "Timestamp"},
        action="SendTimestamp",
        name="sendTimestampTo0",
    )
    design.run(
        "add_action_line",
        **{"def": "Timestamp"},
        perform="sendTimestampTo0",
        direction="out",
        port="timestamp0",
        portItem="time",
    )
    design.run(
        "add_part_action",
        **{"def": "Timestamp"},
        action="SendTimestamp",
        name="sendTimestampTo1",
        ports={"time": "timestamp1"},
    )
    assert design.action_def("SendTimestamp")["parameters"] == [
        {"name": "time", "direction": "out", "type": "TimeStamp"}
    ]
    flows = design.part_def("Timestamp")["flows"]
    assert {"from": "sendTimestampTo1.time", "to": "timestamp1.time"} in flows
    assert (
        design.refused(
            "add_part_action", **{"def": "Timestamp"}, action="SendTimestamp"
        )
        == "exists"
    )  # a second one needs its own name


def test_refusals_change_nothing(design):
    design.run("add_part_action", **{"def": "Timestamp", "action": "EnableCounter"})
    before = copy.deepcopy(design.docs)
    line = {"def": "Timestamp", "perform": "enableCounter", "port": "csr"}
    assert (
        design.refused("add_action_line", **line, direction="out", portItem="write")
        == "direction"
    )
    assert (
        design.refused("add_action_line", **line, direction="in", portItem="nope")
        == "not_found"
    )
    assert design.docs == before


def test_an_item_a_flow_uses_stays_on_its_interface(design):
    design.run("add_part_action", **{"def": "Timestamp", "action": "SendTimestamp"})
    design.run(
        "add_action_line",
        **{"def": "Timestamp"},
        perform="sendTimestamp",
        direction="out",
        port="timestamp0",
        portItem="time",
    )
    assert (
        design.refused("set_interface_items", **{"def": "TimeStampSink"}, items=[])
        == "in_use"
    )


def test_the_design_reads_back_valid_and_prints_items_and_flows(design, tmp_path):
    test_one_action_def_on_two_ports_is_two_perform_usages(design)
    design.save()
    report = action_report([design.folder], "Timestamp")
    assert [action.name for action in report.actions] == [
        "sendTimestampTo0",
        "sendTimestampTo1",
    ]
    assert not report.problems
    out = tmp_path / "sysml"
    assert sysml.main(["--path", str(design.folder), "--out", str(out)]) == 0
    text = "\n".join(path.read_text() for path in out.glob("*.sysml"))
    assert "out item time : TimeStamp;" in text
    assert "flow from sendTimestampTo1.time to timestamp1.time;" in text
    assert "in item write : RegisterWrite;" in text  # Axi4LiteSubordinate


def test_an_item_def_is_made_on_its_own_then_picked_for_an_interface(design):
    design.run("add_item_def", top=TOP, name="Heartbeat", doc="one pulse a second")
    made = design.model.item_defs["Heartbeat"]
    assert made[2] == {"name": "Heartbeat", "doc": "one pulse a second"}
    assert made[0].endswith("_interfaces.json")  # next to the interfaces
    assert design.refused("add_item_def", top=TOP, name="Heartbeat") == "exists"
    assert design.refused("add_item_def", top=TOP, name="Time") == "exists"
    assert design.refused("add_item_def", top=TOP, name="no good") == "bad_name"
    design.run(
        "set_interface_items",
        **{"def": "TimeStampSink"},  # the mirror's side: saved swapped
        items=[
            {"name": "time", "direction": "in", "type": "TimeStamp"},
            {"name": "heartbeat", "direction": "in", "type": "Heartbeat"},
        ],
    )
    assert design.model.port_defs["TimeStampSource"][2]["items"][1] == {
        "name": "heartbeat",
        "direction": "out",
        "type": "Heartbeat",
    }


def test_the_designs_item_def_is_deleted_once_nothing_is_typed_by_it(design):
    design.run("add_item_def", top=TOP, name="Heartbeat")
    design.run(
        "set_interface_items",
        **{"def": "TimeStampSource"},
        items=[
            {"name": "time", "direction": "out", "type": "TimeStamp"},
            {"name": "heartbeat", "direction": "out", "type": "Heartbeat"},
        ],
    )
    before = copy.deepcopy(design.docs)
    assert design.refused("delete_item_def", name="Heartbeat") == "in_use"
    assert design.refused("delete_item_def", name="RegisterWrite") == "library"
    assert design.docs == before
    design.run(
        "set_interface_items",
        **{"def": "TimeStampSource"},
        items=[{"name": "time", "direction": "out", "type": "TimeStamp"}],
    )
    design.run("delete_item_def", name="Heartbeat")
    assert "Heartbeat" not in design.model.item_defs
    design.save()
    assert "Heartbeat" not in Design(design.folder).model.item_defs


def test_the_designs_interface_is_deleted_with_its_mirror_once_no_port_uses_it(design):
    design.run(
        "add_interface",
        top=TOP,
        family="Time",
        driver="PulseOut",
        mirror="PulseIn",
        signals=[{"name": "pulse", "direction": "out", "type": "Logic"}],
    )
    design.run("add_port", **{"def": "Timestamp", "name": "pps", "type": "PulseIn"})
    before = copy.deepcopy(design.docs)
    assert design.refused("delete_interface", name="PulseOut") == "in_use"
    assert design.refused("delete_interface", name="Axi4LiteManager") == "library"
    assert design.docs == before
    design.run("delete_port", **{"def": "Timestamp", "port": "pps"})
    design.run("delete_interface", name="PulseIn")
    assert "PulseOut" not in design.model.port_defs
    assert "PulseIn" not in design.model.port_defs
    assert "Time" in design.model.port_defs  # the family stays
    design.save()
    assert "PulseOut" not in Design(design.folder).model.port_defs


def test_an_action_defs_group_is_deleted_its_performs_then_the_def(design):
    test_one_action_def_on_two_ports_is_two_perform_usages(design)
    design.run("delete_part_action_def", **{"def": "Timestamp"}, action="SendTimestamp")
    timestamp = design.part_def("Timestamp")
    assert "performs" not in timestamp
    assert not any(
        "sendTimestamp" in flow["from"] for flow in timestamp.get("flows", [])
    )
    assert "SendTimestamp" not in design.model.action_defs
    assert (
        design.refused(
            "delete_part_action_def", **{"def": "Timestamp"}, action="SendTimestamp"
        )
        == "not_found"
    )


def test_a_step_is_set_to_another_perform_usage_of_its_part(design):
    test_one_action_def_on_two_ports_is_two_perform_usages(design)
    design.run("add_part_action", **{"def": "Timestamp"}, action="EnableCounter")
    design.run("add_action", sheet=TOP, name="Software reads time")
    scenario = design.part_def(TOP)["performs"][-1]["name"]
    design.run(
        "add_step",
        sheet=TOP,
        perform=scenario,
        name="send",
        part="timestamp",
        action="SendTimestamp",
        performedAs="sendTimestampTo0",
    )
    step = {"sheet": TOP, "perform": scenario, "step": "send"}
    design.run("set_step_perform", **step, performedAs="sendTimestampTo1")
    allocations = design.part_def(TOP)["allocations"]
    assert allocations[-1]["to"] == "timestamp.sendTimestampTo1"
    design.run("set_step_perform", **step, performedAs="enableCounter")
    action = design.model.action_defs[
        design.model.part_def(TOP)[2]["performs"][-1]["type"]
    ]
    assert action[2]["actions"] == [
        {"name": "send", "type": "Timestamp::EnableCounter"}
    ]
    assert design.part_def(TOP)["allocations"][-1]["to"] == "timestamp.enableCounter"
    assert design.refused("set_step_perform", **step, performedAs="nope") == "not_found"


def test_a_walk_can_start_at_a_part(design):
    """The PS starts a register write: the first step is fed by nothing."""
    test_one_action_def_on_two_ports_is_two_perform_usages(design)
    design.run("add_action", sheet=TOP, name="Time goes out")
    scenario = design.part_def(TOP)["performs"][-1]["name"]
    design.run(
        "walk_step",
        sheet=TOP,
        perform=scenario,
        **{"from": {"step": None, "port": None}},
        at={"part": "timestamp", "port": None},
        action="SendTimestamp",
        exit="timestamp1",
        performedAs="sendTimestampTo1",
    )
    action = design.model.action_defs[design.part_def(TOP)["performs"][-1]["type"]]
    assert action[2]["actions"] == [
        {"name": "sendTimestampTo1", "type": "Timestamp::SendTimestamp"}  # its perform
    ]
    assert design.part_def(TOP)["allocations"][-1] == {
        "from": f"{scenario}.sendTimestampTo1",
        "to": "timestamp.sendTimestampTo1",
    }


def test_a_step_in_a_filed_scenario_adds_no_import_to_its_group(design):
    """A group (a package inside the file's package) has no imports: the
    step's action def is visible from the file's package."""
    test_one_action_def_on_two_ports_is_two_perform_usages(design)
    design.run("add_action_group", sheet=TOP, parent=[], name="Time")
    design.run("add_action", sheet=TOP, name="Time goes out", group=["Time"])
    scenario = design.part_def(TOP)["performs"][-1]["name"]
    design.run(
        "add_step",
        sheet=TOP,
        perform=scenario,
        name="send",
        part="timestamp",
        action="SendTimestamp",
        performedAs="sendTimestampTo0",
    )
    top_package = design.model.part_defs[TOP][1]
    assert all("imports" not in group for group in top_package.get("packages", []))
    design.save()
    Design(design.folder)  # reads back valid


def test_an_interfaces_signals_and_settings_are_set_from_either_role(design):
    timestamp = {"name": "time", "direction": "out", "width": 48}
    rate = {"name": "rate_hz", "type": "Integer", "default": 1000}
    design.run(
        "set_interface_attributes",
        **{"def": "TimeStampSource"},
        signals=[timestamp, {"name": "valid", "direction": "out"}],
        settings=[rate],
    )
    attributes = design.model.port_defs["TimeStampSource"][2]["attributes"]
    assert attributes == [
        {"name": "rate_hz", "type": "Integer", "default": 1000},
        {
            "name": "time",
            "direction": "out",
            "type": "LogicVector",
            "redefines": {"width": 48},
        },
        {"name": "valid", "direction": "out", "type": "Logic"},
    ]
    design.run(  # from the mirror's side: saved swapped on the driving role
        "set_interface_attributes",
        **{"def": "TimeStampSink"},
        signals=[{"name": "time", "direction": "in", "width": 48}],
        settings=[rate],
    )
    time = design.model.port_defs["TimeStampSource"][2]["attributes"][1]
    assert time["direction"] == "out"
    design.run(
        "set_port_properties",
        **{"def": "Timestamp", "port": "timestamp0"},
        settings={"rate_hz": 500},
    )
    before = copy.deepcopy(design.docs)
    kept_signal = [{"name": "time", "direction": "out", "width": 48}]
    assert (
        design.refused(
            "set_interface_attributes",
            **{"def": "TimeStampSource"},
            signals=kept_signal,
        )
        == "in_use"
    )  # timestamp0 sets rate_hz
    assert (
        design.refused(
            "set_interface_attributes",
            **{"def": "Axi4LiteManager"},
            signals=kept_signal,
        )
        == "library"
    )
    assert design.docs == before


def test_a_specialized_interface_inherits_signals_settings_and_items(design, tmp_path):
    """ReceiverUartTX :> UartTX: the same wires and settings, plus its own item."""
    design.run(
        "add_interface",
        top=TOP,
        family="Serial",
        driver="UartTX",
        mirror="UartRX",
        signals=[{"name": "data", "direction": "out"}],
        settings=[{"name": "baud", "type": "Integer", "default": 9600}],
    )
    design.run("add_item_def", top=TOP, name="ReceiverMessage")
    design.run(
        "specialize_interface",
        top=TOP,
        **{"def": "UartRX"},  # either role of the general one
        driver="ReceiverUartTX",
        mirror="ReceiverUartRX",
    )
    design.run(
        "set_interface_items",
        **{"def": "ReceiverUartRX"},
        items=[
            {"name": "receiverMessage", "direction": "in", "type": "ReceiverMessage"}
        ],
    )
    assert design.model.port_defs["ReceiverUartTX"][2]["specializes"] == ["UartTX"]
    design.run(
        "add_port", **{"def": "Timestamp", "name": "rcvr", "type": "ReceiverUartRX"}
    )
    design.run(
        "set_port_properties",
        **{"def": "Timestamp", "port": "rcvr"},
        settings={"baud": 100000},  # an inherited setting
    )
    # its own attributes can change without losing the inherited value
    design.run("set_interface_attributes", **{"def": "ReceiverUartTX"}, signals=[])
    design.save()
    out = tmp_path / "sysml"
    assert sysml.main(["--path", str(design.folder), "--out", str(out)]) == 0
    text = "\n".join(path.read_text() for path in out.glob("*.sysml"))
    assert "port def ReceiverUartTX :> UartTX {" in text
    assert "port def ReceiverUartRX :> UartRX {" in text
    assert "in item receiverMessage : ReceiverMessage;" in text
    from hdl_architect.core.model import load_ir

    fpga = load_ir([design.folder], TOP)
    timestamp = next(i for i in fpga.walk() if i.definition == "Timestamp")
    rcvr = next(port for port in timestamp.ports if port.name == "rcvr")
    assert [(s.name, s.direction) for s in rcvr.signals] == [("data", "in")]
    assert rcvr.params["baud"] == 100000


def test_an_action_def_is_made_alone_then_performed_and_never_inside_itself(design):
    design.run("add_action_def", **{"def": "Timestamp"}, name="WriteCounter")
    assert "WriteCounter" in design.model.action_defs
    assert "performs" not in design.part_def("Timestamp")
    design.run(
        "add_action_item",
        action="WriteCounter",
        name="write",
        direction="in",
        type="RegisterWrite",
    )
    design.run("add_part_action", **{"def": "Timestamp"}, action="WriteCounter")
    assert (
        design.refused("delete_action_def", name="WriteCounter") == "in_use"
    )  # performed
    # an action cannot be a step of itself, nor of something inside it
    design.run("add_action", sheet=TOP, name="Write the counter")
    scenario = design.part_def(TOP)["performs"][-1]
    before = copy.deepcopy(design.docs)
    assert (
        design.refused(
            "add_step",
            sheet=TOP,
            perform=scenario["name"],
            name="again",
            part="timestamp",
            action=scenario["type"],
        )
        == "inside_itself"
    )
    assert design.docs == before
    design.run("add_action_def", **{"def": "Timestamp"}, name="Spare")
    design.run("delete_action_def", name="Spare")
    assert "Spare" not in design.model.action_defs


# An item def both the library and the design have, that nothing in the
# library refers to (as the drone's SpiRead was before 2026-12-07, when the
# library's SPI port def got `read : SpiRead`: since then a design's own
# SpiRead would make that reference ambiguous, decision 17).
NAMESAKE = "SpiFlush"


def designs_own(design, name: str) -> dict:
    """Give the library an item def `name` nothing refers to, and the design
    an item def of its own named like it."""
    _, library_package, _ = design.model.item_defs["SpiWrite"]
    library_package["itemDefs"].append({"name": name})
    file, package, _ = design.model.item_defs["TimeStamp"]
    item_def = {"name": name}
    package["itemDefs"].append(item_def)
    design.model.reindex()
    return item_def


def test_the_designs_item_def_named_like_the_librarys_is_deleted_by_its_qualified_name(
    design,
):
    designs_own(design, NAMESAKE)
    qualified = design.model.qualified_of(designs_own_def(design, NAMESAKE))
    assert design.refused("delete_item_def", name=NAMESAKE) == "ambiguous"
    design.run("delete_item_def", name=qualified)
    assert "library" in str(design.model.item_defs[NAMESAKE][0])


def test_the_librarys_users_do_not_hold_the_designs_namesake(design):
    designs_own(design, NAMESAKE)
    qualified = design.model.qualified_of(designs_own_def(design, NAMESAKE))
    source = design.model.port_defs["TimeStampSource"][2]
    source["items"].append(
        {"name": "read", "direction": "out", "type": f"PortDefs::{NAMESAKE}"}
    )
    design.run("delete_item_def", name=qualified)
    assert "library" in str(design.model.item_defs[NAMESAKE][0])


def test_a_description_goes_to_the_definition_its_qualified_name_means(design):
    designs_own(design, NAMESAKE)
    own = designs_own_def(design, NAMESAKE)
    assert design.refused("set_doc", **{"def": NAMESAKE}, text="x") == "ambiguous"
    design.run("set_doc", **{"def": design.model.qualified_of(own)}, text="Mine.")
    assert own["doc"] == "Mine."
    assert design.model.item_defs[f"PortDefs::{NAMESAKE}"][2].get("doc") != "Mine."


def designs_own_def(design, name: str) -> dict:
    """The design's item def `name` (not the library's)."""
    _, package, _ = design.model.item_defs["TimeStamp"]
    return next(each for each in package["itemDefs"] if each["name"] == name)


def test_a_new_item_def_may_be_a_kind_of_another(design):
    design.run("add_item_def", top=TOP, name="SpiBurstWrite", specializes="SpiWrite")
    file, package, made = design.model.item_defs["SpiBurstWrite"]
    assert made == {"name": "SpiBurstWrite", "specializes": ["SpiWrite"]}
    assert {"name": "PortDefs::*"} in package["imports"]  # it sees SpiWrite
    assert action_ops.travels_as(
        design.model, {"type": "SpiBurstWrite"}, {"type": "SpiTransfer"}
    )
    refusal = design.refused(
        "add_item_def", top=TOP, name="Other", specializes="NoSuchItem"
    )
    assert refusal == "not_found"
    assert "Other" not in design.model.item_defs


def test_an_item_def_that_belongs_to_a_block_goes_next_to_it(design):
    """`top` an IP's part def: the item def is in its own interfaces package."""
    design.run("add_item_def", top="Timestamp", name="StampRequest")
    file, package, _ = design.model.item_defs["StampRequest"]
    assert package["name"] == "TimestampInterfaces"
    top_file = design.model.part_def("Timestamp")[0]
    assert file.rsplit("/", 1)[0] == top_file.rsplit("/", 1)[0]


def test_a_reset_carries_its_assertion_and_deassertion(design):
    """The button LED trial (2026-12-20): a reset synchronizer's action
    could not use its reset ports, which carried no item ("port rst carries
    no item rst"), so a reset could not be in a scenario."""
    carried = interface_items(ops_port_defs(design.model), "ResetIn")
    assert [(item["name"], item["direction"]) for item in carried] == [
        ("assertion", "in"),
        ("deassertion", "in"),
    ]
    design.run("add_part_def", top=TOP, name="ResetSync", kind="Rtl")
    for name, port_def in (("rst_in", "ResetIn"), ("rst_out", "ResetOut")):
        design.run("add_port", **{"def": "ResetSync", "name": name, "type": port_def})
    design.run("add_action_def", **{"def": "ResetSync", "name": "SyncReset"})
    for name, direction in (("applied", "in"), ("synced", "out")):
        design.run(
            "add_action_item",
            action="SyncReset",
            name=name,
            direction=direction,
            type="Assert",
        )
    ports = {
        "applied": {"port": "rst_in", "portItem": "assertion"},
        "synced": {"port": "rst_out", "portItem": "assertion"},
    }
    design.run(
        "add_part_action",
        **{"def": "ResetSync", "action": "SyncReset", "ports": ports},
    )
    assert [p["type"] for p in design.part_def("ResetSync")["performs"]] == [
        "SyncReset"
    ]

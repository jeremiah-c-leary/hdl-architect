"""Groups of actions (core.action_groups): the sheet's scenarios filed in a
tree of packages inside the file's package (schema 0.12), as HA 2's Actions
window does it. On a scratch copy of the Wi-Fi fixture, with three new
scenarios the FPGA performs (their action defs in the FPGA's own file)."""

import copy

from hdl_architect import cli
from hdl_architect.generators import sysml

from test_action_links import TOP, Session, wifi

_ = wifi  # a fixture, used by name

FPGA_PACKAGE = "WifiPacketRouterFpgaSys"
SCENARIOS = ["Software_arms_motors", "Software_enables_buzzer", "PPS_asserts"]


def with_scenarios(wifi) -> Session:
    session = Session(wifi)
    for action in SCENARIOS:  # scenarios: package-level, so they can be filed
        session.run("add_action", sheet=TOP, name=action.replace("_", " "))
    return session


def fpga_package(session: Session) -> dict:
    return session.model.part_defs[TOP][1]


def fpga_doc(session: Session) -> dict:
    return session.docs[session.model.part_defs[TOP][0]]


def outline(package: dict) -> list:
    """The tree as [name, [action defs], [inner groups...]]."""
    return [
        package["name"],
        [d["name"] for d in package.get("actionDefs", [])],
        [outline(inner) for inner in package.get("packages", [])],
    ]


def grouped(wifi) -> Session:
    """1.0 Status and control, 1.1 External indicators (the buzzer in it),
    2.0 Timing (PPS in it); the motors not grouped."""
    session = with_scenarios(wifi)
    session.run("add_action_group", sheet=TOP, parent=[], name="Status and control")
    session.run(
        "add_action_group",
        sheet=TOP,
        parent=["Status and control"],
        name="External indicators",
    )
    session.run("add_action_group", sheet=TOP, parent=[], name="Timing")
    session.run(
        "file_action",
        sheet=TOP,
        perform="software_enables_buzzer",
        group=["Status and control", "External indicators"],
    )
    session.run("file_action", sheet=TOP, perform="pPS_asserts", group=["Timing"])
    return session


def test_groups_are_packages_and_filing_moves_the_action_def(wifi):
    session = grouped(wifi)
    assert outline(fpga_package(session)) == [
        FPGA_PACKAGE,
        ["Software_arms_motors"],
        [
            [
                "Status and control",
                [],
                [["External indicators", ["Software_enables_buzzer"], []]],
            ],
            ["Timing", ["PPS_asserts"], []],
        ],
    ]
    assert fpga_doc(session)["schemaVersion"] == "0.12"
    performs = [p["name"] for p in session.part_def(TOP)["performs"]]
    assert "software_enables_buzzer" in performs  # the perform stays on the FPGA


def test_the_grouped_model_reads_back_valid_and_prints_qualified(wifi, tmp_path):
    session = grouped(wifi)
    session.report()  # writes the files: each is validated, and loads
    out = tmp_path / "sysml"
    status = sysml.main(["--path", str(wifi), "--out", str(out)])
    assert status == 0
    text = (out / f"{FPGA_PACKAGE}.sysml").read_text(encoding="utf-8")
    assert "    package 'Status and control' {" in text
    assert "        package 'External indicators' {" in text
    assert "            action def Software_enables_buzzer;" in text
    assert (
        "perform action software_enables_buzzer : WifiPacketRouterFpgaSys::"
        "'Status and control'::'External indicators'::Software_enables_buzzer;"
    ) in text


def test_an_index_places_an_action_among_the_sheets_actions_there(wifi):
    session = with_scenarios(wifi)
    session.run("add_action_group", sheet=TOP, parent=[], name="All")
    for perform in ("software_arms_motors", "pPS_asserts"):
        session.run("file_action", sheet=TOP, perform=perform, group=["All"])
    session.run(
        "file_action",
        sheet=TOP,
        perform="software_enables_buzzer",
        group=["All"],
        index=1,
    )
    all_group = fpga_package(session)["packages"][0]
    assert [d["name"] for d in all_group["actionDefs"]] == [
        "Software_arms_motors",
        "Software_enables_buzzer",
        "PPS_asserts",
    ]


def test_deleting_a_group_moves_what_it_holds_up_a_level(wifi):
    session = grouped(wifi)
    session.run("delete_action_group", sheet=TOP, group=["Status and control"])
    assert outline(fpga_package(session)) == [
        FPGA_PACKAGE,
        ["Software_arms_motors"],
        [
            ["External indicators", ["Software_enables_buzzer"], []],
            ["Timing", ["PPS_asserts"], []],
        ],
    ]


def test_tab_and_shift_tab_move_a_group_in_and_out_a_level(wifi):
    session = grouped(wifi)
    moved = session.run(
        "move_action_group",
        sheet=TOP,
        group=["Timing"],
        parent=["Status and control"],
        index=0,
    )
    assert moved.data == {"group": ["Status and control", "Timing"]}
    inner = fpga_package(session)["packages"][0]["packages"]
    assert [g["name"] for g in inner] == ["Timing", "External indicators"]
    session.run(
        "move_action_group",
        sheet=TOP,
        group=["Status and control", "Timing"],
        parent=[],
    )
    assert [g["name"] for g in fpga_package(session)["packages"]] == [
        "Status and control",
        "Timing",
    ]


def test_refusals_change_nothing(wifi):
    session = grouped(wifi)
    before = copy.deepcopy(session.docs)
    into_itself = session.refused(
        "move_action_group",
        sheet=TOP,
        group=["Status and control"],
        parent=["Status and control", "External indicators"],
    )
    assert into_itself == "bad_request"
    twice = session.refused("add_action_group", sheet=TOP, parent=[], name="Timing")
    assert twice == "exists"
    quoted = session.refused("add_action_group", sheet=TOP, parent=[], name="It's")
    assert quoted == "bad_name"
    other_file = session.refused(
        "file_action", sheet=TOP, perform="readTemperature", group=["Timing"]
    )
    assert other_file == "other_file"
    assert session.docs == before


def test_properties_rename_the_action_def_describe_and_file_it(wifi):
    session = grouped(wifi)
    result = session.run(
        "set_action_properties",
        sheet=TOP,
        perform="software_enables_buzzer",
        name="Software sounds the buzzer",
        doc="When software sets the buzzer bit\nThen the buzzer sounds",
        group=["Timing"],
    )
    assert result.data == {"action": "Software_sounds_the_buzzer"}
    timing = fpga_package(session)["packages"][1]
    assert timing["actionDefs"][-1] == {
        "name": "Software_sounds_the_buzzer",
        "doc": "When software sets the buzzer bit\nThen the buzzer sounds",
    }
    perform = next(
        p
        for p in session.part_def(TOP)["performs"]
        if p["name"] == "software_enables_buzzer"
    )
    assert perform["type"] == "Software_sounds_the_buzzer"


def test_a_new_action_from_its_readable_name_in_a_group(wifi):
    session = grouped(wifi)
    result = session.run(
        "add_action", sheet=TOP, name="Software checks telemetry", group=["Timing"]
    )
    assert result.data == {"perform": "software_checks_telemetry"}
    timing = fpga_package(session)["packages"][1]
    assert [d["name"] for d in timing["actionDefs"]] == [
        "PPS_asserts",
        "Software_checks_telemetry",
    ]
    assert "Software_checks_telemetry" not in [
        d["name"] for d in fpga_package(session).get("actionDefs", [])
    ]
    assert session.refused("add_action", sheet=TOP, name="1 2 3") == "bad_name"


def test_deleting_an_action_deletes_its_def_unless_used_elsewhere(wifi):
    session = grouped(wifi)
    result = session.run("delete_action", sheet=TOP, perform="pPS_asserts")
    assert "Deleted action def PPS_asserts." in result.notes
    assert "PPS_asserts" not in session.model.action_defs
    timing = fpga_package(session)["packages"][1]
    assert timing == {"name": "Timing"}  # an empty group stays
    session.run("add_perform", **{"def": TOP, "action": "ReceiveFrame"})
    kept = session.run("delete_action", sheet=TOP, perform="receiveFrame")
    assert "ReceiveFrame is used elsewhere: kept." in kept.notes  # Ethernet's
    assert "ReceiveFrame" in session.model.action_defs


def test_ha_op_takes_a_group_as_json(wifi):
    path = ["--path", str(wifi)]
    assert (
        cli.main(
            [
                "op",
                "add_action_group",
                f"sheet={TOP}",
                "parent=[]",
                "name=Timing",
                *path,
            ]
        )
        == 0
    )
    group = '["Timing"]'
    assert (
        cli.main(
            [
                "op",
                "rename_action_group",
                f"sheet={TOP}",
                f"group={group}",
                "name=Time",
                *path,
            ]
        )
        == 0
    )
    session = Session(wifi)
    assert [g["name"] for g in fpga_package(session)["packages"]] == ["Time"]

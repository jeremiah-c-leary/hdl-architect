"""Groups of actions (core.action_groups): the sheet's scenarios filed in a
tree of packages inside the sheet's own package, `<sheet>Scenarios`, in the
file's package (schema 0.12), as HA 2's Scenarios window does it. On a
scratch copy of the Wi-Fi fixture, with three new scenarios the FPGA
performs (their action defs in the FPGA's own file)."""

import copy

from hdl_architect import cli
from hdl_architect.generators import sysml

from test_action_links import TOP, Session, wifi

_ = wifi  # a fixture, used by name

FPGA_PACKAGE = "WifiPacketRouterFpgaSys"
SHEET_PACKAGE = "WifiPacketRouterFpgaScenarios"
SUBSYSTEM = "CLKRSTCTRL"  # a second sheet, in the FPGA's file
SCENARIOS = ["Software_arms_motors", "Software_enables_buzzer", "PPS_asserts"]


def with_scenarios(wifi) -> Session:
    session = Session(wifi)
    for action in SCENARIOS:  # scenarios: package-level, so they can be filed
        session.run("add_action", sheet=TOP, name=action.replace("_", " "))
    return session


def fpga_package(session: Session) -> dict:
    return session.model.part_defs[TOP][1]


def sheet_groups(session: Session, sheet: str = TOP) -> dict | None:
    """The sheet's own package for its groups, in the file's package."""
    name = f"{sheet}Scenarios"
    packages = fpga_package(session).get("packages", [])
    return next((each for each in packages if each["name"] == name), None)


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
    assert outline(sheet_groups(session)) == [
        SHEET_PACKAGE,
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
    assert f"    package {SHEET_PACKAGE} {{" in text
    assert "        package 'Status and control' {" in text
    assert "            package 'External indicators' {" in text
    assert "                action def Software_enables_buzzer;" in text
    assert (
        "perform action software_enables_buzzer : WifiPacketRouterFpgaSys::"
        f"{SHEET_PACKAGE}::'Status and control'::'External indicators'::"
        "Software_enables_buzzer;"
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
    all_group = sheet_groups(session)["packages"][0]
    assert [d["name"] for d in all_group["actionDefs"]] == [
        "Software_arms_motors",
        "Software_enables_buzzer",
        "PPS_asserts",
    ]


def test_deleting_a_group_deletes_everything_under_it(wifi):
    """The user, 2026-12-12: its groups and the scenarios filed in them go;
    a scenario's action def something else performs stays, a level up."""
    session = grouped(wifi)
    session.run("add_action", sheet=TOP, name="Shared check", group=["Timing"])
    session.run("add_perform", **{"def": SUBSYSTEM, "action": "Shared_check"})
    result = session.run("delete_action_group", sheet=TOP, group=["Status and control"])
    assert "Deleted group Status and control and 1 action def(s) in it." in (
        result.notes
    )
    assert "Software_enables_buzzer" not in session.model.action_defs
    performs = [p["name"] for p in session.part_def(TOP)["performs"]]
    assert "software_enables_buzzer" not in performs
    kept = session.run("delete_action_group", sheet=TOP, group=["Timing"])
    assert "Shared_check is used elsewhere: kept, a level up." in kept.notes
    assert outline(sheet_groups(session)) == [
        SHEET_PACKAGE,
        ["Software_arms_motors", "Shared_check"],
        [],
    ]
    assert "shared_check" not in [
        p["name"] for p in session.part_def(TOP)["performs"]
    ], "the FPGA no longer performs it; CLKRSTCTRL still does"
    session.report()  # the files still load and validate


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
    inner = sheet_groups(session)["packages"][0]["packages"]
    assert [g["name"] for g in inner] == ["Timing", "External indicators"]
    session.run(
        "move_action_group",
        sheet=TOP,
        group=["Status and control", "Timing"],
        parent=[],
    )
    assert [g["name"] for g in sheet_groups(session)["packages"]] == [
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
    timing = sheet_groups(session)["packages"][1]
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


def test_group_properties_describe_and_rename_a_group(wifi):
    """A group's description is its package's doc (SDD 4.2 prints it under
    the group's heading); empty removes it."""
    session = grouped(wifi)
    result = session.run(
        "set_action_group_properties",
        sheet=TOP,
        group=["Status and control", "External indicators"],
        name="Indicators",
        doc="  The LEDs and the buzzer.  \n  Each set by software.",
    )
    assert result.data == {"group": ["Status and control", "Indicators"]}
    inner = sheet_groups(session)["packages"][0]["packages"][0]
    assert inner["name"] == "Indicators"
    assert inner["doc"] == "The LEDs and the buzzer.\nEach set by software."
    text = "\n".join(sysml.package(fpga_package(session))[0])
    assert "doc /* The LEDs and the buzzer." in text
    path = ["Status and control", "Indicators"]
    session.run("set_action_group_properties", sheet=TOP, group=path, doc="")
    assert "doc" not in sheet_groups(session)["packages"][0]["packages"][0]


def test_a_new_action_from_its_readable_name_in_a_group(wifi):
    session = grouped(wifi)
    result = session.run(
        "add_action", sheet=TOP, name="Software checks telemetry", group=["Timing"]
    )
    assert result.data == {"perform": "software_checks_telemetry"}
    timing = sheet_groups(session)["packages"][1]
    assert [d["name"] for d in timing["actionDefs"]] == [
        "PPS_asserts",
        "Software_checks_telemetry",
    ]
    for unfiled in (fpga_package(session), sheet_groups(session)):
        assert "Software_checks_telemetry" not in [
            d["name"] for d in unfiled.get("actionDefs", [])
        ]
    assert session.refused("add_action", sheet=TOP, name="1 2 3") == "bad_name"


def test_deleting_an_action_deletes_its_def_unless_used_elsewhere(wifi):
    session = grouped(wifi)
    result = session.run("delete_action", sheet=TOP, perform="pPS_asserts")
    assert "Deleted action def PPS_asserts." in result.notes
    assert "PPS_asserts" not in session.model.action_defs
    timing = sheet_groups(session)["packages"][1]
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
    assert [g["name"] for g in sheet_groups(session)["packages"]] == ["Time"]


def test_each_sheet_files_in_its_own_package(wifi):
    """The user, 2026-12-12: a subsystem in the FPGA's file does not see the
    FPGA's groups; each sheet has its own outline."""
    session = grouped(wifi)
    assert sheet_groups(session, SUBSYSTEM) is None
    session.run("add_action", sheet=SUBSYSTEM, name="Reset is released")
    session.run("add_action_group", sheet=SUBSYSTEM, parent=[], name="Timing")
    session.run(
        "file_action", sheet=SUBSYSTEM, perform="reset_is_released", group=["Timing"]
    )
    assert outline(sheet_groups(session, SUBSYSTEM)) == [
        f"{SUBSYSTEM}Scenarios",
        [],
        [["Timing", ["Reset_is_released"], []]],
    ]
    fpga_timing = sheet_groups(session)["packages"][1]
    assert fpga_timing == {"name": "Timing", "actionDefs": [{"name": "PPS_asserts"}]}
    session.report()  # both sheets' packages load and validate


def test_a_sheet_copies_another_sheets_groups_once_empty(wifi):
    session = grouped(wifi)
    empty = session.refused("copy_action_groups", sheet=SUBSYSTEM, source="Processing")
    assert empty == "no_groups"
    copied = session.run("copy_action_groups", sheet=SUBSYSTEM, source=TOP)
    assert copied.notes == [f"Copied {TOP}'s groups to {SUBSYSTEM}."]
    assert outline(sheet_groups(session, SUBSYSTEM)) == [
        f"{SUBSYSTEM}Scenarios",
        [],
        [
            ["Status and control", [], [["External indicators", [], []]]],
            ["Timing", [], []],
        ],
    ]
    session.run("delete_action_group", sheet=SUBSYSTEM, group=["Timing"])
    assert [g["name"] for g in sheet_groups(session)["packages"]] == [
        "Status and control",
        "Timing",
    ], "the FPGA's own are untouched"
    before = copy.deepcopy(session.docs)
    again = session.refused("copy_action_groups", sheet=SUBSYSTEM, source=TOP)
    assert again == "has_groups"
    assert session.docs == before


def test_groups_shared_by_the_file_become_one_sheets_own(wifi):
    """Groups made before each sheet had a package of its own sit straight
    in the file's package; the sheet that takes them files in them."""
    session = grouped(wifi)
    own = sheet_groups(session)
    fpga_package(session)["packages"].remove(own)
    fpga_package(session)["packages"].extend(own["packages"])  # as it was
    fpga_package(session).setdefault("actionDefs", []).extend(own["actionDefs"])
    session.model.reindex()
    taken = session.run("take_shared_groups", sheet=TOP)
    assert taken.notes == [f"{TOP} now files in: Status and control, Timing."]
    assert [g["name"] for g in fpga_package(session)["packages"]] == [SHEET_PACKAGE]
    assert outline(sheet_groups(session))[2][1] == ["Timing", ["PPS_asserts"], []]
    assert session.refused("take_shared_groups", sheet=TOP) == "no_groups"

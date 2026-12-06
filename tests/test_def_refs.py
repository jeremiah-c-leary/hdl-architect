"""rename_def and move_def (core/def_refs.py): only the references that mean
the definition change, a name made ambiguous elsewhere is qualified there,
and a move adds the imports the new place needs (the user, 2026-12-05)."""

from __future__ import annotations

import pytest

from hdl_architect.core import ops


def package_file(sysml_package: dict) -> dict:
    return {"schemaVersion": "0.14", "package": sysml_package}


def crossbar(name: str) -> dict:
    """An IP that owns its ForwardRead (which carries a Beat) and performs it."""
    forward = {
        "name": "ForwardRead",
        "parameters": [{"name": "beat", "direction": "in", "type": "Beat"}],
    }
    part_def = {
        "name": name,
        "actionDefs": [forward],
        "performs": [{"name": "fwd", "type": "ForwardRead"}],
    }
    return package_file({"name": f"{name}Ip", "partDefs": [part_def]})


@pytest.fixture
def model():
    """Two IPs, each owning a ForwardRead; the design's Beat and its users."""
    docs = {
        "ip/m2/xbar_m2.json": crossbar("XbarM2"),
        "ip/m3/xbar_m3.json": crossbar("XbarM3"),
        "library/port_defs.json": package_file(
            {"name": "PortDefs", "itemDefs": [{"name": "Transfer"}]}
        ),
        "design/items.json": package_file(
            {
                "name": "Design",
                "imports": [{"name": "PortDefs::*"}],
                "itemDefs": [
                    {"name": "Beat", "specializes": ["Transfer"]},
                    {"name": "Stamp"},
                ],
                "portDefs": [
                    {"name": "BeatOut", "items": [{"name": "beat", "type": "Beat"}]},
                    {"name": "BeatIn", "conjugateOf": "BeatOut"},
                ],
            }
        ),
        "design/top.json": package_file(
            {
                "name": "Top",
                "imports": [{"name": "Design::*"}],
                "partDefs": [
                    {
                        "name": "Fpga",
                        "ports": [{"name": "out", "type": "BeatOut"}],
                        "parts": [{"name": "m2", "type": "XbarM2"}],
                    }
                ],
            }
        ),
    }
    return ops.Model(docs)


def run(model, operation: str, **args) -> ops.Result:
    return ops.run(model, operation, args)


def refused(model, operation: str, **args) -> str:
    with pytest.raises(ops.OpError) as refusal:
        run(model, operation, **args)
    return refusal.value.code


def part_def(model, name: str) -> dict:
    return model.part_def(name)[2]


# ---------------------------------------------------------------- rename


def test_renaming_one_ips_forward_read_leaves_the_others_alone(model):
    run(model, "rename_def", old="XbarM3Ip::XbarM3::ForwardRead", new="ReadThrough")
    assert part_def(model, "XbarM3")["performs"][0]["type"] == "ReadThrough"
    assert part_def(model, "XbarM3")["actionDefs"][0]["name"] == "ReadThrough"
    assert part_def(model, "XbarM2")["performs"][0]["type"] == "ForwardRead"
    assert part_def(model, "XbarM2")["actionDefs"][0]["name"] == "ForwardRead"


def test_a_rename_reaches_the_action_defs_a_part_def_owns(model):
    result = run(model, "rename_def", old="Beat", new="Pulse")
    for name in ("XbarM2", "XbarM3"):
        owned = part_def(model, name)["actionDefs"][0]
        assert owned["parameters"][0]["type"] == "Pulse"
    assert model.port_defs["BeatOut"][2]["items"][0]["type"] == "Pulse"
    assert set(result.changed) == {
        "design/items.json",
        "ip/m2/xbar_m2.json",
        "ip/m3/xbar_m3.json",
    }


def test_a_rename_that_makes_a_name_ambiguous_qualifies_it_where_it_must(model):
    run(model, "rename_def", old="Stamp", new="Transfer")  # the library has one
    beat = model.item_defs["Beat"][2]
    assert beat["specializes"] == ["PortDefs::Transfer"]  # still the library's
    assert "Design::Transfer" in model.names.by_qualified


def test_a_name_is_free_or_not_in_its_own_package_only(model):
    assert refused(model, "rename_def", old="Stamp", new="Beat") == "exists"
    assert refused(model, "rename_def", old="Stamp", new="no good") == "bad_name"
    assert refused(model, "rename_def", old="ForwardRead", new="X") == "ambiguous"


def test_renaming_a_driving_role_renames_its_mirrors_conjugate_of(model):
    run(model, "rename_def", old="BeatOut", new="PulseOut")
    assert model.port_defs["BeatIn"][2]["conjugateOf"] == "PulseOut"
    assert part_def(model, "Fpga")["ports"][0]["type"] == "PulseOut"


# ---------------------------------------------------------------- move


def test_an_item_def_moves_to_an_ip_and_its_users_follow(model):
    result = run(model, "move_def", name="Stamp", to="XbarM2Ip")
    assert result.data["qualified"] == "XbarM2Ip::Stamp"
    names = [
        each["name"] for each in model.docs["design/items.json"]["package"]["itemDefs"]
    ]
    assert "Stamp" not in names


def test_a_move_imports_what_the_moved_definition_uses(model):
    """Beat :> Transfer moves to the IP: the IP's file imports PortDefs, and
    the design (which uses Beat) imports the IP's package."""
    run(model, "move_def", name="Beat", to="XbarM3Ip")
    ip_imports = [
        each["name"] for each in model.docs["ip/m3/xbar_m3.json"]["package"]["imports"]
    ]
    assert "PortDefs::*" in ip_imports
    design_imports = [
        each["name"] for each in model.docs["design/items.json"]["package"]["imports"]
    ]
    assert "XbarM3Ip::*" in design_imports
    # XbarM2's ForwardRead used the design's Beat: now XbarM3Ip's
    m2_imports = [
        each["name"]
        for each in model.docs["ip/m2/xbar_m2.json"]["package"].get("imports", [])
    ]
    assert "XbarM3Ip::*" in m2_imports


def test_a_port_def_moves_with_its_other_role(model):
    run(model, "move_def", name="BeatIn", to="Top")
    top = model.docs["design/top.json"]["package"]
    assert sorted(each["name"] for each in top["portDefs"]) == ["BeatIn", "BeatOut"]
    assert "portDefs" not in model.docs["design/items.json"]["package"]
    assert model.port_defs["BeatIn"][2]["conjugateOf"] == "BeatOut"


def test_what_does_not_move(model):
    assert refused(model, "move_def", name="Transfer", to="Design") == "library"
    assert refused(model, "move_def", name="Fpga", to="Design") == "not_movable"
    owned = "XbarM2Ip::XbarM2::ForwardRead"
    assert refused(model, "move_def", name=owned, to="Design") == "owned"
    assert refused(model, "move_def", name="Stamp", to="Design") == "same"
    assert refused(model, "move_def", name="Stamp", to="PortDefs") == "library"
    assert refused(model, "move_def", name="Stamp", to="Nowhere") == "not_found"
    run(model, "move_def", name="Stamp", to="Top")
    model.docs["design/items.json"]["package"]["itemDefs"].append({"name": "Stamp"})
    model.reindex()
    assert refused(model, "move_def", name="Design::Stamp", to="Top") == "exists"


# ---------------------------------------------------------------- the report


def report(model) -> dict:
    from hdl_architect.core.def_report import definitions_report, level_by_folders

    found = definitions_report(model, level_by_folders(["ip"]))
    return {row["qualified"]: row for row in found["definitions"]}


def test_the_report_says_where_each_is_and_who_uses_it(model):
    rows = report(model)
    beat = rows["Design::Beat"]
    assert beat["level"] == "Design"
    assert beat["generals"] == ["PortDefs::Transfer"]
    users = sorted(user["where"] for user in beat["usedBy"])
    assert users == [
        "Design::BeatOut.beat",
        "XbarM2Ip::XbarM2::ForwardRead.beat",
        "XbarM3Ip::XbarM3::ForwardRead.beat",
    ]
    assert rows["XbarM2Ip::XbarM2::ForwardRead"]["owner"] == "XbarM2Ip::XbarM2"


def test_the_report_names_the_driving_role_an_other_role_mirrors(model):
    rows = report(model)
    assert rows["Design::BeatIn"]["roleOf"] == "Design::BeatOut"
    assert rows["Design::BeatOut"]["roleOf"] is None
    assert rows["Design::Beat"]["roleOf"] is None


def test_the_report_marks_what_is_wrong_with_where_it_is(model):
    rows = report(model)
    assert "used by an IP: other designs using the IP won't have it" in (
        rows["Design::Beat"]["problems"]
    )
    assert rows["Design::Stamp"]["problems"] == ["used by nothing"]
    assert rows["PortDefs::Transfer"]["problems"] == []  # the library's


def test_where_each_may_move(model):
    rows = report(model)
    beat = rows["Design::Beat"]  # used by two IPs
    assert beat["targets"] == []
    assert "two IPs" in beat["noTargets"]
    assert sorted(rows["Design::Stamp"]["targets"]) == ["Top", "XbarM2Ip", "XbarM3Ip"]
    assert rows["PortDefs::Transfer"]["targets"] == []
    assert rows["Top::Fpga"]["noTargets"].startswith("a part def")

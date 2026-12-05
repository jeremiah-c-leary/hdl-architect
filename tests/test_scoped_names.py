"""Names scoped by package (schema 0.13; the user, 2026-12-05): a vendor
library, a user library and a project may each define `uart`; a design picks
one by its qualified name. A part def may own action defs, so two crossbar
versions each own a `ForwardRead`. A bare name two packages define is an
error, never a guess (SysON silently takes the first import)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hdl_architect.core.actions import ActionWalk
from hdl_architect.core.model import ModelError, _JsonModel, check_model, load_ir
from hdl_architect.core.names import Ambiguous, Entry, NameIndex

FPGA_LIB = (
    Path(__file__).resolve().parents[1]
    / "examples"
    / "fpga_one"
    / "lib"
    / "FpgaLib.json"
)


def write_package(folder: Path, package: dict) -> None:
    """One model file: its package, at schema 0.13."""
    path = folder / f"{package['name']}.json"
    path.write_text(json.dumps({"schemaVersion": "0.13", "package": package}))


def uart(package: str, library: str | None) -> dict:
    """A package with a part def `uart` (Rtl), in a VHDL library or none."""
    definition = {"name": "uart", "specializes": ["FpgaLib::Rtl"]}
    if library:
        source = {
            "vhdl_library": library,
            "hdl_language": "VHDL-2008",
            "files": ["uart.vhd"],
        }
        definition["metadata"] = [{"type": "HdlSource", "values": source}]
    imports = [{"name": "FpgaLib::*"}]
    return {"name": package, "imports": imports, "partDefs": [definition]}


def top(name: str, parts: list[tuple[str, str]], imports=()) -> dict:
    """A package with a Subsystem part def `Top` using the given parts."""
    usages = [{"name": part, "type": type_} for part, type_ in parts]
    definition = {
        "name": "Top",
        "specializes": ["FpgaLib::Subsystem"],
        "parts": usages,
    }
    imports = [{"name": "FpgaLib::*"}] + [{"name": i} for i in imports]
    return {"name": name, "imports": imports, "partDefs": [definition]}


@pytest.fixture
def libraries(tmp_path):
    """vendor_lib, user_lib and project_lib, each with its own uart."""
    shutil.copy(FPGA_LIB, tmp_path / "FpgaLib.json")
    for name in ("vendor_lib", "user_lib", "project_lib"):
        folder = tmp_path / name  # each library a folder of its own
        folder.mkdir()
        write_package(folder, uart(name, name))
        (folder / "uart.vhd").write_text(f"-- {name}'s uart\n")
    return tmp_path


# ------------------------------------------------ one name, three libraries


def test_three_libraries_may_each_define_uart(libraries):
    check_model(libraries)


def test_a_design_picks_one_by_its_qualified_name(libraries):
    write_package(libraries, top("Design", [("u0", "user_lib::uart")]))
    design = load_ir(libraries, "Design::Top")
    assert design.children[0].qualified == "user_lib::uart"
    assert design.children[0].definition == "uart"


def test_one_design_may_use_two_of_them(libraries):
    parts = [("u0", "vendor_lib::uart"), ("u1", "project_lib::uart")]
    write_package(libraries, top("Design", parts))
    design = load_ir(libraries, "Top")
    assert [child.qualified for child in design.children] == [
        "vendor_lib::uart",
        "project_lib::uart",
    ]


def test_a_bare_name_two_packages_define_is_an_error_naming_them(libraries):
    write_package(libraries, top("Design", [("u0", "uart")], ["user_lib::*"]))
    with pytest.raises(ModelError) as error:
        check_model(libraries)
    assert "'uart' is ambiguous" in str(error.value)
    assert "project_lib::uart, user_lib::uart, vendor_lib::uart" in str(error.value)


def test_a_bare_name_must_still_be_imported(tmp_path):
    shutil.copy(FPGA_LIB, tmp_path / "FpgaLib.json")
    write_package(tmp_path, uart("user_lib", "user_lib"))
    write_package(tmp_path, top("Design", [("u0", "uart")]))
    with pytest.raises(ModelError, match="'uart' is not defined or not imported"):
        check_model(tmp_path)


def test_two_definitions_with_one_qualified_name_clash(libraries):
    (libraries / "again").mkdir()
    write_package(libraries / "again", uart("user_lib", "user_lib"))
    with pytest.raises(ModelError, match="declared in both"):
        check_model(libraries)


# ------------------------------------------------ one entity per library


def test_two_uarts_in_one_vhdl_library_clash(tmp_path):
    shutil.copy(FPGA_LIB, tmp_path / "FpgaLib.json")
    write_package(tmp_path, uart("vendor_lib", None))
    write_package(tmp_path, uart("user_lib", None))
    parts = [("u0", "vendor_lib::uart"), ("u1", "user_lib::uart")]
    write_package(tmp_path, top("Design", parts))
    with pytest.raises(ModelError) as error:
        load_ir(tmp_path, "Top")
    assert "vendor_lib::uart and user_lib::uart are both entity work.uart" in str(
        error.value
    )


# ------------------------------------------------ action defs a part def owns


def crossbar(package: str, name: str) -> dict:
    """An IP package: a crossbar that owns its ForwardRead and performs it."""
    definition = {
        "name": name,
        "specializes": ["FpgaLib::Rtl"],
        "actionDefs": [{"name": "ForwardRead"}],
        "performs": [{"name": "fwd", "type": "ForwardRead"}],
    }
    return {
        "name": package,
        "imports": [{"name": "FpgaLib::*"}],
        "partDefs": [definition],
    }


@pytest.fixture
def crossbars(tmp_path):
    shutil.copy(FPGA_LIB, tmp_path / "FpgaLib.json")
    write_package(tmp_path, crossbar("XbarM2Ip", "XbarM2"))
    write_package(tmp_path, crossbar("XbarM3Ip", "XbarM3"))
    return tmp_path


def test_two_part_defs_may_each_own_an_action_def_of_one_name(crossbars):
    model = _JsonModel(crossbars)
    for name in ("XbarM2", "XbarM3"):
        definition, _ = model.get(name, "partDefs", name)
        own = model.resolve("ForwardRead", "actionDefs", definition)
        assert own.qualified == f"{name}Ip::{name}::ForwardRead"


def test_outside_its_part_def_an_owned_action_def_is_written_qualified(crossbars):
    model = _JsonModel(crossbars)
    assert model.defs.get("ForwardRead") is None
    entry = model.defs.entry("XbarM3::ForwardRead", kinds=("actionDefs",))
    assert entry.qualified == "XbarM3Ip::XbarM3::ForwardRead"


def test_a_step_finds_the_perform_of_its_own_crossbars_action(crossbars):
    """A scenario step typed XbarM3::ForwardRead, allocated to the M3
    crossbar, is performed by it; allocated to the M2 one, it is not."""
    scenario = {
        "name": "Read",
        "actions": [{"name": "fwd", "type": "XbarM3::ForwardRead"}],
    }
    design = top("Design", [("m2", "XbarM2"), ("m3", "XbarM3")])
    design["imports"] += [{"name": "XbarM2Ip::*"}, {"name": "XbarM3Ip::*"}]
    design["actionDefs"] = [scenario]
    owner = design["partDefs"][0]
    owner["performs"] = [{"name": "read", "type": "Read"}]
    owner["allocations"] = [{"from": "read.fwd", "to": "m3"}]
    write_package(crossbars, design)
    model = _JsonModel(crossbars)
    walk = ActionWalk(model)
    owner_def, _ = model.get("Top", "partDefs", "Top")
    performed = walk.performed(owner_def, owner_def["performs"][0])
    assert walk.problems == []
    assert performed.steps[0].part_def == "XbarM3"

    owner["allocations"] = [{"from": "read.fwd", "to": "m2"}]
    write_package(crossbars, design)
    model = _JsonModel(crossbars)
    walk = ActionWalk(model)
    owner_def, _ = model.get("Top", "partDefs", "Top")
    walk.performed(owner_def, owner_def["performs"][0])
    assert any("XbarM2 does not perform" in p for p in walk.problems)


# ------------------------------------------------ the index itself


def index_of(*names: str, owned=()) -> NameIndex:
    index = NameIndex()
    for qualified in names:
        name = qualified.split("::")[-1]
        index.add(Entry(qualified, "partDefs", {"name": name}, qualified, "f"))
    for qualified in owned:
        owner, name = qualified.rsplit("::", 1)
        definition = {"name": name}
        index.add(Entry(qualified, "actionDefs", definition, "P", "f", owner=owner))
    return index


def test_a_reference_is_written_as_short_as_it_can_be():
    index = index_of("A::uart", "B::uart", "A::spi", owned=["A::spi::Read"])
    assert index.reference("A::spi") == "spi"
    assert index.reference("A::uart") == "A::uart"
    assert index.reference("A::spi::Read", owner="A::spi") == "Read"
    assert index.reference("A::spi::Read") == "spi::Read"


def test_find_lists_every_candidate_when_ambiguous():
    index = index_of("A::uart", "B::uart")
    with pytest.raises(Ambiguous) as error:
        index.find("uart")
    assert error.value.candidates == ["A::uart", "B::uart"]


# ------------------------------------------------ the generators (PR 2)


def test_vhdl_instantiates_each_uart_from_its_own_library(libraries):
    from hdl_architect.generators.vhdl import structural

    parts = [("u0", "vendor_lib::uart"), ("u1", "user_lib::uart")]
    write_package(libraries, top("Design", parts))
    lines, problems = structural(load_ir(libraries, "Top"))
    text = "\n".join(lines)
    assert "entity vendor_lib.uart" in text
    assert "entity user_lib.uart" in text


def test_the_compile_plan_compiles_both_uarts(libraries):
    from hdl_architect.generators.questa_compile import compile_plan

    parts = [("u0", "vendor_lib::uart"), ("u1", "user_lib::uart")]
    write_package(libraries, top("Design", parts))
    plan, libraries_used, _ = compile_plan(load_ir(libraries, "Top"))
    assert {"vendor_lib", "user_lib"} <= set(libraries_used)


def test_sysml_text_puts_owned_action_defs_in_their_part_def(crossbars, tmp_path):
    from hdl_architect.generators import sysml

    out = tmp_path / "out"
    assert sysml.main(["--path", str(crossbars), "--out", str(out)]) == 0
    text = (out / "XbarM3Ip.sysml").read_text()
    assert (
        "    part def XbarM3 :> FpgaLib::Rtl {\n        action def ForwardRead;" in text
    )
    assert "perform action fwd : ForwardRead;" in text


# ------------------------------------------------ the operations (PR 3)


def crossbar_ops(crossbars):
    from hdl_architect.core import ops
    from hdl_architect.core.files import read_model_files

    docs = read_model_files([crossbars])
    return ops, ops.Model(docs)


def test_operations_read_qualified_names_and_refuse_ambiguous_ones(crossbars):
    ops, model = crossbar_ops(crossbars)
    m3_forward = model.action_defs.get("XbarM3::ForwardRead")
    assert m3_forward[2] is model.part_def("XbarM3")[2]["actionDefs"][0]
    with pytest.raises(ops.OpError, match="ambiguous"):
        model.action_defs.get("ForwardRead")


def test_a_new_action_def_is_owned_by_the_part_def_that_performs_it(crossbars):
    ops, model = crossbar_ops(crossbars)
    result = ops.run(model, "add_perform", {"def": "XbarM2", "action": "Forward"})
    assert result.notes == ["New action def Forward, owned by XbarM2."]
    xbar = model.part_def("XbarM2")[2]
    assert [a["name"] for a in xbar["actionDefs"]] == ["ForwardRead", "Forward"]
    # the other crossbar may own one by the same name
    ops.run(model, "add_perform", {"def": "XbarM3", "action": "Forward"})
    assert model.action_defs.get("XbarM3::Forward") is not None


def test_one_crossbars_action_def_is_not_used_by_the_other(crossbars):
    """Deleting M2's ForwardRead: M3 performs a ForwardRead too, but its own."""
    ops, model = crossbar_ops(crossbars)
    args = {"def": "XbarM2", "action": "ForwardRead"}
    result = ops.run(model, "delete_part_action_def", args)
    assert result.notes[-1] == "Deleted action def ForwardRead."
    assert "actionDefs" not in model.part_def("XbarM2")[2]
    assert model.part_def("XbarM3")[2]["actionDefs"] == [{"name": "ForwardRead"}]


def test_a_part_of_one_of_two_uarts_is_written_qualified(libraries):
    from hdl_architect.core import ops
    from hdl_architect.core.files import read_model_files

    write_package(libraries, top("Design", [], ["user_lib::*", "vendor_lib::*"]))
    model = ops.Model(read_model_files([libraries]))
    args = {"sheet": "Top", "name": "u0", "def": "vendor_lib::uart"}
    assert ops.run(model, "add_part", args).data == {"type": "vendor_lib::uart"}
    args = {"sheet": "Top", "part": "u0", "def": "user_lib::uart"}
    ops.run(model, "set_part_def", args)
    assert model.part_def("Top")[2]["parts"] == [
        {"name": "u0", "type": "user_lib::uart"}
    ]

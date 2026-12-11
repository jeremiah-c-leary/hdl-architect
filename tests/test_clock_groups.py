"""Clock groups (the user, 2026-12-10, the CDC window): attribute usages of
the FPGA's part def typed by the library's ClockGroup; the doc is the
justification, `clocks` the paths of its clocks from the FPGA. Renames and
deletes of parts and ports follow. An FPGA pin may be synchronous to a clock
made inside the FPGA, by the same paths (2026-12-11)."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.clock_group_ops import clocks_of, groups_of
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml

TOP = "DroneFpga"
PLL = "Pll"
PIN = "ref_pin"


@pytest.fixture
def folder(tmp_path):
    """The FPGA has a clock pin ref_pin; part pll (a Pll) has clock outputs."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    package["partDefs"].append(
        {
            "name": PLL,
            "specializes": ["Rtl"],
            "ports": [
                {"name": "refclk", "type": "ClockIn"},
                {"name": "clk_100", "type": "ClockOut"},
                {"name": "clk_33", "type": "ClockOut"},
            ],
        }
    )
    top = next(d for d in package["partDefs"] if d["name"] == TOP)
    top.setdefault("parts", []).append({"name": "pll", "type": PLL})
    top.setdefault("ports", []).append({"name": PIN, "type": "ClockIn"})
    top["ports"].append({"name": "status", "type": "BitOut"})
    write_model_file(path, doc)
    return tmp_path


def run(folder, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    return result


def groups(folder) -> dict[str, dict]:
    owner = ops.Model(read_model_files([folder])).part_def(TOP)[2]
    return {group["name"]: group for group in groups_of(owner)}


def add(folder, name: str) -> ops.Result:
    return run(folder, "add_clock_group", {"def": TOP, "name": name})


def put(folder, clock: str, group: str | None) -> ops.Result:
    return run(folder, "set_clock_group", {"def": TOP, "clock": clock, "group": group})


def test_a_new_group_has_only_its_name(folder):
    add(folder, "pll_clocks")
    assert groups(folder)["pll_clocks"] == {"name": "pll_clocks", "type": "ClockGroup"}
    check_model([folder])


def test_a_clock_is_in_one_group_at_most(folder):
    add(folder, "first")
    add(folder, "second")
    put(folder, "pll.clk_100", "first")
    put(folder, "pll.clk_100", "second")
    assert clocks_of(groups(folder)["first"]) == []
    assert clocks_of(groups(folder)["second"]) == ["pll.clk_100"]
    put(folder, "pll.clk_100", None)
    assert "redefines" not in groups(folder)["second"]
    check_model([folder])


def test_only_clocks_and_only_names(folder):
    add(folder, "first")
    with pytest.raises(ops.OpError, match="not a clock"):
        put(folder, "pll.nothing", "first")
    with pytest.raises(ops.OpError, match="already has"):
        add(folder, "first")
    with pytest.raises(ops.OpError, match="legal name"):
        add(folder, "two words")


def test_the_justification_rename_and_delete(folder):
    add(folder, "first")
    run(
        folder,
        "set_clock_group_doc",
        {"def": TOP, "name": "first", "doc": "One PLL, integer ratios."},
    )
    assert groups(folder)["first"]["doc"] == "One PLL, integer ratios."
    run(folder, "rename_clock_group", {"def": TOP, "old": "first", "new": "pll_clocks"})
    assert "pll_clocks" in groups(folder)
    run(folder, "delete_clock_group", {"def": TOP, "name": "pll_clocks"})
    assert groups(folder) == {}


def test_renaming_a_part_or_a_port_renames_its_paths(folder):
    add(folder, "first")
    put(folder, PIN, "first")
    put(folder, "pll.clk_100", "first")
    run(folder, "rename_part", {"sheet": TOP, "old": "pll", "new": "main_pll"})
    run(folder, "rename_port", {"def": PLL, "old": "clk_100", "new": "clk_fast"})
    run(folder, "rename_port", {"def": TOP, "old": PIN, "new": "board_clk"})
    assert clocks_of(groups(folder)["first"]) == ["board_clk", "main_pll.clk_fast"]


def test_deleting_a_part_or_a_port_takes_its_clocks_out(folder):
    add(folder, "first")
    put(folder, "pll.clk_100", "first")
    put(folder, "pll.clk_33", "first")
    result = run(folder, "delete_port", {"def": PLL, "port": "clk_33"})
    assert clocks_of(groups(folder)["first"]) == ["pll.clk_100"]
    assert any("pll.clk_33 left it" in note for note in result.notes)
    run(folder, "delete_part", {"sheet": TOP, "name": "pll"})
    assert clocks_of(groups(folder)["first"]) == []


def test_the_sysml_text_says_it(folder, tmp_path_factory):
    add(folder, "pll_clocks")
    put(folder, "pll.clk_100", "pll_clocks")
    put(folder, "pll.clk_33", "pll_clocks")
    run(
        folder,
        "set_clock_group_doc",
        {"def": TOP, "name": "pll_clocks", "doc": "One PLL."},
    )
    out = tmp_path_factory.mktemp("sysml")
    assert sysml.main(["--path", str(folder / "sysml"), "--out", str(out)]) == 0
    text = "\n".join(f.read_text() for f in out.rglob("*.sysml"))
    assert "attribute pll_clocks : ClockGroup {" in text
    assert 'attribute :>> clocks = ("pll.clk_100", "pll.clk_33");' in text
    assert "attribute def ClockGroup {" in text


# ---------------------------------------------------------------- an FPGA pin's clock


def pin_clock(folder) -> dict | None:
    owner = ops.Model(read_model_files([folder])).part_def(TOP)[2]
    status = next(u for u in owner["ports"] if u["name"] == "status")
    return next(iter(status.get("metadata", [])), None)


def sync(folder, def_name: str, port: str, clock: str) -> ops.Result:
    return run(
        folder, "set_synchronous_to", {"def": def_name, "port": port, "clock": clock}
    )


def test_an_fpga_pin_may_name_a_clock_made_inside(folder):
    sync(folder, TOP, "status", "pll.clk_100")
    assert pin_clock(folder) == {
        "type": "SynchronousTo",
        "values": {"clock": "pll.clk_100"},
    }
    check_model([folder])
    with pytest.raises(ops.OpError, match="no clock port"):
        sync(folder, TOP, "status", "pll.nothing")


def test_only_the_fpga_names_a_clock_by_path(folder):
    run(folder, "add_port", {"def": PLL, "name": "busy", "type": "BitOut"})
    with pytest.raises(ops.OpError, match="no clock port"):
        sync(folder, PLL, "busy", "pll.clk_100")


def test_the_pin_follows_a_rename_and_forgets_a_delete(folder):
    sync(folder, TOP, "status", "pll.clk_100")
    run(folder, "rename_part", {"sheet": TOP, "old": "pll", "new": "main_pll"})
    run(folder, "rename_port", {"def": PLL, "old": "clk_100", "new": "clk_fast"})
    assert pin_clock(folder)["values"] == {"clock": "main_pll.clk_fast"}
    result = run(folder, "delete_port", {"def": PLL, "port": "clk_fast"})
    assert pin_clock(folder) is None
    assert any("status is no longer synchronous" in note for note in result.notes)

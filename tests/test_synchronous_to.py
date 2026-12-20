"""Which clock each port is synchronous to (the user, 2026-12-10; CDC
groundwork): core/synchronous_ops.py and its hooks in core/ops.py."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design
from hdl_architect.core.synchronous_ops import is_asynchronous, synchronous_to
from hdl_architect.generators import sysml

TOP = "DroneFpga"
BLOCK = "Block"


@pytest.fixture
def folder(tmp_path):
    """A design whose part def Block has one clock port, clk, and a reset."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    doc["package"]["imports"].append({"name": "PartMetadata::*"})
    doc["package"]["partDefs"].append(
        {
            "name": BLOCK,
            "specializes": ["Rtl"],
            "ports": [
                {"name": "clk", "type": "ClockIn"},
                {"name": "rst", "type": "ResetIn"},
            ],
        }
    )
    write_model_file(path, doc)
    return tmp_path


def run(folder, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    return result


def port(folder, name: str) -> dict:
    docs = read_model_files([folder])
    model = ops.Model(docs)
    owner = model.part_def(BLOCK)[2]
    return next(usage for usage in owner["ports"] if usage["name"] == name)


def add(folder, name: str, type_: str | None = "BitOut") -> None:
    args = {"def": BLOCK, "name": name, **({"type": type_} if type_ else {})}
    run(folder, "add_port", args)


def test_a_new_port_takes_the_only_clock(folder):
    add(folder, "irq")
    assert synchronous_to(port(folder, "irq")) == "clk"
    check_model([folder])


def test_a_new_fpga_port_takes_no_clock(folder):
    """The FPGA's ports meet the board: no clock times them unless the
    designer says so (the user, 2026-12-19)."""
    run(folder, "add_port", {"def": TOP, "name": "clk", "type": "ClockIn"})
    run(folder, "add_port", {"def": TOP, "name": "btn", "type": "BitIn"})
    docs = read_model_files([folder])
    owner = ops.Model(docs).part_def(TOP)[2]
    button = next(usage for usage in owner["ports"] if usage["name"] == "btn")
    assert synchronous_to(button) is None and not is_asynchronous(button)


def test_an_untyped_port_takes_it_too(folder):
    add(folder, "sketch", None)
    assert synchronous_to(port(folder, "sketch")) == "clk"


def test_with_two_clocks_a_new_port_is_left_unassigned(folder):
    add(folder, "clk2", "ClockIn")
    add(folder, "irq")
    usage = port(folder, "irq")
    assert synchronous_to(usage) is None and not is_asynchronous(usage)


def test_a_clock_or_reset_port_gets_no_clock_metadata(folder):
    add(folder, "rst2", "ResetIn")
    add(folder, "clk_out", "ClockOut")
    assert "metadata" not in port(folder, "clk_out")
    assert not any(
        m["type"].endswith("SynchronousTo")
        for m in port(folder, "rst2").get("metadata", [])
    )


def test_choose_a_clock_or_asynchronous(folder):
    add(folder, "clk2", "ClockOut")
    add(folder, "irq")
    run(folder, "set_synchronous_to", {"def": BLOCK, "port": "irq", "clock": "clk2"})
    assert synchronous_to(port(folder, "irq")) == "clk2"
    run(folder, "set_synchronous_to", {"def": BLOCK, "port": "irq", "clock": None})
    usage = port(folder, "irq")
    assert is_asynchronous(usage) and synchronous_to(usage) is None
    check_model([folder])


def test_only_a_clock_port_of_the_def_can_be_chosen(folder):
    add(folder, "irq")
    with pytest.raises(ops.OpError, match="no clock port rst"):
        run(folder, "set_synchronous_to", {"def": BLOCK, "port": "irq", "clock": "rst"})
    with pytest.raises(ops.OpError, match="clock_port"):
        run(folder, "set_synchronous_to", {"def": BLOCK, "port": "rst", "clock": "clk"})


def test_renaming_the_clock_updates_its_ports(folder):
    add(folder, "irq")
    run(folder, "rename_port", {"def": BLOCK, "old": "clk", "new": "sys_clk"})
    assert synchronous_to(port(folder, "irq")) == "sys_clk"


def test_deleting_the_clock_leaves_its_ports_unassigned(folder):
    add(folder, "irq")
    result = run(folder, "delete_port", {"def": BLOCK, "port": "clk"})
    assert "metadata" not in port(folder, "irq")
    assert any("irq is no longer synchronous" in note for note in result.notes)


def test_a_port_made_a_clock_drops_its_clock_metadata(folder):
    add(folder, "irq")
    run(
        folder,
        "set_interface",
        {"ports": [{"def": BLOCK, "port": "irq"}], "type": "ClockOut"},
    )
    assert "metadata" not in port(folder, "irq")


def test_the_sysml_text_says_it(folder, tmp_path_factory):
    add(folder, "irq")
    out = tmp_path_factory.mktemp("sysml")
    assert sysml.main(["--path", str(folder / "sysml"), "--out", str(out)]) == 0
    text = "\n".join(f.read_text() for f in out.rglob("*.sysml"))
    assert "@SynchronousTo" in text and 'clock = "clk"' in text


def test_a_part_def_says_it_crosses_clock_domains_with_a_role(folder):
    """The user, 2026-12-10: `part def X :> Rtl, ClockDomainCrossing`, like
    Crossbar; unmarking removes it and leaves the kind."""
    run(folder, "set_clock_domain_crossing", {"def": BLOCK, "crossing": True})
    generals = ops.Model(read_model_files([folder])).part_def(BLOCK)[2]["specializes"]
    assert generals[-1] == "ClockDomainCrossing"
    assert generals[0] != "ClockDomainCrossing", "the kind stays first"
    run(folder, "set_clock_domain_crossing", {"def": BLOCK, "crossing": False})
    generals = ops.Model(read_model_files([folder])).part_def(BLOCK)[2]["specializes"]
    assert "ClockDomainCrossing" not in generals

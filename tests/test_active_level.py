"""`active` is an ActiveLevel, an enum def (schema 0.15; the user,
2026-12-10: "We should always use SysML to define attributes"). A port says
`:>> active = ActiveLevel::low;`; a string written before it ("Low") still
reads, whatever its case."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import Port, Signal, check_model, literal_name
from hdl_architect.core.new_design import create_design
from hdl_architect.core.ops import OpError
from hdl_architect.generators.sysml import main as gen_sysml
from hdl_architect.generators.vhdl import clock_processes

TOP = "DroneFpga"
LIBRARY = Path(__file__).parents[1] / "src/hdl_architect/library/port_defs.json"


@pytest.fixture
def design(tmp_path):
    create_design(tmp_path, TOP)
    return tmp_path


def run(folder: Path, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for fid in result.changed:
        write_model_file(fid, docs[fid])
    return result


def top_ports(folder: Path) -> dict:
    doc = json.loads((folder / "sysml/drone_fpga.json").read_text())
    return {p["name"]: p for p in doc["package"]["partDefs"][0].get("ports", [])}


def library_package() -> dict:
    return json.loads(LIBRARY.read_text())["package"]


def test_the_library_says_active_with_an_enum_def():
    package = library_package()
    active_level = next(
        d for d in package["attributeDefs"] if d["name"] == "ActiveLevel"
    )
    assert [v["name"] for v in active_level["enumeratedValues"]] == ["high", "low"]
    for name in ("ResetOut", "BitOut"):
        port_def = next(d for d in package["portDefs"] if d["name"] == name)
        active = next(a for a in port_def["attributes"] if a["name"] == "active")
        assert active["type"] == "ActiveLevel"


def test_a_value_outside_the_enum_def_is_refused(design):
    run(design, "new_port", {"def": TOP, "name": "rst", "type": "ResetIn"})
    with pytest.raises(OpError, match="not one of ActiveLevel's values"):
        run(
            design,
            "set_port_properties",
            {"def": TOP, "port": "rst", "settings": {"active": "sideways"}},
        )


def test_the_sysml_text_has_the_enum_def_and_its_literal(design, tmp_path_factory):
    run(design, "new_port", {"def": TOP, "name": "rst", "type": "ResetIn"})
    run(
        design,
        "set_port_properties",
        {"def": TOP, "port": "rst", "settings": {"active": "ActiveLevel::low"}},
    )
    assert top_ports(design)["rst"]["redefines"] == {
        "active": {"expr": "ActiveLevel::low"}
    }
    check_model([design])
    out = tmp_path_factory.mktemp("sysml")
    assert gen_sysml(["--path", str(design), "--out", str(out)]) == 0
    library_text = (out / "PortDefs.sysml").read_text()
    assert "    enum def ActiveLevel {" in library_text
    assert "        enum low {" in library_text
    assert "attribute active : ActiveLevel" in library_text
    design_text = (out / "DroneFpgaSys.sysml").read_text()
    assert "attribute :>> active = ActiveLevel::low;" in design_text


def test_literal_name_reads_both_forms():
    assert literal_name("ActiveLevel::low") == "low"
    assert literal_name("High") == "high"
    assert literal_name(None) == ""


def test_the_clock_process_reads_the_enum_literal():
    clk = Port("clk", "ClockOut", True, [Signal("clk", "in", None)])
    rst = Port(
        "rst",
        "ResetOut",
        True,
        [Signal("rst", "in", None)],
        {"clock_port": "clk", "active": "ActiveLevel::low"},
    )
    text = "\n".join(clock_processes([clk, rst]))
    assert "if rst = '0' then" in text
    assert "(synchronous, active low)." in text

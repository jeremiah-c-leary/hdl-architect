"""A mitigation on an asynchronous port (the user, 2026-12-11): the part says
once how it copes with every crossing into the port, as values of its
@Asynchronous: `mitigation` (a CdcMitigation literal) and `reason`."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design
from hdl_architect.generators import sysml

TOP = "DroneFpga"
LEAF = "Ctrl"


@pytest.fixture
def folder(tmp_path):
    """Part def Ctrl has a clock clk, an input irq and an input data."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml" / "drone_fpga.json"
    doc = json.loads(path.read_text())
    doc["package"]["partDefs"].append(
        {
            "name": LEAF,
            "specializes": ["Rtl"],
            "ports": [
                {"name": "clk", "type": "ClockIn"},
                {"name": "irq", "type": "BitIn"},
                {"name": "data", "type": "BitIn"},
            ],
        }
    )
    write_model_file(path, doc)
    run(tmp_path, "set_synchronous_to", {"def": LEAF, "port": "irq", "clock": None})
    return tmp_path


def run(folder, name: str, args: dict) -> ops.Result:
    docs = read_model_files([folder])
    result = ops.run(ops.Model(docs), name, args)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    return result


def metadata(folder, port: str) -> list[dict]:
    owner = ops.Model(read_model_files([folder])).part_def(LEAF)[2]
    return next(u for u in owner["ports"] if u["name"] == port).get("metadata", [])


def mitigate(folder, mitigation, reason=None, port="irq"):
    args = {"def": LEAF, "port": port, "mitigation": mitigation}
    if reason is not None:
        args["reason"] = reason
    return run(folder, "set_port_mitigation", args)


def test_an_asynchronous_port_says_how_its_part_copes(folder):
    mitigate(folder, "synchronizer", "Two flops in clk.")
    assert metadata(folder, "irq") == [
        {
            "type": "Asynchronous",
            "values": {
                "mitigation": {"expr": "CdcMitigation::synchronizer"},
                "reason": "Two flops in clk.",
            },
        }
    ]
    check_model([folder])


def test_none_takes_the_values_out(folder):
    mitigate(folder, "handshake", "A request and acknowledge.")
    mitigate(folder, None, "")
    assert metadata(folder, "irq") == [{"type": "Asynchronous"}]


def test_choosing_asynchronous_again_keeps_it(folder):
    mitigate(folder, "fifo", "An async FIFO.")
    run(folder, "set_synchronous_to", {"def": LEAF, "port": "irq", "clock": None})
    assert metadata(folder, "irq")[0]["values"]["reason"] == "An async FIFO."
    run(folder, "set_synchronous_to", {"def": LEAF, "port": "irq", "clock": "clk"})
    assert metadata(folder, "irq") == [
        {"type": "SynchronousTo", "values": {"clock": "clk"}}
    ]


def test_only_on_an_asynchronous_port_and_only_mitigations(folder):
    run(folder, "set_synchronous_to", {"def": LEAF, "port": "data", "clock": "clk"})
    with pytest.raises(ops.OpError):
        mitigate(folder, "synchronizer", port="data")
    with pytest.raises(ops.OpError):
        mitigate(folder, "magic")


def test_the_sysml_text_says_it(folder, tmp_path_factory):
    mitigate(folder, "synchronizer", "Two flops in clk.")
    out = tmp_path_factory.mktemp("sysml")
    assert sysml.main(["--path", str(folder / "sysml"), "--out", str(out)]) == 0
    text = "\n".join(f.read_text() for f in out.rglob("*.sysml"))
    assert "mitigation = CdcMitigation::synchronizer;" in text
    assert 'reason = "Two flops in clk.";' in text
    assert "enum def CdcMitigation {" in text
    assert "attribute mitigation : CdcMitigation[0..1] {" in text


def test_a_cdc_part_says_it_once_ticking_it_moves_the_mitigation(folder):
    """A ClockDomainCrossing part says how it copes in its description (the
    user, 2026-12-11): ticking the role takes its ports' mitigations out,
    with a note; it cannot be given one afterwards."""
    mitigate(folder, "synchronizer", "Two flops.")
    result = run(folder, "set_clock_domain_crossing", {"def": LEAF, "crossing": True})
    assert metadata(folder, "irq") == [{"type": "Asynchronous"}]
    assert any("irq: its CDC mitigation is removed" in note for note in result.notes)
    with pytest.raises(ops.OpError, match="is a ClockDomainCrossing part"):
        mitigate(folder, "synchronizer")

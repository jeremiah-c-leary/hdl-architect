"""Item defs that specialize others (schema 0.14; the user, 2026-12-05):
`item def SpiWrite :> SpiTransfer` in HA's library, so an SPI IP's action
can give out a SpiWrite by the library's SPI port, whose `transfer` is a
SpiTransfer, with no port def of its own."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from hdl_architect.core import action_hops, action_links, action_ops, ops
from hdl_architect.core.files import read_model_files
from hdl_architect.core.model import check_model
from hdl_architect.core.port_items import carrying_view, ops_port_defs

LIBRARY = Path(__file__).resolve().parents[1] / "src" / "hdl_architect" / "library"


def spi_ip() -> dict:
    """An SPI controller IP on the library's SPI port def: it writes a
    target's register (a SpiWrite out) and reads one back."""
    master = {
        "name": "SPI_MASTER",
        "specializes": ["Rtl"],
        "ports": [{"name": "spi", "type": "Spi4WireController"}],
        "actionDefs": [
            {
                "name": "CommandWrite",
                "parameters": [
                    {"name": "spiWrite", "direction": "out", "type": "SpiWrite"}
                ],
            }
        ],
        "performs": [{"name": "commandWrite", "type": "CommandWrite"}],
    }
    imports = [{"name": "PartKinds::*"}, {"name": "PortDefs::*"}]
    return {"name": "SpiIp", "imports": imports, "partDefs": [master]}


@pytest.fixture
def design(tmp_path):
    for source in LIBRARY.glob("*.json"):
        shutil.copy(source, tmp_path / source.name)
    document = {"schemaVersion": "0.14", "package": spi_ip()}
    (tmp_path / "spi_ip.json").write_text(json.dumps(document))
    return tmp_path


def model_of(folder: Path) -> ops.Model:
    return ops.Model(read_model_files([folder]))


def item(name: str, direction: str, type_: str) -> dict:
    return {"name": name, "direction": direction, "type": type_}


def test_the_library_and_a_design_using_spi_write_check(design):
    check_model(design)  # the schema admits `specializes` on an item def


def test_a_spi_write_travels_as_a_spi_transfer_not_the_other_way(design):
    model = model_of(design)
    write, transfer = {"type": "SpiWrite"}, {"type": "SpiTransfer"}
    assert action_ops.item_def_line(model, "SpiWrite") == ["SpiWrite", "SpiTransfer"]
    assert action_ops.travels_as(model, write, transfer)
    assert not action_ops.travels_as(model, transfer, write)
    assert action_ops.related_items(model, transfer, write)
    assert not action_ops.related_items(model, write, {"type": "SpiReadData"})


def test_the_port_s_transfer_carries_the_action_s_spi_write(design):
    model = model_of(design)
    action_links.check_same_item(
        model,
        item("spiWrite", "out", "SpiWrite"),
        item("transfer", "out", "SpiTransfer"),
    )
    with pytest.raises(ops.OpError) as refusal:
        action_links.check_same_item(
            model,
            item("spiWrite", "out", "SpiWrite"),
            item("readData", "out", "SpiReadData"),
        )
    assert refusal.value.code == "types"


def test_a_hop_of_spi_write_goes_by_the_port_s_transfer(design):
    model = model_of(design)
    port = model.part_def("SPI_MASTER")[2]["ports"][0]
    view = carrying_view(ops_port_defs(model), port)
    hop = SimpleNamespace(name="spiWrite", type="SpiWrite")
    line = action_links.ActionEnd("out", port="spi")
    action_hops.carried_item(model, view, ("out", hop), line)
    assert line.port_item == "transfer"
    assert line.new_port_item is None  # no item of its own on the port


def test_the_perform_says_its_spi_write_goes_by_spi_transfer(design):
    model = model_of(design)
    via = {"item": "spiWrite", "port": "spi", "portItem": "transfer"}
    ops.run(
        model,
        "set_item_port",
        {"def": "SPI_MASTER", "perform": "commandWrite", **via},
    )
    flows = model.part_def("SPI_MASTER")[2]["flows"]
    assert {"from": "commandWrite.spiWrite", "to": "spi.transfer"}.items() <= flows[
        0
    ].items()


def test_sysml_text_writes_the_specialization(design, tmp_path):
    from hdl_architect.generators import sysml

    out = tmp_path / "out"
    assert sysml.main(["--path", str(design), "--out", str(out)]) == 0
    text = (out / "PortDefs.sysml").read_text()
    assert "item def SpiWrite :> SpiTransfer {" in text
    assert "item def SpiRead :> SpiTransfer {" in text

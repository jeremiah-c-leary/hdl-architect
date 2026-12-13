"""A part named like one of the sheet's own ports (the agent's bid design:
the pin `dac_spi` bound to the part `dac_spi`'s port `spi`). A bare name in a
wire's ends is the sheet's port, never the part: renaming or deleting the
part leaves it alone. The classified output (2026-12-13) showed
`bind dac_spi = dac_spi.spi` become `bind DAC = DAC.spi`, a pin that does not
exist."""

import pytest

from hdl_architect.core import ops

SHEET = {
    "name": "Fpga",
    "specializes": ["FpgaPart"],
    "ports": [{"name": "dac_spi"}, {"name": "spare"}],
    "parts": [{"name": "dac_spi", "type": "Dac"}, {"name": "other", "type": "Dac"}],
    "bindings": [
        {"ends": ["dac_spi", "dac_spi.spi"]},
        {"ends": ["spare", "other.spi"]},
    ],
}


@pytest.fixture
def model() -> ops.Model:
    import copy

    package = {
        "name": "Design",
        "partDefs": [
            copy.deepcopy(SHEET),
            {"name": "Dac", "specializes": ["Rtl"], "ports": [{"name": "spi"}]},
        ],
    }
    return ops.Model({"design.json": {"package": package}})


def sheet(model) -> dict:
    return model.part_def("Fpga")[2]


def test_renaming_the_part_leaves_the_pin(model):
    ops.rename_part(model, "Fpga", "dac_spi", "DAC")
    assert sheet(model)["bindings"][0] == {"ends": ["dac_spi", "DAC.spi"]}


def test_deleting_the_part_keeps_wires_that_only_name_the_pin(model):
    sheet(model)["bindings"][1] = {"ends": ["dac_spi", "other.spi"]}
    sheet(model)["bindings"][0] = {"ends": ["spare", "dac_spi.spi"]}
    ops.delete_part(model, "Fpga", "dac_spi")
    assert sheet(model)["bindings"] == [{"ends": ["dac_spi", "other.spi"]}]

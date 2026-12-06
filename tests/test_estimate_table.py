"""The Estimate tab's table (core/estimate_table.py): a part def's estimate in
every device family, grouped by vendor; a roll-up block's sum of parts in
each family. On a copy of the Wi-Fi estimates fixture with a second family
added (an Altera-like one, under an abstract vendor attribute def)."""

import json
import shutil
from pathlib import Path

import pytest

from hdl_architect.core.estimate_table import estimate_table

WIFI = Path(__file__).resolve().parent / "ha2" / "fixtures" / "wifi_router_estimates"
TOP = "WifiPacketRouterFpga"
SUBSYSTEMS = "wifi_packet_router_subsystems.json"
DEVICES = "fpga_devices.json"


def edit(path: Path, change) -> None:
    doc = json.loads(path.read_text())
    change(doc["package"])
    path.write_text(json.dumps(doc, indent=2))


def add_second_family(package: dict) -> None:
    package["attributeDefs"] += [
        {
            "name": "OtherVendorResources",
            "isAbstract": True,
            "specializes": ["FpgaResources"],
        },
        {
            "name": "SmallFamilyResources",
            "specializes": ["OtherVendorResources"],
            "attributes": [
                {
                    "name": "le",
                    "type": "Integer",
                    "default": 0,
                    "doc": "Logic elements.",
                },
                {"name": "m9k", "type": "Integer", "default": 0},
            ],
        },
    ]


def estimate_uart_in_small_family(package: dict) -> None:
    uart = next(d for d in package["partDefs"] if d["name"] == "Uart")
    uart["attributes"].append(
        {
            "name": "smallFamilyEstimate",
            "type": "SmallFamilyResources",
            "redefines": {"le": 900},
        }
    )


@pytest.fixture
def two_families(tmp_path):
    copy = tmp_path / "wifi"
    shutil.copytree(WIFI, copy)
    edit(copy / DEVICES, add_second_family)
    edit(copy / SUBSYSTEMS, estimate_uart_in_small_family)
    return copy


def by_family(table: dict) -> dict:
    return {row["family"]: row for row in table["families"]}


def test_a_leaf_has_its_own_estimate_in_each_family(two_families):
    table = estimate_table([two_families], "Uart", TOP)
    assert table["rollUp"] is False
    rows = by_family(table)
    assert set(rows) == {"ZynqUltraScalePlusResources", "SmallFamilyResources"}
    assert rows["ZynqUltraScalePlusResources"]["estimate"] == {"lut": 250, "ff": 200}
    assert rows["SmallFamilyResources"]["estimate"] == {"le": 900}
    assert [r["name"] for r in rows["SmallFamilyResources"]["resources"]] == [
        "le",
        "m9k",
    ]


def test_a_family_s_vendor_is_the_abstract_def_it_specializes(two_families):
    rows = by_family(estimate_table([two_families], "Uart", TOP))
    assert rows["SmallFamilyResources"]["vendor"] == "OtherVendor"
    assert rows["SmallFamilyResources"]["label"] == "SmallFamily"
    assert rows["ZynqUltraScalePlusResources"]["vendor"] == ""  # the fixture's


def test_a_leaf_with_no_estimate_in_a_family_has_none(two_families):
    rows = by_family(estimate_table([two_families], "Tmp117", TOP))
    assert rows["SmallFamilyResources"]["estimate"] is None


def test_a_roll_up_block_is_the_sum_of_its_parts_in_each_family(two_families):
    table = estimate_table([two_families], TOP, TOP)
    assert table["rollUp"] is True
    rows = by_family(table)
    assert rows["SmallFamilyResources"]["used"]["le"] >= 900
    assert rows["SmallFamilyResources"]["estimate"] is None


def test_the_target_is_the_fpga_s_device_and_family(two_families):
    target = estimate_table([two_families], "Uart", TOP)["target"]
    assert target["device"] == "XCZU9EG"
    assert target["family"] == "ZynqUltraScalePlusResources"
    assert target["capacity"]["lut"] == 274080


def test_the_shipped_library_puts_zynq_under_amd():
    library = Path(__file__).resolve().parents[1] / "src" / "hdl_architect" / "library"
    defs = json.loads((library / DEVICES).read_text())["package"]["attributeDefs"]
    named = {d["name"]: d for d in defs}
    assert named["AMDResources"]["isAbstract"] is True
    assert named["ZynqUltraScalePlusResources"]["specializes"] == ["AMDResources"]

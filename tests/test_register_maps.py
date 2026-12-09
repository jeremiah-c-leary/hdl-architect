"""The memory maps as SystemRDL (flow/register_maps.py; decision 14, the user
2026-12-07/08): one addrmap per crossbar, in the gen/regs/ of the container
whose sheet holds it; one per address space, the top. On the design of
test_addresses: two roots (cpu, pcie, each with a map name), a crossbar on
Top whose windows reach a subsystem (its own crossbar, two register files)
and a DMA engine."""

from __future__ import annotations

import shutil

import pytest

from hdl_architect.core.addresses import MemoryMap
from hdl_architect.flow import register_maps
from hdl_architect.flow.register_maps import Maps, files_for, space_name
from test_addresses import FPGA_ONE, design, report_of


@pytest.fixture()
def model_dir(tmp_path):
    shutil.copy(FPGA_ONE / "lib" / "FpgaLib.json", tmp_path)
    return tmp_path


def maps_of(model_dir, missing=()):
    """Every leaf has <entity>_regs, but those in `missing`."""
    report = report_of(model_dir, design())

    def leaf_type(definition):
        if definition in missing:
            return None
        return register_maps.leaf_type_name(definition)

    return Maps(report, leaf_type)


def texts(maps, sheet) -> dict:
    return {each.name: each.text for each in files_for(maps, sheet)}


def placed(text: str) -> list[tuple[str, str, str]]:
    """(type, instance, offset) of each line of an addrmap."""
    found = []
    for line in text.splitlines():
        if "@" in line:
            words = line.split()
            found.append((words[0], words[1], words[3].rstrip(";")))
    return found


def test_a_subsystems_crossbar_is_in_its_own_sheets_files(model_dir):
    files = texts(maps_of(model_dir), "Sub")
    assert list(files) == ["xbar.rdl"]
    assert "addrmap sub__xbar {" in files["xbar.rdl"]
    assert placed(files["xbar.rdl"]) == [
        ("regs_regs", "a", "0x0"),
        ("regs_regs", "b", "0x100"),
    ]


def test_the_tops_crossbar_places_the_subsystem_by_its_crossbar(
    model_dir,
):
    files = texts(maps_of(model_dir), "Top")
    assert placed(files["xbar.rdl"]) == [
        ("sub__xbar", "sub", "0x1000"),
        ("dma_regs", "dma", "0x2000"),
    ]


def test_one_top_per_address_space(model_dir):
    """cpu and pcie name their maps: a space each, named after the map."""
    files = texts(maps_of(model_dir), "Top")
    assert list(files) == ["xbar.rdl", "cpu_root.rdl", "pcie_root.rdl"]
    assert placed(files["cpu_root.rdl"]) == [("top__xbar", "m", "0x80000000")]
    assert placed(files["pcie_root.rdl"]) == [("regs_regs", "m", "0x0")]


def test_a_leaf_without_registers_is_left_out(model_dir):
    files = texts(maps_of(model_dir, missing={"Dma"}), "Top")
    assert placed(files["xbar.rdl"]) == [("sub__xbar", "sub", "0x1000")]


def test_a_crossbar_with_nothing_in_it_is_left_out_of_the_one_above(
    model_dir,
):
    maps = maps_of(model_dir, missing={"Regs"})
    assert texts(maps, "Sub") == {}
    assert placed(texts(maps, "Top")["xbar.rdl"]) == [("dma_regs", "dma", "0x2000")]
    assert any("pcie: nothing it reaches" in warning for warning in maps.warnings)


def a_map(name, part, port):
    return MemoryMap(name, f"Top.{part}.{port}", 0, None, port=port, part=part)


def test_a_parts_roots_share_a_space_named_after_the_part():
    """The user, 2026-12-08: the PS's two root ports are one address space."""
    assert space_name(a_map("PS_FPD_CSR_1", "PS", "FPD_CSR_1")) == "PS"
    assert space_name(a_map("PS_FPD_CSR_2", "PS", "FPD_CSR_2")) == "PS"


def test_a_map_name_of_the_users_own_names_its_space():
    assert space_name(a_map("secure", "PS", "FPD_CSR_1")) == "secure"


@pytest.mark.parametrize(
    "name, written", [("mem", "\\mem"), ("timestamp", "timestamp")]
)
def test_an_instance_named_like_a_keyword_is_escaped(name, written):
    assert register_maps.identifier(name) == written


def test_the_addrmap_a_leafs_rdl_defines():
    text = "addrmap timestamp_regs {\n    reg { } id @ 0x0;\n};"
    assert register_maps.defines_addrmap(text, "timestamp_regs")
    assert not register_maps.defines_addrmap(text, "watchdog_regs")

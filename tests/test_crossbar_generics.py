"""`ha scaffold` sets a crossbar's window generics from the memory map
(flow/crossbar_generics.py; the user, 2026-12-24): for each manager port P,
G_<P>_BASE (the window's absolute address) and G_<P>_BITS (its size in
address bits), where the crossbar is a part. A crossbar part def without
them is left alone; one with some of them is reported.

The design: Top has `cpu : Cpu` (one root at `ROOT_BASE`) wired to
`xbar : Xbar`, whose windows reach `a` (0x0, 4 KiB) and `b` (0x1000, 4 KiB)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import scaffold
from hdl_architect.flow.crossbar_generics import address_bits
from settings_file import set_scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
SUBORDINATE = {"name": "csr", "type": "Axi4LiteSubordinate"}
RESET = {"name": "rst", "type": "ResetIn", "redefines": {"active": "low"}}
BOTH_PORTS = ("m0", "m1")


def make_project(
    tmp_path: Path, generic_ports, root_base: int = 0, base_width: int | None = None
) -> Path:
    """The design, scaffolded; Xbar declares the generics of `generic_ports`,
    its bases LogicVectors `base_width` wide (else Naturals)."""
    design = tmp_path / "design"
    create_design(design, "Top")
    set_scaffold(
        design / "ha.toml",
        f'workspace = "../ws"\ntemplates = "{TEMPLATES}"\nproject = "drone"',
    )
    path = design / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    add_design(doc["package"]["partDefs"], generic_ports, root_base, base_width)
    write_model_file(path, doc)
    return tmp_path


def add_design(part_defs: list, generic_ports, root_base: int, base_width) -> None:
    top = part_defs[0]
    top["parts"] = [
        {"name": "cpu", "type": "Cpu"},
        {"name": "xbar", "type": "Xbar"},
        {"name": "a", "type": "Leaf"},
        {"name": "b", "type": "Leaf"},
    ]
    top["connections"] = [
        {"ends": ["cpu.m0", "xbar.s0"]},
        {"ends": ["xbar.m0", "a.csr"], "attributes": window(0, 0x1000)},
        {"ends": ["xbar.m1", "b.csr"], "attributes": window(0x1000, 0x1000)},
    ]
    part_defs += [cpu(root_base), crossbar(generic_ports, base_width), leaf()]


def cpu(root_base: int) -> dict:
    root = {"name": "m0", "type": "Axi4LiteManagerRoot"}
    root["redefines"] = {"base": root_base}
    return {"name": "Cpu", "specializes": ["HardMacro"], "ports": [root]}


def crossbar(generic_ports, base_width: int | None = None) -> dict:
    return {
        "name": "Xbar",
        "specializes": ["Rtl", "Crossbar"],
        "attributes": window_generics(generic_ports, base_width),
        "ports": [
            {"name": "s0", "type": "Axi4LiteSubordinate"},
            {"name": "m0", "type": "Axi4LiteManager"},
            {"name": "m1", "type": "Axi4LiteManager"},
        ],
    }


def window_generics(ports, base_width: int | None = None) -> list[dict]:
    found = []
    for port in ports:
        found.append(base_generic(port, base_width))
        found.append({"name": f"G_{port}_BITS", "type": "Natural", "default": 0})
    return found


def base_generic(port: str, width: int | None) -> dict:
    base = {"name": f"G_{port}_BASE", "type": "Natural", "default": 0}
    if width is None:
        return base
    return {**base, "type": "LogicVector", "redefines": {"width": width}}


def leaf() -> dict:
    ports = [dict(SUBORDINATE), dict(RESET)]
    return {"name": "Leaf", "specializes": ["Rtl"], "ports": ports}


def window(base: int, size: int) -> list:
    values = {"base": base, "size": size}
    return [{"name": "window", "type": "AddressWindow", "redefines": values}]


def scaffold_it(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def crossbar_instance(project: Path) -> str:
    """The top's VHDL, from the crossbar's instance to its port map."""
    text = (project / "ws" / "fpga" / "top" / "gen" / "rtl" / "top.vhd").read_text()
    start = text.index("u_xbar :")
    return text[start : text.index("port map", start)]


def test_the_windows_become_the_crossbars_generics(tmp_path):
    project = make_project(tmp_path, BOTH_PORTS)
    scaffold_it(project)
    instance = crossbar_instance(project)
    assert "G_m0_BASE => 0," in instance
    assert "G_m0_BITS => 12," in instance
    assert "G_m1_BASE => 4096," in instance
    assert "G_m1_BITS => 12" in instance


def test_the_base_is_absolute(tmp_path):
    """A crossbar passes the full address on, so its windows decode it all."""
    project = make_project(tmp_path, BOTH_PORTS, root_base=0x4000_0000)
    scaffold_it(project)
    instance = crossbar_instance(project)
    assert f"G_m0_BASE => {0x4000_0000}," in instance
    assert f"G_m1_BASE => {0x4000_1000}," in instance


def test_a_crossbar_without_the_generics_is_left_alone(tmp_path, capsys):
    project = make_project(tmp_path, ())
    scaffold_it(project)
    assert "generic map" not in crossbar_instance(project)
    assert "for its window" not in capsys.readouterr().out


def test_a_crossbar_with_some_of_the_generics_is_reported(tmp_path, capsys):
    project = make_project(tmp_path, ("m0",))
    assert scaffold_it(project) == 1
    out = capsys.readouterr().out
    assert "Top.xbar: Xbar has no generic G_m1_BASE for its window" in out
    assert "Top.xbar: Xbar has no generic G_m1_BITS for its window" in out
    assert "G_m0_BITS => 12" in crossbar_instance(project)


def test_a_base_a_natural_cannot_hold_is_reported(tmp_path, capsys):
    project = make_project(tmp_path, BOTH_PORTS, root_base=0x8000_0000)
    assert scaffold_it(project) == 1
    out = capsys.readouterr().out
    assert "window base 0x80000000 is too large for G_m0_BASE" in out
    assert "make it a LogicVector" in out


def test_a_vector_base_holds_a_high_address(tmp_path, capsys):
    project = make_project(tmp_path, BOTH_PORTS, 0xB000_0000, base_width=32)
    scaffold_it(project)
    assert "too large" not in capsys.readouterr().out
    instance = crossbar_instance(project)
    assert 'G_m0_BASE => x"B0000000",' in instance
    assert 'G_m1_BASE => x"B0001000",' in instance
    assert "G_m1_BITS => 12" in instance


def test_a_vector_generic_is_a_std_logic_vector_in_the_entity(tmp_path):
    project = make_project(tmp_path, BOTH_PORTS, 0xB000_0000, base_width=32)
    scaffold_it(project)
    entity = project / "ws" / "components" / "xbar" / "gen" / "rtl" / "xbar_ent.vhd"
    text = entity.read_text()
    assert 'G_m0_BASE : std_logic_vector(31 downto 0) := x"00000000";' in text
    assert "G_m0_BITS : natural := 0;" in text


def test_a_base_wider_than_its_vector_is_reported(tmp_path, capsys):
    project = make_project(tmp_path, BOTH_PORTS, 0xB000_0000, base_width=16)
    assert scaffold_it(project) == 1
    out = capsys.readouterr().out
    assert "Top.xbar: 0xB0000000 needs 32 bits; G_m0_BASE has 16" in out


def test_a_high_base_without_the_generics_is_not_reported(tmp_path, capsys):
    """Only a crossbar that takes its windows as generics needs them to fit."""
    project = make_project(tmp_path, (), root_base=0x8000_0000)
    scaffold_it(project)
    assert "too large" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("size", "bits"), [(1, 0), (4, 2), (256, 8), (0x1000, 12), (0x2000, 13)]
)
def test_a_windows_size_in_address_bits(size, bits):
    assert address_bits(size) == bits

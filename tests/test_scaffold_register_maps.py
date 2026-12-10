"""`ha scaffold` writes the memory maps as SystemRDL (flow/register_maps.py;
decision 14, the user 2026-12-07/08): each container's gen/ is split into
gen/rtl/ and gen/regs/; gen/regs/ holds the .rdl of the crossbars and address
spaces on its sheet, listed in its core. A leaf's own .rdl is found through
its core; one without is left out, with a warning.

The design: Top has `cpu : Cpu` (two root ports, no map names: one address
space), `xbar : Xbar` (a crossbar) whose windows reach `a` and `b`, and `c`
reached straight from the second root. a and b are Rtl blocks, c a
RegisterFile; each has a bus port, so the scaffolder gives each a starter .rdl."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hdl_architect.core.files import write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import scaffold

pytest.importorskip("copier")

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
SUBORDINATE = {"name": "csr", "type": "Axi4LiteSubordinate"}
RESET = {"name": "rst", "type": "ResetIn", "redefines": {"active": "low"}}


@pytest.fixture
def project(tmp_path) -> Path:
    return make_project(tmp_path, add_memory_map)


def make_project(tmp_path: Path, add) -> Path:
    design = tmp_path / "design"
    create_design(design, "Top")
    with (design / "ha.toml").open("a") as settings:
        settings.write(
            f'\n[scaffold]\nworkspace = "../ws"\ntemplates = "{TEMPLATES}"\n'
            'project = "drone"\n'
        )
    path = design / "sysml" / "top.json"
    doc = json.loads(path.read_text())
    add(doc["package"]["partDefs"])
    write_model_file(path, doc)
    scaffold_it(tmp_path)
    return tmp_path


def add_memory_map(part_defs: list) -> None:
    top = part_defs[0]
    top["parts"] = [
        {"name": name, "type": type_name}
        for name, type_name in (("cpu", "Cpu"), ("xbar", "Xbar"), ("a", "Leaf"))
        + (("b", "Leaf"), ("c", "Other"))
    ]
    top["connections"] = [
        {"ends": ["cpu.m0", "xbar.s0"]},
        {"ends": ["xbar.m0", "a.csr"], "attributes": window(0, 0x1000)},
        {"ends": ["xbar.m1", "b.csr"], "attributes": window(0x1000, 0x1000)},
        {"ends": ["cpu.m1", "c.csr"]},
    ]
    part_defs += [
        {
            "name": "Cpu",
            "specializes": ["HardMacro"],
            "ports": [root("m0", 0x8000_0000), root("m1", 0x9000_0000)],
        },
        {
            "name": "Xbar",
            "specializes": ["Rtl", "Crossbar"],
            "ports": [
                {"name": "s0", "type": "Axi4LiteSubordinate"},
                {"name": "m0", "type": "Axi4LiteManager"},
                {"name": "m1", "type": "Axi4LiteManager"},
            ],
        },
        {
            "name": "Leaf",
            "specializes": ["Rtl"],
            "ports": [dict(SUBORDINATE), dict(RESET)],
        },
        {
            "name": "Other",
            "specializes": ["RegisterFile"],
            "ports": [dict(SUBORDINATE), dict(RESET)],
        },
    ]


def root(name: str, base: int) -> dict:
    return {"name": name, "type": "Axi4LiteManagerRoot", "redefines": {"base": base}}


def window(base: int, size: int) -> list:
    values = {"base": base, "size": size}
    return [{"name": "window", "type": "AddressWindow", "redefines": values}]


def scaffold_it(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def gen_of(project: Path) -> Path:
    return project / "ws" / "fpga" / "top" / "gen"


def top_core(project: Path) -> dict:
    text = (gen_of(project) / "top.core").read_text()
    return yaml.safe_load(text.split("\n", 1)[1])


def placed(text: str) -> list[tuple[str, str, str]]:
    """(type, instance, offset) of each line of an addrmap."""
    found = []
    for line in text.splitlines():
        if "@" in line:
            words = line.split()
            found.append((words[0], words[1], words[3].rstrip(";")))
    return found


def test_gen_is_split_into_rtl_and_regs(project):
    gen = gen_of(project)
    assert (gen / "rtl" / "top.vhd").is_file()
    assert not (gen / "top.vhd").exists()
    assert sorted(path.name for path in (gen / "regs").iterdir()) == [
        "cpu_root.rdl",
        "xbar.rdl",
    ]


def test_the_core_lists_them_crossbars_before_the_root(project):
    core = top_core(project)
    assert core["filesets"]["rtl"]["files"] == ["rtl/top.vhd"]
    assert core["filesets"]["regs"] == {
        "files": ["regs/xbar.rdl", "regs/cpu_root.rdl"],
        "file_type": "systemRDLSource",
    }
    assert core["targets"]["default"]["filesets"] == ["rtl", "regs"]


def test_the_crossbar_places_each_leafs_own_addrmap(project):
    text = (gen_of(project) / "regs" / "xbar.rdl").read_text()
    assert "addrmap top__xbar {" in text
    assert placed(text) == [("leaf_regs", "a", "0x0"), ("leaf_regs", "b", "0x1000")]


def test_a_parts_two_roots_are_one_address_space(project):
    """The user, 2026-12-08: named after the part, each root at its base."""
    text = (gen_of(project) / "regs" / "cpu_root.rdl").read_text()
    assert "addrmap cpu_root {" in text
    assert placed(text) == [
        ("top__xbar", "m0", "0x80000000"),
        ("other_regs", "m1", "0x90000000"),
    ]


def test_a_leaf_whose_core_lists_no_rdl_is_left_out(project, capsys):
    """As a block scaffolded before its .rdl was: nothing is written in its
    folder, it is left out of the map's files, and the run warns."""
    folder = project / "ws" / "components" / "other"
    core_file = folder / "other.core"
    core = yaml.safe_load(core_file.read_text().split("\n", 1)[1])
    del core["filesets"]["regs"]
    core_file.write_text("CAPI=2:\n" + yaml.safe_dump(core, sort_keys=False))
    (folder / "regs" / "other.rdl").unlink()
    capsys.readouterr()
    assert scaffold_it(project) == 1
    out = capsys.readouterr().out
    assert "warning: Other: its core lists no .rdl, so it is left out" in out
    text = (gen_of(project) / "regs" / "cpu_root.rdl").read_text()
    assert placed(text) == [("top__xbar", "m0", "0x80000000")]
    assert not (folder / "regs" / "other.rdl").exists()


def test_the_vhdl_of_before_and_rdl_no_longer_made_are_removed(project):
    """gen/ is the scaffolder's own: what it no longer makes goes."""
    gen = gen_of(project)
    (gen / "top.vhd").write_text("-- from before gen/rtl/\n")
    (gen / "regs" / "old_crossbar.rdl").write_text("// from before\n")
    scaffold_it(project)
    assert not (gen / "top.vhd").exists()
    assert not (gen / "regs" / "old_crossbar.rdl").exists()


def test_the_files_compile_with_every_address_worked_out(project):
    """systemrdl-compiler, leaves first (as the cores' dependencies order
    them), then the crossbar, then the root."""
    systemrdl = pytest.importorskip("systemrdl")
    ws = project / "ws"
    compiler = systemrdl.RDLCompiler()
    for name in ("leaf", "other"):
        compiler.compile_file(str(ws / "components" / name / "regs" / f"{name}.rdl"))
    for name in ("xbar", "cpu_root"):
        compiler.compile_file(str(gen_of(project) / "regs" / f"{name}.rdl"))
    found = {
        node.get_path(): node.absolute_address
        for node in compiler.elaborate("cpu_root").descendants()
        if isinstance(node, systemrdl.node.RegNode)
    }
    assert found["cpu_root.m0.a.id"] == 0x8000_0000
    assert found["cpu_root.m0.b.scratchpad"] == 0x8000_1004
    assert found["cpu_root.m1.id"] == 0x9000_0000


def test_a_register_file_is_scaffolded_like_an_rtl_block(project):
    """The user, 2026-12-08: its own folder, core, entity and starter .rdl."""
    folder = project / "ws" / "components" / "other"
    assert (folder / "gen" / "rtl" / "other_ent.vhd").is_file()
    assert (folder / "rtl" / "other_rtl.vhd").is_file()
    assert "--cpuif axi4-lite-flat" in (folder / "regs" / "other.args").read_text()
    core = yaml.safe_load((folder / "other.core").read_text().split("\n", 1)[1])
    assert core["filesets"]["regs"]["files"] == ["regs/other.rdl"]


# ------------------------------------------------------- in a ComponentSubsystem


def add_grouped_map(part_defs: list) -> None:
    """The crossbar and a, b inside `grp : Grp`, a ComponentSubsystem whose
    bus port the CPU's first root reaches."""
    add_memory_map(part_defs)
    top = part_defs[0]
    top["parts"] = [
        {"name": "cpu", "type": "Cpu"},
        {"name": "grp", "type": "Grp"},
        {"name": "c", "type": "Other"},
    ]
    inside = top["connections"][1:3]
    top["connections"] = [
        {"ends": ["cpu.m0", "grp.csr"]},
        {"ends": ["cpu.m1", "c.csr"]},
    ]
    part_defs.append(
        {
            "name": "Grp",
            "specializes": ["ComponentSubsystem"],
            "ports": [dict(SUBORDINATE)],
            "parts": [
                {"name": "xbar", "type": "Xbar"},
                {"name": "a", "type": "Leaf"},
                {"name": "b", "type": "Leaf"},
            ],
            "bindings": [{"ends": ["csr", "xbar.s0"]}],
            "connections": inside,
        }
    )


def test_a_component_subsystems_crossbar_rdl_is_in_its_gen(tmp_path):
    """Decision 19: components/grp/gen/regs/, listed in its core."""
    project = make_project(tmp_path, add_grouped_map)
    folder = project / "ws" / "components" / "grp"
    text = (folder / "gen" / "regs" / "xbar.rdl").read_text()
    assert placed(text) == [("leaf_regs", "a", "0x0"), ("leaf_regs", "b", "0x1000")]
    core = yaml.safe_load((folder / "grp.core").read_text().split("\n", 1)[1])
    regs = core["filesets"]["regs"]["files"]
    assert regs == ["regs/leaf.rdl", "gen/regs/xbar.rdl"]
    root_text = (gen_of(project) / "regs" / "cpu_root.rdl").read_text()
    assert placed(root_text)[0] == ("grp__xbar", "m0", "0x80000000")


# ---------------------------------------------------------------- the leaves


def test_a_new_leafs_entity_follows_the_model_and_its_architecture_stays(project):
    """Decision 19: gen/rtl/<entity>_ent.vhd every run; rtl/<entity>_rtl.vhd
    (its outputs tied off, to compile and simulate) is the designer's."""
    folder = project / "ws" / "components" / "leaf"
    architecture = folder / "rtl" / "leaf_rtl.vhd"
    assert "csr_awready <= '0';" in architecture.read_text()
    architecture.write_text("-- the designer's own\n")
    entity = folder / "gen" / "rtl" / "leaf_ent.vhd"
    entity.write_text("-- stale\n")
    scaffold_it(project)
    assert "entity leaf is" in entity.read_text()
    assert architecture.read_text() == "-- the designer's own\n"


# ---------------------------------------------------------------- a wrapped IP


def make_other_a_vendor_ip(part_defs: list) -> None:
    add_memory_map(part_defs)
    other = next(each for each in part_defs if each["name"] == "Other")
    other["specializes"] = ["VendorIp"]


def test_a_wrapped_ip_gets_an_example_rdl_and_it_is_placed(tmp_path):
    """The user, 2026-12-09: a wrapped IP with a bus port gets an example
    regs/<entity>.rdl, listed in its core, to fill in from the IP's
    documentation; the memory map places it like any block's."""
    project = make_project(tmp_path, make_other_a_vendor_ip)
    folder = project / "ws" / "vendor_ip" / "other"
    example = (folder / "regs" / "other.rdl").read_text()
    assert "addrmap other_regs" in example
    assert "EXAMPLE" in example
    assert "regs/other.rdl" in (folder / "other.core").read_text()
    assert not (folder / "regs" / "other.args").exists()  # never PeakRDL VHDL
    text = (gen_of(project) / "regs" / "cpu_root.rdl").read_text()
    assert ("other_regs", "m1", "0x90000000") in placed(text)

"""A ComponentSubsystem (flow/component_subsystem.py; the user, 2026-12-06): a
subsystem that is one component. `ha scaffold` writes one folder under the
components folder, with one core and one VHDL library; its own parts' files
are in it. A part def used in it and anywhere else is a design issue, flagged
in HA's Package window (core/def_report.py)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hdl_architect.core import ops
from hdl_architect.core.def_report import definitions_report, level_by_folders
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.new_design import create_design
from hdl_architect.flow import scaffold

pytest.importorskip("copier")

TOP = "Top"
COMPOSITE = "ImuCtrl"
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
CLOCK_AND_RESET = [
    {"name": "clk", "type": "ClockIn"},
    {"name": "rst", "type": "ResetIn"},
]


@pytest.fixture
def project(tmp_path):
    """design/: Top has `imu : ImuCtrl`, a ComponentSubsystem with `seq :
    ImuSeq` (Rtl) and `regs : Regs` (RegisterFile); ws/ is its workspace."""
    design = tmp_path / "design"
    create_design(design, TOP)
    with (design / "ha.toml").open("a") as settings:
        settings.write(
            f'\n[scaffold]\nworkspace = "../ws"\ntemplates = "{TEMPLATES}"\n'
            'project = "drone"\n'
        )
    edit_model(design, add_composite)
    return tmp_path


def edit_model(design: Path, change) -> None:
    path = design / "top.json"
    doc = json.loads(path.read_text())
    change(doc["package"]["partDefs"])
    write_model_file(path, doc)


def add_composite(part_defs: list) -> None:
    top = part_defs[0]
    top["ports"] = clock_and_reset()
    top["parts"] = [{"name": "imu", "type": COMPOSITE}]
    top["bindings"] = bindings_to("imu")
    part_defs += [
        {
            "name": COMPOSITE,
            "specializes": ["ComponentSubsystem"],
            "ports": clock_and_reset(),
            "parts": [
                {"name": "seq", "type": "ImuSeq"},
                {"name": "regs", "type": "Regs"},
            ],
            "bindings": bindings_to("seq") + bindings_to("regs"),
        },
        {"name": "ImuSeq", "specializes": ["Rtl"], "ports": clock_and_reset()},
        {"name": "Regs", "specializes": ["RegisterFile"], "ports": clock_and_reset()},
    ]


def clock_and_reset() -> list:
    return [dict(port) for port in CLOCK_AND_RESET]


def bindings_to(part: str) -> list:
    return [
        {"ends": [port["name"], f"{part}.{port['name']}"]} for port in CLOCK_AND_RESET
    ]


def scaffold_design(project: Path) -> int:
    return scaffold.main(["--config", str(project / "design" / "ha.toml")])


def folder_of(project: Path) -> Path:
    return project / "ws" / "components" / "imu_ctrl"


# ---------------------------------------------------------------- ha scaffold


def test_one_folder_one_core_one_library(project):
    assert scaffold_design(project) == 0
    folder = folder_of(project)
    core = yaml.safe_load((folder / "imu_ctrl.core").read_text().split("\n", 1)[1])
    fileset = core["filesets"]["rtl"]
    assert fileset["logical_name"] == "imu_ctrl_lib"
    assert fileset["files"] == [
        f"rtl/{name}_{suffix}.vhd"
        for name in ("imu_seq", "regs", "imu_ctrl")
        for suffix in ("ent", "rtl")
    ]
    architecture = (folder / "rtl" / "imu_ctrl_rtl.vhd").read_text()
    assert "u_seq : entity imu_ctrl_lib.imu_seq" in architecture
    components = project / "ws" / "components"
    assert sorted(each.name for each in components.iterdir()) == ["imu_ctrl"]
    top_core = (project / "ws" / "fpga" / "top" / "gen" / "top.core").read_text()
    assert "acme:drone:imu_ctrl" in top_core


def test_its_parts_architectures_are_kept_the_rest_regenerated(project):
    scaffold_design(project)
    rtl = folder_of(project) / "rtl"
    (rtl / "imu_seq_rtl.vhd").write_text("-- the designer's own\n")
    (rtl / "imu_ctrl_rtl.vhd").write_text("-- edited by hand\n")
    assert scaffold_design(project) == 0
    assert (rtl / "imu_seq_rtl.vhd").read_text() == "-- the designer's own\n"
    assert "architecture structural" in (rtl / "imu_ctrl_rtl.vhd").read_text()


def test_a_shared_part_def_is_a_component_of_its_own(project, capsys):
    edit_model(project / "design", share_the_sequencer)
    assert scaffold_design(project) == 0
    assert (project / "ws" / "components" / "imu_seq").is_dir()
    core = (folder_of(project) / "imu_ctrl.core").read_text()
    assert "acme:drone:imu_seq" in core, "a dependency, not one of its files"
    assert "rtl/imu_seq_ent.vhd" not in core
    assert "so it is a component of its own" in capsys.readouterr().out


def share_the_sequencer(part_defs: list) -> None:
    top = part_defs[0]
    top["parts"].append({"name": "seq2", "type": "ImuSeq"})
    top["bindings"] += bindings_to("seq2")


def test_the_old_subsystem_folder_is_reported(project, capsys):
    edit_model(project / "design", make_it_a_subsystem)
    scaffold_design(project)
    edit_model(project / "design", make_it_a_component_subsystem)
    assert scaffold_design(project) == 1
    out = capsys.readouterr().out
    assert "subsystems/imu_ctrl has a core of the same name" in out
    assert "ImuSeq: components/imu_seq is from before" in out
    assert (project / "ws" / "subsystems" / "imu_ctrl").is_dir(), "never deleted"


def make_it_a_subsystem(part_defs: list) -> None:
    part_defs[1]["specializes"] = ["Subsystem"]


def make_it_a_component_subsystem(part_defs: list) -> None:
    part_defs[1]["specializes"] = ["ComponentSubsystem"]


@pytest.mark.skipif(shutil.which("ghdl") is None, reason="needs GHDL")
def test_its_files_compile_in_the_cores_order(project):
    scaffold_design(project)
    folder = folder_of(project)
    core = yaml.safe_load((folder / "imu_ctrl.core").read_text().split("\n", 1)[1])
    files = [str(folder / name) for name in core["filesets"]["rtl"]["files"]]
    work = ["--std=08", "--work=imu_ctrl_lib", f"--workdir={folder}"]
    subprocess.run(["ghdl", "-a", *work, *files], check=True)


# ---------------------------------------------------------------- HA's Package window


def test_the_package_window_flags_a_shared_part_def(project):
    design = project / "design"
    edit_model(design, share_the_sequencer)
    report = definitions_report(
        ops.Model(read_model_files([design])), level_by_folders([])
    )
    rows = {row["name"]: row for row in report["definitions"]}
    assert rows["ImuSeq"]["problems"] == [
        "used in ComponentSubsystem TopSys::ImuCtrl and in TopSys::Top: "
        "it should be a component of its own"
    ]
    assert rows["Regs"]["problems"] == []

"""`ha scaffold` writes the workspace's doit tasks (the user, 2026-12-30):
gen/doit_tasks.py every run, dodo.py and the test's waiver file once."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest
from test_ip_scaffold import project, scaffold_design, scaffold_ip  # noqa: F401

from hdl_architect.flow import elfws_ha, register_maps

WAIVERS = Path("fpga") / "drone_fpga" / "waivers" / "platform_test.yaml"


def scaffold(folder: Path) -> Path:
    scaffold_ip(folder)
    scaffold_design(folder)
    return folder / "ws"


def test_the_tasks_file_is_generated_with_workspace_paths(project):  # noqa: F811
    ws = scaffold(project)
    text = (ws / "gen" / "doit_tasks.py").read_text()
    compile(text, "doit_tasks.py", "exec")
    assert "CONFIG = '../design/ha.toml'" in text
    assert "TOP_CORE = 'acme:drone:drone_fpga:0.1.0'" in text
    assert str(project) not in text, "no absolute paths"
    assert f"'waivers': '{WAIVERS.as_posix()}'" in text


def test_a_second_run_gives_the_same_tasks_file(project):  # noqa: F811
    ws = scaffold(project)
    first = (ws / "gen" / "doit_tasks.py").read_text()
    scaffold_design(project)
    assert (ws / "gen" / "doit_tasks.py").read_text() == first


def test_dodo_and_the_waivers_are_written_once(project):  # noqa: F811
    ws = scaffold(project)
    assert "from doit_tasks import *" in (ws / "dodo.py").read_text()
    assert "suppress:" in (ws / WAIVERS).read_text()
    (ws / "dodo.py").write_text("# mine\n")
    (ws / WAIVERS).write_text("# mine too\n")
    scaffold_design(project)
    assert (ws / "dodo.py").read_text() == "# mine\n"
    assert (ws / WAIVERS).read_text() == "# mine too\n"


def doit_list(ws: Path, *options: str) -> str:
    command = [sys.executable, "-m", "doit", "list", *options]
    return subprocess.run(command, cwd=ws, capture_output=True, text=True).stdout


def test_doit_lists_the_tasks_and_the_platform_test(project):  # noqa: F811
    pytest.importorskip("doit")
    ws = scaffold(project)
    names = [line.split()[0] for line in doit_list(ws).splitlines()]
    assert names == [
        "build",
        "check",
        "compile",
        "fmt",
        "regen",
        "regs",
        "sdd",
        "stacv",
        "test",
    ]
    every = doit_list(ws, "--all")
    assert "test:platform" in every
    assert "fmt:check" in every and "fmt:fix" in every


def doit(ws: Path, task: str) -> subprocess.CompletedProcess:
    command = [sys.executable, "-m", "doit", task]
    return subprocess.run(command, cwd=ws, capture_output=True, text=True)


TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
BLOCK_RDL = Path("components") / "sys_ctrl" / "regs" / "sys_ctrl.rdl"
GEN_RDL = Path("components") / "sys_ctrl" / "gen" / "regs" / "made_by_ha.rdl"


def needs_rdlfmt():
    pytest.importorskip("doit")
    if shutil.which("rdlfmt") is None:
        pytest.skip("rdlfmt is not installed")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def junit_failures(ws: Path) -> list[str]:
    root = ElementTree.parse(ws / "build" / "reports" / "fmt.xml").getroot()
    cases = root.iter("testcase")
    return [case.get("name") for case in cases if case.find("failure") is not None]


def test_the_starter_rdl_is_in_rdlfmt_style(tmp_path):
    needs_rdlfmt()
    rdl = tmp_path / "sys_ctrl.rdl"
    rdl.write_text(register_maps.starter_rdl(TEMPLATES, "SysCtrl"))
    assert subprocess.run(["rdlfmt", "--check", str(rdl)]).returncode == 0


def test_fmt_check_fails_on_an_unformatted_rdl_and_fmt_fixes_it(project):  # noqa: F811
    needs_rdlfmt()
    ws = scaffold(project)
    starter = register_maps.starter_rdl(TEMPLATES, "SysCtrl")
    messy = starter.replace("\n    ", "\n  ")
    write(ws / BLOCK_RDL, starter)
    write(ws / GEN_RDL, messy)  # HA's own: never formatted or checked here
    assert doit(ws, "fmt:check").returncode == 0
    write(ws / BLOCK_RDL, messy)
    assert doit(ws, "fmt:check").returncode != 0
    assert junit_failures(ws) == [BLOCK_RDL.as_posix()]
    assert doit(ws, "fmt").returncode == 0
    assert (ws / BLOCK_RDL).read_text() == starter
    assert (ws / GEN_RDL).read_text() == messy
    assert junit_failures(ws) == []


def test_the_ha_parser_is_copied_and_the_sdd_task_checks_with_it(project):  # noqa: F811
    """`doit sdd`: ha gen sdd into build/sdd/, then ELFWS on its log with
    doc/sdd/sdd_waivers.yaml (the user, 2026-12-31)."""
    ws = scaffold(project)
    copied = (ws / "gen" / "elfws_ha.py").read_text()
    assert copied == Path(elfws_ha.__file__).read_text()
    text = (ws / "gen" / "doit_tasks.py").read_text()
    assert 'SDD = Path("doc") / "sdd"' in text
    assert "elfws report --parser {HA_PARSER}" in text
    assert "echo '$ {command}' > {log}" in text


TOP = Path("fpga") / "drone_fpga"


def generated_tasks(ws: Path):
    """The generated tasks file as a module, to call its helpers."""
    spec = importlib.util.spec_from_file_location(
        "doit_tasks", ws / "gen" / "doit_tasks.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_knows_where_vivado_leaves_its_logs(project):  # noqa: F811
    """`doit build` (the user, 2026-12-31): the synth target, then ELFWS on
    Vivado's synth and impl logs, each with a waiver file written once."""
    ws = scaffold(project)
    tasks = generated_tasks(ws)
    name = "acme_drone_drone_fpga_0.1.0"
    assert tasks.SYNTH_BUILD["target"] == "synth"
    assert tasks.SYNTH_BUILD["runs"] == f"{name}/synth-vivado/{name}.runs"
    assert tasks.SYNTH_BUILD["bitstream"] == "impl_1/drone_fpga.bit"
    assert tasks.SYNTH_BUILD["waivers"] == (TOP / "waivers").as_posix()
    for log in ("vivado_synth", "vivado_impl", "ha_check"):
        assert "suppress:" in (ws / TOP / "waivers" / f"{log}.yaml").read_text()
    assert tasks.CHECK_WAIVERS == (TOP / "waivers" / "ha_check.yaml").as_posix()


def test_check_turns_each_finding_into_a_warning_line(project):  # noqa: F811
    tasks = generated_tasks(scaffold(project))
    finding = {"element": "Sample", "detail": "no description yet"}
    rule = {"id": "scenario_001", "findings": [finding]}
    root = {"rules": [], "activities": [{"rules": [rule], "activities": []}]}
    lines = tasks.finding_lines(root)
    assert lines == ["warning: scenario_001: Sample: no description yet"]


def test_regen_sees_a_changed_a_new_and_a_deleted_file(project):  # noqa: F811
    tasks = generated_tasks(scaffold(project))
    before = {"a": "1", "b": "2", "gone": "3"}
    after = {"a": "1", "b": "changed", "new": "4"}
    assert tasks.changed_files(before, after) == ["b", "gone", "new"]


def test_the_stacv_task_has_one_subtask_per_interface(project):  # noqa: F811
    pytest.importorskip("doit")
    ws = scaffold(project)
    folder = ws / TOP / "stacv" / "adc0_spi"
    folder.mkdir(parents=True)
    (folder / "interface.toml").write_text("# an interface\n")
    assert "stacv:adc0_spi" in doit_list(ws, "--all")


def test_build_takes_one_waiver_file_per_block_as_well(
    project, monkeypatch  # noqa: F811
):
    ws = scaffold(project)
    (ws / TOP / "waivers" / "vivado_synth_sys_ctrl.yaml").write_text("suppress:\n")
    tasks = generated_tasks(ws)
    monkeypatch.chdir(ws)
    waivers = (TOP / "waivers").as_posix()
    assert tasks.step_waivers("synth") == [
        f"{waivers}/vivado_synth.yaml",
        f"{waivers}/vivado_synth_sys_ctrl.yaml",
    ]
    assert tasks.step_waivers("impl") == [f"{waivers}/vivado_impl.yaml"]

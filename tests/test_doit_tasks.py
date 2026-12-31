"""`ha scaffold` writes the workspace's doit tasks (the user, 2026-12-30):
gen/doit_tasks.py every run, dodo.py and the test's waiver file once."""

from __future__ import annotations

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
    assert names == ["compile", "fmt", "regs", "sdd", "test"]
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

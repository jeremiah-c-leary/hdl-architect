"""`ha scaffold` writes the workspace's doit tasks (the user, 2026-12-30):
gen/doit_tasks.py every run, dodo.py and the test's waiver file once."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from test_ip_scaffold import project, scaffold_design, scaffold_ip  # noqa: F401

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
    assert names == ["compile", "regs", "sdd", "test"]
    assert "test:platform" in doit_list(ws, "--all")

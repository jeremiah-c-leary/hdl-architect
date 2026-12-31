"""The ELFWS parser for ha's own logs (the user, 2026-12-31): `doit sdd`
checks ha gen sdd's warnings with ELFWS and the waivers in doc/sdd/, as the
tests' logs are checked."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from hdl_architect.flow import elfws_ha
from hdl_architect.sdd.scaffold import WAIVER_TEXT

LOG = """\
$ ha gen sdd --config ../design/ha.toml
warning: 4.2: nothing takes pulse at ADC.CH1 yet
warning: scenario_001: Sample: no description
warning: 'title_page' should hold keys (key: value)
"""
WAIVE_4_2 = """\
suppress:
  rules:
    "4.2":
      - msg: nothing takes pulse at ADC.CH1 yet
        comment: one channel is followed; the others are alike
"""


def messages(text: str) -> list[tuple[str, str]]:
    found = elfws_ha.extract_warnings(text.splitlines(keepends=True))
    return [(item.get_id(), item.get_message()) for item in found.get_warnings()]


def test_each_warning_is_named_by_its_section_or_rule():
    assert messages(LOG) == [
        ("4.2", "nothing takes pulse at ADC.CH1 yet"),
        ("scenario_001", "Sample: no description"),
        ("warning", "'title_page' should hold keys (key: value)"),
    ]


def test_an_error_or_a_crash_is_reported_so_it_cannot_pass():
    log = "$ ha gen sdd\nerror: needs ha.toml\nTraceback (most recent call last):\n"
    assert [warning_id for warning_id, _ in messages(log)] == ["error", "error"]


def test_a_clean_log_is_still_recognised_by_its_command_line():
    assert elfws_ha.is_logfile(["$ ha gen sdd --config ha.toml\n"])
    assert not elfws_ha.is_logfile(["# vsim -c\n"])


def elfws_report(tmp_path: Path, log: str, waivers: str):
    pytest.importorskip("elfws")
    (tmp_path / "sdd.log").write_text(log)
    (tmp_path / "waivers.yaml").write_text(waivers)
    parser = Path(elfws_ha.__file__)
    command = [sys.executable, "-m", "elfws", "report", "--parser", str(parser)]
    command += ["sdd.log", "waivers.yaml", "sdd.elfws.txt"]
    return subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)


def test_elfws_passes_a_clean_log_with_the_scaffold_s_waivers(tmp_path):
    result = elfws_report(tmp_path, "$ ha gen sdd\n", WAIVER_TEXT)
    assert result.returncode == 0, result.stdout + result.stderr


def test_elfws_fails_on_a_warning_no_rule_waives(tmp_path):
    log = "$ ha gen sdd\nwarning: 4.2: nothing takes pulse at ADC.CH1 yet\n"
    assert elfws_report(tmp_path, log, WAIVER_TEXT).returncode != 0
    assert elfws_report(tmp_path, log, WAIVE_4_2).returncode == 0

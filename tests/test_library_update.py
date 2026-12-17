"""`ha update-library` (core/library_update.py; the user, 2026-12-17): the
design's copy of HA's library brought up to date, the old copy kept beside
it as NAME.json.old, which no model loader reads."""

from __future__ import annotations

from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.files import read_model_files
from hdl_architect.core.new_design import STANDARD_LIBRARY, create_design

TOP = "SensorHubFpga"
OLD_TEXT = '{"schemaVersion": "0.1", "package": {"name": "PartKinds"}}\n'


@pytest.fixture
def design(tmp_path, monkeypatch):
    """A new design, run from its folder (ha.toml there), with an old
    part_kinds.json and no part_metadata.json."""
    create_design(tmp_path, TOP, "XCZU1CG")
    library = tmp_path / "sysml" / "library"
    (library / "part_kinds.json").write_text(OLD_TEXT)
    (library / "part_metadata.json").unlink()
    monkeypatch.chdir(tmp_path)
    return library


def shipped(name: str) -> str:
    return (STANDARD_LIBRARY / name).read_text()


def test_missing_files_are_added_and_old_ones_replaced_and_kept(design, capsys):
    assert ha(["update-library"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == [
        "[UPDATED] sysml/library/part_kinds.json (the old copy is kept as "
        "sysml/library/part_kinds.json.old)",
        "[ADDED] sysml/library/part_metadata.json",
    ]
    assert lines[-1] == (
        "sysml/library: 2 file(s) copied from HA's library; reload HA 2"
    )
    assert (design / "part_kinds.json").read_text() == shipped("part_kinds.json")
    assert (design / "part_kinds.json.old").read_text() == OLD_TEXT
    assert (design / "part_metadata.json").read_text() == shipped("part_metadata.json")


def test_a_second_run_finds_nothing_and_a_taken_old_name_is_numbered(design, capsys):
    (design / "part_kinds.json.old").write_text("an earlier copy")
    assert ha(["update-library"]) == 0
    assert (design / "part_kinds.json.old").read_text() == "an earlier copy"
    assert (design / "part_kinds.json.old.1").read_text() == OLD_TEXT
    capsys.readouterr()
    assert ha(["update-library"]) == 0
    assert capsys.readouterr().out == ("sysml/library: up to date with HA's library\n")


def test_check_changes_nothing_and_fails_when_something_differs(design, capsys):
    assert ha(["update-library", "--check"]) == 1
    out = capsys.readouterr().out
    assert "[UPDATED] sysml/library/part_kinds.json (differs from HA's)" in out
    assert "2 file(s) differ (ha update-library copies them)" in out
    assert (design / "part_kinds.json").read_text() == OLD_TEXT
    assert ha(["update-library"]) == 0
    assert ha(["update-library", "--check"]) == 0


def test_the_kept_old_copy_is_not_read_as_a_model_file(design):
    assert ha(["update-library"]) == 0
    files = read_model_files([design.parent])
    assert not [name for name in files if ".old" in str(name)]


def test_a_library_folder_at_the_design_s_top_is_found(tmp_path, monkeypatch, capsys):
    """The drone's layout: library/ beside the model files, not in sysml/."""
    library = tmp_path / "library"
    library.mkdir()
    (library / "port_defs.json").write_text(shipped("port_defs.json"))
    (tmp_path / "gen" / "library").mkdir(parents=True)  # never touched
    monkeypatch.chdir(tmp_path)
    assert ha(["update-library", "--path", "."]) == 0
    added = sorted(path.name for path in library.iterdir())
    assert added == sorted(path.name for path in STANDARD_LIBRARY.glob("*.json"))
    assert not list((tmp_path / "gen" / "library").iterdir())


def test_no_library_folder_is_an_error(tmp_path, capsys):
    assert ha(["update-library", "--path", str(tmp_path)]) == 1
    assert "no library folder found" in capsys.readouterr().err


def test_the_editor_and_operations_point_at_the_command():
    source = Path(__file__).parent.parent / "src" / "hdl_architect"
    for name in (
        "core/development_ops.py",
        "core/interface_standard_ops.py",
        "core/vendor_document_ops.py",
        "editor/static/developmentstatus.js",
        "editor/static/partdatasheettab.js",
    ):
        assert "ha update-library" in (source / name).read_text(), name

"""ha.toml's [board] traces: the board's trace files, copied into the top's
gen/board_traces/ by `ha scaffold` (the user, 2026-12-31)."""

from __future__ import annotations

from pathlib import Path

from test_doit_tasks import TOP, generated_tasks, scaffold
from test_ip_scaffold import ha_toml, project, scaffold_design  # noqa: F401

from hdl_architect.flow import board_traces

TRACES = '[[trace]]\nname = "adc0_sclk"\ndevice_pin = "adc0_sclk"\n'


def write_traces(folder: Path, name: str, text: str = TRACES) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)
    return folder / name


def list_traces(folder: Path, *names: str) -> None:
    listed = ", ".join(f'"../board_traces/{name}"' for name in names)
    with open(ha_toml(folder), "a") as f:
        f.write(f"\n[board]\ntraces = [{listed}]\n")


def copies(ws: Path) -> Path:
    return ws / TOP / board_traces.FOLDER


def test_a_missing_file_is_named(tmp_path):
    found = board_traces.problems([str(tmp_path / "board.toml")])
    assert found == [f"[board] traces: {tmp_path / 'board.toml'} not found"]


def test_two_files_with_one_name_would_clash(tmp_path):
    first = write_traces(tmp_path / "a", "board.toml")
    second = write_traces(tmp_path / "b", "board.toml")
    found = board_traces.problems([str(first), str(second)])
    assert len(found) == 1 and "the same name" in found[0]


def test_copy_reports_only_what_changed(tmp_path):
    source = write_traces(tmp_path / "board_traces", "board.toml")
    top = tmp_path / "top"
    assert board_traces.copy([str(source)], top) == ["copied board.toml"]
    assert board_traces.copy([str(source)], top) == []
    source.write_text(TRACES + "# a board value\n")
    assert board_traces.copy([str(source)], top) == ["updated board.toml"]
    assert (top / board_traces.FOLDER / "board.toml").read_text() == (
        source.read_text()
    )


def test_a_copy_no_longer_listed_is_deleted(tmp_path):
    first = write_traces(tmp_path / "board_traces", "rev_a.toml")
    second = write_traces(tmp_path / "board_traces", "rev_b.toml")
    top = tmp_path / "top"
    board_traces.copy([str(first), str(second)], top)
    changes = board_traces.copy([str(second)], top)
    assert changes == ["deleted rev_a.toml (no longer listed)"]
    assert [p.name for p in (top / board_traces.FOLDER).iterdir()] == ["rev_b.toml"]


def test_scaffold_copies_each_listed_file_into_the_top(project):  # noqa: F811
    write_traces(project / "board_traces", "sensor_hub.toml")
    write_traces(project / "board_traces", "rev_b.toml", TRACES + "# rev B\n")
    list_traces(project, "sensor_hub.toml", "rev_b.toml")
    ws = scaffold(project)
    assert (copies(ws) / "sensor_hub.toml").read_text() == TRACES
    assert (copies(ws) / "rev_b.toml").read_text() == TRACES + "# rev B\n"


def test_scaffold_stops_before_writing_when_a_file_is_missing(
    project, capsys  # noqa: F811
):
    list_traces(project, "sensor_hub.toml")
    assert scaffold_design(project) == 1
    assert "sensor_hub.toml not found" in capsys.readouterr().err
    assert not (project / "ws").exists()


def test_without_the_key_nothing_is_copied(project):  # noqa: F811
    ws = scaffold(project)
    assert not copies(ws).exists()


def test_stacv_depends_on_the_board_file_an_interface_names(
    project, monkeypatch  # noqa: F811
):
    write_traces(project / "board_traces", "sensor_hub.toml")
    list_traces(project, "sensor_hub.toml")
    ws = scaffold(project)
    folder = ws / TOP / "stacv" / "adc0_spi"
    folder.mkdir(parents=True)
    named = 'traces = "../../gen/board_traces/sensor_hub.toml"\n'
    (folder / "interface.toml").write_text(named)
    (folder / "part.toml").write_text("")
    tasks = generated_tasks(ws)
    monkeypatch.chdir(ws)
    stacv = (TOP / "stacv" / "adc0_spi").as_posix()
    assert tasks.stacv_inputs(TOP / "stacv" / "adc0_spi") == [
        (TOP / "gen" / "board_traces" / "sensor_hub.toml").as_posix(),
        f"{stacv}/interface.toml",
        f"{stacv}/part.toml",
    ]


def test_stacv_keeps_an_interface_s_own_traces_file(project, monkeypatch):  # noqa: F811
    ws = scaffold(project)
    folder = ws / TOP / "stacv" / "adc0_spi"
    folder.mkdir(parents=True)
    (folder / "interface.toml").write_text('traces = "traces.toml"\n')
    (folder / "traces.toml").write_text(TRACES)
    tasks = generated_tasks(ws)
    monkeypatch.chdir(ws)
    stacv = (TOP / "stacv" / "adc0_spi").as_posix()
    assert tasks.stacv_inputs(TOP / "stacv" / "adc0_spi") == [
        f"{stacv}/interface.toml",
        f"{stacv}/traces.toml",
    ]

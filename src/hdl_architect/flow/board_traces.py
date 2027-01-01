"""The board's trace files: ha.toml's [board] traces, copied into the workspace.

    [board]
    traces = ["../board_traces/sensor_hub.toml"]

Each file is stacv's traces format, written by HW engineering outside the
workspace (the user, 2026-12-31). `ha scaffold` copies each one, under its
own name, into the top's gen/board_traces/, and each interface's
`interface.toml` names the copy it uses (`traces = "../../gen/board_traces/
sensor_hub.toml"`). stacv picks each interface's traces from a file by their
pins, so one file holds every trace on the board.

HA reads nothing in the files: it copies them. A listed file that is missing,
or two with the same name, stop the scaffold before it writes anything. A copy
whose file is no longer listed is deleted.
"""

from __future__ import annotations

from pathlib import Path

FOLDER = Path("gen") / "board_traces"


def problems(paths: list[str]) -> list[str]:
    """What stops the copy: a missing file, or two files with one name."""
    found = []
    seen = {}
    for path in map(Path, paths):
        if not path.is_file():
            found.append(f"[board] traces: {path} not found")
        if path.name in seen:
            found.append(
                f"[board] traces: {seen[path.name]} and {path} have the same "
                "name, so their copies would clash"
            )
        seen.setdefault(path.name, path)
    return found


def copy(paths: list[str], top_folder: Path) -> list[str]:
    """Each file copied into <top>/gen/board_traces/ (when it differs), and
    each copy no longer listed deleted; what changed, one line each."""
    folder = top_folder / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    changes = [copy_one(Path(path), folder) for path in paths]
    changes += delete_unlisted(paths, folder)
    return [change for change in changes if change]


def copy_one(source: Path, folder: Path) -> str | None:
    target = folder / source.name
    text = source.read_bytes()
    if target.is_file() and target.read_bytes() == text:
        return None
    what = "updated" if target.is_file() else "copied"
    target.write_bytes(text)
    return f"{what} {source.name}"


def delete_unlisted(paths: list[str], folder: Path) -> list[str]:
    listed = {Path(path).name for path in paths}
    deleted = []
    for copy_file in sorted(folder.glob("*.toml")):
        if copy_file.name not in listed:
            copy_file.unlink()
            deleted.append(f"deleted {copy_file.name} (no longer listed)")
    return deleted

"""`ha.toml`: the settings of the `ha` commands for one project (like pyproject.toml).

    [model]
    paths = ["."]                    # model search path
    top = "WifiPacketRouterFpga"     # top-level part def

    [scaffold]
    workspace = "ws"                 # where the workspace is created / updated
    templates = "../../templates"    # the team's Copier templates
    project = "wifi"                 # project name (first scaffold only)

    Left out, workspace is "ws" next to ha.toml and templates HA's own
    (scaffold_defaults); `ha new` writes every section.

    [ip]
    paths = ["ip"]                   # IP folders (HA 2's IP mode; the user, 2026-12-04)

    [vip]
    paths = ["vip"]                  # verification IP folders: FuseSoC finds
                                     # their cores in place (the user, 2026-12-30)

    [requirements]                   # ha import-requirements (SDD section 6)
    file = "requirements.reqif"      # the requirements tool's ReqIF
    id = "External ID"               # the attribute holding a requirement's ID
    text = "Requirement Text"        # the attribute holding its text

    [board]                          # ha scaffold
    traces = ["../board_traces/sensor_hub.toml"]  # the board's trace files
                                     # (stacv's traces format), copied into
                                     # the top's gen/board_traces/ (the user,
                                     # 2026-12-31)

Paths are relative to the file. The [ip] paths are part of the model, so
every command reads them with [model] paths (each IP is a model file). The
[vip] paths are not: verification IP has no model file; `ha scaffold` adds
each folder to the workspace's fusesoc.conf, so nothing is copied.

Commands find the file with --config, or
look for ha.toml in the current directory and its parents. Command-line
options override the file. Unknown sections or keys are errors (a typo must
not be silently ignored).
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from hdl_architect.core.model import ModelError

NAME = "ha.toml"
# section -> key -> (type, is a path or list of paths)
KEYS = {
    "model": {"paths": (list, True), "top": (str, False)},
    "scaffold": {
        "workspace": (str, True),
        "templates": (str, True),
        "project": (str, False),
    },
    "ip": {"paths": (list, True)},
    "vip": {"paths": (list, True)},
    "requirements": {"file": (str, True), "id": (str, False), "text": (str, False)},
    "board": {"traces": (list, True)},
}


# HA's own Copier templates: the checkout's templates/ (they are not in the
# installed package; a team names its own with [scaffold] templates).
HA_TEMPLATES = Path(__file__).resolve().parents[3] / "templates"
DEFAULT_WORKSPACE = "ws"


def scaffold_defaults(cfg_file: Path | None) -> dict:
    """[scaffold]'s values when ha.toml leaves them out (the user, 2026-12-20):
    the workspace next to ha.toml, HA's own templates (if this is a checkout
    that has them)."""
    found = {}
    if cfg_file is not None:
        found["workspace"] = str(cfg_file.parent / DEFAULT_WORKSPACE)
    if HA_TEMPLATES.is_dir():
        found["templates"] = str(HA_TEMPLATES)
    return found


def find(start: Path | None = None) -> Path | None:
    """ha.toml in `start` (default: the current directory) or the nearest parent."""
    d = (start or Path.cwd()).resolve()
    for p in (d, *d.parents):
        if (p / NAME).is_file():
            return p / NAME
    return None


def load(path: Path | str | None = None) -> tuple[dict, Path | None]:
    """The settings, with paths made absolute; ({}, None) when there is no file."""
    f = Path(path) if path else find()
    if f is None:
        return {}, None
    if not f.is_file():
        raise ModelError(f"{f}: no such config file")
    try:
        raw = tomllib.loads(f.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ModelError(f"{f}: {e}") from None
    base, out, problems = f.resolve().parent, {}, []
    for section, values in raw.items():
        if section not in KEYS or not isinstance(values, dict):
            problems.append(f"unknown section [{section}] (known: {', '.join(KEYS)})")
            continue
        out[section] = {}
        for key, v in values.items():
            if key not in KEYS[section]:
                problems.append(
                    f"[{section}] unknown key '{key}' (known: "
                    f"{', '.join(KEYS[section])})"
                )
                continue
            typ, is_path = KEYS[section][key]
            if not isinstance(v, typ) or (
                typ is list and not all(isinstance(x, str) for x in v)
            ):
                problems.append(
                    f"[{section}] {key} must be "
                    f"{'a list of strings' if typ is list else 'a string'}"
                )
                continue
            if is_path:
                v = [str(base / x) for x in v] if typ is list else str(base / v)
            out[section][key] = v
    if problems:
        raise ModelError(f"{f}:\n  " + "\n  ".join(problems))
    add_ip_to_model(out)
    return out, f


def add_ip_to_model(settings: dict) -> None:
    """The [ip] paths join [model] paths, unless a model path holds them."""
    ip_paths = settings.get("ip", {}).get("paths", [])
    model_paths = settings.get("model", {}).get("paths")
    if not ip_paths or model_paths is None:
        return
    for folder in ip_paths:
        if not any(is_inside(folder, outer) for outer in model_paths):
            model_paths.append(folder)


def is_inside(folder: str, outer: str) -> bool:
    return Path(folder).resolve().is_relative_to(Path(outer).resolve())

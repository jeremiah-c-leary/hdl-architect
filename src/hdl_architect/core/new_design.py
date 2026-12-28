"""Start a new design: the files an empty folder needs before HA 2 can draw.

    ha new examples/drone_gnc --top DroneGncFpga --device XCZU3EG

HA 2's Start box (POST /api/new-design) calls the same function. It writes:

    ha.toml                       the settings: model paths, top
    sysml/library/*.json          a copy of the standard library (kinds, port
                                  defs, metadata, devices); the design's own
    sysml/<top in snake case>.json  the FPGA part def, empty (and its device),
                                  and the system part def that holds it
    ha/<top in snake case>.layout.json  the system sheet: the FPGA in the
                                  middle column (so the SDD can draw it at once)

The system part def (<Top>System, a SystemPart with one part usage of the
FPGA) is where the board's other parts go later; `satisfy` and the SDD's
system sheet need the FPGA to have one usage (the user, 2026-12-18).

The model goes in sysml/ and HA 2's drawings in ha/ (core/files.py), as an
IP's do: a block can move from a design to the IP folder as it is.

It refuses a folder that already has a model or an ha.toml, so it never
overwrites anything.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from hdl_architect.core.files import MODEL_FOLDER, layout_file, read_model_files
from hdl_architect.core.files import write_model_file

STANDARD_LIBRARY = Path(__file__).resolve().parent.parent / "library"
LIBRARY_FOLDER = f"{MODEL_FOLDER}/library"
SETTINGS_FILE = "ha.toml"
SCHEMA_VERSION = "0.11"
NAME_PATTERN = re.compile(r"^[A-Za-z](_?[A-Za-z0-9])*$")  # the schema's Name
DEVICE_FAMILY_ROOT = "FpgaDevice"
SYSTEM_SUFFIX = "System"
FPGA_USAGE = "FPGA"
# The FPGA in the middle of three columns, the board's parts to go either
# side; y and h as HA 2 places a new part (sheet_style.json TOP + CGAP, MINH).
SYSTEM_LAYOUT = {
    "columns": 3,
    "edge": {},
    "parts": {FPGA_USAGE: {"col": 1, "y": 88, "h": 70}},
}
LIBRARY_IMPORTS = ["PartKinds::*", "FpgaDevices::*", "PortDefs::*"]


class NewDesignError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- what it makes


def create_design(
    folder, top: str, device: str | None = None, project: str | None = None
) -> list[str]:
    """Write a new design into `folder` (created if missing). Returns the
    files written, relative to the folder. `project` names the project
    (ha.toml's [scaffold] project); without it, the folder's name."""
    folder = Path(folder)
    check_request(folder, top, device)
    check_project_name(project)
    folder.mkdir(parents=True, exist_ok=True)
    written = copy_library(folder)
    settings = settings_text(top, project or project_name(folder, top))
    (folder / SETTINGS_FILE).write_text(settings, encoding="utf-8")
    top_file = f"{MODEL_FOLDER}/{top_file_name(top)}"
    write_model_file(folder / top_file, top_document(top, None))
    drawing = write_system_layout(folder / top_file, top)
    if device:
        give_device(folder, top, device)
    return [SETTINGS_FILE] + written + [top_file, drawing]


def write_system_layout(top_file: Path, top: str) -> str:
    """HA 2's drawing of the system sheet: the FPGA alone, in the middle."""
    path = layout_file(top_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    layout = {
        "layoutVersion": 1,
        "sheets": {system_name(top): SYSTEM_LAYOUT},
        "ports": {},
    }
    path.write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
    return path.relative_to(top_file.parent.parent).as_posix()


def give_device(folder: Path, top: str, device: str) -> None:
    """The target device, as `ha op set_device` gives it: the device and its
    family's default margins (one rule for a new design and a later choice)."""
    from hdl_architect.core import ops

    docs = read_model_files([folder / MODEL_FOLDER])
    result = ops.set_device(ops.Model(docs), top, device)
    for file in result.changed:
        write_model_file(file, docs[file])


def copy_library(folder: Path) -> list[str]:
    target = folder / LIBRARY_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for source in library_files():
        shutil.copyfile(source, target / source.name)
        written.append(f"{LIBRARY_FOLDER}/{source.name}")
    return written


def library_files() -> list[Path]:
    return sorted(STANDARD_LIBRARY.glob("*.json"))


def settings_text(top: str, project: str) -> str:
    """Every section, so the file shows what can be set (the user,
    2026-12-20: "should ha.toml just come with those keys already...maybe it
    also includes the requirements?")."""
    return (
        "# Settings for the `ha` commands on this design "
        "(paths are relative to this file).\n"
        "\n"
        "[model]\n"
        'paths = ["sysml"]          # where the model files are\n'
        f'top = "{top}"{pad(top, 19)}# the FPGA part def\n'
        "\n"
        "[scaffold]                 # ha scaffold\n"
        'workspace = "ws"           # where the workspace (HDL, cores, scripts) '
        "is made\n"
        f'project = "{project}"{pad(project, 15)}# the project\'s name, used by '
        "the first scaffold\n"
        '# templates = "..."        # your team\'s Copier templates; left out: '
        "HA's own\n"
        "\n"
        "[requirements]             # ha import-requirements\n"
        'file = "requirements.reqif"   # your requirements tool\'s ReqIF export\n'
        'id = "External ID"            # the attribute holding each '
        "requirement's ID\n"
        'text = "Requirement Text"     # the attribute holding its text\n'
    )


def pad(value: str, width: int) -> str:
    """Spaces after a quoted value, so the comments line up (at least one)."""
    return " " * max(1, width - len(value))


def project_name(folder: Path, top: str) -> str:
    """The folder's name as a project name (button_led), else the top's."""
    name = re.sub(r"[^a-z0-9]+", "_", folder.resolve().name.lower()).strip("_")
    return name if name[:1].isalpha() else top_file_name(top).removesuffix(".json")


def default_project_note(folder: Path, top: str) -> str:
    """Say the name the project got, and how to choose another."""
    name = project_name(folder, top)
    return (
        f'project "{name}" (the folder\'s name; ha new --project NAME names '
        "it, or edit ha.toml's [scaffold] project)"
    )


def top_file_name(top: str) -> str:
    """DroneGncFpga -> drone_gnc_fpga.json"""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", top)
    return words.lower() + ".json"


def top_document(top: str, device: str | None) -> dict:
    part_def = {"name": top, "specializes": ["FpgaPart"]}
    if device:
        part_def["attributes"] = [device_attribute(device)]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "package": {
            "name": f"{top}Sys",
            "doc": f"The {top} FPGA: its boundary and what is inside it.",
            "imports": [{"name": name} for name in LIBRARY_IMPORTS],
            "partDefs": [part_def, system_part_def(top)],
        },
    }


def system_part_def(top: str) -> dict:
    """The system the FPGA sits in: HA 2's sheet above the FPGA's."""
    return {
        "name": system_name(top),
        "specializes": ["SystemPart"],
        "doc": f"The system around the {top} FPGA: the FPGA and the board's "
        "other parts.",
        "parts": [{"name": FPGA_USAGE, "type": top}],
    }


def system_name(top: str) -> str:
    """DroneGncFpga -> DroneGncFpgaSystem"""
    return top + SYSTEM_SUFFIX


def device_attribute(device: str) -> dict:
    return {"name": "device", "type": device, "doc": "The target device."}


# ---------------------------------------------------------------- the checks


def check_request(folder: Path, top: str, device: str | None) -> None:
    check_top_name(top)
    check_device(device)
    check_folder_is_new(folder)


def check_top_name(top: str) -> None:
    if not isinstance(top, str) or not NAME_PATTERN.match(top):
        raise NewDesignError(
            "bad_name",
            f"'{top}' is not a name: use a letter, then letters, digits and "
            "single underscores (e.g. DroneGncFpga)",
        )


def check_project_name(project: str | None) -> None:
    """A project name, when given, is a name as a part def's is (the P1
    trial, 2026-12-28: `ha new design` made a project named "design")."""
    if project is not None and not NAME_PATTERN.match(project):
        raise NewDesignError(
            "bad_project",
            f"'{project}' is not a project name: use a letter, then letters, "
            "digits and single underscores (e.g. sensor_hub)",
        )


def check_device(device: str | None) -> None:
    if device and device not in devices():
        raise NewDesignError(
            "unknown_device", f"'{device}' is not a device in the standard library"
        )


def check_folder_is_new(folder: Path) -> None:
    if folder.exists() and not folder.is_dir():
        raise NewDesignError("not_a_folder", f"{folder} is a file, not a folder")
    if (folder / SETTINGS_FILE).exists():
        raise NewDesignError("not_new", f"{folder} already has an {SETTINGS_FILE}")
    if folder.is_dir() and read_model_files([folder]):
        raise NewDesignError("not_new", f"{folder} already has model files")


# ---------------------------------------------------------------- the devices


def devices() -> list[str]:
    """Every device in the standard library: the concrete attribute defs
    that specialize FpgaDevice, directly or through a family."""
    attribute_defs = library_attribute_defs()
    return sorted(
        name
        for name, definition in attribute_defs.items()
        if not definition.get("isAbstract")
        and is_device(name, attribute_defs)
        and name != DEVICE_FAMILY_ROOT
    )


def library_attribute_defs() -> dict[str, dict]:
    found = {}
    for source in library_files():
        package = json.loads(source.read_text(encoding="utf-8"))["package"]
        for definition in package.get("attributeDefs", []):
            found[definition["name"]] = definition
    return found


def is_device(name: str, attribute_defs: dict[str, dict]) -> bool:
    """True if `name` specializes FpgaDevice, at any depth."""
    seen = set()
    pending = [name]
    while pending:
        current = pending.pop()
        if current == DEVICE_FAMILY_ROOT:
            return True
        if current in seen:
            continue
        seen.add(current)
        pending += attribute_defs.get(current, {}).get("specializes", [])
    return False


# ---------------------------------------------------------------- ha new


def main(argv=None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="ha new",
        description="Start a new design: ha.toml, a copy of the standard "
        "library, and an empty FPGA part def.",
    )
    parser.add_argument(
        "folder", nargs="?", help="the design's folder (created if missing)"
    )
    parser.add_argument("--top", help="the FPGA part def's name")
    parser.add_argument("--device", help="the target device (e.g. XCZU3EG)")
    parser.add_argument(
        "--project",
        help="the project's name (ha.toml's [scaffold] project; default: the "
        "folder's name)",
    )
    parser.add_argument(
        "--list-devices", action="store_true", help="list the devices and exit"
    )
    args = parser.parse_args(argv)
    if args.list_devices:
        print("\n".join(devices()))
        return 0
    if not args.folder or not args.top:
        parser.error("give the folder and --top")
    try:
        written = create_design(args.folder, args.top, args.device, args.project)
    except NewDesignError as error:
        print(f"error: {error.message}", file=sys.stderr)
        return 1
    for name in written:
        print(f"created {Path(args.folder) / name}")
    if not args.project:
        print(default_project_note(Path(args.folder), args.top))
    print(next_steps(args.folder))
    return 0


def next_steps(folder: str) -> str:
    """What to do after ha new, by command and in HA 2 (the button LED trial,
    2026-12-20: only the GUI, by a path inside the HA checkout, was named)."""
    return (
        f"next: cd {folder}\n"
        "  ha check --activity   what each process activity still needs\n"
        "  ha check --phases     the same, by phase (bid, architecture, ...)\n"
        "  ha serve --path .     or draw it in HA 2"
    )

"""`ha new-ip` (the IP trial, 2026-12-04; a wrapped IP since 2026-12-09).

    ha new-ip SPI_MASTER [--dir ip/spi_master]   make a drawn part def an IP folder

It moves the part def into a package of its own in the IP's folder
(core/ip_ops.py: it becomes a UserIp, HDL we do not write) and writes the
wrapper there, as `ha scaffold-ip` does for any wrapped IP (the user,
2026-12-09: one layout for vendor and user IP): the core, README, the
entity in gen/rtl/ and the architecture in rtl/. The designer copies the
IP's HDL into vendor/, lists it in the core and joins it to the entity's
ports in the architecture. A flow, like `ha scaffold`: it may call Copier.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hdl_architect.core import config, ops
from hdl_architect.core.files import model_file_in, read_model_files
from hdl_architect.core.files import write_model_file
from hdl_architect.core.ip_ops import make_user_ip, package_for
from hdl_architect.core.model import ModelError, load_ir
from hdl_architect.flow import ip_scaffold
from hdl_architect.generators.vhdl import entity_name

# ---------------------------------------------------------------- ha new-ip


def new_ip(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="ha new-ip",
        description="Make a part def, drawn in the design, an IP folder of its own.",
    )
    ap.add_argument("definition", help="the part def, e.g. SPI_MASTER")
    ap.add_argument("--dir", help="the IP's folder (default: ip/<snake name>)")
    ap.add_argument("--config", help="settings file (default: ha.toml here or above)")
    ap.add_argument("--templates", help="Copier templates (default: [scaffold])")
    args = ap.parse_args(argv)
    try:
        settings = load_settings(args)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    folder = Path(args.dir or Path("ip") / entity_name(args.definition))
    return make_ip_folder(args.definition, folder, settings)


def load_settings(args) -> dict:
    cfg, _ = config.load(args.config)
    paths = cfg.get("model", {}).get("paths")
    templates = args.templates or cfg.get("scaffold", {}).get("templates")
    if not paths:
        raise ModelError("need [model] paths in ha.toml")
    if not templates:
        raise ModelError("need --templates or [scaffold] templates in ha.toml")
    return {"paths": paths, "templates": Path(templates).resolve()}


def make_ip_folder(definition: str, folder: Path, settings: dict) -> int:
    if folder.exists():
        print(f"error: {folder} exists already", file=sys.stderr)
        return 1
    stem = entity_name(definition)
    model_file = Path(model_file_in(folder, stem))
    docs = read_model_files(settings["paths"])
    model = ops.Model(docs)
    try:
        result = make_user_ip(
            model, definition, str(model_file), package_for(definition)
        )
    except ops.OpError as error:
        print(f"refused ({error.code}): {error.message}", file=sys.stderr)
        return 1
    model_file.parent.mkdir(parents=True)
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    files = write_wrapper(settings, definition, folder)
    report_new_ip(folder, result, files)
    return 0


def write_wrapper(settings: dict, definition: str, folder: Path) -> list:
    """The wrapped IP's files, as `ha scaffold-ip` writes them."""
    ip = load_ir(settings["paths"], definition)
    template = settings["templates"] / ip_scaffold.VENDOR_TEMPLATE
    registers = ip_scaffold.has_registers(
        {"model_paths": settings["paths"]}, definition
    )
    answer = ip_scaffold.as_answer(registers)
    core_names = {"library": ip_scaffold.IP_LIBRARY, "has_registers": answer}
    return ip_scaffold.write_wrapper(ip, folder, template, core_names)


def report_new_ip(folder: Path, result, files: list) -> None:
    print(f"wrote {', '.join(result.changed)}")
    for path, what in files:
        print(f"  {str(path.relative_to(folder)):40} {what}")
    for note in result.notes:
        print(note)
    print(f"Copy the IP's HDL into {folder / 'vendor'}, list it in the core, and")
    print("join it to the entity's ports in the architecture (rtl/).")

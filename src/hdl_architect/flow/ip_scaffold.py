"""hdl_architect.flow.ip_scaffold (`ha scaffold-ip`): an IP's files, in its own folder.

    cd examples/drone_gnc && ha scaffold-ip axi4lite_crossbar_s1_m3
    ha scaffold-ip                       # every IP under [ip] paths

The user, 2026-12-06: an IP drawn in HA 2's IP mode always gets a core, an
entity file and an architecture file; the user hooks up the entity's ports in
the architecture. HA 2 stays an editor: this command writes the files.

In the IP's folder (the folder of its model file, under [ip] paths):

- `gen/rtl/<entity>_ent.vhd`: the entity, from the model's ports. Regenerated
  every run: the ports belong to the model (an IP made before keeps
  rtl/<entity>_ent.vhd).
- `rtl/<entity>_rtl.vhd`: the architecture. Written once, empty; then the
  designer's.
- `<entity>.core`, README: the team's Copier template, applied once; then the
  designer's.
- `gen/rtl/<entity>_platform.vhd`: its architecture for the platform register
  test, every run (flow/platform_scaffold.py; one with registers: from `ha
  regs-ip`, beside its register block). None for a crossbar, or an Rtl IP
  that makes a clock or a reset: the test runs those as they are.

Rtl IPs (new HDL) use the `ip-rtl` template. A wrapped IP, HDL we do not
write, uses `vendor-ip` (the user, 2026-12-09: one layout for all of them):
a VendorIp (a HardMacro is one) or a UserIp (the user is the vendor). Its IP
goes in vendor/, its registers are described by hand in regs/<entity>.rdl,
and the architecture is the wrapper that joins the IP to the model's ports.
A design's `ha scaffold` never writes in an IP's folder: it finds the core
there and depends on it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hdl_architect.core import addresses, config
from hdl_architect.core.files import block_folder, read_model_files
from hdl_architect.core.model import Instance, ModelError, _JsonModel, load_ir
from hdl_architect.core.resources import part_def
from hdl_architect.flow import platform_scaffold, register_maps, scaffold
from hdl_architect.generators.vhdl import (
    clock_processes,
    component_package,
    component_package_name,
    entity_block,
    entity_name,
    hdl_ports,
)

RTL_TEMPLATE = "ip-rtl"
VENDOR_TEMPLATE = "vendor-ip"
IP_LIBRARY = "ip"  # the IP collection's library in core names: acme:ip:<entity>
IEEE = ["library ieee;", "use ieee.std_logic_1164.all;", "use ieee.numeric_std.all;"]


def main(argv=None) -> int:
    args = parse_arguments(argv)
    try:
        settings = load_settings(args.config)
        names = args.definitions or ip_part_defs(settings["ip_paths"])
        results = [scaffold_ip(name, settings) for name in names]
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for result in results:
        print_result(result)
    return 0


def parse_arguments(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ha scaffold-ip",
        description="Write an IP's core, entity and architecture in its own "
        "folder (default: every IP under [ip] paths). The entity follows the "
        "model every run; the core and the architecture are written once.",
    )
    parser.add_argument("definitions", nargs="*", help="the IPs' part defs")
    parser.add_argument(
        "--config", help="settings file (default: ha.toml here or in a parent)"
    )
    return parser.parse_args(argv)


def load_settings(config_file) -> dict:
    settings, found = config.load(config_file)
    if found is None:
        raise ModelError("no ha.toml here or above")
    model_paths = settings.get("model", {}).get("paths")
    ip_paths = settings.get("ip", {}).get("paths")
    scaffold = {**config.scaffold_defaults(found), **settings.get("scaffold", {})}
    templates = scaffold.get("templates")  # left out: HA's own
    if not (model_paths and ip_paths and templates):
        raise ModelError(
            f"{found}: needs [model] paths, [ip] paths and [scaffold] templates"
        )
    return {
        "model_paths": model_paths,
        "ip_paths": ip_paths,
        "templates": Path(templates).resolve(),
    }


def ip_part_defs(ip_paths: list[str]) -> list[str]:
    """The part defs of every model file under the IP folders."""
    names = []
    for document in read_model_files(ip_paths).values():
        names += [
            part_def["name"] for part_def in document["package"].get("partDefs", [])
        ]
    return names


# ---------------------------------------------------------------- one IP


def scaffold_ip(name: str, settings: dict) -> dict:
    ip = load_ir(settings["model_paths"], name)
    folder = ip_folder(ip, settings["ip_paths"])
    template = template_for(ip)
    if template is None:
        return {"name": name, "folder": folder, "files": [], "skipped": ip.kind}
    registers = has_registers(settings, name)
    core_names = {
        "library": IP_LIBRARY,
        "has_registers": as_answer(registers),
        "in_platform": as_answer(platform_scaffold.in_platform(ip)),
    }
    files = write_wrapper(ip, folder, settings["templates"] / template, core_names)
    model = _JsonModel(settings["model_paths"])
    platform = platform_scaffold.write_ip_platform(model, ip, folder)
    files += [platform] if platform else []
    _, core_was = files[0]
    new_rtl_core = template == RTL_TEMPLATE and core_was == "created"
    if registers and new_rtl_core:  # a wrapped IP's example came with its core
        files += write_rdl_once(ip, folder, settings["templates"])
    return {"name": name, "folder": folder, "files": files, "skipped": None}


def as_answer(flag: bool) -> str:
    """A Copier answer for a bool question."""
    return "true" if flag else "false"


def has_registers(settings: dict, name: str) -> bool:
    """Derived from its bus port (core.addresses.has_registers)."""
    model = _JsonModel(settings["model_paths"])
    return addresses.has_registers(model, part_def(model, name))


def write_rdl_once(ip: Instance, folder: Path, templates: Path) -> list:
    """regs/<entity>.rdl (the starter: an ID and a scratchpad) and .args
    (PeakRDL's options), each once; its core lists them when the core is new
    (the template's has_registers)."""
    written = []
    for name, text in register_maps.starter_files(templates, ip).items():
        path = folder / "regs" / name
        if path.is_file():
            written.append((path, "kept (yours)"))
            continue
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        written.append((path, "created"))
    return written


def template_for(ip: Instance) -> str | None:
    """Rtl: new HDL. A wrapped IP: a wrapper around HDL we do not write."""
    if ip.kind == "Rtl":
        return RTL_TEMPLATE
    if is_wrapped(ip):
        return VENDOR_TEMPLATE
    return None


def is_wrapped(inst: Instance) -> bool:
    """HDL we do not write, behind a wrapper (the user, 2026-12-09): a VendorIp
    (a HardMacro is one) or a UserIp. Its .rdl only describes the registers it
    has; their logic is its own, never PeakRDL's."""
    return inst.is_a("VendorIp") or inst.is_a("UserIp")


def write_wrapper(ip: Instance, folder: Path, template: Path, core_names: dict) -> list:
    """The core (once), the entity (every run) and the architecture (once).
    `core_names`: the core's library (and vendor) in the template's answers.
    Also used by `ha scaffold` for a design's own vendor IP."""
    return [
        write_core_once(ip, folder, template, core_names),
        write_entity(ip, folder),
        write_architecture_once(ip, folder),
    ]


def ip_folder(ip: Instance, ip_paths: list[str]) -> Path:
    """The folder of the IP's model file; an error if it is not under [ip] paths."""
    model_file = ip.source_file.resolve() if ip.source_file else None
    if model_file is None or not is_under_any(model_file, ip_paths):
        raise ModelError(
            f"{ip.definition} is not an IP (its file is not under [ip] paths)"
        )
    return block_folder(model_file)


def is_under_any(path: Path, folders: list[str]) -> bool:
    return any(path.is_relative_to(Path(folder).resolve()) for folder in folders)


def core_file(ip: Instance, folder: Path) -> Path:
    return folder / f"{entity_name(ip.definition)}.core"


def entity_file(ip: Instance, folder: Path) -> Path:
    """gen/rtl/<entity>_ent.vhd (decision 19: gen/ is derived output); a block
    made before keeps rtl/<entity>_ent.vhd, which its core lists."""
    name = f"{entity_name(ip.definition)}_ent.vhd"
    before = folder / "rtl" / name
    if before.is_file():
        return before
    return folder / "gen" / "rtl" / name


def architecture_file(ip: Instance, folder: Path) -> Path:
    return folder / "rtl" / f"{entity_name(ip.definition)}_rtl.vhd"


def write_core_once(
    ip: Instance, folder: Path, template: Path, core_names: dict
) -> tuple[Path, str]:
    core = core_file(ip, folder)
    if core.is_file():
        return core, "kept (yours)"
    entity = entity_name(ip.definition)
    answers = {"name": ip.definition, "entity": entity, "logical_name": f"{entity}_lib"}
    scaffold.copier(template, folder, {**answers, **core_names})
    return core, "created"


def write_entity(ip: Instance, folder: Path) -> tuple[Path, str]:
    write_component_package(ip, folder)
    return write_entity_to(ip, entity_file(ip, folder))


def component_package_file(ip: Instance, folder: Path) -> Path:
    return folder / "gen" / "rtl" / f"{component_package_name(ip.definition)}.vhd"


def write_component_package(ip: Instance, folder: Path) -> None:
    """gen/rtl/<entity>_comp_pkg.vhd, every run, beside the entity."""
    path = component_package_file(ip, folder)
    text = "\n".join(component_package(ip))
    if path.is_file() and path.read_text() == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def write_entity_to(ip: Instance, path: Path) -> tuple[Path, str]:
    """The entity, from the model, into `path`; unchanged text is not rewritten."""
    text = "\n".join(entity_text(ip))
    if path.is_file() and path.read_text() == text:
        return path, "unchanged"
    what = "regenerated" if path.is_file() else "created"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path, what


def write_architecture_once(ip: Instance, folder: Path) -> tuple[Path, str]:
    path = architecture_file(ip, folder)
    if path.is_file():
        return path, "kept (yours)"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(architecture_text(ip)))
    if own_logic(ip):
        return path, "created (a clock process: yours from now on)"
    return path, "created (empty: yours from now on)"


def is_entity_current(ip: Instance, folder: Path) -> bool:
    """Whether the IP's entity file is what the model says (for `ha scaffold`)."""
    path = entity_file(ip, folder)
    if not path.is_file():
        return False
    return without_header(path.read_text()) == without_header(
        "\n".join(entity_text(ip))
    )


def without_header(text: str) -> list[str]:
    """The VHDL, without the comment lines on top (their wording may change)."""
    lines = text.splitlines()
    while lines and (lines[0].startswith("--") or not lines[0].strip()):
        lines.pop(0)
    return lines


# ---------------------------------------------------------------- the VHDL


def entity_text(ip: Instance) -> list[str]:
    """The IP's entity: regenerated from the model every run."""
    source = ip.source_file.name if ip.source_file else "?"
    header = [
        f"-- {entity_name(ip.definition)}: entity generated by the scaffolder "
        f"from {source} every run.",
        "-- DO NOT EDIT - change the ports in HA 2 instead.",
        "",
    ]
    return header + IEEE + [""] + entity_block(ip) + [""]


def architecture_text(ip: Instance) -> list[str]:
    """An empty architecture, the entity's ports listed: the designer's from now on."""
    entity = entity_name(ip.definition)
    header = [
        f"-- {entity}: architecture written once by the scaffolder; yours now.",
        f"-- Its entity is in {entity}_ent.vhd (regenerated from the model).",
        "",
    ]
    body = [
        f"architecture rtl of {entity} is",
        "begin",
        "",
        "  -- Write the logic here, or instantiate the vendor's block or existing",
        "  -- HDL and connect it to the entity's ports:",
        *port_list_comment(ip),
        "",
        *own_logic(ip),
        "end architecture rtl;",
        "",
    ]
    return header + IEEE + [""] + body


def own_logic(ip: Instance) -> list[str]:
    """A clocked process per clock input, for HDL we write (an Rtl IP); a
    wrapped IP's architecture only wraps its HDL (the user, 2026-12-10)."""
    if is_wrapped(ip):
        return []
    return clock_processes(hdl_ports(ip))


def port_list_comment(ip: Instance) -> list[str]:
    signals = [
        (name, signal.direction)
        for port in hdl_ports(ip)
        for name, signal in port.hdl_names()
    ]
    width = max((len(name) for name, _ in signals), default=0)
    return [f"  --   {name:<{width}} {direction}" for name, direction in signals]


# ---------------------------------------------------------------- the report


def print_result(result: dict) -> None:
    folder = result["folder"]
    print(f"{result['name']:26} {folder}")
    if result["skipped"]:
        print(
            f"  skipped: a {result['skipped']} IP (Rtl and VendorIp IPs are scaffolded)"
        )
        return
    for path, what in result["files"]:
        print(f"  {str(path.relative_to(folder)):40} {what}")


if __name__ == "__main__":
    sys.exit(main())

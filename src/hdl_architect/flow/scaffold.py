"""hdl_architect.flow.scaffold (`ha scaffold`): model + Copier templates -> workspace.

    cd examples/wifi_router && ha scaffold            # settings from ha.toml
    ha scaffold --config examples/wifi_router/ha.toml

A flow, not a generator: it runs Copier and calls the VHDL generator, so it
may import generators (generators may not import each other). First version,
carried over from the spike10 trial.

- New workspace: applies the project template (folders, fusesoc.conf, answers).
- Finds existing cores anywhere under WS (a core belongs to a block by name:
  vendor:library:<snake name of the definition>).
- Rtl block with no core: applies the rtl-block template once, then writes the
  entity skeleton from the model's ports. Never touches it again.
- Container (Subsystem, FpgaPart): applies the subsystem template once (folder),
  then regenerates gen/<entity>.vhd and gen/<entity>.core every run.
- UserIp (existing IP, the IP trial 2026-12-04): its core is the one in its
  model file's folder; FuseSoC is told where (fusesoc.conf), nothing is
  written for it, and its container instantiates its entity directly.
- Any other leaf whose model file is under [ip] paths (an IP drawn in IP mode,
  the user, 2026-12-06): the same; `ha scaffold-ip` writes its core, entity
  and architecture. Nothing is written in an IP's folder from a design.
- VendorIp (a HardMacro is one: it specializes VendorIp): a wrapper in the
  workspace's vendor IP folder, from the `vendor-ip` template: the core and
  the architecture once, the entity from the model every run. The designer
  adds the vendor tool's output and instantiates it in the architecture.
- ComponentSubsystem (a Subsystem that is one component, the user,
  2026-12-06): one folder under the components folder, one core, one VHDL
  library; its own parts' files are in it (flow/component_subsystem.py), so
  they get no folders of their own.
- Anything else with no core: reported as missing.

The top's core has three targets: `sim` (GHDL, Edalize's flow API), `questa`
(Questa, through Edalize's tool API: its flow API has no Questa tool; the
user, 2026-12-06) and `synth` (Vivado).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import yaml

from hdl_architect.core import config
from hdl_architect.core.model import Instance, ModelError, load_ir
from hdl_architect.flow import component_subsystem, ip_scaffold
from hdl_architect.generators.vhdl import entity_name, skeleton, structural

CONTAINERS = {"Subsystem", "ComponentSubsystem", "FpgaPart", "Fpga"}


def copier(template: Path, dst: Path, data: dict) -> None:
    args = [
        "copier",
        "copy",
        "--quiet",
        "--defaults",
        "--vcs-ref",
        "HEAD",
        str(template),
        str(dst),
    ]
    for k, v in data.items():
        args += ["--data", f"{k}={v}"]
    subprocess.run(args, check=True)


def find_cores(ws: Path) -> dict[str, tuple[Path, dict]]:
    """vendor:library:name (no version) -> (core file, parsed core)."""
    out = {}
    for f in ws.rglob("*.core"):
        if "build" in f.parts:
            continue
        core = read_core(f)
        out[":".join(core["name"].split(":")[:3])] = (f, core)
    return out


def read_core(path: Path) -> dict:
    return yaml.safe_load(path.read_text().split("\n", 1)[1])


def user_ip_core(inst) -> tuple[Path, dict] | None:
    """A UserIp's core: the one .core in the folder of its model file."""
    if inst.source_file is None:
        return None
    found = sorted(inst.source_file.parent.glob("*.core"))
    return (found[0], read_core(found[0])) if len(found) == 1 else None


def is_ip_part(inst: Instance, ip_paths: list[str]) -> bool:
    """A leaf whose model file is under [ip] paths: an IP, whatever its kind."""
    if inst.kind in CONTAINERS or inst.source_file is None:
        return False
    model_file = inst.source_file.resolve()
    return any(model_file.is_relative_to(Path(f).resolve()) for f in ip_paths)


def ip_problems(inst: Instance, found, paths) -> list[str]:
    """What is wrong with an IP's core: missing, or its entity out of date."""
    folder = inst.source_file.parent
    if found is None and inst.kind == "UserIp":
        return [f"{inst.definition}: no single .core in {folder}"]
    if found is None:
        return [
            f"{inst.definition}: no core in {folder}; run "
            f"`ha scaffold-ip {inst.definition}`"
        ]
    if ip_scaffold.template_for(inst) and not is_entity_current(inst, paths):
        return [
            f"{inst.definition}: its entity is out of date with the model; run "
            f"`ha scaffold-ip {inst.definition}`"
        ]
    return []


def is_entity_current(inst: Instance, paths) -> bool:
    """The IP on its own (no part usage's values), as `ha scaffold-ip` sees it."""
    ip = load_ir(paths, inst.definition)
    return ip_scaffold.is_entity_current(ip, inst.source_file.parent)


def vendor_wrapper(inst: Instance, folder: Path, tpl: Path, core_names: dict) -> str:
    """A design's own VendorIp (a HardMacro is one): a wrapper in the workspace's
    vendor IP folder. The first time, the core, entity and architecture; then
    only the entity, from the model. A core written by hand (no entity file of
    the scaffolder's next to it) is left alone."""
    template = tpl / ip_scaffold.VENDOR_TEMPLATE
    if not (folder / f"{entity_name(inst.definition)}.core").is_file():
        ip_scaffold.write_wrapper(inst, folder, template, core_names)
        return "created (wrapper: entity from the model; add the vendor's files)"
    if not ip_scaffold.entity_file(inst, folder).is_file():
        return "ok (core found)"
    _, what = ip_scaffold.write_entity(inst, folder)
    return f"ok (wrapper; entity {what})"


def core_key(core: dict) -> str:
    """vendor:library:name, without the version (a dependency's form)."""
    return ":".join(core["name"].split(":")[:3])


def add_fusesoc_library(ws: Path, name: str, folder: Path) -> None:
    """Let FuseSoC find a user IP's core where it is (local, no sync). Added
    to fusesoc.conf as text, so the file's own lines and comments stay."""
    conf_file = ws / "fusesoc.conf"
    text = conf_file.read_text() if conf_file.is_file() else ""
    section = f"[library.{name}]"
    if section in text.splitlines():
        return
    location = os.path.relpath(folder.resolve(), ws.resolve())
    entry = f"{section}\nlocation = {location}\nsync-type = local\nauto-sync = false\n"
    separator = "\n" if text and not text.endswith("\n\n") else ""
    conf_file.write_text(text + separator + entry)


def shown_path(folder: Path, ws: Path) -> str:
    """A folder as the status table shows it: relative to the workspace."""
    return os.path.relpath(folder.resolve(), ws.resolve())


def logical_name(core: dict) -> str | None:
    for fs in core.get("filesets", {}).values():
        if "logical_name" in fs:
            return fs["logical_name"]
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="ha scaffold",
        description="Create or update a workspace from the model and team Copier "
        "templates. "
        "Settings come from ha.toml ([model], [scaffold]); options override it.",
    )
    ap.add_argument(
        "--config",
        help="settings file (default: ha.toml here or in a parent directory)",
    )
    ap.add_argument(
        "--path", action="append", help="model search path directory (repeatable)"
    )
    ap.add_argument("--top", help="top-level part def")
    ap.add_argument("--ws", help="workspace directory")
    ap.add_argument("--templates", help="Copier templates directory")
    ap.add_argument("--project", help="project name, used by the first scaffold")
    args = ap.parse_args(argv)
    try:
        cfg, cfg_file = config.load(args.config)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    model, sc = cfg.get("model", {}), cfg.get("scaffold", {})
    paths = args.path or model.get("paths")
    top_name = args.top or model.get("top")
    ws_dir = args.ws or sc.get("workspace")
    tpl_dir = args.templates or sc.get("templates")
    project = args.project or sc.get("project")
    ip_paths = cfg.get("ip", {}).get("paths", [])
    missing = [
        n
        for n, v in (
            ("[model] paths / --path", paths),
            ("[model] top / --top", top_name),
            ("[scaffold] workspace / --ws", ws_dir),
            ("[scaffold] templates / --templates", tpl_dir),
        )
        if not v
    ]
    if missing:
        where = f"in {cfg_file}" if cfg_file else "(no ha.toml found here or above)"
        print(f"error: missing {', '.join(missing)} {where}", file=sys.stderr)
        return 2
    if cfg_file:
        print(f"settings: {cfg_file}")
    ws, tpl = Path(ws_dir), Path(tpl_dir).resolve()

    try:
        top = load_ir(paths, top_name)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if not (ws / ".copier-answers.yml").is_file():
        copier(tpl / "project", ws, {"project": project or entity_name(top_name)})
    ans = yaml.safe_load((ws / ".copier-answers.yml").read_text())
    vendor, library = ans["vendor"], ans["library"]
    place = {
        "Rtl": ans["rtl_dir"],
        "Subsystem": ans["subsystem_dir"],
        "VendorIp": ans["vendor_ip_dir"],
        "FpgaPart": ans["fpga_dir"],
        "Fpga": ans["fpga_dir"],
    }

    cores = find_cores(ws)
    ip_cores: dict[str, tuple[Path, dict]] = {}  # UserIp definition -> its core
    status, problems, seen = [], [], set()
    composites = component_subsystem.own_parts_by_composite(top, ip_paths)
    in_composites = {part.definition for own in composites.values() for part in own}
    notes = component_subsystem.shared_part_notes(top, composites)
    for inst in top.walk_post():  # children first: their libraries are known
        if inst.identity in seen:
            continue
        seen.add(inst.identity)
        if inst.definition in in_composites:
            continue  # its files are in its ComponentSubsystem's folder
        ent = entity_name(inst.definition)
        key = f"{vendor}:{library}:{ent}"
        lib = f"{ent}_lib"
        if inst.kind == "UserIp" or is_ip_part(inst, ip_paths):
            found = user_ip_core(inst)
            problems += ip_problems(inst, found, paths)
            if found is None:
                status.append((inst.definition, inst.kind, None, "MISSING: core"))
                continue
            ip_cores[inst.identity] = found
            add_fusesoc_library(ws, ent, found[0].parent)
            status.append(
                (inst.definition, inst.kind, found[0].parent, "ok (the IP's core)")
            )
            continue
        if component_subsystem.is_component_subsystem(inst):
            in_workspace = component_subsystem.Workspace(
                ws, ans["rtl_dir"], f"{vendor}:{library}", cores, ip_cores
            )
            folder, what = component_subsystem.scaffold_composite(
                inst, composites[inst.definition], in_workspace
            )
            problems += in_workspace.problems
            notes += in_workspace.notes
            status.append((inst.definition, inst.kind, folder, what))
            continue
        if inst.kind in CONTAINERS:
            folder = (
                cores[key][0].parent.parent
                if key in cores
                else ws / place[inst.kind] / ent
            )
            if not folder.is_dir():
                copier(
                    tpl / "subsystem", folder, {"name": inst.definition, "entity": ent}
                )
                what = "created (folder from template)"
            else:
                what = "ok"
            # its children's libraries come from their cores, not from the model
            for c in inst.children:
                ckey = f"{vendor}:{library}:{entity_name(c.definition)}"
                child_core = ip_cores.get(c.identity) or cores.get(ckey)
                if child_core:
                    c.metadata["HdlSource"] = {
                        "vhdl_library": logical_name(child_core[1])
                    }
            text, probs = structural(inst)
            problems += [f"{inst.definition}: {p}" for p in probs]
            gen = folder / "gen"
            gen.mkdir(exist_ok=True)
            (gen / f"{ent}.vhd").write_text("\n".join(text))
            deps = sorted(
                {
                    (
                        core_key(ip_cores[c.identity][1])
                        if c.identity in ip_cores
                        else f"{vendor}:{library}:{entity_name(c.definition)}"
                    )
                    for c in inst.children
                }
            )
            core = {
                "name": f"{key}:0.1.0",
                "description": f"{inst.definition} ({inst.kind}). Generated by the "
                "scaffolder every run; do not edit.",
                # the top stays in the default library: Edalize's GHDL flow elaborates
                # it there
                "filesets": {
                    "rtl": {
                        "files": [f"{ent}.vhd"],
                        "file_type": "vhdlSource-2008",
                        **({} if inst is top else {"logical_name": lib}),
                        **({"depend": deps} if deps else {}),
                    }
                },
                "targets": {"default": {"filesets": ["rtl"], "toplevel": ent}},
            }
            if inst is top:
                core["targets"]["sim"] = {
                    "filesets": ["rtl"],
                    "toplevel": ent,
                    "flow": "sim",
                    "flow_options": {"tool": "ghdl"},
                }
                # Questa (the user, 2026-12-06: the commercial tool used at
                # work). Edalize's flow API has no Questa tool (0.6.8), so this
                # target uses its tool API: the one exception to the flow API.
                core["targets"]["questa"] = {
                    "default_tool": "modelsim",
                    "filesets": ["rtl"],
                    "toplevel": ent,
                }
                core["targets"]["synth"] = {
                    "filesets": ["rtl"],
                    "toplevel": ent,
                    "default_tool": "vivado",
                    "tools": {"vivado": {"part": ans["fpga_part"]}},
                }
            (gen / f"{ent}.core").write_text(
                "CAPI=2:\n" + yaml.safe_dump(core, sort_keys=False)
            )
            cores[key] = (gen / f"{ent}.core", core)
            status.append(
                (inst.definition, inst.kind, folder, what + "; gen/ regenerated")
            )
        elif inst.is_a("VendorIp"):
            core_names = {"vendor": vendor, "library": library}
            folder = (
                cores[key][0].parent if key in cores else ws / place["VendorIp"] / ent
            )
            what = vendor_wrapper(inst, folder, tpl, core_names)
            cores.setdefault(
                key, (folder / f"{ent}.core", read_core(folder / f"{ent}.core"))
            )
            status.append((inst.definition, inst.kind, folder, what))
        elif key in cores:
            status.append(
                (inst.definition, inst.kind, cores[key][0].parent, "ok (core found)")
            )
        elif inst.kind == "Rtl":
            folder = ws / place["Rtl"] / ent
            copier(
                tpl / "rtl-block",
                folder,
                {
                    "name": inst.definition,
                    "entity": ent,
                    "vendor": vendor,
                    "library": library,
                    "logical_name": lib,
                },
            )
            (folder / "rtl" / f"{ent}.vhd").write_text("\n".join(skeleton(inst)))
            cores[key] = (
                folder / f"{ent}.core",
                yaml.safe_load((folder / f"{ent}.core").read_text().split("\n", 1)[1]),
            )
            status.append(
                (
                    inst.definition,
                    inst.kind,
                    folder,
                    "created (template + entity skeleton)",
                )
            )
        else:
            status.append(
                (inst.definition, inst.kind, None, f"MISSING: no core named {key}")
            )
            problems.append(f"{inst.definition}: no core named {key}")

    for d, k, f, s in status:
        print(f"{d:22} {k or '-':18} {shown_path(f, ws) if f else '-':32} {s}")
    for note in notes:
        print(f"note: {note}")
    for p in problems:
        print(f"warning: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

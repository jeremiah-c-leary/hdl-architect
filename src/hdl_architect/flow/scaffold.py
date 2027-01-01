"""hdl_architect.flow.scaffold (`ha scaffold`): model + Copier templates -> workspace.

    cd examples/wifi_router && ha scaffold            # settings from ha.toml
    ha scaffold --config examples/wifi_router/ha.toml

A flow, not a generator: it runs Copier and calls the VHDL generator, so it
may import generators (generators may not import each other). First version,
carried over from the spike10 trial.

- New workspace: applies the project template (folders, fusesoc.conf, answers).
- Finds existing cores anywhere under WS (a core belongs to a block by name:
  vendor:library:<snake name of the definition>).
- Rtl or RegisterFile block with no core: applies the rtl-block template once,
  writes its entity in gen/rtl/<entity>_ent.vhd (every run from then on: gen/
  is derived output, decision 19) and an empty architecture in
  rtl/<entity>_rtl.vhd (once; the designer's). A block made before keeps its
  own HDL. A block with registers (derived from its bus port:
  core.addresses.has_registers; the user, 2026-12-07) also gets a starter
  regs/<entity>.rdl and regs/<entity>.args (PeakRDL's options) in its core;
  `ha regs` makes its VHDL. One whose core lists no .rdl is left out of the
  memory map's .rdl files, with a warning.
- Container (Subsystem, FpgaPart): applies the subsystem template once (folder),
  then regenerates gen/<entity>.core, gen/rtl/<entity>.vhd and gen/regs/ every
  run: the .rdl files of the crossbars and address spaces on its sheet
  (flow/register_maps.py; a leaf's own .rdl is found through its core).
- An IP (a leaf whose model file is under [ip] paths: drawn in IP mode, or
  made by `ha new-ip`): its core is the one in its model file's folder;
  FuseSoC is told where (fusesoc.conf). `ha scaffold-ip` writes its core,
  entity and architecture; nothing is written in an IP's folder from a
  design. A UserIp is a wrapped IP, like a vendor IP (the user, 2026-12-09).
- VendorIp (a HardMacro is one: it specializes VendorIp): a wrapper in the
  workspace's vendor IP folder, from the `vendor-ip` template: the core and
  the architecture once, the entity from the model every run. The designer
  adds the vendor tool's output and instantiates it in the architecture.
- ComponentSubsystem (a Subsystem that is one component, the user,
  2026-12-06): one folder under the components folder, one core, one VHDL
  library; its own parts' files are in it (flow/component_subsystem.py), so
  they get no folders of their own.
- Anything else with no core: reported as missing.
- A crossbar part's window generics (G_<port>_BASE, G_<port>_BITS, when its
  part def declares them) are set from the memory map where it is a part
  (flow/crossbar_generics.py); the IP maps them onto its own logic.
- The FPGA's pins: constraints/<top>_pins.xdc and its core, written once
  (flow/pins_file.py; every pin TBD, the designer fills them in). Later runs
  warn about pins added or removed since.
- The board's trace files ([board] traces): copied into the top's
  gen/board_traces/ every run, for stacv (flow/board_traces.py).

The top's core has four targets: `sim` (GHDL, Edalize's flow API), `questa`
(Questa, through Edalize's tool API: its flow API has no Questa tool; the
user, 2026-12-06), `synth` (Vivado, with the pins file) and `platform` (the
platform register test, flow/platform_testbench.py, in the top's gen/tb/platform/).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hdl_architect.core import addresses, config
from hdl_architect.core.files import block_folder
from hdl_architect.core.model import Instance, ModelError, _JsonModel, load_ir
from hdl_architect.core.design_facts import part_number_problem, vendor_part
from hdl_architect.core.resources import part_def
from hdl_architect.flow import (
    board_traces,
    component_subsystem,
    crossbar_generics,
    doit_tasks,
    ip_scaffold,
    pins_file,
    platform_testbench,
    register_maps,
)
from hdl_architect.generators.vhdl import (
    component_package_name,
    entity_name,
    skeleton,
    structural,
)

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
    """An IP's core: the one .core in the folder of its model file."""
    if inst.source_file is None:
        return None
    found = sorted(block_folder(inst.source_file).glob("*.core"))
    return (found[0], read_core(found[0])) if len(found) == 1 else None


def is_ip_part(inst: Instance, ip_paths: list[str]) -> bool:
    """A leaf whose model file is under [ip] paths: an IP, whatever its kind."""
    if inst.kind in CONTAINERS or inst.source_file is None:
        return False
    model_file = inst.source_file.resolve()
    return any(model_file.is_relative_to(Path(f).resolve()) for f in ip_paths)


def ip_problems(inst: Instance, found, paths) -> list[str]:
    """What is wrong with an IP's core: missing, or its entity out of date."""
    folder = block_folder(inst.source_file)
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
    return ip_not_built(inst, found)


# PeakRDL's files in a block's gen/rtl/ (`ha regs`, `ha regs-ip`)
REGISTER_VHDL = ("reg_utils.vhd", "_regs_pkg.vhd", "_regs.vhd")


def ip_not_built(inst: Instance, found: tuple[Path, dict]) -> list[str]:
    """An IP comes built (the user, 2026-12-10): a design never makes its
    register VHDL, so register VHDL its core lists but lacks is a problem."""
    missing = missing_register_vhdl(*found)
    if not missing:
        return []
    return [
        f"{inst.definition}: the IP is not built (no {missing[0]}); run "
        f"`ha regs-ip {inst.definition}`"
    ]


def missing_register_vhdl(core_file: Path, core: dict) -> list[str]:
    """The register VHDL a core lists that is not there."""
    names = [
        file_name(each)
        for fileset in core.get("filesets", {}).values()
        for each in fileset.get("files", [])
    ]
    return [
        name
        for name in names
        if name.endswith(REGISTER_VHDL) and not (core_file.parent / name).is_file()
    ]


def is_entity_current(inst: Instance, paths) -> bool:
    """The IP on its own (no part usage's values), as `ha scaffold-ip` sees it."""
    ip = load_ir(paths, inst.definition)
    return ip_scaffold.is_entity_current(ip, block_folder(inst.source_file))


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


# ---------------------------------------------------------------- settings


@dataclass
class Settings:
    """Where the model, workspace and templates are: ha.toml, then options."""

    paths: list
    top: str
    workspace: Path
    templates: Path
    project: str | None
    ip_paths: list
    file: Path | None  # the ha.toml they came from
    vip_paths: list = field(default_factory=list)  # [vip] paths
    board_traces: list | None = None  # [board] traces; None: left out


def parse_args(argv) -> argparse.Namespace:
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
    return ap.parse_args(argv)


def chosen_settings(args, cfg: dict, cfg_file=None) -> dict:
    """Each setting: the option if given, else ha.toml's, else the default
    (config.scaffold_defaults: ws next to ha.toml, HA's own templates)."""
    model = cfg.get("model", {})
    scaffold = {**config.scaffold_defaults(cfg_file), **cfg.get("scaffold", {})}
    return {
        "paths": args.path or model.get("paths"),
        "top": args.top or model.get("top"),
        "workspace": args.ws or scaffold.get("workspace"),
        "templates": args.templates or scaffold.get("templates"),
        "project": args.project or scaffold.get("project"),
    }


REQUIRED = {
    "paths": "[model] paths / --path",
    "top": "[model] top / --top",
    "workspace": "[scaffold] workspace / --ws",
    "templates": "[scaffold] templates / --templates",
}


def missing_settings(chosen: dict) -> list[str]:
    return [where for key, where in REQUIRED.items() if not chosen[key]]


def report_missing_settings(missing: list[str], cfg_file) -> None:
    where = f"in {cfg_file}" if cfg_file else "(no ha.toml found here or above)"
    print(f"error: missing {', '.join(missing)} {where}", file=sys.stderr)


def load_settings(args) -> Settings | int:
    """The settings, or the exit code after saying what is wrong."""
    try:
        cfg, cfg_file = config.load(args.config)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    chosen = chosen_settings(args, cfg, cfg_file)
    missing = missing_settings(chosen)
    if missing:
        report_missing_settings(missing, cfg_file)
        return 2
    return Settings(
        paths=chosen["paths"],
        top=chosen["top"],
        workspace=Path(chosen["workspace"]),
        templates=Path(chosen["templates"]).resolve(),
        project=chosen["project"],
        ip_paths=cfg.get("ip", {}).get("paths", []),
        file=cfg_file,
        vip_paths=cfg.get("vip", {}).get("paths", []),
        board_traces=cfg.get("board", {}).get("traces"),
    )


# ---------------------------------------------------------------- one run


@dataclass
class Run:
    """One scaffold run: the settings, the project's answers, the cores found
    or written so far, and what is reported at the end."""

    settings: Settings
    top: Instance
    model: _JsonModel  # the model itself, for what the IR does not say
    answers: dict  # the project template's answers (.copier-answers.yml)
    cores: dict  # vendor:library:name -> (core file, core)
    ip_cores: dict = field(default_factory=dict)  # an IP part's identity -> core
    ip_core_of: dict = field(default_factory=dict)  # an IP's part def -> its core
    composite_of: dict = field(default_factory=dict)  # own part def -> its holder
    maps: register_maps.Maps | None = None  # the memory maps, for the .rdl files
    status: list = field(default_factory=list)  # (definition, kind, folder, what)
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def ws(self) -> Path:
        return self.settings.workspace

    @property
    def tpl(self) -> Path:
        return self.settings.templates

    @property
    def vendor(self) -> str:
        return self.answers["vendor"]

    @property
    def library(self) -> str:
        return self.answers["library"]

    def key(self, definition: str) -> str:
        """A block's core name, without the version: vendor:library:entity."""
        return f"{self.vendor}:{self.library}:{entity_name(definition)}"

    def place(self, kind: str) -> str:
        """The workspace folder a kind of block goes in."""
        return self.answers[PLACE[kind]]

    def report(self, inst: Instance, folder, what: str) -> None:
        self.status.append((inst.definition, inst.kind, folder, what))

    def has_registers(self, inst: Instance) -> bool:
        """Derived from its bus port (core.addresses.has_registers)."""
        definition = part_def(self.model, inst.definition)
        return addresses.has_registers(self.model, definition)

    def warn(self, problem: str) -> None:
        """A warning, once however many times it is found."""
        if problem not in self.problems:
            self.problems.append(problem)


# leaves made from the rtl-block template when they have no core: a RegisterFile
# is a block like any other (the user, 2026-12-08), its starter .rdl from its
# bus port
NEW_BLOCK_KINDS = ("Rtl", "RegisterFile")

# which answer of the project template names each kind's folder
PLACE = {
    "Rtl": "rtl_dir",
    "Subsystem": "subsystem_dir",
    "VendorIp": "vendor_ip_dir",
    "FpgaPart": "fpga_dir",
    "Fpga": "fpga_dir",
}


def project_answers(settings: Settings) -> dict:
    """The project template's answers; the first run applies the template."""
    ws = settings.workspace
    if not (ws / ".copier-answers.yml").is_file():
        project = settings.project or entity_name(settings.top)
        copier(settings.templates / "project", ws, {"project": project})
    return yaml.safe_load((ws / ".copier-answers.yml").read_text())


def start_run(settings: Settings) -> Run | int:
    """The model loaded and the workspace ready, or the exit code."""
    try:
        top = load_ir(settings.paths, settings.top)
        model = _JsonModel(settings.paths)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    answers = project_answers(settings)
    run = Run(settings, top, model, answers, find_cores(settings.workspace))
    add_vip_libraries(run)
    report = addresses.address_report(settings.paths, settings.top)
    run.maps = register_maps.Maps(report, lambda name: leaf_registers(run, name))
    set_window_generics(run, report)
    return run


def add_vip_libraries(run: Run) -> None:
    """Each [vip] folder: a library in fusesoc.conf, its cores known to this
    run (the platform test depends on the UVM VIP's core). No copy is made:
    FuseSoC finds the cores where they are (the user, 2026-12-30)."""
    for folder in map(Path, run.settings.vip_paths):
        if not folder.is_dir():
            run.problems.append(f"[vip] path {folder} is not a folder")
            continue
        add_fusesoc_library(run.ws, folder.name, folder)
        run.cores.update(find_cores(folder))


def set_window_generics(run: Run, report: addresses.AddressReport) -> None:
    """Each crossbar part's window generics (G_<port>_BASE, G_<port>_BITS),
    from the memory map, before any container's VHDL is written."""
    found = crossbar_generics.window_generics(report)
    problems = list(found.problems)
    for inst in run.top.walk():
        problems += crossbar_generics.set_window_generics(inst, found)
    run.problems += list(dict.fromkeys(problems))


# ---------------------------------------------------------------- the blocks


def scaffold_blocks(run: Run) -> None:
    """Each block once, children first: their libraries are known when their
    container is written. A ComponentSubsystem's own parts are written with
    it, in its folder."""
    ip_paths = run.settings.ip_paths
    composites = component_subsystem.own_parts_by_composite(run.top, ip_paths)
    in_composites = {part.definition for own in composites.values() for part in own}
    run.notes += component_subsystem.shared_part_notes(run.top, composites)
    seen = set()
    for inst in run.top.walk_post():
        if inst.identity in seen:
            continue
        seen.add(inst.identity)
        if inst.definition not in in_composites:
            scaffold_block(run, inst, composites)


def scaffold_block(run: Run, inst: Instance, composites: dict) -> None:
    """One block, by what it is."""
    if inst.kind == "UserIp" or is_ip_part(inst, run.settings.ip_paths):
        scaffold_ip(run, inst)
    elif component_subsystem.is_component_subsystem(inst):
        scaffold_component_subsystem(run, inst, composites[inst.definition])
    elif inst.kind in CONTAINERS:
        scaffold_container(run, inst)
    else:
        scaffold_leaf(run, inst)


def scaffold_leaf(run: Run, inst: Instance) -> None:
    """A vendor IP's wrapper, a leaf with a core, a new block, or missing."""
    key = run.key(inst.definition)
    if inst.is_a("VendorIp"):
        scaffold_vendor_ip(run, inst)
    elif key in run.cores:
        run.report(inst, run.cores[key][0].parent, leaf_entity(run, inst))
    elif inst.kind in NEW_BLOCK_KINDS:
        scaffold_rtl(run, inst)
    else:
        run.report(inst, None, f"MISSING: no core named {key}")
        run.problems.append(f"{inst.definition}: no core named {key}")


def write_leaf_architecture(inst: Instance, folder: Path) -> None:
    """rtl/<entity>_rtl.vhd, once: the skeleton's architecture, its outputs
    tied off so the new block compiles and simulates; the designer's after."""
    lines = skeleton(inst)
    start = next(i for i, line in enumerate(lines) if line.startswith("architecture"))
    entity = entity_name(inst.definition)
    header = [
        f"-- {entity}: architecture written once by the scaffolder; yours now.",
        f"-- Its entity is gen/rtl/{entity}_ent.vhd (regenerated from the model).",
        "",
    ]
    text = header + ip_scaffold.IEEE + [""] + lines[start:]
    ip_scaffold.architecture_file(inst, folder).write_text("\n".join(text))


def leaf_entity(run: Run, inst: Instance) -> str:
    """A leaf with a core: its entity follows the model when it is in gen/rtl/
    (decision 19); a leaf made before keeps its own HDL untouched."""
    folder = run.cores[run.key(inst.definition)][0].parent
    entity = folder / "gen" / "rtl" / f"{entity_name(inst.definition)}_ent.vhd"
    if not entity.is_file():
        return "ok (core found)"
    _, what = ip_scaffold.write_entity(inst, folder)
    return f"ok (core found); entity {what}"


def scaffold_ip(run: Run, inst: Instance) -> None:
    """An IP: its own core, where its model file is; FuseSoC is told where."""
    found = user_ip_core(inst)
    run.problems += ip_problems(inst, found, run.settings.paths)
    if found is None:
        run.report(inst, None, "MISSING: core")
        return
    run.ip_cores[inst.identity] = found
    run.ip_core_of[inst.definition] = found
    add_fusesoc_library(run.ws, entity_name(inst.definition), found[0].parent)
    run.report(inst, found[0].parent, "ok (the IP's core)")


def scaffold_component_subsystem(run: Run, inst: Instance, own_parts) -> None:
    """One folder, one core and one library, with its own parts' files."""
    in_workspace = component_subsystem.Workspace(
        run.ws,
        run.answers["rtl_dir"],
        f"{run.vendor}:{run.library}",
        run.cores,
        run.ip_cores,
    )
    in_workspace.starter_regs = lambda part: starter_regs_of(run, part)
    in_workspace.register_maps = lambda inst, gen: write_register_maps(run, inst, gen)
    for part in own_parts:
        run.composite_of[part.definition] = inst.definition
    folder, what = component_subsystem.scaffold_composite(inst, own_parts, in_workspace)
    run.problems += in_workspace.problems
    run.notes += in_workspace.notes
    run.report(inst, folder, what)


def scaffold_vendor_ip(run: Run, inst: Instance) -> None:
    """A design's own VendorIp: a wrapper in the vendor IP folder."""
    key = run.key(inst.definition)
    ent = entity_name(inst.definition)
    core_names = {
        "vendor": run.vendor,
        "library": run.library,
        "has_registers": ip_scaffold.as_answer(run.has_registers(inst)),
    }
    if key in run.cores:
        folder = run.cores[key][0].parent
    else:
        folder = run.ws / run.place("VendorIp") / ent
    what = vendor_wrapper(inst, folder, run.tpl, core_names)
    core_file = folder / f"{ent}.core"
    run.cores.setdefault(key, (core_file, read_core(core_file)))
    run.report(inst, folder, what)


def scaffold_rtl(run: Run, inst: Instance) -> None:
    """A new Rtl or RegisterFile block: the template once, its entity in
    gen/rtl/ (every run from now on) and its architecture in rtl/ (once: the
    designer's)."""
    ent = entity_name(inst.definition)
    folder = run.ws / run.place("Rtl") / ent
    registers = run.has_registers(inst)
    answers = {
        "name": inst.definition,
        "entity": ent,
        "vendor": run.vendor,
        "library": run.library,
        "logical_name": f"{ent}_lib",
        "has_registers": "true" if registers else "false",
    }
    copier(run.tpl / "rtl-block", folder, answers)
    ip_scaffold.write_entity(inst, folder)
    write_leaf_architecture(inst, folder)
    if registers:  # the template wrote the .rdl; the .args needs the ports
        args = register_maps.starter_args(inst)
        (folder / "regs" / f"{ent}.args").write_text(args)
    core_file = folder / f"{ent}.core"
    run.cores[run.key(inst.definition)] = (core_file, read_core(core_file))
    what = "created (template, entity, architecture"
    run.report(inst, folder, what + (", starter .rdl)" if registers else ")"))


# ---------------------------------------------------------------- a leaf's registers


def leaf_registers(run: Run, definition: str) -> str | None:
    """The addrmap a leaf's own .rdl defines (<entity>_regs), for the
    crossbars' files; None, with a warning, if it has none yet."""
    texts = leaf_rdl_texts(run, definition)
    if texts is None:
        return None  # its core is missing: said already
    type_name = register_maps.leaf_type_name(definition)
    if not texts:
        run.warn(
            f"{definition}: its core lists no .rdl, so it is left out of the "
            "memory map's .rdl files (its window stays in the model)"
        )
        return None
    if not any(register_maps.defines_addrmap(text, type_name) for text in texts):
        run.warn(
            f"{definition}: its .rdl defines no addrmap {type_name} (the name "
            "the crossbars' .rdl files use), so it is left out of them"
        )
        return None
    return type_name


def leaf_rdl_texts(run: Run, definition: str) -> list[str] | None:
    """Its .rdl files' text: a ComponentSubsystem's part's is in the
    component's regs/ (its core may not be written yet); any other leaf's
    are those its core lists. None: no core."""
    if definition in run.composite_of:
        holder = entity_name(run.composite_of[definition])
        rdl = (
            run.ws
            / run.place("Rtl")
            / holder
            / "regs"
            / f"{entity_name(definition)}.rdl"
        )
        return [rdl.read_text()] if rdl.is_file() else []
    found = holding_core(run, definition)
    return rdl_texts(*found) if found else None


def holding_core(run: Run, definition: str) -> tuple[Path, dict] | None:
    """The core that holds a leaf: an IP's, or its own."""
    if definition in run.ip_core_of:
        return run.ip_core_of[definition]
    return run.cores.get(run.key(definition))


def rdl_texts(core_file: Path, core: dict) -> list[str]:
    """The text of each .rdl file the core lists that exists."""
    paths = [core_file.parent / name for name in rdl_names(core)]
    return [path.read_text() for path in paths if path.is_file()]


def starter_regs_of(run: Run, part: Instance) -> dict[str, str]:
    """A part with registers: its starter regs/ files ({name: text})."""
    if not run.has_registers(part):
        return {}
    return register_maps.starter_files(run.tpl, part)


def rdl_names(core: dict) -> list[str]:
    """The SystemRDL files a core lists, as written (relative to the core)."""
    found = []
    for fileset in core.get("filesets", {}).values():
        is_rdl = fileset.get("file_type") == "systemRDLSource"
        for each in fileset.get("files", []):
            name = file_name(each)
            if is_rdl or name.endswith(".rdl"):
                found.append(name)
    return found


def file_name(entry) -> str:
    """A core's file entry: a name, or {name: {its settings}}."""
    return entry if isinstance(entry, str) else next(iter(entry))


# ---------------------------------------------------------------- containers


def scaffold_container(run: Run, inst: Instance) -> None:
    """A Subsystem, FpgaPart or Fpga: the template once (its folder), then its
    structural VHDL and core in gen/, every run."""
    folder, what = container_folder(run, inst)
    set_child_libraries(run, inst)
    gen = folder / "gen"
    gen.mkdir(exist_ok=True)
    write_structural(run, inst, gen)
    regs = write_register_maps(run, inst, gen)
    write_container_core(run, inst, gen, regs)
    run.report(inst, folder, what + "; gen/ regenerated")


def container_folder(run: Run, inst: Instance) -> tuple[Path, str]:
    """Its folder (where its core is, if found), made from the template the
    first time; and what was done."""
    key = run.key(inst.definition)
    ent = entity_name(inst.definition)
    if key in run.cores:
        folder = run.cores[key][0].parent.parent
    else:
        folder = run.ws / run.place(inst.kind) / ent
    if folder.is_dir():
        return folder, "ok"
    answers = {"name": inst.definition, "entity": ent}
    copier(run.tpl / "subsystem", folder, answers)
    return folder, "created (folder from template)"


def child_core(run: Run, child: Instance) -> tuple[Path, dict] | None:
    return run.ip_cores.get(child.identity) or run.cores.get(run.key(child.definition))


def set_child_libraries(run: Run, inst: Instance) -> None:
    """Its children's libraries come from their cores, not from the model."""
    for child in inst.children:
        found = child_core(run, child)
        if found:
            child.metadata["HdlSource"] = {"vhdl_library": logical_name(found[1])}
            check_component_package(run, child, found[1])


def listed_names(core: dict) -> set[str]:
    """The file names (without folders) a core lists."""
    filesets = core.get("filesets", {}).values()
    return {
        Path(file_name(each)).name for fs in filesets for each in fs.get("files", [])
    }


def check_component_package(run: Run, child: Instance, core: dict) -> None:
    """A core made before component packages (2026-12-25) does not list one,
    and the container cannot compile without it: say the line to add."""
    name = f"gen/rtl/{component_package_name(child.definition)}.vhd"
    if Path(name).name not in listed_names(core):
        run.warn(
            f"{child.definition}: its core does not list {name} (its component "
            "package, which its container instantiates): add it to the fileset "
            "with its entity"
        )


def write_structural(run: Run, inst: Instance, gen: Path) -> None:
    """gen/rtl/<entity>.vhd; the file gen/<entity>.vhd of before is removed
    (gen/ is the scaffolder's own)."""
    text, problems = structural(inst, component_packages=True)
    run.problems += [f"{inst.definition}: {p}" for p in problems]
    name = f"{entity_name(inst.definition)}.vhd"
    (gen / "rtl").mkdir(exist_ok=True)
    (gen / "rtl" / name).write_text("\n".join(text))
    (gen / name).unlink(missing_ok=True)
    if inst is not run.top:  # nothing instantiates the top
        ip_scaffold.write_component_package(inst, gen.parent)


def write_register_maps(run: Run, inst: Instance, gen: Path) -> list[str]:
    """gen/regs/: the .rdl files of the crossbars and address spaces on its
    sheet, every run; files of before that are no longer made are removed.
    Returns their names, in compile order."""
    files = register_maps.files_for(run.maps, inst.definition)
    run.problems += [w for w in run.maps.warnings if w not in run.problems]
    regs = gen / "regs"
    for old in sorted(regs.glob("*.rdl")) if regs.is_dir() else []:
        if old.name not in {each.name for each in files}:
            old.unlink()
    if files:
        regs.mkdir(exist_ok=True)
    for each in files:
        (regs / each.name).write_text(each.text)
    if regs.is_dir() and not any(regs.iterdir()):
        regs.rmdir()
    return [f"regs/{each.name}" for each in files]


def dependency(run: Run, child: Instance) -> str:
    """A child's core, as a dependency: an IP's own, or the workspace's."""
    if child.identity in run.ip_cores:
        return core_key(run.ip_cores[child.identity][1])
    return run.key(child.definition)


def container_core(run: Run, inst: Instance, regs: list[str]) -> dict:
    ent = entity_name(inst.definition)
    deps = sorted({dependency(run, child) for child in inst.children})
    files = [f"rtl/{ent}.vhd"]
    if inst is not run.top:
        files = [f"rtl/{ent}_comp_pkg.vhd"] + files
    rtl = {"files": files, "file_type": "vhdlSource-2008"}
    # the top stays in the default library: Edalize's GHDL flow elaborates it there
    if inst is not run.top:
        rtl["logical_name"] = f"{ent}_lib"
    if deps:
        rtl["depend"] = deps
    filesets = {"rtl": rtl}
    if regs:
        filesets["regs"] = {"files": regs, "file_type": "systemRDLSource"}
    return {
        "name": f"{run.key(inst.definition)}:0.1.0",
        "description": f"{inst.definition} ({inst.kind}). Generated by the "
        "scaffolder every run; do not edit.",
        "filesets": filesets,
        "targets": {"default": {"filesets": list(filesets), "toplevel": ent}},
    }


def top_targets(ent: str, fpga_part: str) -> dict:
    """The top's targets besides `default`."""
    return {
        "sim": {
            "filesets": ["rtl"],
            "toplevel": ent,
            "flow": "sim",
            "flow_options": {"tool": "ghdl"},
        },
        # Questa (the user, 2026-12-06: the commercial tool used at work).
        # Edalize's flow API has no Questa tool (0.6.8), so this target uses
        # its tool API: the one exception to the flow API.
        # -t ps: a Verilog part (e.g. verilog-axi's crossbar) has a `timescale
        # finer than Questa's default resolution, and the design will not load.
        "questa": {
            "default_tool": "modelsim",
            "filesets": ["rtl"],
            "toplevel": ent,
            "tools": {"modelsim": {"vsim_options": ["-t", "ps"]}},
        },
        "synth": {
            "filesets": ["rtl"],
            "toplevel": ent,
            "default_tool": "vivado",
            "tools": {"vivado": {"part": fpga_part}},
        },
    }


def fpga_part(run: Run) -> str:
    """The part Vivado builds for: the FPGA's part number ([Datasheet]; the
    user, 2026-12-20), else the project template's fpga_part, with a warning."""
    definition = part_def(run.model, run.top.definition)
    number = vendor_part(definition, "FpgaPart").part_number
    device = pins_file.device_of(definition)
    problem = part_number_problem(number, device)
    if problem:
        run.warn(f"{run.top.definition}: {problem}: {PART_NUMBER_FIX}")
    return number or run.answers["fpga_part"]


PART_NUMBER_FIX = (
    "set it in its [Datasheet] tab (ha op set_part_number def=FPGA "
    "number=CODE); until then synth builds for the project's fpga_part"
)


def write_container_core(run: Run, inst: Instance, gen: Path, regs: list) -> None:
    ent = entity_name(inst.definition)
    core = container_core(run, inst, regs)
    if inst is run.top:
        core["targets"].update(top_targets(ent, fpga_part(run)))
        add_pins(run, core)
        platform_testbench.scaffold_platform_test(run, gen, core)
    core_file = gen / f"{ent}.core"
    core_file.write_text("CAPI=2:\n" + yaml.safe_dump(core, sort_keys=False))
    run.cores[run.key(inst.definition)] = (core_file, core)
    if inst is run.top:
        doit_tasks.write_tasks(run, (core_file, core))


# ---------------------------------------------------------------- the pins


def scaffold_pins(run: Run) -> None:
    """ws/constraints/<top>_pins.xdc and its core, written once (pins_file)."""
    folder = run.ws / pins_file.FOLDER
    definition = part_def(run.model, run.top.definition)
    entries = [e.definition for e in run.model.index.entries() if e.kind == "partDefs"]
    wiring = pins_file.system_wiring(entries, run.top.definition)
    device = pins_file.device_of(definition)
    written = pins_file.write_once(folder, run.top, device, wiring, pins_core_key(run))
    what = "created (fill in each TBD)" if written else "ok (yours)"
    run.status.append((run.top.definition, "pins file", folder, what))
    xdc = folder / f"{pins_file.base_name(run.top.definition)}.xdc"
    for problem in pins_file.out_of_date(xdc, run.top):
        run.warn(problem)


def pins_core_key(run: Run) -> str:
    return f"{run.vendor}:{run.library}:{pins_file.base_name(run.top.definition)}"


def add_pins(run: Run, core: dict) -> None:
    """The top core's synth target reads the pins file, through its core."""
    core["filesets"]["pins"] = {"depend": [pins_core_key(run)]}
    core["targets"]["synth"]["filesets"].append("pins")


# ---------------------------------------------------------------- the board


def board_trace_problems(settings: Settings) -> list[str]:
    """What stops the scaffold before it writes anything ([board] traces)."""
    if settings.board_traces is None:
        return []
    return board_traces.problems(settings.board_traces)


def scaffold_board_traces(run: Run) -> None:
    """The board's trace files, copied into the top's gen/board_traces/."""
    if run.settings.board_traces is None:
        return
    top_folder, _ = container_folder(run, run.top)
    changes = board_traces.copy(run.settings.board_traces, top_folder)
    count = len(run.settings.board_traces)
    what = "; ".join(changes) if changes else f"ok ({count} file(s))"
    folder = top_folder / board_traces.FOLDER
    run.status.append((run.top.definition, "board traces", folder, what))


# ---------------------------------------------------------------- the report


def print_report(run: Run) -> None:
    for definition, kind, folder, what in run.status:
        shown = shown_path(folder, run.ws) if folder else "-"
        print(f"{definition:22} {kind or '-':18} {shown:32} {what}")
    for note in run.notes:
        print(f"note: {note}")
    for problem in run.problems:
        print(f"warning: {problem}")


def main(argv=None) -> int:
    settings = load_settings(parse_args(argv))
    if isinstance(settings, int):
        return settings
    if settings.file:
        print(f"settings: {settings.file}")
    stopped = board_trace_problems(settings)
    for problem in stopped:
        print(f"error: {problem}", file=sys.stderr)
    if stopped:
        return 1
    run = start_run(settings)
    if isinstance(run, int):
        return run
    scaffold_blocks(run)
    scaffold_pins(run)
    scaffold_board_traces(run)
    print_report(run)
    return 1 if run.problems else 0


if __name__ == "__main__":
    sys.exit(main())

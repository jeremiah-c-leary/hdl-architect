"""hdl_architect.flow.component_subsystem: a ComponentSubsystem's one folder.

The user, 2026-12-06: "The subsystem is basically a component that was broken
down." A ComponentSubsystem (`part def X :> ComponentSubsystem`, which
specializes Subsystem) is drawn as parts and wires like any subsystem, but
its parts' HDL lives in its own folder, as one core and one VHDL library:

    components/<entity>/
      <entity>.core            every run: the files below, in compile order;
                               depends on the cores of its other parts
      rtl/<entity>_ent.vhd     every run: its ports
      rtl/<entity>_rtl.vhd     every run: structural, from the wires
      rtl/<part>_ent.vhd       every run: the part def's ports
      rtl/<part>_rtl.vhd       once, empty; then the designer's

Its own parts are the design's leaves (Rtl, RegisterFile, ...) used nowhere
else. An IP, a vendor IP, a subsystem, and a part def also used outside it
(a design issue, flagged in HA's Package window) keep their own cores, and
the ComponentSubsystem's core depends on them. Nothing is moved or deleted:
folders left from before are reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hdl_architect.core.model import Instance
from hdl_architect.flow import ip_scaffold, scaffold
from hdl_architect.generators.vhdl import entity_block, entity_name, structural

KIND = "ComponentSubsystem"
VHDL_2008 = "vhdlSource-2008"


@dataclass
class Workspace:
    """What `ha scaffold` knows of the workspace, for one ComponentSubsystem."""

    folder: Path  # the workspace
    components: str  # its components folder (the project's rtl_dir)
    core_prefix: str  # vendor:library
    cores: dict  # vendor:library:name -> (core file, core), as found
    ip_cores: dict  # an IP part's identity -> (core file, core)
    notes: list = field(default_factory=list)
    problems: list = field(default_factory=list)


def is_component_subsystem(inst: Instance) -> bool:
    return inst.is_a(KIND)


# -------------------------------------------------- which parts are its files


def own_parts_by_composite(top: Instance, ip_paths: list[str]) -> dict:
    """{ComponentSubsystem definition: [its parts whose files are in its
    folder]}, one Instance per part def."""
    holders = holders_by_definition(top)
    found: dict[str, list[Instance]] = {}
    for inst in top.walk_post():
        if is_component_subsystem(inst) and inst.definition not in found:
            found[inst.definition] = own_parts(inst, holders, ip_paths)
    return found


def holders_by_definition(top: Instance) -> dict[str, set[str]]:
    """{part def: the part defs that have a part of it}."""
    holders: dict[str, set[str]] = {}
    for inst in top.walk_post():
        for child in inst.children:
            holders.setdefault(child.definition, set()).add(inst.definition)
    return holders


def own_parts(composite: Instance, holders: dict, ip_paths: list[str]) -> list:
    parts, seen = [], set()
    for child in composite.children:
        if child.definition in seen:
            continue
        seen.add(child.definition)
        is_shared = holders[child.definition] != {composite.definition}
        if not is_shared and is_design_leaf(child, ip_paths):
            parts.append(child)
    return parts


def is_design_leaf(child: Instance, ip_paths: list[str]) -> bool:
    """A leaf of the design's own: not a container, an IP or a vendor's block."""
    if child.kind in scaffold.CONTAINERS or child.kind == "UserIp":
        return False
    if child.is_a("VendorIp"):
        return False
    return not scaffold.is_ip_part(child, ip_paths)


def shared_part_notes(top: Instance, own: dict) -> list[str]:
    """A part def used in a ComponentSubsystem and elsewhere too: its own component."""
    holders = holders_by_definition(top)
    notes = []
    for composite in sorted(own):
        for definition in sorted(defs_held_by(holders, composite)):
            others = sorted(holders[definition] - {composite})
            if others:
                notes.append(
                    f"{definition}: used in {KIND} {composite} and in "
                    f"{', '.join(others)}, so it is a component of its own"
                )
    return notes


def defs_held_by(holders: dict, composite: str) -> list[str]:
    return [name for name, holding in holders.items() if composite in holding]


# ---------------------------------------------------------------- its folder


def scaffold_composite(inst: Instance, parts: list, ws: Workspace) -> tuple:
    """Write the ComponentSubsystem's folder. Returns (folder, what)."""
    entity = entity_name(inst.definition)
    folder = ws.folder / ws.components / entity
    (folder / "rtl").mkdir(parents=True, exist_ok=True)
    created = [write_part_files(part, folder) for part in parts]
    set_libraries(inst, parts, ws)
    write_own_files(inst, folder, ws)
    core = write_core(inst, parts, folder, ws)
    report_left_over(inst, parts, folder, ws)
    ws.cores[f"{ws.core_prefix}:{entity}"] = (core_file(inst, folder), core)
    what = "ok; regenerated"
    if any(created):
        what = "created its parts' files; regenerated"
    return folder, what


def write_part_files(part: Instance, folder: Path) -> bool:
    """A part's entity (every run) and architecture (once). True if new."""
    ip_scaffold.write_entity(part, folder)
    _, what = ip_scaffold.write_architecture_once(part, folder)
    return what.startswith("created")


def set_libraries(inst: Instance, parts: list, ws: Workspace) -> None:
    """Its own parts are in its library; the others' come from their cores."""
    own = {part.definition for part in parts}
    for child in inst.children:
        if child.definition in own:
            library = library_name(inst)
        else:
            library = core_library(child, ws)
        if library:
            child.metadata["HdlSource"] = {"vhdl_library": library}


def core_library(child: Instance, ws: Workspace) -> str | None:
    found = ws.ip_cores.get(child.identity) or ws.cores.get(core_key(child, ws))
    return scaffold.logical_name(found[1]) if found else None


def write_own_files(inst: Instance, folder: Path, ws: Workspace) -> None:
    entity_lines, architecture_lines, problems = structural_files(inst)
    entity = entity_name(inst.definition)
    (folder / "rtl" / f"{entity}_ent.vhd").write_text("\n".join(entity_lines))
    (folder / "rtl" / f"{entity}_rtl.vhd").write_text("\n".join(architecture_lines))
    ws.problems += [f"{inst.definition}: {problem}" for problem in problems]


def structural_files(inst: Instance) -> tuple[list, list, list]:
    """The structural VHDL, as an entity file and an architecture file."""
    text, problems = structural(inst)
    entity = entity_name(inst.definition)
    start = text.index(f"architecture structural of {entity} is")
    clauses = [line for line in text[:start] if line.startswith(("library", "use"))]
    entity_lines = (
        generated_header(inst, "entity")
        + ip_scaffold.IEEE
        + [""]
        + entity_block(inst)
        + [""]
    )
    architecture_lines = (
        generated_header(inst, "structural architecture")
        + clauses
        + [""]
        + text[start:]
    )
    return entity_lines, architecture_lines, problems


def generated_header(inst: Instance, what: str) -> list[str]:
    source = inst.source_file.name if inst.source_file else "?"
    return [
        f"-- {entity_name(inst.definition)}: {what} generated by the scaffolder "
        f"from {source} every run.",
        "-- DO NOT EDIT - change the model in HA 2 instead.",
        "",
    ]


# ---------------------------------------------------------------- its core


def write_core(inst: Instance, parts: list, folder: Path, ws: Workspace) -> dict:
    entity = entity_name(inst.definition)
    fileset = {
        "files": compile_order(inst, parts),
        "file_type": VHDL_2008,
        "logical_name": library_name(inst),
    }
    depends = dependencies(inst, parts, ws)
    if depends:
        fileset["depend"] = depends
    core = {
        "name": f"{ws.core_prefix}:{entity}:0.1.0",
        "description": f"{inst.definition} ({inst.kind}). Generated by the "
        "scaffolder every run; do not edit.",
        "filesets": {"rtl": fileset},
        "targets": {"default": {"filesets": ["rtl"], "toplevel": entity}},
    }
    text = "CAPI=2:\n" + yaml.safe_dump(core, sort_keys=False)
    core_file(inst, folder).write_text(text)
    return core


def compile_order(inst: Instance, parts: list) -> list[str]:
    """Each part's entity and architecture, then its own."""
    names = [entity_name(part.definition) for part in parts]
    names.append(entity_name(inst.definition))
    return [f"rtl/{name}_{suffix}.vhd" for name in names for suffix in ("ent", "rtl")]


def dependencies(inst: Instance, parts: list, ws: Workspace) -> list[str]:
    """The cores of its other parts (IPs, vendor IPs, subsystems, shared ones)."""
    own = {part.definition for part in parts}
    found = set()
    for child in inst.children:
        if child.definition in own:
            continue
        if child.identity in ws.ip_cores:
            found.add(scaffold.core_key(ws.ip_cores[child.identity][1]))
        else:
            found.add(core_key(child, ws))
    return sorted(found)


def core_file(inst: Instance, folder: Path) -> Path:
    return folder / f"{entity_name(inst.definition)}.core"


def core_key(inst: Instance, ws: Workspace) -> str:
    return f"{ws.core_prefix}:{entity_name(inst.definition)}"


def library_name(inst: Instance) -> str:
    return f"{entity_name(inst.definition)}_lib"


# ---------------------------------------------------------------- left from before


def report_left_over(inst: Instance, parts: list, folder: Path, ws: Workspace):
    """Cores from before it was a ComponentSubsystem. A core of the same name
    is a problem (FuseSoC would find two); its parts' old cores are notes."""
    for other in same_named_cores(inst, folder, ws):
        ws.problems.append(
            f"{inst.definition}: {shown(block_folder(other), ws)} has a core of "
            f"the same name (from before it was a {KIND}?); delete that folder"
        )
    for part in parts:
        old = ws.cores.get(core_key(part, ws))
        if old:
            ws.notes.append(
                f"{part.definition}: {shown(block_folder(old[0]), ws)} is from before; "
                f"nothing uses it now. Move any HDL of yours into "
                f"{shown(folder, ws)}/rtl/{entity_name(part.definition)}_rtl.vhd, "
                "then delete the old folder"
            )


def same_named_cores(inst: Instance, folder: Path, ws: Workspace) -> list[Path]:
    mine = core_file(inst, folder).resolve()
    return [
        found
        for found in sorted(ws.folder.rglob(mine.name))
        if found.resolve() != mine and "build" not in found.parts
    ]


def block_folder(core: Path) -> Path:
    """A core's block folder (a container's core is in its gen/ folder)."""
    return core.parent.parent if core.parent.name == "gen" else core.parent


def shown(folder: Path, ws: Workspace) -> str:
    return scaffold.shown_path(folder, ws.folder)

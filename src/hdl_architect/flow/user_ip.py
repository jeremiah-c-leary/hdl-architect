"""User IP commands (the IP trial, 2026-12-04).

    ha new-ip SPI_MASTER [--dir ip/spi_master]   make a drawn part def an IP folder
    ha check-map SPI_MASTER [--fill]             its HDL map, as a table

`ha new-ip` moves the part def into a package of its own in the IP's folder
(core/ip_ops.py: it becomes a UserIp), applies the team's `ip` Copier
template there (README, FuseSoC core, rtl/), and writes an HDL map with
every model signal and no entity port yet. The designer then copies the
IP's HDL in, lists it in the core, and an agent fills in the map.

`ha check-map` prints the map from the model's side (each model signal and
the entity port it meets) and every problem; exit 1 if any. `--fill` first
adds a blank entry for every model signal the map lacks (ports added in
HA 2 after `ha new-ip`), keeping every answer. A flow, like `ha scaffold`:
it may call Copier.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from hdl_architect.core import config, hdl_map, ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.ip_ops import make_user_ip
from hdl_architect.core.model import ModelError, hdl_map_file, load_ir
from hdl_architect.flow.scaffold import copier
from hdl_architect.generators.vhdl import entity_name, hdl_ports

IP_TEMPLATE = "ip"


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
    model_file = folder / f"{stem}.json"
    docs = read_model_files(settings["paths"])
    model = ops.Model(docs)
    try:
        result = make_user_ip(
            model, definition, str(model_file), package_for(definition)
        )
    except ops.OpError as error:
        print(f"refused ({error.code}): {error.message}", file=sys.stderr)
        return 1
    apply_template(definition, folder, stem, settings["templates"])
    for changed in result.changed:
        write_model_file(changed, docs[changed])
    write_empty_map(settings["paths"], definition, model_file)
    report_new_ip(definition, folder, result)
    return 0


def package_for(definition: str) -> str:
    """SPI_MASTER -> SpiMasterIp (packages and definitions share one namespace)."""
    words = [w for w in re.split(r"[_\W]+", definition) if w]
    return "".join(w[:1].upper() + w[1:].lower() for w in words) + "Ip"


def apply_template(definition: str, folder: Path, stem: str, templates: Path) -> None:
    copier(
        templates / IP_TEMPLATE,
        folder,
        {"name": definition, "entity": stem, "logical_name": f"{stem}_lib"},
    )


def write_empty_map(paths, definition: str, model_file: Path) -> None:
    """Every model signal, no entity port yet: what the map has to answer."""
    instance = load_ir(paths, definition)
    skeleton = {"entity": "", "ports": {}, "open": {}}
    add_blanks(skeleton, instance)
    hdl_map_file(model_file).write_text(json.dumps(skeleton, indent=2) + "\n")


def fill_map(instance) -> None:
    """Add a blank for every model signal the map lacks; answers are kept."""
    path = hdl_map_file(instance.source_file)
    current = instance.metadata.get("HdlMap") or {"entity": "", "ports": {}}
    current.pop("file", None)
    current.setdefault("open", {})
    added = add_blanks(current, instance)
    path.write_text(json.dumps(current, indent=2) + "\n")
    print(f"--fill: {added} blank(s) added to {path.name}\n")


def add_blanks(hdl_map_doc: dict, instance) -> int:
    added = 0
    ports = hdl_map_doc.setdefault("ports", {})
    for port in hdl_ports(instance):
        entries = ports.setdefault(port.name, {})
        for signal in port.signals:
            if signal.name not in entries and not entries.get("prefix"):
                entries[signal.name] = ""
                added += 1
    return added


def report_new_ip(definition: str, folder: Path, result) -> None:
    print(f"wrote {', '.join(result.changed)}")
    for note in result.notes:
        print(note)
    print(f"Copy the IP's HDL into {folder / 'rtl'} and list it in the core.")
    print(f"After any port change: `ha check-map {definition} --fill`, then fill")
    print("in the HDL map's blanks (an agent can, from the entity).")


# ---------------------------------------------------------------- ha check-map


def check_map(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="ha check-map", description="A UserIp's HDL map, from the model's side."
    )
    ap.add_argument("definition", help="the UserIp part def, e.g. SPI_MASTER")
    ap.add_argument("--config", help="settings file (default: ha.toml here or above)")
    ap.add_argument(
        "--fill", action="store_true", help="add blanks for signals the map lacks"
    )
    args = ap.parse_args(argv)
    try:
        cfg, _ = config.load(args.config)
        paths = cfg.get("model", {}).get("paths") or ["."]
        instance = load_ir(paths, args.definition)
        if args.fill and instance.kind == "UserIp":
            fill_map(instance)
            instance = load_ir(paths, args.definition)
    except ModelError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if instance.kind != "UserIp":
        print(f"error: {args.definition} is a {instance.kind}, not a UserIp")
        return 1
    mapped = hdl_map.resolve(instance, hdl_ports(instance))
    print_map(instance, mapped)
    return 1 if mapped.problems else 0


def print_map(instance, mapped) -> None:
    print(f"{mapped.entity or '(no entity)'} <- {instance.definition}")
    print()
    port_width = max((len(r.port) for r in mapped.rows), default=4)
    signal_width = max((len(r.signal) for r in mapped.rows), default=6)
    previous = None
    for row in mapped.rows:
        shown_port = row.port if row.port != previous else ""
        previous = row.port
        print(
            f" {shown_port:<{port_width}}  {row.signal:<{signal_width}}  "
            f"{arrow_text(row)}"
        )
    for name, reason in mapped.open_outputs.items():
        print(f" entity output left open: {name}" + (f'  "{reason}"' if reason else ""))
    for problem in mapped.problems:
        print(f"problem: {problem}")
    if not mapped.problems:
        print("\nno problems; the compiler checks names, directions and widths")


def arrow_text(row) -> str:
    """`-> s_axi_awaddr`: into the IP; `<- s_axi_rdata`: out of it."""
    if row.unused:
        return "·  unused" + (f'  "{row.note}"' if row.note else "")
    if row.entity_port is None:
        return "?  (to fill in)"
    arrow = "->" if row.direction == "in" else "<-"
    facts = []
    if row.invert:
        facts.append("inverted")
    if row.bits:
        facts.append(f"bits {row.bits} only")
    shown = f"  ({', '.join(facts)})" if facts else ""
    note = f'  "{row.note}"' if row.note else ""
    return f"{arrow} {row.entity_port}{shown}{note}"

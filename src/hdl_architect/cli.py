"""`ha`: one command for the editor, the model and every generator.

    ha new DIR --top NAME [--device D]         start a new design
    ha serve    --path DIR ...                 HA 2, the drawing editor
    ha check    --path DIR ...                 check the model (schema, names, imports)
    ha check    --activity [NAME] | --explain RULE | --rules   the process rules
    ha check    --phase NAME | --phases        the process by phase
    ha update-library [--check]                bring the design's library/ up to date
    ha import-requirements                     the requirements (ReqIF) into the model
    ha ir       --path DIR ... --top NAME      dump the elaborated IR as JSON
    ha gen NAME ...                            run a generator (ha gen --list)
    ha scaffold ...                            create or update a workspace
    ha scaffold-ip [DEF ...]                   an IP's core, entity and architecture
    ha scaffold-sdd                            the SDD's hand-written files (doc/sdd/)
    ha regs ...                                each block's register VHDL (PeakRDL)
    ha regs-ip [DEF ...]                       an IP's register VHDL, in its folder
    ha new-ip DEF [--dir ip/name]              make a drawn part def a user IP folder
    ha report resources                        estimates vs the target device
    ha report devices                          the design on every device of the family
    ha report actions                          what the FPGA does, step by step
    ha report addresses                        each memory map, from its root
    ha connect [--sheet NAME] A B              wire two existing ports (a.p or p)
    ha set-interface DEF.PORT... --type T      set ports' interface (--none clears)
    ha add-port DEF.PORT [--type T]            add a port
    ha rename-port DEF.OLD NEW                 rename a port, and its wires and pairings
    ha delete-port DEF.PORT                    delete a port, its wires and pairings
    ha add-part-def NAME --kind K              add a part def of kind K
    ha add-part-usage SHEET.PART --def D       add a part usage of part def D
    ha rename-part SHEET.OLD NEW               rename a part, and its wires
    ha delete-part SHEET.PART                  delete a part and its wires
    ha rename-def OLD NEW                      rename a definition everywhere
    ha set-def SHEET.PART DEF                  make a part another def
    ha set-kind DEF KIND                       make a def another kind
    ha op NAME key=value ...                   any model operation (ha op --list)

Generators are plugins: any installed package can add one through the
`hdl_architect.generators` entry point group (name = module:main), the way
PeakRDL finds its exporters.
"""

from __future__ import annotations

import sys
from importlib.metadata import entry_points

GROUP = "hdl_architect.generators"


def _generators() -> dict:
    return {ep.name: ep for ep in entry_points(group=GROUP)}


def _check(argv) -> int:
    import argparse

    ap = argparse.ArgumentParser(
        prog="ha check",
        description="Check every model file on the search path (--path, "
        "else ha.toml's [model] paths); or "
        "check the design against the process rules (--activity, --explain, "
        "--rules), with ha.toml's [model] paths and top.",
    )
    ap.add_argument("--path", action="append", dest="paths", metavar="DIR")
    ap.add_argument(
        "--activity",
        nargs="?",
        const="",
        metavar="NAME",
        help="the process's tasks and sub-processes and their findings; with "
        "NAME (e.g. define-resets, a task, or detail-architecture, a "
        "sub-process), its rules and findings. Exit 1 when there are findings.",
    )
    # --step: the old name of --activity (deprecated 2026-12-27, Decided 9 of
    # the process phases): it still works, warns, and is not in --help.
    ap.add_argument("--step", nargs="?", const="", help=argparse.SUPPRESS)
    ap.add_argument(
        "--phase",
        metavar="NAME",
        help="one phase's activities and rules (bid, architecture, "
        "preliminary-design, simulation, build, documentation). Exit 1 until "
        "it is green.",
    )
    ap.add_argument(
        "--phases",
        action="store_true",
        help="every activity by every phase, as a table (exit 0)",
    )
    ap.add_argument("--explain", metavar="RULE", help="what a rule checks, and why")
    ap.add_argument("--rules", action="store_true", help="every rule (docs/rules.md)")
    ap.add_argument(
        "--json",
        action="store_true",
        help="--activity's, --phase's or --phases' results as JSON",
    )
    ap.add_argument("--config", help="settings file (default: ha.toml here or above)")
    a = ap.parse_args(argv)
    if a.explain:
        return _explain_rule(a.explain)
    if a.rules:
        from hdl_architect.core.process.text import rules_markdown

        print(rules_markdown(), end="")
        return 0
    if a.step is not None:
        print(DEPRECATED_STEP, file=sys.stderr)
        a.activity = a.step if a.activity is None else a.activity
    if a.activity is not None:
        return _check_step(a)
    if a.phase is not None or a.phases:
        return _check_phase(a)
    paths = a.paths or _settings_paths(a.config)
    if not paths:
        ap.error("needs --path or an ha.toml with [model] paths")
    return _check_files(paths)


def _settings_paths(config_path: str | None) -> list[str]:
    """ha.toml's [model] paths, as every other command reads them (the
    button LED trial, 2026-12-20: `ha check` alone asked for --path)."""
    from hdl_architect.core import config
    from hdl_architect.core.model import ModelError

    try:
        settings, _ = config.load(config_path)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return []
    return settings.get("model", {}).get("paths") or []


def _check_files(paths) -> int:
    from hdl_architect.core.model import ModelError, check_model

    try:
        check_model(paths)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print("model ok")
    return 0


def _explain_rule(rule_id: str) -> int:
    from hdl_architect.core.process.rules import all_rules, rule_named
    from hdl_architect.core.process.text import explain_lines

    found = rule_named(rule_id)
    if found is None:
        known = ", ".join(each.id for each in all_rules())
        print(f"error: no rule {rule_id} (the rules: {known})", file=sys.stderr)
        return 2
    print("\n".join(explain_lines(found)))
    return 0


DEPRECATED_STEP = "ha: --step is deprecated, use --activity"


def _check_step(a) -> int:
    """`ha check --activity [NAME]`: exit 1 when it (or any) has findings."""
    import json

    from hdl_architect.core.process.steps import PROCESS, step_named
    from hdl_architect.core.process.text import overview_lines, step_json, step_lines

    step = step_named(a.activity) if a.activity else PROCESS
    if step is None:
        slugs = ", ".join(each.slug for each in PROCESS.walk() if each is not PROCESS)
        print(
            f"error: no activity {a.activity} (the activities: {slugs})",
            file=sys.stderr,
        )
        return 2
    results = _process_results(a)
    if results is None:
        return 1
    result = results.of_step(step)
    if a.json:
        print(json.dumps(step_json(result), indent=2, ensure_ascii=False))
    elif step is PROCESS:
        print("\n".join(overview_lines(result)))
    else:
        print("\n".join(step_lines(result)))
    return 1 if result.findings() else 0


def _process_results(a):
    """The design's process results, or None (the error said)."""
    from hdl_architect.core.design_facts import design_settings
    from hdl_architect.core.model import ModelError, _JsonModel
    from hdl_architect.core.process.design import Design
    from hdl_architect.core.process.results import Results

    try:
        settings = design_settings(a.config)
        model = _JsonModel(a.paths or settings.paths)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return None
    return Results(Design(model, settings.top))


def _check_phase(a) -> int:
    """`ha check --phase NAME` (exit 1 until it is green) or `--phases`."""
    from hdl_architect.core.process.phases import PHASES, phase_named

    phase = phase_named(a.phase) if a.phase else None
    if a.phase and phase is None:
        slugs = ", ".join(each.slug for each in PHASES)
        print(f"error: no phase {a.phase} (the phases: {slugs})", file=sys.stderr)
        return 2
    results = _process_results(a)
    if results is None:
        return 1
    if phase is None:
        return _print_table(results, a.json)
    return _print_phase(results, phase, a.json)


def _print_table(results, as_json: bool) -> int:
    import json

    from hdl_architect.core.process.phase_text import table_json, table_lines

    if as_json:
        print(json.dumps(table_json(results), indent=2, ensure_ascii=False))
    else:
        print("\n".join(table_lines(results)))
    return 0


def _print_phase(results, phase, as_json: bool) -> int:
    import json

    from hdl_architect.core.process.phase_text import is_green, phase_json
    from hdl_architect.core.process.phase_text import phase_lines
    from hdl_architect.core.process.steps import PROCESS

    result = results.of_phase(PROCESS, phase)
    if as_json:
        print(json.dumps(phase_json(result, phase), indent=2, ensure_ascii=False))
    else:
        print("\n".join(phase_lines(result, phase)))
    return 0 if is_green(result) else 1


# ---------------------------------------------------------------- model operations
# Each `ha <op>` command runs one core.ops operation on the model files: the
# same rules HA 2 uses. Settings from ha.toml ([model] paths, top); options
# override it. Every command shares _run_op: load, run, write, report.
def _op_parser(prog: str, description: str):
    import argparse

    ap = argparse.ArgumentParser(
        prog=f"ha {prog}",
        description=description + " Settings from ha.toml ([model] paths, top); "
        "options override it.",
    )
    ap.add_argument("--path", action="append", dest="paths", metavar="DIR")
    ap.add_argument("--config", help="settings file (default: ha.toml here or above)")
    ap.add_argument(
        "--json",
        action="store_true",
        help="print what changed as JSON (the same entries as the [ADDED] ... lines)",
    )
    ap.add_argument(
        "--automatic",
        action="store_true",
        help="let the command guess as HA 2 does: a new block's clk and rst, a "
        "new port's only clock (default: no guesses; ha check names what is "
        "left)",
    )
    return ap


def _run_op(a, call) -> int:
    """Load the model, run `call(model, args, cfg)`, write what changed, and
    say what changed: one classified line per change (core/changes.py), or
    the same as JSON with --json."""
    import copy

    from hdl_architect.core import changes, config, ops
    from hdl_architect.core.files import read_model_files, write_model_file
    from hdl_architect.core.model import ModelError

    try:
        cfg, _ = config.load(a.config)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    model_cfg = cfg.get("model", {})
    paths = a.paths or model_cfg.get("paths")
    if not paths:
        print("error: need --path (or [model] paths in ha.toml)", file=sys.stderr)
        return 2
    docs = read_model_files(paths)
    before = copy.deepcopy(docs)
    try:
        with changes.recording() as automatic, changes.guesses(a.automatic):
            result = call(ops.Model(docs), a, model_cfg)
    except ops.OpError as e:
        return _refused(a, e)
    for f in result.changed:
        write_model_file(f, docs[f])
    made = changes.report(before, docs, (result.notes, automatic))
    _say_what_changed(a, made, result.changed)
    return 0


def _refused(a, error) -> int:
    """Nothing changed: why, on stderr (or as JSON on stdout with --json)."""
    import json

    if getattr(a, "json", False):
        refused = {"code": error.code, "message": error.message}
        print(json.dumps({"refused": refused}, indent=2))
    else:
        print(f"refused ({error.code}): {error.message}", file=sys.stderr)
    return 1


def _say_what_changed(a, made, wrote: list) -> None:
    import json

    from hdl_architect.core import changes

    if getattr(a, "json", False):
        print(json.dumps(changes.as_json(made, wrote), indent=2, ensure_ascii=False))
        return
    for line in changes.as_lines(made):
        print(line)
    print(f"wrote {', '.join(wrote) or 'nothing'}")


def _def_port(ap, text: str) -> tuple[str, str]:
    d, _, port = text.partition(".")
    if not port:
        ap.error(f"{text}: give a port as Def.port")
    return d, port


LISTS = {"add-port": "interfaces", "set-interface": "interfaces"}
LISTS.update({"add-part-def": "kinds", "set-kind": "kinds"})
LISTS.update({"add-part-usage": "part defs"})
LIST_HELP = {
    "interfaces": "list the interfaces (port defs) by family, and exit",
    "kinds": "list the kinds, and exit",
    "part defs": "list the part defs a part usage can be, and exit",
}


def _op_command(cmd: str, argv) -> int:
    from hdl_architect.core import ops

    if cmd in LISTS and "--list" in argv:
        return _list_choices(cmd, [word for word in argv if word != "--list"])

    def sheet(a, cfg):
        if not (a.sheet or cfg.get("top")):
            raise ops.OpError("bad_request", "need --sheet (or [model] top in ha.toml)")
        return a.sheet or cfg.get("top")

    if cmd == "connect":
        ap = _op_parser(
            "connect",
            "Wire two existing ports on a sheet: two component ports (part.port) get "
            "a connect, a sheet port and a component port a bind.",
        )
        ap.add_argument("a", help="first end: part.port, or a sheet port's name")
        ap.add_argument("b", help="second end")
        ap.add_argument(
            "--sheet", help="the part def whose sheet (default: [model] top)"
        )
        a = ap.parse_args(argv)
        return _run_op(a, lambda m, a, cfg: ops.connect(m, sheet(a, cfg), a.a, a.b))
    if cmd == "set-interface":
        ap = _op_parser(
            "set-interface",
            "Set the interface (port def) of ports, given as Def.port. An untyped "
            "port wired to one on the sheet gets the matching interface too.",
        )
        ap.add_argument("ports", nargs="+", metavar="DEF.PORT")
        t = ap.add_mutually_exclusive_group(required=True)
        t.add_argument("--type", help="the port def, e.g. Axi4LiteSubordinate")
        t.add_argument("--none", action="store_true", help="remove the interface")
        ap.add_argument("--sheet", help="whose wires to follow (default: [model] top)")
        a = ap.parse_args(argv)
        ports = [_def_port(ap, x) for x in a.ports]
        return _run_op(
            a,
            lambda m, a, cfg: ops.set_interface(
                m, ports, None if a.none else a.type, a.sheet or cfg.get("top")
            ),
        )
    if cmd == "add-port":
        ap = _op_parser("add-port", "Add a port to a part def (Def.port).")
        ap.add_argument("port", metavar="DEF.PORT")
        ap.add_argument("--type", help="its interface (a port def; see --list)")
        ap.add_argument("--list", action="store_true", help=LIST_HELP["interfaces"])
        a = ap.parse_args(argv)
        d, port = _def_port(ap, a.port)
        return _run_op(a, lambda m, a, cfg: ops.add_port(m, d, port, a.type))
    if cmd == "rename-port":
        ap = _op_parser(
            "rename-port",
            "Rename a port (Def.old -> new) and every wire and clock pairing that "
            "refers to it.",
        )
        ap.add_argument("port", metavar="DEF.OLD")
        ap.add_argument("new")
        a = ap.parse_args(argv)
        d, old = _def_port(ap, a.port)
        return _run_op(a, lambda m, a, cfg: ops.rename_port(m, d, old, a.new))
    if cmd == "delete-port":
        ap = _op_parser(
            "delete-port",
            "Delete a port (Def.port), every wire to it and any clock pairing that "
            "names it.",
        )
        ap.add_argument("port", metavar="DEF.PORT")
        a = ap.parse_args(argv)
        d, port = _def_port(ap, a.port)
        return _run_op(a, lambda m, a, cfg: ops.delete_port(m, d, port))
    if cmd == "add-part-def":
        ap = _op_parser(
            "add-part-def",
            "Add a part def (a block's definition) of a kind, used by no part "
            "yet: then add-part-usage makes each part of it. Identical blocks "
            "are one part def with several part usages. A new block has no "
            "ports; with --automatic it starts with clk and rst, as in HA 2.",
        )
        ap.add_argument("name", metavar="NAME", help="its name, e.g. AdcSpi")
        ap.add_argument("--kind", required=True, help="its kind (see --list)")
        ap.add_argument("--top", help="whose package it goes in (default: [model] top)")
        ap.add_argument("--list", action="store_true", help=LIST_HELP["kinds"])
        a = ap.parse_args(argv)
        return _run_op(
            a,
            lambda m, a, cfg: ops.add_part_def(m, _top_of(a.top, cfg), a.name, a.kind),
        )
    if cmd == "add-part-usage":
        ap = _op_parser(
            "add-part-usage",
            "Add a part (a part usage) of an existing part def to a sheet. "
            "Make the part def first with add-part-def.",
        )
        ap.add_argument("part", metavar="SHEET.PART")
        ap.add_argument(
            "--def", dest="def_name", required=True, help="its part def (see --list)"
        )
        ap.add_argument("--list", action="store_true", help=LIST_HELP["part defs"])
        a = ap.parse_args(argv)
        sh, name = _def_port(ap, a.part)
        return _run_op(a, lambda m, a, cfg: ops.add_part(m, sh, name, None, a.def_name))
    if cmd == "rename-part":
        ap = _op_parser(
            "rename-part", "Rename a part (SHEET.OLD -> new) and its wires."
        )
        ap.add_argument("part", metavar="SHEET.OLD")
        ap.add_argument("new")
        a = ap.parse_args(argv)
        sh, old = _def_port(ap, a.part)
        return _run_op(a, lambda m, a, cfg: ops.rename_part(m, sh, old, a.new))
    if cmd == "delete-part":
        ap = _op_parser("delete-part", "Delete a part (SHEET.PART) and its wires.")
        ap.add_argument("part", metavar="SHEET.PART")
        a = ap.parse_args(argv)
        sh, name = _def_port(ap, a.part)
        return _run_op(a, lambda m, a, cfg: ops.delete_part(m, sh, name))
    if cmd == "rename-def":
        ap = _op_parser(
            "rename-def", "Rename a definition and every reference to it in the model."
        )
        ap.add_argument("old")
        ap.add_argument("new")
        a = ap.parse_args(argv)
        return _run_op(a, lambda m, a, cfg: ops.rename_def(m, a.old, a.new))
    if cmd == "set-def":
        ap = _op_parser(
            "set-def",
            "Make a part (SHEET.PART) another part def; wires to ports the new def "
            "lacks are removed.",
        )
        ap.add_argument("part", metavar="SHEET.PART")
        ap.add_argument("def_name", metavar="DEF")
        a = ap.parse_args(argv)
        sh, name = _def_port(ap, a.part)
        return _run_op(a, lambda m, a, cfg: ops.set_part_def(m, sh, name, a.def_name))
    if cmd == "set-kind":
        ap = _op_parser(
            "set-kind", "Make a part def of another kind (Rtl, Subsystem, ...)."
        )
        ap.add_argument("def_name", metavar="DEF")
        ap.add_argument("kind")
        a = ap.parse_args(argv)
        return _run_op(a, lambda m, a, cfg: ops.set_kind(m, a.def_name, a.kind))
    raise KeyError(cmd)


def _op_generic(argv) -> int:
    """`ha op NAME key=value ...`: any model operation, by name (core.ops)."""
    import json

    from hdl_architect.core import ops

    if _asks_op_help(argv):
        return _print_op_help(argv[0])
    ap = _op_parser(
        "op",
        "Run any model operation by name (the operations HA 2 uses): "
        "ha op NAME key=value ... A value is read as JSON when it parses (numbers, "
        "true, null, lists), else as text; a missing `sheet` is [model] top. "
        "ha op --list lists the operations and their arguments; "
        "ha op NAME --help explains one.",
    )
    ap.add_argument("name", nargs="?")
    ap.add_argument("args", nargs="*", metavar="KEY=VALUE")
    ap.add_argument("--list", action="store_true", help="list the operations")
    a = ap.parse_args(argv)
    if a.list or not a.name:
        _list_ops()
        return 0
    args = {}
    for kv in a.args:
        k, eq, v = kv.partition("=")
        if not eq:
            ap.error(f"{kv}: give arguments as key=value")
        try:
            args[k] = json.loads(v)
        except json.JSONDecodeError:
            args[k] = v

    def call(m, _a, cfg):
        required = ops.operations().get(a.name, (None, [], []))[1]
        for key in DEFAULTS_TO_TOP:  # top too (the button LED trial, 2026-12-20)
            if key in required and key not in args and cfg.get("top"):
                args[key] = cfg["top"]
        return _run_with_help_hint(m, a.name, args)

    return _run_op(a, call)


def _top_of(top: str | None, cfg: dict) -> str:
    from hdl_architect.core import ops

    if not (top or cfg.get("top")):
        raise ops.OpError("bad_request", "need --top (or [model] top in ha.toml)")
    return top or cfg["top"]


def _list_choices(cmd: str, argv) -> int:
    """`ha add-port --list` and the like: what the command may be given,
    from the design's model (core/choices.py)."""
    from hdl_architect.core import choices, config, ops
    from hdl_architect.core.files import read_model_files
    from hdl_architect.core.model import ModelError

    ap = _op_parser(cmd, f"{cmd} --list: {LIST_HELP[LISTS[cmd]]}.")
    a, _ = ap.parse_known_args(argv)
    try:
        cfg, _ = config.load(a.config)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    paths = a.paths or cfg.get("model", {}).get("paths")
    if not paths:
        # no design here: the standard library's choices (the button LED
        # trial, 2026-12-20: listing the kinds needs no model)
        from hdl_architect.core.new_design import library_files

        print("(no design here: the standard library's)")
        paths = [str(library_files()[0].parent)]
    model = ops.Model(read_model_files(paths))
    texts = {
        "interfaces": choices.interfaces_text,
        "kinds": choices.kinds_text,
        "part defs": choices.part_defs_text,
    }
    print(texts[LISTS[cmd]](model))
    return 0


def _asks_op_help(argv) -> bool:
    """`ha op NAME --help` (or -h): the operation's own help."""
    if not argv or argv[0].startswith("-"):
        return False
    return any(word in ("-h", "--help") for word in argv[1:])


def _print_op_help(name: str) -> int:
    from hdl_architect.core import op_help, ops

    every = ops.operations()
    if name not in every:
        print(f"error: no operation {name!r} (see `ha op --list`)", file=sys.stderr)
        return 2
    _, required, optional = every[name]
    print(op_help.help_text(name, required, optional))
    return 0


def _list_ops() -> None:
    """One line each: the name, the arguments, and what it does if written."""
    from hdl_architect.core import op_help, ops

    for name, (_, required, optional) in sorted(ops.operations().items()):
        words = " ".join(required + ["[" + key + "]" for key in optional])
        summary = op_help.summary_of(name)
        print(f"  {name:24} {words}" + (f"\n  {'':24} {summary}" if summary else ""))
    print("\nha op NAME --help: an operation's arguments, their shapes, an example.")


ARGUMENT_REFUSALS = ("bad_request", "bad_value")


# Op arguments that default to ha.toml's [model] top when left out.
DEFAULTS_TO_TOP = ("sheet", "top")


def _run_with_help_hint(model, name: str, args: dict):
    """ops.run, but a refused or misshapen argument ends with where its
    shape is explained (the bid trial, 2026-12-13: set_windows windows=x
    gave a Python traceback)."""
    from hdl_architect.core import op_help, ops

    hint = op_help.help_hint(name)
    try:
        return ops.run(model, name, args)
    except ops.OpError as error:
        if error.code in ARGUMENT_REFUSALS:
            raise ops.OpError(error.code, f"{error.message} {hint}") from error
        raise
    except (AttributeError, KeyError, TypeError) as error:
        message = f"{name}: an argument is not the shape it takes ({error!r}) {hint}"
        raise ops.OpError("bad_request", message) from error


OP_COMMANDS = (
    "connect",
    "set-interface",
    "add-port",
    "rename-port",
    "delete-port",
    "add-part-def",
    "add-part-usage",
    "rename-part",
    "delete-part",
    "rename-def",
    "set-def",
    "set-kind",
)


REPORTS = {
    "resources": "hdl_architect.reports.resources",
    "devices": "hdl_architect.reports.devices",
    "actions": "hdl_architect.reports.actions",
    "addresses": "hdl_architect.reports.addresses",
}


def _report(argv) -> int:
    """`ha report NAME`: print what the model says; no files are written."""
    from importlib import import_module

    if not argv or argv[0] not in REPORTS:
        print(f"usage: ha report {{{','.join(sorted(REPORTS))}}} ...", file=sys.stderr)
        return 2
    return import_module(REPORTS[argv[0]]).main(argv[1:])


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "new":
        from hdl_architect.core.new_design import main as run

        return run(rest)
    if cmd == "serve":
        from hdl_architect.editor.server import main as run

        return run(rest)
    if cmd == "check":
        return _check(rest)
    if cmd == "import-requirements":
        from hdl_architect.core.requirements_import import main as run

        return run(rest)
    if cmd == "update-library":
        from hdl_architect.core.library_update import main as run

        return run(rest)
    if cmd == "ir":
        from hdl_architect.core.model import main as run

        return run(rest)
    if cmd in OP_COMMANDS:
        return _op_command(cmd, rest)
    if cmd == "op":
        return _op_generic(rest)
    if cmd == "report":
        return _report(rest)
    if cmd == "new-ip":
        from hdl_architect.flow.user_ip import new_ip

        return new_ip(rest)
    if cmd == "scaffold":
        from hdl_architect.flow.scaffold import main as run

        return run(rest)
    if cmd == "regs":
        from hdl_architect.flow.register_vhdl import main as run

        return run(rest)
    if cmd == "regs-ip":
        from hdl_architect.flow.register_vhdl import main_ip as run

        return run(rest)
    if cmd == "scaffold-sdd":
        from hdl_architect.sdd.scaffold import main as run

        return run(rest)
    if cmd == "scaffold-ip":
        from hdl_architect.flow.ip_scaffold import main as run

        return run(rest)
    if cmd == "gen":
        gens = _generators()
        if not rest or rest[0] in ("--list", "-h", "--help"):
            print("generators:", ", ".join(sorted(gens)) or "(none installed)")
            return 0
        if rest[0] not in gens:
            print(
                f"error: no generator '{rest[0]}' (installed: "
                f"{', '.join(sorted(gens))})",
                file=sys.stderr,
            )
            return 2
        return gens[rest[0]].load()(rest[1:])
    if cmd == "add-part":
        print(
            "error: add-part is now two commands: ha add-part-def NAME --kind K "
            "(the part def), then ha add-part-usage SHEET.PART --def NAME "
            "(each part of it)",
            file=sys.stderr,
        )
        return 2
    print(f"error: unknown command '{cmd}' (ha --help)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

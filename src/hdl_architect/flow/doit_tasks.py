"""hdl_architect.flow.doit_tasks: the workspace's doit tasks, from `ha
scaffold` (the user, 2026-12-30: the scaffold hands the designer and the
verifier a ready environment; agents run tools only through doit).

    ws/gen/doit_tasks.py      every run: the tasks the model implies
    ws/gen/elfws_ha.py        every run: the ELFWS parser for ha's own logs
                              (a copy of flow/elfws_ha.py; `doit sdd` uses it)
    ws/dodo.py                once: imports them; the designer's own tasks
    <top>/waivers/<log>.yaml  once: ELFWS waivers for each checked log (each
                              test's, Vivado's synth and impl, ha check's),
                              beside the block (written by hand, reviewed in
                              the MR)

The tasks: `regs` (ha regs), `compile` (the top's questa target), `test`
(one subtask per test: `test:platform`, the platform register test), `sdd`
(ha gen sdd, then ELFWS on its log with doc/sdd/sdd_waivers.yaml; the user,
2026-12-31) and `fmt` (rdlfmt on the hand-written .rdl files: `fmt:fix`
rewrites them, `fmt:check` only checks, with JUnit for CI; the user,
2026-12-31, after the P1 designer ran rdlfmt by hand). Also from the user,
2026-12-31 (the P1 agents' lists, before the next stage): `build` (the synth
target to a bitstream, then ELFWS on Vivado's logs), `stacv` (each
interface's XDC and report script), `regen` (ha scaffold and ha regs; fails
when gen/ changes, or any other file does) and `check` (ha check, and every
process rule's findings through ELFWS).

A test runs its FuseSoC target into build/<test>/, checks its log with ELFWS
against its waiver file, and writes JUnit to build/reports/<test>.xml.
doit's state file is build/.doit.db, so nothing of doit's is committed.
Every path in the generated file is relative to the workspace, so the file
is the same on every machine.
"""

from __future__ import annotations

import os
from pathlib import Path
from string import Template

from hdl_architect.flow import platform_testbench

TASKS_FILE = Path("gen") / "doit_tasks.py"
HA_PARSER = Path("gen") / "elfws_ha.py"
DODO = "dodo.py"
WAIVERS = "waivers"
TOOL = "modelsim"  # FuseSoC's work folder for a target is <target>-<tool>
SYNTH = "synth"  # the top core's Vivado target (flow/scaffold.py writes it)
SYNTH_TOOL = "vivado"
WAIVED_LOGS = ("vivado_synth", "vivado_impl", "ha_check")  # beside the tests'


def write_tasks(run, top_core: tuple[Path, dict]) -> None:
    """gen/doit_tasks.py (every run), dodo.py and the waiver files (once)."""
    if run.settings.file is None:
        run.notes.append("no doit tasks: they need an ha.toml (--config)")
        return
    core_file, core = top_core
    top = core_file.parent.parent  # <top>/gen/<top>.core
    text = tasks_text(run, core["name"], top, core)
    path = run.ws / TASKS_FILE
    path.parent.mkdir(exist_ok=True)
    if not path.is_file() or path.read_text() != text:
        path.write_text(text)
    write_parser(run.ws / HA_PARSER)
    write_once(run.ws / DODO, DODO_TEXT)
    write_once(top / WAIVERS / f"{Path(platform_testbench.LOG).stem}.yaml", WAIVER)
    for log in WAIVED_LOGS:
        write_once(top / WAIVERS / f"{log}.yaml", WAIVER)


def write_parser(path: Path) -> None:
    """The ELFWS parser for ha's logs, copied as it is (rewritten when HA's
    copy changes)."""
    text = Path(__file__).with_name(HA_PARSER.name).read_text()
    if not path.is_file() or path.read_text() != text:
        path.write_text(text)


def write_once(path: Path, text: str) -> None:
    """A file the designer owns from then on: written only if missing."""
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def relative(path, ws: Path) -> str:
    return Path(os.path.relpath(Path(path).resolve(), ws.resolve())).as_posix()


def platform_test(ws: Path, top: Path, core: dict) -> dict:
    """The platform register test: its target, log, parser and waivers."""
    target = platform_testbench.TARGET
    build_name = core["name"].replace(":", "_")
    log = Path(build_name) / f"{target}-{TOOL}" / platform_testbench.LOG
    parser = top / "gen" / platform_testbench.TB_DIR / platform_testbench.PARSER
    waivers = top / WAIVERS / f"{Path(platform_testbench.LOG).stem}.yaml"
    return {
        "name": target,
        "doc": "the platform register test (every window, through the fabric)",
        "target": target,
        "log": log.as_posix(),
        "parser": relative(parser, ws),
        "waivers": relative(waivers, ws),
    }


def synth_build(ws: Path, top: Path, core: dict) -> dict | None:
    """The bitstream build: FuseSoC's synth target, where Vivado leaves its
    logs and the bitstream, and the waiver file for each log. None when the
    top core has no synth target (no device yet)."""
    target = core.get("targets", {}).get(SYNTH)
    if not target:
        return None
    build_name = core["name"].replace(":", "_")
    runs = Path(build_name) / f"{SYNTH}-{SYNTH_TOOL}" / f"{build_name}.runs"
    waivers = top / WAIVERS
    return {
        "target": SYNTH,
        "runs": runs.as_posix(),
        "bitstream": f"impl_1/{target['toplevel']}.bit",
        "waivers": relative(waivers, ws),
    }


def tasks_text(run, top_core: str, top: Path, core: dict) -> str:
    """The generated file: a pure function of the settings and the top core."""
    ws = run.ws
    model = sorted({relative(path, ws) for path in model_folders(run.settings)})
    return TASKS.substitute(
        config=repr(relative(run.settings.file, ws)),
        top_core=repr(top_core),
        model=repr(model),
        tests=tests_literal([platform_test(ws, top, core)]),
        build=dict_literal(synth_build(ws, top, core)),
        check_waivers=repr(relative(top / WAIVERS / "ha_check.yaml", ws)),
    )


def model_folders(settings) -> list:
    return [*settings.paths, *settings.ip_paths]


def tests_literal(tests: list[dict]) -> str:
    """The TESTS list, one key per line (readable in the generated file)."""
    lines = ["["]
    for test in tests:
        lines.append("    {")
        lines += [f"        {key!r}: {value!r}," for key, value in test.items()]
        lines.append("    },")
    lines.append("]")
    return "\n".join(lines)


def dict_literal(values: dict | None) -> str:
    """A dict, one key per line; None as it is."""
    if values is None:
        return "None"
    lines = ["{"]
    lines += [f"    {key!r}: {value!r}," for key, value in values.items()]
    lines.append("}")
    return "\n".join(lines)


TASKS = Template('''\
"""This workspace's doit tasks, generated by `ha scaffold` from the model.

Do not edit: every `ha scaffold` rewrites this file. dodo.py imports it; a
task of your own goes in dodo.py (ask the owner first). `doit list` shows
the tasks, `doit list --all` the tests too.

    doit regs            each block's register VHDL (ha regs)
    doit compile         the design, compiled with Questa (the questa target)
    doit test            every test; `doit test:platform` runs one
    doit sdd             the SDD in build/sdd/ (ha gen sdd), its warnings
                         checked by ELFWS: JUnit in build/reports/sdd.xml
    doit fmt             format each hand-written .rdl (rdlfmt), then check
    doit fmt:check       check only: JUnit in build/reports/fmt.xml (CI)
    doit stacv           each interface's XDC and report script (stacv), one
                         subtask per stacv/<interface>/interface.toml
    doit build           the bitstream (the synth target, Vivado), then ELFWS
                         on Vivado's synth and impl logs: JUnit in
                         build/reports/vivado_*.xml
    doit regen           ha scaffold and ha regs; fails when a file under gen/
                         changes (commit it) or any other file does (HA must
                         not touch yours): JUnit in build/reports/regen.xml
    doit check           ha check (the model), then every process rule's
                         findings through ELFWS: JUnit in build/reports/check.xml

Run `doit check fmt:check regen` before a merge request: CI runs the same.

A test runs its FuseSoC target into build/<test>/, checks the log with ELFWS
against the waiver file beside its block, and writes JUnit to
build/reports/<test>.xml. In CI, run `doit -a test`: -a reruns every task,
so an up-to-date result never hides a failure.
"""

import hashlib
import json
import os
import subprocess
import tomllib
from pathlib import Path
from xml.etree import ElementTree

CONFIG = $config
TOP_CORE = $top_core
MODEL = $model
BUILD = Path("build")
REPORTS = BUILD / "reports"
SDD = Path("doc") / "sdd"
SDD_OUT = BUILD / "sdd"
HA_PARSER = Path("gen") / "elfws_ha.py"
TESTS = $tests
SYNTH_BUILD = $build
CHECK_WAIVERS = $check_waivers
VIVADO_PARSER = "amd/vivado/base/runme"


def files(folders, patterns):
    """Every file under `folders` matching `patterns`, outside build/."""
    found = set()
    for folder in folders:
        for pattern in patterns:
            found.update(Path(folder).glob(pattern))
    return sorted(str(path) for path in found if "build" not in path.parts)


def model_files():
    return files(MODEL, ["**/*.json"]) + [CONFIG]


def sdd_files():
    """The SDD's hand-written files (ha scaffold-sdd), in doc/sdd/."""
    return files([SDD], ["**/*.*"])


def design_files():
    patterns = ["**/*.vhd", "**/*.sv", "**/*.v", "**/*.core", "**/*.rdl"]
    return files(["."], patterns)


def logged(command, log):
    """Run `command` with its output in `log`; on failure, show the end."""
    return f"{command} > {log} 2>&1 || (tail -40 {log}; exit 1)"


def task_regs():
    """Each block's register VHDL, from its .rdl (ha regs)."""
    return {
        "actions": [f"ha regs --config {CONFIG}"],
        "file_dep": model_files() + files(["."], ["**/*.rdl"]),
    }


def task_compile():
    """The design, compiled with Questa (the top's questa target)."""
    root = BUILD / "compile"
    command = f"fusesoc run --setup --build --build-root {root} --target questa"
    run = logged(f"{command} {TOP_CORE}", f"{root}.log")
    return {
        "actions": [f"mkdir -p {BUILD}", run],
        "task_dep": ["regs"],
        "file_dep": design_files(),
    }


def task_test():
    """Every test: its FuseSoC target, ELFWS on its log, JUnit."""
    for test in TESTS:
        yield test_task(test)


def test_task(test):
    root = BUILD / test["name"]
    report = REPORTS / f"{test['name']}.xml"
    command = f"fusesoc run --build-root {root} --target {test['target']}"
    check = (
        f"elfws report --parser {test['parser']} --junit {report} "
        f"{root / test['log']} {test['waivers']} {REPORTS / test['name']}.elfws.txt"
    )
    return {
        "name": test["name"],
        "doc": test["doc"],
        "actions": [
            f"mkdir -p {REPORTS}",
            logged(f"{command} {TOP_CORE}", f"{root}.log"),
            check,
        ],
        "task_dep": ["regs"],
        "file_dep": design_files() + [test["waivers"]],
        "targets": [str(report)],
    }


def rdl_files():
    """The hand-written .rdl files: every one outside gen/ (HA writes those)."""
    found = files(["."], ["**/*.rdl"])
    return [path for path in found if "gen" not in Path(path).parts]


def task_fmt():
    """Each hand-written .rdl in rdlfmt's style: fix, then check."""
    paths = rdl_files()
    report = REPORTS / "fmt.xml"
    yield {"name": None, "doc": "format each hand-written .rdl (rdlfmt), then check"}
    yield {
        "name": "fix",
        "doc": "rewrite each hand-written .rdl in rdlfmt's style",
        "actions": [f"rdlfmt {' '.join(paths)}"] if paths else [],
        "file_dep": paths,
    }
    yield {
        "name": "check",
        "doc": "check each hand-written .rdl (rdlfmt --check); JUnit for CI",
        "actions": [f"mkdir -p {REPORTS}", (check_format, [paths, str(report)])],
        "file_dep": paths,
        "targets": [str(report)],
    }


def check_format(paths, report):
    """rdlfmt --check on each file, one JUnit case each; fails if any fails."""
    cases = [format_case(path) for path in paths]
    write_junit(report, "rdlfmt", cases, "not formatted")
    for path, diff in cases:
        if diff is not None:
            print(f"{path}: not in rdlfmt's style (doit fmt fixes it)\\n{diff}")
    return all(diff is None for _, diff in cases)


def format_case(path):
    """(path, None) when formatted, else (path, rdlfmt's diff)."""
    result = subprocess.run(["rdlfmt", "--diff", path], capture_output=True, text=True)
    if result.returncode == 0:
        return path, None
    return path, (result.stdout + result.stderr).strip()


def write_junit(report, suite, cases, message):
    """JUnit: one case per (name, failure text); None is a pass."""
    failures = sum(text is not None for _, text in cases)
    root = ElementTree.Element("testsuites")
    attributes = {"name": suite, "tests": str(len(cases)), "failures": str(failures)}
    node = ElementTree.SubElement(root, "testsuite", attributes)
    for name, text in cases:
        add_case(node, suite, name, text, message)
    tree = ElementTree.ElementTree(root)
    tree.write(report, encoding="unicode", xml_declaration=True)


def add_case(node, suite, name, text, message):
    """One JUnit test case: a failure, with its text, when text is not None."""
    case = ElementTree.SubElement(node, "testcase", {"classname": suite, "name": name})
    if text is not None:
        failure = ElementTree.SubElement(case, "failure", {"message": message})
        failure.text = text


def task_sdd():
    """The SDD, from the model (ha gen sdd; needs ha scaffold-sdd once), then
    ELFWS on its log: ELFWS decides, so ha's own exit code is not used."""
    command = f"ha gen sdd --config {CONFIG}"
    log = SDD_OUT / "sdd.log"
    report = REPORTS / "sdd.xml"
    check = (
        f"elfws report --parser {HA_PARSER} --junit {report} "
        f"{log} {SDD / 'sdd_waivers.yaml'} {REPORTS / 'sdd'}.elfws.txt"
    )
    return {
        "actions": [
            f"mkdir -p {SDD_OUT} {REPORTS}",
            f"echo '$$ {command}' > {log}",
            f"{command} >> {log} 2>&1 || true",
            check,
        ],
        "file_dep": model_files() + sdd_files() + [str(HA_PARSER)],
        "targets": [str(report)],
    }


STACV_OUTPUTS = ("interface.xdc", "report.tcl")


def stacv_folders():
    """Each interface stacv times: a stacv/<interface>/ folder with an
    interface.toml (its part.toml beside it, and its traces.toml or the
    board's traces file it names)."""
    found = files(["."], ["**/stacv/*/interface.toml"])
    return [Path(path).parent for path in found]


def task_stacv():
    """Each interface's XDC and report script, from its TOML files (stacv)."""
    yield {"name": None, "doc": "each interface's XDC and report script (stacv)"}
    for folder in stacv_folders():
        yield stacv_task(folder)


def stacv_task(folder):
    generate = f"cd {folder} && stacv generate"
    return {
        "name": folder.name,
        "doc": f"{folder}/gen/: interface.xdc and report.tcl",
        "actions": [
            f"mkdir -p {folder / 'gen'}",
            f"{generate} xdc interface.toml --output gen/interface.xdc",
            f"{generate} report_tcl interface.toml --output gen/report.tcl",
        ],
        "file_dep": stacv_inputs(folder),
        "targets": [str(folder / "gen" / name) for name in STACV_OUTPUTS],
    }


def stacv_inputs(folder):
    """The interface's TOML files, and the traces file its interface.toml
    names when that is elsewhere (the board's, in the top's
    gen/board_traces/)."""
    inputs = {str(path) for path in folder.glob("*.toml")}
    traces = named_traces(folder)
    if traces is not None and traces.is_file():
        inputs.add(os.path.normpath(traces))
    return sorted(inputs)


def named_traces(folder):
    try:
        text = (folder / "interface.toml").read_text()
        name = tomllib.loads(text).get("traces")
    except (OSError, tomllib.TOMLDecodeError):
        return None
    return folder / name if isinstance(name, str) else None


def task_build():
    """The bitstream: the synth target (Vivado), then ELFWS on its logs."""
    if SYNTH_BUILD is None:
        return {"actions": ["echo 'no synth target: the FPGA has no device'; exit 1"]}
    root = BUILD / SYNTH_BUILD["target"]
    runs = root / SYNTH_BUILD["runs"]
    command = f"fusesoc run --build-root {root} --target {SYNTH_BUILD['target']}"
    return {
        "actions": [
            f"mkdir -p {REPORTS}",
            logged(f"{command} {TOP_CORE}", f"{root}.log"),
            (vivado_checks, [str(runs)]),
        ],
        "task_dep": ["regs", "stacv"],
        "file_dep": design_files() + files(["."], ["**/*.xdc"]) + vivado_waivers(),
        "targets": [str(runs / SYNTH_BUILD["bitstream"])],
    }


def vivado_checks(runs):
    """ELFWS on Vivado's synth and impl logs, both run; fails if either does."""
    results = [vivado_check(Path(runs), step) for step in ("synth", "impl")]
    return all(results)


def vivado_check(runs, step):
    """ELFWS on one of Vivado's logs (<step>_1/runme.log), with its waivers.
    A rule no warning matches fails it too: delete a rule once its warning
    has gone."""
    name = f"vivado_{step}"
    command = ["elfws", "report", "--parser", VIVADO_PARSER]
    log = runs / f"{step}_1" / "runme.log"
    command += ["--junit", f"{REPORTS / name}.xml", str(log)]
    command += [*step_waivers(step), f"{REPORTS / name}.elfws.txt"]
    return subprocess.run(command).returncode == 0


def vivado_waivers():
    return step_waivers("synth") + step_waivers("impl")


def step_waivers(step):
    """vivado_<step>.yaml and any vivado_<step>_*.yaml beside it (one per
    block, say, so a block's RTL merge request deletes its own file)."""
    folder = SYNTH_BUILD["waivers"]
    return files([folder], [f"vivado_{step}.yaml", f"vivado_{step}_*.yaml"])


def task_regen():
    """ha scaffold and ha regs: fails when gen/ changes or any other file does."""
    report = REPORTS / "regen.xml"
    return {
        "actions": [f"mkdir -p {REPORTS}", (regenerate, [str(report)])],
        "verbosity": 2,
    }


def regenerate(report):
    """Rerun the generators, then compare every file with what it was."""
    folders = regen_folders()
    before = fingerprints(folders)
    for command in (["ha", "scaffold"], ["ha", "regs"]):
        if subprocess.run(command + ["--config", CONFIG]).returncode != 0:
            failed = f"{' '.join(command)} failed (its output is above)"
            write_junit(report, "regen", [("regenerate", failed)], "failed")
            return False
    changed = changed_files(before, fingerprints(folders))
    generated = [path for path in changed if "gen" in Path(path).parts]
    others = [path for path in changed if path not in generated]
    cases = [
        ("gen_matches_inputs", listed(generated, "regenerated: commit these")),
        ("designer_files_untouched", listed(others, "HA changed files that are yours")),
    ]
    write_junit(report, "regen", cases, "changed")
    return not changed


def regen_folders():
    """The workspace, the design folder and the model and IP folders."""
    return sorted({Path("."), Path(CONFIG).parent, *(Path(path) for path in MODEL)})


def fingerprints(folders):
    """Each file's SHA-256, by its path from here (build/ and .git left out)."""
    found = {}
    for folder in folders:
        for path in folder.rglob("*"):
            if path.is_file() and not {"build", ".git"} & set(path.parts):
                key = os.path.relpath(path.resolve())
                found[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def changed_files(before, after):
    """Files that changed, appeared or went away."""
    names = set(before) | set(after)
    return sorted(name for name in names if before.get(name) != after.get(name))


def listed(paths, heading):
    """A failure's text, or None when there is nothing in it."""
    if not paths:
        return None
    text = "\\n".join([heading, *paths])
    print(text)
    return text


def task_check():
    """ha check (the model), then each process rule's findings through ELFWS."""
    log = BUILD / "check" / "ha_check.log"
    report = REPORTS / "check"
    return {
        "actions": [
            f"mkdir -p {log.parent} {REPORTS}",
            f"ha check --config {CONFIG}",
            (findings_log, [str(log)]),
            f"elfws report --parser {HA_PARSER} --junit {report}.xml "
            f"{log} {CHECK_WAIVERS} {report}.elfws.txt",
        ],
        "file_dep": model_files() + [CHECK_WAIVERS, str(HA_PARSER)],
        "targets": [f"{report}.xml"],
    }


def findings_log(log):
    """Every process rule's findings (ha check --activity --json) as ha's own
    warning lines, `warning: <rule>: <element>: <detail>`, for ELFWS."""
    command = ["ha", "check", "--activity", "--json", "--config", CONFIG]
    result = subprocess.run(command, capture_output=True, text=True)
    lines = [f"$$ {' '.join(command)}"]
    try:
        lines += finding_lines(json.loads(result.stdout))
    except json.JSONDecodeError:
        lines.append(f"error: ha check gave no results: {result.stderr.strip()}")
    Path(log).write_text("\\n".join(lines) + "\\n")


def finding_lines(activity):
    """One line per finding, in the activity and everything under it."""
    lines = []
    for rule in activity.get("rules", []):
        for finding in rule.get("findings") or []:
            said = f"{finding['element']}: {finding['detail']}"
            lines.append(f"warning: {rule['id']}: {said}")
    for inner in activity.get("activities", []):
        lines += finding_lines(inner)
    return lines
''')


DODO_TEXT = '''\
"""This workspace's doit tasks: `doit list` shows them.

The tasks HA derives from the model are in gen/doit_tasks.py, which every
`ha scaffold` rewrites. This file is yours: `ha scaffold` writes it once and
never again. Add a task of your own below (ask the owner first).
"""

import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "gen"))
(HERE / "build").mkdir(exist_ok=True)  # doit keeps its state there

from doit_tasks import *  # noqa: E402,F401,F403  (the generated tasks)

DOIT_CONFIG = {"dep_file": "build/.doit.db", "verbosity": 2}
'''


WAIVER = """\
# ELFWS waivers for this test's log. Yours: `ha scaffold` writes this file
# once and never again. A warning no rule matches fails the test. Add a rule
# with a justification, as narrow as the log allows (the message ID, the whole
# message, the instance, and the time where the log gives one); the waivers
# are reviewed in the merge request. `elfws check-rules <this file>` checks it.
suppress:
  rules: {}
"""

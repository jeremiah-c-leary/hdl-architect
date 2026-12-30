"""Generate SysML v2 text from the model's SysML-shaped JSON (`ha gen sysml`).

    ha gen sysml --path lib --path ip --path subsystems --path fpgas [--out gen/sysml]
    ha gen sysml FILE.json [...] --out DIR [--top FpgaOne]

The JSON is the source of truth; the SysML text is an output (for SysON,
for readers, and for anyone who wants SysML). Writes <out>/<package>.sysml
for every model file found (generated: never edit by hand, change the JSON).
A pretty-printer: one JSON object becomes one SysML
element, in the order given, with no reasoning. The one expansion:
`conjugateOf` is written out as explicit features (attributes and items) with
in and out swapped (convention: no ~ in the text).

One file more when the model has requirements (0.19):
<out>/<Top>RequirementsSatisfied.sysml, a `satisfy` for each requirement by
the FPGA's one part usage (core/satisfy.py). The FPGA satisfies every
requirement, so the model stores none of these. The top is --top, or
[model] top in ha.toml. No usage of it, or several: a warning, exit code 1.

Each input is validated against the schema first. Problems are reported as
errors and the exit code is 1; nothing is written for an invalid input.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
from pathlib import Path

import jsonschema

from hdl_architect.core.model import JSON_SCHEMA as SCHEMA  # noqa: E402
from hdl_architect.core.model import definition_entries, requirement_entries
from hdl_architect.core.names import Ambiguous, Clash, NameIndex
from hdl_architect.core.port_items import interface_items
from hdl_architect.core import config
from hdl_architect.core.model import ModelError
from hdl_architect.core.satisfy import quote, satisfy_package

SWAP = {"in": "out", "out": "in", "inout": "inout"}
NAME_RE = re.compile(r"^[A-Za-z]\w*$")
IND = "    "


def doc(text: str, indent: str) -> list[str]:
    """`doc /* text */`, wrapped at 79 columns with ` * ` continuation lines."""
    width = max(40, 79 - len(indent) - 7)
    parts = textwrap.wrap(text, width) or [""]
    if len(parts) == 1:
        return [f"{indent}doc /* {parts[0]} */"]
    return (
        [f"{indent}doc /* {parts[0]}"]
        + [f"{indent}     * {p}" for p in parts[1:-1]]
        + [f"{indent}     * {parts[-1]} */"]
    )


def value(v) -> str:
    if isinstance(v, list):
        return "(" + ", ".join(value(x) for x in v) + ")"
    if isinstance(v, dict):
        return v["expr"]
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return repr(v)


def attribute(a: dict, indent: str) -> list[str]:
    head = f"{a['direction']} " if "direction" in a else ""
    line = f"{indent}{head}attribute {a['name']} : {a['type']}" + mult(a)
    if "default" in a:
        line += f" default {value(a['default'])}"
    body = []
    if "doc" in a:
        body += doc(a["doc"], indent + IND)
    body += redefinitions(a.get("redefines", {}), indent + IND)
    if not body:
        return [line + ";"]
    return [line + " {"] + body + [f"{indent}}}"]


def mult(u: dict) -> str:
    return f"[{u['multiplicity']}]" if "multiplicity" in u else ""


def conjugate(attrs: list[dict]) -> list[dict]:
    return [
        dict(a, direction=SWAP[a["direction"]]) if "direction" in a else dict(a)
        for a in attrs
    ]


def item(i: dict, indent: str) -> list[str]:
    """`in item name : ItemDef;`, or `in item name;` with no item def yet."""
    typed = f" : {i['type']}" if i.get("type") else ""
    line = f"{indent}{i['direction']} item {i['name']}{typed}"
    return (
        [line + ";"]
        if "doc" not in i
        else [line + " {"] + doc(i["doc"], indent + IND) + [f"{indent}}}"]
    )


def attribute_def(d: dict, indent: str) -> list[str]:
    """`attribute def`, or `enum def` when it lists its values (0.15)."""
    if "enumeratedValues" not in d:
        return definition("attribute def", d, d.get("attributes", []), indent)
    head = definition("enum def", d, [], indent)
    values = [line for v in d["enumeratedValues"] for line in enum_value(v, indent)]
    if head[-1].endswith(";"):
        return [head[-1][:-1] + " {"] + values + [f"{indent}}}"]
    return head[:-1] + values + head[-1:]


def enum_value(v: dict, indent: str) -> list[str]:
    """`enum low;`, or with its doc in braces."""
    line = f"{indent}{IND}enum {v['name']}"
    if "doc" not in v:
        return [line + ";"]
    return [line + " {"] + doc(v["doc"], indent + IND * 2) + [f"{indent}{IND}}}"]


def definition(
    keyword: str, d: dict, attrs: list[dict], indent: str, items: list[dict] = ()
) -> list[str]:
    body = doc(d["doc"], indent + IND) if "doc" in d else []
    for a in attrs:
        body += attribute(a, indent + IND)
    body += redefinitions(d.get("redefines", {}), indent + IND)
    for i in items:
        body += item(i, indent + IND)
    head = f"{indent}{'abstract ' if d.get('isAbstract') else ''}{keyword} {d['name']}"
    if d.get("specializes"):
        head += " :> " + ", ".join(d["specializes"])
    if not body:
        return [head + ";"]
    return [head + " {"] + body + [f"{indent}}}"]


def comment(text: str, indent: str) -> list[str]:
    return [
        (
            l.replace("doc /*", "comment /*", 1)
            if i == 0
            else l.replace("     * ", "         * ", 1)
        )
        for i, l in enumerate(doc(text, indent))
    ]


def redefinitions(values: dict, indent: str) -> list[str]:
    """`attribute :>> name = value;` for each value; a nested object gives values
    for that feature's own features: `attribute :>> capacity { ... }`."""
    lines = []
    for name, v in values.items():
        if is_nested_values(v):
            lines.append(f"{indent}attribute :>> {name} {{")
            lines += redefinitions(v, indent + IND)
            lines.append(f"{indent}}}")
        else:
            lines.append(f"{indent}attribute :>> {name} = {value(v)};")
    return lines


def is_nested_values(v) -> bool:
    """A JSON object that is not an Expression: values for a feature's features."""
    return isinstance(v, dict) and "expr" not in v


def usage(keyword: str, u: dict, indent: str) -> list[str]:
    typ = (
        f" : {'~' if u.get('conjugated') else ''}{type_ref(u)}" if "type" in u else ""
    )  # untyped: `port p;`
    name = (
        f"<{u['shortName']}> '{u['name']}'" if "shortName" in u else u["name"]
    )  # SysML short name + name
    head = (
        f"{indent}{'abstract ' if u.get('isAbstract') else ''}{keyword} "
        f"{name}{typ}{mult(u)}"
    )
    if u.get("subsets"):
        head += " :> " + ", ".join(u["subsets"])
    body = doc(u["doc"], indent + IND) if "doc" in u else []
    body += [
        line for a in u.get("attributes", []) for line in attribute(a, indent + IND)
    ]
    body += [line for i in u.get("items", []) for line in item(i, indent + IND)]
    body += redefinitions(u.get("redefines", {}), indent + IND)
    body += [line for m in u.get("metadata", []) for line in metadata(m, indent + IND)]
    return [head + ";"] if not body else [head + " {"] + body + [f"{indent}}}"]


def constraint(c: dict, indent: str) -> list[str]:
    body = (doc(c["doc"], indent + IND) if "doc" in c else []) + [
        f"{indent}{IND}{c['expr']}"
    ]
    return (
        [f"{indent}{'assert ' if c.get('assert') else ''}constraint {c['name']} {{"]
        + body
        + [f"{indent}}}"]
    )


# Part defs of every input file, by name, for references to ports that have a
# readable SysML name: {def: {"ports": {identifier: readable name}, "parts": {part:
# type}}}.
# SysON does not resolve a short name inside a chained reference (it resolved
# `Control.processing` to an outer part named `processing`), so references are
# written with the readable name: `Control.'Processing CSR'`.
DEFS: dict[str, dict] = {}

# Every definition of every input file, by qualified name (core/names.py):
# names are scoped by package (0.13), so a reference is read as the model
# reader reads it. A definition in a package inside a file's package (0.12:
# HA 2's groups of actions) is seen by SysML only qualified, so a reference
# to one is written `DroneControlFPGASys::StatusAndControl::Software_arms_motors`.
INDEX = NameIndex()
QUALIFIED: dict[int, str] = {}  # id(definition) -> its qualified name

DEF_KINDS = (
    "attributeDefs",
    "itemDefs",
    "metadataDefs",
    "portDefs",
    "partDefs",
    "actionDefs",
)


def reset() -> None:
    """Forget every indexed definition (before a run)."""
    DEFS.clear()
    INDEX.by_qualified.clear()
    INDEX.by_name.clear()
    QUALIFIED.clear()


def qualified_of(d: dict) -> str:
    """A definition's qualified name: the indexed one, or found by name."""
    if id(d) in QUALIFIED:
        return QUALIFIED[id(d)]
    entry = find(d["name"])
    return entry.qualified if entry is not None else d["name"]


def index_defs(pkg: dict, file) -> None:
    """Index a file's definitions, and each part def's readable port names."""
    for entry in definition_entries(pkg, file):
        INDEX.add(entry)
        QUALIFIED[id(entry.definition)] = entry.qualified
    for entry in definition_entries(pkg, file):
        if entry.kind == "partDefs":
            DEFS[entry.qualified] = named_ports(entry.definition)


def named_ports(d: dict) -> dict:
    return {
        "ports": {
            p["shortName"]: p["name"] for p in d.get("ports", []) if "shortName" in p
        },
        "parts": {p["name"]: p.get("type", "") for p in d.get("parts", [])},
    }


def find(name: str, kinds=None, owner: str | None = None):
    """The definition a reference means; None if unknown or ambiguous (the
    model reader reports those)."""
    try:
        return INDEX.find(name, kinds=kinds, owner=owner)
    except Ambiguous:
        return None


def port_def_of(name: str) -> dict | None:
    entry = find(name, kinds=("portDefs",))
    return entry.definition if entry is not None else None


def port_defs() -> list[dict]:
    return [e.definition for e in INDEX.entries() if e.kind == "portDefs"]


def type_ref(u: dict, owner: str | None = None) -> str:
    """A usage's type. SysML resolves a name to the nearest declaration, so in
    `part Control : Control;` the type would be the part itself: qualify it
    with its package when the usage has the same name as its type."""
    t = u["type"]
    entry = find(t, kinds=("partDefs",))
    if "::" not in t and t == u["name"] and entry is not None:
        return entry.qualified
    return def_ref(t, owner)


def def_ref(name: str, owner: str | None = None) -> str:
    """A reference to a definition, as written, but qualified in full if the
    definition is in a package inside a file's package."""
    if "::" in name:
        return name
    entry = find(name, owner=owner)
    if entry is None or entry.owner is not None:
        return name
    if entry.qualified.count("::") > 1:  # in a nested package
        return "::".join(quoted(part) for part in entry.qualified.split("::"))
    return name


def quoted(name: str) -> str:
    """A name as SysML writes it: quoted when it is not an identifier."""
    return name if NAME_RE.match(name) else f"'{name}'"


def ref(d: dict, end: str) -> str:
    """A bind / connect end of part def `d`, using a port's readable name if any."""
    me = DEFS.get(qualified_of(d), {"ports": {}, "parts": {}})
    head, _, tail = end.partition(".")
    if not tail:  # a port of `d` itself
        return f"'{me['ports'][head]}'" if head in me["ports"] else end
    port, _, rest = tail.partition(".")
    part_type = find(me["parts"].get(head, ""), kinds=("partDefs",))
    named = DEFS.get(part_type.qualified if part_type else "", {}).get("ports", {})
    if port in named and not rest:
        return f"{head}.'{named[port]}'"
    return end


def metadata(m: dict, indent: str) -> list[str]:
    """`@Type;` or `@Type { field = value; ... }` (one value per line if long)."""
    vals = [f"{k} = {value(v)};" for k, v in m.get("values", {}).items()]
    one = f"{indent}@{m['type']}" + (f" {{ {' '.join(vals)} }}" if vals else ";")
    if len(one) <= 79:
        return [one]
    return (
        [f"{indent}@{m['type']} {{"]
        + [f"{indent}{IND}{v}" for v in vals]
        + [f"{indent}}}"]
    )


def part_def(d: dict, indent: str) -> list[str]:
    i2 = indent + IND
    owner = qualified_of(d)
    head = f"{indent}{'abstract ' if d.get('isAbstract') else ''}part def {d['name']}"
    if d.get("specializes"):
        head += " :> " + ", ".join(d["specializes"])
    body = doc(d["doc"], i2) if "doc" in d else []
    for c in d.get("comments", []):
        body += comment(c, i2)
    for m in d.get("metadata", []):
        body += metadata(m, i2)
    groups = [
        [line for a in d.get("attributes", []) for line in attribute(a, i2)]
        + redefinitions(d.get("redefines", {}), i2),
        [line for c in d.get("constraints", []) for line in constraint(c, i2)],
        [line for p in d.get("parts", []) for line in usage("part", p, i2)],
        owned_action_defs(d, i2, owner),
        [
            f"{i2}bind {ref(d, b['ends'][0])} = {ref(d, b['ends'][1])};"
            for b in d.get("bindings", [])
        ],
        [line for c in d.get("connections", []) for line in connection(d, c, i2)],
        [line for p in d.get("performs", []) for line in perform(p, i2, owner)]
        + [f"{i2}allocate {a['from']} to {a['to']};" for a in d.get("allocations", [])],
        [
            f"{i2}flow from {ref(d, f['from'])} to {ref(d, f['to'])};"
            for f in d.get("flows", [])
        ],
        [line for p in d.get("ports", []) for line in usage("port", p, i2)],
    ]
    for g in groups:
        if g:
            body += ([""] if body else []) + g
    return [head + ";"] if not body else [head + " {"] + body + [f"{indent}}}"]


def connection(d: dict, c: dict, indent: str) -> list[str]:
    """`connect a to b;`, or with its attributes (a window) in a body."""
    head = f"{indent}connect {ref(d, c['ends'][0])} to {ref(d, c['ends'][1])}"
    body = [
        line for a in c.get("attributes", []) for line in attribute(a, indent + IND)
    ]
    if not body:
        return [head + ";"]
    return [head + " {"] + body + [f"{indent}}}"]


def owned_action_defs(d: dict, indent: str, owner: str | None) -> list[str]:
    """The action defs a part def owns (0.13), one after another."""
    lines: list[str] = []
    for ad in d.get("actionDefs", []):
        lines += ([""] if lines else []) + action_def(ad, indent, owner)
    return lines


def perform(p: dict, indent: str, owner: str | None = None) -> list[str]:
    """`perform action name : Type;`, with its doc if it has one."""
    head = f"{indent}perform action {p['name']} : {def_ref(p['type'], owner)}"
    if "doc" not in p:
        return [head + ";"]
    return [head + " {"] + doc(p["doc"], indent + IND) + [f"{indent}}}"]


def action_def(d: dict, indent: str, owner: str | None = None) -> list[str]:
    i2, i3 = indent + IND, indent + IND + IND
    body = doc(d["doc"], i2) if "doc" in d else []
    for c in d.get("comments", []):
        body += comment(c, i2)
    for m in d.get("metadata", []):
        body += metadata(m, i2)
    body += [line for p in d.get("parameters", []) for line in item(p, i2)]
    body += [line for i in d.get("items", []) for line in action_item(i, i2)]
    for a in d.get("actions", []):
        head = f"{i2}action {a['name']}" + (
            f" : {def_ref(a['type'], owner)}" if "type" in a else ""
        )
        inner = (doc(a["doc"], i3) if "doc" in a else []) + [
            line for p in a.get("parameters", []) for line in item(p, i3)
        ]
        body += [""] + (
            [head + ";"] if not inner else [head + " {"] + inner + [f"{i2}}}"]
        )
    tail = [f"{i2}bind {b['ends'][0]} = {b['ends'][1]};" for b in d.get("bindings", [])]
    tail += [
        f"{i2}{'succession ' if f.get('succession') else ''}flow from {f['from']} to "
        f"{f['to']};"
        for f in d.get("flows", [])
    ]
    if tail:
        body += [""] + tail
    if d.get("steps") and is_scenario_order(d):
        body += [""] + scenario_order(d["steps"], i2)
    elif d.get("steps"):
        body += [""] + body_steps(d["steps"], i2, ForkNames())
    return (
        [f"{indent}action def {d['name']};"]
        if not body
        else [f"{indent}action def {d['name']} {{"] + body + [f"{indent}}}"]
    )


def action_item(i: dict, indent: str) -> list[str]:
    """`item tuneMode : SpiWrite { attribute :>> address = 15; }` (0.16)."""
    inner = (doc(i["doc"], indent + IND) if "doc" in i else []) + redefinitions(
        i.get("values", {}), indent + IND
    )
    head = f"{indent}item {i['name']} : {i['type']}"
    if not inner:
        return [head + ";"]
    return [head + " {"] + inner + [f"{indent}}}"]


class ForkNames:
    """Names the text needs and the file does not have (0.16): a fork's and
    join's nodes, its branches, and (0.22) internal steps, made from what
    the step does."""

    def __init__(self) -> None:
        self.used: set[str] = set()
        self.forks = 0

    def fork_and_join(self) -> tuple[str, str]:
        self.forks += 1
        return f"fork{self.forks}", f"join{self.forks}"

    def branch(self, step: dict) -> str:
        base = branch_base(step)
        name, count = base, 1
        while name in self.used:
            count += 1
            name = f"{base}{count}"
        self.used.add(name)
        return name


def branch_base(step: dict) -> str:
    """`send stopWrite` → sendStopWrite; `accept : Assert via start_tune` →
    acceptAssert; an internal step from its text ("store the sample" →
    storeTheSample)."""
    if is_internal(step):
        return internal_name(step["doc"])
    if "send" in step:
        return "send" + upper_first(step["send"])
    return "accept" + upper_first(step["accept"].split("::")[-1])


INTERNAL_NAME_WORDS = 6


def is_internal(step: dict) -> bool:
    """An internal step (0.22): an action with no port, only its text."""
    return set(step) == {"doc"}


def internal_name(text: str) -> str:
    """The first words of the text, lower camel case ("store the sample in
    the sample buffer" → storeTheSampleInTheSample); "internal" if none."""
    words = re.findall(r"[A-Za-z0-9]+", text)[:INTERNAL_NAME_WORDS]
    if not words:
        return "internal"
    name = words[0].lower() + "".join(upper_first(w) for w in words[1:])
    return name if name[0].isalpha() else "do" + upper_first(name)


def upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def is_scenario_order(d: dict) -> bool:
    """A composed action def's order (0.17): its own actions, by name, and
    what the sheet takes in by its own ports."""
    return bool(d.get("actions")) and all(
        "action" in step or "accept" in step for step in d["steps"]
    )


def scenario_order(steps: list[dict], indent: str) -> list[str]:
    """`first start then a; first a then b; first a then c;` (a tree: the
    scenario's branches), then `first b then done;` for each action nothing
    follows; then `accept : Assert via DacFpga::start_tune;` for each
    continue. A `then` that only names an action does not chain from the one
    before (SysON check, 2026-12-12), so each succession says both ends."""
    ordered = [step for step in steps if "action" in step]
    followed = {step.get("after") for step in ordered}
    lines = [
        f"{indent}first {step.get('after', 'start')} then {step['action']};"
        for step in ordered
    ]
    lines += [
        f"{indent}first {step['action']} then done;"
        for step in ordered
        if step["action"] not in followed
    ]
    return lines + [
        f"{indent}accept : {step['accept']} via {step['via']};"
        for step in steps
        if "accept" in step
    ]


def body_steps(steps: list[dict], indent: str, names: ForkNames) -> list[str]:
    """`first start; then ...; then done;`: the steps one after another."""
    lines = [f"{indent}first start;"]
    for step in steps:
        lines += step_lines(step, indent, names)
    return lines + [f"{indent}then done;"]


def step_lines(step: dict, indent: str, names: ForkNames) -> list[str]:
    if "loop" in step:
        inner = body_steps(step["loop"], indent + IND, names)
        return [f"{indent}then loop {{"] + inner + [f"{indent}}}"]
    if "fork" in step:
        return fork_lines(step["fork"], indent, names)
    if is_internal(step):
        return internal_lines(f"{indent}then ", step, (indent, names.branch(step)))
    return [f"{indent}then {single_step(step)};"]


def internal_lines(lead: str, step: dict, named: tuple) -> list[str]:
    """`then action storeTheSample { doc /* store the sample */ }` (0.22):
    an action with no port; its text is all it says."""
    indent, name = named
    return (
        [f"{lead}action {name} {{"] + doc(step["doc"], indent + IND) + [f"{indent}}}"]
    )


def single_step(step: dict) -> str:
    """`send tuneMode via dac_spi` or `accept : Assert via prepare_tune`."""
    if "send" in step:
        return f"send {step['send']} via {step['via']}"
    return f"accept : {step['accept']} via {step['via']}"


def fork_lines(branches: list[dict], indent: str, names: ForkNames) -> list[str]:
    """`then fork f; then a; then b;`, the branches, then `join j;` after both."""
    fork, join = names.fork_and_join()
    named = [(names.branch(step), step) for step in branches]
    lines = [f"{indent}then fork {fork};"]
    lines += [f"{indent}{IND}then {name};" for name, _ in named]
    for name, step in named:
        lines += branch_lines(name, step, indent)
    lines += [f"{indent}first {name} then {join};" for name, _ in named]
    return lines + [f"{indent}join {join};"]


def branch_lines(name: str, step: dict, indent: str) -> list[str]:
    """A fork's branch: `action sendStop send stop via spi;`, or an internal
    step with its text."""
    if is_internal(step):
        return internal_lines(indent, step, (indent, name))
    return [f"{indent}action {name} {single_step(step)};"]


def package(pkg: dict) -> tuple[list[str], list[str]]:
    errors = []
    lines = [
        "// generated by `ha gen sysml` from SysML-shaped JSON - DO NOT EDIT: change "
        "the JSON",
        f"package {pkg['name']} {{",
    ]
    if "doc" in pkg:
        lines += doc(pkg["doc"], IND)
    for c in pkg.get("comments", []):
        lines += comment(c, IND)
    for imp in pkg.get("imports", []):
        lines.append(f"{IND}{imp.get('visibility', 'private')} import {imp['name']};")
    for ad in pkg.get("attributeDefs", []):
        lines += [""] + attribute_def(ad, IND)
    for it in pkg.get("itemDefs", []):
        lines += [""] + definition("item def", it, it.get("attributes", []), IND)
    for md in pkg.get("metadataDefs", []):
        lines += [""] + definition("metadata def", md, md.get("attributes", []), IND)
    by_name = {p["name"]: p for p in pkg.get("portDefs", [])}
    for pd in pkg.get("portDefs", []):
        if "conjugateOf" in pd:
            base = by_name.get(pd["conjugateOf"])
            if base is None:
                errors.append(
                    f"port def {pd['name']}: conjugateOf {pd['conjugateOf']} is not "
                    "in this package"
                )
                continue
            if "conjugateOf" in base:
                errors.append(
                    f"port def {pd['name']}: conjugateOf {base['name']}, which is "
                    "itself a conjugate"
                )
                continue
            attrs = conjugate(base.get("attributes", []))
            pd, items = mirror_with_generals(pd, base)
        else:
            attrs, items = pd.get("attributes", []), pd.get("items", [])
        lines += [""] + definition("port def", pd, attrs, IND, items)
    for pd in pkg.get("partDefs", []):
        lines += [""] + part_def(pd, IND)
    for ad in pkg.get("actionDefs", []):
        lines += [""] + action_def(ad, IND)
    lines += requirements(pkg, IND)
    for inner in pkg.get("packages", []):
        inner_lines, inner_errors = nested_package(inner, IND)
        lines += [""] + inner_lines
        errors += inner_errors
    lines.append("}")
    # two definitions with one qualified name: reported when indexing (Clash)
    return lines, errors


def mirror_with_generals(pd: dict, base: dict) -> tuple[dict, list[dict]]:
    """A mirror role written out: it specializes the mirrors of what its base
    specializes, where those have one (`ReceiverUartRX :> UartRX` for
    `ReceiverUartTX :> UartTX`), and so inherits their signals, settings and
    items; it declares the base's other items (its own, and a family's such
    as MemoryMappedManager's) with in and out swapped."""
    generals = [short(g) for g in base.get("specializes", [])]
    mirrored = {g: mirror_of(g) for g in generals}
    mirrors = [m for m in mirrored.values() if m]
    inherited = {
        item["name"]
        for general, mirror in mirrored.items()
        if mirror
        for item in interface_items(port_def_of, general)
    }
    items = [
        item
        for item in conjugate(interface_items(port_def_of, base["name"]))
        if item["name"] not in inherited
    ]
    if mirrors:
        pd = {**pd, "specializes": mirrors}
    return pd, items


def short(name: str | None) -> str:
    """`Pkg::Name` -> `Name`."""
    return (name or "").split("::")[-1]


def mirror_of(name: str) -> str | None:
    """The port def that is `name`'s other role (conjugateOf it), if any."""
    for other in port_defs():
        if short(other.get("conjugateOf")) == name:
            return other["name"]
    return None


def package_name(pkg: dict) -> str:
    """A nested package's name: quoted when it is readable text, not an
    identifier (`package 'Status and control'`)."""
    if NAME_RE.match(pkg["name"]):
        return pkg["name"]
    return f"'{pkg['name']}'"


def nested_package(pkg: dict, indent: str) -> tuple[list[str], list[str]]:
    """`package StatusAndControl { ... }` inside the file's package."""
    errors = []
    inner = indent + IND
    lines = [f"{indent}package {package_name(pkg)} {{"]
    if "doc" in pkg:
        lines += doc(pkg["doc"], inner)
    for c in pkg.get("comments", []):
        lines += comment(c, inner)
    lines += nested_definitions(pkg, inner)
    for sub in pkg.get("packages", []):
        sub_lines, sub_errors = nested_package(sub, inner)
        lines += [""] + sub_lines
        errors += sub_errors
    return lines + [f"{indent}}}"], errors


def nested_definitions(pkg: dict, indent: str) -> list[str]:
    lines = []
    for ad in pkg.get("attributeDefs", []):
        lines += [""] + attribute_def(ad, indent)
    for it in pkg.get("itemDefs", []):
        lines += [""] + definition("item def", it, it.get("attributes", []), indent)
    for pd in pkg.get("partDefs", []):
        lines += [""] + part_def(pd, indent)
    for ad in pkg.get("actionDefs", []):
        lines += [""] + action_def(ad, indent)
    lines += requirements(pkg, indent)
    return lines[1:] if lines and lines[0] == "" else lines


def requirements(pkg: dict, indent: str) -> list[str]:
    """A package's requirements (0.19), each after a blank line."""
    lines = []
    for each in pkg.get("requirements", []):
        lines += [""] + requirement(each, indent)
    return lines


def requirement(r: dict, indent: str) -> list[str]:
    """`requirement <'FC-10'> FC_10 { doc /* text */ }`: the short name is the
    requirements tool's ID, kept exactly."""
    head = f"{indent}requirement <{quote(r['shortName'])}> {r['name']}"
    if "doc" not in r:
        return [head + ";"]
    return [head + " {"] + doc(r["doc"], indent + IND) + [indent + "}"]


def top_of(given: str | None) -> str | None:
    """The top part def: --top, or [model] top in ha.toml when there is one."""
    if given:
        return given
    try:
        settings, _ = config.load()
    except ModelError:
        return None
    return settings.get("model", {}).get("top")


def part_def_entries() -> list:
    return [entry for entry in INDEX.entries() if entry.kind == "partDefs"]


def write_satisfy(top: str | None, names: list[str], out: Path) -> bool:
    """Write the `satisfy` package (core/satisfy.py); False on a problem."""
    satisfied = satisfy_package(top, names, part_def_entries())
    for problem in satisfied.problems:
        print(f"warning: {problem}")
    if satisfied.lines:
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{satisfied.name}.sysml"
        target.write_text("\n".join(satisfied.lines) + "\n", encoding="utf-8")
        print(f"wrote {target}")
    return not satisfied.problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="ha gen sysml", description=__doc__.splitlines()[0]
    )
    ap.add_argument("inputs", nargs="*", help="model JSON files")
    ap.add_argument(
        "--path",
        action="append",
        default=[],
        metavar="DIR",
        help="search path directory: every model JSON file under it (repeatable)",
    )
    ap.add_argument(
        "--out", default="gen/sysml", help="output directory (default: gen/sysml)"
    )
    ap.add_argument(
        "--top",
        help="the FPGA part def, which satisfies every requirement "
        "(default: [model] top in ha.toml)",
    )
    args = ap.parse_args(argv)
    validator = jsonschema.Draft202012Validator(
        json.loads(SCHEMA.read_text(encoding="utf-8"))
    )
    out = Path(args.out)
    files = [Path(f) for f in args.inputs]
    for d in args.path:
        files += sorted(Path(d).rglob("*.json"))
    if not files:
        ap.error("no model files: give JSON files or --path")
    failed = False
    requirement_list: list[str] = []
    reset()
    for f in files:  # first pass: every definition, for references
        model = json.loads(Path(f).read_text(encoding="utf-8"))
        if isinstance(model, dict) and isinstance(model.get("package"), dict):
            try:
                index_defs(model["package"], f)
            except Clash as error:
                print(f"error: {error}")
                failed = True
    for f in files:
        model = json.loads(Path(f).read_text(encoding="utf-8"))
        if not isinstance(model, dict) or "schemaVersion" not in model:
            continue  # not a model file
        errors = [
            f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(
                validator.iter_errors(model),
                key=lambda e: list(map(str, e.absolute_path)),
            )
        ]
        if not errors:
            lines, errors = package(model["package"])
            requirement_list += [
                entry.qualified for entry in requirement_entries(model["package"], f)
            ]
        if errors:
            failed = True
            for e in errors:
                print(f"error: {f}: {e}")
            continue
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{model['package']['name']}.sysml"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {target}")
    if not write_satisfy(top_of(args.top), requirement_list, out):
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

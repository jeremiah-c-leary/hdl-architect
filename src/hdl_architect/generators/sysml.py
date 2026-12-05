"""Generate SysML v2 text from the model's SysML-shaped JSON (`ha gen sysml`).

    ha gen sysml --path lib --path ip --path subsystems --path fpgas [--out gen/sysml]
    ha gen sysml FILE.json [...] --out DIR

The JSON is the source of truth; the SysML text is an output (for SysON,
for readers, and for anyone who wants SysML). Writes <out>/<package>.sysml
for every model file found (generated: never edit by hand, change the JSON).
A pretty-printer: one JSON object becomes one SysML
element, in the order given, with no reasoning. The one expansion:
`conjugateOf` is written out as explicit features (attributes and items) with
in and out swapped (convention: no ~ in the text).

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
from hdl_architect.core.port_items import interface_items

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

# Definitions in a package inside a file's package (0.12: HA 2's groups of
# actions), by name: their qualified names. The model's names are unique, but
# SysML sees a nested package's members only qualified, so a reference to one
# is written `DroneControlFPGASys::StatusAndControl::Software_arms_motors`.
NESTED: dict[str, str] = {}

# Every port def of every input file, by name: a conjugate role's items
# include those its base inherits.
PORT_DEFS: dict[str, dict] = {}

DEF_KINDS = (
    "attributeDefs",
    "itemDefs",
    "metadataDefs",
    "portDefs",
    "partDefs",
    "actionDefs",
)


def index_defs(pkg: dict, prefix: str = "") -> None:
    qname = prefix + package_name(pkg)
    if prefix:
        for kind in DEF_KINDS:
            for d in pkg.get(kind, []):
                NESTED[d["name"]] = f"{qname}::{d['name']}"
    for d in pkg.get("portDefs", []):
        PORT_DEFS[d["name"]] = d
    for d in pkg.get("partDefs", []):
        DEFS[d["name"]] = {
            "package": qname,
            "ports": {
                p["shortName"]: p["name"]
                for p in d.get("ports", [])
                if "shortName" in p
            },
            "parts": {
                p["name"]: p.get("type", "").split("::")[-1] for p in d.get("parts", [])
            },
        }
    for sub in pkg.get("packages", []):
        index_defs(sub, qname + "::")


def type_ref(u: dict) -> str:
    """A usage's type. SysML resolves a name to the nearest declaration, so in
    `part Control : Control;` the type would be the part itself: qualify it
    with its package when the usage has the same name as its type."""
    t = u["type"]
    if "::" not in t and t == u["name"] and t in DEFS:
        return f"{DEFS[t]['package']}::{t}"
    return def_ref(t)


def def_ref(name: str) -> str:
    """A reference to a definition: qualified if it is in a nested package."""
    if "::" in name:
        return name
    return NESTED.get(name, name)


def ref(d: dict, end: str) -> str:
    """A bind / connect end of part def `d`, using a port's readable name if any."""
    me = DEFS.get(d["name"], {"ports": {}, "parts": {}})
    head, _, tail = end.partition(".")
    if not tail:  # a port of `d` itself
        return f"'{me['ports'][head]}'" if head in me["ports"] else end
    port, _, rest = tail.partition(".")
    named = DEFS.get(me["parts"].get(head, ""), {}).get("ports", {})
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
        [
            f"{i2}bind {ref(d, b['ends'][0])} = {ref(d, b['ends'][1])};"
            for b in d.get("bindings", [])
        ],
        [line for c in d.get("connections", []) for line in connection(d, c, i2)],
        [line for p in d.get("performs", []) for line in perform(p, i2)]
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


def perform(p: dict, indent: str) -> list[str]:
    """`perform action name : Type;`, with its doc if it has one."""
    head = f"{indent}perform action {p['name']} : {def_ref(p['type'])}"
    if "doc" not in p:
        return [head + ";"]
    return [head + " {"] + doc(p["doc"], indent + IND) + [f"{indent}}}"]


def action_def(d: dict, indent: str) -> list[str]:
    i2, i3 = indent + IND, indent + IND + IND
    body = doc(d["doc"], i2) if "doc" in d else []
    for c in d.get("comments", []):
        body += comment(c, i2)
    body += [line for p in d.get("parameters", []) for line in item(p, i2)]
    for a in d.get("actions", []):
        head = f"{i2}action {a['name']}" + (
            f" : {def_ref(a['type'])}" if "type" in a else ""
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
    return (
        [f"{indent}action def {d['name']};"]
        if not body
        else [f"{indent}action def {d['name']} {{"] + body + [f"{indent}}}"]
    )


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
        lines += [""] + definition("attribute def", ad, ad.get("attributes", []), IND)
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
    for inner in pkg.get("packages", []):
        inner_lines, inner_errors = nested_package(inner, IND)
        lines += [""] + inner_lines
        errors += inner_errors
    lines.append("}")
    names = [d["name"] for d in definitions_of(pkg)]
    errors += [
        f"{n}: declared twice" for n in sorted({n for n in names if names.count(n) > 1})
    ]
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
        for item in interface_items(PORT_DEFS.get, general)
    }
    items = [
        item
        for item in conjugate(interface_items(PORT_DEFS.get, base["name"]))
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
    for other in PORT_DEFS.values():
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
        lines += [""] + definition(
            "attribute def", ad, ad.get("attributes", []), indent
        )
    for it in pkg.get("itemDefs", []):
        lines += [""] + definition("item def", it, it.get("attributes", []), indent)
    for pd in pkg.get("partDefs", []):
        lines += [""] + part_def(pd, indent)
    for ad in pkg.get("actionDefs", []):
        lines += [""] + action_def(ad, indent)
    return lines[1:] if lines and lines[0] == "" else lines


def definitions_of(pkg: dict) -> list[dict]:
    """Every definition of a package and of the packages inside it."""
    found = [d for kind in DEF_KINDS for d in pkg.get(kind, [])]
    for inner in pkg.get("packages", []):
        found += definitions_of(inner)
    return found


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
    DEFS.clear()
    NESTED.clear()
    PORT_DEFS.clear()
    for f in files:  # first pass: named ports, for references
        model = json.loads(Path(f).read_text(encoding="utf-8"))
        if isinstance(model, dict) and isinstance(model.get("package"), dict):
            index_defs(model["package"])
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
        if errors:
            failed = True
            for e in errors:
                print(f"error: {f}: {e}")
            continue
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{model['package']['name']}.sysml"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {target}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

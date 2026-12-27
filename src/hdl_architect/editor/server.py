"""HA 2 server (`ha serve`): the editor, reading and writing the model's JSON.

    ha serve --path examples/wifi_router            # then open http://127.0.0.1:8765
    ha serve --path /tmp/copy --port 8766 --preview # a preview: HA 2 says so on top

The model files are the source of truth (core/schema/sysml-json.schema.json);
this server is an editor for them, like SysON is for its model. It:
  - loads every model JSON file under the --path directories, with its layout
    sidecar (<file>.layout.json: columns and positions, never model data);
  - on save, validates a file against the schema and writes it in one canonical
    form (keys in schema order, 2-space indent), so an unchanged model saves
    byte-identical and diffs show only real changes;
  - checks the whole model with the core model loader (schema, names, imports);
  - runs model operations (core.ops, POST /api/op) on the files and writes them.
  - reports the resource roll-up of an FPGA, and its fit on every device of
    its family (core.resources, GET /api/resources, GET /api/devices).
  - gives a part def's estimates in every device family (core.estimate_table,
    GET /api/estimates?def=...&top=...).
  - shows every memory map of the FPGA (core.addresses, GET /api/addresses).
  - shows the process's steps and badges (core.process, GET /api/process).
  - says what a part def performs, step by step (core.actions, GET
    /api/actions?def=...).
  - starts a new design in an empty folder (core.new_design, GET and POST
    /api/new-design): HA 2's Start box.
It listens on 127.0.0.1 only and writes only the files it loaded (and their
sidecars), except that a new design writes its first files into a folder
that has no model yet.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from hdl_architect.core import model as core_model
from hdl_architect.core import new_design
from hdl_architect.core import ops as core_ops
from hdl_architect.core.def_report import definitions_report, level_by_folders
from hdl_architect.core.files import block_folder, dump_model, layout_file
from hdl_architect.core.files import write_model_file

ROOT = Path.cwd()  # file ids are shown relative to where the server was started
STATIC = Path(__file__).resolve().parent / "static"

SCHEMA = json.loads(core_model.JSON_SCHEMA.read_text(encoding="utf-8"))
LOCK = threading.Lock()
REPORTS = ("/api/resources", "/api/devices", "/api/addresses", "/api/process")


# ---------------------------------------------------------------- canonical form
# (core.files: shared with the `ha` commands)


def keep_floats(new, old):
    """JavaScript writes 100000000.0 as 100000000: a number that was a float on
    disk stays a float (a Real must not turn into an Integer)."""
    if isinstance(new, dict) and isinstance(old, dict):
        return {k: keep_floats(v, old.get(k)) for k, v in new.items()}
    if isinstance(new, list) and isinstance(old, list):
        by_name = {o.get("name"): o for o in old if isinstance(o, dict) and "name" in o}
        return [
            keep_floats(
                n,
                (
                    by_name.get(n.get("name"))
                    if isinstance(n, dict) and "name" in n
                    else (old[i] if i < len(old) else None)
                ),
            )
            for i, n in enumerate(new)
        ]
    if isinstance(new, int) and not isinstance(new, bool) and isinstance(old, float):
        return float(new)  # it was a Real: it stays one, changed or not
    return new


def dump_layout(layout: dict) -> str:
    return json.dumps(layout, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- editor form
# In the file, a port with a readable name follows SysML: {"name": "Processing CSR",
# "shortName": "processing"} (the short name is the identifier). The editor works
# on identifiers, so it gets {"name": "processing", "label": "Processing CSR"};
# saving turns it back. Only these two functions know about the difference.
def _port_usages(doc: dict):
    def walk(pkg):
        for d in pkg.get("partDefs", []):
            yield from d.get("ports", [])
        for sub in pkg.get("packages", []):
            yield from walk(sub)

    if isinstance(doc, dict) and isinstance(doc.get("package"), dict):
        yield from walk(doc["package"])


def to_editor(doc: dict) -> dict:
    for u in _port_usages(doc):
        if "shortName" in u:
            u["label"], u["name"] = u["name"], u.pop("shortName")
    return doc


def to_file(doc: dict) -> dict:
    for u in _port_usages(doc):
        label = u.pop("label", None) if isinstance(u, dict) else None
        if isinstance(label, str) and label.strip() and label.strip() != u.get("name"):
            u["shortName"], u["name"] = u["name"], label.strip()
    return doc


# ---------------------------------------------------------------- the model on disk
class Store:
    def __init__(self, paths: list[Path], ip_paths: list[Path] = ()):
        import jsonschema

        self.ip_paths = list(ip_paths)  # [ip] paths in ha.toml: HA 2's IP mode
        self.paths = paths + [
            folder
            for folder in self.ip_paths
            if not any(folder.resolve().is_relative_to(d.resolve()) for d in paths)
        ]
        self.validator = jsonschema.Draft202012Validator(SCHEMA)
        self.files: dict[str, Path] = {}  # id (path relative to ROOT) -> file

    def scan(self) -> list[dict]:
        out = []
        self.files = {}
        for d in self.paths:
            for f in sorted(d.rglob("*.json")):
                if f.name.endswith(".layout.json"):
                    continue
                try:
                    doc = json.loads(f.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    continue
                if not isinstance(doc, dict) or "schemaVersion" not in doc:
                    continue
                fid = (
                    str(f.resolve().relative_to(ROOT))
                    if f.resolve().is_relative_to(ROOT)
                    else str(f.resolve())
                )
                self.files[fid] = f
                lf = layout_file(f)
                layout = (
                    json.loads(lf.read_text(encoding="utf-8")) if lf.is_file() else None
                )
                out.append(
                    {
                        "file": fid,
                        "model": to_editor(doc),
                        "layout": layout,
                        "version": version(f),
                        "layoutVersion": version(lf),
                    }
                )
        return out

    def errors(self, doc) -> list[str]:
        return [
            f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(
                self.validator.iter_errors(doc),
                key=lambda e: list(map(str, e.absolute_path)),
            )
        ]

    def save_model(self, fid: str, doc: dict, base) -> tuple[list[str], str | None]:
        f = self.files.get(fid)
        if f is None:
            return [f"{fid}: not a model file this server loaded"], None
        if stale(f, base):
            return [STALE], None
        doc = to_file(doc)
        errs = self.errors(doc)
        if errs:
            return errs, None
        try:
            doc = keep_floats(doc, json.loads(f.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
        text = dump_model(doc)
        if f.read_text(encoding="utf-8") != text:
            tmp = f.with_suffix(".json.tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(f)
        return [], version(f)

    def save_layout(self, fid: str, layout: dict, base) -> tuple[list[str], str | None]:
        f = self.files.get(fid)
        if f is None:
            return [f"{fid}: not a model file this server loaded"], None
        lf = layout_file(f)
        if stale(lf, base):
            return [STALE], None
        text = dump_layout(layout)
        if not lf.is_file() or lf.read_text(encoding="utf-8") != text:
            lf.parent.mkdir(parents=True, exist_ok=True)  # <block>/ha/
            tmp = lf.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(lf)
        return [], version(lf)

    def apply_op(self, body: dict) -> tuple[int, dict]:
        """Run a model operation (core.ops) on the files on disk and write the
        files it changed. `bases`: {file id: version} as the browser last saw
        them; a changed file must still be at that version (else nothing is
        written: the browser reloads). Returns (HTTP status, response)."""
        name = body.get("op")
        args = {k: v for k, v in body.items() if k not in ("op", "bases")}
        docs = {
            fid: json.loads(f.read_text(encoding="utf-8"))
            for fid, f in self.files.items()
        }
        try:
            result = core_ops.run(core_ops.Model(docs), name, args)
        except core_ops.OpError as e:
            code = 404 if e.code == "unknown_op" else 422
            return code, {"error": {"code": e.code, "message": e.message}}
        changed = result.changed
        created = [fid for fid in changed if fid not in self.files]
        refusal = self.register_new_files(created)
        if refusal:
            return 422, {"error": {"code": "bad_file", "message": refusal}}
        bases = body.get("bases") or {}
        edited = [fid for fid in changed if fid not in created]
        if any(stale(self.files[fid], bases.get(fid)) for fid in edited):
            return 409, {"error": {"code": "stale", "message": STALE}, "stale": True}
        for fid in changed:
            errs = self.errors(docs[fid])
            if errs:
                return 422, {"error": {"code": "invalid", "message": "; ".join(errs)}}
        out = []
        for fid in created:
            self.files[fid].parent.mkdir(parents=True, exist_ok=True)
        for fid in changed:
            write_model_file(self.files[fid], docs[fid])
            out.append(
                {
                    "file": fid,
                    "model": to_editor(copy.deepcopy(docs[fid])),
                    "version": version(self.files[fid]),
                }
            )
        return 200, {"changed": out, "notes": result.notes, "data": result.data}

    def register_new_files(self, created: list[str]) -> str | None:
        """An operation may create a model file (add_interface: the design's
        interfaces package). Accept it if it is new and inside a --path
        folder; returns why not, or None."""
        for fid in created:
            path = Path(fid) if Path(fid).is_absolute() else ROOT / fid
            if path.exists() or not self.inside_paths(path):
                return f"{fid}: not a new file inside the model's folders"
            self.files[fid] = path
        return None

    def inside_paths(self, path: Path) -> bool:
        resolved = path.resolve()
        return any(resolved.is_relative_to(d.resolve()) for d in self.paths)

    def ip_folders(self) -> list[str]:
        """The [ip] paths, as file ids: a model file under one is an IP's."""
        return [file_id_of(folder) for folder in self.ip_paths]

    def definitions(self) -> dict:
        """The Package window's tree: every package and definition, where it
        is, who uses it, where it may move (core/def_report.py)."""
        self.scan()
        docs = {
            fid: json.loads(f.read_text(encoding="utf-8"))
            for fid, f in self.files.items()
        }
        level_of = level_by_folders(self.ip_folders())
        return definitions_report(core_ops.Model(docs), level_of)

    def ip_list(self) -> dict:
        """IP mode: the IP folders ([ip] paths) and every model file in them,
        with its group (the folders between the IP path and the IP's own)."""
        self.scan()
        roots = [{"folder": file_id_of(d)} for d in self.ip_paths]
        ips = []
        for fid, path in self.files.items():
            root = next((d for d in self.ip_paths if is_under(path, d)), None)
            if root is not None:
                ips.append(ip_entry(fid, path, root))
        return {"roots": roots, "ips": sorted(ips, key=lambda ip: ip["folder"])}

    def new_design_offer(self) -> dict:
        """What the Start box shows: the folder, the devices, and whether the
        folder can take a new design (it has no model files yet)."""
        folder = self.paths[0]
        return {
            "folder": shown_path(folder),
            "possible": not self.scan(),
            "devices": new_design.devices(),
            "library": [source.name for source in new_design.library_files()],
        }

    def create_design(self, body: dict) -> tuple[int, dict]:
        """Write a new design into the first --path folder (core.new_design)."""
        if self.scan():
            return 422, {"error": {"code": "not_new", "message": NOT_NEW}}
        try:
            written = new_design.create_design(
                self.paths[0], body.get("top", ""), body.get("device") or None
            )
        except new_design.NewDesignError as error:
            return 422, {"error": {"code": error.code, "message": error.message}}
        return 200, {"written": written}

    def resources(self, top: str) -> dict:
        """The resource roll-up of `top` (core.resources), or {"error": ...}."""
        from hdl_architect.core import resources

        try:
            report = resources.resource_report(self.paths, top)
        except resources.NoTargetDevice as e:
            return {"error": str(e), "noDevice": True}
        except core_model.ModelError as e:
            return {"error": str(e)}
        return resources.report_as_dict(report)

    def estimates(self, def_name: str, top: str) -> dict:
        """Part def `def_name`'s estimates in every family (core.estimate_table),
        or {"error": ...}."""
        from hdl_architect.core import estimate_table

        try:
            return estimate_table.estimate_table(self.paths, def_name, top)
        except core_model.ModelError as e:
            return {"error": str(e)}

    def actions(self, def_name: str) -> dict:
        """What part def `def_name` performs, step by step (core.actions), or
        {"error": ...}."""
        from hdl_architect.core import actions

        try:
            report = actions.action_report(self.paths, def_name)
        except core_model.ModelError as e:
            return {"error": str(e)}
        return actions.report_as_dict(report)

    def addresses(self, top: str) -> dict:
        """Every memory map of `top` (core.addresses), or {"error": ...}."""
        from hdl_architect.core import addresses

        try:
            report = addresses.address_report(self.paths, top)
        except core_model.ModelError as e:
            return {"error": str(e)}
        return addresses.report_as_dict(report)

    def process(self, top: str) -> dict:
        """The process's steps and badges for `top` (core.process, the PROCESS
        pane; the same as `ha check --activity --json`), or {"error": ...}."""
        from hdl_architect.core.process.design import Design
        from hdl_architect.core.process.results import Results
        from hdl_architect.core.process.steps import PROCESS
        from hdl_architect.core.process.text import step_json

        try:
            model = core_model._JsonModel(self.paths)
            return step_json(Results(Design(model, top)).of_step(PROCESS))
        except core_model.ModelError as e:
            return {"error": str(e)}

    def devices(self, top: str) -> dict:
        """`top` on every device of its family, or of every family with no
        target yet (core.resources), or {"error"}."""
        from hdl_architect.core import resources

        try:
            comparisons = resources.family_comparisons(self.paths, top)
        except core_model.ModelError as e:
            return {"error": str(e)}
        return resources.comparisons_as_dict(comparisons)

    def check(self) -> list[str]:
        try:
            core_model.check_model(self.paths)
        except core_model.ModelError as e:
            return [
                line.strip()
                for line in str(e).splitlines()
                if line.strip() and not line.strip().endswith(":")
            ] or [str(e)]
        return []


STALE = (
    "changed on disk since HA 2 loaded it (another program or tab wrote it); not "
    "saved. Reload HA 2 to pick up the change."
)


def version(f: Path) -> str:
    """What the browser last saw of a file: a hash of its bytes ("" if none)."""
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else ""


def stale(f: Path, base) -> bool:
    """A save is stale unless it names the version it edits, and that version
    is still the one on disk."""
    return not isinstance(base, str) or base != version(f)


NOT_NEW = (
    "this folder already has a model: HA 2 starts a new design only in an empty one"
)


def shown_path(folder: Path) -> str:
    """A folder as the user knows it: relative to where the server started."""
    resolved = folder.resolve()
    if resolved.is_relative_to(ROOT):
        return str(resolved.relative_to(ROOT)) or "."
    return str(resolved)


def file_id_of(path: Path) -> str:
    """As files are named to the browser: relative to where the server started."""
    resolved = path.resolve()
    if resolved.is_relative_to(ROOT):
        return str(resolved.relative_to(ROOT))
    return str(resolved)


def is_under(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


def ip_entry(fid: str, path: Path, root: Path) -> dict:
    """{file, folder, group}: group is the path between the IP folder (the
    one holding its sysml/ folder) and the [ip] path, e.g. "xbar"; "" if
    none."""
    ip_folder = block_folder(path.resolve())
    group = ip_folder.parent.relative_to(root.resolve())
    return {
        "file": fid,
        "folder": file_id_of(ip_folder),
        "group": "" if str(group) == "." else str(group),
    }


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    store: Store
    preview: str | None = None  # the preview label HA 2 shows on top, if any

    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/model":
            with LOCK:
                return self._json(
                    {
                        "packages": self.store.scan(),
                        "ipFolders": self.store.ip_folders(),
                        "preview": self.preview,
                    }
                )
        if path == "/api/new-design":
            with LOCK:
                return self._json(self.store.new_design_offer())
        if path == "/api/definitions":
            with LOCK:
                return self._json(self.store.definitions())
        if path == "/api/ip":
            with LOCK:
                return self._json(self.store.ip_list())
        if path == "/api/check":
            with LOCK:
                return self._json({"errors": self.store.check()})
        if path == "/api/actions":
            def_name = parse_qs(urlsplit(self.path).query).get("def", [""])[0]
            with LOCK:
                return self._json(self.store.actions(def_name))
        if path == "/api/estimates":
            query = parse_qs(urlsplit(self.path).query)
            def_name = query.get("def", [""])[0]
            top = query.get("top", [""])[0]
            with LOCK:
                return self._json(self.store.estimates(def_name, top))
        if path in REPORTS:
            top = parse_qs(urlsplit(self.path).query).get("top", [""])[0]
            report = {
                "/api/resources": self.store.resources,
                "/api/devices": self.store.devices,
                "/api/addresses": self.store.addresses,
                "/api/process": self.store.process,
            }[path]
            with LOCK:
                return self._json(report(top))
        name = (
            "index.html"
            if path in ("/", "/index.html")
            else path.removeprefix("/static/")
        )
        f = (STATIC / name).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = {
            ".html": "text/html",
            ".js": "text/javascript",
            ".css": "text/css",
            ".json": "application/json",  # sheet_style.json: a JSON module
        }.get(f.suffix, "text/plain")
        self._send(200, f.read_bytes(), ctype + "; charset=utf-8")

    def do_PUT(self):
        n = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except json.JSONDecodeError:
            return self._json({"errors": ["the request is not JSON"]}, 400)
        with LOCK:
            if self.path == "/api/file":
                errs, ver = self.store.save_model(
                    body.get("file", ""), body.get("model"), body.get("base")
                )
            elif self.path == "/api/layout":
                errs, ver = self.store.save_layout(
                    body.get("file", ""), body.get("layout") or {}, body.get("base")
                )
            else:
                return self._json({"errors": ["unknown endpoint"]}, 404)
        code = 200 if not errs else 409 if errs == [STALE] else 422
        self._json({"errors": errs, "version": ver, "stale": errs == [STALE]}, code)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except json.JSONDecodeError:
            return self._json(
                {
                    "error": {
                        "code": "bad_request",
                        "message": "the request is not JSON",
                    }
                },
                400,
            )
        handlers = {
            "/api/op": self.store.apply_op,
            "/api/new-design": self.store.create_design,
        }
        if self.path not in handlers:
            return self._json(
                {"error": {"code": "unknown", "message": "unknown endpoint"}}, 404
            )
        with LOCK:
            code, res = handlers[self.path](body)
        self._json(res, code)


def ip_paths_from_settings(model_folder: Path) -> list[Path]:
    """[ip] paths from the design's ha.toml (in its first --path folder or
    above), for IP mode; [] without one."""
    from hdl_architect.core import config

    settings_file = config.find(model_folder)
    if settings_file is None:
        return []
    settings, _ = config.load(settings_file)
    return [Path(p) for p in settings.get("ip", {}).get("paths", [])]


def startup_line(port: int, file_count: int) -> str:
    address = f"HA 2: http://127.0.0.1:{port}"
    if file_count == 0:
        return f"{address}  (no model yet: the page offers to start a new design)"
    return f"{address}  ({file_count} model files)"


def preview_label(text: str | None, first_path: Path) -> str | None:
    """The preview's label (the user, 2026-12-07, retrospective 5: a preview
    looked exactly like the user's own HA 2, and work went into the copy)."""
    if text is None:
        return None
    return text or f"PREVIEW: a copy of the model, not your files ({first_path})"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ha serve", description=__doc__.splitlines()[0])
    ap.add_argument(
        "--path",
        action="append",
        required=True,
        metavar="DIR",
        help="model search path directory (repeatable)",
    )
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--preview",
        nargs="?",
        const="",
        metavar="TEXT",
        help="a preview, on a copy of the model: HA 2 shows TEXT on a bar on top "
        "and in the tab's title (default: says it is a copy, and where)",
    )
    ap.add_argument(
        "--normalize",
        action="store_true",
        help="rewrite every model file in canonical form, then exit (prints what "
        "changed)",
    )
    args = ap.parse_args(argv)
    paths = [Path(p).resolve() for p in args.path]
    for p in paths:
        if not p.is_dir():
            print(f"error: {p} is not a directory")
            return 1
    try:
        ip_paths = ip_paths_from_settings(paths[0])
    except core_model.ModelError as error:
        print(f"error: {error}")
        return 1
    store = Store(paths, ip_paths)
    if args.normalize:
        changed = 0
        for pkg in store.scan():
            f = store.files[pkg["file"]]
            text = dump_model(to_file(pkg["model"]))
            if f.read_text(encoding="utf-8") != text:
                f.write_text(text, encoding="utf-8")
                print(f"normalized {pkg['file']}")
                changed += 1
        print(f"{len(store.files)} model files, {changed} changed")
        return 0
    Handler.store = store
    Handler.preview = preview_label(args.preview, paths[0])
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(startup_line(args.port, len(store.scan())))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

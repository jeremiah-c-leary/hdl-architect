// HA 2: Changes, undo/redo, saving, the server check.
import {
  MODEL_SAVED_EVENT,
  OP_REFUSED_EVENT,
  editor,
  undoListeners,
} from "./state.js";
import { setStatus, showHint } from "./statusbar.js";
import {
  addSysmlPackage,
  allSysmlPackages,
  indexSysmlDefinitions,
  packageInFile,
  partDef,
  repairImports,
} from "./model.js";
import { layOutSheet } from "./layout.js";
import { render } from "./render.js";
import { renderProblems } from "./problems.js";

// ------------------------------------------------------------------ change, undo, save
export function snapshot() {
  return JSON.stringify(
    allSysmlPackages().map((p) => [p.model, p.layout || null]),
  );
}
export function restore(snap) {
  JSON.parse(snap).forEach(([m, l], i) => {
    allSysmlPackages()[i].model = m;
    allSysmlPackages()[i].layout = l;
  });
}
export function mutate(fn) {
  const snap = snapshot();
  let ok;
  try {
    ok = fn();
  } catch (err) {
    restore(snap);
    indexSysmlDefinitions();
    alert(err.message);
    return;
  }
  if (ok === false) {
    restore(snap);
    indexSysmlDefinitions();
    render();
    return;
  }
  editor.undo.push(snap);
  if (editor.undo.length > 200) editor.undo.shift();
  editor.redo = [];
  changed();
}
export function changed() {
  indexSysmlDefinitions();
  repairImports();
  if (editor.sheet && partDef(editor.sheet)) layOutSheet(editor.sheet);
  render();
  scheduleSave();
}
export function onUndoRedo(listener) {
  undoListeners.push(listener);
}
function tellUndoRedo() {
  for (const listener of undoListeners) listener();
}
export function undo() {
  if (!editor.undo.length) return;
  editor.redo.push(snapshot());
  restore(editor.undo.pop());
  tellUndoRedo();
  changed();
}
export function redo() {
  if (!editor.redo.length) return;
  editor.undo.push(snapshot());
  restore(editor.redo.pop());
  tellUndoRedo();
  changed();
}

export let saveTimer = null,
  checkTimer = null;
export function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveAll, 350);
  setStatus("unsaved");
}
export async function put(url, body) {
  const r = await fetch(url, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return await r.json();
}
/** Run a model operation on the server (core.ops via POST /api/op). */
export async function runOp(op, args) {
  const bases = Object.fromEntries(
    allSysmlPackages().map((p) => [p.file, p.version]),
  );
  const r = await fetch("/api/op", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ op, ...args, bases }),
  });
  const res = await r.json();
  if (res.stale) editor.stale = true;
  return res;
}
/**
 * Record every file's model and layout, as text, as what is on disk now.
 * saveAll compares against this to send only what has changed since.
 */
export function markAllSysmlPackagesSaved() {
  for (const pkg of allSysmlPackages())
    editor.saved[pkg.file] = {
      modelText: JSON.stringify(pkg.model),
      layoutText: JSON.stringify(pkg.layout || null),
    };
}
/** Tell whoever listens (the Resources panel) that model files changed on disk. */
function announceModelSaved() {
  window.dispatchEvent(new Event(MODEL_SAVED_EVENT));
}
/** Take the files an operation changed: they are now saved as they are. */
export function takeChanged(changed) {
  for (const c of changed) {
    if (!packageInFile(c.file)) addCreatedPackage(c);
    const p = packageInFile(c.file);
    p.model = c.model;
    p.version = c.version;
    editor.saved[p.file] = Object.assign(editor.saved[p.file] || {}, {
      modelText: JSON.stringify(c.model),
    });
  }
  indexSysmlDefinitions();
  announceModelSaved();
}
/** A file the operation created: the page has had no package for it. */
function addCreatedPackage(created) {
  addSysmlPackage({
    file: created.file,
    model: created.model,
    layout: null,
    version: created.version,
    layoutVersion: "",
  });
}
/**
 * Undo restores packages by position, so a file an operation created is
 * added to the snapshot taken before it, emptied: undo leaves the file with
 * no definitions in it.
 */
function withCreatedPackages(snap, countBefore) {
  const entries = JSON.parse(snap);
  for (const p of allSysmlPackages().slice(countBefore))
    entries.push([emptiedModel(p.model), null]);
  return JSON.stringify(entries);
}
function emptiedModel(fileModel) {
  const pkg = { ...fileModel.package };
  for (const key of Object.keys(pkg)) if (key.endsWith("Defs")) pkg[key] = [];
  return { ...fileModel, package: pkg };
}
/**
 * Run a model operation as one undoable edit: save pending edits, run it on
 * the server (core.ops), take the files it changed, then `after(res)` for
 * drawing changes (port sides...). Returns the response, or null when it was
 * refused (the reason is shown: a pop-up for interfaces that do not fit, the
 * hint line otherwise).
 */
export async function applyOp(op, args, after) {
  const snap = snapshot();
  if (!(await flushSave())) {
    showHint("Not done: save the open changes first.");
    return null;
  }
  const countBefore = allSysmlPackages().length;
  // The server writes the files: until it answers, the page is not saved
  // (the status said "saved" meanwhile, and a test reading the file then
  // found it unchanged: the datasheet test's flake in CI, #184, #185).
  setStatus("saving…");
  const res = await runOp(op, args);
  if (res.error) {
    setStatus(editor.stale ? "changed on disk: reload" : "saved"); // refused
    if (res.error.code === "interfaces") alert(res.error.message);
    render();
    showHint(res.error.code === "interfaces" ? "" : res.error.message);
    announceRefusal(res.error.message);
    return null;
  }
  takeChanged(res.changed);
  if (after) after(res);
  editor.undo.push(withCreatedPackages(snap, countBefore));
  if (editor.undo.length > 200) editor.undo.shift();
  editor.redo = [];
  changed();
  if (res.notes && res.notes.length) showHint(res.notes.join(" "));
  return res;
}
function announceRefusal(message) {
  window.dispatchEvent(new CustomEvent(OP_REFUSED_EVENT, { detail: message }));
}
/** Save now if an edit is waiting, so the files on disk are the page's. */
export async function flushSave() {
  clearTimeout(saveTimer);
  await saveAll();
  return !editor.stale && !(editor.saveProblems || []).length;
}
export async function saveAll() {
  setStatus("saving…");
  const problems = [];
  let modelWritten = false;
  for (const pkg of allSysmlPackages()) {
    // what is in the page now, and what was last saved, as text
    const modelText = JSON.stringify(pkg.model),
      layoutText = JSON.stringify(pkg.layout || null);
    const saved = editor.saved[pkg.file] || {};
    if (modelText !== saved.modelText) {
      const res = await put("/api/file", {
        file: pkg.file,
        model: pkg.model,
        base: pkg.version,
      });
      const errs = res.errors || [];
      if (errs.length) problems.push(...errs.map((e) => `${pkg.file}: ${e}`));
      else {
        saved.modelText = modelText;
        modelWritten = true;
        pkg.version = res.version;
      }
      if (res.stale) editor.stale = true;
    }
    if (pkg.layout && layoutText !== saved.layoutText) {
      const res = await put("/api/layout", {
        file: pkg.file,
        layout: pkg.layout,
        base: pkg.layoutVersion,
      });
      const errs = res.errors || [];
      if (errs.length)
        problems.push(...errs.map((e) => `${pkg.file} (layout): ${e}`));
      else {
        saved.layoutText = layoutText;
        pkg.layoutVersion = res.version;
      }
      if (res.stale) editor.stale = true;
    }
    editor.saved[pkg.file] = saved;
  }
  editor.saveProblems = problems;
  if (modelWritten) announceModelSaved();
  setStatus(
    editor.stale
      ? "changed on disk: reload"
      : problems.length
        ? "not saved"
        : "saved",
    !!problems.length,
  );
  renderProblems();
  clearTimeout(checkTimer);
  checkTimer = setTimeout(checkModel, 400);
}
/** Ask the server to check the whole model (schema, names, imports, as
 * `ha check`) and list its problems under the sheet. */
export async function checkModel() {
  const r = await fetch("/api/check");
  editor.serverProblems = (await r.json()).errors || [];
  renderProblems();
}

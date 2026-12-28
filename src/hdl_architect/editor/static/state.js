// HA 2: Constants, and `editor`: the editor's state (the open sheet, the
// selection, undo/redo, what was saved). The model itself is model.js's.

import sheetStyle from "./sheet_style.json" with { type: "json" };

export const NAME_RE = /^[A-Za-z](_?[A-Za-z0-9])*$/;
// HA 1's colours (typeDefaultBgColor), by what a part def specializes, and
// the sizes of the drawing in pixels: one file, read by the documentation
// drawings too (hdl_architect.drawing), so both draw a sheet the same way.
export const KIND_COLORS = sheetStyle.kindColors;
/** Sent on window when model files on disk change (an operation, or a save). */
export const MODEL_SAVED_EVENT = "ha2:model-saved";
/** Sent on window when another sheet is opened (views that follow the open
 * sheet's FPGA, such as the device view and the resource banner, refresh). */
export const SHEET_OPENED_EVENT = "ha2:sheet-opened";
/** Sent on window when the server refuses an operation; `detail`: why. A
 * window drawn over the main one (Package) shows it, as the main window's
 * hint line is hidden behind it (the user, 2026-12-17: a refused Rename…
 * looked as if it had done nothing). */
export const OP_REFUSED_EVENT = "ha2:op-refused";
/**
 * Who forgets what is not in the history on undo and redo (the walk's
 * start; store.js tells them). Kept here, not in store.js: a module that
 * store.js imports registers while store.js itself is still loading.
 */
export const undoListeners = [];
export const CONTAINER_KINDS = new Set([
  "SystemPart",
  "HwAssembly",
  "FpgaPart",
  "Fpga",
  "Subsystem",
  "ComponentSubsystem",
  "Container",
]);
/** Sizes of the drawing, in pixels. */
export const GEOMETRY = sheetStyle.geometry;

export const editor = {
  sheet: null,
  back: [],
  sel: null, // {kind:'part', name}
  armed: null, // an end: {kind:'edge', port} | {kind:'part', part, port}
  undo: [],
  redo: [],
  saved: {}, // file -> {modelText, layoutText}: last saved, to tell what changed
  serverProblems: [],
  saveProblems: [],
  drag: null,
  picked: [], // ports picked with Shift+click: [{P, port}]
  band: null, // a Shift+drag along a sheet edge: {side, y0}
  armedNet: null, // the net whose sinks are being assigned: clicking ports puts them on it
  armedCat: null, // its kind: "clock", "reset" or "sysref"
  armedColor: null, // its colour on the open sheet (render.js)
  mode: null, // the open mode (modes.js): "scenarios", "clocks", "memory", "ip" or null
  ipDef: null, // IP mode: the IP whose window is open (its edits save in its folder)
};

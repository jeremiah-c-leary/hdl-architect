// HA 2: Constants, and `editor`: the editor's state (the open sheet, the
// selection, undo/redo, what was saved). The model itself is model.js's.

export const NAME_RE = /^[A-Za-z](_?[A-Za-z0-9])*$/;
export const KIND_COLORS = {
  // HA 1's colours (typeDefaultBgColor), by what a part def specializes
  SystemPart: "#0B980B",
  FpgaPart: "#c96a61",
  Fpga: "#c96a61",
  HwPart: "#7c5cc4",
  Subsystem: "#6b7280",
  ComponentSubsystem: "#5f7a6a",
  Container: "#6b7280",
  Rtl: "#2f8f57",
  VendorIp: "#c9822f",
  UserIp: "#a0662a",
  HardMacro: "#2f5aa8",
  RegisterFile: "#b8960c",
  FpgaComponent: "#8a8f98",
};
/** Sent on window when model files on disk change (an operation, or a save). */
export const MODEL_SAVED_EVENT = "ha2:model-saved";
/**
 * Who forgets what is not in the history on undo and redo (the walk's
 * start; store.js tells them). Kept here, not in store.js: a module that
 * store.js imports registers while store.js itself is still loading.
 */
export const undoListeners = [];
export const CONTAINER_KINDS = new Set([
  "SystemPart",
  "FpgaPart",
  "Fpga",
  "Subsystem",
  "ComponentSubsystem",
  "Container",
]);
/** Sizes of the drawing, in pixels. */
export const GEOMETRY = {
  COMP_W: 170,
  EDGE_W: 120,
  MIN_GUTTER: 60,
  TOP: 64,
  LEFT: 16,
  PMT: 50,
  PMB: 14,
  PGAP: 22,
  MINH: 70,
  CGAP: 24,
  PORT_W: 8,
  PORT_H: 12,
};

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

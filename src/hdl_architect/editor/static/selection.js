// HA 2: several parts selected at once (the user, 2026-12-28; board-level
// mockup round 3, R3): Shift+click adds a part to the selection, or takes
// it out; a plain click selects one. The part menu of a selected part then
// acts on all of them (Move into ▸, Move out to).
//
// The selection stays editor.sel = {kind: "part", name}: `name` is the
// part clicked last (what F, Delete and Ctrl+click act on), and `names`
// every selected part.
import * as state from "./state.js";

/** Every selected part's name (none when no part is selected). */
export function selectedParts() {
  const selected = state.editor.sel;
  if (!selected || selected.kind !== "part") return [];
  return selected.names || [selected.name];
}

export function isSelected(name) {
  return selectedParts().includes(name);
}

/** Shift+click: `name` joins the selection, or leaves it. */
export function toggle(name) {
  const names = selectedParts();
  const rest = names.filter((each) => each !== name);
  const next = rest.length === names.length ? [...names, name] : rest;
  state.editor.sel = next.length ? selection(next) : null;
}

function selection(names) {
  return { kind: "part", name: names[names.length - 1], names };
}

/** The parts a menu opened on `part` acts on: the selection, when the part
 * is in it; else the part alone. */
export function partsFor(part) {
  return isSelected(part) ? selectedParts() : [part];
}

export function clear() {
  state.editor.sel = null;
}

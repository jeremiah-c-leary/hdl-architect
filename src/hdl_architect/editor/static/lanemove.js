// HA 2: moving lifelines in the sequence (the user, 2026-12-13: "I would
// like to move the Timer to the left of DAC_CTRL. Subsystems would have to
// be honored"; the order is kept per scenario). Drag a part's heading, or a
// frame's title, sideways; or focus it and press Alt+← / Alt+→. A part moves
// only among the parts of the frame it is in (or the sheet's); a frame moves
// with everything inside it. The order is drawing, not model: it is kept in
// the sheet's layout file, sheets[sheet].sequences[scenario][frame] = [names].
import * as frames from "./scenarioframes.js";
import * as layout from "./layout.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";

/** How far the pointer goes before a press becomes a drag (px). */
const DRAG_START = 5;

/**
 * The heading moved by keyboard: it gets the focus back each time the
 * sequence is drawn again (saving draws it again too), until the focus
 * goes somewhere else.
 */
let keepFocusOn = null;

document.addEventListener("focusin", (event) => {
  const unit = event.target.dataset && event.target.dataset.unit;
  if (unit !== keepFocusOn) keepFocusOn = null;
});

/** After a drawing: the focus back on the heading moved by keyboard. */
export function restoreFocus() {
  if (!keepFocusOn) return;
  const moved = document.querySelector(`#seqSvg [data-unit="${keepFocusOn}"]`);
  if (moved && document.activeElement !== moved) moved.focus();
}

/** The order the user put the lifelines in, for the scenario: {frame: [names]}. */
export function placedOrder(actionName) {
  const sequences = sequencesOf(state.editor.sheet);
  return sequences[actionName] || {};
}

/** Read only: no layout is made for a sheet that has none. */
function sequencesOf(sheet) {
  const saved = model.packageOf(sheet).layout;
  const sheetLayout = saved && saved.sheets && saved.sheets[sheet];
  return (sheetLayout && sheetLayout.sequences) || {};
}

/**
 * Make a heading movable. `unit` is the part (or frame) path it moves;
 * `view` = {actionName, lanes, centerOf(unit) → x, redraw()}.
 */
export function makeMovable(element, unit, view) {
  element.dataset.unit = unit;
  listenForArrows(element, unit, view);
  listenForDrag(element, unit, view);
}

function listenForArrows(element, unit, view) {
  element.addEventListener("keydown", (event) => {
    if (!event.altKey) return;
    const step = arrowStep(event.key);
    if (!step) return;
    event.preventDefault();
    event.stopPropagation();
    moveBy(unit, step, view);
  });
}

function arrowStep(key) {
  if (key === "ArrowLeft") return -1;
  if (key === "ArrowRight") return 1;
  return 0;
}

/** One place left or right among its siblings; the heading keeps the focus. */
function moveBy(unit, step, view) {
  const siblings = siblingUnits(view.lanes, frames.ownerOf(unit));
  const index = siblings.indexOf(unit) + step;
  if (index < 0 || index >= siblings.length) return;
  keepFocusOn = unit;
  placeAt(unit, index, view);
  restoreFocus();
}

// ------------------------------------------------------------------ dragging

function listenForDrag(element, unit, view) {
  element.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    const drag = { element, unit, view, startX: event.clientX, moved: 0 };
    followPointer(drag);
  });
}

/** Until the button goes up: the heading follows the pointer sideways. */
function followPointer(drag) {
  const move = (event) => dragTo(drag, event.clientX - drag.startX);
  const release = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", release);
    dropAt(drag);
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", release);
}

function dragTo(drag, shift) {
  drag.moved = shift;
  if (!isDragging(drag)) return;
  for (const element of drawnParts(drag.unit)) {
    element.classList.add("seq-moving");
    element.setAttribute("transform", `translate(${shift} 0)`);
  }
}

/** What moves with it: its heading; for a frame, its box and every heading inside. */
function drawnParts(unit) {
  const drawn = document.querySelectorAll(
    "#seqSvg [data-lane], #seqSvg [data-frame]",
  );
  return [...drawn].filter((element) => isWithin(pathOf(element), unit));
}

function pathOf(element) {
  return element.dataset.lane || element.dataset.frame;
}

function isWithin(path, unit) {
  return path === unit || path.startsWith(`${unit}.`);
}

function isDragging(drag) {
  return Math.abs(drag.moved) >= DRAG_START;
}

/** Let go: where it lands among its siblings. A press without a drag is a click. */
function dropAt(drag) {
  if (!isDragging(drag)) return;
  swallowNextClick();
  const { unit, view } = drag;
  const others = siblingUnits(view.lanes, frames.ownerOf(unit)).filter(
    (sibling) => sibling !== unit,
  );
  const landed = view.centerOf(unit) + drag.moved;
  const index = others.filter((other) => view.centerOf(other) < landed).length;
  placeAt(unit, index, view);
}

/** The click that ends a drag does not open or fold a frame. */
function swallowNextClick() {
  const swallow = (event) => {
    event.stopPropagation();
    event.preventDefault();
  };
  window.addEventListener("click", swallow, { capture: true, once: true });
  setTimeout(() => window.removeEventListener("click", swallow, true));
}

// ------------------------------------------------------------------ the order

/**
 * The parts and frames side by side in a frame (or the sheet, ""), in the
 * order they are drawn: each lane's path cut at the frame's depth.
 */
export function siblingUnits(lanes, owner) {
  const units = [];
  for (const lane of lanes) {
    const unit = unitIn(lane.id, owner);
    if (unit && !units.includes(unit)) units.push(unit);
  }
  return units;
}

/** "A.B.DAC_SPI" in "A" → "A.B"; in "" → "A"; outside the frame → null. */
function unitIn(path, owner) {
  const names = path.split(".");
  if (!owner) return names[0];
  const depth = owner.split(".").length;
  const inside = path.startsWith(`${owner}.`) && names.length > depth;
  if (!inside) return null;
  return names.slice(0, depth + 1).join(".");
}

/** Put `unit` at `index` among its siblings, and keep that order (one undo step). */
function placeAt(unit, index, view) {
  const owner = frames.ownerOf(unit);
  const siblings = siblingUnits(view.lanes, owner);
  if (siblings.indexOf(unit) === index) return; // where it was: no undo step
  const order = siblings.filter((sibling) => sibling !== unit);
  order.splice(index, 0, unit);
  const names = order.map((path) => path.split(".").at(-1));
  store.mutate(() => keepOrder(view.actionName, owner, names));
  view.redraw();
}

function keepOrder(actionName, owner, names) {
  const sheet = layout.sheetLayout(state.editor.sheet);
  sheet.sequences = sheet.sequences || {};
  const scenario = (sheet.sequences[actionName] =
    sheet.sequences[actionName] || {});
  scenario[owner] = names;
}

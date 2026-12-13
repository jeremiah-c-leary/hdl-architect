// HA 2: the sequence view of a performed action (HA 1's Feature Mapping
// Visualization): a lifeline per part that performs a step, the steps in
// order down the page, and an arrow for each item passing between them,
// solid where a wire carries it, red and dashed where none does.
//
// ▶ on a lifeline expands it: a part whose steps are broken down into steps
// on its own parts becomes those parts' lifelines, in a bracket, and each of
// its steps becomes its sub-steps (1 becomes 1.1, 1.2). An item that entered
// the part now goes on to the sub-step that takes it. ▼ folds it back.
//
// The actions banner (actionsbanner.js) opens and closes the dock; the
// action stays open in the banner while the dock is closed.
import * as actions from "./actions.js";
import * as footprint from "./footprint.js";
import * as model from "./model.js";
import * as scenarioSeq from "./scenarioseq.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

/** The action open (its perform's name on the open sheet), or null. */
let shownAction = null;
/** Expanded lifelines, by lane key: "ethernet", "ethernet.mac". */
const expandedLanes = new Set();
/** The boundary: the sheet's own ports, the leftmost lifeline. */
const BOUNDARY = "(boundary)";

const SIZE = {
  LEFT: 20,
  LANE_W: 190,
  HEAD_H: 40, // a lifeline's heading
  GROUP_H: 22, // an expanded lifeline's bracket title, per level
  STEP_W: 170,
  STEP_H: 32,
  STEP_ROW: 44,
  MESSAGE_ROW: 30,
  SELF_LOOP: 24, // an item that stays in one part
};

// ------------------------------------------------------------------ open and close

export function openSequence(actionName) {
  openDock(actionName);
}

/** Who wants to know when the dock opens (the walk, for its hint). */
const dockListeners = [];
/** Who wants to know when the dock opens or closes (the banner). */
const changeListeners = [];

export function onDockOpen(listener) {
  dockListeners.push(listener);
}

export function onDockChange(listener) {
  changeListeners.push(listener);
}

function tellChange() {
  for (const listener of changeListeners) listener();
}

/** Open the dock; the action's footprint lights the sheet above. */
function openDock(actionName) {
  const another = actionName !== shownAction;
  shownAction = actionName;
  state.editor.mode = "scenarios";
  svg.$("sequenceView").hidden = false;
  if (another || !isFootprintOn()) footprint.showFootprint(actionName);
  drawSequence();
  tellChange();
  for (const listener of dockListeners) listener();
}

function isFootprintOn() {
  return footprint.isShowing(shownAction);
}

/** The action the open dock shows; null while it is closed. */
export function dockedAction() {
  if (!isOpen()) return null;
  return shownAction;
}

/** The action open in the banner (the dock may be closed); null if none. */
export function openedAction() {
  return shownAction;
}

export function isDockOpen() {
  return isOpen();
}

/** Close the dock; the action stays open in the banner, its footprint as it was. */
export function closeSequence() {
  svg.$("sequenceView").hidden = true;
  narrowDock();
  tellChange();
}

/** Draw the sequence again (the walk's start moved). */
export function redraw() {
  if (isOpen()) drawSequence();
}

/**
 * The dock over the whole work area, the block diagram hidden (the user,
 * 2026-12-12: the window expands once the start is picked on the block
 * diagram); ⤢ toggles it.
 */
export function widenDock() {
  svg.$("sequenceView").classList.add("seq-wide");
}

export function narrowDock() {
  svg.$("sequenceView").classList.remove("seq-wide");
}

export function toggleWideDock() {
  svg.$("sequenceView").classList.toggle("seq-wide");
}

/** No action open: the dock closes and the footprint goes. */
export function closeAction() {
  svg.$("sequenceView").hidden = true;
  narrowDock();
  if (isFootprintOn()) footprint.hideFootprint();
  shownAction = null;
  tellChange();
}

function isOpen() {
  return !svg.$("sequenceView").hidden;
}

/** Expand every lifeline that can be, all the way down. */
export function expandAll() {
  const action = actions.sheetAction(shownAction);
  if (!action) return;
  for (const lane of expandableLanes(action.steps, null))
    expandedLanes.add(lane);
  drawSequence();
}

export function collapseAll() {
  expandedLanes.clear();
  drawSequence();
}

export function toggleLane(lane) {
  if (expandedLanes.has(lane)) expandedLanes.delete(lane);
  else expandedLanes.add(lane);
  drawSequence();
}

/** The footprint of the open action on the sheet, on or off; the dock stays as it is. */
export function toggleFootprint() {
  if (!shownAction) return;
  if (isFootprintOn()) footprint.hideFootprint();
  else footprint.showFootprint(shownAction);
  tellChange();
}

svg.$("seqExpandAll").onclick = expandAll;
svg.$("seqCollapseAll").onclick = collapseAll;
svg.$("seqWiden").onclick = toggleWideDock;
scenarioSeq.onFrameChange(redraw);
// Escape closes the dock, unless a menu is open: then it closes only the
// menu (the user, 2026-12-12, dismissed a walk's menu with Escape, which
// ended the walk; the next sheet port click started a wire). Seen before
// the page's own Escape hides the menu.
document.addEventListener(
  "keydown",
  (event) => {
    if (event.key !== "Escape" || !isOpen()) return;
    if (svg.$("menu").hidden) closeSequence();
  },
  { capture: true },
);
actions.onActions(() => {
  if (!shownAction) return;
  if (!actions.sheetAction(shownAction)) {
    closeAction(); // another sheet opened: it does not perform this action
    return;
  }
  if (isOpen()) drawSequence();
});

// ------------------------------------------------------------------ the scene

/**
 * What is drawn, worked out before drawing: the steps shown (an expanded
 * step is replaced by its sub-steps), the lifelines left to right, the
 * brackets of the expanded ones, and the items passing between steps.
 */
export function sceneOf(action) {
  const laneDefs = new Map(); // an expanded lifeline's part def
  const steps = shownSteps(action.steps, null, laneDefs);
  const byKey = new Map(steps.map((placed) => [placed.key, placed]));
  // A scenario tree (0.17) gives its flows in the order they happen.
  const scene = { steps, byKey, laneDefs, inFlowOrder: Boolean(action.tree) };
  scene.lanes = [BOUNDARY, ...laneOrder(steps)];
  scene.groups = bracketsOf(scene.lanes);
  scene.messages = messagesOf(scene, {
    steps: action.steps,
    flows: action.flows,
  });
  return scene;
}

/**
 * The steps as shown, each placed: its key, number and lifeline. Notes the
 * part def of each expanded lifeline in `laneDefs`.
 */
function shownSteps(steps, parent, laneDefs) {
  const placed = [];
  steps.forEach((step, index) => {
    const here = placedStep(step, index, parent);
    if (!isExpanded(here)) {
      placed.push(here);
      return;
    }
    laneDefs.set(here.lane, step.partDef);
    placed.push(...shownSteps(step.steps, here, laneDefs));
  });
  return placed;
}

function placedStep(step, index, parent) {
  return {
    step,
    key: joined(parent && parent.key, step.name), // "receiveFrame.rxMac"
    number: joined(parent && parent.number, String(index + 1)), // "1.1"
    lane: joined(parent && parent.lane, step.part || "(no part)"),
  };
}

function joined(prefix, name) {
  if (!prefix) return name;
  return `${prefix}.${name}`;
}

function isExpanded(placed) {
  return placed.step.status === "decomposed" && expandedLanes.has(placed.lane);
}

/** Every lifeline with broken-down steps on it, at every level. */
function expandableLanes(steps, parent) {
  const lanes = new Set();
  steps.forEach((step, index) => {
    const here = placedStep(step, index, parent);
    if (step.status !== "decomposed") return;
    lanes.add(here.lane);
    for (const inner of expandableLanes(step.steps, here)) lanes.add(inner);
  });
  return lanes;
}

/**
 * The lifelines in order of first use, the parts of an expanded lifeline
 * kept together where it was: compare lanes level by level, by when each
 * level was first used.
 */
function laneOrder(steps) {
  const firstUse = new Map();
  const allPrefixes = steps.flatMap((placed) => prefixesOf(placed.lane));
  for (const prefix of allPrefixes)
    if (!firstUse.has(prefix)) firstUse.set(prefix, firstUse.size);
  const lanes = [...new Set(steps.map((placed) => placed.lane))];
  const rank = (lane) => prefixesOf(lane).map((prefix) => firstUse.get(prefix));
  return lanes.sort((first, second) => compareRanks(rank(first), rank(second)));
}

/** "a.b.c" -> ["a", "a.b", "a.b.c"]. */
function prefixesOf(lane) {
  const segments = lane.split(".");
  return segments.map((_segment, index) =>
    segments.slice(0, index + 1).join("."),
  );
}

function compareRanks(first, second) {
  for (let index = 0; index < Math.min(first.length, second.length); index++)
    if (first[index] !== second[index]) return first[index] - second[index];
  return first.length - second.length;
}

/** The lifeline of an expanded part, or of one of its parts. */
function isInside(other, lane) {
  return other === lane || other.startsWith(`${lane}.`);
}

/**
 * A bracket over the lifelines of each expanded part: {lane, first, last,
 * depth}, first and last being the indexes of the lifelines inside it.
 */
function bracketsOf(lanes) {
  const groups = [];
  for (const lane of expandedLanes) {
    const inside = lanes
      .map((other, index) => ({ other, index }))
      .filter(({ other }) => isInside(other, lane));
    if (!inside.length) continue;
    const first = inside[0].index;
    const last = inside[inside.length - 1].index;
    groups.push({ lane, first, last, depth: lane.split(".").length });
  }
  return groups;
}

// ------------------------------------------------------------------ items between steps

/**
 * The arrows: each item passing between two shown steps (or the boundary).
 * An item into or out of an expanded step goes on to the sub-step that
 * takes or gives it, through the expanded action's own items.
 */
function messagesOf(scene, level) {
  const drawn = level.flows.filter((flow) => isDrawnAt(level, flow));
  const messages = drawn.map((flow) => messageOf(scene, level, flow));
  for (const step of level.steps) {
    const key = joined(level.key, step.name);
    if (isHiddenByExpanding(scene, step, key))
      messages.push(...messagesOf(scene, innerLevel(step, key)));
  }
  return messages;
}

/**
 * At the top every flow is an arrow; inside an expanded step, only those
 * between its sub-steps (the others continue an arrow from outside).
 */
function isDrawnAt(level, flow) {
  if (!level.key) return true;
  return flow.source !== null && flow.target !== null;
}

function isHiddenByExpanding(scene, step, key) {
  return step.status === "decomposed" && !scene.byKey.has(key);
}

/** The steps and flows inside an expanded step. */
function innerLevel(step, key) {
  return { key, steps: step.steps, flows: step.flows };
}

function messageOf(scene, level, flow) {
  const source = resolve(
    scene,
    { level, step: flow.source, item: flow.sourceItem },
    "out",
  );
  const target = resolve(
    scene,
    { level, step: flow.target, item: flow.targetItem },
    "in",
  );
  const flows = [...source.flows, flow, ...target.flows];
  return { flow, source: source.key, target: target.key, flows };
}

/**
 * Where an item leaves ("out") or enters ("in") a step, as shown: the
 * step's key, or, if the step is expanded, the sub-step's (found through
 * the expanded action's own item). Returns {key, flows: the inner flows
 * on the way}.
 */
function resolve(scene, end, way) {
  if (end.step === null) return { key: BOUNDARY, flows: [] };
  const key = joined(end.level.key, end.step);
  const step = end.level.steps.find((candidate) => candidate.name === end.step);
  if (scene.byKey.has(key) || !step) return { key, flows: [] };
  const inner = innerFlow(step, end.item, way);
  if (!inner) return { key: shownInside(scene, key, way), flows: [] };
  const level = innerLevel(step, key);
  const deeper = resolve(scene, innerEnd(level, inner, way), way);
  return { key: deeper.key, flows: [inner, ...deeper.flows] };
}

/** In the expanded step: the flow from (or to) its own item `item`. */
function innerFlow(step, item, way) {
  if (way === "out")
    return step.flows.find(
      (flow) => flow.target === null && flow.targetItem === item,
    );
  return step.flows.find(
    (flow) => flow.source === null && flow.sourceItem === item,
  );
}

function innerEnd(level, inner, way) {
  if (way === "out")
    return { level, step: inner.source, item: inner.sourceItem };
  return { level, step: inner.target, item: inner.targetItem };
}

/**
 * No inner flow says which sub-step takes or gives the item: it enters the
 * first sub-step shown, and leaves the last.
 */
function shownInside(scene, key, way) {
  const inside = scene.steps.filter((placed) =>
    placed.key.startsWith(`${key}.`),
  );
  if (!inside.length) return key;
  if (way === "out") return inside[inside.length - 1].key;
  return inside[0].key;
}

/** Carried by wires all the way (true), missing one (false), or not known. */
export function wiredState(message) {
  const states = message.flows.map((flow) => flow.wired);
  if (states.includes(false)) return false;
  if (states.includes(null)) return null;
  return true;
}

/** The rows down the page: items into a step, the step, items out to the edge. */
function rowsOf(scene) {
  if (scene.inFlowOrder) return rowsInFlowOrder(scene);
  const rows = [];
  for (const placed of scene.steps) {
    const into = scene.messages.filter(
      (message) => message.target === placed.key,
    );
    rows.push(...into.map((message) => ({ message })));
    rows.push({ placed });
    const out = scene.messages.filter(
      (message) => message.source === placed.key && message.target === BOUNDARY,
    );
    rows.push(...out.map((message) => ({ message })));
  }
  return rows;
}

/**
 * The rows of a scenario tree: its items in the order they pass, each
 * step's box where it starts (the user, 2026-12-12: a step continued twice
 * had its three triggers drawn above it, "not in the correct order").
 */
function rowsInFlowOrder(scene) {
  const rows = [];
  const started = new Set();
  const start = (key) => {
    if (!scene.byKey.has(key) || started.has(key)) return;
    started.add(key);
    rows.push({ placed: scene.byKey.get(key) });
  };
  for (const message of scene.messages) {
    start(message.source); // a step that starts by sending
    rows.push({ message });
    start(message.target);
  }
  for (const placed of scene.steps) start(placed.key); // one that passes nothing
  return rows;
}

// ------------------------------------------------------------------ drawing

function drawSequence() {
  const drawing = svg.$("seqSvg");
  drawing.innerHTML = "";
  const action = actions.sheetAction(shownAction);
  if (!action) return;
  if (scenarioSeq.isAuthored(action)) {
    scenarioSeq.drawAuthored(drawing, action); // built in the diagram (scenarioseq.js)
    return;
  }
  const scene = sceneOf(action);
  const layout = layoutOf(scene);
  drawing.setAttribute("width", layout.width);
  drawing.setAttribute("height", layout.height);
  scenarioSeq.drawArrowHeads(drawing);
  const canvas = { drawing, scene, layout };
  drawBrackets(canvas);
  scene.lanes.forEach((lane, index) => drawLifeline(canvas, lane, index));
  drawRows(canvas);
  if (!action.steps.length) drawNoSteps(canvas);
}

/** Where things go: the lifelines' x, the top of the rows, the size. */
function layoutOf(scene) {
  const depth = Math.max(0, ...scene.groups.map((group) => group.depth));
  const top = SIZE.LEFT + depth * SIZE.GROUP_H + SIZE.HEAD_H + 16;
  const rows = rowsOf(scene);
  const rowsHeight = rows.reduce((total, row) => total + rowHeight(row), 0);
  return {
    depth,
    top,
    rows,
    width: SIZE.LEFT * 2 + scene.lanes.length * SIZE.LANE_W,
    height: top + Math.max(rowsHeight, SIZE.STEP_ROW) + SIZE.LEFT,
  };
}

function rowHeight(row) {
  if (row.placed) return SIZE.STEP_ROW;
  return SIZE.MESSAGE_ROW;
}

function laneX(index) {
  return SIZE.LEFT + index * SIZE.LANE_W + SIZE.LANE_W / 2;
}

// ------------------------------------------------------------------ lifelines

/** A lifeline: its heading (▶ when it can expand), a dashed line down. */
function drawLifeline(canvas, lane, index) {
  const { drawing, layout } = canvas;
  const x = laneX(index);
  const headTop = SIZE.LEFT + layout.depth * SIZE.GROUP_H;
  drawLaneHeading(canvas, lane, { x, y: headTop });
  const line = { x1: x, y1: headTop + SIZE.HEAD_H, x2: x, y2: layout.height };
  svg.el("line", { ...line, class: "seq-lifeline" }, drawing);
}

function drawLaneHeading(canvas, lane, place) {
  const facts = laneFacts(canvas.scene, lane);
  const heading = svg.el("g", { class: "seq-lane" }, canvas.drawing);
  drawLaneBox(heading, facts.color, place);
  const nameAt = { x: place.x, y: place.y + 14, class: "seq-lane-name" };
  svg.el("text", nameAt, heading, laneName(lane, facts));
  const defAt = { x: place.x, y: place.y + 28, class: "seq-lane-def" };
  svg.el("text", defAt, heading, facts.defName);
  if (!facts.expandable) return;
  heading.classList.add("expandable");
  svg.tip(heading, "Expand: its parts' lifelines and the actions inside it");
  heading.onclick = () => toggleLane(lane);
}

/** The heading's box: edged in the part's kind colour, lightly tinted. */
function drawLaneBox(heading, color, place) {
  const box = {
    x: place.x - SIZE.STEP_W / 2,
    y: place.y,
    width: SIZE.STEP_W,
    height: SIZE.HEAD_H - 6,
    class: "seq-lane-box",
  };
  const rect = svg.el("rect", box, heading);
  rect.style.stroke = color;
  rect.style.fill = `color-mix(in srgb, ${color} 14%, transparent)`;
}

function laneName(lane, facts) {
  const name = lane.split(".").pop();
  if (facts.expandable) return `▶ ${name}`;
  return name;
}

/** A lifeline's part def, kind colour, and whether it can expand. */
function laneFacts(scene, lane) {
  if (lane === BOUNDARY)
    return {
      defName: "the sheet's ports",
      color: "#8a8f98",
      expandable: false,
    };
  const onLane = scene.steps.filter((placed) => placed.lane === lane);
  const defName = (onLane[0] && onLane[0].step.partDef) || "";
  return {
    defName,
    color: state.KIND_COLORS[model.kindOf(defName)] || "#8a8f98",
    expandable: onLane.some((placed) => placed.step.status === "decomposed"),
  };
}

/** Around each expanded part's lifelines: "▼ ethernet : Ethernet", click to fold. */
function drawBrackets(canvas) {
  for (const group of canvas.scene.groups) drawBracket(canvas, group);
}

function drawBracket(canvas, group) {
  const box = bracketBox(canvas.layout, group);
  const bracket = svg.el("g", { class: "seq-bracket" }, canvas.drawing);
  svg.el("rect", { ...box, class: "seq-bracket-box" }, bracket);
  const defName = canvas.scene.laneDefs.get(group.lane) || "";
  const label = `▼ ${group.lane.split(".").pop()} : ${defName}`;
  const labelAt = { x: box.x + 8, y: box.y + 15, class: "seq-bracket-name" };
  svg.el("text", labelAt, bracket, label);
  svg.tip(bracket, "Fold: back to one lifeline");
  bracket.onclick = () => toggleLane(group.lane);
}

/** A bracket's box: over its lifelines, a little inside its parent's. */
function bracketBox(layout, group) {
  const inset = 4 * group.depth;
  const left = laneX(group.first) - SIZE.LANE_W / 2 + inset;
  const right = laneX(group.last) + SIZE.LANE_W / 2 - inset;
  const top = SIZE.LEFT + (group.depth - 1) * SIZE.GROUP_H;
  return {
    x: left,
    y: top,
    width: right - left,
    height: layout.height - top - 4,
  };
}

// ------------------------------------------------------------------ rows

function drawRows(canvas) {
  let y = canvas.layout.top;
  for (const row of canvas.layout.rows) {
    if (row.placed) drawStep(canvas, row.placed, y);
    else drawMessage(canvas, row.message, y);
    y += rowHeight(row);
  }
}

/** A step: a box on its part's lifeline, in the part's kind colour. */
function drawStep(canvas, placed, y) {
  const x = laneX(canvas.scene.lanes.indexOf(placed.lane));
  const step = placed.step;
  const className = `seq-step ${statusClass(step.status)}`;
  const group = svg.el("g", { class: className }, canvas.drawing);
  const box = {
    x: x - SIZE.STEP_W / 2,
    y,
    width: SIZE.STEP_W,
    height: SIZE.STEP_H,
    fill: kindColor(step.partDef),
    class: "seq-step-box",
  };
  svg.el("rect", box, group);
  const nameAt = { x, y: y + 13, class: "seq-step-name" };
  svg.el("text", nameAt, group, svg.trunc(`${placed.number} ${step.name}`, 24));
  const detailAt = { x, y: y + 26, class: "seq-step-detail" };
  const detail = `${step.actionDef} · ${step.status}`;
  svg.el("text", detailAt, group, svg.trunc(detail, 29));
  svg.tip(group, stepText(step));
}

function kindColor(defName) {
  return state.KIND_COLORS[model.kindOf(defName || "")] || "#8a8f98";
}

function statusClass(status) {
  return `seq-${status.replaceAll(" ", "-")}`;
}

function stepText(step) {
  const performer = step.part ? `${step.part} : ${step.partDef}` : "no part";
  return `${step.name} : ${step.actionDef}\nperformed by ${performer}\n${step.status}`;
}

/** An item: an arrow from the lifeline it leaves to the one it enters. */
function drawMessage(canvas, message, y) {
  const span = messageSpan(canvas.scene, message);
  const wired = wiredState(message);
  const className = `seq-message ${messageClass(wired)}`;
  const group = svg.el("g", { class: className }, canvas.drawing);
  const lineY = y + SIZE.MESSAGE_ROW - 8;
  svg.el("path", { d: arrowPath(span, lineY), class: "seq-arrow" }, group);
  const labelAt = { x: labelX(span), y: lineY - 5, class: "seq-label" };
  svg.el("text", labelAt, group, messageLabel(message, wired));
  svg.tip(group, messageText(message));
}

/** The x of the lifelines an item leaves (start) and enters (end). */
function messageSpan(scene, message) {
  const lanes = scene.lanes;
  return {
    start: laneX(lanes.indexOf(laneOfKey(scene, message.source))),
    end: laneX(lanes.indexOf(laneOfKey(scene, message.target))),
  };
}

/** Over the middle of the arrow; beside the loop of an item within one part. */
function labelX(span) {
  if (span.start === span.end) return span.start + SIZE.SELF_LOOP + 40;
  return (span.start + span.end) / 2;
}

function laneOfKey(scene, key) {
  if (key === BOUNDARY) return BOUNDARY;
  const placed = scene.byKey.get(key);
  if (!placed) return BOUNDARY;
  return placed.lane;
}

/** Across from one lifeline to the other; a small loop if both are the same. */
function arrowPath(span, y) {
  if (span.start !== span.end) return `M${span.start},${y} H${span.end}`;
  const out = span.start + SIZE.SELF_LOOP;
  return `M${span.start},${y - 8} H${out} V${y} H${span.start}`;
}

function messageClass(wired) {
  if (wired === false) return "seq-missing";
  if (wired === null) return "seq-unknown";
  return "seq-wired";
}

function messageLabel(message, wired) {
  const label = model.itemText(message.flow.sourceItem, message.flow.itemType);
  if (wired === false) return `${label}  ⚠`;
  return label;
}

/** Each wire the item travels on, or the one it lacks. */
function messageText(message) {
  const lines = message.flows.map(flowLine);
  const item = model.itemText(message.flow.sourceItem, message.flow.itemType);
  return `${item}\n${lines.join("\n")}`;
}

function flowLine(flow) {
  const route = `${flow.sourceEnd || "?"} → ${flow.targetEnd || "?"}`;
  if (flow.wired === false) return `${route}: no wire`;
  if (flow.wired === null) return `${route}: a port not said`;
  return route;
}

function drawNoSteps(canvas) {
  const noteAt = { x: SIZE.LEFT, y: canvas.layout.top + 20, class: "seq-note" };
  svg.el("text", noteAt, canvas.drawing, noStepsText());
}

function noStepsText() {
  if (model.partsOf(state.editor.sheet).length)
    return "No actions yet: click the sheet port the request comes in by, then each part it reaches.";
  return "No actions: this part performs it itself.";
}

// HA 2: a scenario built in the sequence diagram (the user, 2026-12-12:
// "what if we used the sequence diagram... imagine we are starting from
// nothing for the DAC scenario. Imagine we click on prepare_tune...").
//
// The diagram is drawn from the scenario's tree (core/scenario_tree.py): a
// lifeline for each sheet port something comes in or goes out by, and for
// each part; each step's conversation in the order it happens, cut by a
// divider at each When it waits on ("tuneDac waits: Assert on start_tune").
// An item that arrives at a part nothing has picked an action for yet ends
// in ◌: click it (or right-click it) for what that part can do with it (the
// walk's menu, actionwalk.js). Picking one draws that action's whole
// conversation in turn.
//
// A start picked on the block diagram (a sheet port), before its action, is
// drawn too: the port's lifeline, an arrow to the part it is wired to, ◌,
// and its menu opens by itself.
//
// Parts inside parts are drawn in frames (scenarioframes.js): an arrow that
// goes in or out of one marks the boundary port where it crosses the edge.
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as laneMove from "./lanemove.js";
import * as frames from "./scenarioframes.js";
import * as state from "./state.js";
import * as svg from "./svg.js";
import * as walkFanOut from "./walkfanout.js";
import * as walkNext from "./walknext.js";

const SIZE = {
  LEFT: 20,
  LANE_W: 170,
  NOTE_H: 24, // the guidance line over the lifelines
  HEAD_H: 40,
  BOX_W: 150,
  BOX_H: 30,
  BOX_ROW: 40,
  MESSAGE_ROW: 28,
  DIVIDER_ROW: 30,
  INTERNAL_ROW: 24, // an internal step's note on its part's lifeline
  INTERNAL_W: 150,
  INTERNAL_H: 18,
  SELF_LOOP: 24,
  OPEN_R: 7, // the ◌ at an arrival nothing takes yet
  FRAME_H: 22, // a frame's title, per level of nesting
  FRAME_INSET: 4, // a frame inside a frame, per level
};

/** Where the walk's start is before its first action: () => start or null. */
let pendingStart = () => null;
/** Open the pending start's menu once it is drawn. */
let menuOnNextDraw = false;
const pickListeners = [];
/** Who opens a step's menu (stepremoval.js): (step, place) => void. */
const stepMenuListeners = [];
/** Who draws again when a frame opens or folds (sequenceview.js). */
const frameListeners = [];
/** Who answers a click on a ◌ at a sender (traceback.js): (asked, place) => void. */
const backListeners = [];

/** The walk tells where its start is (actionwalk.js). */
export function pendingFrom(getter) {
  pendingStart = getter;
}

/** The next drawing opens the menu at the start's ◌ by itself. */
export function openMenuOnNextDraw() {
  menuOnNextDraw = true;
}

/** Who answers a click on ◌: listener(here, {x, y}), here as the walk's. */
export function onArrivalPick(listener) {
  pickListeners.push(listener);
}

/** A right-click on a step's box (or the menu key on it): its menu. */
export function onStepMenu(listener) {
  stepMenuListeners.push(listener);
}

/** A ◌ where an arrow comes from a part nothing has picked an action for. */
export function onTraceBack(listener) {
  backListeners.push(listener);
}

export function onFrameChange(listener) {
  frameListeners.push(listener);
}

function tellFrameChange() {
  for (const listener of frameListeners) listener();
}

/**
 * A scenario this view draws: one with a tree, or one with no steps yet on
 * a sheet whose parts have action defs with Steps (an older walk, of items,
 * stays as it was: sequenceview.js).
 */
export function isAuthored(action) {
  if (action.tree) return true;
  return !action.steps.length && walkNext.sheetUsesSteps(state.editor.sheet);
}

// ------------------------------------------------------------------ the scene

/**
 * What is drawn: {lanes: Map id -> lane, rows}. A lane's id is the part's
 * name, or "@port" for the sheet's own port. A row is {box}, {message} or
 * {divider}.
 */
export function authoredSceneOf(action) {
  const scene = {
    lanes: new Map(),
    rows: [],
    boxed: new Set(),
    steps: new Map(
      action.steps.map((step, index) => [step.name, { step, index }]),
    ),
    stepParts: action.tree ? nodesOf(action.tree).map((node) => node.part) : [],
  };
  if (action.tree) addPaths(scene, action.tree);
  const start = pendingStart();
  if (start && start.actionName === action.name) addPendingStart(scene, start);
  if (action.tree) addWaits(scene, action.tree);
  return scene;
}

/** The lane's id, made the first time it is used. */
function useLane(scene, id, kind) {
  const lane = scene.lanes.get(id);
  if (!lane) {
    scene.lanes.set(id, { id, kind, first: scene.lanes.size, inside: 0 });
    return id;
  }
  if (kind === "in") lane.kind = "in"; // a port both ways is drawn on the left
  return id;
}

function sheetLane(scene, port, kind) {
  return useLane(scene, `@${port}`, kind);
}

/** The part's lifeline, or the closed frame's it is inside. */
function partLane(scene, part) {
  return useLane(scene, frames.shownPart(part, scene.stepParts), "part");
}

function addPaths(scene, tree) {
  tree.paths.forEach((path, index) => addPath(scene, path, index));
}

function addPath(scene, path, index) {
  const node = path.node;
  if (!node) return;
  const heading = pathHeading(path, index);
  if (heading) scene.rows.push({ divider: heading });
  const arrival = arrivalOf(scene, path);
  if (arrival) scene.rows.push({ message: arrival });
  addNode(scene, node);
}

/** What starts the path: in by a sheet port; or from a part nothing has picked an action for. */
function arrivalOf(scene, path) {
  const node = path.node;
  if (path.from && node.accept)
    return {
      from: sheetLane(scene, path.from, "in"),
      to: partLane(scene, node.part),
      label: node.accept.item,
      tip: `${path.from} → ${node.part}.${node.accept.port}`,
      crossings: path.crossings || [],
    };
  if (path.awaits)
    return backMessage(scene, {
      node,
      port: node.accept.port,
      back: path.awaits,
    });
  return null;
}

/**
 * What a step waits for comes from a part nothing has picked an action for
 * (core: trace_back): the arrow from that part, ◌ where it starts.
 */
function backMessage(scene, asked) {
  const { node, port, back } = asked;
  const from = partLane(scene, back.part);
  return {
    from,
    to: partLane(scene, node.part),
    label: back.item,
    back: { ...back, step: node.step, waitPort: port },
    closedFrame: from === back.part ? null : from,
    tip: `${back.part}.${back.port} → ${node.part}.${port}`,
    // found from the waiting end: the other way round here
    crossings: back.crossings.map((each) => ({
      ...each,
      inward: !each.inward,
    })),
  };
}

/** The divider over a path: what its step waits for there; none for the first. */
function pathHeading(path, index) {
  const node = path.node;
  if (path.after)
    return `⚠ ${node.step} follows ${path.after}, but nothing ${path.after} sends reaches it`;
  if (path.continues)
    return `${node.step} waits: ${node.accept.item} on ${node.accept.port}`;
  if (index === 0) return null;
  return `${node.step} starts`;
}

function addNode(scene, node) {
  addBox(scene, node);
  addInternal(scene, node);
  for (const branch of node.branches) addBranch(scene, node, branch);
}

/** What the step does inside its part (0.22): a note on its lifeline, no arrow (the user, 2026-12-29). */
function addInternal(scene, node) {
  const lane = partLane(scene, node.part);
  if (lane !== node.part) return; // in a closed frame: not drawn
  for (const text of node.internal || [])
    scene.rows.push({ internal: { lane, text } });
}

/** The step's box, where it first appears. */
function addBox(scene, node) {
  if (scene.boxed.has(node.step)) return;
  scene.boxed.add(node.step);
  const found = scene.steps.get(node.step);
  const lane = partLane(scene, node.part);
  if (lane !== node.part) {
    scene.lanes.get(lane).inside += 1; // in a closed frame: not drawn
    return;
  }
  scene.rows.push({
    box: { node, lane, number: found ? found.index + 1 : "" },
  });
}

/** The sends on one port: an arrow for each item; then where they lead. */
function addBranch(scene, node, branch) {
  if (isOpenFanOut(branch)) {
    addFanOut(scene, node, branch);
    return;
  }
  const from = partLane(scene, node.part);
  const target = branchTarget(scene, branch);
  if (!isInsideClosedFrame(from, target, node)) {
    const base = branchMessage(node, branch, { from, target });
    for (const item of branch.items)
      scene.rows.push({ message: { ...base, label: item } });
  }
  for (const next of branch.next) addNode(scene, next);
}

function isOpenFanOut(branch) {
  return branch.state === "open" && !branch.at && Boolean(branch.fanOut);
}

/**
 * A port that feeds more than one part, nothing walked yet: an arrow with
 * its own ◌ to each part that does something with what arrives (the user,
 * 2026-12-29: "one ◌ arrow per marked part"); clicking one opens that
 * part's menu. Once one is walked, the others go.
 */
function addFanOut(scene, node, branch) {
  const from = partLane(scene, node.part);
  const fanOut = hereOfBranch(node, branch);
  for (const end of oneEndPerLane(scene, walkFanOut.markedEnds(fanOut))) {
    const one = { ...branch, at: end, fanOut: null };
    const target = partLane(scene, end.part);
    const base = branchMessage(node, one, { from, target });
    for (const item of branch.items)
      scene.rows.push({ message: { ...base, label: item } });
  }
}

/**
 * The fan-out's ends, one per lifeline: parts inside a closed frame share
 * its lifeline, and one ◌ there opens it (then each part has its own).
 */
function oneEndPerLane(scene, ends) {
  const seen = new Set();
  return ends.filter((end) => {
    const lane = frames.shownPart(end.part, scene.stepParts);
    if (seen.has(lane)) return false;
    seen.add(lane);
    return true;
  });
}

/** Both ends in one closed frame: the arrow is hidden inside it. */
function isInsideClosedFrame(from, target, node) {
  return target === from && from !== node.part;
}

function branchMessage(node, branch, ends) {
  const open = branch.state === "open" ? hereOfBranch(node, branch) : null;
  return {
    from: ends.from,
    to: ends.target || ends.from,
    open,
    closedFrame: closedFrameAt(ends.target, open),
    tip: `${node.part}.${branch.port} → ${branch.to || "no wire"}`,
    unwired: ends.target === null,
    crossings: branch.crossings || [],
  };
}

/** An open arrival drawn at a closed frame's lifeline: that frame. */
function closedFrameAt(lane, here) {
  if (!here || !here.at || lane === here.at.part) return null;
  return lane;
}

function branchTarget(scene, branch) {
  if (branch.state === "ends") return sheetLane(scene, branch.to, "out");
  if (branch.state === "unwired") return null;
  if (branch.next.length) return partLane(scene, branch.next[0].part);
  return partLane(scene, branch.at.part);
}

/** Where the walk would be at this branch, as actionwalk.js says it. */
function hereOfBranch(node, branch) {
  return {
    from: { step: node.step, port: branch.port },
    at: branch.at,
    fanOut: branch.fanOut || null,
    fromEnd: `${node.part}.${branch.port}`,
    arriving: branch.arriving,
  };
}

function pendingHere(start) {
  return {
    from: { step: null, port: start.port },
    at: start.at,
    fanOut: start.fanOut || null,
    fromEnd: start.port,
  };
}

/** A sheet port clicked: its arrow to the part it is wired to, open. */
function addPendingStart(scene, start) {
  if (scene.rows.length)
    scene.rows.push({ divider: `a new path: in by ${start.port}` });
  const here = pendingHere(start);
  if (walkFanOut.isFanOut(here)) {
    for (const end of oneEndPerLane(scene, walkFanOut.markedEnds(here)))
      addPendingArrow(scene, start, { ...here, at: end, fanOut: null });
    return;
  }
  addPendingArrow(scene, start, here);
}

/** One ◌ arrow from the sheet's port to where the walk would arrive. */
function addPendingArrow(scene, start, here) {
  const target = partLane(scene, here.at.part);
  const message = {
    from: sheetLane(scene, start.port, "in"),
    to: target,
    label: `in by ${start.port}`,
    open: here,
    closedFrame: closedFrameAt(target, here),
    tip: `${start.port} → ${here.at.part}.${here.at.port}`,
    crossings: start.crossings || [],
  };
  message.pending = true;
  scene.rows.push({ message });
}

/** At the end: what each step still waits for. */
function addWaits(scene, tree) {
  for (const node of nodesOf(tree))
    if (isOpenWait(node.wait)) addWait(scene, node);
}

/**
 * A wait the scenario stops at. Not one a looping step goes back to when
 * it is done ("again"): that is how a leaf ends, nothing to do (the user,
 * 2026-12-16: five such dashed lines "shouldn't be there").
 */
function isOpenWait(wait) {
  return Boolean(wait) && !wait.continued && !wait.again;
}

/** The divider; and the arrow from the part it waits on, if nothing there is picked yet. */
function addWait(scene, node) {
  scene.rows.push({ divider: waitText(node) });
  const back = node.wait.traceBack;
  if (back) {
    const asked = { node, port: node.wait.port, back };
    scene.rows.push({ message: backMessage(scene, asked) });
  }
}

/** Every branch nothing has walked yet: {node, branch, path}. */
export function openBranches(tree) {
  return tree.paths.flatMap((path, index) =>
    nodesOf({ paths: [path] })
      .flatMap((node) => node.branches.map((branch) => ({ node, branch })))
      .filter((each) => each.branch.state === "open")
      .map((each) => ({ ...each, path: index })),
  );
}

/** What each step waits for now (not continued yet): {node, wait}. */
export function openWaits(tree) {
  return nodesOf(tree)
    .filter((node) => node.wait && !node.wait.continued)
    .map((node) => ({ node, wait: node.wait }));
}

function nodesOf(tree) {
  const nodes = [];
  const visit = (node) => {
    nodes.push(node);
    for (const branch of node.branches) branch.next.forEach(visit);
  };
  for (const path of tree.paths) if (path.node) visit(path.node);
  return nodes;
}

function waitText(node) {
  const wait = node.wait;
  const again = wait.again ? " again (it repeats)" : "";
  return `${node.step} waits: ${wait.item} on ${wait.port}${again}`;
}

/** The lanes in drawing order: what comes in, the parts (each frame's together), what goes out. */
export function orderedLanes(scene, actionName) {
  const all = [...scene.lanes.values()];
  const ofKind = (kind) =>
    all
      .filter((lane) => lane.kind === kind)
      .sort((first, second) => first.first - second.first);
  return [
    ...ofKind("in"),
    ...frames.framedOrder(ofKind("part"), laneMove.placedOrder(actionName)),
    ...ofKind("out"),
  ];
}

/** What to do next, over the lifelines. */
export function authoredGuidance(scene) {
  if (!scene.rows.length)
    return `Click a port of ${state.editor.sheet} on the block diagram to send something in (or the part that starts it).`;
  const open = scene.rows.find((row) => isAsking(row.message));
  if (!open)
    return "Every arrival is taken. Click a sheet port on the block diagram (⤢ to see it) for another path.";
  return askingText(open.message);
}

/** A ◌: where nothing takes an item yet, or where nothing sends it yet. */
function isAsking(message) {
  return Boolean(message && (message.open || message.back));
}

function askingText(message) {
  const frame = message.closedFrame;
  if (frame && message.back)
    return `◌: it comes from inside ${frame}. Click it to open ${frame} and follow it back.`;
  if (frame)
    return `◌: it goes into ${frame}. Click it to open ${frame} and follow it inside.`;
  if (message.back)
    return `◌: something must send it. Click it (or right-click it) to choose what ${ownName(message.back.part)} does that sends ${message.back.item}.`;
  return `◌: nothing takes it yet. Click it (or right-click it) to choose what ${message.open.at.part} does with it.`;
}

// ------------------------------------------------------------------ drawing

/** Draw the scenario into the dock's drawing. */
export function drawAuthored(drawing, action) {
  const scene = authoredSceneOf(action);
  const lanes = orderedLanes(scene, action.name);
  const canvas = { drawing, scene, lanes, column: columnsOf(lanes) };
  canvas.moves = movesOf(canvas, action.name);
  canvas.frames = frames.openFramesOver(lanes, scene.stepParts);
  canvas.headTop = SIZE.LEFT + SIZE.NOTE_H + framesHeight(canvas.frames);
  canvas.top = canvas.headTop + SIZE.HEAD_H + 12;
  canvas.height = canvas.top + rowsHeight(scene.rows) + SIZE.LEFT;
  // Five lanes wide at least: the guidance line fits over an empty scenario.
  const width = SIZE.LEFT * 2 + Math.max(lanes.length, 5) * SIZE.LANE_W;
  drawing.setAttribute("width", width);
  drawing.setAttribute("height", canvas.height);
  drawArrowHeads(drawing);
  drawGuidance(canvas);
  canvas.frames.forEach((frame) => drawFrame(canvas, frame));
  lanes.forEach((lane) => drawLifeline(canvas, lane));
  drawRows(canvas, width);
  laneMove.restoreFocus();
}

/** What lanemove.js needs to move a heading: where each part or frame is. */
function movesOf(canvas, actionName) {
  const partLanes = canvas.lanes.filter((lane) => lane.kind === "part");
  return {
    actionName,
    lanes: partLanes,
    centerOf: (unit) => unitCenter(canvas, partLanes, unit),
    redraw: tellFrameChange,
  };
}

/** The middle of a part's lifeline, or of a frame's lifelines. */
function unitCenter(canvas, partLanes, unit) {
  const inside = partLanes.filter(
    (lane) => lane.id === unit || lane.id.startsWith(`${unit}.`),
  );
  const centers = inside.map((lane) => laneX(canvas, lane.id));
  return (Math.min(...centers) + Math.max(...centers)) / 2;
}

/** Room over the lifelines for the frames' titles, one row per level. */
function framesHeight(open) {
  const deepest = Math.max(0, ...open.map((frame) => frame.depth));
  return deepest * SIZE.FRAME_H;
}

/** An open frame: a box around its parts' lifelines, titled "A : SubsysA ▾". */
function drawFrame(canvas, frame) {
  const edges = frameEdges(frame);
  const top = SIZE.LEFT + SIZE.NOTE_H + (frame.depth - 1) * SIZE.FRAME_H;
  const bottom = canvas.height - 4 - frame.depth * SIZE.FRAME_INSET;
  const group = svg.el("g", { class: "seq-frame" }, canvas.drawing);
  group.dataset.frame = frame.frame;
  const box = { x: edges.left, y: top, width: edges.right - edges.left };
  box.height = bottom - top;
  svg.el("rect", { ...box, class: "seq-frame-box" }, group);
  const title = drawFrameTitle(group, frame, {
    x: edges.left + 8,
    y: top + 15,
  });
  laneMove.makeMovable(title, frame.frame, canvas.moves);
}

/** "A : SubsysA ▾": a click (or Enter) folds the frame. */
function drawFrameTitle(group, frame, place) {
  const title = `${frame.frame.split(".").at(-1)} : ${frames.partDefAt(frame.frame)} ▾`;
  const text = { ...place, class: "seq-frame-title" };
  const titleText = svg.el("text", text, group, title);
  const tip = `Fold ${frame.frame}: one lifeline, what happens inside hidden`;
  svg.tip(titleText, tip);
  listenForToggle(titleText, () => frames.foldFrame(frame.frame));
  return titleText;
}

/** A frame's left and right edges, inset by its depth. */
function frameEdges(frame) {
  const inset = frame.depth * SIZE.FRAME_INSET;
  return {
    left: SIZE.LEFT + frame.from * SIZE.LANE_W + inset,
    right: SIZE.LEFT + (frame.to + 1) * SIZE.LANE_W - inset,
  };
}

/** A click (or Enter) on a frame's title or a closed frame's heading. */
function listenForToggle(element, change) {
  element.setAttribute("tabindex", 0);
  element.setAttribute("role", "button");
  const toggle = (event) => {
    event.preventDefault();
    event.stopPropagation();
    change();
    tellFrameChange();
  };
  element.addEventListener("click", toggle);
  element.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") toggle(event);
  });
}

function columnsOf(lanes) {
  return new Map(lanes.map((lane, index) => [lane.id, index]));
}

function laneX(canvas, id) {
  return SIZE.LEFT + canvas.column.get(id) * SIZE.LANE_W + SIZE.LANE_W / 2;
}

function rowsHeight(rows) {
  return rows.reduce((total, row) => total + rowHeight(row), 0);
}

function rowHeight(row) {
  if (row.box) return SIZE.BOX_ROW;
  if (row.divider) return SIZE.DIVIDER_ROW;
  if (row.internal) return SIZE.INTERNAL_ROW;
  return SIZE.MESSAGE_ROW;
}

/** Arrow heads for the items: one for a wired item, one for a missing wire. */
export function drawArrowHeads(drawing) {
  const defs = svg.el("defs", {}, drawing);
  for (const name of ["seq-head", "seq-head-missing"]) {
    const marker = svg.el(
      "marker",
      { id: name, viewBox: "0 0 10 10", refX: 10, refY: 5, markerWidth: 7 },
      defs,
    );
    marker.setAttribute("markerHeight", 7);
    marker.setAttribute("orient", "auto");
    svg.el("path", { d: "M0,0 L10,5 L0,10 z", class: name }, marker);
  }
}

function drawGuidance(canvas) {
  const place = { x: SIZE.LEFT, y: SIZE.LEFT + 6, class: "seq-guide" };
  svg.el("text", place, canvas.drawing, authoredGuidance(canvas.scene));
}

/** A lifeline: its heading, a dashed line down. A sheet port's is grey, dashed. */
function drawLifeline(canvas, lane) {
  const x = laneX(canvas, lane.id);
  const top = canvas.headTop;
  const heading = svg.el("g", { class: laneClass(lane) }, canvas.drawing);
  heading.dataset.lane = lane.id;
  drawLaneBox(heading, laneColor(lane), { x, y: top });
  drawLaneText(heading, { x, y: top + 14, kind: "name" }, laneName(lane));
  drawLaneText(heading, { x, y: top + 28, kind: "def" }, laneDef(lane));
  if (isClosedFrame(lane)) listenForOpen(heading, lane);
  if (lane.kind === "part") makeHeadingMovable(heading, lane, canvas);
  const line = { x1: x, y1: top + SIZE.HEAD_H, x2: x, y2: canvas.height };
  svg.el("line", { ...line, class: "seq-lifeline" }, canvas.drawing);
}

/** A part's heading can be dragged, or moved with Alt+← / Alt+→ once focused. */
function makeHeadingMovable(heading, lane, canvas) {
  heading.setAttribute("tabindex", 0);
  const tip =
    "Drag sideways (or Alt+← / Alt+→) to move it; it stays in its frame";
  if (!isClosedFrame(lane)) svg.tip(heading, tip);
  laneMove.makeMovable(heading, lane.id, canvas.moves);
}

function laneClass(lane) {
  const kindClass = `seq-lane seq-lane-${lane.kind}`;
  if (isClosedFrame(lane)) return `${kindClass} seq-lane-closed`;
  return kindClass;
}

function isClosedFrame(lane) {
  return lane.kind === "part" && frames.isFrame(lane.id);
}

/** ▸ on a closed frame's heading opens it. */
function listenForOpen(heading, lane) {
  svg.tip(heading, `Open ${lane.id}: its parts as lifelines inside a frame`);
  listenForToggle(heading, () => frames.openFrame(lane.id));
}

/** The heading's box: edged in the part's kind colour, lightly tinted. */
function drawLaneBox(heading, color, place) {
  const box = {
    x: place.x - SIZE.BOX_W / 2,
    y: place.y,
    width: SIZE.BOX_W,
    height: SIZE.HEAD_H - 6,
    class: "seq-lane-box",
  };
  const rect = svg.el("rect", box, heading);
  rect.style.stroke = color;
  rect.style.fill = `color-mix(in srgb, ${color} 14%, transparent)`;
}

function drawLaneText(heading, place, text) {
  const attributes = {
    x: place.x,
    y: place.y,
    class: `seq-lane-${place.kind}`,
  };
  svg.el("text", attributes, heading, text);
}

/** A part's own name (DAC_SPI, not A.B.DAC_SPI: its frames say where); ▸ on a closed frame. */
function laneName(lane) {
  if (lane.kind !== "part") return lane.id.slice(1);
  const name = lane.id.split(".").at(-1);
  if (isClosedFrame(lane)) return `${name} ▸`;
  return name;
}

function laneDef(lane) {
  if (lane.kind !== "part") return `port of ${state.editor.sheet}`;
  const defName = frames.partDefAt(lane.id);
  if (!lane.inside) return defName;
  const steps = lane.inside === 1 ? "1 step" : `${lane.inside} steps`;
  return `${defName} · ${steps} inside`;
}

function laneColor(lane) {
  if (lane.kind !== "part") return "#8a8f98";
  return partColor(lane.id);
}

function drawRows(canvas, width) {
  let y = canvas.top;
  for (const row of canvas.scene.rows) {
    if (row.box) drawBox(canvas, row.box, y);
    else if (row.divider) drawDivider(canvas, { text: row.divider, width }, y);
    else if (row.internal) drawInternal(canvas, row.internal, y);
    else drawMessage(canvas, row.message, y);
    y += rowHeight(row);
  }
}

/** A step: a box on its part's lifeline. */
function drawBox(canvas, box, y) {
  const x = laneX(canvas, box.lane);
  const node = box.node;
  const group = svg.el("g", stepAttributes(node), canvas.drawing);
  const rect = {
    x: x - SIZE.BOX_W / 2,
    y,
    width: SIZE.BOX_W,
    height: SIZE.BOX_H,
    fill: partColor(node.part),
    class: "seq-step-box",
  };
  svg.el("rect", rect, group);
  const name = svg.trunc(`${box.number} ${node.step}`, 22);
  svg.el("text", { x, y: y + 13, class: "seq-step-name" }, group, name);
  const detail = svg.trunc(node.actionDef, 26);
  svg.el("text", { x, y: y + 25, class: "seq-step-detail" }, group, detail);
  svg.tip(group, `${node.step} : ${node.actionDef}\nperformed by ${node.part}`);
  listenForStepMenu(group, node.step);
}

/** A step box takes the focus (Tab), so its menu opens by keyboard too. */
function stepAttributes(node) {
  return {
    class: "seq-step seq-performed",
    "data-step": node.step,
    tabindex: 0,
    role: "button",
    "aria-label": `${node.step} : ${node.actionDef}, performed by ${node.part}`,
  };
}

function listenForStepMenu(group, step) {
  const open = (event) => {
    event.preventDefault();
    event.stopPropagation();
    tellStepMenu(group, step);
  };
  group.addEventListener("contextmenu", open);
  group.addEventListener("keydown", (event) => {
    if (isMenuKey(event)) open(event);
  });
}

/** The keyboard's menu key, or Shift+F10. */
function isMenuKey(event) {
  if (event.key === "ContextMenu") return true;
  return event.key === "F10" && event.shiftKey;
}

function tellStepMenu(group, step) {
  const box = group.getBoundingClientRect();
  const place = { x: box.right + 4, y: box.top };
  for (const listener of stepMenuListeners) listener(step, place);
}

function partColor(part) {
  const defName = frames.partDefAt(part);
  return state.KIND_COLORS[model.kindOf(defName)] || "#8a8f98";
}

/** An internal step: a note on its part's lifeline, its text. */
function drawInternal(canvas, internal, y) {
  const x = laneX(canvas, internal.lane);
  const group = svg.el("g", { class: "seq-internal" }, canvas.drawing);
  const note = {
    x: x - SIZE.INTERNAL_W / 2,
    y: y + (SIZE.INTERNAL_ROW - SIZE.INTERNAL_H) / 2,
    width: SIZE.INTERNAL_W,
    height: SIZE.INTERNAL_H,
    rx: 3,
    class: "seq-internal-note",
  };
  svg.el("rect", note, group);
  const place = { x, y: note.y + 13, class: "seq-internal-text" };
  svg.el("text", place, group, svg.trunc(internal.text, 26));
  svg.tip(group, `inside ${internal.lane}: ${internal.text}`);
}

/** "═══ tuneDac waits: Assert on start_tune ═══" across the lifelines. */
function drawDivider(canvas, divider, y) {
  const group = svg.el("g", { class: "seq-divider" }, canvas.drawing);
  const lineY = y + SIZE.DIVIDER_ROW / 2;
  const line = {
    x1: SIZE.LEFT,
    y1: lineY,
    x2: divider.width - SIZE.LEFT,
    y2: lineY,
  };
  svg.el("line", { ...line, class: "seq-divider-line" }, group);
  const place = { x: SIZE.LEFT + 12, y: lineY + 4, class: "seq-divider-text" };
  svg.el("text", place, group, divider.text);
}

/** An item: an arrow between lifelines; ◌ where nothing takes it yet. */
function drawMessage(canvas, message, y) {
  const group = svg.el("g", { class: messageClass(message) }, canvas.drawing);
  const lineY = y + SIZE.MESSAGE_ROW - 8;
  const span = {
    start: laneX(canvas, message.from),
    end: laneX(canvas, message.to),
  };
  const shortened = {
    start: arrowStart(span, message),
    end: arrowEnd(span, message),
  };
  const arrow = { d: arrowPath(shortened, lineY), class: "seq-arrow" };
  svg.el("path", arrow, group);
  const edges = crossedEdges(canvas, message, span);
  const label = { x: labelX(span, edges), y: lineY - 5, class: "seq-label" };
  svg.el("text", label, group, messageLabel(message));
  svg.tip(group, message.tip);
  for (const edge of edges) drawCrossing(group, edge, { span, y: lineY });
  drawAsking(canvas, message, { span, y: lineY });
}

/** ◌ where nothing takes the item yet (its end), or nothing sends it yet (its start). */
function drawAsking(canvas, message, arrow) {
  if (message.open)
    drawOpen(canvas, message, { x: arrow.span.end, y: arrow.y });
  if (message.back)
    drawOpen(canvas, message, { x: arrow.span.start, y: arrow.y });
}

/** A ◌ at the sender: the arrow starts past it. */
function arrowStart(span, message) {
  if (!message.back) return span.start;
  if (span.end > span.start) return span.start + SIZE.OPEN_R + 2;
  return span.start - SIZE.OPEN_R - 2;
}

/** The open frames' edges the arrow crosses: {x, port}. */
function crossedEdges(canvas, message, span) {
  const edges = [];
  for (const crossing of message.crossings || []) {
    const frame = canvas.frames.find((each) => each.frame === crossing.frame);
    if (frame)
      edges.push({
        x: crossingX(frameEdges(frame), crossing, span),
        port: crossing.port,
      });
  }
  return edges;
}

/** A dot on the frame's edge, and the boundary port's name just past it, over the arrow. */
function drawCrossing(group, edge, arrow) {
  const dot = { cx: edge.x, cy: arrow.y, r: 3, class: "seq-crossing" };
  svg.el("circle", dot, group);
  const rightward = arrow.span.end >= arrow.span.start;
  const name = {
    x: rightward ? edge.x + 5 : edge.x - 5,
    y: arrow.y - 5,
    class: `seq-crossing-port seq-crossing-${rightward ? "right" : "left"}`,
  };
  svg.el("text", name, group, edge.port);
}

/** Into a frame, the arrow crosses the edge it comes from; out of it, the edge it goes to. */
function crossingX(edges, crossing, span) {
  const rightward = span.end >= span.start;
  if (crossing.inward === rightward) return edges.left;
  return edges.right;
}

function messageClass(message) {
  if (message.unwired) return "seq-message seq-missing";
  return "seq-message seq-wired";
}

function arrowEnd(span, message) {
  if (!message.open) return span.end;
  return openEnd(span);
}

/** The arrow stops short of the ◌. */
function openEnd(span) {
  if (span.end > span.start) return span.end - SIZE.OPEN_R - 2;
  return span.end + SIZE.OPEN_R + 2;
}

/** The item's name: mid-arrow; before the first frame edge when it crosses one. */
function labelX(span, edges) {
  if (span.start === span.end) return span.start + SIZE.SELF_LOOP + 40;
  if (edges.length) return (span.start + edges[0].x) / 2;
  return (span.start + span.end) / 2;
}

function arrowPath(span, y) {
  if (span.start !== span.end) return `M${span.start},${y} H${span.end}`;
  const out = span.start + SIZE.SELF_LOOP;
  return `M${span.start},${y - 8} H${out} V${y} H${span.start}`;
}

function messageLabel(message) {
  if (message.unwired) return `${message.label}  ⚠ no wire`;
  return message.label;
}

/** ◌: click, right-click or Enter for what the part can do with it. */
function drawOpen(canvas, message, place) {
  const circle = openCircle(canvas, place);
  const what = openText(message);
  circle.setAttribute("aria-label", what);
  svg.tip(circle, `${what} (click)`);
  listenForPick(circle, message);
  if (message.pending && menuOnNextDraw) {
    menuOnNextDraw = false;
    setTimeout(() => tellPick(message, circle));
  }
}

function openText(message) {
  if (message.closedFrame)
    return `${message.closedFrame}: open it to follow ${message.label} inside`;
  if (message.back)
    return `${message.back.part}: what it does that sends ${message.label} to ${message.back.step}`;
  return `${message.open.at.part}: what it does with ${message.label}`;
}

function openCircle(canvas, place) {
  const attributes = { cx: place.x, cy: place.y, r: SIZE.OPEN_R };
  attributes.class = "seq-open";
  attributes.tabindex = 0;
  const circle = svg.el("circle", attributes, canvas.drawing);
  circle.setAttribute("role", "button");
  return circle;
}

function listenForPick(circle, message) {
  const pick = (event) => {
    event.preventDefault();
    event.stopPropagation();
    tellPick(message, circle);
  };
  circle.addEventListener("click", pick);
  circle.addEventListener("contextmenu", pick);
  circle.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") pick(event);
  });
}

/** The walk's menu at ◌; at a closed frame, the menu that opens it. */
function tellPick(message, circle) {
  const box = circle.getBoundingClientRect();
  const place = { x: box.right + 4, y: box.top };
  if (message.closedFrame) {
    const way = message.back ? "follow it back" : "follow it inside";
    openFrameMenu({ frame: message.closedFrame, way }, place);
    return;
  }
  if (message.back) {
    for (const listener of backListeners) listener(message.back, place);
    return;
  }
  for (const listener of pickListeners) listener(message.open, place);
}

/**
 * "Open A ▸ (follow it inside)": what arrives goes into a part with parts of
 * its own; "(follow it back)": what a step waits for comes from inside one.
 */
function openFrameMenu(asked, place) {
  const frame = asked.frame;
  const entries = [
    { head: `${frame} : ${frames.partDefAt(frame)}` },
    {
      label: `Open ${ownName(frame)} ▸ (${asked.way})`,
      act: () => {
        frames.openFrame(frame);
        tellFrameChange();
      },
    },
  ];
  setTimeout(() => menus.menu(place.x, place.y, entries));
}

/** A part path's last name: "TIMING.TIMER" → "TIMER". */
function ownName(path) {
  return path.split(".").at(-1);
}

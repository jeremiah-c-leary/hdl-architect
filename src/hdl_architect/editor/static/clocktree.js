// HA 2: the clock tree and reset tree windows (like HA 1's Chain diagram),
// opened from the Clocks & resets banner. Read-only: clocks and resets are
// assigned on the sheets.
//
//   ps_ref_clk ─▶ ┌ PS ────────┐
//                 │ sys_clk_100 ├──▶ timestamp
//                 │             ├──▶ ┌ ▼ EXTERNAL_SENSOR_SUBSYSTEM ─────┐
//                 │             │    │ clk ──▶ SENSOR_XBAR             │
//                 │             │    │     ──▶ ▶ IMU_CONTROL_SUBSYSTEM │
//                 └─────────────┘    └──────────────────────────────────┘
//
// A subsystem opens in place (▶) to show how the clocks it gets reach the
// parts inside it, and closes again (▼): the user, 2026-12-02, in place of
// "flatten hierarchy". clocktreegraph.js builds each level, clocktreelayout.js
// places it; this file draws it and its lines. That is the [View] "By
// subsystem"; "Flat" is clocktreeflat.js's (the SDD's picture, drawn again here).
import * as graphs from "./clocktreegraph.js";
import * as flat from "./clocktreeflat.js";
import * as layouts from "./clocktreelayout.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

/** The window's state; `opened`: each sheet's opened subsystem paths. */
export const TREE = {
  open: false,
  mode: "clock",
  sysref: true,
  opened: new Map(),
  view: "subsystem",
};

const MARGIN = { x: 20, y: 30 };
const INPUT_FILL = "#e9edf3";
const OUTPUT_FILL = "#f3ede9";
const FRAME_FILL = "#ffffff";
const NO_SOURCE_COLOR = "#9ca3af";
const NAME_CHARACTER = 8.8; // a bold name's character, about, in pixels
const TYPE_CHARACTER = 7; // a type's

// ------------------------------------------------------------------ the window

export function openClockTree(mode) {
  TREE.open = true;
  TREE.mode = mode || "clock";
  svg.$("clockTree").hidden = false;
  renderClockTree();
}

export function closeClockTree() {
  TREE.open = false;
  svg.$("clockTree").hidden = true;
}

/** Open a closed subsystem, or close an opened one, on the open sheet. */
export function toggleSubsystem(path) {
  const opened = openedOf(state.editor.sheet);
  if (opened.has(path)) closeWithInside(opened, path);
  else opened.add(path);
  renderClockTree();
}

/** Closing a subsystem closes those inside it too. */
function closeWithInside(opened, path) {
  for (const other of [...opened])
    if (other === path || other.startsWith(path + "/")) opened.delete(other);
}

function openedOf(sheet) {
  if (!TREE.opened.has(sheet)) TREE.opened.set(sheet, new Set());
  return TREE.opened.get(sheet);
}

function kindsShown() {
  if (TREE.mode === "reset") return new Set(["reset"]);
  if (TREE.sysref) return new Set(["clock", "sysref"]);
  return new Set(["clock"]);
}

/** Draw the open sheet's tree again, in the [View] chosen. */
export function renderClockTree() {
  const sheet = state.editor.sheet;
  const canvas = svg.$("ctSvg");
  canvas.innerHTML = "";
  if (!sheet || !model.partDef(sheet)) return;
  showTitle(sheet);
  if (TREE.view === "flat") renderFlatView(canvas, sheet);
  else renderBySubsystem(canvas, sheet);
}

function renderFlatView(canvas, sheet) {
  if (!flat.renderFlat(canvas, sheet, TREE.mode)) {
    canvas.removeAttribute("viewBox");
    drawNothing(canvas);
  }
}

function renderBySubsystem(canvas, sheet) {
  canvas.removeAttribute("viewBox");
  const graph = graphs.buildGraph(sheet, kindsShown(), openedOf(sheet));
  if (!graph.nodes.length) {
    drawNothing(canvas);
    return;
  }
  const layout = layouts.layoutGraph(graph, TREE.mode);
  canvas.setAttribute("width", layout.width + 2 * MARGIN.x + layouts.SIZE.GAP);
  canvas.setAttribute("height", Math.max(200, layout.height + 2 * MARGIN.y));
  const group = levelGroup(canvas, MARGIN);
  drawLevel(group, { graph, layout, palette: newPalette() });
}

function showTitle(sheet) {
  const what = TREE.mode === "reset" ? "Reset" : "Clock";
  svg.$("ctTitle").textContent = `${what} tree: ${sheet}`;
  svg.$("ctSysrefL").hidden = TREE.mode === "reset" || TREE.view === "flat";
}

function drawNothing(canvas) {
  const what = TREE.mode === "reset" ? "resets" : "clocks";
  svg.el("text", { x: 20, y: 40 }, canvas, `No ${what} on this sheet yet.`);
}

function levelGroup(parent, offset) {
  const transform = `translate(${offset.x},${offset.y})`;
  return svg.el("g", { transform }, parent);
}

// ------------------------------------------------------------------ colours

/** One colour per source, across levels; a frame's inputs take the colour coming in. */
function newPalette() {
  return { shared: { keys: new Map() }, path: "", entering: new Map() };
}

function colorOf(palette, from) {
  if (from.node === `in:${from.port}` && palette.entering.has(from.port))
    return palette.entering.get(from.port);
  const key = `${palette.path}|${from.node}|${from.port}`;
  const keys = palette.shared.keys;
  if (!keys.has(key))
    keys.set(key, nets.NET_COLORS[keys.size % nets.NET_COLORS.length]);
  return keys.get(key);
}

/** The palette inside a frame: its inputs coloured like what feeds them outside. */
function framePalette(palette, frame) {
  const entering = new Map();
  const enteringFreq = new Map();
  for (const [port, source] of frame.ins) {
    entering.set(port, source ? colorOf(palette, source) : NO_SOURCE_COLOR);
    enteringFreq.set(port, source ? source.freq : null);
  }
  return { shared: palette.shared, path: frame.path, entering, enteringFreq };
}

// ------------------------------------------------------------------ a level

/** A level's lines, then its boxes over them; an opened subsystem draws its own level inside. */
function drawLevel(group, level) {
  const router = {
    layout: level.layout,
    lanes: new Map(),
    laneCount: new Map(),
    usedY: [],
  };
  for (const edge of level.graph.edges)
    drawEdge(group, level, { edge, router });
  for (const node of level.graph.nodes) drawNode(group, level, node);
}

function drawNode(group, level, node) {
  const place = level.layout.place.get(node.id);
  if (node.atFrameEdge) drawFrameEdge(group, level, { node, place });
  else if (node.kind === "frame") drawFrame(group, level, { node, place });
  else drawBox(group, node, place);
}

// ------------------------------------------------------------------ a frame's inputs and outputs

/**
 * Inside an opened subsystem, a clock coming in (or going out) is a line from
 * the frame's edge to the parts, its name above and its frequency under
 * (the user, 2026-12-03), not a box.
 */
function drawFrameEdge(group, level, edgePort) {
  const { node, place } = edgePort;
  const y = place.y + layouts.portOffset(node, "out", node.label);
  const line = frameEdgeLine(level, edgePort);
  const path = `M${line.start},${y} H${line.end}`;
  const drawn = svg.el("path", { d: path, class: edgeClass(line) }, group);
  drawn.style.stroke = line.color;
  drawFrameEdgeLabels(group, { line, y, texts: [node.label, line.frequency] });
}

/** {start, end, color, cat, frequency, anchorX, anchor}: input from the left edge, output to the right. */
function frameEdgeLine(level, edgePort) {
  const { node, place } = edgePort;
  if (node.kind === "input") return incomingLine(level, node, place);
  return outgoingLine(level, node, place);
}

function incomingLine(level, node, place) {
  const start = -layouts.SIZE.PAD;
  const [info] = node.outs.values();
  const color = level.palette.entering.get(node.label) || NO_SOURCE_COLOR;
  const freq = level.palette.enteringFreq.get(node.label) || null;
  const frequency = freq ? nets.fmtHz(freq) : "";
  const labelAt = { anchorX: start + 6, anchor: "start" };
  return {
    start,
    end: place.x + place.w,
    color,
    cat: info.cat,
    frequency,
    ...labelAt,
  };
}

function outgoingLine(level, node, place) {
  const end = level.layout.width + layouts.SIZE.PAD;
  const [source] = node.ins.values();
  const color = source ? colorOf(level.palette, source) : NO_SOURCE_COLOR;
  const frequency = source && source.freq ? nets.fmtHz(source.freq) : "";
  const labelAt = { anchorX: end - 6, anchor: "end" };
  return {
    start: place.x,
    end,
    color,
    cat: source ? source.cat : "clock",
    frequency,
    ...labelAt,
  };
}

function drawFrameEdgeLabels(group, labels) {
  const { line, y, texts } = labels;
  const [name, frequency] = texts;
  const placed = { x: line.anchorX, "text-anchor": line.anchor };
  const nameAttributes = { ...placed, y: y - 5, class: "ct-edge-label" };
  svg.el("text", nameAttributes, group, name);
  if (!frequency) return;
  const frequencyClass = "ct-edge-label ct-frequency";
  svg.el(
    "text",
    { ...placed, y: y + 13, class: frequencyClass },
    group,
    frequency,
  );
}

// ------------------------------------------------------------------ boxes

function drawBox(group, node, place) {
  const rect = svg.el("rect", boxAttributes(place, "ct-node"), group);
  rect.style.fill = boxFill(node);
  svg.tip(rect, boxTip(node));
  const onKind = graphs.isPart(node) ? " on-kind" : "";
  drawTitle(group, { node, place, onKind });
  drawPortLabels(group, { node, place, onKind });
  if (node.kind === "sub") makeToggle(rect, node);
}

function boxAttributes(place, className) {
  return {
    x: place.x,
    y: place.y,
    width: place.w,
    height: place.h,
    rx: 4,
    class: className,
  };
}

function boxFill(node) {
  if (node.kind === "input") return INPUT_FILL;
  if (node.kind === "output") return OUTPUT_FILL;
  return kindColor(node);
}

function kindColor(node) {
  return state.KIND_COLORS[model.kindOf(node.defName)] || "#6b7280";
}

function boxTip(node) {
  if (node.kind === "sub")
    return `${node.label} : ${node.defName}\nClick to open it here.`;
  if (graphs.isPart(node)) return `${node.label} : ${node.defName}`;
  return `${node.label} (${typeLine(node)})`;
}

/** The name, and under it the type: centred at the top of the box. */
function drawTitle(group, box) {
  const { node, place, onKind } = box;
  const name = centredText(place, 16, "comp-name" + onKind);
  svg.el(
    "text",
    name,
    group,
    svg.trunc(titleText(node), charactersIn(place.w, NAME_CHARACTER)),
  );
  const type = centredText(place, 29, "comp-type" + onKind);
  svg.el(
    "text",
    type,
    group,
    svg.trunc(typeLine(node), charactersIn(place.w, TYPE_CHARACTER)),
  );
}

function centredText(place, below, className) {
  const middle = place.x + place.w / 2;
  return {
    x: middle,
    y: place.y + below,
    "text-anchor": "middle",
    class: className,
  };
}

/** How many characters of that width fit across the box, with a margin. */
function charactersIn(width, characterWidth) {
  return Math.floor((width - 16) / characterWidth);
}

function titleText(node) {
  if (node.kind === "sub") return `▶ ${node.label}`;
  if (node.kind === "frame") return `▼ ${node.label}`;
  return node.label;
}

/** "clock · 100 MHz" for an input; "leaves the sheet"; a part's def. */
function typeLine(node) {
  if (node.kind === "output") return "leaves the sheet";
  if (node.kind === "input") return inputLine(node);
  if (node.outs.size && node.kind !== "frame")
    return `${node.defName} · generator`;
  return node.defName;
}

function inputLine(node) {
  const [info] = node.outs.values();
  if (!info) return "";
  if (!info.freq) return info.cat;
  return `${info.cat} · ${nets.fmtHz(info.freq)}`;
}

function drawPortLabels(group, box) {
  const { node, place, onKind } = box;
  for (const port of node.ins.keys()) {
    const y = place.y + layouts.portOffset(node, "in", port) + 4;
    const label = { x: place.x + 6, y, class: "port-label" + onKind };
    svg.el("text", label, group, svg.trunc(port, 14));
  }
  if (node.kind === "input") return;
  for (const [port, info] of node.outs)
    drawOutputLabel(group, box, { port, info });
}

function drawOutputLabel(group, box, output) {
  const { node, place, onKind } = box;
  const y = place.y + layouts.portOffset(node, "out", output.port) + 4;
  const anchor = { x: place.x + place.w - 6, y, "text-anchor": "end" };
  const text = output.info.freq
    ? `${output.port} ${nets.fmtHz(output.info.freq)}`
    : output.port;
  svg.el(
    "text",
    { ...anchor, class: "port-label" + onKind },
    group,
    svg.trunc(text, 18),
  );
}

function makeToggle(element, node) {
  element.classList.add("ct-toggle");
  element.onclick = () => toggleSubsystem(node.path);
}

// ------------------------------------------------------------------ an opened subsystem

/** A frame in its kind's colour, ▼ and its name on top, its own level inside. */
function drawFrame(group, level, frame) {
  const { node, place } = frame;
  const rect = svg.el("rect", boxAttributes(place, "ct-frame"), group);
  rect.style.fill = FRAME_FILL;
  rect.style.stroke = kindColor(node);
  drawTitle(group, { node, place, onKind: "" });
  const head = svg.el("rect", headAttributes(place), group);
  svg.tip(head, `${node.label} : ${node.defName}\nClick to close it.`);
  makeToggle(head, node);
  const inside = {
    x: place.x + layouts.SIZE.PAD,
    y: place.y + layouts.SIZE.HEAD,
  };
  const palette = framePalette(level.palette, node);
  drawLevel(levelGroup(group, inside), {
    graph: node.inner,
    layout: node.layout,
    palette,
  });
}

/** The frame's title strip: the place to click to close it. */
function headAttributes(place) {
  const size = { width: place.w, height: layouts.SIZE.HEAD };
  return { x: place.x, y: place.y, ...size, class: "ct-head" };
}

// ------------------------------------------------------------------ lines

/**
 * Every line runs in the gaps between columns, never behind a box. In a gap
 * each source gets its own vertical lane; a line that skips columns crosses
 * them at a height that is free in every one of them.
 */
function drawEdge(group, level, routed) {
  const { edge, router } = routed;
  const ends = edgeEnds(level, edge);
  if (!ends) return;
  const color = colorOf(level.palette, edge.from);
  const key = `${edge.from.node}|${edge.from.port}`;
  const path = svg.el(
    "path",
    { d: edgePath(router, ends, key), class: edgeClass(edge) },
    group,
  );
  path.style.stroke = color;
  svg.tip(path, edgeTip(edge));
  const target = level.graph.byId.get(edge.to.node);
  if (!target.atFrameEdge) drawArrowHead(group, ends, color); // it goes on to the edge
}

/** Where the line starts and ends, and the columns it runs between. */
function edgeEnds(level, edge) {
  const { graph, layout } = level;
  const from = layout.place.get(edge.from.node);
  const target = layout.place.get(edge.to.node);
  if (!from || !target) return null;
  const fromNode = graph.byId.get(edge.from.node);
  const toNode = graph.byId.get(edge.to.node);
  return {
    x1: from.x + from.w,
    y1: from.y + layouts.portOffset(fromNode, "out", edge.from.port),
    x2: target.x,
    y2: target.y + layouts.portOffset(toNode, "in", edge.to.port),
    fromColumn: layout.column.get(edge.from.node),
    toColumn: layout.column.get(edge.to.node),
  };
}

function edgePath(router, ends, key) {
  const { x1, y1, x2, y2, fromColumn, toColumn } = ends;
  const start = `M${x1},${y1} H${lane(router, fromColumn, key)}`;
  if (toColumn === fromColumn + 1) return `${start} V${y2} H${x2}`;
  if (toColumn > fromColumn + 1) {
    const crossing = freeY(router, {
      first: fromColumn + 1,
      last: toColumn - 1,
      want: y2,
    });
    return `${start} V${crossing} H${lane(router, toColumn - 1, key)} V${y2} H${x2}`;
  }
  return loopPath(router, ends);
}

/** Backwards (a loop): round the bottom. */
function loopPath(router, ends) {
  const { x1, y1, x2, y2 } = ends;
  const bottom = router.layout.height + 16;
  return `M${x1},${y1} H${x1 + 10} V${bottom} H${x2 - 10} V${y2} H${x2}`;
}

/** The source's own vertical lane in the gap after a column. */
function lane(router, column, key) {
  const laneKey = `${column}|${key}`;
  if (!router.lanes.has(laneKey)) {
    const count = router.laneCount.get(column) || 0;
    router.laneCount.set(column, count + 1);
    const gapStart =
      router.layout.columnX[column] + router.layout.columnWidth[column];
    const inGap = (count * 9) % (layouts.SIZE.GAP - 28);
    router.lanes.set(laneKey, gapStart + 14 + inGap);
  }
  return router.lanes.get(laneKey);
}

/** A height free of boxes in the columns from first to last, near `want`. */
function freeY(router, span) {
  const boxes = boxesIn(router.layout, span);
  const blocked = (y) =>
    boxes.some((box) => y > box.y - 5 && y < box.y + box.h + 5);
  const candidates = [
    span.want,
    ...boxes.flatMap((box) => [box.y - 9, box.y + box.h + 9]),
  ];
  const usable = candidates.filter((y) => y > -20 && !blocked(y));
  usable.sort(
    (first, second) =>
      Math.abs(first - span.want) - Math.abs(second - span.want),
  );
  const y = usable.length ? usable[0] : router.layout.height + 14;
  return apartFromOthers(router, y, blocked);
}

function boxesIn(layout, span) {
  const inSpan = ([id]) => {
    const column = layout.column.get(id);
    return column >= span.first && column <= span.last;
  };
  return [...layout.place.entries()].filter(inSpan).map(([, place]) => place);
}

/** Keep crossing lines a few pixels apart. */
function apartFromOthers(router, start, blocked) {
  let y = start;
  for (let tries = 0; tries < 6 && isTaken(router, y); tries++) {
    const moved = [y + 5, y - 5].find((other) => !blocked(other));
    if (moved === undefined) break;
    y = moved;
  }
  router.usedY.push(y);
  return y;
}

function isTaken(router, y) {
  return router.usedY.some((used) => Math.abs(used - y) < 4);
}

function edgeClass(edge) {
  if (edge.cat === "reset") return "ct-edge reset";
  if (edge.cat === "sysref") return "ct-edge sysref";
  return "ct-edge";
}

function edgeTip(edge) {
  const frequency = edge.freq ? ` · ${nets.fmtHz(edge.freq)}` : "";
  return `${edge.name}${frequency} (${edge.cat})`;
}

function drawArrowHead(group, ends, color) {
  const { x2, y2 } = ends;
  const head = `M${x2 - 6},${y2 - 4} L${x2},${y2} L${x2 - 6},${y2 + 4}`;
  const arrow = svg.el("path", { d: head }, group);
  arrow.style.cssText = `stroke:${color};fill:none;stroke-width:1.5`;
}

// ------------------------------------------------------------------ the controls

svg.$("ctClose").onclick = closeClockTree;
svg.$("ctView").value = TREE.view;
svg.$("ctView").onchange = () => {
  TREE.view = svg.$("ctView").value;
  renderClockTree();
};
svg.$("ctSysref").checked = TREE.sysref;
svg.$("ctSysref").onchange = () => {
  TREE.sysref = svg.$("ctSysref").checked;
  renderClockTree();
};
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && TREE.open) closeClockTree();
});

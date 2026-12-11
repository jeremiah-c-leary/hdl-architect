// HA 2: one crossing, drawn (the CDC window's [Crossings] tab; the user,
// 2026-12-11): the FPGA as a box, each subsystem on the way as a box inside
// it, and the parts that matter as boxes inside those: the launch part, the
// capture part, and the parts their clocks come from. Lines run unbroken
// from port to port across the boxes' edges:
//
//   ┌ DroneControlFPGA ───────────────────────────────────────────┐
//   │ ┌ PS ─────────────┐   ┌ EXTERNAL_SENSOR_SUBSYSTEM ─────────┐ │
//   │ │ sys_clk_100mhz ●├───┼──────────────────▶ clk ┌ GNSS_CTRL ┐│ │
//   │ └─────────────────┘   │                         │           ││ │
//  GNSS_PPS ●────────────────┼─────────────▶ GNSS_PPS └───────────┘│ │
//   │                       └────────────────────────────────────┘ │
//   └─────────────────────────────────────────────────────────────┘
//
// Data in red, the launch clock in blue, the capture clock in green. A
// ClockDomainCrossing part is marked ▣. Inputs on a box's left, outputs on
// its right.
import * as svg from "./svg.js";
import * as synchronous from "./synchronous.js";
import * as model from "./model.js";

const LEAF_WIDTH = 150;
const LEAF_HEAD = 24;
const PORT_STEP = 18;
const PAD = 14;
const HEAD = 22;
const GAP = 56;
const CHARACTER = 7;
/** How far before its target each kind of line turns. */
const TURN_BEFORE = { data: 14, captureClock: 26, launchClock: 38 };
const COLORS = {
  data: "#d62728",
  launchClock: "#1f77b4",
  captureClock: "#2ca02c",
};

// ------------------------------------------------------------------ the boxes

/** The drawing of `crossing` in FPGA `top`: an <svg>. */
export function crossingDrawing(top, crossing) {
  const tree = boxTree(top, crossing);
  measure(tree.root);
  tree.root.height += pinLaneHeight(tree.pins);
  tree.margin = pinMargin(tree.pins);
  place(tree.root, { x: tree.margin, y: 10 });
  const drawing = svg.el("svg", { class: "cdc-drawing" });
  const size = drawingSize(tree);
  drawing.setAttribute("width", size.width);
  drawing.setAttribute("height", size.height);
  drawBox(drawing, tree.root);
  for (const line of linesOf(tree, crossing)) drawLine(drawing, line, size);
  return drawing;
}

/**
 * The boxes: {root, leaves, pins}. Each leaf part's box keeps the ports it
 * draws ({name, side, role}); `pins` the FPGA's pins it draws.
 */
function boxTree(top, crossing) {
  const root = {
    name: top,
    defName: top,
    children: [],
    ports: [],
    isLeaf: false,
  };
  const tree = { root, pins: [] };
  for (const step of stepsOf(crossing)) addStep(tree, step);
  return tree;
}

/** What to draw: each end, then each clock's source, in drawing order. */
function stepsOf(crossing) {
  const steps = [];
  for (const [end, role] of [
    [crossing.launch, "launchClock"],
    [crossing.capture, "captureClock"],
  ]) {
    const source = clockSourceStep(end, role);
    if (source) steps.push(source);
  }
  steps.push(dataStep(crossing.launch, "right"));
  steps.push(dataStep(crossing.capture, "left"));
  for (const [end, role] of [
    [crossing.launch, "launchClock"],
    [crossing.capture, "captureClock"],
  ]) {
    const input = clockInputStep(end, role);
    if (input) steps.push(input);
  }
  return steps;
}

function dataStep(end, side) {
  const pinSide = side === "right" ? "left" : "right";
  return {
    chain: end.chain,
    port: end.port.name,
    side: end.isPin ? pinSide : side,
    role: `data-${side}`,
  };
}

/** Where the clock comes from: a part's clock output (right), or a clock pin (left). */
function clockSourceStep(end, role) {
  if (end.clock.kind !== "sync") return null;
  const names = end.clock.path.split(".");
  const port = names.pop();
  return {
    chain: names,
    port,
    side: names.length ? "right" : "left",
    role: `${role}-from`,
  };
}

/** The clock port of the end's part (none for a pin). */
function clockInputStep(end, role) {
  if (end.isPin || end.clock.kind !== "sync") return null;
  const name = clockPortName(end);
  if (!name) return null;
  const sameAsSource = [...end.chain, name].join(".") === end.clock.path;
  const side = sameAsSource ? "right" : "left";
  return { chain: end.chain, port: name, side, role: `${role}-to` };
}

function clockPortName(end) {
  return synchronous.synchronousTo(end.port) || pairedName(end.port);
}

function pairedName(port) {
  return (port.redefines && port.redefines.clock_port) || null;
}

function addStep(tree, step) {
  if (!step.chain.length) {
    addPort(tree.pins, step);
    return;
  }
  const box = boxAt(tree.root, step.chain);
  box.isLeaf = true;
  addPort(box.ports, step);
}

function addPort(ports, step) {
  const found = ports.find(
    (each) => each.name === step.port && each.side === step.side,
  );
  if (found) found.roles.push(step.role);
  else ports.push({ name: step.port, side: step.side, roles: [step.role] });
}

/** The box of the part at `chain`, made (with the boxes around it) if new. */
function boxAt(root, chain) {
  let box = root;
  for (const name of chain) box = childBox(box, name);
  return box;
}

function childBox(box, name) {
  let child = box.children.find((each) => each.name === name);
  if (child) return child;
  const defName = model.partType(box.defName, name);
  child = { name, defName, children: [], ports: [], isLeaf: false };
  box.children.push(child);
  return child;
}

// ------------------------------------------------------------------ sizes and places

function measure(box) {
  if (box.isLeaf && !box.children.length) {
    measureLeaf(box);
    return;
  }
  for (const child of box.children) measure(child);
  const widths = box.children.map((child) => child.width);
  const heights = box.children.map((child) => child.height);
  const inner = widths.reduce((sum, width) => sum + width, 0);
  box.width = Math.max(
    inner + GAP * (box.children.length - 1) + 2 * PAD + 2 * GAP,
    titleWidth(box),
  );
  box.height = HEAD + Math.max(0, ...heights) + 2 * PAD;
}

function measureLeaf(box) {
  const rows = Math.max(sideCount(box, "left"), sideCount(box, "right"), 1);
  box.width = Math.max(LEAF_WIDTH, titleWidth(box), portsWidth(box));
  box.height = LEAF_HEAD + rows * PORT_STEP + 6;
}

function sideCount(box, side) {
  return box.ports.filter((port) => port.side === side).length;
}

/** Room for its title (and the ▣ a crossing part has). */
function titleWidth(box) {
  return (titleOf(box).length + 2) * CHARACTER + 24;
}

/** Room for its port names, left and right, side by side. */
function portsWidth(box) {
  const longest = (side) =>
    Math.max(
      0,
      ...box.ports
        .filter((port) => port.side === side)
        .map((port) => port.name.length),
    );
  return (longest("left") + longest("right")) * CHARACTER + 40;
}

function titleOf(box) {
  return box.name === box.defName ? box.name : `${box.name} : ${box.defName}`;
}

function place(box, corner) {
  box.x = corner.x;
  box.y = corner.y;
  let left = corner.x + PAD + GAP;
  for (const child of box.children) {
    place(child, { x: left, y: corner.y + HEAD + PAD });
    left += child.width + GAP;
  }
}

/** Room outside the FPGA's box for the longest pin name. */
function pinMargin(pins) {
  const longest = Math.max(0, ...pins.map((pin) => pin.name.length));
  return GAP + 16 + longest * CHARACTER;
}

function drawingSize(tree) {
  const root = tree.root;
  return {
    width: root.x + root.width + tree.margin,
    height: root.y + root.height + 40,
  };
}

// ------------------------------------------------------------------ drawing

function drawBox(drawing, box) {
  const kind = box.isLeaf ? "cdc-leaf" : "cdc-sheet";
  drawFrame(drawing, box, kind);
  for (const child of box.children) drawBox(drawing, child);
  if (box.isLeaf) drawPortNames(drawing, box);
}

function drawFrame(drawing, box, kind) {
  const isCrossing = box.isLeaf && synchronous.isCrossing(box.defName);
  const frame = { x: box.x, y: box.y, width: box.width, height: box.height };
  svg.el("rect", { ...frame, rx: 4, class: kind }, drawing);
  const title = isCrossing ? `▣ ${titleOf(box)}` : titleOf(box);
  svg.el(
    "text",
    { x: box.x + 8, y: box.y + 15, class: `${kind}-title` },
    drawing,
    title,
  );
}

function drawPortNames(drawing, box) {
  for (const port of box.ports) {
    const point = portPoint(box, port);
    const right = port.side === "right";
    const x = right ? point.x - 6 : point.x + 6;
    const anchor = right ? "end" : "start";
    svg.el(
      "text",
      { x, y: point.y + 4, "text-anchor": anchor, class: "cdc-port" },
      drawing,
      port.name,
    );
    svg.el(
      "circle",
      { cx: point.x, cy: point.y, r: 3, class: "cdc-port-dot" },
      drawing,
    );
  }
}

function portPoint(box, port) {
  const onSide = box.ports.filter((each) => each.side === port.side);
  const row = onSide.indexOf(port);
  const x = port.side === "right" ? box.x + box.width : box.x;
  return { x, y: box.y + LEAF_HEAD + row * PORT_STEP + PORT_STEP / 2 };
}

/** The pins' lines run in a lane below the parts, one row each. */
function pinLaneHeight(pins) {
  return pins.length * PORT_STEP + PAD;
}

function pinPoint(root, pins, pin) {
  const row = pins.indexOf(pin);
  const x = pin.side === "right" ? root.x + root.width : root.x;
  const laneTop = root.y + root.height - pinLaneHeight(pins);
  return { x, y: laneTop + row * PORT_STEP + PORT_STEP / 2 };
}

// ------------------------------------------------------------------ lines

/** {from, target, kind}: data, then each clock, port to port. */
function linesOf(tree, crossing) {
  const points = pointsByRole(tree);
  const lines = [
    { from: points["data-right"], target: points["data-left"], kind: "data" },
  ];
  for (const role of ["launchClock", "captureClock"]) {
    const from = points[`${role}-from`];
    const target = points[`${role}-to`] || dataPointFor(points, crossing, role);
    if (from && target) lines.push({ from, target, kind: role });
  }
  return lines.filter((line) => line.from && line.target);
}

/** A pin's clock has no clock port: its line ends at the pin itself. */
function dataPointFor(points, crossing, role) {
  const end = role === "launchClock" ? crossing.launch : crossing.capture;
  if (!end.isPin) return null;
  return role === "launchClock" ? points["data-right"] : points["data-left"];
}

function pointsByRole(tree) {
  const points = {};
  const visit = (box) => {
    for (const port of box.ports) {
      for (const role of port.roles)
        points[role] = { ...portPoint(box, port), side: port.side };
    }
    box.children.forEach(visit);
  };
  visit(tree.root);
  for (const pin of tree.pins) {
    const point = pinPoint(tree.root, tree.pins, pin);
    for (const role of pin.roles)
      points[role] = { ...point, side: pin.side, pin: pin.name };
  }
  return points;
}

function drawLine(drawing, line, size) {
  const from = outward(line.from);
  const target = outward(line.target);
  const turn = target.x - TURN_BEFORE[line.kind];
  const path = routeOf(from, { ...target, turn }, size);
  svg.el(
    "path",
    {
      d: path,
      class: `cdc-line cdc-line-${line.kind}`,
      stroke: COLORS[line.kind],
    },
    drawing,
  );
  for (const end of [line.from, line.target])
    if (end.pin) drawPin(drawing, end);
}

/** A pin's line starts outside the FPGA's box, where its name is. */
function outward(point) {
  if (!point.pin) return point;
  const shift = point.side === "left" ? -GAP : GAP;
  return { ...point, x: point.x + shift, inner: point.x };
}

function drawPin(drawing, point) {
  const outside = point.side === "left" ? point.x - GAP : point.x + GAP;
  const x = point.side === "left" ? outside - 6 : outside + 6;
  const anchor = point.side === "left" ? "end" : "start";
  svg.el(
    "text",
    { x, y: point.y + 4, "text-anchor": anchor, class: "cdc-pin" },
    drawing,
    point.pin,
  );
  svg.el(
    "circle",
    { cx: outside, cy: point.y, r: 3, class: "cdc-port-dot" },
    drawing,
  );
}

/**
 * Right-angled: across, then up or down just before the target (each kind
 * of line at its own distance, so they do not overlap), then in; round
 * below everything when it must go back.
 */
function routeOf(from, target, size) {
  const startX = from.x;
  const endX = target.x;
  if (target.turn > startX + 4) {
    return `M${startX},${from.y} H${target.turn} V${target.y} H${endX}`;
  }
  const below = size.height - 20;
  return `M${startX},${from.y} H${startX + 14} V${below} H${endX - 14} V${target.y} H${endX}`;
}

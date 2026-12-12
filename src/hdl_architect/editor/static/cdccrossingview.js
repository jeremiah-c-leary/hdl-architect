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
//
// A line goes into and out of a box only through its left or right side,
// and never leaves the smallest box that holds both its ends (the user,
// 2026-12-11): it turns in the gap before the outermost box it enters; a
// line that must go back, or would cut through another box, runs in a lane
// at the bottom of that smallest box.
//
// A crossing into a CDC part's asynchronous data port (a 2DFF) also draws
// what it synchronizes to: its clock, its outputs and the parts that read
// them, the dashed arrow from the input to its outputs (the user,
// 2026-12-11; not for a reset synchronizer: the reset tree shows that).
//
// A crossing inside a ClockDomainCrossing part (the user, 2026-12-11) draws
// the clocks' sources, the parts that feed its inputs, the part itself and
// the parts that read its outputs, left to right; inside the part a dashed
// arrow runs from its inputs to its outputs: the crossing itself.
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
/** How far before the box it enters each kind of line turns. */
const TURN_BEFORE = { data: 14, captureClock: 26, launchClock: 38 };
/** How far past the box it leaves each kind of line turns down to its lane. */
const EXIT_AFTER = { data: 8, captureClock: 14, launchClock: 20 };
/** A box's lanes, below its children: each kind of line in its own. */
const LANE_BELOW = { data: 10, captureClock: 18, launchClock: 26 };
const LANE_ROOM = 28;
/** Room inside a CDC part's box for the dashed arrow. */
const INSIDE_ROOM = 90;
const COLORS = {
  data: "#d62728",
  launchClock: "#1f77b4",
  captureClock: "#2ca02c",
};

// ------------------------------------------------------------------ the boxes

/** The drawing of `crossing` in FPGA `top`: an <svg>. */
export function crossingDrawing(top, crossing) {
  const tree = placedTree(top, crossing);
  const routes = routedLines(tree, crossing);
  const drawing = svg.el("svg", { class: "cdc-drawing" });
  const size = drawingSize(tree);
  drawing.setAttribute("width", size.width);
  drawing.setAttribute("height", size.height);
  drawBox(drawing, tree.root);
  for (const route of routes) drawLine(drawing, route);
  if (arrowPartOf(crossing)) drawInsideArrow(drawing, tree, crossing);
  return drawing;
}

/** The boxes, measured and placed; below the parts the pins' lane. */
function placedTree(top, crossing) {
  const tree = boxTree(top, stepsFor(crossing));
  const arrowPart = arrowPartOf(crossing);
  if (arrowPart) boxAt(tree.root, arrowPart).inside = true;
  tree.margin = pinMargin(tree.pins);
  layOut(tree);
  return tree;
}

function layOut(tree) {
  measure(tree.root);
  tree.root.height += pinLaneHeight(tree.pins);
  place(tree.root, { x: tree.margin, y: 10 });
}

/**
 * Every line, routed; a box a line needs a lane in gets the room for it
 * and the boxes are placed again (which can move other lines).
 */
function routedLines(tree, crossing) {
  let routes = linesFor(tree, crossing).map((line) => routeOf(tree, line));
  while (addLaneRoom(routes)) {
    layOut(tree);
    routes = linesFor(tree, crossing).map((line) => routeOf(tree, line));
  }
  return routes;
}

/** True when a box got room for lanes it did not have. */
function addLaneRoom(routes) {
  const boxes = routes.map((route) => route.laneBox).filter(Boolean);
  const without = boxes.filter((box) => !box.laneRoom);
  for (const box of without) box.laneRoom = LANE_ROOM;
  return without.length > 0;
}

function stepsFor(crossing) {
  if (crossing.inside) return insideSteps(crossing);
  if (crossing.synchronized) return synchronizedSteps(crossing);
  return stepsOf(crossing);
}

/** The part with the dashed arrow inside: its chain; none for a plain crossing. */
function arrowPartOf(crossing) {
  if (crossing.inside) return crossing.launch.chain;
  if (crossing.synchronized) return crossing.capture.chain;
  return null;
}

function linesFor(tree, crossing) {
  if (crossing.inside) return insideLines(tree, crossing);
  const lines = linesOf(tree, crossing);
  if (!crossing.synchronized) return lines;
  return [...lines, ...synchronizedLines(tree, crossing)];
}

/**
 * The boxes: {root, leaves, pins}. Each leaf part's box keeps the ports it
 * draws ({name, side, role}); `pins` the FPGA's pins it draws.
 */
function boxTree(top, steps) {
  const root = {
    name: top,
    defName: top,
    children: [],
    ports: [],
    isLeaf: false,
  };
  const tree = { root, pins: [] };
  for (const step of steps) addStep(tree, step);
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
  box.height = HEAD + Math.max(0, ...heights) + 2 * PAD + (box.laneRoom || 0);
}

function measureLeaf(box) {
  const rows = Math.max(sideCount(box, "left"), sideCount(box, "right"), 1);
  const room = box.inside ? INSIDE_ROOM : 0;
  box.width = Math.max(LEAF_WIDTH, titleWidth(box), portsWidth(box) + room);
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

/** Every box shows its part usage name only (the user, 2026-12-11). */
function titleOf(box) {
  return box.name;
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

/**
 * Its place on its side: data ports first, clock ports at the bottom (the
 * user, 2026-12-11), so clock lines from the lanes below do not cross data.
 */
function portPoint(box, port) {
  const onSide = box.ports.filter((each) => each.side === port.side);
  const ordered = [
    ...onSide.filter((each) => !isClockPort(each)),
    ...onSide.filter(isClockPort),
  ];
  const row = ordered.indexOf(port);
  const x = port.side === "right" ? box.x + box.width : box.x;
  return { x, y: box.y + LEAF_HEAD + row * PORT_STEP + PORT_STEP / 2 };
}

function isClockPort(port) {
  return port.roles.some((role) => role.includes("Clock"));
}

/** The pins' lines run in a lane below the parts, one row each. */
function pinLaneHeight(pins) {
  if (!pins.length) return 0;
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

/** Each role's point: {x, y, side, chain} (a pin's: {x, y, side, pin}). */
function pointsByRole(tree) {
  const points = {};
  const visit = (box, chain) => {
    for (const port of box.ports) {
      const point = { ...portPoint(box, port), side: port.side, chain };
      for (const role of port.roles) points[role] = point;
    }
    for (const child of box.children) visit(child, [...chain, child.name]);
  };
  visit(tree.root, []);
  for (const pin of tree.pins) {
    const point = pinPoint(tree.root, tree.pins, pin);
    for (const role of pin.roles)
      points[role] = { ...point, side: pin.side, pin: pin.name };
  }
  return points;
}

function drawLine(drawing, route) {
  svg.el(
    "path",
    {
      d: pathOf(route.points),
      class: `cdc-line cdc-line-${route.kind}`,
      stroke: COLORS[route.kind],
    },
    drawing,
  );
  for (const end of [route.from, route.target])
    if (end.pin) drawPin(drawing, end);
}

function pathOf(points) {
  const [first, ...rest] = points;
  const steps = rest.map((point) => `L${point.x},${point.y}`);
  return [`M${first.x},${first.y}`, ...steps].join(" ");
}

/** A pin's line starts outside the FPGA's box, where its name is. */
function outward(point) {
  if (!point.pin) return point;
  const shift = point.side === "left" ? -GAP : GAP;
  return { ...point, x: point.x + shift };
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

// ------------------------------------------------------------------ routes

/**
 * The line with its `points`: across, then up or down in the gap before
 * the outermost box it enters, then in; when that would go back or cut
 * through another box, out past the box it leaves, down to its lane in the
 * smallest box holding both ends (`laneBox`), across, and up into the gap.
 */
function routeOf(tree, line) {
  const way = wayOf(tree, line);
  const straight = straightPoints(line, way);
  if (way.turn > way.leaves + 4 && isClear(tree, line, straight))
    return { ...line, points: straight };
  const laneBox = boxAt(tree.root, way.shared);
  return { ...line, points: lanePoints(line, way, laneBox), laneBox };
}

/**
 * {shared: the chain of the smallest box holding both ends, leaves: the
 * x where the line leaves its outermost box, turn: the x it turns at
 * before entering the target's}.
 */
function wayOf(tree, line) {
  const shared = sharedChain(line.from, line.target);
  return {
    shared,
    leaves: leavingX(tree, line.from, shared),
    turn: turnX(tree, line, shared),
  };
}

/** The chain both ends are inside, short of either end's own box. */
function sharedChain(from, target) {
  if (from.pin || target.pin) return [];
  const most = Math.min(from.chain.length, target.chain.length) - 1;
  let depth = 0;
  while (depth < most && from.chain[depth] === target.chain[depth]) depth += 1;
  return from.chain.slice(0, depth);
}

/** The outermost box an end's line goes through, inside `shared`; none for a pin. */
function outermostBox(tree, end, shared) {
  if (end.pin) return null;
  return boxAt(tree.root, end.chain.slice(0, shared.length + 1));
}

function leavingX(tree, from, shared) {
  const box = outermostBox(tree, from, shared);
  if (!box) return from.x;
  return from.side === "right" ? box.x + box.width : box.x;
}

/**
 * Before the outermost box the line enters; into a port on a box's right,
 * just past that box, so the line comes back to it from the right; to a
 * pin, just inside the FPGA's box.
 */
function turnX(tree, line, shared) {
  const before = TURN_BEFORE[line.kind];
  const box = outermostBox(tree, line.target, shared);
  if (!box) return line.target.x - before;
  if (line.target.side === "right") return box.x + box.width + before / 2;
  return box.x - before;
}

function straightPoints(line, way) {
  const from = outward(line.from);
  const target = outward(line.target);
  return [
    from,
    { x: way.turn, y: from.y },
    { x: way.turn, y: target.y },
    target,
  ];
}

function lanePoints(line, way, laneBox) {
  const from = outward(line.from);
  const target = outward(line.target);
  const out = way.leaves + EXIT_AFTER[line.kind];
  const lane = laneTop(laneBox) + LANE_BELOW[line.kind];
  return [
    from,
    { x: out, y: from.y },
    { x: out, y: lane },
    { x: way.turn, y: lane },
    { x: way.turn, y: target.y },
    target,
  ];
}

/** Just below the box's children. */
function laneTop(box) {
  const heights = box.children.map((child) => child.height);
  return box.y + HEAD + PAD + Math.max(0, ...heights);
}

/**
 * True when each piece of the line crosses only the boxes it may: the
 * first only those it leaves, the last only those it enters, the ones
 * between (the turn) only those holding both ends.
 */
function isClear(tree, line, points) {
  const segments = points
    .slice(1)
    .map((point, index) => [points[index], point]);
  const allowed = allowedBoxes(tree, line);
  return segments.every((segment, index) => {
    const may = pieceAllowed(allowed, index, segments.length);
    const others = allBoxes(tree.root).filter((box) => !may.has(box));
    return !others.some((box) => isAcross(segment, box));
  });
}

/** {leaving, entering, shared}: sets of boxes. */
function allowedBoxes(tree, line) {
  const shared = sharedChain(line.from, line.target);
  return {
    leaving: new Set(boxesAlong(tree, line.from)),
    entering: new Set(boxesAlong(tree, line.target)),
    shared: new Set(boxesAlong(tree, { chain: shared })),
  };
}

function pieceAllowed(allowed, index, count) {
  if (index === 0) return allowed.leaving;
  if (index === count - 1) return allowed.entering;
  return allowed.shared;
}

/** The boxes around an end, the FPGA's first. */
function boxesAlong(tree, end) {
  const chain = end.pin ? [] : end.chain;
  return [0, ...chain.map((name, index) => index + 1)].map((depth) =>
    boxAt(tree.root, chain.slice(0, depth)),
  );
}

function allBoxes(box) {
  return [box, ...box.children.flatMap(allBoxes)];
}

/** True when the (level or upright) segment goes into the box. */
function isAcross(segment, box) {
  const [first, second] = segment;
  const spanX = [Math.min(first.x, second.x), Math.max(first.x, second.x)];
  const spanY = [Math.min(first.y, second.y), Math.max(first.y, second.y)];
  const acrossX = spanX[0] < box.x + box.width && spanX[1] > box.x;
  const acrossY = spanY[0] < box.y + box.height && spanY[1] > box.y;
  return acrossX && acrossY;
}

// ------------------------------------------------------------------ a crossing inside a part

/**
 * What to draw for a crossing inside a CDC part, in drawing order (the
 * boxes go left to right as they are first named): the clocks' sources,
 * the parts that feed its inputs, the part, the parts that read its outputs.
 */
function insideSteps(crossing) {
  const inside = crossing.inside;
  const steps = [];
  for (const [end, role] of [
    [crossing.launch, "launchClock"],
    [crossing.capture, "captureClock"],
  ]) {
    const source = clockSourceStep(end, role);
    if (source) steps.push(source);
  }
  const launch = crossing.launch;
  inside.feeds.forEach((link, index) =>
    steps.push(...peerSteps(link.end, { role: "feed", index, launch })),
  );
  steps.push(...cdcPartSteps(crossing));
  steps.push(...readSteps(inside.reads, crossing.capture));
  return steps;
}

/** Each end that reads the part's outputs, with its clock port when on `clockEnd`'s clock. */
function readSteps(reads, clockEnd) {
  return reads.flatMap((link, index) =>
    peerSteps(link.end, { role: "read", index, clockEnd }),
  );
}

/**
 * A part (or pin) wired to the CDC part: its port, and its clock port when
 * its clock is the one on that side ("feed": launch, "read": capture).
 */
function peerSteps(end, spec) {
  const side = spec.role === "feed" ? "right" : "left";
  const step = dataStep(end, side);
  const steps = [{ ...step, role: `${spec.role}-${spec.index}` }];
  const sideEnd = spec.role === "feed" ? spec.launch : spec.clockEnd;
  if (!isOnClockOf(end, sideEnd)) return steps;
  const clock = clockInputStep(end, `${spec.role}-${spec.index}-clock`);
  if (clock) steps.push(clock);
  return steps;
}

function isOnClockOf(end, sideEnd) {
  if (end.clock.kind !== "sync" || sideEnd.clock.kind !== "sync") return false;
  return end.clock.path === sideEnd.clock.path;
}

/**
 * The CDC part: the launch side on the left (its clock port, then its
 * inputs), the capture side on the right (its clock port, then its
 * outputs; the user, 2026-12-11).
 */
function cdcPartSteps(crossing) {
  const chain = crossing.launch.chain;
  const inside = crossing.inside;
  const launchClock = crossing.launch.port.name;
  const captureClock = crossing.capture.port.name;
  return [
    partStep(chain, [launchClock, "left"], "cdc-launchClock"),
    ...inside.inputs.map((port) =>
      partStep(chain, [port, "left"], `in-${port}`),
    ),
    partStep(chain, [captureClock, "right"], "cdc-captureClock"),
    ...inside.outputs.map((port) =>
      partStep(chain, [port, "right"], `out-${port}`),
    ),
  ];
}

/** `place`: [port name, side]. */
function partStep(chain, place, role) {
  const [port, side] = place;
  return { chain, port, side, role };
}

/** Data from each feed and to each read; each clock to the CDC part and its side's parts. */
function insideLines(tree, crossing) {
  const points = pointsByRole(tree);
  const inside = crossing.inside;
  const lines = [
    ...dataLines(points, inside),
    ...clockLines(points, "launchClock", rolesOf(inside.feeds, "feed")),
    ...clockLines(points, "captureClock", rolesOf(inside.reads, "read")),
  ];
  return lines.filter((line) => line.from && line.target);
}

function dataLines(points, inside) {
  const feeds = inside.feeds.map((link, index) => ({
    from: points[`feed-${index}`],
    target: points[`in-${link.port}`],
    kind: "data",
  }));
  const reads = inside.reads.map((link, index) => ({
    from: points[`out-${link.port}`],
    target: points[`read-${index}`],
    kind: "data",
  }));
  return [...feeds, ...reads];
}

function rolesOf(links, role) {
  return links.map((link, index) => `${role}-${index}-clock-to`);
}

function clockLines(points, kind, targetRoles) {
  const from = points[`${kind}-from`];
  const targets = [`cdc-${kind}`, ...targetRoles];
  return targets.map((role) => ({ from, target: points[role], kind }));
}

/** Dashed, inside the CDC part: from its inputs to its outputs. */
function drawInsideArrow(drawing, tree, crossing) {
  const points = pointsByRole(tree);
  const box = boxAt(tree.root, arrowPartOf(crossing));
  const ends = arrowEnds(crossing);
  const ins = ends.inputs.map((role) => points[role]);
  const outs = ends.outputs.map((port) => points[`out-${port}`]);
  const span = arrowSpan(box);
  const heights = [...ins, ...outs].map((point) => point.y);
  const parts = [
    ...ins.map((point) => `M${span.start},${point.y} H${span.middle}`),
    `M${span.middle},${Math.min(...heights)} V${Math.max(...heights)}`,
    ...outs.map((point) => `M${span.middle},${point.y} H${span.end}`),
  ];
  const attributes = { d: parts.join(" "), class: "cdc-inside-arrow" };
  svg.el("path", { ...attributes, stroke: COLORS.data }, drawing);
  for (const point of outs) drawArrowHead(drawing, { x: span.end, y: point.y });
}

/** {inputs: point roles, outputs: port names} of the dashed arrow. */
function arrowEnds(crossing) {
  if (crossing.inside) {
    const inputs = crossing.inside.inputs.map((port) => `in-${port}`);
    return { inputs, outputs: crossing.inside.outputs };
  }
  return { inputs: ["data-left"], outputs: crossing.synchronized.outputs };
}

/** Between the box's port names: {start, middle, end}. */
function arrowSpan(box) {
  const longest = (side) =>
    Math.max(
      0,
      ...box.ports
        .filter((port) => port.side === side)
        .map((port) => port.name.length),
    );
  const start = box.x + 14 + longest("left") * CHARACTER;
  const end = box.x + box.width - 14 - longest("right") * CHARACTER;
  return { start, middle: (start + end) / 2, end };
}

function drawArrowHead(drawing, point) {
  const corners = [
    `${point.x},${point.y}`,
    `${point.x - 7},${point.y - 4}`,
    `${point.x - 7},${point.y + 4}`,
  ];
  svg.el(
    "polygon",
    { points: corners.join(" "), fill: COLORS.data, class: "cdc-inside-head" },
    drawing,
  );
}

// ------------------------------------------------------------------ what a synchronizer feeds

/**
 * A crossing into a synchronizer: its clock's source first (on the left),
 * the crossing as ever, then the synchronizer's clock port and outputs and
 * the parts that read them.
 */
function synchronizedSteps(crossing) {
  const synchronized = crossing.synchronized;
  const chain = crossing.capture.chain;
  const source = clockSourceStep(synchronized.clock, "captureClock");
  const clockPort = synchronized.clock.port.name;
  return [
    ...(source ? [source] : []),
    ...stepsOf(crossing),
    partStep(chain, [clockPort, "left"], "cdc-captureClock"),
    ...synchronized.outputs.map((port) =>
      partStep(chain, [port, "right"], `out-${port}`),
    ),
    ...readSteps(synchronized.reads, synchronized.clock),
  ];
}

/** Its outputs to their readers; its clock to it and to them. */
function synchronizedLines(tree, crossing) {
  const points = pointsByRole(tree);
  const synchronized = crossing.synchronized;
  const reads = synchronized.reads.map((link, index) => ({
    from: points[`out-${link.port}`],
    target: points[`read-${index}`],
    kind: "data",
  }));
  const roles = rolesOf(synchronized.reads, "read");
  const clocksDrawn = clockLines(points, "captureClock", roles);
  return [...reads, ...clocksDrawn].filter((line) => line.from && line.target);
}

// HA 2: the clock tree window's Flat view (the user, 2026-12-14: "I want to
// know where my clocks are coming from and how they are generated. Is there
// a PLL, etc..."). clocktreeflatfacts.js finds what to show; this file
// places and draws it, with the same sizes as the SDD's drawing/clock_tree.py
// so the window and the document show the same picture.
//
//   ps_ref_clk ─▶ PS ─ sys_clk_100mhz ─▶ ┌ 19 part usages ───────┐
//                   │                    │ ■ PS (FPD_CSR_1_CLK)  │
//                   │                    │ ▾ EXTERNAL_SENSOR_... │
//                   └ sys_clk_50mhz ───▶ ┌ 6 part usages ...
//
// Left to right: the sheet's inputs (pins), the generators (one column per
// step of the chain), then the groups: a stack when two or more part usages
// take the same clocks, else one box.
import * as facts from "./clocktreeflatfacts.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const SIZE = {
  PAD: 20,
  ROW_GAP: 18,
  LANE_GAP: 14,
  LANE_START: 24,
  LINE_HEIGHT: 15,
  STACK_HEAD: 28,
  STACK_DEPTH: 5,
  INDENT: 16,
};
/** Text is not measured: an average character width, as drawing/sheet.py. */
const CHARACTER = { BOLD: 8.0, TEXT: 6.6, SMALL: 5.6, HEADING: 7.4 };
const COLOR = {
  PIN_FILL: "#e9edf3",
  PIN_STROKE: "#9aa3b2",
  STACK_STROKE: "#7a8494",
  HEADING: "#555555",
  TEXT: "#222222",
  COUNT: "#444444",
  ON_KIND: "#ffffff",
  WHERE: "#eef2f7",
  NO_KIND: "#888888",
};

/** Draw `sheet`'s flat tree of `mode` ("clock" or "reset") into `canvas`; false if it has none. */
export function renderFlat(canvas, sheet, mode) {
  const tree = facts.flatTree(sheet, mode);
  if (!tree.starts.length) return false;
  const boxes = boxesOf(tree, mode);
  const size = placeBoxes(boxes);
  canvas.setAttribute("width", size.width);
  canvas.setAttribute("height", size.height);
  canvas.setAttribute("viewBox", `0 0 ${size.width} ${size.height}`);
  drawLines(canvas, boxes);
  for (const box of boxes) box.draw(canvas, box);
  return true;
}

// ------------------------------------------------------------------ the boxes

function boxesOf(tree, mode) {
  const columns = columnsOf(tree);
  const boxes = [];
  tree.starts.forEach((start, index) => {
    if (start.isPin) boxes.push(pinBox(start, { index, mode }));
  });
  for (const part of tree.generators.keys())
    boxes.push(generatorBox(tree, part, columns.get(part)));
  const last = Math.max(0, ...columns.values()) + 1;
  for (const group of tree.groups) boxes.push(groupBox(group, last));
  return boxes;
}

/** Each generator's column: one right of the furthest column it takes a clock from. */
function columnsOf(tree) {
  const columns = new Map([...tree.generators.keys()].map((part) => [part, 1]));
  for (let round = 0; round < tree.generators.size; round++)
    for (const [part, taken] of tree.taken)
      columns.set(part, columnAfter(tree, taken, columns));
  return columns;
}

function columnAfter(tree, taken, columns) {
  const sources = taken.map((index) => {
    const start = tree.starts[index];
    return start.isPin ? 0 : columns.get(facts.partPathOf(start.place));
  });
  return Math.max(1, ...sources.map((column) => column + 1));
}

function pinBox(start, which) {
  const name = facts.pathOf(start.place);
  const about = pinAbout(start, which.mode);
  const width = Math.max(
    130,
    name.length * CHARACTER.BOLD + 24,
    about.length * 6 + 24,
  );
  const draw = (parent, box) => {
    drawRect(parent, { ...corner(box), width, height: 36 }, pinPaint());
    drawText(parent, { x: box.x + width / 2, y: box.y + 16 }, titleStyle(name));
    drawText(
      parent,
      { x: box.x + width / 2, y: box.y + 29 },
      aboutStyle(about),
    );
  };
  const outputs = new Map([[which.index, 18]]);
  return { column: 0, width, height: 36, draw, outputs, inputs: [] };
}

function pinAbout(start, mode) {
  const values = start.usage.redefines || {};
  const hertz = values.frequency_hz;
  if (mode !== "clock" || !hertz) return "FPGA pin";
  return `FPGA pin · ${nets.fmtHz(hertz)}`;
}

function generatorBox(tree, part, column) {
  const outputs = tree.generators.get(part);
  const ports = outputs.map((index) => tree.starts[index].place.end.port);
  const shape = generatorShape(part, ports);
  const color = kindColor(facts.defAt(tree.top, part));
  const draw = (parent, box) => drawGenerator(parent, box, { shape, color });
  const offsets = new Map(
    outputs.map((index, row) => [index, shape.top + 10 + 18 * row]),
  );
  const inputs = [...(tree.taken.get(part) || [])];
  const { width, height } = shape;
  return { column, width, height, draw, outputs: offsets, inputs };
}

function generatorShape(part, ports) {
  const name = facts.lastName(part);
  const where = subsystemOf(part);
  const top = where ? 34 : 22;
  const width = Math.max(
    170,
    name.length * CHARACTER.BOLD + 24,
    where.length * CHARACTER.SMALL + 30,
    Math.max(...ports.map((port) => port.length)) * CHARACTER.SMALL + 30,
  );
  return {
    name,
    where,
    top,
    ports,
    width,
    height: top + 18 * ports.length + 4,
  };
}

function drawGenerator(parent, box, look) {
  const { shape, color } = look;
  const middle = box.x + shape.width / 2;
  drawRect(
    parent,
    { ...corner(box), width: shape.width, height: shape.height },
    {
      fill: color,
    },
  );
  drawText(parent, { x: middle, y: box.y + 16 }, onKindTitle(shape.name));
  if (shape.where)
    drawText(parent, { x: middle, y: box.y + 29 }, whereStyle(shape.where));
  shape.ports.forEach((port, row) => {
    const y = box.y + shape.top + 14 + 18 * row;
    drawText(parent, { x: box.x + shape.width - 6, y }, portStyle(port));
  });
}

function groupBox(group, column) {
  if (group.members.length === 1)
    return singleBox(group.key, group.members[0], column);
  const lines = stackLines(group.members);
  const count = `${group.members.length} part usages`;
  const width = Math.max(
    200,
    count.length * CHARACTER.BOLD,
    ...lines.map(lineWidth),
  );
  const height = SIZE.STACK_HEAD + SIZE.LINE_HEIGHT * lines.length;
  const draw = (parent, box) =>
    drawStack(parent, box, { width, height, count, lines });
  const outer = 2 * SIZE.STACK_DEPTH;
  const box = { column, width: width + outer, height: height + outer };
  return { ...box, draw, outputs: new Map(), inputs: [...group.key] };
}

function drawStack(parent, box, stack) {
  for (const depth of [2, 1, 0]) {
    const offset = SIZE.STACK_DEPTH * depth;
    const place = { x: box.x + offset, y: box.y + offset };
    drawRect(
      parent,
      { ...place, width: stack.width, height: stack.height },
      {
        fill: "#ffffff",
        stroke: COLOR.STACK_STROKE,
      },
    );
  }
  drawText(parent, { x: box.x + 8, y: box.y + 17 }, countStyle(stack.count));
  stack.lines.forEach((line, row) => {
    const x = box.x + 8 + SIZE.INDENT * line.depth;
    drawStackRow(parent, { x, y: box.y + 33 + SIZE.LINE_HEIGHT * row }, line);
  });
}

function drawStackRow(parent, place, line) {
  if (!line.member) {
    drawText(parent, place, headingStyle(line.label));
    return;
  }
  const square = { x: place.x, y: place.y - 9, width: 9, height: 9, rx: 2 };
  drawRect(parent, square, { fill: kindColor(line.member.defName) });
  drawText(parent, { x: place.x + 14, y: place.y }, memberStyle(line.label));
}

function singleBox(key, member, column) {
  const where = subsystemOf(member.partPath);
  const height = Math.max(where ? 34 : 22, 10 + 6 * key.length);
  const width = Math.max(
    200,
    member.label.length * CHARACTER.BOLD + 20,
    where.length * CHARACTER.SMALL + 30,
  );
  const look = { width, height, where, member };
  const draw = (parent, box) => drawSingle(parent, box, look);
  return { column, width, height, draw, outputs: new Map(), inputs: [...key] };
}

function drawSingle(parent, box, look) {
  const fill = kindColor(look.member.defName);
  const size = { width: look.width, height: look.height };
  drawRect(parent, { ...corner(box), ...size }, { fill });
  const title = { x: box.x + 8, y: box.y + 15 };
  drawText(parent, title, singleTitle(look.member.label));
  if (!look.where) return;
  const where = { ...whereStyle(look.where), anchor: "start" };
  drawText(parent, { x: box.x + 8, y: box.y + 28 }, where);
}

/** {depth, label, member}: the top's own first, each subsystem as a heading (no member) before its own. */
function stackLines(members) {
  const lines = [];
  const shown = new Set();
  for (const member of members) {
    const names = member.partPath.split(".").slice(0, -1);
    names.forEach((name, depth) => {
      const heading = names.slice(0, depth + 1).join(".");
      if (shown.has(heading)) return;
      shown.add(heading);
      lines.push({ depth, label: name, member: null });
    });
    lines.push({ depth: names.length, label: member.label, member });
  }
  return lines;
}

function lineWidth(line) {
  const character = line.member ? CHARACTER.TEXT : CHARACTER.HEADING;
  return SIZE.INDENT * line.depth + 34 + line.label.length * character;
}

/** The subsystem a part is directly in ("" at the top). */
function subsystemOf(partPath) {
  const names = partPath.split(".");
  return names.length > 1 ? names.at(-2) : "";
}

function kindColor(defName) {
  return state.KIND_COLORS[model.kindOf(defName)] || COLOR.NO_KIND;
}

// ------------------------------------------------------------------ placing

/** Each column's boxes one under another; room right of each column for its lines. */
function placeBoxes(boxes) {
  const last = Math.max(...boxes.map((box) => box.column));
  let x = SIZE.PAD;
  let bottom = 0;
  for (let column = 0; column <= last; column++) {
    const inColumn = boxes.filter((box) => box.column === column);
    bottom = Math.max(bottom, stackColumn(inColumn, x));
    x += columnWidth(inColumn) + SIZE.PAD;
  }
  return {
    width: x - SIZE.LANE_START,
    height: bottom + SIZE.PAD - SIZE.ROW_GAP,
  };
}

function stackColumn(inColumn, x) {
  let y = SIZE.PAD;
  for (const box of inColumn) {
    box.x = x;
    box.y = y;
    y += box.height + SIZE.ROW_GAP;
  }
  return y;
}

function columnWidth(inColumn) {
  const width = Math.max(0, ...inColumn.map((box) => box.width));
  const leaving = inColumn.reduce((sum, box) => sum + box.outputs.size, 0);
  return width + SIZE.LANE_START + SIZE.LANE_GAP * leaving;
}

// ------------------------------------------------------------------ the lines

/** From each clock's output to each box that takes it: across, down its own run, across in. */
function drawLines(canvas, boxes) {
  const leaving = new Map();
  for (const box of boxes)
    for (const [index, offset] of box.outputs)
      leaving.set(index, { box, offset });
  const lanes = lanesOf(boxes);
  for (const box of boxes)
    box.inputs.forEach((index, slot) => {
      const route = routeOf(leaving.get(index), { box, slot });
      drawLine(canvas, { ...route, lane: lanes.get(index) }, lineColor(index));
    });
}

function routeOf(source, target) {
  const from = {
    x: source.box.x + source.box.width,
    y: source.box.y + source.offset,
  };
  const into = { x: target.box.x, y: target.box.y + 14 + 6 * target.slot };
  return { from, into };
}

/** Each clock's vertical run, in the gap right of its column. */
function lanesOf(boxes) {
  const lanes = new Map();
  for (const column of new Set(boxes.map((box) => box.column))) {
    const inColumn = boxes.filter((box) => box.column === column);
    const right = Math.max(...inColumn.map((box) => box.x + box.width));
    const indexes = inColumn.flatMap((box) => [...box.outputs.keys()]);
    indexes.forEach((index, slot) =>
      lanes.set(index, right + SIZE.LANE_START + SIZE.LANE_GAP * slot),
    );
  }
  return lanes;
}

function lineColor(index) {
  return nets.NET_COLORS[index % nets.NET_COLORS.length];
}

function drawLine(canvas, route, color) {
  const { from, lane } = route;
  const end = route.into;
  const points = [
    [from.x, from.y],
    [lane, from.y],
    [lane, end.y],
    [end.x, end.y],
  ];
  const style = { fill: "none", stroke: color, "stroke-width": 1.6 };
  svg.el("polyline", { points: points.join(" "), ...style }, canvas);
  const head = `M${end.x - 6},${end.y - 4} L${end.x},${end.y} L${end.x - 6},${end.y + 4}`;
  svg.el("path", { d: head, ...style }, canvas);
}

// ------------------------------------------------------------------ shapes and text styles

function corner(box) {
  return { x: box.x, y: box.y };
}

function drawRect(parent, place, paint) {
  const outline = paint.stroke
    ? { stroke: paint.stroke, "stroke-width": 1.5 }
    : {};
  const corner = { rx: place.rx || 4 };
  svg.el("rect", { ...place, ...corner, fill: paint.fill, ...outline }, parent);
}

/** Inline style, so the page's `svg text` rule does not change it. */
function drawText(parent, place, style) {
  const rules = [`fill:${style.fill}`, `font-size:${style.size}px`];
  if (style.bold) rules.push("font-weight:bold");
  const attributes = { ...place, style: rules.join(";") };
  if (style.anchor && style.anchor !== "start")
    attributes["text-anchor"] = style.anchor;
  svg.el("text", attributes, parent, style.words);
}

function pinPaint() {
  return { fill: COLOR.PIN_FILL, stroke: COLOR.PIN_STROKE };
}

function titleStyle(words) {
  return { words, size: 12, fill: COLOR.TEXT, bold: true, anchor: "middle" };
}

function aboutStyle(words) {
  return { words, size: 10, fill: COLOR.HEADING, anchor: "middle" };
}

function onKindTitle(words) {
  return { words, size: 12, fill: COLOR.ON_KIND, bold: true, anchor: "middle" };
}

function whereStyle(where) {
  return { words: `in ${where}`, size: 9, fill: COLOR.WHERE, anchor: "middle" };
}

function portStyle(words) {
  return { words, size: 10, fill: COLOR.ON_KIND, anchor: "end" };
}

function countStyle(words) {
  return { words, size: 11, fill: COLOR.COUNT, bold: true };
}

function headingStyle(label) {
  return { words: `▾ ${label}`, size: 10, fill: COLOR.HEADING, bold: true };
}

function memberStyle(words) {
  return { words, size: 11, fill: COLOR.TEXT };
}

function singleTitle(words) {
  return { words, size: 11, fill: COLOR.ON_KIND, bold: true };
}

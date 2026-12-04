// HA 2: where the clock tree's nodes go (clocktreegraph.js builds them,
// clocktree.js draws them). Columns are ranks, left to right: the inputs;
// each generator one past the deepest clock it uses; in the clock tree the
// parts that only use clocks share the last column (HA 1's rule), in the
// reset tree every part stays at its depth, so all the parts one
// synchroniser resets line up; the outputs one past the last.
// An opened subsystem (a frame) is laid out the same way inside it, and the
// size of that is its box in the level above. Places are from the level's
// own top left.
import * as graphs from "./clocktreegraph.js";

export const SIZE = {
  WIDTH: 190, // a part's box
  EDGE_WIDTH: 130, // an input's or an output's box
  GAP: 120, // between columns: the lines run here
  ROW_GAP: 18, // between boxes in a column
  HEAD: 34, // a box's name and type, above its ports
  ROW: 20, // a port's row
  PAD: 14, // inside a frame, around its graph
  FRAME_EDGE_WIDTH: 90, // a frame's input or output: a line and its labels
  FRAME_EDGE_HEIGHT: 40, // its name above the line, its frequency under
};

/** {place: Map id -> {x, y, w, h}, column: Map id -> index, columnX, columnWidth, width, height}. */
export function layoutGraph(graph, mode) {
  for (const node of graph.nodes)
    if (node.kind === "frame") node.layout = layoutGraph(node.inner, mode);
  const columns = columnsOf(graph, rankNodes(graph, mode));
  const layout = {
    place: new Map(),
    column: new Map(),
    columnX: [],
    columnWidth: [],
  };
  columns.forEach((nodes, index) =>
    placeColumn(layout, graph, { nodes, index }),
  );
  return finishSize(layout);
}

// ------------------------------------------------------------------ ranks

function rankNodes(graph, mode) {
  const walk = { ranks: new Map(), seen: new Set() };
  for (const node of graph.nodes) rankOf(graph, node, walk);
  const last = lastColumn(graph, walk.ranks, mode);
  for (const node of graph.nodes) {
    if (node.kind === "output") walk.ranks.set(node.id, last + 1);
    else if (sharesLastColumn(node, mode)) walk.ranks.set(node.id, last);
  }
  return walk.ranks;
}

function rankOf(graph, node, walk) {
  if (walk.ranks.has(node.id)) return walk.ranks.get(node.id);
  if (node.kind === "input") return remember(walk, node, 0);
  if (walk.seen.has(node.id)) return 1; // a loop: break it
  walk.seen.add(node.id);
  const sources = sourcesOf(graph, node).map((source) =>
    rankOf(graph, source, walk),
  );
  return remember(walk, node, 1 + Math.max(0, ...sources));
}

function remember(walk, node, rank) {
  walk.ranks.set(node.id, rank);
  return rank;
}

function sourcesOf(graph, node) {
  const into = graph.edges.filter((edge) => edge.to.node === node.id);
  return into.map((edge) => graph.byId.get(edge.from.node));
}

function lastColumn(graph, ranks, mode) {
  const parts = graph.nodes.filter(graphs.isPart);
  const rankOfNode = (node) => ranks.get(node.id);
  if (mode === "reset") return Math.max(1, ...parts.map(rankOfNode));
  const generators = parts.filter((node) => node.outs.size);
  return Math.max(1, ...generators.map((node) => rankOfNode(node) + 1));
}

function sharesLastColumn(node, mode) {
  return mode !== "reset" && graphs.isPart(node) && !node.outs.size;
}

/** The nodes of each column, left to right. */
function columnsOf(graph, ranks) {
  const byRank = new Map();
  for (const node of graph.nodes) {
    const rank = ranks.get(node.id);
    if (!byRank.has(rank)) byRank.set(rank, []);
    byRank.get(rank).push(node);
  }
  const ordered = [...byRank.keys()].sort((first, second) => first - second);
  return ordered.map((rank) => byRank.get(rank));
}

// ------------------------------------------------------------------ places

/** A column's boxes, top down, ordered by where their clocks come from. */
function placeColumn(layout, graph, column) {
  const x = columnStart(layout, column.index);
  layout.columnX.push(x);
  layout.columnWidth.push(Math.max(...column.nodes.map(widthOf)));
  let y = 0;
  for (const node of sortedColumn(layout, graph, column.nodes)) {
    layout.place.set(node.id, { x, y, w: widthOf(node), h: heightOf(node) });
    layout.column.set(node.id, column.index);
    y += heightOf(node) + SIZE.ROW_GAP;
  }
}

function sortedColumn(layout, graph, nodes) {
  const order = (node) => highestSource(layout, graph, node);
  const compare = (first, second) =>
    order(first) - order(second) || first.label.localeCompare(second.label);
  return [...nodes].sort(compare);
}

function columnStart(layout, index) {
  if (index === 0) return 0;
  const before = index - 1;
  return layout.columnX[before] + layout.columnWidth[before] + SIZE.GAP;
}

/** The height of the highest port feeding the node, among those placed. */
function highestSource(layout, graph, node) {
  const into = graph.edges.filter(
    (edge) => edge.to.node === node.id && layout.place.has(edge.from.node),
  );
  const heights = into.map((edge) => sourceHeight(layout, graph, edge.from));
  return heights.length ? Math.min(...heights) : 0;
}

function sourceHeight(layout, graph, from) {
  const node = graph.byId.get(from.node);
  return layout.place.get(from.node).y + portOffset(node, "out", from.port);
}

function finishSize(layout) {
  const places = [...layout.place.values()];
  layout.width = Math.max(0, ...places.map((place) => place.x + place.w));
  layout.height = Math.max(0, ...places.map((place) => place.y + place.h));
  return layout;
}

export function widthOf(node) {
  if (node.atFrameEdge) return SIZE.FRAME_EDGE_WIDTH;
  if (node.kind === "frame") return node.layout.width + 2 * SIZE.PAD;
  if (graphs.isPart(node)) return SIZE.WIDTH;
  return SIZE.EDGE_WIDTH;
}

export function heightOf(node) {
  if (node.atFrameEdge) return SIZE.FRAME_EDGE_HEIGHT;
  if (node.kind === "frame") return SIZE.HEAD + node.layout.height + SIZE.PAD;
  return SIZE.HEAD + SIZE.ROW * Math.max(1, node.ins.size, node.outs.size);
}

// ------------------------------------------------------------------ ports

/**
 * How far down the node's box its port is, on side "in" (left) or "out"
 * (right). A frame's port is level with what it meets inside: the input
 * (or output) of that name.
 */
export function portOffset(node, side, port) {
  if (node.atFrameEdge) return SIZE.FRAME_EDGE_HEIGHT / 2;
  if (node.kind === "frame") return framePortOffset(node, side, port);
  const ports = [...(side === "in" ? node.ins : node.outs).keys()];
  return SIZE.HEAD + SIZE.ROW * ports.indexOf(port) + 4;
}

function framePortOffset(frame, side, port) {
  const innerId = side === "in" ? `in:${port}` : `out:${port}`;
  const inner = frame.inner.byId.get(innerId);
  const place = frame.layout.place.get(innerId);
  if (!inner || !place) return SIZE.HEAD;
  const innerSide = side === "in" ? "out" : "in";
  return SIZE.HEAD + place.y + portOffset(inner, innerSide, port);
}

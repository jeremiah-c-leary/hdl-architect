// HA 2: the clock (or reset) tree's graph of one sheet (clocktree.js draws
// it). Built from the sheet's nets, which are plain SysML binds and connects.
// Its nodes:
//
//   input   a clock coming into the sheet (the sheet's own clock input)
//   block   a part that uses or makes clocks; a generator has clock outputs
//   sub     a subsystem, closed: drawn like a block, with ▶
//   frame   a subsystem opened (the user, 2026-12-02): its own graph inside
//   output  a clock leaving the sheet
//
// Inside a frame, an input or output is not a box but a line from the
// frame's edge (atFrameEdge).
//
// An edge runs from a source {node, port} to a sink {node, port}.
import * as model from "./model.js";
import * as nets from "./nets.js";

/** How deep subsystems open, against a part def that contains itself. */
const MAX_DEPTH = 8;

/**
 * The graph of `sheet` for `kinds` (a Set: "clock", "reset", "sysref");
 * `opened` is the Set of paths ("ESS", "ESS/ICS") of the opened subsystems.
 */
export function buildGraph(sheet, kinds, opened) {
  return buildLevel({ sheet, path: "", kinds, opened });
}

function buildLevel(level) {
  const graph = { sheet: level.sheet, byId: new Map(), edges: [] };
  for (const net of nets.netsOf(level.sheet).nets) {
    if (level.kinds.has(net.cat)) addNet(graph, level, net);
  }
  graph.nodes = [...graph.byId.values()];
  return graph;
}

function addNet(graph, level, net) {
  const source = net.src ? sourceEnd(graph, level, net) : null;
  for (const member of net.members) {
    if (!net.sources.includes(member))
      addSink(graph, level, { member, source, net });
  }
}

/** The node and port that drive the net: {node, port, cat, name, freq}. */
function sourceEnd(graph, level, net) {
  const end = net.src;
  const node = nodeOfEnd(graph, level, end);
  node.outs.set(end.port, { cat: net.cat, freq: net.freq });
  const name = model.endStr(end);
  return { node: node.id, port: end.port, cat: net.cat, name, freq: net.freq };
}

function addSink(graph, level, sink) {
  const { member, source, net } = sink;
  const node = nodeOfEnd(graph, level, member);
  node.ins.set(member.port, source);
  if (!source) return;
  graph.edges.push({
    from: { node: source.node, port: source.port },
    to: { node: node.id, port: member.port },
    cat: net.cat,
    name: source.name,
    freq: source.freq,
  });
}

/** A sheet edge port is an input (it drives) or an output; a part port, its part. */
function nodeOfEnd(graph, level, end) {
  if (end.kind === "part") return partNode(graph, level, end.part);
  const info = nets.globalInfo(level.sheet, end);
  if (info.source)
    return newNode(graph, `in:${end.port}`, edgeFields("input", end, level));
  return newNode(graph, `out:${end.port}`, edgeFields("output", end, level));
}

/** Inside an opened subsystem, an input or output is at the frame's edge. */
function edgeFields(kind, end, level) {
  return () => ({ kind, label: end.port, atFrameEdge: Boolean(level.path) });
}

function partNode(graph, level, partName) {
  return newNode(graph, `part:${partName}`, () => partFields(level, partName));
}

function newNode(graph, id, fieldsOf) {
  if (!graph.byId.has(id))
    graph.byId.set(id, { id, ins: new Map(), outs: new Map(), ...fieldsOf() });
  return graph.byId.get(id);
}

/** A block; a subsystem is "sub", or "frame" with its graph inside when opened. */
function partFields(level, partName) {
  const defName = model.partType(level.sheet, partName);
  const path = level.path ? `${level.path}/${partName}` : partName;
  const fields = { kind: "block", label: partName, defName, path };
  if (!isSubsystem(defName) || path.split("/").length > MAX_DEPTH)
    return fields;
  if (!level.opened.has(path)) return { ...fields, kind: "sub" };
  const inner = buildLevel({ ...level, sheet: defName, path });
  return { ...fields, kind: "frame", inner };
}

function isSubsystem(defName) {
  return Boolean(model.partDef(defName)) && model.partsOf(defName).length > 0;
}

/** Is the node a part (block, closed or opened subsystem)? */
export function isPart(node) {
  return node.kind === "block" || node.kind === "sub" || node.kind === "frame";
}

// HA 2: the FPGA's clock domain crossings, for the CDC window's [Crossings]
// tab (the user, 2026-12-11). Reading only; a review is saved by
// core/cdc_review_ops.py.
//
// The wires of every sheet, at every depth, are joined into connections
// from end to end: a leaf part's port, or a pin of the FPGA (a subsystem's
// edge is only on the way). In a connection, the end that drives (a port
// def's own side; the conjugate role receives; an FPGA input pin drives
// inside) launches, the others capture. A launch and a capture cross when
// their clocks are in different clock groups, or either is asynchronous
// (async to async too: the user, 2026-12-11), or a clock is not known yet.
//
// An end's clock is its port's: @SynchronousTo names a clock port of its
// part def (or, on an FPGA pin, any clock of the FPGA by path), a reset's or
// SYSREF's clock_port names it; that clock port's wire leads to the clock
// itself: a leaf's clock output or an FPGA clock pin (as on the Clock
// groups tab). Clock nets themselves are not crossings.
//
// A ClockDomainCrossing part whose ports use two clocks has a crossing
// inside it, one for each pair of its clocks (a wired input on one, a wired
// output on the other; unwired, nothing crosses: the user, 2026-12-11):
// "FIFO_1.wr_clk -> FIFO_1.rd_clk". A part with two clocks that
// is not one is listed with a ⚠ (unmarkedParts).
//
// What HA can see as a mitigation is a claim, never a status: the architect
// says every crossing is valid (the user, 2026-12-11). The claims: the
// capture's part def is a ClockDomainCrossing part (its description says
// how); its asynchronous port says how its part copes (a CdcMitigation and
// its reason, portmitigation.js). A claim's text is offered as the
// crossing's justification.
import * as clocks from "./cdcclocks.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as portMitigation from "./portmitigation.js";
import * as synchronous from "./synchronous.js";

const BOARD_KIND = "HwPart";
const MAX_DEPTH = 12;
const CDC_REVIEW = "CdcReview";

/** A crossing's status when it has no review. */
export const TO_REVIEW = "toReview";

/** The statuses, in the list's order, and how they read. */
export const STATUS_TEXT = {
  [TO_REVIEW]: "To review",
  mitigated: "Accepted: mitigated",
  notNeeded: "Accepted: not needed",
  needsFix: "Needs a fix",
};

// ------------------------------------------------------------------ the crossings

/**
 * Every crossing of the FPGA `top`, by capture: {key, launch, capture,
 * via, mitigations, review, status, problems}. `launch` and `capture` are
 * ends: {path, chain, defName, port, isPin, clock}.
 */
export function crossingsOf(top) {
  const graph = connectionGraph(top);
  const groups = clocks.clockGroups(top);
  const reviews = reviewsOf(top);
  const found = [
    ...wireCrossings(graph, groups),
    ...insideCrossings(graph, groups),
  ];
  return found.map((crossing) => withReview(crossing, reviews));
}

function wireCrossings(graph, groups) {
  return [...graph.sets.values()]
    .flatMap((members) => pairsOf(members, graph))
    .map((pair) => crossingOf(pair, graph, groups))
    .filter(Boolean);
}

function crossingOf(pair, graph, groups) {
  const launch = endWithClock(pair.launch, graph, groups);
  const capture = endWithClock(pair.capture, graph, groups);
  if (!crosses(launch.clock, capture.clock)) return null;
  return {
    key: `${launch.path} -> ${capture.path}`,
    launch,
    capture,
    via: pair.via,
    mitigations: mitigationsOf(capture),
    synchronized: synchronizedOf(capture, { graph, groups }),
  };
}

/**
 * Where a CDC part synchronizes the crossing (an asynchronous data port of
 * it): its clock port's end, its wired outputs on that clock and the ends
 * that read them, for the drawing (the user, 2026-12-11); null otherwise,
 * and for a reset (the reset tree shows where a reset goes).
 */
function synchronizedOf(capture, found) {
  if (capture.isPin || !isSynchronizedHere(capture)) return null;
  if (nets.catOfUsage(capture.port) === "reset") return null;
  const leaf = { chain: capture.chain, defName: capture.defName };
  const side = withSides(leaf, found).sides.find((each) => each.outputs.length);
  if (!side) return null;
  const reads = linksOf(side, side.outputs);
  return { clock: side.end, outputs: side.outputs, reads };
}

/** In different groups, either asynchronous, or a clock not known. */
function crosses(launchClock, captureClock) {
  if (launchClock.kind !== "sync" || captureClock.kind !== "sync") return true;
  return launchClock.domain !== captureClock.domain;
}

// ------------------------------------------------------------------ the connections

/**
 * {ends, sets}: `ends` each port end by its path from the FPGA ("PS.irq",
 * "GNSS_PPS"); `sets` the paths joined by wires, by their root path.
 */
function connectionGraph(top) {
  const graph = {
    ends: new Map(),
    parent: new Map(),
    sets: new Map(),
    leaves: [],
  };
  for (const level of sheetLevels(top)) addLevel(graph, level);
  for (const path of graph.parent.keys()) {
    const root = findRoot(graph, path);
    if (!graph.sets.has(root)) graph.sets.set(root, []);
    graph.sets.get(root).push(path);
  }
  return graph;
}

/** The FPGA and every subsystem in it: {sheet, chain} (chain: part names). */
function sheetLevels(top) {
  const levels = [];
  const visit = (sheet, chain) => {
    levels.push({ sheet, chain });
    if (chain.length > MAX_DEPTH) return;
    for (const part of model.partsOf(sheet)) {
      const defName = model.partType(sheet, part.name);
      if (model.isSheet(defName)) visit(defName, [...chain, part.name]);
    }
  };
  visit(top, []);
  return levels;
}

function addLevel(graph, level) {
  if (!level.chain.length) addPins(graph, level.sheet);
  for (const part of model.partsOf(level.sheet)) {
    const defName = model.partType(level.sheet, part.name);
    if (isLeaf(defName)) addLeafEnds(graph, level, part.name);
  }
  for (const wire of model.wiresOf(level.sheet).wires) {
    join(graph, pathOfEnd(level, wire.a), pathOfEnd(level, wire.b));
  }
}

function isLeaf(defName) {
  return !model.isSheet(defName) && model.kindOf(defName) !== BOARD_KIND;
}

function addPins(graph, top) {
  for (const port of model.portsOfDef(top)) {
    const end = { path: port.name, chain: [], defName: top, port };
    graph.ends.set(port.name, { ...end, isPin: true });
    touch(graph, port.name);
  }
}

function addLeafEnds(graph, level, partName) {
  const defName = model.partType(level.sheet, partName);
  const chain = [...level.chain, partName];
  graph.leaves.push({ chain, defName });
  for (const port of model.portsOfDef(defName)) {
    const path = [...chain, port.name].join(".");
    graph.ends.set(path, { path, chain, defName, port, isPin: false });
    touch(graph, path);
  }
}

function pathOfEnd(level, end) {
  const names = end.kind === "edge" ? [end.port] : [end.part, end.port];
  return [...level.chain, ...names].join(".");
}

function touch(graph, path) {
  if (!graph.parent.has(path)) graph.parent.set(path, path);
}

function join(graph, first, second) {
  touch(graph, first);
  touch(graph, second);
  graph.parent.set(findRoot(graph, first), findRoot(graph, second));
}

function findRoot(graph, path) {
  let current = path;
  while (graph.parent.get(current) !== current)
    current = graph.parent.get(current);
  return current;
}

// ------------------------------------------------------------------ launch and capture

/** {launch, capture, via} for a connection that is not a clock's; none for a clock's. */
function pairsOf(members, graph) {
  const ends = members
    .map((path) => graph.ends.get(path))
    .filter((end) => end && !model.isExcludedFromHdl(end.port));
  if (ends.length < 2 || ends.some((end) => isClockEnd(end))) return [];
  const via = members.filter((path) => !graph.ends.has(path)).sort(byDepth);
  const drivers = ends.filter((end) => drives(end));
  const launch = drivers[0] || ends[0];
  return ends
    .filter((end) => end !== launch)
    .map((capture) => ({ launch, capture, via }));
}

function byDepth(first, second) {
  return first.split(".").length - second.split(".").length;
}

function isClockEnd(end) {
  return nets.catOfUsage(end.port) === "clock";
}

/**
 * It drives the connection: a port def's own side (the conjugate role,
 * `conjugateOf`, or a port written `conjugated`, receives); an FPGA pin the
 * other way round, as seen inside the FPGA.
 */
function drives(end) {
  const definition = end.port.type && model.portDef(model.typeKey(end.port));
  const mirrored = Boolean(definition && definition.conjugateOf);
  const receives = mirrored !== Boolean(end.port.conjugated);
  return end.isPin ? receives : !receives;
}

// ------------------------------------------------------------------ an end's clock

/** The end with its clock: {kind: "sync" | "async" | "unknown", path, domain, why}. */
function endWithClock(end, graph, groups) {
  const named = clockNamed(end);
  if (named.kind !== "sync") return { ...end, clock: named };
  return { ...end, clock: clockFrom(end, named.name, { graph, groups }) };
}

/** The clock that `end`'s clock port `name` leads to. */
function clockFrom(end, name, found) {
  const path = clockPathOf(end, name, found.graph);
  if (!path) return unknownClock(`${name} is not connected`);
  const group = clocks.groupOf(found.groups, path);
  return { kind: "sync", path, group, domain: group || path };
}

/** What the port itself says: {kind: "sync", name} or its async or unknown clock. */
function clockNamed(end) {
  const port = end.port;
  if (nets.pairable(port)) return pairedClockNamed(port);
  if (synchronous.isAsynchronous(port)) return { kind: "async" };
  const name = synchronous.synchronousTo(port);
  return name ? { kind: "sync", name } : unknownClock("no clock yet");
}

function pairedClockNamed(port) {
  if (nets.catOfUsage(port) === "reset" && nets.isAsyncReset(port))
    return { kind: "async" };
  const name = nets.pairedClock(port);
  return name ? { kind: "sync", name } : unknownClock("no clock yet");
}

function unknownClock(why) {
  return { kind: "unknown", why };
}

/** The clock the end's clock port leads to, by path; null when it leads to none. */
function clockPathOf(end, name, graph) {
  if (end.isPin) return name;
  const path = [...end.chain, name].join(".");
  const own = graph.ends.get(path);
  if (own && synchronous.isClockOutput(own.port)) return path;
  const members = graph.sets.get(findRoot(graph, path)) || [];
  const source = members.find((member) =>
    isClockSource(graph.ends.get(member)),
  );
  return source || null;
}

/** A leaf's clock output, or an FPGA clock pin. */
function isClockSource(end) {
  if (!end || !isClockEnd(end)) return false;
  return end.isPin
    ? !synchronous.isClockOutput(end.port)
    : synchronous.isClockOutput(end.port);
}

// ------------------------------------------------------------------ inside a part

/**
 * Every leaf part usage with its ports by clock: {chain, defName, sides},
 * each side {end, inputs, outputs}: its clock port's end (with the clock it
 * leads to) and the names of the data ports on that clock.
 */
function partsWithClocks(graph, groups) {
  return graph.leaves.map((leaf) => withSides(leaf, { graph, groups }));
}

function withSides(leaf, found) {
  const sides = new Map();
  const ports = model.portsOfDef(leaf.defName).filter(isDataThrough);
  for (const port of ports) {
    const members = membersOf(found.graph, [...leaf.chain, port.name]);
    if (members.length > 1) addToSide(sides, port, peersOf(found, members));
  }
  const made = [...sides.entries()].map((entry) => sideOf(leaf, entry, found));
  return { ...leaf, sides: made };
}

/**
 * A data port with a clock: on that clock's side, as an input or an
 * output, with the ends that drive it (an input) or that it drives (an
 * output).
 */
function addToSide(sides, port, peers) {
  const named = clockNamed({ port });
  if (named.kind !== "sync") return;
  if (!sides.has(named.name))
    sides.set(named.name, { inputs: [], outputs: [], peers: new Map() });
  const side = sides.get(named.name);
  const isOutput = drives({ port, isPin: false });
  const list = isOutput ? side.outputs : side.inputs;
  list.push(port.name);
  const across = peers.filter((peer) => drives(peer) !== isOutput);
  side.peers.set(port.name, across);
}

/**
 * The paths wired together with the port at `names` (itself too): only
 * itself when it is not wired (a crossing through an unwired port carries
 * nothing). A wire to a subsystem's edge with nothing behind it yet counts.
 */
function membersOf(graph, names) {
  const path = names.join(".");
  if (!graph.parent.has(path)) return [path];
  return graph.sets.get(findRoot(graph, path)) || [path];
}

/** The ends among `members` (parts' ports and pins), with their clocks, for the drawing. */
function peersOf(found, members) {
  const graph = found.graph;
  return members
    .filter((member) => graph.ends.has(member))
    .map((member) => endWithClock(graph.ends.get(member), graph, found.groups));
}

/** Clocks, resets and SYSREF are not data through the part. */
function isDataThrough(port) {
  if (isClockEnd({ port }) || nets.pairable(port)) return false;
  return !model.isExcludedFromHdl(port);
}

function sideOf(leaf, entry, found) {
  const [name, ports] = entry;
  const path = [...leaf.chain, name].join(".");
  const end = found.graph.ends.get(path) || {
    path,
    chain: leaf.chain,
    defName: leaf.defName,
    port: { name },
    isPin: false,
  };
  return { ...ports, end: { ...end, clock: clockFrom(end, name, found) } };
}

/**
 * The crossings inside ClockDomainCrossing parts: one for each pair of its
 * clocks with an input on the first and an output on the second.
 */
function insideCrossings(graph, groups) {
  return partsWithClocks(graph, groups)
    .filter((part) => synchronous.isCrossing(part.defName))
    .flatMap((part) => insidePairs(part));
}

function insidePairs(part) {
  const from = part.sides.filter((side) => side.inputs.length);
  const onto = part.sides.filter((side) => side.outputs.length);
  return from.flatMap((first) =>
    onto
      .filter((second) => isInsideCrossing(first, second))
      .map((second) => insideCrossing(part, first, second)),
  );
}

function isInsideCrossing(first, second) {
  return second !== first && crosses(first.end.clock, second.end.clock);
}

/** "FIFO_1.wr_clk -> FIFO_1.rd_clk", its ports on each side. */
function insideCrossing(part, first, second) {
  const name = part.chain.join(".");
  return {
    key: `${first.end.path} -> ${second.end.path}`,
    launch: first.end,
    capture: second.end,
    via: [],
    inside: {
      part: name,
      inputs: first.inputs,
      outputs: second.outputs,
      feeds: linksOf(first, first.inputs),
      reads: linksOf(second, second.outputs),
    },
    mitigations: [cdcPartClaim(name, part.defName)],
  };
}

/** {port, end}: each end wired to one of `ports` on `side`, for the drawing. */
function linksOf(side, ports) {
  return ports.flatMap((port) =>
    side.peers.get(port).map((end) => ({ port, end })),
  );
}

/**
 * Leaf part usages whose ports use clocks in different clock groups but whose
 * part def is not a ClockDomainCrossing part: {part, defName, clocks}.
 */
export function unmarkedParts(top) {
  const graph = connectionGraph(top);
  const groups = clocks.clockGroups(top);
  return partsWithClocks(graph, groups)
    .filter((part) => !synchronous.isCrossing(part.defName))
    .filter((part) => domainCount(part) > 1)
    .map((part) => ({
      part: part.chain.join("."),
      defName: part.defName,
      clocks: part.sides.map((side) => side.end.port.name),
    }));
}

function domainCount(part) {
  const domains = part.sides
    .filter((side) => side.end.clock.kind === "sync")
    .map((side) => side.end.clock.domain);
  return new Set(domains).size;
}

// ------------------------------------------------------------------ claims and reviews

/**
 * What HA sees on the capture side that may make it safe, as claims for
 * the architect to review: {short, text, reason, defName}.
 */
function mitigationsOf(capture) {
  if (capture.isPin) return [];
  const found = [];
  if (isSynchronizedHere(capture))
    found.push(cdcPartClaim(capture.chain.join("."), capture.defName));
  const declared = declaredMitigation(capture);
  if (declared) found.push(declared);
  else if (synchronous.isAsynchronous(capture.port)) {
    const port = `${capture.defName}.${capture.port.name}`;
    const text = `${port} is asynchronous, but does not say how it copes`;
    found.push({ short: "asynchronous port", text, reason: "" });
  }
  return found;
}

/**
 * A CDC part's claim covers a wire into it only where its port is
 * asynchronous (it synchronizes it); a port on one of its clocks takes
 * that clock like any other part's.
 */
function isSynchronizedHere(capture) {
  if (!synchronous.isCrossing(capture.defName)) return false;
  return capture.clock.kind === "async";
}

/** The part is a ClockDomainCrossing part: its description says how. */
function cdcPartClaim(part, defName) {
  const definition = model.partDef(defName);
  return {
    short: "▣ CDC part",
    text: `${part} is a ClockDomainCrossing part (${defName})`,
    reason: ((definition && definition.doc) || "").trim(),
    defName,
  };
}

/**
 * The capture port's own mitigation (portmitigation.js): {short, text,
 * reason, defName, declared}; null when it says none.
 */
function declaredMitigation(capture) {
  if (synchronous.isCrossing(capture.defName)) return null;
  const said = portMitigation.mitigationOf(capture.port);
  if (!said || !said.kind) return null;
  const port = `${capture.defName}.${capture.port.name}`;
  return {
    short: `${said.kind} (by ${capture.defName})`,
    text: `${port} handles it (${said.kind})`,
    reason: (said.reason || "").trim(),
    defName: capture.defName,
    declared: true,
  };
}

/** The FPGA's CDC reviews, by key: {status, doc}. */
function reviewsOf(top) {
  const definition = model.partDef(top);
  const attributes = (definition && definition.attributes) || [];
  const byKey = new Map();
  for (const attribute of attributes.filter(isReview)) {
    const values = attribute.redefines || {};
    const key = `${values.launch} -> ${values.capture}`;
    byKey.set(key, {
      status: statusOf(values.status),
      doc: attribute.doc || "",
    });
  }
  return byKey;
}

function isReview(attribute) {
  return (
    String(attribute.type || "")
      .split("::")
      .at(-1) === CDC_REVIEW
  );
}

/** "CdcStatus::needsFix" -> "needsFix"; none: TO_REVIEW. */
function statusOf(value) {
  const text = value && typeof value === "object" ? value.expr : value;
  return text ? String(text).split("::").at(-1) : TO_REVIEW;
}

/**
 * Its review: only the architect's own (a claim is never a status); and
 * the claims' reasons, offered as its justification.
 */
function withReview(crossing, reviews) {
  const review = reviews.get(crossing.key) || NO_REVIEW;
  const suggestion = suggestionOf(crossing);
  const made = { ...crossing, review, status: review.status, suggestion };
  made.problems = problemsOf(made);
  return made;
}

const NO_REVIEW = { status: TO_REVIEW, doc: "" };

/** The claims' reasons, one a line: "" when no claim gives one. */
function suggestionOf(crossing) {
  return crossing.mitigations
    .map((each) => each.reason)
    .filter(Boolean)
    .join("\n");
}

export function statusText(crossing) {
  return STATUS_TEXT[crossing.status];
}

/** A clock not known; accepted without a justification. */
function problemsOf(crossing) {
  const problems = [];
  for (const end of [crossing.launch, crossing.capture]) {
    if (end.clock.kind === "unknown")
      problems.push(`${end.path}: ${end.clock.why}`);
  }
  if (isAccepted(crossing.status) && !crossing.review.doc.trim())
    problems.push("accepted without a justification");
  return problems;
}

export function isAccepted(status) {
  return status === "mitigated" || status === "notNeeded";
}

// ------------------------------------------------------------------ for the list

/** "sys_clk_group", "PS.sys_clk_100mhz" (in no group), "(asynchronous)", "(no clock yet)". */
export function clockText(clock) {
  if (clock.kind === "async") return "(asynchronous)";
  if (clock.kind === "unknown") return `(${clock.why})`;
  return clock.group || `${clock.path} (in no group)`;
}

/** {all, toReview, needsFix, accepted} for the header. */
export function crossingCounts(found) {
  return {
    all: found.length,
    toReview: found.filter((each) => each.status === TO_REVIEW).length,
    needsFix: found.filter((each) => each.status === "needsFix").length,
    accepted: found.filter((each) => isAccepted(each.status)).length,
  };
}

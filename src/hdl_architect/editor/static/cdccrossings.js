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
// What HA can see as a mitigation, and only as a claim to review: the
// capture's part def is a ClockDomainCrossing part; its port is
// asynchronous. When that port says how its part copes (a CdcMitigation
// and its reason, portmitigation.js; the user, 2026-12-11), every crossing
// into it is mitigated by the part, its reason the justification; a
// crossing's own review still overrides it.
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
  const pairs = [...graph.sets.values()].flatMap((members) =>
    pairsOf(members, graph),
  );
  return pairs
    .map((pair) => crossingOf(pair, graph, groups))
    .filter(Boolean)
    .map((crossing) => withReview(crossing, reviews));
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
  };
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
  const graph = { ends: new Map(), parent: new Map(), sets: new Map() };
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
  const path = clockPathOf(end, named.name, graph);
  if (!path)
    return { ...end, clock: unknownClock(`${named.name} is not connected`) };
  const group = clocks.groupOf(groups, path);
  const clock = { kind: "sync", path, group, domain: group || path };
  return { ...end, clock };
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

// ------------------------------------------------------------------ mitigations and reviews

/**
 * What HA sees on the capture side that may make it safe (to be reviewed):
 * {short, text}.
 */
function mitigationsOf(capture) {
  if (capture.isPin) return [];
  const found = [];
  const part = capture.chain.join(".");
  if (synchronous.isCrossing(capture.defName)) {
    const text = `${part} is a ClockDomainCrossing part (${capture.defName})`;
    found.push({ short: "▣ CDC part", text });
  }
  const declared = declaredMitigation(capture);
  if (declared) found.push(declared);
  else if (synchronous.isAsynchronous(capture.port)) {
    const port = `${capture.defName}.${capture.port.name}`;
    const text = `${port} is asynchronous, but does not say how it copes`;
    found.push({ short: "asynchronous port", text });
  }
  return found;
}

/**
 * The capture port's own mitigation (portmitigation.js): {short, text,
 * byPart, reason}; null when it says none.
 */
function declaredMitigation(capture) {
  const said = portMitigation.mitigationOf(capture.port);
  if (!said || !said.kind) return null;
  const port = `${capture.defName}.${capture.port.name}`;
  return {
    short: `${said.kind} (by ${capture.defName})`,
    text: `${port} handles it (${said.kind})`,
    byPart: capture.defName,
    reason: said.reason,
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
 * Its review: its own CdcReview with a status; else, when the capture port
 * says how its part copes, mitigated by that part (its reason the
 * justification); else to review (keeping a justification typed already).
 */
function withReview(crossing, reviews) {
  const own = reviews.get(crossing.key);
  const review = ownStatus(own) || partReview(crossing) || own || NO_REVIEW;
  const made = { ...crossing, review, status: review.status };
  made.problems = problemsOf(made);
  return made;
}

const NO_REVIEW = { status: TO_REVIEW, doc: "" };

/** Its own review, if it has a status: one with only a justification hands it back. */
function ownStatus(review) {
  return review && review.status !== TO_REVIEW ? review : null;
}

function partReview(crossing) {
  const declared = crossing.mitigations.find((each) => each.byPart);
  if (!declared) return null;
  return { status: "mitigated", doc: declared.reason, byPart: declared.byPart };
}

/** "Accepted: mitigated (by PS)" when the part's port says so. */
export function statusText(crossing) {
  const text = STATUS_TEXT[crossing.status];
  return crossing.review.byPart
    ? `${text} (by ${crossing.review.byPart})`
    : text;
}

/** A clock not known; accepted without a justification. */
function problemsOf(crossing) {
  const problems = [];
  for (const end of [crossing.launch, crossing.capture]) {
    if (end.clock.kind === "unknown")
      problems.push(`${end.path}: ${end.clock.why}`);
  }
  if (isAccepted(crossing.status) && !crossing.review.doc.trim())
    problems.push(noJustification(crossing));
  return problems;
}

function noJustification(crossing) {
  const part = crossing.review.byPart;
  if (!part) return "accepted without a justification";
  return `${part}.${crossing.capture.port.name} says how it copes, but not why: no reason yet`;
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

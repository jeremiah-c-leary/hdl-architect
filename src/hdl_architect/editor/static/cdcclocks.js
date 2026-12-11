// HA 2: the clocks of the FPGA and its clock groups, for the CDC window
// (cdcwindow.js). Reading only; the changes are core/clock_group_ops.py's.
//
// A clock is every clock that starts or is made in the FPGA: a clock pin of
// the FPGA ("ps_ref_clk"), and each clock output of a leaf part, at any
// depth ("PS.sys_clk_100mhz", "SUB.pll.clk"). A clock that only passes
// through a subsystem is not one.
//
// Where a clock comes from (its trace) alternates two steps until a clock
// starts: inside a leaf part, its Derived from (@DerivedFrom) names the
// clock input; between parts, the wire (connect, or bind across a
// subsystem's edge) names what drives that input. It stops at an FPGA pin
// or a "Source clock" (@ClockSource): the clock's root. It stops early,
// with the problem, at a clock arc not set, an input not wired, or a loop.
//
// A clock group (the user, 2026-12-10) is an attribute usage of the FPGA's
// part def typed ClockGroup: its doc the justification, its `clocks` the
// paths of its clocks.
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as synchronous from "./synchronous.js";

const CLOCK_GROUP = "ClockGroup";
const CLOCKS = "clocks";
const BOARD_KIND = "HwPart";
/** Deeper than this, a subsystem's parts are not looked at (a cycle of part defs). */
const MAX_DEPTH = 12;

// ------------------------------------------------------------------ the clocks

/**
 * The FPGA's clocks, pins first, then by part in sheet order:
 * {path, freq, kind: "pin" | "output", defName, trace}.
 */
export function clockRows(top) {
  const rows = clockList(top);
  for (const row of rows) row.trace = traceClock(row.start);
  return rows;
}

/** The FPGA's clocks, as clockRows, without where they come from. */
function clockList(top) {
  const rows = clockPins(top).map((port) => pinRow(top, port));
  collectOutputs({ sheet: top, chain: [] }, rows);
  return rows;
}

/**
 * The paths of the clocks made inside the FPGA ("PS.sys_clk_100mhz"): what
 * a pin of the FPGA may be synchronous to, besides its clock pins (the
 * user, 2026-12-11: those clocks never reach the FPGA's boundary).
 */
export function innerClockPaths(top) {
  return clockList(top)
    .filter((row) => row.kind === "output")
    .map((row) => row.path);
}

/** The FPGA's own clock inputs: where clocks come in from the board. */
function clockPins(top) {
  return model.portsOfDef(top).filter((port) => {
    const info = nets.globalInfo(top, { kind: "edge", port: port.name });
    return info && info.cat === "clock" && info.source;
  });
}

function pinRow(top, port) {
  const start = {
    chain: [],
    sheet: top,
    end: { kind: "edge", port: port.name },
  };
  return { path: port.name, freq: frequencyOf(port), kind: "pin", start };
}

/** Each leaf part's clock outputs, through the subsystems. */
function collectOutputs(level, rows) {
  if (level.chain.length > MAX_DEPTH) return;
  for (const part of model.partsOf(level.sheet)) {
    const defName = model.partType(level.sheet, part.name);
    if (model.isSheet(defName)) {
      const chain = [...level.chain, { sheet: level.sheet, part: part.name }];
      collectOutputs({ sheet: defName, chain }, rows);
    } else if (model.kindOf(defName) !== BOARD_KIND) {
      rows.push(...outputRows(level, part.name, defName));
    }
  }
}

function outputRows(level, partName, defName) {
  return model
    .portsOfDef(defName)
    .filter((port) => synchronous.isClockOutput(port))
    .map((port) => {
      const end = { kind: "part", part: partName, port: port.name };
      const start = { ...level, end };
      return {
        path: pathOf(start),
        freq: frequencyOf(port),
        kind: "output",
        defName,
        start,
      };
    });
}

function frequencyOf(port) {
  const value = port.redefines && port.redefines.frequency_hz;
  return typeof value === "number" ? value : null;
}

/** "PS.sys_clk_100mhz": the parts on the way from the FPGA, then the end. */
function pathOf(position) {
  const names = position.chain.map((step) => step.part);
  return [...names, model.endStr(position.end)].join(".");
}

// ------------------------------------------------------------------ where a clock comes from

/**
 * {root, hops, problem, arcOf}: `root` the path where it starts (null when
 * the trace stopped early, with `problem`); `hops` the clock inputs it was
 * derived through ("PS.ref_clk"); `arcOf` the part def whose clock arc is
 * not set, when that is the problem.
 */
export function traceClock(start) {
  const trace = { root: null, hops: [], problem: null, arcOf: null };
  const seen = new Set();
  let position = start;
  while (position && !trace.root && !trace.problem) {
    const path = pathOf(position);
    if (seen.has(path)) trace.problem = `a loop through ${path}`;
    seen.add(path);
    position = trace.problem ? null : stepBack(position, trace);
  }
  return trace;
}

/** One step towards the root: the next position, or null (root or problem set). */
function stepBack(position, trace) {
  if (position.end.kind === "edge") return outOfSheet(position, trace);
  const defName = model.partType(position.sheet, position.end.part);
  if (model.isSheet(defName)) return intoSheet(position, defName, trace);
  return throughLeaf(position, defName, trace);
}

/** A sheet's clock input: what drives it on the sheet above; the FPGA's: a pin. */
function outOfSheet(position, trace) {
  if (!position.chain.length) {
    trace.root = pathOf(position);
    return null;
  }
  const parent = position.chain.at(-1);
  const end = { kind: "part", part: parent.part, port: position.end.port };
  const above = {
    chain: position.chain.slice(0, -1),
    sheet: parent.sheet,
    end,
  };
  return driverOf(above, trace);
}

/** A subsystem's clock output: what drives it inside. */
function intoSheet(position, defName, trace) {
  const chain = [
    ...position.chain,
    { sheet: position.sheet, part: position.end.part },
  ];
  const end = { kind: "edge", port: position.end.port };
  return driverOf({ chain, sheet: defName, end }, trace);
}

/** A leaf's clock output: its clock arc. */
function throughLeaf(position, defName, trace) {
  const port = model
    .portsOfDef(defName)
    .find((each) => each.name === position.end.port);
  const input = port && synchronous.arcChoiceOf(defName, port);
  if (input === synchronous.SOURCE_CHOICE) {
    trace.root = pathOf(position);
    return null;
  }
  if (!input) {
    trace.problem = `the clock arc of ${pathOf(position)} is not set`;
    trace.arcOf = defName;
    return null;
  }
  const end = { kind: "part", part: position.end.part, port: input };
  const inputPosition = { ...position, end };
  trace.hops.push(pathOf(inputPosition));
  return driverOf(inputPosition, trace);
}

/** What drives the clock input at `position` on its sheet; null and a problem if nothing. */
function driverOf(position, trace) {
  const net = nets.netsOf(position.sheet).byEnd[model.endStr(position.end)];
  if (net && net.src) return { ...position, end: net.src };
  trace.problem = `${pathOf(position)} is not connected`;
  return null;
}

// ------------------------------------------------------------------ the groups

/** The FPGA's clock groups, in order: {name, doc, clocks}. */
export function clockGroups(top) {
  const definition = model.partDef(top);
  const attributes = (definition && definition.attributes) || [];
  return attributes.filter(isClockGroup).map((attribute) => ({
    name: attribute.name,
    doc: attribute.doc || "",
    clocks: clocksOf(attribute),
  }));
}

function isClockGroup(attribute) {
  return (
    String(attribute.type || "")
      .split("::")
      .at(-1) === CLOCK_GROUP
  );
}

function clocksOf(attribute) {
  const values = attribute.redefines || {};
  return Array.isArray(values[CLOCKS]) ? values[CLOCKS] : [];
}

/** The group a clock is in: its name, or "". */
export function groupOf(groups, path) {
  const found = groups.find((group) => group.clocks.includes(path));
  return found ? found.name : "";
}

/** What is wrong with a group: no justification, clocks from different roots, unknown clocks. */
export function groupProblems(group, rows) {
  const problems = [];
  if (!group.doc.trim())
    problems.push("no justification yet: why are these clocks synchronous?");
  const roots = rootsOf(group, rows);
  if (roots.length > 1) problems.push(`no common source: ${roots.join(", ")}`);
  const unknown = group.clocks.filter(
    (path) => !rows.some((row) => row.path === path),
  );
  if (unknown.length)
    problems.push(`not a clock of the FPGA: ${unknown.join(", ")}`);
  return problems;
}

function rootsOf(group, rows) {
  const members = rows.filter((row) => group.clocks.includes(row.path));
  const roots = members.map((row) => row.trace.root).filter(Boolean);
  return [...new Set(roots)];
}

/** What is wrong with a clock's row: not in a group, its trace stopped. */
export function rowProblems(row, groups) {
  const problems = [];
  if (!groupOf(groups, row.path)) problems.push("not in a clock group");
  if (row.trace.problem) problems.push(row.trace.problem);
  return problems;
}

// ------------------------------------------------------------------ the numbers

/**
 * {clocks, ungrouped, groups, unjustified, arcs, arcsSet}: arcs counted
 * once per part def's clock output, however many parts use it.
 */
export function statistics(top) {
  const rows = clockRows(top);
  const groups = clockGroups(top);
  const arcs = arcCounts(rows);
  return {
    clocks: rows.length,
    ungrouped: rows.filter((row) => !groupOf(groups, row.path)).length,
    groups: groups.length,
    unjustified: groups.filter((group) => !group.doc.trim()).length,
    arcs: arcs.all,
    arcsSet: arcs.set,
  };
}

function arcCounts(rows) {
  const outputs = new Map();
  for (const row of rows.filter((each) => each.kind === "output")) {
    const port = row.start.end.port;
    outputs.set(`${row.defName}.${port}`, { defName: row.defName, port });
  }
  const set = [...outputs.values()].filter((each) => arcIsSet(each));
  return { all: outputs.size, set: set.length };
}

function arcIsSet(output) {
  const port = model
    .portsOfDef(output.defName)
    .find((each) => each.name === output.port);
  return Boolean(port && synchronous.arcChoiceOf(output.defName, port));
}

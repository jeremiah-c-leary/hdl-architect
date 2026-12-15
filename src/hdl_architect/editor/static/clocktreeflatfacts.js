// HA 2: what the clock tree window's Flat view shows (clocktreeflat.js draws
// it). The same rules as the SDD's drawing/clock_tree.py and
// core/clock_nets.py, written again here so that the editor depends on no
// generator (the user, 2026-12-14). tests/ha2/clocktreeflat.test.mjs checks
// that the two draw the same tree.
//
// A start is a clock (or reset) that starts in the design: a clock input of
// the sheet (an FPGA pin), or a leaf part's output, at any depth. A
// generator is a leaf with such an output (PS, a PLL); what it takes is the
// starts reaching its inputs. A group is the leaf part usages that take
// exactly the same starts; a generator taking its own clock back in is
// listed in that clock's group with the port: "PS (FPD_CSR_1_CLK)".
//
// A place is an end on a sheet: {chain, sheet, end}, the chain the
// {sheet, part} steps from the top.
import * as model from "./model.js";
import * as nets from "./nets.js";

const BOARD_KIND = "HwPart";
/** Deeper than this, a subsystem's parts are not looked at (a cycle of part defs). */
const MAX_DEPTH = 12;
/** A frame's leaves come in this order of kinds, then the rest (as the deployment diagram). */
const KIND_ORDER = [
  "HardMacro",
  "RegisterFile",
  "Crossbar",
  "ClockDomainCrossing",
];

/**
 * The flat tree of `top` for `category` ("clock" or "reset"):
 * {top, starts, generators, taken, groups}. `generators` and `taken` map a
 * part path to start indexes; `groups` is [{key, members}] in drawing order.
 */
export function flatTree(top, category) {
  const tree = {
    top,
    starts: startsOf(top, category),
    generators: new Map(),
    taken: new Map(),
    groups: new Map(),
  };
  findGenerators(tree);
  findConsumers(tree);
  return { ...tree, groups: orderedGroups(tree) };
}

// ------------------------------------------------------------------ places

/** "CLK_RST_CTRL.RST_SYNC_100M.rst_out": the parts on the way, then the end. */
export function pathOf(place) {
  const names = place.chain.map((step) => step.part);
  return [...names, model.endStr(place.end)].join(".");
}

/** "CLK_RST_CTRL.RST_SYNC_100M": the part's path, for a part's port. */
export function partPathOf(place) {
  const names = place.chain.map((step) => step.part);
  return [...names, place.end.part].join(".");
}

function hasParts(defName) {
  return model.partsOf(defName).length > 0;
}

function isStartAt(sheet, end, category) {
  const info = nets.globalInfo(sheet, end);
  return Boolean(info) && info.cat === category && info.source;
}

// ------------------------------------------------------------------ the starts

/** The sheet's own inputs (pins), then each leaf's outputs, depth first. */
function startsOf(top, category) {
  const pins = model
    .portsOfDef(top)
    .map((port) => ({ kind: "edge", port: port.name }))
    .filter((end) => isStartAt(top, end, category))
    .map((end) => pinStart(top, end));
  const outputs = [];
  leafOutputs({ chain: [], sheet: top, category }, outputs);
  return [...pins, ...outputs];
}

function pinStart(top, end) {
  const usage = model.portsOfDef(top).find((port) => port.name === end.port);
  return { place: { chain: [], sheet: top, end }, usage, isPin: true };
}

function leafOutputs(level, found) {
  for (const part of model.partsOf(level.sheet)) {
    const defName = model.partType(level.sheet, part.name);
    if (hasParts(defName)) subsystemOutputs(level, part, found);
    else if (!model.partGenerals(defName).has(BOARD_KIND))
      found.push(...outputsOf(level, part.name, defName));
  }
}

function subsystemOutputs(level, part, found) {
  if (level.chain.length < MAX_DEPTH) leafOutputs(inner(level, part), found);
}

function inner(level, part) {
  const chain = [...level.chain, { sheet: level.sheet, part: part.name }];
  const sheet = model.partType(level.sheet, part.name);
  return { ...level, chain, sheet };
}

function outputsOf(level, partName, defName) {
  return model
    .portsOfDef(defName)
    .filter((port) => {
      const end = { kind: "part", part: partName, port: port.name };
      return isStartAt(level.sheet, end, level.category);
    })
    .map((port) => ({
      place: {
        chain: level.chain,
        sheet: level.sheet,
        end: { kind: "part", part: partName, port: port.name },
      },
      usage: port,
      isPin: false,
    }));
}

// ------------------------------------------------------------------ what a start feeds

/** The leaf inputs a start's net reaches, down into and up out of subsystems. */
export function feeds(place) {
  const found = [];
  walkSinks(place, { found, seen: new Set() });
  return found;
}

function walkSinks(place, walk) {
  for (const end of membersOf(place)) {
    const step = { chain: place.chain, sheet: place.sheet, end };
    const key = `${place.sheet}|${pathOf(step)}`;
    if (skipped(place, step, walk.seen.has(key))) continue;
    walk.seen.add(key);
    followSink(step, walk);
  }
}

function skipped(place, step, seen) {
  if (seen || model.endStr(step.end) === model.endStr(place.end)) return true;
  return nets.globalInfo(place.sheet, step.end).source;
}

function membersOf(place) {
  const net = nets.netsOf(place.sheet).byEnd[model.endStr(place.end)];
  return net ? net.members : [place.end];
}

function followSink(step, walk) {
  if (step.end.kind === "edge") {
    if (step.chain.length) walkSinks(abovePlace(step), walk);
    return;
  }
  const defName = model.partType(step.sheet, step.end.part);
  if (!hasParts(defName)) walk.found.push(step);
  else if (step.chain.length < MAX_DEPTH) walkSinks(insidePlace(step), walk);
}

/** A subsystem's port, seen from inside, as a part's port on the sheet above. */
function abovePlace(step) {
  const parent = step.chain.at(-1);
  const end = { kind: "part", part: parent.part, port: step.end.port };
  return { chain: step.chain.slice(0, -1), sheet: parent.sheet, end };
}

/** A subsystem part's port, as the subsystem's own port inside it. */
function insidePlace(step) {
  const chain = [...step.chain, { sheet: step.sheet, part: step.end.part }];
  const sheet = model.partType(step.sheet, step.end.part);
  return { chain, sheet, end: { kind: "edge", port: step.end.port } };
}

// ------------------------------------------------------------------ generators and groups

function findGenerators(tree) {
  tree.starts.forEach((start, index) => {
    if (start.isPin) return;
    const part = partPathOf(start.place);
    if (!tree.generators.has(part)) tree.generators.set(part, []);
    tree.generators.get(part).push(index);
  });
}

function findConsumers(tree) {
  const consumed = new Map();
  tree.starts.forEach((start, index) => {
    for (const sink of feeds(start.place))
      addSink(tree, { index, sink }, consumed);
  });
  for (const [part, indexes] of consumed) {
    const key = [...indexes].sort((first, second) => first - second);
    addMember(tree, key, memberOf(tree, part, lastName(part)));
  }
}

function addSink(tree, reached, consumed) {
  const { index, sink } = reached;
  const part = partPathOf(sink);
  if (!tree.generators.has(part)) {
    if (!consumed.has(part)) consumed.set(part, new Set());
    consumed.get(part).add(index);
  } else if (tree.generators.get(part).includes(index)) {
    const label = `${lastName(part)} (${sink.end.port})`;
    addMember(tree, [index], memberOf(tree, part, label));
  } else {
    addTaken(tree, part, index);
  }
}

function addTaken(tree, part, index) {
  if (!tree.taken.has(part)) tree.taken.set(part, []);
  if (!tree.taken.get(part).includes(index)) tree.taken.get(part).push(index);
}

function addMember(tree, key, member) {
  const text = key.join(",");
  if (!tree.groups.has(text)) tree.groups.set(text, { key, members: [] });
  tree.groups.get(text).members.push(member);
}

function memberOf(tree, part, label) {
  return { partPath: part, label, defName: defAt(tree.top, part) };
}

export function lastName(path) {
  return path.split(".").at(-1);
}

/** The part def of the part at `partPath` under `top`. */
export function defAt(top, partPath) {
  let sheet = top;
  for (const name of partPath.split(".")) sheet = model.partType(sheet, name);
  return sheet;
}

/** The groups by key (as the SDD sorts them), each group's members in deployment order. */
function orderedGroups(tree) {
  const order = deploymentOrder(tree.top);
  const rank = (member) => order.get(member.partPath) ?? 0;
  const groups = [...tree.groups.values()].sort(compareKeys);
  for (const group of groups)
    group.members.sort((first, second) => rank(first) - rank(second));
  return groups;
}

function compareKeys(first, second) {
  const length = Math.min(first.key.length, second.key.length);
  for (let slot = 0; slot < length; slot++)
    if (first.key[slot] !== second.key[slot])
      return first.key[slot] - second.key[slot];
  return first.key.length - second.key.length;
}

// ------------------------------------------------------------------ the deployment diagram's order

/** Each part path, numbered: a sheet's leaves (by kind), then each subsystem and its own. */
function deploymentOrder(top) {
  const order = new Map();
  numberFrame({ defName: top, prefix: "", depth: 0 }, order);
  return order;
}

function numberFrame(frame, order) {
  const parts = model
    .partsOf(frame.defName)
    .map((part) => ({
      part,
      defName: model.partType(frame.defName, part.name),
    }))
    .filter((each) => model.partDef(each.defName));
  const leaves = parts.filter((each) => !hasParts(each.defName));
  leaves.sort(
    (first, second) => kindRank(first.defName) - kindRank(second.defName),
  );
  for (const leaf of leaves)
    order.set(frame.prefix + leaf.part.name, order.size);
  if (frame.depth >= MAX_DEPTH) return;
  for (const each of parts.filter((one) => hasParts(one.defName)))
    numberInner(frame, each, order);
}

function numberInner(frame, each, order) {
  order.set(frame.prefix + each.part.name, order.size);
  const prefix = `${frame.prefix}${each.part.name}.`;
  numberFrame({ defName: each.defName, prefix, depth: frame.depth + 1 }, order);
}

function kindRank(defName) {
  const generals = model.partGenerals(defName);
  const rank = KIND_ORDER.findIndex((kind) => generals.has(kind));
  return rank === -1 ? KIND_ORDER.length : rank;
}

// HA 2: where a walk goes next, from the model (no state of its own): the
// last action's exit that nothing takes yet, the part its one wire leads
// to, and what that part can do with what comes in there, for the walk on
// the sheet (actionwalk.js; the user, 2026-11-29, "filter the part usage to
// match what is possible").
//
// A part whose action def has steps of its own (0.16) says its ports there
// (the user, 2026-12-12): it comes in by its first When's port and leaves by
// each of its Thens' ports; the part def's flows say nothing about it.
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";

const EGRESS = "out";

/** A port's readable name ("ETH CSR"), else its identifier. */
export function portLabel(defName, portId) {
  const port = model
    .portsOfDef(defName)
    .find((each) => model.portId(each) === portId);
  if (!port) return portId;
  return model.shown(port);
}

/**
 * Where the action goes next, from its last action's open exit: {from, at,
 * fromEnd, arriving} (`from` {step, port}, `at` {part, port}, `arriving`
 * the item it sends, by its name on the port); null if nowhere (no
 * action yet, no open exit, or back at the sheet's own port). `lastExit`
 * ({step, port}, or null) is the exit picked last, preferred.
 */
export function nextAfter(action, lastExit) {
  const exit = openExit(action, lastExit);
  if (!exit) return null;
  const from = { step: exit.step, port: exit.end.port };
  const fromEnd = model.endStr(exit.end);
  const here = { from, fromEnd, arriving: exit.portItem };
  const fanOut = partEndsOf(exit.end);
  if (fanOut.length > 1) return { ...here, at: null, fanOut };
  const arrival = farEndOf(exit.end);
  if (!arrival || arrival.part === null) return null; // back at the sheet: done
  return { ...here, at: arrival };
}

/** The last action's exit that nothing takes yet: the one picked last, else its first. */
export function openExit(action, lastExit) {
  const last = action.steps.at(-1);
  if (!last || !last.part) return null;
  const open = last.items.filter(
    (line) =>
      line.direction === EGRESS && line.port && !isTaken(action, last, line),
  );
  if (!open.length) return null;
  const picked =
    open.find((line) => isLastExit(lastExit, last, line.port)) || open[0];
  const end = { kind: "part", part: last.part, port: picked.port };
  return { step: last.name, end, portItem: picked.portItem };
}

function isTaken(action, step, line) {
  return action.flows.some(
    (flow) => flow.source === step.name && flow.sourceItem === line.item,
  );
}

function isLastExit(lastExit, step, port) {
  return lastExit && lastExit.step === step.name && lastExit.port === port;
}

/** Where the one wire from a port leads: {part, port}; part null at the sheet's own port. */
export function farEndOf(end) {
  const ends = wireEndsOf(end);
  if (ends.length !== 1) return null; // none, or more than one (a fan-out)
  const far = ends[0];
  return { part: far.kind === "edge" ? null : far.part, port: far.port };
}

/** The parts a port's wires lead to, {part, port} each (a fan-out: more than one). */
export function partEndsOf(end) {
  return wireEndsOf(end)
    .filter((far) => far.kind !== "edge")
    .map((far) => ({ part: far.part, port: far.port }));
}

function wireEndsOf(end) {
  const here = model.endStr(end);
  const ends = [];
  for (const wire of model.wiresOf(state.editor.sheet).wires) {
    if (model.endStr(wire.a) === here) ends.push(wire.b);
    else if (model.endStr(wire.b) === here) ends.push(wire.a);
  }
  return ends;
}

/** Every action the part def performs, one per exit. */
export function allChoices(defName) {
  const definition = model.partDef(defName);
  if (!definition) return [];
  const flows = definition.flows || [];
  return (definition.performs || []).flatMap((perform) =>
    exitsOf(defName, flows, perform),
  );
}

/**
 * "ReceiveFrame → Interrupt": the action def, and the port it leaves by; the
 * perform usage instead of the action def when the part performs it more
 * than once ("forwardWriteToM1 → M1").
 */
export function choiceLabel(defName, choice) {
  const what = performedLabel(defName, choice);
  if (choice.whole) return what;
  if (!choice.exit) return `${what} (leaves by no port)`;
  return `${what} → ${portLabel(defName, choice.exit)}`;
}

function performedLabel(defName, choice) {
  if (performCount(defName, choice.actionDef) > 1) return choice.performedAs;
  return choice.actionDef;
}

/** How many perform usages of an action def the part def has. */
function performCount(defName, actionDef) {
  const definition = model.partDef(defName);
  const performs = (definition && definition.performs) || [];
  return performs.filter((perform) => model.typeKey(perform) === actionDef)
    .length;
}

/** The action defs the part def performs that come in by `port`, one per exit. */
/**
 * What the part does with what comes in by `port`: its actions that take
 * that item (`arriving`, by the port item's name: a write response, not a
 * read response, both in by M2), else those that take anything in by the
 * port; one per exit.
 */
export function choicesAt(defName, port, arriving) {
  const definition = model.partDef(defName);
  if (!definition) return [];
  const flows = definition.flows || [];
  const performs = definition.performs || [];
  const into = { flows, defName, port, arriving };
  const byItem = performs.filter((perform) => takesItem(perform, into));
  const byPort = performs.filter((perform) => takesAtPort(perform, into));
  const taking = arriving && byItem.length ? byItem : byPort;
  return taking.flatMap((perform) => exitsOf(defName, flows, perform));
}

/** Some part of the sheet, or of a part in it, performs an action def with Steps of its own (0.16). */
export function sheetUsesSteps(sheet) {
  return model.partsOf(sheet).some((part) => {
    const defName = model.partType(sheet, part.name);
    if (performsSteps(defName)) return true;
    if (!defName || !model.partDef(defName)) return false;
    return model.partsOf(defName).length > 0 && sheetUsesSteps(defName);
  });
}

function performsSteps(defName) {
  const definition = model.partDef(defName);
  const performs = (definition && definition.performs) || [];
  return performs.some((perform) => bodyOf(defName, perform));
}

/**
 * "TuneDac starts with a When on prepare_tune": the part's actions with a
 * When on `port` that is not their first, so they cannot start there (the
 * user, 2026-12-12, started the DAC tune at start_tune and read only
 * "nothing it performs comes in by this port").
 */
export function laterWhensAt(defName, port) {
  const definition = model.partDef(defName);
  const performs = (definition && definition.performs) || [];
  return performs
    .map((perform) => bodyOf(defName, perform))
    .filter((action) => action && waitsLaterAt(action, port))
    .map(
      (action) =>
        `${action.name} starts with a When on ${firstAccept(action).via}`,
    );
}

function waitsLaterAt(action, port) {
  const accepts = portSteps(action.steps).filter((step) => step.accept);
  return (
    accepts.slice(1).some((step) => step.via === port) &&
    accepts[0].via !== port
  );
}

/** It takes the item arriving at the port (`into`: the flows, the part def, the port, the item): its first When's, or the flows say so. */
function takesItem(perform, into) {
  const first = firstAccept(bodyOf(into.defName, perform));
  if (!first)
    return comesInBy(into.flows, perform.name, `${into.port}.${into.arriving}`);
  return first.via === into.port && fitsArriving(into, first.accept);
}

/** It takes something in by the port: its first When's, or the part def's flows say so. */
function takesAtPort(perform, into) {
  const first = firstAccept(bodyOf(into.defName, perform));
  if (!first) return comesInBy(into.flows, perform.name, into.port);
  return first.via === into.port;
}

/** The perform's action def (read in part def `defName`), if it has steps of its own (0.16); else null. */
function bodyOf(defName, perform) {
  const action = model.actionDef(perform.type, defName);
  if (!action || !portSteps(action.steps || []).length) return null;
  return action;
}

/** Its accepts and sends, inside loops and forks too, in order. */
function portSteps(steps) {
  return steps.flatMap((step) => {
    if (step.loop) return portSteps(step.loop);
    if (step.fork) return portSteps(step.fork);
    return step.accept || step.send ? [step] : [];
  });
}

/** The body's first accept (a When); null if none. */
function firstAccept(action) {
  if (!action) return null;
  return portSteps(action.steps).find((step) => step.accept) || null;
}

/** The port's item arriving (by its name there) is the item def the When takes, or a kind of it. */
function fitsArriving(into, acceptDef) {
  if (!into.arriving) return true;
  const port = model
    .portsOfDef(into.defName)
    .find((each) => model.portId(each) === into.port);
  const item = port
    ? portItems.portItems(port).find((each) => each.name === into.arriving)
    : null;
  if (!item) return true;
  const arrivingDef = model.typeKey(item);
  return (
    model.travelsAs(arrivingDef, acceptDef) ||
    model.travelsAs(acceptDef, arrivingDef)
  );
}

/** `flow from port.item to perform.item;`: by the port (`csr`), or that item of it (`csr.write`). */
function comesInBy(flows, performName, end) {
  return flows.some(
    (flow) =>
      (flow.from === end || head(flow.from) === end) &&
      head(flow.to) === performName,
  );
}

/** One choice per port the perform's items leave by (`flow from perform.item to port.item;`); one in all for an action def with Steps (0.16). */
function exitsOf(defName, flows, perform) {
  const actionDef = model.typeKey(perform);
  const performedAs = perform.name;
  // Steps of its own: one choice, its Steps say every port (scenarioseq.js).
  if (bodyOf(defName, perform))
    return [{ actionDef, performedAs, exit: null, whole: true }];
  const ports = new Set(model.portsOfDef(defName).map(model.portId));
  const exits = exitPorts(flows, perform).filter((port) => ports.has(port));
  const unique = [...new Set(exits)];
  if (!unique.length) return [{ actionDef, performedAs, exit: null }];
  return unique.map((exit) => ({ actionDef, performedAs, exit }));
}

function exitPorts(flows, perform) {
  return flows
    .filter((flow) => head(flow.from) === perform.name)
    .map((flow) => head(flow.to));
}

function head(ref) {
  return ref.split(".")[0];
}

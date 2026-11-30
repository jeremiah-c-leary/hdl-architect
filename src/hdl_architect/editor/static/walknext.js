// HA 2: where a walk goes next, from the model (no state of its own): the
// last action's exit that nothing takes yet, the part its one wire leads
// to, and what that part can do with what comes in there. Shared by the
// walk on the sheet (actionwalk.js) and the Steps table's + Action
// (actionstable.js: the user, 2026-11-29, "filter the part usage to match
// what is possible").
import * as actionHops from "./actionhops.js";
import * as model from "./model.js";
import * as state from "./state.js";

const EGRESS = "out";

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
  const arrival = farEndOf(exit.end);
  if (!arrival || arrival.part === null) return null; // back at the sheet: done
  const from = { step: exit.step, port: exit.end.port };
  const fromEnd = model.endStr(exit.end);
  return { from, at: arrival, fromEnd, arriving: exit.portItem };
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
  const here = model.endStr(end);
  const ends = [];
  for (const wire of model.wiresOf(state.editor.sheet).wires) {
    if (model.endStr(wire.a) === here) ends.push(wire.b);
    else if (model.endStr(wire.b) === here) ends.push(wire.a);
  }
  if (ends.length !== 1) return null; // none, or more than one (not walked)
  const far = ends[0];
  return { part: far.kind === "edge" ? null : far.part, port: far.port };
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
  if (!choice.exit) return `${what} (leaves by no port)`;
  return `${what} → ${actionHops.portLabel(defName, choice.exit)}`;
}

function performedLabel(defName, choice) {
  if (performCount(defName, choice.actionDef) > 1) return choice.performedAs;
  return choice.actionDef;
}

/** How many perform usages of an action def the part def has. */
function performCount(defName, actionDef) {
  const definition = model.partDef(defName);
  const performs = (definition && definition.performs) || [];
  return performs.filter(
    (perform) => model.unqualifiedName(perform.type) === actionDef,
  ).length;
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
  const byItem = performs.filter((perform) =>
    comesInBy(flows, perform.name, `${port}.${arriving}`),
  );
  const byPort = performs.filter((perform) =>
    comesInBy(flows, perform.name, port),
  );
  const taking = arriving && byItem.length ? byItem : byPort;
  return taking.flatMap((perform) => exitsOf(defName, flows, perform));
}

/** `flow from port.item to perform.item;`: by the port (`csr`), or that item of it (`csr.write`). */
function comesInBy(flows, performName, end) {
  return flows.some(
    (flow) =>
      (flow.from === end || head(flow.from) === end) &&
      head(flow.to) === performName,
  );
}

/** The ports the perform's items leave by: `flow from perform.item to port.item;`. */
function exitsOf(defName, flows, perform) {
  const actionDef = model.unqualifiedName(perform.type);
  const performedAs = perform.name;
  const ports = new Set(model.portsOfDef(defName).map(model.portId));
  const exits = flows
    .filter((flow) => head(flow.from) === perform.name)
    .map((flow) => head(flow.to))
    .filter((port) => ports.has(port));
  const unique = [...new Set(exits)];
  if (!unique.length) return [{ actionDef, performedAs, exit: null }];
  return unique.map((exit) => ({ actionDef, performedAs, exit }));
}

function head(ref) {
  return ref.split(".")[0];
}

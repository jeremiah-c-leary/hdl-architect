// HA 2: what a port carries (the core's rule is core/port_items.py; this
// reads it to offer choices): the items its interface declares, from what
// the interface specializes too, with in and out swapped for the mirror
// role, and any the port usage declares itself.
import * as model from "./model.js";

const SWAP = { in: "out", out: "in", inout: "inout" };

/** The items an interface (port def) carries. */
export function interfaceItems(portDefName) {
  return itemsSeen(portDefName, new Set());
}

function itemsSeen(name, seen) {
  const definition = unseenPortDef(name, seen);
  if (!definition) return [];
  if (definition.conjugateOf)
    return itemsSeen(definition.conjugateOf, seen).map(swapped);
  const items = [...(definition.items || [])];
  for (const general of definition.specializes || [])
    items.push(...itemsSeen(general, seen));
  return withoutRepeats(items);
}

/** The port def of that name, marked seen; null if none, or seen already. */
function unseenPortDef(name, seen) {
  if (!name) return null;
  const definition = model.portDef(model.keyFor(name));
  if (!definition || seen.has(definition.name)) return null;
  seen.add(definition.name);
  return definition;
}

function swapped(item) {
  return { ...item, direction: SWAP[item.direction] };
}

function withoutRepeats(items) {
  const seen = new Set();
  return items.filter((item) => {
    if (seen.has(item.name)) return false;
    seen.add(item.name);
    return true;
  });
}

/** Every item a port usage carries: its own, then its interface's. */
export function portItems(port) {
  const own = port.items || [];
  const names = new Set(own.map((item) => item.name));
  const inherited = interfaceItems(port.type).filter(
    (item) => !names.has(item.name),
  );
  return [...own, ...inherited];
}

/** The item defs a part def's ports carry that way: item def -> its ports, in port order. */
export function itemDefsCarried(defName, direction) {
  const carried = new Map();
  for (const port of model.portsOfDef(defName))
    addCarried(carried, port, direction);
  return carried;
}

function addCarried(carried, port, direction) {
  const portName = model.portId(port);
  for (const item of portItems(port)) {
    const itemDef = model.typeKey(item);
    if (item.direction !== direction || !itemDef) continue;
    const ports = carried.get(itemDef) || [];
    if (!ports.includes(portName)) ports.push(portName);
    carried.set(itemDef, ports);
  }
}

/** The driving role of an interface: the base of a mirror, else itself. */
export function drivingRole(portDefName) {
  const definition = model.portDef(model.keyFor(portDefName));
  if (definition && definition.conjugateOf)
    return model.keyFor(definition.conjugateOf);
  return model.keyFor(portDefName);
}

/** "csr.write": the port end a performed action's item uses, from the part def's flows; "" if none. */
export function itemPortEnd(defName, perform, item) {
  const ref = `${perform.name}.${item.name}`;
  const ports = new Set(model.portsOfDef(defName).map(model.portId));
  for (const flow of model.partDef(defName).flows || []) {
    const end = flowPortEnd(flow, ref, item.direction);
    if (end && ports.has(end.split(".")[0])) return end;
  }
  return "";
}

function flowPortEnd(flow, ref, direction) {
  if (direction === "in" && flow.to === ref) return flow.from;
  if (direction === "out" && flow.from === ref) return flow.to;
  return null;
}

/**
 * The signals and settings a driving role gets from the port defs it
 * specializes (`ReceiverUartTX :> UartTX`: baud, data, ...), each with
 * `from` (where it is declared); not those it declares itself (the core's
 * rule: core/interface_ops.all_attributes).
 */
export function inheritedAttributes(driver) {
  const own = new Set(
    (driver.attributes || []).map((attribute) => attribute.name),
  );
  return attributesThrough(driver, new Set()).filter(
    (attribute) => !own.has(attribute.name),
  );
}

/** Its generals' attributes, then its own (each marked `from`); the first of a name wins. */
function attributesThrough(definition, seen) {
  if (!definition || seen.has(definition.name)) return [];
  seen.add(definition.name);
  const fromGenerals = (definition.specializes || []).flatMap((general) =>
    attributesThrough(model.portDef(model.keyFor(general)), seen),
  );
  const own = (definition.attributes || []).map((attribute) => ({
    ...attribute,
    from: definition.name,
  }));
  return firstOfEachName([...fromGenerals, ...own]);
}

function firstOfEachName(attributes) {
  const names = new Set();
  return attributes.filter((attribute) => {
    if (names.has(attribute.name)) return false;
    names.add(attribute.name);
    return true;
  });
}

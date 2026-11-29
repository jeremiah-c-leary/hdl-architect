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
  const definition = model.portDef(model.unqualifiedName(name));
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

/** The driving role of an interface: the base of a mirror, else itself. */
export function drivingRole(portDefName) {
  const definition = model.portDef(model.unqualifiedName(portDefName));
  if (definition && definition.conjugateOf)
    return model.unqualifiedName(definition.conjugateOf);
  return model.unqualifiedName(portDefName);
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

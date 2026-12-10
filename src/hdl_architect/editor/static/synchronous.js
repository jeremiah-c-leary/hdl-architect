// HA 2: which clock each port is synchronous to (the user, 2026-12-10:
// groundwork for clock domain crossing). The part def says it for each of
// its ports: one of its own clock ports (in or out), or asynchronous.
//
//   port csr : Axi4LiteSubordinate { @SynchronousTo { clock = "clk"; } }
//   port ext_in : BitIn { @Asynchronous; }
//
// Clock ports need nothing; a reset or SYSREF port says its clock with its
// clock_port setting (nets.js). Any other port with neither is a problem.
// The model change is an operation (core/synchronous_ops.py, via the server).
import * as nets from "./nets.js";
import * as store from "./store.js";

const SYNCHRONOUS_TO = "SynchronousTo";
const ASYNCHRONOUS = "Asynchronous";

/** The list's value for "(asynchronous)"; a clock's is its name. */
export const ASYNCHRONOUS_CHOICE = "(asynchronous)";

/** Every port but a clock, reset or SYSREF (an untyped port too). */
export function needsClock(port) {
  return !nets.catOfUsage(port);
}

/** The part def's clock ports, in or out, by name. */
export function clockNames(defName) {
  return nets.clockPortsOf(defName).map((clock) => clock.name);
}

/** The clock it is synchronous to; null if it names none. */
export function synchronousTo(port) {
  const found = appliedMetadata(port, SYNCHRONOUS_TO);
  return found && found.values ? found.values.clock : null;
}

export function isAsynchronous(port) {
  return !!appliedMetadata(port, ASYNCHRONOUS);
}

function appliedMetadata(port, name) {
  return (port.metadata || []).find(
    (applied) => applied.type.split("::").pop() === name,
  );
}

/** What is wrong with its clock, or null. */
export function clockProblem(defName, port) {
  if (!needsClock(port) || isAsynchronous(port)) return null;
  const clock = synchronousTo(port);
  if (!clock) return "not synchronous to a clock yet";
  if (!clockNames(defName).includes(clock)) {
    return `synchronous to ${clock}, which is not a clock port`;
  }
  return null;
}

/** Its choice in the list: a clock's name, ASYNCHRONOUS_CHOICE, or "" (none yet). */
export function choiceOf(defName, port) {
  if (isAsynchronous(port)) return ASYNCHRONOUS_CHOICE;
  const clock = synchronousTo(port);
  return clockNames(defName).includes(clock) ? clock : "";
}

/** Make the port synchronous to `choice` (a clock's name or ASYNCHRONOUS_CHOICE). */
export function setSynchronousTo(defName, port, choice) {
  const clock = choice === ASYNCHRONOUS_CHOICE ? null : choice;
  return store.applyOp("set_synchronous_to", { def: defName, port, clock });
}

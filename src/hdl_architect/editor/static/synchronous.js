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
//
// A part def that crosses clock domains on purpose says so with a role
// (the user, 2026-12-10), like Crossbar: `part def RstSync :> Rtl,
// ClockDomainCrossing`. Which ports cross is what their clocks say.
import * as model from "./model.js";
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

/**
 * One reset per clock (the user, 2026-12-10): when a reset shares its clock
 * with another, what is wrong; else null.
 */
export function resetProblem(defName, port) {
  if (nets.catOfUsage(port) !== "reset") return null;
  const clock = nets.pairedClock(port);
  if (!clock) return null;
  const resets = resetsOn(defName, clock);
  if (resets.length < 2) return null;
  return `${clock} has more than one reset: ${resets.join(", ")}`;
}

/** The names of the reset ports paired with `clock`. */
function resetsOn(defName, clock) {
  return model
    .portsOfDef(defName)
    .filter((other) => nets.catOfUsage(other) === "reset")
    .filter((other) => nets.pairedClock(other) === clock)
    .map((other) => model.portId(other));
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

// ------------------------------------------------------------------ crossing

const CLOCK_DOMAIN_CROSSING = "ClockDomainCrossing";

/** True when the model has the ClockDomainCrossing part def (it can be marked). */
export function canMarkCrossing() {
  return model.partDef(CLOCK_DOMAIN_CROSSING) !== null;
}

/** A part def that specializes ClockDomainCrossing, directly or through others. */
export function isCrossing(defName) {
  return model.partGenerals(defName).has(CLOCK_DOMAIN_CROSSING);
}

export function setCrossing(defName, isOn) {
  return store.applyOp("set_clock_domain_crossing", {
    def: defName,
    crossing: isOn,
  });
}

/**
 * Its ports by clock, from their own settings: "(asynchronous): rst ·
 * clk: rst_out". Clock ports themselves are left out.
 */
export function crossingText(defName) {
  const byClock = portsByClock(defName);
  return [...byClock]
    .map(([clock, ports]) => `${clock}: ${ports.join(", ")}`)
    .join(" · ");
}

/** How many clock domains its ports are in ("(asynchronous)" counts as one). */
export function domainCount(defName) {
  return portsByClock(defName).size;
}

function portsByClock(defName) {
  const byClock = new Map();
  for (const port of model.portsOfDef(defName)) {
    const clock = clockOfPort(defName, port);
    if (clock === null) continue;
    if (!byClock.has(clock)) byClock.set(clock, []);
    byClock.get(clock).push(model.portId(port));
  }
  return byClock;
}

const NO_CLOCK_YET = "(no clock yet)";

/** A port's clock as its row says it; null for a clock port. */
function clockOfPort(defName, port) {
  if (nets.pairable(port)) return pairedClockOf(port);
  if (!needsClock(port)) return null;
  return choiceOf(defName, port) || NO_CLOCK_YET;
}

/** A reset or SYSREF: its clock_port; an unpaired reset is asynchronous. */
function pairedClockOf(port) {
  const clock = nets.pairedClock(port);
  if (clock) return clock;
  if (nets.catOfUsage(port) === "reset") return ASYNCHRONOUS_CHOICE;
  return NO_CLOCK_YET;
}

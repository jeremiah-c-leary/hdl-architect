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
//
// Clock arcs (the user, 2026-12-10): every clock output of a leaf part def
// says the clock input it is derived from, or that a clock starts there.
//
//   port clk_100 : ClockOut { @DerivedFrom { clock = "refclk"; } }
//   port sys_clk : ClockOut { @ClockSource; }
//
// Neither is a problem: the architect must decide (nothing is chosen for
// them). A sheet's (a container's) clock outputs need none: the wire inside
// is the arc; nor do a board part's (HwPart): CDC is about the FPGA.
import * as cdcClocks from "./cdcclocks.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as store from "./store.js";

const SYNCHRONOUS_TO = "SynchronousTo";
const ASYNCHRONOUS = "Asynchronous";

/** The list's value for "(asynchronous)"; a clock's is its name. */
export const ASYNCHRONOUS_CHOICE = "(asynchronous)";

/**
 * Every port but a clock, reset or SYSREF (an untyped port too), and not
 * one excluded from the HDL: no FPGA logic launches or captures on it (a
 * PS's DDR pins; the user, 2026-12-11).
 */
export function needsClock(port) {
  return !nets.catOfUsage(port) && !model.isExcludedFromHdl(port);
}

/**
 * The clocks its ports may be synchronous to: the part def's clock ports,
 * in or out, by name; for the FPGA, then every clock made inside it, by
 * path (cdcclocks.js; the user, 2026-12-11).
 */
export function clockNames(defName) {
  const own = nets.clockPortsOf(defName).map((clock) => clock.name);
  if (defName !== model.fpgaSheet()) return own;
  return [...own, ...cdcClocks.innerClockPaths(defName)];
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
    return `synchronous to ${clock}, which is not a clock here`;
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

/**
 * A reset that starts at this port with no reset style (the user,
 * 2026-12-14: the SDD's Reset tree says "not set" and warns; so does HA 2).
 * A reset starts at an FPGA pin or at a leaf part's reset output.
 */
export function resetStyleProblem(defName, port) {
  if (!startsReset(defName, port)) return null;
  if (resetStyleOf(port) !== undefined) return null;
  return "reset style not set: synchronous or asynchronous?";
}

function startsReset(defName, port) {
  if (nets.catOfUsage(port) !== "reset") return false;
  if (defName === model.fpgaSheet()) return !isResetOutput(port);
  return isResetOutput(port) && isLeafInTheFpga(defName);
}

function isResetOutput(port) {
  const direction = nets.GLOBAL_DEFS[model.typeKey(port)][1];
  return port.conjugated ? direction === "in" : direction === "out";
}

function isLeafInTheFpga(defName) {
  return !model.isSheet(defName) && model.kindOf(defName) !== BOARD_KIND;
}

function resetStyleOf(port) {
  const values = port.redefines || {};
  if ("synchronous" in values) return values.synchronous;
  return nets.paramOf(port.type, "synchronous");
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

// ------------------------------------------------------------------ clock arcs

const DERIVED_FROM = "DerivedFrom";
const CLOCK_SOURCE = "ClockSource";

/** The list's value for a clock that starts here (@ClockSource); an input's is its name. */
export const SOURCE_CHOICE = "Source clock";

/** A ClockOut port (a ClockIn written `conjugated` counts too). */
export function isClockOutput(port) {
  const known = port.type && nets.GLOBAL_DEFS[model.typeKey(port)];
  if (!known || known[0] !== "clock") return false;
  const direction = known[1];
  return port.conjugated ? direction === "in" : direction === "out";
}

/**
 * A clock output of a leaf part def in the FPGA: the architect must say its
 * arc. Not a sheet's (its wire inside is the arc), nor a board part's (an
 * HwPart, outside the FPGA: its clocks come in at the FPGA's pins).
 */
export function needsArc(defName, port) {
  if (!isClockOutput(port) || model.isSheet(defName)) return false;
  return model.kindOf(defName) !== BOARD_KIND;
}

const BOARD_KIND = "HwPart";

/** The part def's clock inputs, by name: what an output may derive from. */
export function clockInputNames(defName) {
  return nets
    .clockPortsOf(defName)
    .filter((clock) => !isClockOutput(clock))
    .map((clock) => clock.name);
}

/** The input it is derived from; null if it names none. */
export function derivedFrom(port) {
  const found = appliedMetadata(port, DERIVED_FROM);
  return found && found.values ? found.values.clock : null;
}

/** Its choice in the list: an input's name, SOURCE_CHOICE, or "" (not decided). */
export function arcChoiceOf(defName, port) {
  if (appliedMetadata(port, CLOCK_SOURCE)) return SOURCE_CHOICE;
  const input = derivedFrom(port);
  return clockInputNames(defName).includes(input) ? input : "";
}

/** What is wrong with its clock arc, or null. */
export function arcProblem(defName, port) {
  if (!needsArc(defName, port) || arcChoiceOf(defName, port)) return null;
  const input = derivedFrom(port);
  if (input) return `derived from ${input}, which is not a clock input`;
  return "clock arc not defined: derived from which clock input, or a source clock?";
}

/** Make the clock output derived from `choice` (an input's name or SOURCE_CHOICE). */
export function setClockArc(defName, port, choice) {
  const source = choice === SOURCE_CHOICE ? null : choice;
  return store.applyOp("set_clock_arc", { def: defName, port, source });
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

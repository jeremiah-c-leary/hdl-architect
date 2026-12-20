// HA 2: a reset's style (synchronous or asynchronous) belongs to the leaf
// that uses it (the user, 2026-12-20: "there could be a mix of asynchronous
// and synchronous resets depending on the leaves"). Only a leaf's reset
// input takes one; a pin, a subsystem's reset input and a reset output show
// what the leaves they feed say. The core's rules reset_002 and clock_003
// check the same (core/process/clock_rules.py).
import * as model from "./model.js";
import * as nets from "./nets.js";

const BOARD_KIND = "HwPart";
const MAX_DEPTH = 12; // a part def that contains itself

/** True (synchronous), false (asynchronous) or undefined (not set). */
export function resetStyleOf(port) {
  const values = port.redefines || {};
  const value =
    "synchronous" in values
      ? values.synchronous
      : nets.paramOf(port.type, "synchronous");
  return typeof value === "boolean" ? value : undefined;
}

/** A part def that holds logic: not a sheet, not on the board. */
export function isLeaf(defName) {
  if (model.isSheet(defName)) return false;
  return model.kindOf(defName) !== BOARD_KIND;
}

/** A reset port that takes a reset in (from its own part def's side). */
export function isResetInput(port) {
  if (nets.catOfUsage(port) !== "reset") return false;
  const direction = nets.GLOBAL_DEFS[model.typeKey(port)][1];
  return port.conjugated ? direction === "out" : direction === "in";
}

/** Whether this port of this part def says a reset style: a leaf's input. */
export function takesResetStyle(defName, port) {
  return isResetInput(port) && isLeaf(defName);
}

/**
 * Whether the end on `sheet` needs a sampling clock (the problem line, as
 * clock_003): a SYSREF always; a reset only as a leaf's input whose reset
 * style is synchronous.
 */
export function needsSamplingClock(sheet, end) {
  const port = nets.portUsage(sheet, end);
  if (!nets.pairable(port)) return false;
  if (nets.catOfUsage(port) === "sysref") return true;
  if (end.kind !== "part") return false;
  const owner = model.partType(sheet, end.part);
  return takesResetStyle(owner, port) && resetStyleOf(port) === true;
}

/**
 * What a reset input that takes no style of its own shows: the style of the
 * leaf inputs it feeds, "mixed" when they differ, "not set yet" when one has
 * none, "" when it feeds none.
 */
export function leavesStyleText(defName, portName) {
  const styles = new Set(leafStyles(defName, portName, 0));
  if (!styles.size) return "";
  if (styles.has(undefined)) return "not set yet";
  if (styles.size > 1) return "mixed";
  return styles.has(true) ? "synchronous" : "asynchronous";
}

/** The styles of the leaf inputs that the edge port `portName` of sheet
 * `sheet` feeds, down through subsystems. */
function leafStyles(sheet, portName, depth) {
  if (depth > MAX_DEPTH) return [];
  const edge = model.endStr({ kind: "edge", port: portName });
  const net = nets.netsOf(sheet).byEnd[edge];
  if (!net) return [];
  const parts = net.members.filter((end) => end.kind === "part");
  return parts.flatMap((end) => stylesAt(sheet, end, depth));
}

function stylesAt(sheet, end, depth) {
  const owner = model.partType(sheet, end.part);
  const port = nets.portUsage(sheet, end);
  if (!port || !isResetInput(port)) return [];
  if (isLeaf(owner)) return [resetStyleOf(port)];
  if (!model.isSheet(owner)) return [];
  return leafStyles(owner, end.port, depth + 1);
}

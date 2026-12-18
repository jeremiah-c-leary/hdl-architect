// HA 2: the requirements and their allocations, read from the model (SDD
// section 6, slice 3; the user, 2026-12-17, section_6-structure.md Round 9).
// The Requirements mode (requirementsbanner.js, requirementspane.js,
// requirementscenarios.js, requirementmarks.js) shows what this module reads.
//
// A requirement is in the import-owned file (`ha import-requirements`), in a
// package per specification. Its allocations are SysML `allocate` (core/
// requirement_allocations.py):
//   - in the FPGA part def, to a scenario (one of its perform usages) or to
//     a part usage, by its path from the FPGA;
//   - in a part def, `to self`: every usage of the part def.
// A scenario reaches the parts its steps are allocated to (the steps'
// allocations, `allocate perform.step to part.path.perform`).
import * as actionTree from "./actiontree.js";
import * as model from "./model.js";

/** What the mode remembers: the selected requirement, the open ones, the scenario window. */
export const chosen = {
  selected: null,
  open: new Set(),
  scenarioWindow: false,
  traceWindow: false,
};

export const SELF = "self";

// ------------------------------------------------------------------ the requirements

/** Every specification: {name, requirements}, in the files' order. */
export function specifications() {
  const found = [];
  for (const sysmlPackage of model.allSysmlPackages())
    collectSpecifications(sysmlPackage.model.package, found);
  return found;
}

function collectSpecifications(sysmlPackage, found) {
  if (sysmlPackage.requirements && sysmlPackage.requirements.length)
    found.push({
      name: sysmlPackage.name,
      requirements: sysmlPackage.requirements,
    });
  for (const inner of sysmlPackage.packages || [])
    collectSpecifications(inner, found);
}

export function allRequirements() {
  return specifications().flatMap((spec) => spec.requirements);
}

export function requirementNamed(name) {
  return allRequirements().find((each) => each.name === name) || null;
}

/** The FPGA part def (the top): where scenarios and part usages are allocated. */
export function topName() {
  return model.fpgaSheet() || null;
}

// ------------------------------------------------------------------ allocations

/**
 * A requirement's allocations: [{kind, target}], kind "scenario", "part"
 * or "part def"; target a perform usage's name, a part path, or a part def.
 */
export function allocationsOf(requirement) {
  return [...topAllocations(requirement), ...partDefAllocations(requirement)];
}

function topAllocations(requirement) {
  const top = topName();
  if (!top) return [];
  return ownAllocations(top)
    .filter((allocation) => allocation.from === requirement)
    .map((allocation) => ({
      kind: isScenario(allocation.to) ? "scenario" : "part",
      target: allocation.to,
    }));
}

function partDefAllocations(requirement) {
  return model
    .partDefNames()
    .filter((name) => allocatesToSelf(name, requirement))
    .map((name) => ({ kind: "part def", target: name }));
}

function allocatesToSelf(defName, requirement) {
  return ownAllocations(defName).some(
    (allocation) => allocation.from === requirement && allocation.to === SELF,
  );
}

function ownAllocations(defName) {
  const definition = model.partDef(defName);
  return (definition && definition.allocations) || [];
}

/** True when `name` is one of the FPGA's perform usages (a scenario). */
export function isScenario(name) {
  const definition = model.partDef(topName());
  const performs = (definition && definition.performs) || [];
  return performs.some((perform) => perform.name === name);
}

/** How many requirements have at least one allocation. */
export function allocatedCount() {
  return allRequirements().filter((each) => allocationsOf(each.name).length)
    .length;
}

// ------------------------------------------------------------------ scenarios

/** The FPGA's scenarios in their groups (actiontree.js); null without an FPGA. */
export function scenarioTree() {
  const top = topName();
  return top ? actionTree.actionTree(top) : null;
}

/** How many steps a scenario's action def has. */
export function stepCount(actionDefName) {
  const definition = model.actionDef(actionDefName, topName());
  return ((definition && definition.actions) || []).length;
}

/** The part paths (from the FPGA) a scenario's steps are allocated to. */
export function scenarioReach(perform) {
  const reached = new Set();
  for (const allocation of ownAllocations(topName()))
    if (allocation.from.startsWith(`${perform}.`))
      reached.add(partOfStepTarget(allocation.to));
  return [...reached];
}

/** `A.B.PART.perform` -> `A.B.PART`; a bare `PART` stays. */
function partOfStepTarget(target) {
  const names = target.split(".");
  if (names.length === 1) return target;
  return names.slice(0, -1).join(".");
}

/** The other requirements allocated to a scenario. */
export function requirementsOfScenario(perform) {
  return ownAllocations(topName())
    .filter((allocation) => allocation.to === perform)
    .map((allocation) => allocation.from)
    .filter((name) => requirementNamed(name));
}

// ------------------------------------------------------------------ paths

/**
 * The paths from the FPGA to the usages of a sheet's part def: [""] for the
 * FPGA itself; several when the part def is used more than once.
 */
export function sheetPaths(sheet) {
  const top = topName();
  if (!top) return [];
  if (model.sameDefinition({ name: sheet }, { name: top })) return [""];
  return pathsBelow(top, sheet, "");
}

function pathsBelow(defName, sheet, prefix) {
  const found = [];
  for (const part of model.partDef(defName).parts || []) {
    const path = prefix ? `${prefix}.${part.name}` : part.name;
    const partDefName = model.typeKey(part);
    if (model.sameDefinition({ name: partDefName }, { name: sheet }))
      found.push(path);
    else if (model.partDef(partDefName))
      found.push(...pathsBelow(partDefName, sheet, path));
  }
  return found;
}

export function joinPath(prefix, partName) {
  return prefix ? `${prefix}.${partName}` : partName;
}

/** Whether a part def's allocation can be written: only in the FPGA's own file. */
export function isInDesignFile(defName) {
  return model.packageOf(defName) === model.packageOf(topName());
}

// ------------------------------------------------------------------ the trace (6.a, 6.b)

/**
 * The part usages a requirement reaches, by path from the FPGA: allocated
 * to it, through its part def (every usage), or through a scenario's steps
 * (as the SDD's section 6 traces them, sdd/traceability.py).
 */
export function reachedPaths(requirement) {
  const reached = new Set();
  for (const allocation of allocationsOf(requirement))
    for (const path of pathsOfAllocation(allocation)) reached.add(path);
  return [...reached].sort(byLowerCase);
}

function pathsOfAllocation(allocation) {
  if (allocation.kind === "part") return [allocation.target];
  if (allocation.kind === "part def") return sheetPaths(allocation.target);
  return scenarioReach(allocation.target);
}

/** The scenarios a requirement is allocated to whose steps reach no part. */
export function scenariosWithNoSteps(requirement) {
  return allocationsOf(requirement)
    .filter((allocation) => allocation.kind === "scenario")
    .map((allocation) => allocation.target)
    .filter((scenario) => !scenarioReach(scenario).length);
}

/** How many requirements reach at least one part usage. */
export function tracedCount() {
  return allRequirements().filter((each) => reachedPaths(each.name).length)
    .length;
}

/** Every leaf part usage under the FPGA, by path. */
export function leafPaths() {
  const top = topName();
  return top ? leavesBelow(top, "").sort(byLowerCase) : [];
}

function leavesBelow(defName, prefix) {
  const found = [];
  for (const part of model.partDef(defName).parts || []) {
    const path = joinPath(prefix, part.name);
    const definition = model.partDef(model.typeKey(part));
    if (definition && (definition.parts || []).length)
      found.push(...leavesBelow(model.typeKey(part), path));
    else found.push(path);
  }
  return found;
}

function byLowerCase(first, second) {
  return first.toLowerCase().localeCompare(second.toLowerCase());
}

/** The sheet a part usage is drawn on: its parent's part def, or the FPGA. */
export function sheetOfPath(path) {
  let sheet = topName();
  for (const name of path.split(".").slice(0, -1)) {
    const part = (model.partDef(sheet).parts || []).find(
      (each) => each.name === name,
    );
    if (!part) return null;
    sheet = model.typeKey(part);
  }
  return sheet;
}

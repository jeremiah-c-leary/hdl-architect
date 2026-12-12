// HA 2: the open sheet's scenarios, filed in groups (core/action_groups.py,
// schema 0.12). A group is a SysML package inside the sheet's own package,
// `<sheet>Scenarios`, in the file's package (the user, 2026-12-12: each
// sheet its own outline); an action is shown where its action def is filed.
// The numbers (1.0, 1.1, 1.3.2) come from the groups' order: they are not
// in the model.
//
// A node is {name, path, number, depth, groups, actions}; the sheet's own
// package is the root (path [], no number). An action is {perform,
// actionDef, readable, fixed}: fixed when its action def is in another file,
// so it cannot be filed here (it is listed with the root's).
import * as model from "./model.js";

/** A sheet's own package for its groups: `<sheet>Scenarios`. */
const SHEET_PACKAGE_SUFFIX = "Scenarios";

/** The tree of the sheet's actions; null if the sheet is no part def. */
export function actionTree(sheet) {
  const definition = model.partDef(sheet);
  if (!definition) return null;
  const unfiled = performsByDef(definition);
  const own = sheetPackage(sheet) || { name: sheetPackageName(sheet) };
  const root = nodeOf(own, rootPlace());
  root.groups = groupsOf(root, unfiled);
  root.actions = actionsIn(root.sysmlPackage, unfiled);
  root.actions.push(...leftActions(sheet, unfiled));
  return root;
}

export function sheetPackageName(sheet) {
  return `${model.unqualifiedName(sheet)}${SHEET_PACKAGE_SUFFIX}`;
}

/** The sheet's own package in its file's package; null if it has none yet. */
function sheetPackage(sheet) {
  const name = sheetPackageName(sheet);
  return packagesOfFile(sheet).find((each) => each.name === name) || null;
}

function packagesOfFile(sheet) {
  return model.packageOf(sheet).model.package.packages || [];
}

/** True when the sheet has groups of its own. */
export function hasGroups(sheet) {
  const own = sheetPackage(sheet);
  return Boolean(own && (own.packages || []).length);
}

/**
 * Groups made straight in the file's package, before each sheet had a
 * package of its own: shared by every sheet in the file.
 */
export function sharedGroups(sheet) {
  return packagesOfFile(sheet).filter((each) => !isSheetPackage(each));
}

function isSheetPackage(sysmlPackage) {
  const name = sysmlPackage.name;
  if (!name.endsWith(SHEET_PACKAGE_SUFFIX)) return false;
  return Boolean(model.partDef(name.slice(0, -SHEET_PACKAGE_SUFFIX.length)));
}

function rootPlace() {
  return { path: [], number: "", depth: 0 };
}

function nodeOf(sysmlPackage, place) {
  return { name: sysmlPackage.name, sysmlPackage, ...place, groups: [] };
}

/** The sheet's perform usages, by the name of the action def each is of. */
function performsByDef(definition) {
  const byDef = new Map();
  for (const perform of definition.performs || []) {
    const actionDef = model.typeKey(perform);
    if (!byDef.has(actionDef)) byDef.set(actionDef, []);
    byDef.get(actionDef).push(perform.name);
  }
  return byDef;
}

function groupsOf(parent, unfiled) {
  const inner = parent.sysmlPackage.packages || [];
  return inner.map((sysmlPackage, index) => {
    const node = nodeOf(sysmlPackage, childPlace(parent, sysmlPackage, index));
    node.groups = groupsOf(node, unfiled);
    node.actions = actionsIn(sysmlPackage, unfiled);
    return node;
  });
}

function childPlace(parent, sysmlPackage, index) {
  return {
    path: [...parent.path, sysmlPackage.name],
    number: childNumber(parent.number, index),
    depth: parent.depth + 1,
  };
}

/** 1.0, 2.0 at the top; 1.1, then 1.3.2 further in. */
export function childNumber(parentNumber, index) {
  if (!parentNumber) return `${index + 1}.0`;
  const stem = parentNumber.replace(/\.0$/, "");
  return `${stem}.${index + 1}`;
}

/** The sheet's actions filed in a package, in its order (taken from `unfiled`). */
function actionsIn(sysmlPackage, unfiled) {
  const filed = [];
  for (const actionDef of sysmlPackage.actionDefs || []) {
    for (const perform of unfiled.get(actionDef.name) || [])
      filed.push(actionEntry(perform, actionDef.name));
    unfiled.delete(actionDef.name);
  }
  return filed;
}

/**
 * What is left, not grouped: the sheet's own (anywhere in its file: they
 * can be filed here), then those of action defs in other files (fixed).
 */
function leftActions(sheet, unfiled) {
  const left = [];
  for (const [actionDef, performs] of unfiled)
    for (const perform of performs) {
      const entry = actionEntry(perform, actionDef);
      entry.fixed = !isInFileOf(actionDef, sheet);
      left.push(entry);
    }
  return [
    ...left.filter((entry) => !entry.fixed),
    ...left.filter((entry) => entry.fixed),
  ];
}

function isInFileOf(actionDef, sheet) {
  return model.packageOf(actionDef) === model.packageOf(sheet);
}

function actionEntry(perform, actionDef) {
  return {
    perform,
    actionDef,
    readable: readableName(actionDef),
    fixed: false,
  };
}

/** "Software_arms_motors" -> "Software arms motors". */
export function readableName(actionDef) {
  return actionDef.replaceAll("_", " ");
}

// ------------------------------------------------------------------ walking the tree

/** Every group of the tree, depth first, the root's first. */
export function allGroups(node) {
  return node.groups.flatMap((group) => [group, ...allGroups(group)]);
}

/** Every action of a node and of its groups. */
export function allActions(node) {
  return [...node.actions, ...node.groups.flatMap(allActions)];
}

/** The group (or root) an action is filed in; null if it is not in the tree. */
export function groupOfAction(node, perform) {
  if (node.actions.some((action) => action.perform === perform)) return node;
  for (const group of node.groups) {
    const found = groupOfAction(group, perform);
    if (found) return found;
  }
  return null;
}

/** The group at a path; null if there is none. */
export function groupAt(node, path) {
  let here = node;
  for (const name of path) {
    here = here.groups.find((group) => group.name === name);
    if (!here) return null;
  }
  return here;
}

export function samePath(first, second) {
  return first.join("::") === second.join("::");
}

// HA 2: the open sheet's scenarios, filed in groups (core/action_groups.py,
// schema 0.12). A group is a SysML package inside the file's package; an
// action is shown where its action def is filed. The numbers (1.0, 1.1,
// 1.3.2) come from the groups' order: they are not in the model.
//
// A node is {name, path, number, depth, groups, actions}; the file's package
// itself is the root (path [], no number). An action is {perform, actionDef,
// readable, fixed}: fixed when its action def is in another file, so it
// cannot be filed here (it is listed with the root's).
import * as model from "./model.js";

/** The tree of the sheet's actions; null if the sheet is no part def. */
export function actionTree(sheet) {
  const definition = model.partDef(sheet);
  if (!definition) return null;
  const unfiled = performsByDef(definition);
  const root = nodeOf(model.packageOf(sheet).model.package, rootPlace());
  root.groups = groupsOf(root, unfiled);
  root.actions = actionsIn(root.sysmlPackage, unfiled);
  root.actions.push(...fixedActions(unfiled));
  return root;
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
    const actionDef = model.unqualifiedName(perform.type);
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

/** What is left: performs of action defs in other files. */
function fixedActions(unfiled) {
  const fixed = [];
  for (const [actionDef, performs] of unfiled)
    for (const perform of performs) {
      const entry = actionEntry(perform, actionDef);
      entry.fixed = true;
      fixed.push(entry);
    }
  return fixed;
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

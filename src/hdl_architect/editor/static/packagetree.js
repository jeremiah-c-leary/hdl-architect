// HA 2: the Package window's tree (packagewindow.js; the user, 2026-12-05):
// every definition, where it is. Levels, then packages (a package inside
// another under it), then kinds, then definitions; a specialization under
// its general, a port def's other role under its driving role (the user:
// ClockIn belongs with ClockOut, under ClocksAndResets), an owned action
// def under its part def:
//
//   ▼ Design: DroneControlFPGA
//     ▼ DroneControlFPGAInterfaces            ⚠2
//       ▼ item defs                           ⚠1
//   ⚠     TimeStamp
//
// From the server's report (GET /api/definitions, core/def_report.py) and
// the to-dos the old tabs had (packagechecks.js), joined by qualified name.
// The tree only shows and selects; moving is the Move to… dialog's.
import * as model from "./model.js";

/** Kinds in the order they depend on each other (as the old tabs went). */
export const KINDS = [
  ["itemDefs", "item defs", "item def"],
  ["portDefs", "port defs", "port def"],
  ["actionDefs", "action defs", "action def"],
  ["partDefs", "part defs", "part def"],
  ["attributeDefs", "attribute defs", "attribute def"],
  ["interfaceStandards", "protocol standards", "protocol standard"],
  ["metadataDefs", "metadata defs", "metadata def"],
];

const STANDARDS = "interfaceStandards";

/** The tree's kind for a row: a standard is a metadata def, kept apart. */
export function kindKeyOf(row) {
  return row.standard ? STANDARDS : row.kind;
}

const LEVELS = ["Library", "Shared", "IP", "Design"];

// ------------------------------------------------------------------ the rows

/**
 * The definitions of the report, each with every problem it has (the
 * report's and the to-dos'): {qualified -> row}.
 */
export function rowsByQualified(report, todo) {
  const rows = new Map();
  for (const row of report.definitions)
    rows.set(row.qualified, withTodo(row, todo.get(row.qualified)));
  return rows;
}

function withTodo(row, todoRow) {
  const extra = todoRow ? todoRow.problems : [];
  return { ...row, problems: [...row.problems, ...extra], todo: todoRow };
}

// ------------------------------------------------------------------ the tree

/** The tree: [level node], each node {id, type, label, note, row?, children}. */
export function buildTree(report, rows) {
  const levels = LEVELS.map((level) => levelNode(level, report, rows));
  if (!hasPackage(report, standardsPackage()))
    levels.at(-1).children.push(standardsWithoutPackage());
  return levels;
}

function hasPackage(report, qualified) {
  return report.packages.some((each) => each.qualified === qualified);
}

/** No interfaces package yet: the standards group goes under Design, and
 * the first standard makes the package (core/interface_ops.py). */
function standardsWithoutPackage() {
  return {
    id: `kind::${STANDARDS}`,
    type: "kind",
    label: "protocol standards",
    note: "",
    children: [newStandardNode()],
  };
}

function levelNode(level, report, rows) {
  const tops = report.packages.filter(
    (each) => each.level === level && !each.parent,
  );
  return {
    id: `level:${level}`,
    type: "level",
    label: levelLabel(level),
    note: level === "Shared" ? "not set up yet" : "",
    children: tops.map((each) => packageNode(each, report, rows)),
  };
}

function levelLabel(level) {
  if (level === "Library") return "Library (ships with HA)";
  if (level === "Design") return `Design: ${model.fpgaSheet() || ""}`;
  return level;
}

function packageNode(sysmlPackage, report, rows) {
  const nested = report.packages.filter(
    (each) => each.parent === sysmlPackage.qualified,
  );
  return {
    id: `package:${sysmlPackage.qualified}`,
    type: "package",
    label: sysmlPackage.qualified.split("::").pop(),
    note: "",
    children: [
      ...nested.map((each) => packageNode(each, report, rows)),
      ...kindNodes(sysmlPackage.qualified, rows),
    ],
  };
}

function kindNodes(packageName, rows) {
  const here = [...rows.values()].filter(
    (row) => row.package === packageName && !row.owner,
  );
  return KINDS.map((kind) => kindNode(packageName, kind, here)).filter(
    (node) => node.children.length,
  );
}

/** The package [New standard…] adds to, so its "interface standards" is
 * always there (the user, 2026-12-17: standards are managed here). */
function standardsPackage() {
  return `${model.fpgaSheet() || ""}Interfaces`;
}

function newStandardNode() {
  return {
    id: "action:newStandard",
    type: "action",
    label: "New protocol standard…",
    note: "",
    action: "newStandard",
    children: [],
  };
}

/** `kind`: [key, plural label, singular label]. */
function kindNode(packageName, [kind, label], here) {
  const ofKind = here.filter((row) => kindKeyOf(row) === kind);
  const children = nested(ofKind).map((row) => definitionNode(row, ofKind));
  if (kind === STANDARDS && packageName === standardsPackage())
    children.push(newStandardNode());
  return {
    id: `kind:${packageName}:${kind}`,
    type: "kind",
    label,
    note: "",
    children,
  };
}

/**
 * The rows that go under none of the others: they specialize none of them,
 * nor are the other role of one of them.
 */
function nested(rows) {
  const names = rows.map((row) => row.qualified);
  return rows.filter(
    (row) => !parentsOf(row).some((parent) => names.includes(parent)),
  );
}

/** What a row goes under: its generals, or the driving role it mirrors. */
function parentsOf(row) {
  return row.roleOf ? [row.roleOf] : row.generals;
}

function definitionNode(row, siblings) {
  const below = siblings.filter((other) =>
    parentsOf(other).includes(row.qualified),
  );
  return {
    id: `def:${row.qualified}`,
    type: "def",
    label: row.roleOf ? `${row.name}   (other role)` : row.name,
    note: "",
    row,
    children: [
      ...below.map((other) => definitionNode(other, siblings)),
      ...ownedNodes(row),
    ],
  };
}

/** The action defs a part def owns, under it. */
function ownedNodes(row) {
  if (!row.ownedRows) return [];
  return row.ownedRows.map((owned) => definitionNode(owned, []));
}

/** Give each part def row its owned action defs' rows. */
export function attachOwned(rows) {
  for (const row of rows.values()) {
    if (!row.owner) continue;
    const owner = rows.get(row.owner);
    if (owner) owner.ownedRows = [...(owner.ownedRows || []), row];
  }
}

// ------------------------------------------------------------------ counting and filtering

/** How many definitions under a node (it too) have something to fix. */
export function problemCount(node) {
  const own = node.row && node.row.problems.length ? 1 : 0;
  return node.children.reduce((sum, child) => sum + problemCount(child), own);
}

/** The node, keeping only what matches; null if nothing does. An action
 * row ([New standard…]) has no definition: matches(null) says if it stays. */
export function filtered(node, matches) {
  const children = node.children
    .map((child) => filtered(child, matches))
    .filter(Boolean);
  const self = node.row ? matches(node.row) : node.action && matches(null);
  if (!self && !children.length) return null;
  return { ...node, children };
}

/** The definitions in tree order. */
export function definitionsInOrder(nodes) {
  return nodes.flatMap((node) => [
    ...(node.row ? [node] : []),
    ...definitionsInOrder(node.children),
  ]);
}

/** The ids of a node's ancestors, to open them. */
export function pathTo(nodes, id, above = []) {
  for (const node of nodes) {
    if (node.id === id) return above;
    const found = pathTo(node.children, id, [...above, node.id]);
    if (found) return found;
  }
  return null;
}

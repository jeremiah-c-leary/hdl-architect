// HA 2: the note above the Scenarios window's tree (actionswindow.js) about
// where the sheet's groups come from (the user, 2026-12-12). Each sheet
// files its scenarios in a package of its own; a sheet with none yet may
// copy the groups of a sheet above it, once, empty, and delete what it does
// not want:
//
//   This sheet has no groups yet.
//   [Copy groups from DroneControlFPGA]   or + Group to start your own.
//
// Groups made before each sheet had its own sit straight in the file's
// package, shared by every sheet in it; the sheet whose scenarios they hold
// takes them:
//
//   ⚠ Your groups (status and control, Operational, Initialization) were
//   made before each sheet had its own, so they are not shown here.
//   [Make them DroneControlFPGA's] to show them.
import * as actionTree from "./actiontree.js";
import * as dom from "./dom.js";
import * as model from "./model.js";

/**
 * The note for `sheet`, or null. `run(operation, args)` applies an
 * operation to the sheet.
 */
export function groupsNote(sheet, run) {
  const shared = actionTree.sharedGroups(sheet);
  if (shared.length && isTakerOf(sheet, shared))
    return sharedNote(sheet, shared, run);
  if (actionTree.hasGroups(sheet)) return null;
  const sources = copySources(sheet);
  if (!sources.length) return null;
  return copyNote(sources, run);
}

// ------------------------------------------------------------------ shared groups

/**
 * The sheet that should take shared groups: one whose scenarios are filed
 * in them; any sheet, when they hold nobody's.
 */
function isTakerOf(sheet, shared) {
  const filed = new Set(shared.flatMap(actionDefsIn));
  const performers = model
    .partDefNames()
    .filter((name) => performedBy(name).some((each) => filed.has(each)));
  return !performers.length || performers.includes(sheet);
}

/** The names of the action defs filed in a group and its groups. */
function actionDefsIn(group) {
  const own = (group.actionDefs || []).map((definition) => definition.name);
  return [...own, ...(group.packages || []).flatMap(actionDefsIn)];
}

function performedBy(name) {
  const performs = model.partDef(name).performs || [];
  return performs.map((perform) =>
    model.unqualifiedName(model.typeKey(perform)),
  );
}

function sharedNote(sheet, shared, run) {
  const names = shared.map((group) => group.name).join(", ");
  const note = dom.element(
    "div",
    "av-note av-note-shared",
    `⚠ Your groups (${names}) were made before each sheet had its own, so they are not shown here. `,
  );
  const button = dom.button(
    `Make them ${sheet}'s`,
    "They and the scenarios filed in them become this sheet's; other sheets in this file stop seeing them",
    () => run("take_shared_groups", {}),
  );
  button.dataset.takeShared = "";
  note.append(button, " to show them.");
  return note;
}

// ------------------------------------------------------------------ copying another sheet's

/** The sheets above this one that have groups, nearest first. */
function copySources(sheet) {
  const sources = [];
  const seen = new Set([sheet]);
  let level = parentsOf(sheet);
  while (level.length) {
    const fresh = level.filter((name) => !seen.has(name));
    fresh.forEach((name) => seen.add(name));
    sources.push(...fresh.filter(actionTree.hasGroups));
    level = fresh.flatMap(parentsOf);
  }
  return sources;
}

/** The part defs with a part usage of this sheet. */
function parentsOf(sheet) {
  return model
    .partDefNames()
    .filter((name) =>
      (model.partDef(name).parts || []).some(
        (part) => model.typeKey(part) === sheet,
      ),
    );
}

function copyNote(sources, run) {
  const note = dom.element(
    "div",
    "hint-s av-note",
    "This sheet has no groups yet. ",
  );
  for (const source of sources) note.append(copyButton(source, run), " ");
  note.append("or + Group to start your own.");
  return note;
}

function copyButton(source, run) {
  const button = dom.button(
    `Copy groups from ${source}`,
    `${source}'s groups, empty: delete the ones this sheet does not need`,
    () => run("copy_action_groups", { source }),
  );
  button.dataset.copyGroups = source;
  return button;
}

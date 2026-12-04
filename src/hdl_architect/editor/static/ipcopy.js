// HA 2: Copy IP (IP mode; the user, 2026-12-04: "copy within the IP library
// ... I would like to create another crossbar"). The IP is picked from the
// IP list, then:
//
//   Copy axi4lite_xbar_s1_m2
//   Name   [axi4lite_xbar_s1_m3]          Group [axi4lite]
//   Copied: 5 port usages and their sides · 8 perform actions · kind Rtl
//   Its action defs, renamed (names are global):
//     ForwardReadRequest  → [axi4lite_xbar_s1_m3_ForwardReadRequest]
//   Folder: ip/axi4lite/axi4lite_xbar_s1_m3                [Cancel] [Copy]
//
// A new name follows the IP's name as it is typed, until it is edited. The
// copy's port sides are the original's; its window opens on its drawing.
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as ipDialogs from "./ipdialogs.js";
import * as ipList from "./iplist.js";
import * as layout from "./layout.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as store from "./store.js";

export async function copyIp() {
  const list = await ipList.refreshList();
  if (!list.roots.length) return alert(ipDialogs.NO_FOLDERS);
  const source = await ipDialogs.chooseIp(list, {
    title: "Copy IP: which one?",
    okText: "Next",
  });
  if (!source) return null;
  const form = copyForm(list, source);
  if ((await formDialog.askInDialog(copyDialog(form))) !== "ok") return null;
  const res = await store.applyOp("copy_ip", copyArgs(form), (answer) =>
    copySides(source, answer.data.def),
  );
  if (!res) return null;
  await ipList.refreshList();
  partActionsWindow.openIp(res.data.def);
  return res;
}

// ------------------------------------------------------------------ the form

function copyForm(list, source) {
  const roots = list.roots.map((root) => [root.folder, root.folder]);
  const where = sourceFolder(list, source);
  return {
    source,
    root: dom.picker(roots, where.root || roots[0][0]),
    name: dom.input(`e.g. ${source}_v2`, ""),
    group: dom.input("e.g. xbar (may be empty)", where.group),
    renames: ownActionDefs(source).map(renameField),
    folder: dom.element("div", "hint-s ip-folder", ""),
    problem: dom.element("div", "mm-dlg-problem", ""),
    rootCount: roots.length,
  };
}

/** The original's IP path and group, as the copy's default. */
function sourceFolder(list, source) {
  const file = model.packageOf(source).file;
  const entry = list.ips.find((each) => each.file === file);
  if (!entry) return { root: "", group: "" };
  const root = list.roots.find((each) => entry.folder.startsWith(each.folder));
  return { root: root ? root.folder : "", group: entry.group };
}

/** The action defs in the IP's package that it performs: its own. */
function ownActionDefs(source) {
  const performed = new Set(
    (model.partDef(source).performs || []).map((perform) =>
      model.unqualifiedName(perform.type),
    ),
  );
  const actionDefs = model.packageOf(source).model.package.actionDefs || [];
  return actionDefs
    .map((action) => action.name)
    .filter((name) => performed.has(name));
}

function renameField(old) {
  const field = dom.input("a new name", "");
  field.dataset.old = old;
  field.oninput = () => (field.dataset.edited = "yes");
  return field;
}

function copyDialog(form) {
  return {
    title: `Copy ${form.source}`,
    hint: "Another version of this IP, in a folder of its own. Names are global, so its own action defs get new names.",
    body: copyBody(form),
    canSave: () => copyProblems(form).length === 0,
    focus: form.name,
    okText: "Copy",
    onInput: () => showCopyState(form),
  };
}

function copyBody(form) {
  const body = [];
  if (form.rootCount > 1)
    body.push(formDialog.labelled("IP folder ", form.root));
  body.push(formDialog.labelled("Name ", form.name));
  body.push(formDialog.labelled("Group ", form.group));
  body.push(dom.element("div", "hint-s", copiedText(form.source)));
  if (form.renames.length) body.push(renamesBlock(form));
  body.push(form.folder, form.problem);
  return body;
}

function copiedText(source) {
  const definition = model.partDef(source);
  const ports = (definition.ports || []).length;
  const performs = (definition.performs || []).length;
  const kind = model.kindOf(source) || "no kind";
  return `Copied: ${ports} port usages and their sides · ${performs} perform actions · kind ${kind}`;
}

function renamesBlock(form) {
  const block = dom.element("div", "ipc-renames");
  block.append(dom.element("div", "hint-s", "Its action defs, renamed:"));
  for (const field of form.renames)
    block.append(formDialog.labelled(`${field.dataset.old} → `, field));
  return block;
}

/** The folder, the new names that follow the IP's name, and what is wrong. */
function showCopyState(form) {
  const name = form.name.value.trim();
  for (const field of form.renames)
    if (!field.dataset.edited) field.value = `${name}_${field.dataset.old}`;
  form.folder.textContent = `Folder: ${copyFolder(form)}/${ipDialogs.folderName(name)}`;
  formDialog.showProblems(form.problem, copyProblems(form));
}

function copyFolder(form) {
  const group = form.group.value.trim();
  return group ? `${form.root.value}/${group}` : form.root.value;
}

// ------------------------------------------------------------------ checks

function copyProblems(form) {
  const problems = nameProblems(form.name.value.trim(), "The IP's name");
  if (!ipDialogs.GROUP_RE.test(form.group.value.trim()))
    problems.push("A group is folder names joined by /.");
  for (const field of form.renames)
    problems.push(...nameProblems(field.value.trim(), field.dataset.old));
  if (hasRepeats(form)) problems.push("Two new names are the same.");
  return problems;
}

function nameProblems(name, what) {
  if (!ipDialogs.NAME_RE.test(name))
    return [`${what}: a letter, then letters, digits or _.`];
  if (model.isDefined(name)) return [`${what}: ${name} exists already.`];
  return [];
}

function hasRepeats(form) {
  const names = [form.name, ...form.renames].map((field) => field.value.trim());
  return new Set(names).size !== names.length;
}

function copyArgs(form) {
  const renames = {};
  for (const field of form.renames)
    renames[field.dataset.old] = field.value.trim();
  return {
    def: form.source,
    name: form.name.value.trim(),
    folder: copyFolder(form),
    renames,
  };
}

/** The copy's ports on the original's sides, at the same places. */
function copySides(source, copy) {
  for (const port of model.portsOfDef(source)) {
    if (!layout.hasPortLayout(source, port.name)) continue;
    const place = layout.portLayout(source, port.name);
    edits.placePort(copy, port.name, place.side, place.offset);
  }
}

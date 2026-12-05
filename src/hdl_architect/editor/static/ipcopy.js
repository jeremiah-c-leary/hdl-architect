// HA 2: Copy IP (IP mode; the user, 2026-12-04: "copy within the IP library
// ... I would like to create another crossbar"). The IP is picked from the
// IP list, then:
//
//   Copy axi4lite_xbar_s1_m2
//   Name   [axi4lite_xbar_s1_m3]          Group [axi4lite]
//   Copied: 5 port usages and their sides · 8 perform actions ·
//           2 action defs, its own · kind Rtl
//   Folder: ip/axi4lite/axi4lite_xbar_s1_m3                [Cancel] [Copy]
//
// Its action defs keep their names: the copy owns them (names are scoped by
// package and part def, decision 17). The copy's port sides are the
// original's; its window opens on its drawing.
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

/** How many action defs come with the copy: the ones it owns, and its package's it performs. */
function ownActionDefCount(source) {
  const definition = model.partDef(source);
  const performed = new Set(
    (definition.performs || []).map((perform) => model.typeKey(perform)),
  );
  const inPackage = model.packageOf(source).model.package.actionDefs || [];
  const performedThere = inPackage.filter((action) =>
    performed.has(model.keyOf(action)),
  );
  return (definition.actionDefs || []).length + performedThere.length;
}

function copyDialog(form) {
  return {
    title: `Copy ${form.source}`,
    hint: "Another version of this IP, in a folder of its own. Its action defs come with it, under the same names.",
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
  body.push(form.folder, form.problem);
  return body;
}

function copiedText(source) {
  const definition = model.partDef(source);
  const ports = (definition.ports || []).length;
  const performs = (definition.performs || []).length;
  const kind = model.kindOf(source) || "no kind";
  const actions = ownActionDefCount(source);
  return `Copied: ${ports} port usages and their sides · ${performs} perform actions · ${actions} action defs, its own · kind ${kind}`;
}

/** The folder, and what is wrong. */
function showCopyState(form) {
  const name = form.name.value.trim();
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
  return problems;
}

function nameProblems(name, what) {
  if (!ipDialogs.NAME_RE.test(name))
    return [`${what}: a letter, then letters, digits or _.`];
  if (ipDialogs.packageTaken(name))
    return [`${what}: package ${ipDialogs.packageFor(name)} exists already.`];
  return [];
}

function copyArgs(form) {
  return {
    def: form.source,
    name: form.name.value.trim(),
    folder: copyFolder(form),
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

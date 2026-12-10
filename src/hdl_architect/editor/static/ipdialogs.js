// HA 2: IP mode's two windows (the user, 2026-12-04).
//
// Create IP:
//   Name   [AXI4LITE_XBAR_1S2M]
//   Group  [xbar          ]       (a folder under the IP folder; may be empty)
//   (•) New HDL: HA writes the entity skeleton (Rtl)
//   ( ) I have the HDL: a wrapper joins it to the ports (UserIp)
//   Folder: ip/xbar/axi4lite_xbar_1s2m                    [Cancel] [Create]
//
// Load IP: the IP by group, type to narrow, ↑ ↓ and Enter.
//   xbar
//     AXI4LITE_XBAR_1S2M   Rtl      ip/xbar/axi4lite_xbar_1s2m
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as ipList from "./iplist.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as store from "./store.js";

export const NAME_RE = /^[A-Za-z][A-Za-z0-9_]*$/;
export const GROUP_RE = /^([A-Za-z0-9_-]+(\/[A-Za-z0-9_-]+)*)?$/;
export const NO_FOLDERS =
  'No IP folders yet: add [ip] paths = ["ip"] to ha.toml, then restart HA 2.';

// ------------------------------------------------------------------ Create IP

export async function createIp() {
  const list = await ipList.refreshList();
  if (!list.roots.length) return alert(NO_FOLDERS);
  const form = createForm(list);
  if ((await formDialog.askInDialog(createDialog(form))) !== "ok") return null;
  const res = await store.applyOp("create_ip", createArgs(form), (answer) =>
    placeClockAndReset(answer.data.def),
  );
  if (!res) return null;
  await ipList.refreshList();
  partActionsWindow.openIp(res.data.def);
  return res;
}

function createForm(list) {
  const groups = dom.element("datalist");
  groups.id = "ipGroups";
  for (const group of ipList.groupsInUse(list))
    groups.append(new Option(group));
  const group = dom.input("e.g. xbar (may be empty)", "");
  group.setAttribute("list", groups.id);
  const roots = list.roots.map((root) => [root.folder, root.folder]);
  return {
    root: dom.picker(roots, roots[0][0]),
    name: dom.input("e.g. AXI4LITE_XBAR_1S2M", ""),
    group,
    groups,
    newHdl: radio("ipHdl", "new"),
    haveHdl: radio("ipHdl", "have"),
    folder: dom.element("div", "hint-s ip-folder", ""),
    problem: dom.element("div", "mm-dlg-problem", ""),
    rootCount: roots.length,
  };
}

function radio(name, value) {
  const made = dom.element("input");
  made.type = "radio";
  made.name = name;
  made.value = value;
  made.checked = value === "new";
  return made;
}

function createDialog(form) {
  return {
    title: "Create IP",
    hint: "A new IP in a folder of its own, with a clock and a reset. Every edit after this saves in its folder.",
    body: createBody(form),
    canSave: () => createProblems(form).length === 0,
    focus: form.name,
    okText: "Create",
    onInput: () => showCreateState(form),
  };
}

function createBody(form) {
  const body = [];
  if (form.rootCount > 1)
    body.push(formDialog.labelled("IP folder ", form.root));
  body.push(formDialog.labelled("Name ", form.name));
  body.push(formDialog.labelled("Group ", form.group), form.groups);
  body.push(
    radioLabel(form.newHdl, "New HDL: HA writes its entity skeleton (Rtl)"),
  );
  body.push(
    radioLabel(
      form.haveHdl,
      "I have the HDL: a wrapper joins it to the ports (UserIp)",
    ),
  );
  body.push(form.folder, form.problem);
  return body;
}

function radioLabel(input, text) {
  const label = dom.element("label", "ip-radio");
  label.append(input, document.createTextNode(` ${text}`));
  return label;
}

function showCreateState(form) {
  form.folder.textContent = `Folder: ${ipFolder(form)}`;
  formDialog.showProblems(form.problem, createProblems(form));
}

function createProblems(form) {
  const name = form.name.value.trim();
  const problems = [];
  if (!NAME_RE.test(name))
    problems.push("A name is a letter, then letters, digits or _.");
  else if (packageTaken(name))
    problems.push(`${name}: package ${packageFor(name)} exists already.`);
  if (!GROUP_RE.test(form.group.value.trim()))
    problems.push(
      "A group is folder names (letters, digits, _ or -) joined by /.",
    );
  return problems;
}

/** ip/xbar/axi4lite_xbar_1s2m: as the server names it (core/ip_ops.py). */
function ipFolder(form) {
  const name = form.name.value.trim();
  return [groupFolder(form), folderName(name)].join("/");
}

function groupFolder(form) {
  const group = form.group.value.trim();
  return group ? `${form.root.value}/${group}` : form.root.value;
}

/**
 * SPI_MASTER -> SpiMasterIp, AxiXbar -> AxiXbarIp: the IP's own package, as
 * the server names it (core/ip_ops.py package_for). Names are scoped by
 * package (decision 17), so only this package must be new, not the name.
 */
export function packageFor(name) {
  const words = name.split(/[_\W]+/).filter((word) => word.length > 0);
  return words.map(capitalized).join("") + "Ip";
}

function capitalized(word) {
  const isCapitals = word === word.toUpperCase();
  const rest = isCapitals ? word.slice(1).toLowerCase() : word.slice(1);
  return word.charAt(0).toUpperCase() + rest;
}

/** Is the IP's package (packageFor) already in the model? */
export function packageTaken(name) {
  const wanted = packageFor(name);
  return model
    .allSysmlPackages()
    .some((sysmlPackage) => model.nameOfPackage(sysmlPackage) === wanted);
}

export function folderName(name) {
  return name.replace(/(?<=[a-z0-9])(?=[A-Z])/g, "_").toLowerCase();
}

function createArgs(form) {
  return {
    name: form.name.value.trim(),
    folder: groupFolder(form),
    hasHdl: form.haveHdl.checked,
  };
}

/** The clock and reset start on the left, as on a part. */
function placeClockAndReset(def) {
  edits.placePort(def, "clk", "left");
  edits.placePort(def, "rst", "left");
}

// ------------------------------------------------------------------ Load IP

export async function loadIp() {
  const list = await ipList.refreshList();
  if (!list.roots.length) return alert(NO_FOLDERS);
  const picked = await chooseIp(list, {
    title: "Load IP",
    okText: "Open",
  });
  if (picked) partActionsWindow.openIp(picked);
  return picked;
}

/** Pick an IP from the list (Load IP, Copy IP); resolves to its part def or null. */
export async function chooseIp(list, texts) {
  const chooser = {
    filter: dom.input("type to narrow, e.g. xbar", ""),
    list: dom.element("div", "pdc-list"),
    entries: ipEntries(list),
    picked: "",
  };
  chooser.filter.oninput = () => drawList(chooser);
  chooser.filter.onkeydown = (event) => moveOnArrow(event, chooser);
  drawList(chooser);
  const pressed = await formDialog.askInDialog(chooseDialog(chooser, texts));
  return pressed === "ok" ? chooser.picked : null;
}

function chooseDialog(chooser, texts) {
  return {
    title: texts.title,
    hint: "The IP in the IP folders, by group. Type to narrow; ↑ ↓ and Enter.",
    body: [chooser.filter, chooser.list],
    canSave: () => Boolean(chooser.picked),
    focus: chooser.filter,
    okText: texts.okText,
    className: "pdc-dialog",
  };
}

/** [{group, def, kind, folder}] for every part def in an IP's file. */
function ipEntries(list) {
  const entries = [];
  for (const folder of list.ips) entries.push(...entriesOfFile(folder));
  return entries;
}

function entriesOfFile(folder) {
  const sysmlPackage = model.packageInFile(folder.file);
  if (!sysmlPackage) return [];
  const defs = sysmlPackage.model.package.partDefs || [];
  return defs.map((definition) => ({
    group: folder.group || "(no group)",
    def: definition.name,
    kind: model.kindOf(definition.name) || "",
    folder: folder.folder,
  }));
}

function drawList(chooser) {
  chooser.list.innerHTML = "";
  const shown = chooser.entries.filter((entry) => matches(entry, chooser));
  for (const group of groupsOf(shown))
    chooser.list.append(groupBlock(chooser, group, shown));
  if (!shown.some((entry) => entry.def === chooser.picked))
    chooser.picked = shown.length ? shown[0].def : "";
  markPicked(chooser);
  if (!chooser.entries.length)
    chooser.list.append(
      dom.element("div", "hint-s", "No IP yet: Create IP makes one."),
    );
}

function matches(entry, chooser) {
  const wanted = chooser.filter.value.trim().toLowerCase();
  const text = `${entry.group} ${entry.def} ${entry.kind}`.toLowerCase();
  return !wanted || text.includes(wanted);
}

function groupsOf(entries) {
  return [...new Set(entries.map((entry) => entry.group))];
}

function groupBlock(chooser, group, shown) {
  const block = dom.element("div", "pdc-group");
  block.append(dom.element("div", "pdc-label", group));
  for (const entry of shown.filter((each) => each.group === group))
    block.append(entryLine(chooser, entry));
  return block;
}

function entryLine(chooser, entry) {
  const text = `${entry.def}   ${entry.kind}   ${entry.folder}`;
  const line = dom.element("div", "pdc-entry", text);
  line.dataset.def = entry.def;
  line.onclick = () => {
    chooser.picked = entry.def;
    markPicked(chooser);
  };
  line.ondblclick = () => line.closest("dialog").close("ok");
  return line;
}

function markPicked(chooser) {
  for (const line of chooser.list.querySelectorAll(".pdc-entry")) {
    const isPicked = line.dataset.def === chooser.picked;
    line.classList.toggle("pdc-picked", isPicked);
    if (isPicked) line.scrollIntoView({ block: "nearest" });
  }
}

function moveOnArrow(event, chooser) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const lines = [...chooser.list.querySelectorAll(".pdc-entry")];
  const defs = lines.map((line) => line.dataset.def);
  const next = defs.indexOf(chooser.picked) + step;
  if (next >= 0 && next < defs.length) chooser.picked = defs[next];
  markPicked(chooser);
}

// HA 2: the Port defs tab of the part def window (partactionswindow.js):
// everything about each port def [port def] this part def's ports use, in
// one place (the user, 2026-11-30), as one group each:
//
//   TimeStampSource     port def · family Time · used by 5 ports here   [Rename…] [✕]
//      Description  [48 bit timestamp                         ]
//      Items     Direction  Item       Item def                     (portdefitems.js)
//      Signals   Direction  Name  Type  Width                       (portdefattributes.js)
//      Settings  Name  Type  Default             (the values ports give them: on Ports)
//   [+ Port def]
//
// Only the design's own port defs that this part def's ports use, and the
// design's that no port uses yet (a new one, assumed for this part): not
// the library's (changed in the library), nor other parts' (the Package
// window lists them all). A port typed by the mirror role shows that role,
// from its side. Every change is one operation, one undo step.
import * as attributes from "./portdefattributes.js";
import * as belongsTo from "./belongsto.js";
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as interfaces from "./interfaces.js";
import * as items from "./portdefitems.js";
import * as itemsTab from "./partitemstab.js";
import * as model from "./model.js";
import * as portDialogs from "./portdialogs.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

/** The window's redraw, given with the tab. */
let redraw = () => {};

/** Forget rows not saved yet (a new part shown). */
export function clearPicks() {
  items.clearDrafts();
}

// ------------------------------------------------------------------ which port defs

/** The groups shown: {name, definition, driver, isMirror, otherRole, problems}. */
export function portDefGroups(defName) {
  const used = usedRoles(defName);
  const unused = designDrivers().filter(
    (name) => !used.includes(name) && isUnused(name),
  );
  return [...used, ...unused].map(groupOf);
}

/** How many port defs have something to fix. */
export function problemCount(defName) {
  return portDefGroups(defName).filter((group) => group.problems.length).length;
}

/** The port defs (either role; the library's too) this part def's ports are typed by. */
function usedRoles(defName) {
  const names = model
    .portsOfDef(defName)
    .map((port) => model.typeKey(port))
    .filter((name) => name && model.portDef(name));
  return [...new Set(names)];
}

/** The design's own driving roles (not families, not mirrors). */
function designDrivers() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "portDefs"),
    )
    .filter((definition) => !definition.isAbstract && !definition.conjugateOf)
    .map((definition) => definition.name);
}

/** No port, anywhere, is typed by either role (a new interface). */
function isUnused(name) {
  const roles = [name, mirrorOf(name)].filter(Boolean);
  return roles.every((role) => !portsTypedBy(role).length);
}

function mirrorOf(driver) {
  return model
    .portDefNames()
    .find(
      (name) => model.keyFor(model.portDef(name).conjugateOf || "") === driver,
    );
}

function portsTypedBy(name) {
  return model
    .partDefNames()
    .flatMap((defName) =>
      model.portsOfDef(defName).filter((port) => model.typeKey(port) === name),
    );
}

function groupOf(name) {
  const definition = model.portDef(name);
  const driverName = portItems.drivingRole(name);
  const group = {
    name,
    definition,
    driver: model.portDef(driverName),
    isMirror: Boolean(definition.conjugateOf),
    inLibrary: model.levelOfDefinition(name) === "Library",
  };
  group.otherRole = group.isMirror ? driverName : mirrorOf(name);
  group.problems = problemsOf(group);
  return group;
}

/** A port def that carries no items: no action can use its ports. The library's, and a clock's or a reset's, have none to fix. */
function problemsOf(group) {
  if (group.inLibrary || interfaces.isGlobalNet(group.name)) return [];
  const carried = portItems.interfaceItems(group.name);
  if (!carried.length) return ["carries no items: no action can use its ports"];
  return carried
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

// ------------------------------------------------------------------ the tab

/** The Port defs tab: a group per port def, then + Port def. */
export function portDefsTable(defName, redrawWindow) {
  redraw = redrawWindow;
  const holder = dom.element("div");
  const groups = portDefGroups(defName);
  for (const group of groups) holder.append(groupBlock(defName, group));
  if (!groups.length)
    holder.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "None of this part's ports has a port def yet.",
      ),
    );
  holder.append(addPortDefButton(defName));
  return holder;
}

function groupBlock(defName, group) {
  const block = dom.element("div", "pa-group pd-group");
  block.dataset.portDef = group.name;
  block.append(groupHeading(defName, group), descriptionLine(group));
  block.append(...sections(group));
  if (group.inLibrary) makeReadOnly(block);
  return block;
}

/** Items, Signals and Settings, each with its + button (none for the library's). */
function sections(group) {
  const own = !group.inLibrary;
  return [
    section(
      "Items",
      items.itemsTable(group, redraw),
      own && addItemButton(group),
    ),
    section(
      "Signals",
      attributes.signalsTable(group),
      own && addSignalButton(group),
    ),
    section(
      "Settings",
      attributes.settingsTable(group),
      own && addSettingButton(group),
    ),
  ];
}

/** The library's: read here, changed in the library (its fields greyed, its rows' buttons gone). */
function makeReadOnly(block) {
  for (const field of block.querySelectorAll("input, select"))
    field.disabled = true;
  for (const button of block.querySelectorAll("table button")) button.remove();
  block.classList.add("pa-library");
}

/** "TimeStampSource  port def · family Time · used by 5 ports here  ⚠ …  [Specialize…] [Rename…] [✕]". */
function groupHeading(defName, group) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "", group.name));
  heading.append(dom.element("span", "pa-kinds", headingText(defName, group)));
  if (group.problems.length)
    heading.append(
      dom.element("span", "pk-problems", `⚠ ${group.problems.join("; ")}`),
    );
  heading.append(dom.element("span", "pa-used", ""), ...headingButtons(group));
  return heading;
}

function headingButtons(group) {
  const specialize = dom.button(
    "Specialize…",
    `A new port def with everything ${group.name} has, and more`,
    () => specializePortDef(group),
  );
  if (group.inLibrary) return [specialize];
  return [
    specialize,
    dom.button("Rename…", `Rename ${group.name}`, () => renamePortDef(group)),
    dom.button("✕", `Delete ${group.name} and its other role`, () =>
      deletePortDef(group),
    ),
  ];
}

/** "port def · Design, DroneControlFPGAInterfaces · family Time · specializes UartTX · used by 5 ports here". */
function headingText(defName, group) {
  const generals = ((group.driver && group.driver.specializes) || []).map(
    (general) => model.keyFor(general),
  );
  const family = generals.filter(isFamily).join(", ");
  const specialized = generals.filter((name) => !isFamily(name)).join(", ");
  const here = model
    .portsOfDef(defName)
    .filter((port) => model.typeKey(port) === group.name).length;
  const familyText = family ? ` · family ${family}` : "";
  const generalText = specialized ? ` · specializes ${specialized}` : "";
  const ports = here === 1 ? "1 port" : `${here} ports`;
  return `port def · ${placeText(group.name)}${familyText}${generalText} · used by ${ports} here`;
}

/** Where it belongs: "Design, DroneControlFPGAInterfaces". */
function placeText(name) {
  return `${model.levelOfDefinition(name)}, ${model.packageNameOf(name)}`;
}

function isFamily(name) {
  const definition = model.portDef(name);
  return Boolean(definition && definition.isAbstract);
}

/** Description [ … ]: saves on change. */
function descriptionLine(group) {
  const field = dom.input(
    "what it is, in one line",
    group.definition.doc || "",
  );
  field.className = "pd-description";
  field.onchange = () =>
    store.applyOp("set_doc", { def: group.name, text: field.value });
  return formDialog.labelled("Description", field);
}

/** "Items" and its table, with its + button (if any) under it. */
function section(title, table, button) {
  const holder = dom.element("div", "pd-section");
  holder.append(dom.element("div", "pd-section-title", title), table);
  if (button) holder.append(button);
  return holder;
}

function addItemButton(group) {
  return addButton("+ Item", `${group.name} carries one more item`, () => {
    const role = items.addDraft(group);
    redraw();
    focusRole(role);
  });
}

function addSignalButton(group) {
  return addButton(
    "+ Signal",
    `${group.name} has one more signal`,
    async () => {
      const name = await attributes.addSignal(group);
      focusField(group, `[data-signal="${CSS.escape(name)}"] input`);
    },
  );
}

function addSettingButton(group) {
  return addButton(
    "+ Setting",
    `${group.name} has one more setting`,
    async () => {
      const name = await attributes.addSetting(group);
      focusField(group, `[data-setting="${CSS.escape(name)}"] input`);
    },
  );
}

function addButton(text, title, act) {
  const holder = dom.element("div", "pa-add");
  holder.append(dom.button(text, title, act));
  return holder;
}

function addPortDefButton(defName) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Port def",
    "A new port def: first, whether you need one",
    () => askBeforePortDef(defName),
  );
  button.id = "paAddPortDef";
  holder.append(button);
  return holder;
}

// ------------------------------------------------------------------ + Port def: do you need one?

// The questions in order (the user, 2026-12-05), each answer its button:
//
//   1. Is it a standard protocol?  SPI · I2C · UART · ...
//      → use its role from the library: [Pick it on Ports]
//   2. Only need to say what crosses (a write, not a read)?
//      → an item def that is a kind of the port's item: [New item def…]
//   3. New signals or roles (a protocol of your own)?        [New port def…]
//
// The third is the New interface window, with Belongs to.

/** What each answer does next. */
const ANSWERS = {
  library: () => showPortsTab(),
  item: (defName) => itemsTab.newItemDef(defName),
  ok: (defName) =>
    portDialogs.newInterface(null, belongsTo.placeChoices(defName)),
};

async function askBeforePortDef(defName) {
  const libraryButton = answerButton("library", "Pick it on Ports");
  const pressed = await formDialog.askInDialog({
    title: "New port def",
    hint: "Most ports need no port def of their own. Which is it?",
    body: questions(libraryButton),
    canSave: () => true,
    focus: libraryButton,
    okText: "New port def…",
    className: "pa-dialog",
  });
  const next = ANSWERS[pressed];
  if (next) next(defName);
}

function questions(libraryButton) {
  return [
    question("1. Is it a standard protocol?", libraryText(), libraryButton),
    question(
      "2. Only need to say what crosses (a write, not a read)?",
      "That is an item def that is a kind of the port's item.",
      answerButton("item", "New item def…"),
    ),
    question(
      "3. New signals or roles (a protocol of your own)?",
      "Then a new port def: New port def….",
      null,
    ),
  ];
}

function libraryText() {
  const names = interfaces
    .familiesBySource()
    .library.map((family) => family.name);
  return `${names.join(" · ")}: use its role from the library, picked for the port on Ports.`;
}

function question(text, answer, button) {
  const block = dom.element("div", "pd-block pa-question");
  block.append(
    dom.element("b", "", text),
    dom.element("div", "hint-s", answer),
  );
  if (button) block.append(button);
  return block;
}

/** A button that closes the dialog with this answer. */
function answerButton(value, text) {
  const button = dom.element("button", "at-button", text);
  Object.assign(button, { value, type: "submit" });
  return button;
}

function showPortsTab() {
  document.querySelector('#paTabs .pk-tab[data-tab="ports"]').click();
}

// ------------------------------------------------------------------ changes

function focusRole(role) {
  const element = document.querySelector(
    `#paBody [data-role="${CSS.escape(role)}"]`,
  );
  if (element) element.focus();
}

/** After the save: redrawn, the new row's first field selected, to rename it. */
function focusField(group, selector) {
  redraw();
  const block = document.querySelector(
    `#paBody [data-port-def="${CSS.escape(group.name)}"]`,
  );
  const field = block && block.querySelector(selector);
  if (field) field.select();
}

async function renamePortDef(group) {
  const field = dom.input("a new name", group.name);
  const pressed = await formDialog.askInDialog({
    title: `Rename ${group.name}`,
    hint: "Every port typed by it, and its other role, follow.",
    body: [formDialog.labelled("Port def", field)],
    canSave: () => state.NAME_RE.test(field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  store.applyOp("rename_def", { old: group.name, new: field.value.trim() });
}

/**
 * Specialize…: a new pair (`ReceiverUartTX :> UartTX`, its mirror
 * `ReceiverUartRX`) with everything this one has, to add its own items
 * (and signals, settings) to. The mirror's name follows the driver's
 * (ReceiverUartTX -> ReceiverUartRX) until it is typed itself.
 */
async function specializePortDef(group) {
  const pair = rolePair(group);
  const fields = specializeFields(pair);
  const dialog = specializeDialog(fields, pair);
  if (group.inLibrary) dialog.hint += ` ${libraryWarning(pair)}`;
  const pressed = await formDialog.askInDialog(dialog);
  if (pressed !== "ok") return;
  store.applyOp("specialize_interface", {
    top: model.fpgaSheet() || model.sheetNames()[0],
    def: group.name,
    driver: fields.driver.value.trim(),
    mirror: fields.mirror.value.trim(),
  });
}

/** The two new names; the mirror's follows the driver's until it is typed. */
function specializeFields(pair) {
  const fields = {
    driver: dom.input(`e.g. Receiver${pair.driver}`, ""),
    mirror: dom.input(`e.g. Receiver${pair.mirror}`, ""),
    mirrorTyped: false,
  };
  fields.mirror.oninput = () => {
    fields.mirrorTyped = true;
  };
  fields.driver.oninput = () => followDriver(fields, pair);
  return fields;
}

/** Specializing the library's: a bus of its own (the user, 2026-12-05). */
function libraryWarning(pair) {
  return `⚠ This makes a new bus: its two ends connect to each other, not to the library's ${pair.driver} or ${pair.mirror}. To say only what crosses, make an item def that is a kind of the port's item instead.`;
}

function followDriver(fields, pair) {
  if (fields.mirrorTyped) return;
  fields.mirror.value = mirrorName(fields.driver.value, pair);
}

function specializeDialog(fields, pair) {
  return {
    title: `Specialize ${pair.driver} (and ${pair.mirror})`,
    hint: `The new port def has everything ${pair.driver} has (signals, settings, items) and adds its own. Its other end mirrors it.`,
    body: [
      formDialog.labelled(`New ${pair.driver}`, fields.driver),
      formDialog.labelled(`New ${pair.mirror}`, fields.mirror),
    ],
    canSave: () => canSpecialize(fields),
    focus: fields.driver,
    okText: "OK",
    className: "pa-dialog",
  };
}

/** {driver, mirror}: the general one's two role names. */
function rolePair(group) {
  const driver = portItems.drivingRole(group.name);
  return { driver, mirror: mirrorOf(driver) || `${driver}Mirror` };
}

/** ReceiverUartTX -> ReceiverUartRX: the general driver's name swapped for its mirror's. */
function mirrorName(driver, pair) {
  const typed = driver.trim();
  if (!typed.includes(pair.driver)) return "";
  return typed.replace(pair.driver, pair.mirror);
}

function canSpecialize(fields) {
  const names = [fields.driver.value.trim(), fields.mirror.value.trim()];
  const free = names.every(
    (name) => state.NAME_RE.test(name) && !model.isDefined(name),
  );
  return free && names[0] !== names[1];
}

function deletePortDef(group) {
  const other = group.otherRole ? ` and ${group.otherRole}` : "";
  if (!confirm(`Delete the port def ${group.name}${other}?`)) return;
  store.applyOp("delete_interface", { name: group.name });
}

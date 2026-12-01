// HA 2: choose a port def for a port, from a short list to narrow by
// typing (the user, 2026-11-30: "You click the selector and there are a lot
// of options. Maybe too many."; "the order of the part and then package and
// then the library"):
//
//   Port def of timestamp_4
//     [ts                      ]        ← type to narrow; ↑ ↓; Enter picks
//     On this part     TimeStampSource ✓
//     This design      TimeStampSink
//     Library · Time   ...
//
// Resolves to the port def's name, NO_PORT_DEF, or null (cancelled).
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";

export const NO_PORT_DEF = "__none__";

/**
 * Ask for a port def. `choice` is {title, current, onPart: [names]} (the
 * part's own, first); resolves to the name picked, or null.
 */
export async function choosePortDef(choice) {
  const chooser = {
    filter: dom.input("type to narrow, e.g. ts", ""),
    list: dom.element("div", "pdc-list"),
    groups: chooserGroups(choice.onPart),
    current: choice.current || "",
    picked: "",
  };
  chooser.filter.oninput = () => drawList(chooser);
  chooser.filter.onkeydown = (event) => moveOnArrow(event, chooser);
  drawList(chooser);
  const pressed = await formDialog.askInDialog(chooserDialog(choice, chooser));
  if (pressed !== "ok") return null;
  return chooser.picked;
}

function chooserDialog(choice, chooser) {
  return {
    title: choice.title,
    hint: "This part's port defs first, then the design's, then the library's. Type to narrow; ↑ ↓ and Enter.",
    body: [chooser.filter, chooser.list],
    canSave: () => Boolean(chooser.picked),
    focus: chooser.filter,
    okText: "OK",
    className: "pdc-dialog",
  };
}

/** [{label, names}]: this part's, the design's others, then the library's by family, then none. */
function chooserGroups(onPart) {
  const families = interfaces.familiesBySource();
  const design = families.design
    .flatMap((family) => family.roles.map((role) => role.name))
    .filter((name) => !onPart.includes(name));
  const library = families.library.map((family) => ({
    label: `Library · ${family.name}`,
    names: family.roles.map((role) => role.name),
  }));
  return [
    { label: "On this part", names: onPart },
    { label: "This design", names: design },
    ...library,
    { label: "None", names: [NO_PORT_DEF] },
  ].filter((group) => group.names.length);
}

// ------------------------------------------------------------------ the list

/** The groups, narrowed by what is typed; the first match picked. */
function drawList(chooser) {
  chooser.list.innerHTML = "";
  const wanted = chooser.filter.value.trim().toLowerCase();
  const shown = [];
  for (const group of chooser.groups) {
    const names = group.names.filter((name) => matches(group, name, wanted));
    if (names.length)
      chooser.list.append(groupBlock(chooser, group.label, names));
    shown.push(...names);
  }
  if (!shown.includes(chooser.picked))
    chooser.picked = firstPick(shown, chooser);
  markPicked(chooser);
}

function matches(group, name, wanted) {
  if (!wanted) return true;
  const text = `${labelOf(name)} ${group.label}`.toLowerCase();
  return text.includes(wanted);
}

/** The current port def if it is shown, else the first shown. */
function firstPick(shown, chooser) {
  if (shown.includes(chooser.current)) return chooser.current;
  return shown[0] || "";
}

function groupBlock(chooser, label, names) {
  const block = dom.element("div", "pdc-group");
  block.append(dom.element("div", "pdc-label", label));
  for (const name of names) block.append(entry(chooser, name));
  return block;
}

function entry(chooser, name) {
  const current = name === chooser.current ? "  ✓" : "";
  const line = dom.element("div", "pdc-entry", `${labelOf(name)}${current}`);
  line.dataset.portDef = name;
  line.title = noteOf(name);
  line.onclick = () => {
    chooser.picked = name;
    markPicked(chooser);
  };
  line.ondblclick = () => line.closest("dialog").close("ok");
  return line;
}

function labelOf(name) {
  return name === NO_PORT_DEF ? "(no port def)" : name;
}

function noteOf(name) {
  if (name === NO_PORT_DEF) return "The port has no port def yet.";
  return interfaces.roleNote(name) || model.portDef(name).doc || "";
}

function markPicked(chooser) {
  for (const line of chooser.list.querySelectorAll(".pdc-entry")) {
    const isPicked = line.dataset.portDef === chooser.picked;
    line.classList.toggle("pdc-picked", isPicked);
    if (isPicked) line.scrollIntoView({ block: "nearest" });
  }
}

/** ↑ ↓ move the pick through what is shown. */
function moveOnArrow(event, chooser) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const shown = [...chooser.list.querySelectorAll(".pdc-entry")].map(
    (line) => line.dataset.portDef,
  );
  const position = shown.indexOf(chooser.picked) + step;
  chooser.picked =
    shown[Math.min(Math.max(position, 0), shown.length - 1)] || "";
  markPicked(chooser);
}

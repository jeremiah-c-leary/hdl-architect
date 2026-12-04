// HA 2: the Memory map banner's Roots list (the user, 2026-12-03): every
// root, by where it is, to pick the map shown:
//
//   Roots
//     [type to narrow       ]
//     PS
//       FPD_CSR_1   PS_FPD_CSR_1 @ 0xA000_0000
//       FPD_CSR_2   PS_FPD_CSR_2 @ 0xB000_0000   ⚠ goes nowhere
//     Root port defs: Axi4LiteManagerRoot
//     Memory-mapped buses: Axi4LiteManager
//
// A root is a port whose port def is a root's (:> MemoryMapRoot); the two
// lines at the foot say which port defs those are, and which buses could
// have one. ↑ ↓ and Enter, as the port def chooser.
import * as addresses from "./addresses.js";
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as memoryMap from "./memorymap.js";

/** Ask which root's map to show, and show it. */
export async function chooseRoot() {
  const maps = latestMapList();
  const shown = memoryMap.shownMap(maps);
  const chooser = {
    filter: dom.input("type to narrow, e.g. csr", ""),
    list: dom.element("div", "pdc-list"),
    maps,
    picked: shown ? shown.name : "",
  };
  chooser.filter.oninput = () => drawList(chooser);
  chooser.filter.onkeydown = (event) => moveOnArrow(event, chooser);
  drawList(chooser);
  const pressed = await formDialog.askInDialog(rootsDialog(chooser));
  if (pressed !== "ok" || !chooser.picked) return;
  memoryMap.showMap(chooser.picked);
  if (!memoryMap.isMemoryMapOpen()) memoryMap.openMemoryMap();
}

function latestMapList() {
  const report = addresses.latestMaps();
  return (report && report.maps) || [];
}

function rootsDialog(chooser) {
  return {
    title: "Roots",
    hint: "Every root, by where it is: pick the map to show. Type to narrow; ↑ ↓ and Enter.",
    body: [chooser.filter, chooser.list, ...footLines()],
    canSave: () => Boolean(chooser.picked),
    focus: chooser.filter,
    okText: "Show",
    className: "pdc-dialog mb-roots-dialog",
  };
}

/** Which port defs are roots', and which buses could have one. */
function footLines() {
  const roots = addresses.portDefsSpecializing(addresses.ROOT);
  const buses = addresses
    .portDefsSpecializing(addresses.MANAGER)
    .filter((name) => !roots.includes(name));
  return [
    dom.element("div", "hint-s", `Root port defs: ${namesOrNone(roots)}`),
    dom.element("div", "hint-s", `Memory-mapped buses: ${namesOrNone(buses)}`),
  ];
}

function namesOrNone(names) {
  return names.length ? names.join(", ") : "(none)";
}

// ------------------------------------------------------------------ the list

/** The roots, under the parts they are on, narrowed by what is typed. */
function drawList(chooser) {
  chooser.list.innerHTML = "";
  const wanted = chooser.filter.value.trim().toLowerCase();
  const shown = chooser.maps.filter((one) => rootText(one).includes(wanted));
  let above = [];
  for (const one of shown) {
    const segments = memoryMap.shortPath(one.root).split(".");
    chooser.list.append(...headings(segments, above));
    chooser.list.append(entry(chooser, one, segments.length - 1));
    above = segments.slice(0, -1);
  }
  const names = shown.map((one) => one.name);
  if (!names.includes(chooser.picked)) chooser.picked = names[0] || "";
  markPicked(chooser);
}

function rootText(one) {
  return `${one.root} ${one.name}`.toLowerCase();
}

/** A heading for each part on the root's path not already above it. */
function headings(segments, above) {
  const parts = segments.slice(0, -1);
  const same = sharedLength(parts, above);
  return parts
    .slice(same)
    .map((name, index) => indented("pdc-label", name, same + index));
}

/** How many leading names two paths share. */
function sharedLength(first, second) {
  let length = 0;
  while (length < first.length && first[length] === second[length]) length++;
  return length;
}

function entry(chooser, one, depth) {
  const port = memoryMap.shortPath(one.root).split(".").pop();
  const line = indented("pdc-entry", `${port}   ${rootValues(one)}`, depth);
  line.dataset.map = one.name;
  line.onclick = () => {
    chooser.picked = one.name;
    markPicked(chooser);
  };
  line.ondblclick = () => line.closest("dialog").close("ok");
  return line;
}

/** "PS_FPD_CSR_1 @ 0xA000_0000", with what is wrong with the root. */
function rootValues(one) {
  const base = one.hasBase ? `@ ${addresses.addressText(one.base)}` : "";
  const problems = [];
  if (!one.hasBase) problems.push("⚠ no base");
  if (!one.top) problems.push("⚠ goes nowhere");
  return [one.name, base, ...problems].filter(Boolean).join("  ");
}

function indented(className, text, depth) {
  const line = dom.element("div", className, text);
  line.style.paddingLeft = `${depth * 16 + 4}px`;
  return line;
}

function markPicked(chooser) {
  for (const line of chooser.list.querySelectorAll(".pdc-entry")) {
    const isPicked = line.dataset.map === chooser.picked;
    line.classList.toggle("pdc-picked", isPicked);
    if (isPicked) line.scrollIntoView({ block: "nearest" });
  }
}

/** ↑ ↓ move the pick through the roots shown. */
function moveOnArrow(event, chooser) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const shown = [...chooser.list.querySelectorAll(".pdc-entry")].map(
    (line) => line.dataset.map,
  );
  const position = shown.indexOf(chooser.picked) + step;
  chooser.picked = shown[Math.min(Math.max(position, 0), shown.length - 1)];
  markPicked(chooser);
}

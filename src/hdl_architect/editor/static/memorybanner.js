// HA 2: the Memory map banner (the user, 2026-12-03):
//
//   [Roots ▾] ● PS_FPD_CSR_1 @ 0xA000_0000 │ 11 windows missing · 0 overlaps
//             · 1 block no map reaches                 [Map] [Define] [✕]
//
// Roots ▾ picks the map shown (rootslist.js). The counts are over every map,
// and each is a way in: a click goes to the first case (the crossbar's
// windows, the overlapping blocks, the block no map reaches). Map and Define
// open the view on that tab; pressed again, they close it.
import * as addressDialogs from "./addressdialogs.js";
import * as addresses from "./addresses.js";
import * as dom from "./dom.js";
import * as memoryMap from "./memorymap.js";
import * as modes from "./modes.js";
import * as rootsList from "./rootslist.js";
import * as svg from "./svg.js";

const NO_ROOT =
  "No memory map yet: give the manager port of what addresses the design a root's port def (such as Axi4LiteManagerRoot).";

/** Draw the banner again, from the last memory maps fetched. */
export function refreshBanner() {
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  const report = addresses.latestMaps();
  banner.append(rootsButton(), shownRoot(report), countsOf(report));
  banner.append(dom.element("span", "rv-spacer"), ...tabButtons());
  banner.append(closeButton());
}

// ------------------------------------------------------------------ the root

function rootsButton() {
  const button = dom.element("button", "mb-roots", "Roots ▾");
  button.title = "Every root, by where it is: pick the map shown";
  button.onclick = () => rootsList.chooseRoot();
  return button;
}

/** "● PS_FPD_CSR_1 @ 0xA000_0000", or a root's problem in its place. */
function shownRoot(report) {
  const shown = report && report.maps && memoryMap.shownMap(report.maps);
  if (!shown) return dom.element("span", "mb-root", "");
  if (!shown.hasBase)
    return dom.element(
      "span",
      "mb-root mb-problem",
      `⚠ ${shown.name}: no base`,
    );
  const base = addresses.addressText(shown.base);
  return dom.element("span", "mb-root", `● ${shown.name} @ ${base}`);
}

// ------------------------------------------------------------------ the counts

/** The counts, each a way to its first case; or why there are none. */
function countsOf(report) {
  const holder = dom.element("span", "mb-counts");
  if (!report) holder.textContent = "Loading…";
  else if (report.error) holder.textContent = report.error;
  else if (!report.maps.length) holder.textContent = NO_ROOT;
  else holder.append(...countLinks(report));
  return holder;
}

function countLinks(report) {
  const missing = missingWindows(report.maps);
  const others =
    report.problems.length - missing.length - report.overlaps.length;
  const links = [
    countLink(missing.length, "window missing", () => goToMissing(missing[0])),
    countLink(report.overlaps.length, "overlap", () => goToOverlap(report)),
    countLink(report.unreached.length, "block no map reaches", () =>
      goToUnreached(report.unreached[0]),
    ),
  ];
  if (others > 0)
    links.push(countLink(others, "other problem", () => openOnShownTab()));
  if (links.every((link) => link.dataset.count === "0"))
    return [dom.element("span", "mb-done", "Every window set, no problems ✓")];
  return links;
}

/** "11 windows missing": a link to the first, or quiet text at 0. */
function countLink(count, words, act) {
  const text = `${count} ${plural(count, words)}`;
  const link = dom.element(count ? "button" : "span", "mb-count", text);
  link.dataset.count = String(count);
  if (count) link.onclick = act;
  return link;
}

/** "window missing" -> "windows missing"; "block no map reaches" -> "blocks ...". */
function plural(count, words) {
  if (count === 1) return words;
  const [first, ...rest] = words.split(" ");
  return [`${first}s`, ...rest].join(" ");
}

/** [{map, block}] for each block reached with no window set yet. */
export function missingWindows(maps) {
  const found = [];
  for (const shown of maps) collectMissing(shown, shown.top, found);
  return found;
}

function collectMissing(shown, block, found) {
  if (!block) return;
  if (block.via && !block.windowSet) found.push({ map: shown, block });
  for (const child of block.children) collectMissing(shown, child, found);
}

// ------------------------------------------------------------------ going to a case

/** The first missing window: its map's Define tab, and its crossbar's windows. */
async function goToMissing(missing) {
  const crossbar = memoryMap.crossbarAbove(missing.block); // before a new fetch
  memoryMap.showMap(missing.map.name);
  await memoryMap.openMemoryMap("define");
  if (!crossbar) return;
  const port = missing.block.via.port;
  addressDialogs.editWindows(crossbar.sheet, crossbar.part, port);
}

/** The first overlap: the Map tab of the map it is in, the blocks flagged. */
function goToOverlap(report) {
  const [path] = report.overlaps[0];
  const shown = report.maps.find((one) => mapHas(one.top, path));
  if (shown) memoryMap.showMap(shown.name);
  memoryMap.openMemoryMap("map");
}

function mapHas(block, path) {
  if (!block) return false;
  if (block.path === path) return true;
  return block.children.some((child) => mapHas(child, path));
}

function goToUnreached(block) {
  memoryMap.goTo(block.sheet, block.part);
}

function openOnShownTab() {
  memoryMap.openMemoryMap(memoryMap.shownTabName());
}

// ------------------------------------------------------------------ the buttons

function tabButtons() {
  return [
    tabButton("Map", "map", "The map in address order"),
    tabButton("Define", "define", "The tree from the root: set the windows"),
  ];
}

/** Open the view on its tab; pressed when it shows that tab, close the view. */
function tabButton(text, tab, title) {
  const button = dom.element("button", "mb-tab", text);
  button.title = title;
  const showing =
    memoryMap.isMemoryMapOpen() && memoryMap.shownTabName() === tab;
  button.classList.toggle("cur", showing);
  button.onclick = () => {
    if (showing) memoryMap.closeMemoryMap();
    else memoryMap.openMemoryMap(tab);
  };
  return button;
}

function closeButton() {
  const button = dom.element("button", "ab-close", "✕");
  button.title = "Close Memory map";
  button.onclick = () => modes.closeMode();
  return button;
}

// HA 2: the IP banner (IP mode; the user, 2026-12-04):
//
//   IP mode · IP folders: ip         [Load IP] [Create IP] [Copy IP]   [✕]
//
// Create IP makes an IP in a folder of its own and opens its window; Load
// IP opens one already made. Every edit saves in the IP's own files.
import * as dom from "./dom.js";
import * as ipCopy from "./ipcopy.js";
import * as ipDialogs from "./ipdialogs.js";
import * as ipList from "./iplist.js";
import * as modes from "./modes.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const NO_FOLDERS =
  'No IP folders: add [ip] paths = ["ip"] to ha.toml, then restart HA 2.';

/** Draw the banner; fetch the IP folders first if not yet fetched. */
export function refreshBanner() {
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  banner.append(dom.element("b", "", "IP mode"), foldersText());
  banner.append(dom.element("span", "rv-spacer"));
  banner.append(loadButton(), createButton(), copyButton(), closeButton());
  if (!ipList.latestList()) fetchThenRedraw();
}

async function fetchThenRedraw() {
  await ipList.refreshList();
  if (state.editor.mode === "ip") refreshBanner();
}

function foldersText() {
  const list = ipList.latestList();
  if (!list) return dom.element("span", "ib-folders", "Loading…");
  if (!list.roots.length)
    return dom.element("span", "ib-folders mb-problem", NO_FOLDERS);
  const folders = list.roots.map((root) => root.folder).join(", ");
  const count = `${list.ips.length} IP`;
  return dom.element("span", "ib-folders", `IP folders: ${folders} · ${count}`);
}

function loadButton() {
  const button = dom.element("button", "", "Load IP");
  button.title = "Open an IP from the IP folders";
  button.onclick = () => ipDialogs.loadIp();
  return button;
}

function createButton() {
  const button = dom.element("button", "", "Create IP");
  button.title = "A new IP, in a folder of its own";
  button.onclick = () => ipDialogs.createIp();
  return button;
}

function copyButton() {
  const button = dom.element("button", "", "Copy IP");
  button.title = "Another version of an IP, in a folder of its own";
  button.onclick = () => ipCopy.copyIp();
  return button;
}

function closeButton() {
  const button = dom.element("button", "ab-close", "✕");
  button.title = "Close IP mode";
  button.onclick = () => modes.closeMode();
  return button;
}

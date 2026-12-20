/* HA 2: an editor for the model's SysML-shaped JSON, with HA 1's planar
 * column / gutter layout.
 *
 * Model (saved to <package>.json, the source of truth):
 *   a sheet      = a part def with parts
 *   a component  = a part usage (its ports are its part def's ports)
 *   a wire       = `connect a.p to b.q` between components, or
 *                  `bind p = a.q` from the sheet's own (edge) port to a component
 * Layout (saved to <package>.layout.json, never model data):
 *   sheets[D] = { columns, parts: {part: {col, y, h}}, edge: {port: {side, y}} }
 *               + sequences: {scenario (perform name): {frame path ("" for D): [part names]}}
 *                 the order of the lifelines in the scenario's sequence (lanemove.js)
 *   ports[P]  = { port: {side, offset} }      (per part def: shared by its instances)
 */
import * as state from "./state.js";
import * as svg from "./svg.js";
import * as dialogs from "./dialogs.js";
import * as statusbar from "./statusbar.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as layout from "./layout.js";
import * as store from "./store.js";
import * as edits from "./edits.js";
import * as menus from "./menus.js";
import * as render from "./render.js";
import * as sidePanel from "./sidepanel.js";
import * as processPane from "./processpane.js";
import * as problems from "./problems.js";
import * as interaction from "./interaction.js";
import * as clocktree from "./clocktree.js";
import * as diagramExport from "./export.js";
import * as estimates from "./estimates.js";
import * as resourceBar from "./resourcebar.js";
import * as previewBanner from "./previewbanner.js";
import * as resourceBanner from "./resourcebanner.js";
import * as resourceView from "./resourceview.js";
import * as deviceView from "./deviceview.js";
import * as actions from "./actions.js";
import * as actionTree from "./actiontree.js";
import * as actionStatus from "./actionstatus.js";
import * as actionsBanner from "./actionsbanner.js";
import * as clocksBanner from "./clocksbanner.js";
import * as memoryBanner from "./memorybanner.js";
import * as rootsList from "./rootslist.js";
import * as modes from "./modes.js";
import * as actionsWindow from "./actionswindow.js";
import * as actionProperties from "./actionproperties.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as packageWindow from "./packagewindow.js";
import * as cdcWindow from "./cdcwindow.js";
import * as cdcClocks from "./cdcclocks.js";
import * as cdcCrossings from "./cdccrossings.js";
import * as portItems from "./portitems.js";
import * as interfaceItems from "./interfaceitems.js";
import * as sequenceView from "./sequenceview.js";
import * as actionWalk from "./actionwalk.js";
import * as scenarioFrames from "./scenarioframes.js";
import * as scenarioSeq from "./scenarioseq.js";
import * as stepRemoval from "./stepremoval.js";
import * as traceBack from "./traceback.js";
import * as footprint from "./footprint.js";
import * as descriptions from "./descriptions.js";
import * as partMenu from "./partmenu.js";
import * as portMenu from "./portmenu.js";
import * as sheetMenus from "./sheetmenus.js";
import * as addresses from "./addresses.js";
import * as addressDialogs from "./addressdialogs.js";
import * as memoryMap from "./memorymap.js";
import * as newDesign from "./newdesign.js";
import * as interfaces from "./interfaces.js";
import * as portDialogs from "./portdialogs.js";
import * as ipDialogs from "./ipdialogs.js";
import * as ipCopy from "./ipcopy.js";
import * as ipDrawing from "./ipdrawing.js";
import * as ipList from "./iplist.js";

// Every module's functions and state, by name: for the tests and the browser
// console (e.g. ha2.partDef('Control')). Not used by HA 2 itself.
window.ha2 = Object.assign(
  {},
  state,
  svg,
  dialogs,
  statusbar,
  model,
  nets,
  layout,
  store,
  edits,
  menus,
  render,
  sidePanel,
  problems,
  interaction,
  clocktree,
  diagramExport,
  estimates,
  resourceBar,
  resourceBanner,
  resourceView,
  deviceView,
  actions,
  actionTree,
  actionStatus,
  actionsBanner,
  clocksBanner,
  memoryBanner,
  rootsList,
  modes,
  actionsWindow,
  actionProperties,
  partActionsWindow,
  packageWindow,
  cdcWindow,
  cdcClocks,
  cdcCrossings,
  portItems,
  interfaceItems,
  sequenceView,
  processPane,
  actionWalk,
  scenarioFrames,
  scenarioSeq,
  stepRemoval,
  traceBack,
  footprint,
  descriptions,
  partMenu,
  portMenu,
  sheetMenus,
  addresses,
  addressDialogs,
  memoryMap,
  newDesign,
  interfaces,
  portDialogs,
  ipDialogs,
  ipCopy,
  ipDrawing,
  ipList,
);

// ------------------------------------------------------------------ start
wireButtons();
start();

/** The top bar's buttons and the side panel's fold. */
function wireButtons() {
  svg.$("undo").onclick = store.undo;
  svg.$("redo").onclick = store.redo;
  svg.$("back").onclick = interaction.goBack;
  svg.$("checkBtn").onclick = store.checkModel;
  sidePanel.makeFoldable(svg.$("sheetsHeading"), svg.$("sheets"));
  sidePanel.makeFoldable(svg.$("processHeading"), svg.$("process"));
}

/** Load the model, open the first sheet and draw it. */
async function start() {
  await loadModel();
  if (model.hasNoSheets()) await newDesign.offerNewDesign();
  openFirstSheet();
  render.render();
  statusbar.setStatus("ready");
  statusbar.showDefaultHint();
  store.checkModel(); // the server checks the whole model; problems appear under the sheet
  estimates.startResources();
  processPane.startProcess();
  actions.startActions();
}

/** Every model file, with its layout, from the server. */
async function loadModel() {
  const response = await fetch("/api/model");
  const answer = await response.json();
  model.load(answer.packages, answer.ipFolders);
  previewBanner.showPreview(answer.preview);
  store.markAllSysmlPackagesSaved(); // what was loaded is what is on disk
}

/** Open the first sheet and lay it out. */
function openFirstSheet() {
  if (model.hasNoSheets()) return;
  state.editor.sheet = chooseFirstSheet();
  layout.layOutSheet(state.editor.sheet);
}

/**
 * The first sheet to show: the one named in the page's address
 * (.../#Control), else the FPGA's sheet, else the first sheet by name.
 */
/** The address's sheet, else the system sheet (the design starts from the
 * board, the button LED trial, 2026-12-20), else the FPGA's. */
function chooseFirstSheet() {
  return (
    sheetNamedInAddress() ||
    model.systemSheet() ||
    model.fpgaSheet() ||
    model.sheetNames()[0]
  );
}

/** The sheet named in the page's address, if there is one. */
function sheetNamedInAddress() {
  const name = nameInAddress();
  if (model.partDef(name)) return name;
  return null;
}

/**
 * The name after # in the page's address: ".../#Control" gives "Control".
 * location.hash is the "#Control" part; the address encodes some characters
 * (a space is "%20"), and decodeURIComponent turns them back.
 */
function nameInAddress() {
  const withoutHash = location.hash.slice(1);
  return decodeURIComponent(withoutHash);
}

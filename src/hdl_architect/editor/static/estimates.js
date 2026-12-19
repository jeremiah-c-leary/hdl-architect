// HA 2: resource estimates. The roll-up is the core's (GET /api/resources):
// this module fetches it whenever model files change and hands it to the
// resource banner and the utilization view. A block's estimate is entered
// on the Estimate tab of its part def window (partestimatetab.js).
import * as model from "./model.js";
import * as resourceBanner from "./resourcebanner.js";
import * as resourceView from "./resourceview.js";
import * as state from "./state.js";

/** The server's last roll-up (core.resources.report_as_dict), or {error};
 * null until the first answer. */
let latestReport = null;
let latestTop = null; // the FPGA the roll-up is of

// ------------------------------------------------------------------ keeping up

/** Fetch the roll-up now, and again whenever model files change on disk. */
export function startResources() {
  window.addEventListener(state.MODEL_SAVED_EVENT, refreshResources);
  window.addEventListener(state.SHEET_OPENED_EVENT, refreshOnNewFpga);
  return refreshResources();
}

/** Another sheet: roll up again only if it belongs to another FPGA. */
function refreshOnNewFpga() {
  if (model.fpgaOf(state.editor.sheet) !== latestTop) refreshResources();
}

export async function refreshResources() {
  latestReport = await fetchReport();
  resourceBanner.showBanner(latestReport);
  resourceView.updateView(latestReport);
}

async function fetchReport() {
  const top = model.fpgaOf(state.editor.sheet);
  latestTop = top;
  if (!top) return { error: "No FPGA sheet: nothing to roll up." };
  const response = await fetch(`/api/resources?top=${encodeURIComponent(top)}`);
  return response.json();
}

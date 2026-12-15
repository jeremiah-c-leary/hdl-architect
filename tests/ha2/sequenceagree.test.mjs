// A scenario's sequence diagram is drawn twice (the editor imports no
// generator code; decided 2026-12-14): by HA 2 (scenarioseq.js,
// scenarioframes.js) and, for the SDD's 4.2, by drawing/sequence.py. This
// checks the two make the same scene from the same scenario: the lifelines
// in order, the rows (step boxes, dividers, arrows with their ◌ and frame
// crossings) and the open frames. The scenario is walked as
// scenarionested.test.mjs walks it (go → SYNC → A: DAC_CTRL → B: DAC_SPI →
// RF), and compared after each step is added; not after a frame is opened
// by hand, which the SDD (drawn as HA 2 shows it before anything is opened
// or folded) does not do.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, HERE, openPage, saved, startServer, waitFor } from "./harness.mjs";

const SHEET = "DacFpga";
const ACTION = "goToRf";
let server, page;

before(async () => {
  server = await startServer(join(HERE, "fixtures", "scenario_nested"));
  page = await openPage(server.url, SHEET);
  await E(page, "refreshActions()");
  await E(page, `openSequence('${ACTION}')`);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The SDD's scenes, in the shape of shownScenes. */
const PYTHON = `
import json, sys
from hdl_architect.core.actions import action_report, performed_as_dict
from hdl_architect.core.model import _JsonModel
from hdl_architect.drawing.sequence import placed_order, scene_of
folder, sheet = sys.argv[1], sys.argv[2]
model = _JsonModel([folder])
def row(each):
    if "box" in each:
        box = each["box"]
        return ["box", box["lane"], box["number"], box["node"]["step"]]
    if "divider" in each:
        return ["divider", each["divider"]]
    m = each["message"]
    crossings = [[c["frame"], c["port"], c["inward"]] for c in m.get("crossings") or []]
    return ["message", m["from"], m["to"], m["label"],
            m["open"]["part"] if m.get("open") else None,
            m["back"]["part"] if m.get("back") else None,
            bool(m.get("unwired")), m.get("closedFrame"), crossings]
scenes = {}
for action in action_report([folder], sheet).actions:
    if not action.tree:
        continue
    scene = scene_of(performed_as_dict(action), placed_order(model, sheet, action.name))
    scenes[action.name] = {
        "lanes": [[lane.id, lane.kind, lane.inside] for lane in scene.lanes],
        "rows": [row(each) for each in scene.rows],
        "frames": [[f["frame"], f["depth"], f["from"], f["to"]] for f in scene.frames],
    }
print(json.dumps(scenes))
`;

function sddScenes(folder) {
  const out = execFileSync("python3", ["-c", PYTHON, folder, SHEET]);
  return JSON.parse(out.toString());
}

/** HA 2's scenes, as scenarioseq.js builds them before drawing. */
function shownScenes() {
  return page.evaluate(async () => {
    const actions = await import("/static/actions.js");
    const seq = await import("/static/scenarioseq.js");
    const frames = await import("/static/scenarioframes.js");
    const row = (each) => {
      if (each.box)
        return ["box", each.box.lane, each.box.number, each.box.node.step];
      if (each.divider) return ["divider", each.divider];
      const m = each.message;
      const crossings = (m.crossings || []).map((c) => [
        c.frame,
        c.port,
        c.inward,
      ]);
      return [
        "message",
        m.from,
        m.to,
        m.label,
        m.open ? m.open.at.part : null,
        m.back ? m.back.part : null,
        Boolean(m.unwired),
        m.closedFrame || null,
        crossings,
      ];
    };
    const scenes = {};
    for (const action of actions.actionsOfSheet().actions) {
      if (!action.tree) continue;
      const scene = seq.authoredSceneOf(action);
      const lanes = seq.orderedLanes(scene, action.name);
      scenes[action.name] = {
        lanes: lanes.map((lane) => [lane.id, lane.kind, lane.inside]),
        rows: scene.rows.map(row),
        frames: frames
          .openFramesOver(lanes, scene.stepParts)
          .map((f) => [f.frame, f.depth, f.from, f.to]),
      };
    }
    return scenes;
  });
}

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

async function pick(label) {
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu",
  );
  await E(
    page,
    `[...document.querySelectorAll("#menu .mi")].find((entry) => entry.textContent === ${JSON.stringify(label)}).click()`,
  );
  await settled();
}

async function pickAtOpen(label) {
  await page.locator("#seqSvg circle.seq-open").click();
  await pick(label);
}

async function sameScenes(stage) {
  const shown = (await shownScenes())[ACTION];
  const sdd = sddScenes(server.dir)[ACTION];
  assert.ok(shown, `${stage}: HA 2 has the scenario's tree`);
  assert.deepEqual(sdd, shown, stage);
}

test("the same scene at every step of a walk down and up the hierarchy", async () => {
  await page.click('rect[data-edge="go"]');
  await pick("Synchronize");
  await sameScenes("go, Synchronize: ◌ at A, closed");
  await pickAtOpen("Open A ▸ (follow it inside)");
  await pickAtOpen("TuneDac");
  await sameScenes("TuneDac inside A: ◌ at B, closed");
  await pickAtOpen("Open B ▸ (follow it inside)");
  await pickAtOpen("SendSpiWrite");
  await sameScenes("SendSpiWrite inside B");
  await pickAtOpen("ConfigureRf");
  await sameScenes("ConfigureRf: back up to RF, every arrival taken");
});

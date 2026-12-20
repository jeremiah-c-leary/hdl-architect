// HA 2 names a usage after its definition as the core does
// (model.usageNameOf, core.action_ops.lower_first): a leading acronym is
// lowered whole (the button LED trial, 2026-12-20: lED_follows_BTN0).
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, before, test } from "node:test";
import { E, openPage, startServer } from "./harness.mjs";

const NAMES = [
  "ReadSensor",
  "LED_follows_BTN0",
  "DACTune",
  "ADC",
  "Software_arms_motors",
  "X1",
  "Tmp117::ShareMe",
];
let server, page;

before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The core's names, for the bare definition names. */
function coreNames() {
  const python = [
    "import json, sys",
    "from hdl_architect.core.action_ops import lower_first",
    "names = json.loads(sys.argv[1])",
    "print(json.dumps([lower_first(n.split('::')[-1]) for n in names]))",
  ].join("\n");
  const out = execFileSync("python3", ["-c", python, JSON.stringify(NAMES)]);
  return JSON.parse(out.toString());
}

test("a usage's name from its definition: HA 2 and the core agree", async () => {
  const shown = await E(
    page,
    `${JSON.stringify(NAMES)}.map((name) => usageNameOf(name))`,
  );
  assert.deepEqual(shown, coreNames());
  assert.equal(shown[1], "led_follows_BTN0");
});

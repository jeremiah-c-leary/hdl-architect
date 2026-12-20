// How to import requirements is shown, not looked for (the user,
// 2026-12-20): with no requirements, the Requirements pane's [How to
// import…] opens the Import Requirements step, whose Fix lists the steps
// and ha.toml's settings, line by line, ready to copy.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, openPage, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
  await page.waitForSelector('#process [data-step="import-requirements"]');
  await page.click("#requirementsModeBtn");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const text = (selector) =>
  E(page, `document.querySelector(${JSON.stringify(selector)}).textContent`);

test("no requirements: the pane says so and offers How to import…", async () => {
  await page.waitForSelector(".rq-empty .rq-how");
  assert.match(await text(".rq-empty"), /^No requirements yet\./);
});

test("How to import… opens the step, its Fix kept line by line", async () => {
  await page.locator(".rq-how").click();
  await page.waitForSelector("#stepView:not([hidden])");
  const fix = await text('[data-rule="requirement_001"] .sw-fix-steps');
  const lines = fix.split("\n");
  assert.equal(lines[0], "Fix:");
  assert.ok(
    lines.some((line) => line.trim() === "[requirements]"),
    fix,
  );
  assert.equal(lines.at(-1), "3. Run: ha import-requirements");
});

// The Package window says why something was not done (the user,
// 2026-12-17: renaming a standard to DShot600, the name of a port def in
// the same package, looked as if nothing happened: the refusal went to the
// main window's hint line, behind the Package window). Rename… checks the
// name as it is typed; any refusal shows in the Package window itself.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer, waitFor } from "./harness.mjs";

const PACKAGE = "WifiPacketRouterInterfaces";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const shown = () =>
  E(
    page,
    "document.querySelector('#pkDetail .pk-detail')?.dataset.qualified || ''",
  );

async function selectInPackage(name) {
  await E(page, "document.getElementById('packageBtn').click()");
  const id = `def:${PACKAGE}::${name}`;
  await page.waitForSelector(`#pkTree [data-id="${id}"]`);
  await page.click(`#pkTree [data-id="${id}"]`);
  await waitFor(async () => (await shown()) === `${PACKAGE}::${name}`, name);
}

test("Rename… to a name taken in the package says so, OK stays off", async () => {
  await selectInPackage("CommandController");
  await page.click("#pkDetail button:text-is('Rename…')");
  await page.waitForSelector("dialog[open]");
  await page.locator("dialog[open] input").fill("TempReadController");
  const problem = await page
    .locator("dialog[open] .mm-dlg-problem")
    .innerText();
  assert.equal(
    problem,
    `TempReadController is already defined in ${PACKAGE} (port def).`,
  );
  await page.keyboard.press("Enter");
  assert.ok(await page.locator("dialog[open]").isVisible(), "still open");
  await page.locator("dialog[open] input").fill("CommandMaster");
  assert.equal(
    await page.locator("dialog[open] .mm-dlg-problem").innerText(),
    "",
  );
  await page.keyboard.press("Escape");
});

test("a refusal shows in the Package window, not behind it", async () => {
  await page.route("**/api/op", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        error: { code: "exists", message: "it has a reason" },
      }),
    }),
  );
  await page.click("#pkDetail button:text-is('Rename…')");
  await page.locator("dialog[open] input").fill("CommandMaster");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#pkMessage:not([hidden])");
  assert.equal(
    await page.locator("#pkMessage").innerText(),
    "Not done: it has a reason",
  );
  await page.unroute("**/api/op");
  await E(page, "closePackageWindow()");
  assert.ok(await E(page, "document.getElementById('pkMessage').hidden"));
});

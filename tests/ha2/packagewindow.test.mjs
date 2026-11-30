// The package window (packagewindow.js, packagechecks.js): the design's
// definitions, a tab per kind in the order they depend on each other, each
// marked ✓ or ⚠N, and the fixes made from it (Items…, Actions…). On the
// Wi-Fi router fixture, whose own interfaces carry no items yet.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, saved, startServer, waitFor } from "./harness.mjs";

let server, page;

before(async () => {
  server = await startServer();
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const tabTexts = () =>
  E(
    page,
    "[...document.querySelectorAll('#pkTabs .pk-tab')].map((b) => b.textContent)",
  );
const openTab = () =>
  E(page, "document.querySelector('#pkTabs .pk-tab.pk-open').dataset.tab");
const rowMark = (name) =>
  E(
    page,
    `document.querySelector('#pkBody [data-name=${name}] .pk-mark').textContent`,
  );
const isHidden = (id) => E(page, `document.getElementById('${id}').hidden`);

function todoCount(text) {
  const found = /⚠(\d+)/.exec(text);
  return found ? Number(found[1]) : 0;
}

test("Package opens on the first tab with something to fix; the tabs go Items, Interfaces, Actions, Parts", async () => {
  await E(page, "document.getElementById('packageBtn').click()");
  const tabs = await tabTexts();
  assert.deepEqual(
    tabs.map((text) => text.split(" ")[0]),
    ["Items", "Interfaces", "Actions", "Parts"],
  );
  assert.equal(tabs[0], "Items ✓");
  assert.equal(await openTab(), "interfaces");
  assert.equal(
    await E(page, "document.activeElement.dataset.tab"),
    "interfaces",
  );
  assert.equal(await rowMark("BitOut"), "⚠");
  assert.equal(await rowMark("BitIn"), "", "a mirror follows its driving role");
});

test("Items… on a row fixes it from here: the ⚠ goes, the tab's count drops", async () => {
  const before = todoCount((await tabTexts())[1]);
  await E(
    page,
    "document.querySelector('#pkBody [data-name=BitOut] button').click()",
  );
  await waitFor(
    () => E(page, "document.querySelector('dialog.ii-dialog') !== null"),
    "the Items window",
  );
  await E(
    page,
    "[...document.querySelectorAll('dialog.ii-dialog button')].find((b) => b.textContent === '+ Item').click()",
  );
  await page.keyboard.type("level");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Level");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(async () => (await rowMark("BitOut")) === "", "BitOut fixed");
  assert.equal(todoCount((await tabTexts())[1]), before - 1);
  assert.equal(await isHidden("packageView"), false, "still open");
});

test("Parts ▸ Open… opens the part def window over it (Ports, then Actions); Esc closes one window at a time", async () => {
  await E(page, "document.querySelector('#pkTabs [data-tab=parts]').click()");
  await E(
    page,
    "document.querySelector('#pkBody [data-name=Tmp117] button').click()",
  );
  await waitFor(
    async () => !(await isHidden("partActionsView")),
    "the Actions window",
  );
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    /: Tmp117/,
  );
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('#paTabs .pk-tab')].map((b) => b.dataset.tab)",
    ),
    ["ports", "actions"],
  );
  await E(page, "document.querySelector('#paTabs [data-tab=ports]').click()");
  assert.ok(
    await E(page, "document.querySelector('#paBody [data-port=i2c]') !== null"),
    "the Ports tab lists the part's ports",
  );
  await page.keyboard.press("Escape");
  assert.equal(await isHidden("partActionsView"), true);
  assert.equal(await isHidden("packageView"), false);
  await page.keyboard.press("Escape");
  assert.equal(await isHidden("packageView"), true);
});

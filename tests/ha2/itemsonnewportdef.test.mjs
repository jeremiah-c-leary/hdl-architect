// An item def given to a new port def stays on the Items tab (the user,
// 2026-12-17: "I created several items, but now they are gone"): the tab
// lists the item defs its part's ports and actions use, and the ones
// nothing uses yet. An interface no port is typed by yet (a new one, still
// listed on the Port defs tab) does not count as a use, so its items stay
// listed too. Items of an interface some port uses stay off other parts'
// tabs.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer } from "./harness.mjs";

let server, page;

/** New item defs: Fresh unused, Carried on a port def no port uses, Busy on one Holder uses. */
function newItems() {
  return {
    name: "NewItems",
    itemDefs: [{ name: "Fresh" }, { name: "Carried" }, { name: "Busy" }],
    portDefs: [
      {
        name: "NewLink",
        items: [{ name: "carried", direction: "out", type: "Carried" }],
      },
      {
        name: "UsedLink",
        items: [{ name: "busy", direction: "out", type: "Busy" }],
      },
    ],
    // Holder's port uses UsedLink, so Busy is in use (by Holder only)
    partDefs: [{ name: "Holder", ports: [{ name: "link", type: "UsedLink" }] }],
  };
}

before(async () => {
  server = await startServer();
  writeFileSync(
    join(server.dir, "new_items.json"),
    JSON.stringify({ schemaVersion: "0.14", package: newItems() }),
  );
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const itemsTabNames = () =>
  E(
    page,
    `[...document.querySelectorAll('#partActionsView tr[data-item-def]')]
      .map((row) => row.dataset.itemDef)`,
  );

test("the Items tab keeps the items of a port def no port uses yet", async () => {
  await E(page, `openPartActions(null, '${TOP}', 'items')`);
  const names = await itemsTabNames();
  assert.ok(names.includes("Fresh"), names.join(", "));
  assert.ok(names.includes("Carried"), names.join(", "));
});

test("an item of an interface another part uses stays off this part's tab", async () => {
  await E(page, `openPartActions(null, '${TOP}', 'items')`);
  const names = await itemsTabNames();
  assert.ok(!names.includes("Busy"), names.join(", "));
  await E(page, "openPartActions(null, 'Holder', 'items')");
  assert.ok((await itemsTabNames()).includes("Busy"));
});

// Resource estimates in HA 2 on a model without a target device (the frozen
// Wi-Fi fixture, from before devices): the banner and the menu say so (the
// banner's Choose a device… is in choosedevice.test.mjs).
import assert from "node:assert/strict";
import { test } from "node:test";
import { E, TOP, openPage, startServer, waitFor } from "./harness.mjs";

test("a model without a target device says so", async () => {
  const plain = await startServer();
  try {
    const plainPage = await openPage(plain.url);
    await waitFor(
      async () =>
        (
          await E(
            plainPage,
            "document.getElementById('resourceBanner').innerText",
          )
        ).includes("No target device."),
      "No target device.",
    );
    assert.match(
      await E(
        plainPage,
        `(partMenu({ clientX: 10, clientY: 10 }, '${TOP}', 'uart'), document.getElementById('menu').innerText)`,
      ),
      /Estimate: no target device/,
    );
    assert.deepEqual(plainPage.errors, []);
  } finally {
    await plain.stop();
  }
});

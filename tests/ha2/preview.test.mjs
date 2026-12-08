// The preview label (retrospective 5, 2026-12-07): `ha serve --preview`
// runs HA 2 on a copy of the model, and HA 2 says so on top and in the
// tab's title; without it, nothing is shown.
import assert from "node:assert/strict";
import { test } from "node:test";
import { E, FIXTURE, openPage, startServer } from "./harness.mjs";

const bannerText = (page) =>
  E(page, "document.getElementById('previewBanner')?.textContent ?? null");

test("a preview says so on top and in the tab's title", async () => {
  const server = await startServer(FIXTURE, ["--preview"]);
  const page = await openPage(server.url);
  assert.match(
    await bannerText(page),
    /^PREVIEW: a copy of the model, not your files \(/,
  );
  assert.match(await E(page, "document.title"), /^PREVIEW · /);
  await server.stop();
});

test("the preview's own text", async () => {
  const server = await startServer(FIXTURE, ["--preview", "PREVIEW of PR 80"]);
  const page = await openPage(server.url);
  assert.equal(await bannerText(page), "PREVIEW of PR 80");
  await server.stop();
});

test("the user's own HA 2 shows no label", async () => {
  const server = await startServer();
  const page = await openPage(server.url);
  assert.equal(await bannerText(page), null);
  assert.doesNotMatch(await E(page, "document.title"), /PREVIEW/);
  await server.stop();
});

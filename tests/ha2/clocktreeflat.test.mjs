// The clock tree window's [View]: "By subsystem" (today's, the default) or
// "Flat" (the user, 2026-12-14). Flat is drawn in the browser
// (clocktreeflat.js) and, for the SDD, in Python (drawing/clock_tree.py):
// two copies of one picture, so this checks they agree on the same model.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
  await E(page, `openSheet('${TOP}')`);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The SDD's drawing of the same model: its texts and its number of rects. */
const PYTHON = `
import json, re, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.drawing.clock_tree import clock_tree_svg
svg = clock_tree_svg(_JsonModel([sys.argv[1]]), sys.argv[2], sys.argv[3]) or ""
texts = [t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
         for t in re.findall(r"<text[^>]*>([^<]*)</text>", svg)]
print(json.dumps({"texts": texts, "rects": svg.count("<rect") - 1,
                  "lines": svg.count("<polyline")}))
`;

function sddDrawing(mode) {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, TOP, mode]);
  return JSON.parse(out.toString());
}

function shownDrawing() {
  return E(
    page,
    `({ texts: [...document.querySelectorAll('#ctSvg text')].map((t) => t.textContent),
        rects: document.querySelectorAll('#ctSvg rect').length,
        lines: document.querySelectorAll('#ctSvg polyline').length })`,
  );
}

for (const mode of ["clock", "reset"]) {
  test(`Flat draws the same ${mode} tree as the SDD`, async () => {
    await E(page, `openClockTree('${mode}')`);
    await page.selectOption("#ctView", "flat");
    const shown = await shownDrawing();
    assert.ok(
      shown.texts.some((words) => words.endsWith("part usages")),
      "a stack",
    );
    assert.deepEqual(shown, sddDrawing(mode));
    assert.equal(
      await E(page, "document.getElementById('ctSysrefL').hidden"),
      true,
      "no SYSREF choice",
    );
    await page.selectOption("#ctView", "subsystem");
    await E(page, "closeClockTree()");
  });
}

test("By subsystem is the default, and comes back with its opening boxes", async () => {
  await E(page, "openClockTree('clock')");
  assert.equal(await page.inputValue("#ctView"), "subsystem");
  await page.selectOption("#ctView", "flat");
  assert.equal(
    await E(page, "Boolean(document.querySelector('#ctSvg rect.ct-toggle'))"),
    false,
  );
  await page.selectOption("#ctView", "subsystem");
  assert.ok(
    await E(page, "Boolean(document.querySelector('#ctSvg rect.ct-toggle'))"),
    "today's view again",
  );
  await E(page, "closeClockTree()");
});

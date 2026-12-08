// HA 2: the preview label. `ha serve --preview` runs HA 2 on a copy of the
// model, to try a change before it is merged. A preview looked exactly like
// the user's own HA 2, and work went into the copy (retrospective 5,
// 2026-12-07); the label says, on top and in the tab's title, that this is
// not the user's model.

const TITLE_PREFIX = "PREVIEW · ";

/** Show the preview's label, when the server says this is a preview. */
export function showPreview(label) {
  if (!label || document.getElementById("previewBanner")) return;
  document.body.prepend(previewBar(label));
  document.title = TITLE_PREFIX + document.title;
}

function previewBar(label) {
  const bar = document.createElement("div");
  bar.id = "previewBanner";
  bar.textContent = label;
  bar.title = "This HA 2 edits a copy of the model, not your files";
  return bar;
}

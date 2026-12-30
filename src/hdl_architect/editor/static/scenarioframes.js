// HA 2: frames in the sequence diagram, for scenarios that go down and up
// the hierarchy (the user, 2026-12-13: "That way I can see the sequence
// diagram going down and up the hierarchy").
//
// A step's part is named by its path from the sheet ("A.B.DAC_SPI"). Each
// part with parts of its own on that path ("A", "A.B") is a frame: open, its
// parts are lifelines inside a box titled "A : SubsysA ▾"; closed, it is one
// lifeline, "A ▸", and what happens inside it is hidden. A frame opens by
// itself once a step is inside it; ▾ and ▸ fold and open it by hand. Nothing
// here is stored: it is how the view looks.
import * as model from "./model.js";
import * as state from "./state.js";

/** Frames opened (▸, or "Open A ▸" at a ◌) and folded (▾) by hand. */
const opened = new Set();
const folded = new Set();

export function openFrame(frame) {
  opened.add(frame);
  folded.delete(frame);
}

export function foldFrame(frame) {
  folded.add(frame);
  opened.delete(frame);
}

/** Open: opened by hand, or a step is inside it and it is not folded. */
export function isFrameOpen(frame, stepParts) {
  if (folded.has(frame)) return false;
  if (opened.has(frame)) return true;
  return stepParts.some((part) => part.startsWith(`${frame}.`));
}

/** "A.B.DAC_SPI" → ["A", "A.B"]: the frames a part is inside. */
export function framesAround(path) {
  const names = path.split(".");
  const around = [];
  for (let length = 1; length < names.length; length++)
    around.push(names.slice(0, length).join("."));
  return around;
}

/** The lifeline a part is drawn on: the outermost closed frame around it, else its own. */
export function shownPart(path, stepParts) {
  const closed = framesAround(path).find(
    (frame) => !isFrameOpen(frame, stepParts),
  );
  return closed || path;
}

/** The part's def, through its path from the open sheet. */
export function partDefAt(path) {
  return model.partType(state.editor.sheet, path) || "";
}

/** A part with parts of its own: a frame. */
export function isFrame(path) {
  const defName = partDefAt(path);
  return Boolean(defName) && model.partsOf(defName).length > 0;
}

/**
 * Into a part with parts of its own, through its binds, to the part that
 * takes what arrives at `at` ({part, port}), as core/part_paths.py
 * descends: {at, crossings}, the frame edges passed.
 */
export function descendInto(arrival) {
  let here = arrival;
  const crossings = [];
  while (isFrame(here.part)) {
    const inner = boundInside(partDefAt(here.part), here.port);
    if (!inner) break;
    crossings.push({ frame: here.part, port: here.port, inward: true });
    here = { part: `${here.part}.${inner.part}`, port: inner.port };
  }
  return { at: here, crossings };
}

/**
 * Every part inside that takes what arrives at `arrival` ({part, port}), as
 * core/part_paths.py descend_all: more than one where the frame's binds fan
 * out (a subsystem's rst feeds every part inside; P1, 2026-12-29). Each is
 * {part, port}; the frame itself when its port is bound to nothing inside.
 */
export function partsInside(arrival) {
  if (!isFrame(arrival.part)) return [arrival];
  const inner = innerEnds(partDefAt(arrival.part), arrival.port);
  if (!inner.length) return [arrival];
  return inner.flatMap((end) =>
    partsInside({ part: `${arrival.part}.${end.part}`, port: end.port }),
  );
}

function innerEnds(defName, port) {
  const definition = model.partDef(defName) || {};
  return (definition.bindings || [])
    .flatMap((bind) => farOf(bind, port))
    .map((end) => {
      const [part, inner] = end.split(".");
      return { part, port: inner };
    });
}

/** The inner part's port bound to the boundary port `port` of `defName`. */
function boundInside(defName, port) {
  const definition = model.partDef(defName) || {};
  const ends = (definition.bindings || []).flatMap((bind) => farOf(bind, port));
  if (ends.length !== 1) return null;
  const [part, inner] = ends[0].split(".");
  return { part, port: inner };
}

function farOf(bind, port) {
  const [first, second] = bind.ends;
  if (first === port && second.includes(".")) return [second];
  if (second === port && first.includes(".")) return [first];
  return [];
}

/**
 * Part lifelines in order with each frame's parts side by side, outermost
 * first. Within the sheet and within each frame: the order the user put
 * them in (`placed`: {owner: [names]}, "" for the sheet; lanemove.js), then
 * the rest by when each was first used.
 */
export function framedOrder(partLanes, placed = {}) {
  const rank = new Map();
  for (const lane of partLanes)
    rankOnce(rank, [...framesAround(lane.id), lane.id]);
  const keyOf = (lane) =>
    [...framesAround(lane.id), lane.id].map((prefix) =>
      placedRank(placed, prefix, rank),
    );
  return [...partLanes].sort((first, second) =>
    compareKeys(keyOf(first), keyOf(second)),
  );
}

/** Where the user put it among its siblings; after them, by first use. */
function placedRank(placed, prefix, rank) {
  const names = placed[ownerOf(prefix)] || [];
  const index = names.indexOf(ownName(prefix));
  if (index >= 0) return index;
  return UNPLACED + rank.get(prefix);
}

/** Past any list of placed siblings. */
const UNPLACED = 100000;

/** The frame a part (or frame) is in: "A.B.DAC_SPI" → "A.B"; "" for the sheet. */
export function ownerOf(path) {
  return path.split(".").slice(0, -1).join(".");
}

function ownName(path) {
  return path.split(".").at(-1);
}

/** Each frame and part its first-use rank, the first time it is seen. */
function rankOnce(rank, prefixes) {
  for (const prefix of prefixes)
    if (!rank.has(prefix)) rank.set(prefix, rank.size);
}

function compareKeys(first, second) {
  const length = Math.min(first.length, second.length);
  for (let index = 0; index < length; index++)
    if (first[index] !== second[index]) return first[index] - second[index];
  return first.length - second.length;
}

/**
 * The open frames to draw around the lanes: {frame, depth, from, to} with
 * the first and last column of their lanes.
 */
export function openFramesOver(lanes, stepParts) {
  const frames = new Map();
  lanes.forEach((lane, column) => {
    if (lane.kind !== "part") return;
    for (const frame of framesAround(lane.id))
      if (isFrameOpen(frame, stepParts)) widen(frames, frame, column);
  });
  return [...frames.values()];
}

function widen(frames, frame, column) {
  const found = frames.get(frame);
  if (found) {
    found.to = column;
    return;
  }
  const depth = frame.split(".").length;
  frames.set(frame, { frame, depth, from: column, to: column });
}

// HA 2: a leaf action def's steps (schema 0.16) read as the user's Gherkin
// (2026-12-12). The core speaks SysML (core/action_body.py: accept, send,
// fork, loop); this module is the reading, and nothing else uses it:
//
//   accept : Assert via prepare_tune        When  Assert arrives on prepare_tune
//   send tuneMode via dac_spi               Then  send tuneMode on dac_spi
//   fork { send a; send b; }                Then  send a …  And  send b …
//   loop { … } around the whole body        [✓] Repeat
//
// A line is {kind: "when" | "then" | "and", item, via}: for a When, `item`
// is an item def; for a Then or an And, one of the action's own items.
// Bodies this reading cannot show (a fork holding an accept, a loop inside
// the body) are shown as they are, read only.
import * as model from "./model.js";
import * as portItems from "./portitems.js";

export const WHEN = "when";
export const THEN = "then";
export const AND = "and";
/** A line's kind -> the way its port must carry the item. */
const DIRECTION_OF = { when: "in", then: "out", and: "out" };

// ------------------------------------------------------------------ steps to lines

/** {repeat, lines} of an action def's steps; null if they cannot be read as lines. */
export function readingOf(steps) {
  const repeat = steps.length === 1 && Boolean(steps[0].loop);
  const body = repeat ? steps[0].loop : steps;
  const lines = [];
  for (const step of body) {
    const read = linesOfStep(step);
    if (!read) return null;
    lines.push(...read);
  }
  return { repeat, lines };
}

function linesOfStep(step) {
  if (step.accept) return [line(WHEN, step.accept, step.via)];
  if (step.send) return [line(THEN, step.send, step.via)];
  if (step.fork && step.fork.every((branch) => branch.send))
    return step.fork.map((branch, index) =>
      line(index ? AND : THEN, branch.send, branch.via),
    );
  return null;
}

function line(kind, item, via) {
  return { kind, item, via };
}

// ------------------------------------------------------------------ lines to steps

/** The steps the lines say: a Then with Ands after it is a fork; Repeat wraps them in a loop. */
export function stepsOf(lines, repeat) {
  const steps = [];
  for (const each of lines) addStep(steps, each);
  if (repeat && steps.length) return [{ loop: steps }];
  return steps;
}

function addStep(steps, each) {
  if (each.kind === WHEN) steps.push({ accept: each.item, via: each.via });
  else if (each.kind === THEN) steps.push({ send: each.item, via: each.via });
  else joinToPrevious(steps, { send: each.item, via: each.via });
}

/** An And happens together with the step before it: they are a fork. */
function joinToPrevious(steps, step) {
  const previous = steps[steps.length - 1];
  if (previous.fork) previous.fork.push(step);
  else steps[steps.length - 1] = { fork: [previous, step] };
}

/** After a line is removed: an And with no Then (or And) before it is a Then. */
export function regrouped(lines) {
  return lines.map((each, index) => {
    if (each.kind !== AND || canFollow(lines[index - 1])) return each;
    return { ...each, kind: THEN };
  });
}

/** Can an And come after this line? Only after a Then or an And. */
export function canFollow(previous) {
  return Boolean(previous) && previous.kind !== WHEN;
}

// ------------------------------------------------------------------ ports

/** The way a line's port must carry its item: "in" for a When, "out" for a Then or an And. */
export function directionOf(kind) {
  return DIRECTION_OF[kind];
}

/** The item def a line moves: a When's own, a Then's item's. */
export function itemDefOf(action, each) {
  if (each.kind === WHEN) return each.item;
  const item = (action.items || []).find((own) => own.name === each.item);
  return item ? model.typeKey(item) : null;
}

/** The part def's ports that carry an item of this item def that way (a SpiWrite goes out as a SpiTransfer). */
export function carryingPorts(defName, itemDef, direction) {
  return model
    .portsOfDef(defName)
    .filter((port) => carries(port, itemDef, direction))
    .map(model.portId);
}

function carries(port, itemDef, direction) {
  return portItems
    .portItems(port)
    .some(
      (item) =>
        item.direction === direction &&
        model.travelsAs(itemDef, model.typeKey(item)),
    );
}

// ------------------------------------------------------------------ problems

/** "transmit carries no SpiWrite out", or "" when the line is fine. */
export function lineProblem(defName, action, each) {
  const itemDef = itemDefOf(action, each);
  if (!itemDef) return `${each.item} is not one of its items`;
  const direction = directionOf(each.kind);
  if (carryingPorts(defName, itemDef, direction).includes(each.via)) return "";
  return `${each.via} carries no ${model.unqualifiedName(itemDef)} ${direction}`;
}

/** What is wrong with the body as a whole: items no line sends, Repeat with no When. */
export function bodyProblems(action, reading) {
  const sent = new Set(
    reading.lines.filter((each) => each.kind !== WHEN).map((each) => each.item),
  );
  const problems = (action.items || [])
    .filter((item) => !sent.has(item.name))
    .map((item) => `no line sends ${item.name}`);
  const waits = reading.lines.some((each) => each.kind === WHEN);
  if (reading.repeat && reading.lines.length && !waits)
    problems.push("Repeat with no When: it would run again and again at once");
  return problems;
}

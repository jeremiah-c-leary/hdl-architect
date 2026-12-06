// HA 2: what the package window lists on each tab, and what is still
// incomplete there (a ⚠ and why). The tabs go in the order the definitions
// depend on each other (the user, 2026-11-29): item defs, then interfaces
// (their items are typed by item defs), then action defs (theirs too), then
// part defs (ports typed by interfaces; they perform action defs). A ⚠ sits
// on the tab of the definition that is incomplete, so a tab whose left-hand
// tabs are all ✓ can be worked on.
//
// Only the design's own definitions are listed (not the library's).
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";

export const TABS = [
  { key: "items", label: "Items", kind: "item def" },
  { key: "interfaces", label: "Interfaces", kind: "port def" },
  { key: "actions", label: "Actions", kind: "action def" },
  { key: "parts", label: "Parts", kind: "part def" },
];

/** The rows of every tab: {items: [row], interfaces: [row], ...}; a row has `problems` ([text]). */
export function packageRows() {
  return {
    items: itemRows(),
    interfaces: interfaceRows(),
    actions: actionRows(),
    parts: partRows(),
  };
}

/** How many rows of a tab have something to fix. */
export function problemCount(rows) {
  return rows.filter((row) => row.problems.length).length;
}

function ownDefinitions(collection) {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, collection),
    );
}

/** Its qualified name: the Package window finds its row by it. */
function qualifiedOf(definition) {
  return model.qualifiedNameOf(model.keyOf(definition));
}

/** Where a definition belongs: "Design" or "IP" here (the library's are not listed). */
function levelOf(definition) {
  return model.levelOfDefinition(model.keyOf(definition));
}

function itemsText(items) {
  return items
    .map((item) => `${item.direction} ${model.itemText(item.name, item.type)}`)
    .join(", ");
}

function untypedProblems(items) {
  return items
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

// ------------------------------------------------------------------ Items [item def]

/** The design's item defs: where each is used; ⚠ when nothing uses it. */
function itemRows() {
  return ownDefinitions("itemDefs").map((definition) => {
    const usedBy = itemUsers(definition.name);
    const problems = usedBy.length ? [] : ["nothing uses it yet"];
    return {
      name: definition.name,
      qualified: qualifiedOf(definition),
      level: levelOf(definition),
      usedBy,
      problems,
    };
  });
}

/** "TimeStampSource.time", "EnableTimeStamp.time": the interfaces' and action defs' items it types. */
function itemUsers(itemDef) {
  const users = [];
  for (const kind of ["portDefs", "actionDefs"])
    for (const definition of ownDefinitions(kind))
      users.push(...typedItems(definition, itemDef));
  return users;
}

function typedItems(definition, itemDef) {
  const items = definition.items || definition.parameters || [];
  return items
    .filter((item) => model.typeKey(item) === itemDef)
    .map((item) => `${definition.name}.${item.name}`);
}

// ------------------------------------------------------------------ Interfaces [port def]

/** The design's interfaces: their signals and items, how many ports use them; ⚠ when a role carries no items. */
function interfaceRows() {
  return ownDefinitions("portDefs").map((definition) => ({
    name: definition.name,
    qualified: qualifiedOf(definition),
    level: levelOf(definition),
    role: roleText(definition),
    signals: (definition.attributes || [])
      .map((signal) => signal.name)
      .join(", "),
    items: itemsText(portItems.interfaceItems(definition.name)),
    ports: portsTyped(definition.name),
    canEditItems: !definition.isAbstract,
    problems: interfaceProblems(definition),
  }));
}

function roleText(definition) {
  if (definition.isAbstract) return "family";
  if (definition.conjugateOf)
    return `mirror of ${model.keyFor(definition.conjugateOf)}`;
  return "role";
}

/** How many port usages, on every part def, are typed by it. */
function portsTyped(portDefName) {
  let count = 0;
  for (const name of model.partDefNames())
    count += model
      .portsOfDef(name)
      .filter((port) => model.typeKey(port) === portDefName).length;
  return count;
}

/** A driving role (not a family, not a mirror, not a clock or reset) must carry something. */
function interfaceProblems(definition) {
  if (definition.isAbstract || definition.conjugateOf) return [];
  if (interfaces.isGlobalNet(definition.name)) return [];
  const items = portItems.interfaceItems(definition.name);
  if (!items.length)
    return ["carries no items: the Actions window cannot offer its ports"];
  return untypedProblems(items);
}

// ------------------------------------------------------------------ Actions [action def]

/** The part defs' action defs (not the scenarios, which sheets perform): their items; ⚠ for none, or an untyped one. */
function actionRows() {
  return ownDefinitions("actionDefs")
    .filter((definition) => performers(definition.name).length)
    .map((definition) => {
      const items = definition.parameters || [];
      return {
        name: definition.name,
        qualified: qualifiedOf(definition),
        items: itemsText(items),
        performedBy: performers(definition.name).join(", "),
        problems: actionProblems(items),
      };
    });
}

function actionProblems(items) {
  if (!items.length) return ["gets and gives nothing yet"];
  return untypedProblems(items);
}

/** "TIMESTAMP (enableTimeStamp)": the part defs, not sheets, that perform it. */
function performers(actionDef) {
  return partActionDefs().flatMap((name) =>
    performsOf(name)
      .filter((perform) => model.typeKey(perform) === actionDef)
      .map((perform) => `${name} (${perform.name})`),
  );
}

function partActionDefs() {
  return model.partDefNames().filter((name) => !model.isSheet(name));
}

function performsOf(defName) {
  return model.partDef(defName).performs || [];
}

// ------------------------------------------------------------------ Parts [part def]

/** The design's part defs, not sheets: their actions, the ports no action uses; ⚠ for an item with no port. */
function partRows() {
  return ownDefinitions("partDefs")
    .filter((definition) => isPartRow(definition.name))
    .map((definition) => ({
      name: definition.name,
      qualified: qualifiedOf(definition),
      kind: model.kindOf(definition.name) || "",
      actions: performsOf(definition.name)
        .map((perform) => perform.name)
        .join(", "),
      unusedPorts: unusedPorts(definition.name).join(", "),
      problems: unportedItems(definition.name),
    }));
}

function isPartRow(name) {
  const definition = model.partDef(name);
  return !definition.isAbstract && !model.isSheet(name);
}

/** "enableTimeStamp.time travels by no port". */
function unportedItems(defName) {
  return performedItems(defName)
    .filter((performed) => !performed.end)
    .map((performed) => `${performed.ref} travels by no port`);
}

/** Every item of every action the part def performs: {ref: "perform.item", end: "port.item" or ""}. */
function performedItems(defName) {
  return performsOf(defName).flatMap((perform) =>
    actionItemsOf(perform).map((item) => ({
      ref: `${perform.name}.${item.name}`,
      end: portItems.itemPortEnd(defName, perform, item),
    })),
  );
}

function actionItemsOf(perform) {
  const definition = model.definition(model.typeKey(perform));
  return (definition && definition.parameters) || [];
}

/** The part def's ports (not clocks or resets) no action's item travels by. */
function unusedPorts(defName) {
  const used = usedPortNames(defName);
  return model
    .portsOfDef(defName)
    .filter((port) => !port.type || !interfaces.isGlobalNet(port.type))
    .map(model.portId)
    .filter((name) => !used.has(name));
}

function usedPortNames(defName) {
  const ends = performedItems(defName)
    .map((performed) => performed.end)
    .filter(Boolean);
  return new Set(ends.map((end) => end.split(".")[0]));
}

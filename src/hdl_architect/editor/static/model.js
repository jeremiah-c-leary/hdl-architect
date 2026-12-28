// HA 2: the SysML model: its packages (one per model file) and an index of
// every definition by name, with the questions the editor asks about them,
// and the wires on a sheet. This module owns that data: other modules go
// through these functions, never to the data itself.
import * as state from "./state.js";

/** The model files: {file, model (one SysML package), layout, version, layoutVersion}. */
let sysmlPackages = [];
/**
 * Every SysML definition, by qualified name ("user_lib::uart"):
 * {pkg, coll, def, qualified, owner}. `owner` is the qualified name of the
 * part def that owns it (an owned action def, schema 0.13), else null.
 * Rebuilt after every change. Names are scoped by package (decision 17):
 * several packages may each define `uart`.
 */
let definitionsByQualified = new Map();
/** Each name's definitions (one name, several packages). */
let definitionsByName = new Map();
/** Every definition by the name lists show it under: the shortest name that means only it. */
let sysmlDefinitions = {};
/** Each definition (the very object) -> that name. */
let keysByDefinition = new WeakMap();
/** Each usage (a perform, a step, a part, a port, an item, ...) -> the key of the definition it is in. */
let usageContexts = new WeakMap();

/** The JSON collections that hold definitions, one per kind of definition. */
const DEFINITION_COLLECTIONS = [
  "partDefs",
  "portDefs",
  "attributeDefs",
  "itemDefs",
  "metadataDefs",
  "actionDefs",
];

// ------------------------------------------------------------------ packages

/** The [ip] folders (file ids): a model file under one is an IP's. */
let ipFolders = [];

/** Take the model files the server sent, and index their definitions. */
export function load(packages, folders) {
  sysmlPackages = packages;
  ipFolders = folders || [];
  indexSysmlDefinitions();
}

/** Every model file, each holding one SysML package. */
export function allSysmlPackages() {
  return sysmlPackages;
}

/** A model file an operation created (the design's interfaces package). */
export function addSysmlPackage(sysmlPackage) {
  sysmlPackages.push(sysmlPackage);
}

/** The model file with this file name. */
export function packageInFile(file) {
  return sysmlPackages.find((sysmlPackage) => sysmlPackage.file === file);
}

/** A library file (under a library/ folder, as `ha new` makes it), not the design's own. */
export function isLibraryPackage(sysmlPackage) {
  return /(^|\/)library\//.test(sysmlPackage.file);
}

/** A model file in one of the [ip] folders (an IP's, as IP mode lists them). */
export function isIpPackage(sysmlPackage) {
  return ipFolders.some((folder) => sysmlPackage.file.startsWith(`${folder}/`));
}

/**
 * An IP's group: the folders between its IP folder and its block folder
 * ("Clock_Domain_Crossing" for ip/Clock_Domain_Crossing/rst_sync/sysml/
 * rst_sync.json); "" when it has none or is not an IP.
 */
export function ipGroupOf(sysmlPackage) {
  const folder = ipFolders.find((each) =>
    sysmlPackage.file.startsWith(`${each}/`),
  );
  if (!folder) return "";
  const inside = sysmlPackage.file.slice(folder.length + 1).split("/");
  return inside.slice(0, blockDepth(inside) - 1).join("/");
}

/** How many folders deep the block folder is (the one holding sysml/). */
function blockDepth(segments) {
  const modelFolder = segments.lastIndexOf("sysml");
  if (modelFolder >= 0) return modelFolder;
  return segments.length - 1;
}

/**
 * Where a model file's definitions belong (the user, 2026-12-05): "Library"
 * (ships with HA), "IP", or "Design"; "" for none. The Shared level (a
 * team's library) is not built yet.
 */
export function levelOf(sysmlPackage) {
  if (!sysmlPackage) return "";
  if (isLibraryPackage(sysmlPackage)) return "Library";
  if (isIpPackage(sysmlPackage)) return "IP";
  return "Design";
}

/** The level of the package a definition (by its key) is in. */
export function levelOfDefinition(name) {
  return levelOf(packageOf(name));
}

/** The design's own model files: every one but the library's. */
export function designPackages() {
  return sysmlPackages.filter(
    (sysmlPackage) => !isLibraryPackage(sysmlPackage),
  );
}

/** The name of a model file's SysML package. */
export function nameOfPackage(sysmlPackage) {
  return packageName(sysmlPackage);
}

/** A model file's definitions of one kind ("portDefs", ...), its inner packages' too. */
export function definitionsOfKind(sysmlPackage, collection) {
  return packageTree(sysmlPackage.model.package).flatMap(
    (sysmlModel) => sysmlModel[collection] || [],
  );
}

function packageName(sysmlPackage) {
  return sysmlPackage.model.package.name;
}

// ------------------------------------------------------------------ the definitions index

/**
 * Build the index of every SysML definition in every package (part, port,
 * attribute, item, metadata and action defs, and the action defs a part def
 * owns), by qualified name, with its package. Rebuilt after every change, so
 * lookups like partDef("Uart") stay current.
 */
export function indexSysmlDefinitions() {
  definitionsByQualified = new Map();
  definitionsByName = new Map();
  for (const sysmlPackage of sysmlPackages)
    indexTree(sysmlPackage, sysmlPackage.model.package, "");
  indexKeys();
}

/** A package (a file's, or one inside it), its part defs' own action defs, and its inner packages. */
function indexTree(sysmlPackage, sysmlModel, prefix) {
  const path = prefix + sysmlModel.name;
  indexDefinitionsOf(sysmlPackage, sysmlModel, path);
  for (const owner of sysmlModel.partDefs || [])
    indexOwnedBy(sysmlPackage, owner, `${path}::${owner.name}`);
  for (const inner of sysmlModel.packages || [])
    indexTree(sysmlPackage, inner, path + "::");
}

function indexOwnedBy(sysmlPackage, owner, ownerName) {
  for (const definition of owner.actionDefs || [])
    addEntry({
      pkg: sysmlPackage,
      coll: "actionDefs",
      def: definition,
      qualified: `${ownerName}::${definition.name}`,
      owner: ownerName,
    });
}

/** Index one definition; the first of two with one qualified name wins (the server reports the clash). */
function addEntry(entry) {
  if (definitionsByQualified.has(entry.qualified)) return;
  definitionsByQualified.set(entry.qualified, entry);
  const named = definitionsByName.get(entry.def.name) || [];
  definitionsByName.set(entry.def.name, [...named, entry]);
}

function indexKeys() {
  sysmlDefinitions = {};
  keysByDefinition = new WeakMap();
  usageContexts = new WeakMap();
  for (const entry of definitionsByQualified.values()) {
    const key = referenceTo(entry.qualified, null);
    sysmlDefinitions[key] = entry;
    keysByDefinition.set(entry.def, key);
    indexUsagesOf(entry.def, key);
  }
}

/** The usages a definition holds, each to be read in it (a perform's type: the part def's own first). */
const TYPED_USAGES = [
  "parts",
  "ports",
  "attributes",
  "items",
  "parameters",
  "performs",
  "actions",
];

function indexUsagesOf(definitionObject, key) {
  for (const collection of TYPED_USAGES)
    for (const usage of definitionObject[collection] || [])
      usageContexts.set(usage, key);
}

/**
 * A file's SysML package and every package inside it (schema 0.12: the
 * groups of the Actions window). Their definitions belong to the file.
 */
function packageTree(sysmlModel) {
  const inner = sysmlModel.packages || [];
  return [sysmlModel, ...inner.flatMap(packageTree)];
}

function indexDefinitionsOf(sysmlPackage, sysmlModel, path) {
  for (const collection of DEFINITION_COLLECTIONS) {
    const definitions = sysmlModel[collection] || [];
    for (const definition of definitions)
      addEntry({
        pkg: sysmlPackage,
        coll: collection,
        def: definition,
        qualified: `${path}::${definition.name}`,
        owner: null,
      });
  }
}

// ------------------------------------------------------------------ reading a name (decision 17)

/**
 * The definition a name means, read as core/names.py reads it: written in
 * part def `scope` (a qualified name), its own definition first; else the
 * one package-level definition so named; a qualified name (`user_lib::uart`,
 * `XbarM3::Forward`) means the one whose qualified name ends so. A bare name
 * no package defines may mean the one owned definition so named. Two
 * candidates: undefined (ambiguous; the server says so).
 */
function resolveEntry(name, scope) {
  if (!name) return undefined;
  const own = ownEntry(name, scope);
  if (own) return own;
  const found = candidatesFor(name);
  if (found.length !== 1) return undefined;
  return found[0];
}

function ownEntry(name, scope) {
  if (!scope || isQualified(name)) return undefined;
  return definitionsByQualified.get(`${scope}::${name}`);
}

function candidatesFor(name) {
  const named = definitionsByName.get(unqualifiedName(name)) || [];
  if (isQualified(name))
    return named.filter((entry) => endsWithName(entry.qualified, name));
  const packageLevel = named.filter((entry) => entry.owner === null);
  if (packageLevel.length > 0) return packageLevel;
  return named;
}

function isQualified(name) {
  return name.includes("::");
}

function endsWithName(qualified, name) {
  return qualified === name || qualified.endsWith("::" + name);
}

/** The shortest way to write a reference to a definition from part def `scope` (null: a package). */
function referenceTo(qualified, scope) {
  const parts = qualified.split("::");
  for (let start = parts.length - 1; start >= 0; start -= 1) {
    const text = parts.slice(start).join("::");
    if (meansQualified(text, scope, qualified)) return text;
  }
  return qualified;
}

function meansQualified(text, scope, qualified) {
  const entry = resolveEntry(text, scope);
  return entry !== undefined && entry.qualified === qualified;
}

/**
 * The part def a reference written in definition `context` is read in: the
 * part def itself, or the one that owns an owned action def; null else.
 */
function scopeOf(context) {
  const entry = resolveEntry(context, null);
  if (!entry) return null;
  if (entry.coll === "partDefs") return entry.qualified;
  return entry.owner;
}

/** Every definition in one package and the packages inside it, of every kind. */
function definitionsIn(sysmlPackage) {
  return packageTree(sysmlPackage.model.package).flatMap((sysmlModel) =>
    DEFINITION_COLLECTIONS.flatMap(
      (collection) => sysmlModel[collection] || [],
    ),
  );
}

// ------------------------------------------------------------------ definitions by name

/** "Pkg::Uart" -> "Uart": a definition's name without its package. */
export function unqualifiedName(name) {
  return (name || "").split("::").pop();
}

/** A usage named after its definition: ReadSensor -> readSensor; a leading
 *  acronym lowered whole: LED_follows -> led_follows, DACTune -> dacTune
 *  (as core.action_ops.lower_first). */
export function usageNameOf(definitionName) {
  const bare = unqualifiedName(definitionName);
  let capitals = bare.match(/^[A-Z]*/)[0].length;
  if (capitals > 1 && /[a-z]/.test(bare.charAt(capitals))) capitals -= 1;
  capitals = Math.max(capitals, 1);
  return bare.slice(0, capitals).toLowerCase() + bare.slice(capitals);
}

/** "temp : TempReading", or "temp" while the item has no item def yet. */
export function itemText(name, type) {
  if (!type) return name;
  return `${name} : ${keyFor(type)}`;
}

/** `context`: the definition the name is written in (its key), if any. */
function entryFor(name, context) {
  if (name in sysmlDefinitions && !context) return sysmlDefinitions[name];
  return resolveEntry(name, scopeOf(context));
}

/** Is there a definition (of any kind) with this name (written in `context`)? */
export function isDefined(name, context) {
  return entryFor(name, context) !== undefined;
}

/** The definition with this name (written in `context`), of any kind; null if there is none. */
export function definition(name, context) {
  const entry = entryFor(name, context);
  if (!entry) return null;
  return entry.def;
}

function definitionInCollection(name, collection, context) {
  const entry = entryFor(name, context);
  if (!entry || entry.coll !== collection) return null;
  return entry.def;
}

/** The action def with this name, written in `context` (a part def's own first). */
export function actionDef(name, context) {
  return definitionInCollection(name, "actionDefs", context);
}

/**
 * The name lists show a definition under (the shortest that means only it:
 * `uart`, or `user_lib::uart` when two packages define one), for the
 * definition a name written in `context` means; the name itself if none.
 */
export function keyFor(name, context) {
  const entry = entryFor(name, context);
  if (!entry) return name;
  return keysByDefinition.get(entry.def);
}

/** The name lists show this definition (the object) under; undefined if not indexed. */
export function keyOf(definitionObject) {
  return keysByDefinition.get(definitionObject);
}

/**
 * The key of a usage's type (a perform's action def, a step's, a part's
 * part def, a port's port def), read where the usage is written; "" if it
 * has no type.
 */
export function typeKey(usage) {
  if (!usage || !usage.type) return "";
  return keyFor(usage.type, usageContexts.get(usage));
}

/** Do two names, each written in its context, mean the same definition? */
export function sameDefinition(first, second) {
  const one = entryFor(first.name, first.context);
  return one !== undefined && one === entryFor(second.name, second.context);
}

/** The part def that owns an owned action def (its key); null for any other definition. */
export function ownerOf(name) {
  const entry = entryFor(name);
  if (!entry || !entry.owner) return null;
  return keysByDefinition.get(definitionsByQualified.get(entry.owner).def);
}

/**
 * A definition's name as written from inside part def `context` (its key),
 * for a window about that part def: its own definitions bare, anything else
 * qualified only as much as it must be there (`DroneControl::ForwardWrite`
 * when the part def owns a ForwardWrite of its own).
 */
export function nameFrom(name, context) {
  const entry = entryFor(name);
  if (!entry) return name;
  return referenceTo(entry.qualified, scopeOf(context));
}

/**
 * A definition's qualified name (`Tmp117Ip::Tmp117::ShareMe`), to send to
 * the server, which then means exactly it; the name itself if none.
 */
export function qualifiedNameOf(name) {
  const entry = entryFor(name);
  if (!entry) return name;
  return entry.qualified;
}

/** The part def with this name; null if there is none. */
export function partDef(name) {
  return definitionInCollection(name, "partDefs");
}

/** The port def (interface) with this name; null if there is none. */
export function portDef(name) {
  return definitionInCollection(name, "portDefs");
}

/** The attribute def with this name; null if there is none. */
export function attributeDef(name) {
  return definitionInCollection(name, "attributeDefs");
}

/**
 * The values of the enum def with this name (`enum def ActiveLevel { enum
 * high; enum low; }`, schema 0.15), by name; null if it is not an enum def.
 */
export function enumLiterals(name) {
  const definition = definitionInCollection(name, "attributeDefs");
  if (!definition || !definition.enumeratedValues) return null;
  return definition.enumeratedValues.map((value) => value.name);
}

/**
 * A value as a person reads it: an enum literal by its name (`low` for
 * `ActiveLevel::low`), anything else as written.
 */
export function valueText(value) {
  if (value && typeof value === "object" && value.expr)
    return value.expr.split("::").pop();
  return String(value);
}

/** The package a definition is in; null if there is no such definition. */
export function packageOf(name, context) {
  const entry = entryFor(name, context);
  if (!entry) return null;
  return entry.pkg;
}

/** The name of the package a definition is in. */
export function packageNameOf(name, context) {
  return packageName(packageOf(name, context));
}

// ------------------------------------------------------------------ lists of definitions

/** A port the generated HDL leaves out (@ExcludeFromHdl): drawn dashed. */
export function isExcludedFromHdl(port) {
  return (port.metadata || []).some(
    (applied) => applied.type.split("::").pop() === "ExcludeFromHdl",
  );
}

/** Every definition's name, in alphabetical order. */
function definitionNames() {
  return Object.keys(sysmlDefinitions).sort();
}

/** Every part def's name, in alphabetical order. */
export function partDefNames() {
  return definitionNames().filter((name) => partDef(name) !== null);
}

/** Every port def's (interface's) name, in alphabetical order. */
/** Every port def a port can be typed by (not abstract ones, such as MemoryMappedManager). */
export function portDefNames() {
  return definitionNames().filter(isConcretePortDef);
}

function isConcretePortDef(name) {
  const definition = portDef(name);
  return definition !== null && !definition.isAbstract;
}

/** Every action def's name, in alphabetical order. */
export function actionDefNames() {
  return definitionNames().filter((name) => isInCollection(name, "actionDefs"));
}

/** Every item def's name, in alphabetical order. */
export function itemDefNames() {
  return definitionNames().filter((name) => isInCollection(name, "itemDefs"));
}

/** An item def and those it specializes, directly or not, nearest first (keys): SpiWrite, SpiTransfer (schema 0.14). */
export function itemDefLine(name) {
  const line = [];
  const pending = [keyFor(name)];
  while (pending.length) {
    const next = pending.shift();
    if (line.includes(next)) continue;
    line.push(next);
    pending.push(...itemDefGenerals(next));
  }
  return line;
}

function itemDefGenerals(name) {
  const found = definitionInCollection(name, "itemDefs");
  if (!found) return [];
  return (found.specializes || []).map((general) => keyFor(general));
}

/** Can an item of `itemType` travel as one of `carrierType` (a port's item)? The same item def, or one it specializes: a SpiWrite is a SpiTransfer. */
export function travelsAs(itemType, carrierType) {
  return itemDefLine(itemType).includes(carrierType);
}

/** The item defs that specialize this one, directly or not (keys, alphabetical). */
export function specializationsOf(name) {
  const key = keyFor(name);
  return itemDefNames().filter(
    (other) => other !== key && itemDefLine(other).includes(key),
  );
}

function isInCollection(name, collection) {
  return definitionInCollection(name, collection) !== null;
}

/** A port usage's identifier, as wires and flows name it: its short name, else its name. */
export function portId(port) {
  return port.shortName || port.name;
}

/** Part defs you can add an instance of: not abstract, and not a kind (Rtl, ...). */
export function instantiablePartDefNames() {
  return partDefNames().filter(isInstantiable);
}

function isInstantiable(name) {
  return !partDef(name).isAbstract && !isKindName(name);
}

// ------------------------------------------------------------------ kinds

/** A kind is a part def that others specialize to say what they are (Rtl, Subsystem, ...). */
function isKindName(name) {
  return name in state.KIND_COLORS;
}

/** The kind of a part def: the first kind it specializes, directly or through other defs. */
export function kindOf(name) {
  return kindThrough(keyFor(name), new Set());
}

function kindThrough(name, visited) {
  if (isKindName(name)) return name;
  if (visited.has(name)) return null; // a specialization cycle: no kind
  visited.add(name);
  for (const general of generalsOf(name)) {
    const kind = kindThrough(keyFor(general), visited);
    if (kind) return kind;
  }
  return null;
}

/** The defs a part def specializes. */
function generalsOf(name) {
  const definition = partDef(name);
  if (!definition) return [];
  return definition.specializes || [];
}

// ------------------------------------------------------------------ sheets

/** A part def drawn as a sheet: it has parts, or is a container kind; never abstract. */
export function isSheet(name) {
  const definition = partDef(name);
  if (!definition || definition.isAbstract) return false;
  return hasParts(definition) || isContainerKind(name);
}

function hasParts(definition) {
  return (definition.parts || []).length > 0;
}

function isContainerKind(name) {
  return state.CONTAINER_KINDS.has(kindOf(name));
}

/** Every part def drawn as a sheet, in alphabetical order. */
export function sheetNames() {
  return partDefNames().filter(isSheet);
}

export function hasNoSheets() {
  return sheetNames().length === 0;
}

/** The FPGA's sheet, if the model has one (never the kind Fpga itself). */
export function fpgaSheet() {
  return sheetNames().find((name) => isFpga(name) && !isKindName(name));
}

/** The system sheet: the part def the FPGA sits in among the board's parts
 * (a SystemPart); undefined if the design has none. */
export function systemSheet() {
  return sheetNames().find(
    (name) => kindOf(name) === "SystemPart" && !isKindName(name),
  );
}

/** The FPGA a sheet belongs to: the sheet itself if it is an FPGA part def,
 * else the first FPGA (a subsystem's own FPGA is not looked up yet). */
export function fpgaOf(sheet) {
  if (sheet && isFpga(sheet) && !isKindName(sheet)) return sheet;
  return fpgaSheet();
}

function isFpga(name) {
  return ["Fpga", "FpgaPart"].includes(kindOf(name));
}

/** The board's parts and the system around the FPGA: not developed here. */
const BOARD_KINDS = ["SystemPart", "HwPart", "HwAssembly"];

/** A part def on the board, outside the FPGA (a system or a HW part). */
export function isOnTheBoard(name) {
  return BOARD_KINDS.includes(kindOf(name));
}

// ------------------------------------------------------------------ sheet rules
// Which part defs a sheet may hold (the user, 2026-12-28; the same table as
// core/sheet_rules.py): the system sheet the FPGA, HW parts and HW
// assemblies; an assembly's sheet HW parts and assemblies; the FPGA's and
// each subsystem's what goes inside the FPGA.
const PLACE_HOLDS = {
  system: ["fpga", "board"],
  board: ["board"],
  fpga: ["inside"],
  inside: ["inside"],
};
const BOARD_PART_KINDS = ["HwPart", "HwAssembly"];

/** Where a part def belongs: system, fpga, board or inside. */
export function placeOf(name) {
  const kind = kindOf(name);
  if (kind === "SystemPart") return "system";
  if (isFpga(name)) return "fpga";
  if (BOARD_PART_KINDS.includes(kind)) return "board";
  return "inside";
}

/** Whether `sheet`'s sheet may hold a part of `name`. */
export function sheetMayHold(sheet, name) {
  return PLACE_HOLDS[placeOf(sheet)].includes(placeOf(name));
}

/**
 * A part def inside the FPGA: not on the board, and not the FPGA itself.
 * Only these can be a crossbar or a clock domain crossing (the user,
 * 2026-12-20).
 */
export function isInsideFpga(name) {
  return !isOnTheBoard(name) && !isFpga(name);
}

/** The first part def (in the order they were read) with a part of this def: the sheet above it. */
export function sheetContaining(defName) {
  return Object.keys(sysmlDefinitions).find((name) =>
    hasPartOfDef(name, defName),
  );
}

function hasPartOfDef(sheetName, defName) {
  if (!partDef(sheetName)) return false;
  return partsOf(sheetName).some((part) =>
    sameDefinition({ name: part.type, context: sheetName }, { name: defName }),
  );
}

// ------------------------------------------------------------------ parts and ports

/** The parts of a part def. */
export function partsOf(defName) {
  return partDef(defName).parts || [];
}

/**
 * The name of a part's def, as lists show it (`uart`, or `user_lib::uart`
 * when two packages have one); null if there is no such part. A path
 * ("A.B.DAC_SPI") names a part inside parts (2026-12-13).
 */
export function partType(defName, partName) {
  const [first, ...inner] = (partName || "").split(".");
  const part = findPart(defName, first);
  if (!part) return null;
  const type = keyFor(part.type, defName);
  if (!inner.length) return type;
  return partType(type, inner.join("."));
}

function findPart(defName, partName) {
  return partsOf(defName).find((part) => part.name === partName);
}

/** The part def and every part def it specializes, directly or through others. */
export function partGenerals(defName) {
  const found = new Set();
  const pending = [keyFor(defName)];
  while (pending.length) {
    const name = pending.pop();
    const definition = partDef(name);
    if (found.has(name) || !definition) continue;
    found.add(name);
    for (const general of definition.specializes || [])
      pending.push(keyFor(general));
  }
  return found;
}

/** The ports of a part def; none if there is no such part def. */
export function portsOfDef(defName) {
  const definition = partDef(defName);
  if (!definition) return [];
  return definition.ports || [];
}

function hasPort(defName, portName) {
  return portsOfDef(defName).some((port) => port.name === portName);
}

/** A port's readable name, else its identifier. */
export function shown(port) {
  return port.label || port.name;
}

/**
 * The other role of an interface: Axi4LiteManager <-> Axi4LiteSubordinate.
 * An interface without a named second role is its own counterpart (the far
 * end uses it conjugated, ~T).
 */
/**
 * The port def whose signals a port carries: one that adds nothing of its
 * own and specializes one concrete port def (and abstract marks, such as
 * MemoryMapRoot: Axi4LiteManagerRoot :> Axi4LiteManager, MemoryMapRoot) is
 * that one, so it wires to that one's other end (as core.ops.Model.bus).
 */
export function busOf(portDefName) {
  let current = keyFor(portDefName);
  for (;;) {
    const definition = portDef(current);
    if (!definition || addsOwn(definition)) return current;
    const concrete = (definition.specializes || [])
      .map((general) => keyFor(general))
      .filter((name) => portDef(name) && !portDef(name).isAbstract);
    if (concrete.length !== 1) return current;
    current = concrete[0];
  }
}

function addsOwn(definition) {
  const own = [definition.attributes || [], definition.items || []];
  return own.some((list) => list.length > 0);
}

export function counterpart(portDefName) {
  if (!portDefName) return undefined;
  const ownDefinition = portDef(portDefName);
  if (ownDefinition && ownDefinition.conjugateOf)
    return ownDefinition.conjugateOf;
  const mirror = portDefNames().find((name) => isMirrorOf(name, portDefName));
  return mirror || portDefName;
}

function isMirrorOf(name, portDefName) {
  const mirrored = portDef(name).conjugateOf;
  if (!mirrored) return false;
  return sameDefinition(
    { name: mirrored, context: name },
    { name: portDefName },
  );
}

// ------------------------------------------------------------------ imports

/**
 * Every definition a package refers to must be visible in it: add the
 * imports that are missing.
 */
export function repairImports() {
  for (const sysmlPackage of sysmlPackages) repairImportsOf(sysmlPackage);
}

function repairImportsOf(sysmlPackage) {
  for (const reference of referencesIn(sysmlPackage))
    if (isDefined(reference.name, reference.context))
      ensureImport(sysmlPackage, reference);
}

/**
 * The names a package's definitions (its part defs' own action defs too)
 * refer to, each with the definition it is written in: what they
 * specialize, mirror, or are typed by.
 */
function referencesIn(sysmlPackage) {
  return definitionsAndOwnedIn(sysmlPackage).flatMap(referencesWithContext);
}

function referencesWithContext(definitionObject) {
  const context = keyOf(definitionObject);
  return referencesOf(definitionObject)
    .filter(Boolean)
    .map((name) => ({ name, context }));
}

function definitionsAndOwnedIn(sysmlPackage) {
  const definitions = definitionsIn(sysmlPackage);
  const owned = definitions.flatMap((each) => each.actionDefs || []);
  return [...definitions, ...owned];
}

/** The JSON collections in a definition that hold usages typed by other definitions. */
const USAGE_COLLECTIONS = [
  "parts",
  "ports",
  "attributes",
  "items",
  "parameters",
  "performs",
  "metadata",
];

function referencesOf(definition) {
  const usages = USAGE_COLLECTIONS.flatMap(
    (collection) => definition[collection] || [],
  );
  const types = usages.map((usage) => usage.type);
  return [...(definition.specializes || []), definition.conjugateOf, ...types];
}

function ensureImport(sysmlPackage, reference) {
  if (isVisibleIn(sysmlPackage, reference)) return;
  const sysmlModel = sysmlPackage.model.package;
  sysmlModel.imports = sysmlModel.imports || [];
  const owner = packageNameOf(reference.name, reference.context);
  sysmlModel.imports.push({ name: owner + "::*" });
}

/** Can a package use this definition (a name written in a context) without a new import? */
function isVisibleIn(sysmlPackage, reference) {
  const owner = packageOf(reference.name, reference.context);
  if (!owner || owner === sysmlPackage) return true;
  return importedPackageNames(sysmlPackage).includes(packageName(owner));
}

function importedPackageNames(sysmlPackage) {
  const imports = sysmlPackage.model.package.imports || [];
  return imports.map((imported) => imported.name.replace(/::\*$/, ""));
}

// ------------------------------------------------------------------ wires on a sheet

/**
 * A wire end as written in the model ("uart.tx", or "sys_clock" for the
 * sheet's own port) as an end the sheet can draw; null if it cannot be drawn
 * here (a deeper chain, or a part or port that does not exist).
 */
export function parseEnd(sheetName, endText) {
  const segments = endText.split(".");
  if (segments.length === 1) return sheetPortEnd(sheetName, endText);
  if (segments.length === 2) return partPortEnd(sheetName, segments);
  return null;
}

function sheetPortEnd(sheetName, portName) {
  if (!hasPort(sheetName, portName)) return null;
  return { kind: "edge", port: portName };
}

function partPortEnd(sheetName, [partName, portName]) {
  const part = findPart(sheetName, partName);
  if (!part || !hasPort(part.type, portName)) return null;
  return { kind: "part", part: partName, port: portName };
}

/** A drawable end as the model writes it: "uart.tx", or "sys_clock". */
export function endStr(end) {
  if (end.kind === "edge") return end.port;
  return `${end.part}.${end.port}`;
}

/** Wire ends on a sheet that name a part or port that does not exist. */
export function brokenEnds(sheetName) {
  return allWireEnds(sheetName).filter((endText) =>
    isBrokenEnd(sheetName, endText),
  );
}

function allWireEnds(sheetName) {
  const definition = partDef(sheetName);
  const wires = [
    ...(definition.connections || []),
    ...(definition.bindings || []),
  ];
  return wires.flatMap((wire) => wire.ends);
}

function isBrokenEnd(sheetName, endText) {
  const segments = endText.split(".");
  if (segments.length === 1) return !hasPort(sheetName, endText);
  if (segments.length === 2) return isBrokenPartEnd(sheetName, segments);
  return false;
}

function isBrokenPartEnd(sheetName, [partName, portName]) {
  const part = findPart(sheetName, partName);
  if (!part) return true;
  if (!partDef(part.type)) return false; // an unknown def is its own problem, reported by the check
  return !hasPort(part.type, portName);
}

/**
 * The wires a sheet can draw (connections and bindings whose two ends are
 * both drawable), and how many it cannot draw (hidden).
 */
export function wiresOf(sheetName) {
  const definition = partDef(sheetName);
  const connections = definition.connections || [];
  const bindings = definition.bindings || [];
  const wires = [
    ...drawableWires(sheetName, connections, "connect"),
    ...drawableWires(sheetName, bindings, "bind"),
  ];
  const hidden = connections.length + bindings.length - wires.length;
  return { wires, hidden };
}

/** Each wire with both ends drawable, with its kind and its index in the model's list. */
function drawableWires(sheetName, modelWires, kind) {
  const wires = [];
  modelWires.forEach((wire, index) => {
    const endA = parseEnd(sheetName, wire.ends[0]);
    const endB = parseEnd(sheetName, wire.ends[1]);
    if (endA && endB) wires.push({ kind, idx: index, a: endA, b: endB });
  });
  return wires;
}

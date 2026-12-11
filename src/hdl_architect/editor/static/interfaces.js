// HA 2: interfaces (port defs) by family, for the menus that choose one
// (Add a port ▸, Set interface ▸).
//
// A family is an abstract port def, such as SPI. An interface's driving role
// specializes it (the first abstract port def it specializes), and its
// mirror role (conjugateOf) belongs to the same family. The standard
// library's families come first; the families the design defines come after
// a divider. A role the design adds to a library family is listed in that
// family, after a divider of its own.
import * as model from "./model.js";
import * as portItems from "./portitems.js";

/** The standard library's port defs (src/hdl_architect/library). */
const LIBRARY_PACKAGE = "PortDefs";
/** Where an interface with no family is listed. */
const OTHER = "Other";

// ------------------------------------------------------------------ families

/** {library: [family], design: [family]}; family = {name, doc, roles}. */
export function familiesBySource() {
  const families = new Map();
  for (const name of portDefsInOrder()) addToFamily(families, name);
  const all = [...families.values()].filter((family) => family.roles.length);
  return {
    library: all.filter((family) => family.inLibrary),
    design: all.filter((family) => !family.inLibrary),
  };
}

/** Every port def's name, in the order the files define them. */
function portDefsInOrder() {
  const names = [];
  for (const sysmlPackage of model.allSysmlPackages()) {
    const portDefs = sysmlPackage.model.package.portDefs || [];
    names.push(...portDefs.map((definition) => definition.name));
  }
  return names;
}

function addToFamily(families, name) {
  const definition = model.portDef(name);
  if (definition.isAbstract) return ensureFamily(families, name);
  const family = ensureFamily(families, familyOf(name));
  family.roles.push({ name, inLibrary: isInLibrary(name) });
  return family;
}

function ensureFamily(families, name) {
  if (!families.has(name)) families.set(name, newFamily(name));
  return families.get(name);
}

function newFamily(name) {
  const definition = model.portDef(name);
  return {
    name,
    doc: definition ? definition.doc || "" : "",
    inLibrary: name === OTHER || isInLibrary(name),
    roles: [],
  };
}

/**
 * The family of a port def: an abstract port def it specializes, else Other.
 * One built on a concrete port def is in that one's family
 * (`Axi4LiteManagerRoot :> Axi4LiteManager, MemoryMapRoot` is AXI4Lite's,
 * not MemoryMapRoot's).
 */
export function familyOf(name) {
  const definition = model.portDef(name);
  if (!definition) return OTHER;
  if (definition.conjugateOf)
    return familyOf(shortName(definition.conjugateOf));
  const generals = (definition.specializes || []).map(shortName);
  const builtOn = generals.find((general) => !isAbstract(general));
  if (builtOn) return familyOf(builtOn);
  return generals.find(isAbstract) || OTHER;
}

function isAbstract(name) {
  const definition = model.portDef(name);
  return Boolean(definition && definition.isAbstract);
}

function isInLibrary(name) {
  return model.packageNameOf(name) === LIBRARY_PACKAGE;
}

function shortName(name) {
  return name.split("::").pop();
}

// ------------------------------------------------------------------ the menu entries

/**
 * Menu entries that choose an interface: each family ▸ its roles, the
 * design's families after a divider, then `extras` (e.g. "New interface…").
 * `choice` = {current, pick(name)}.
 */
export function interfaceEntries(choice, extras) {
  const families = familiesBySource();
  const entries = families.library.map((family) => familyEntry(family, choice));
  if (families.design.length)
    entries.push({ sep: true }, { head: "This design" });
  entries.push(...families.design.map((family) => familyEntry(family, choice)));
  if (extras.length) entries.push({ sep: true }, ...extras);
  return entries;
}

function familyEntry(family, choice) {
  return {
    label: family.name,
    submenu: () => roleEntries(family, choice),
  };
}

function roleEntries(family, choice) {
  const entries = family.doc ? [{ head: family.doc }] : [];
  const mine = family.roles.filter((role) => !role.inLibrary);
  const library = family.roles.filter((role) => role.inLibrary);
  entries.push(...library.map((role) => roleEntry(role.name, choice)));
  if (mine.length && library.length) entries.push({ sep: true });
  if (mine.length && library.length) entries.push({ head: "This design" });
  entries.push(...mine.map((role) => roleEntry(role.name, choice)));
  return entries;
}

function roleEntry(name, choice) {
  return {
    label: name === choice.current ? `${name}  ✓` : name,
    note: roleNote(name),
    act: () => choice.pick(name),
  };
}

/** What a role is: its doc, or which interface it is the other end of. */
export function roleNote(name) {
  const definition = model.portDef(name);
  if (definition.doc) return definition.doc;
  if (definition.conjugateOf)
    return `The other end of ${definition.conjugateOf}.`;
  return "";
}

// ------------------------------------------------------------------ settings

/**
 * An interface's settings: its undirected attributes of a scalar type, on
 * its driving role (a mirror has its base's). [{name, type, default, doc}]
 */
export function settingsOf(name) {
  const base = drivingRole(name);
  if (!base) return [];
  const all = [
    ...portItems.inheritedAttributes(base),
    ...(base.attributes || []),
  ];
  return all.filter(isSetting).map(settingOf);
}

const SETTING_TYPES = new Set(["Boolean", "Integer", "Real", "String"]);

function isSetting(attribute) {
  if (attribute.direction) return false;
  const type = shortName(attribute.type);
  return SETTING_TYPES.has(type) || model.enumLiterals(type) !== null;
}

/** {name, type, literals (an enum def's values, else null), default, doc}. */
function settingOf(attribute) {
  return {
    name: attribute.name,
    type: shortName(attribute.type),
    literals: model.enumLiterals(shortName(attribute.type)),
    default: attribute.default === undefined ? null : attribute.default,
    doc: attribute.doc || "",
  };
}

function drivingRole(name) {
  const definition = model.portDef(name);
  if (!definition) return null;
  if (definition.conjugateOf)
    return model.portDef(shortName(definition.conjugateOf));
  return definition;
}

/** A clock, reset or SYSREF interface: its ports are global nets. */
export function isGlobalNet(name) {
  return familyOf(name) === "ClocksAndResets";
}

"""Read a ReqIF file (OMG ReqIF 1.x) into plain Python: its specifications,
each a tree of objects, and each object's attribute values by name.

Python's standard XML reader is enough (SDD section 6, Round 5): HA takes
only an ID, a text and the tree, and never writes ReqIF. A value is read as
text whatever its datatype; an XHTML value is reduced to its words, and
whether it held a picture or a table is kept so the import can say what it
left out. Enumeration values are kept as their enum values' names.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from pathlib import Path

NAMESPACE = "http://www.omg.org/spec/ReqIF/20110401/reqif.xsd"
NS = {"r": NAMESPACE}
PICTURE_TAGS = {"object", "img"}
TABLE_TAGS = {"table"}
BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "tr",
    "td",
    "th",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
}


class ReqifError(Exception):
    """The file is not ReqIF HA can read."""


@dataclass(frozen=True)
class Value:
    """One attribute value, as text."""

    text: str
    has_picture: bool = False
    has_table: bool = False


@dataclass(frozen=True)
class SpecObject:
    """One object of the file: a requirement, a heading, or anything else."""

    identifier: str
    long_name: str
    type_name: str
    values: dict[str, Value]


@dataclass
class Node:
    """An object's place in a specification's tree."""

    spec_object: SpecObject
    children: list["Node"] = field(default_factory=list)


@dataclass
class Specification:
    """One specification (a document or module) and its tree."""

    long_name: str
    nodes: list[Node]


@dataclass
class ReqifFile:
    specifications: list[Specification]
    attribute_names: set[str]
    unplaced: list[SpecObject]  # objects in no specification's tree


def read(path: Path) -> ReqifFile:
    """The file's specifications, read with the standard library."""
    root = parsed_root(path)
    names = attribute_definitions(root)
    enums = enum_values(root)
    types = {
        each.get("IDENTIFIER"): each.get("LONG-NAME", "")
        for each in root.iterfind(".//r:SPEC-OBJECT-TYPE", NS)
    }
    objects = {
        each.get("IDENTIFIER"): spec_object(each, names, types, enums)
        for each in root.iterfind(".//r:SPEC-OBJECT", NS)
    }
    specifications = [
        Specification(each.get("LONG-NAME", ""), tree(each, objects))
        for each in root.iterfind(".//r:SPECIFICATION", NS)
    ]
    return ReqifFile(
        specifications, set(names.values()), unplaced(objects, specifications)
    )


def parsed_root(path: Path) -> ElementTree.Element:
    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        raise ReqifError(f"{path}: {error}") from None
    if root.tag != f"{{{NAMESPACE}}}REQ-IF":
        raise ReqifError(f"{path}: not a ReqIF file (its root is {root.tag})")
    return root


def attribute_definitions(root: ElementTree.Element) -> dict[str, str]:
    """Attribute definition identifier -> its name, for every datatype."""
    return {
        each.get("IDENTIFIER"): each.get("LONG-NAME", "")
        for each in root.iterfind(".//r:SPEC-ATTRIBUTES/*", NS)
    }


def enum_values(root: ElementTree.Element) -> dict[str, str]:
    """Enum value identifier -> its name."""
    return {
        each.get("IDENTIFIER"): each.get("LONG-NAME", "")
        for each in root.iterfind(".//r:ENUM-VALUE", NS)
    }


def spec_object(element, names: dict, types: dict, enums: dict) -> SpecObject:
    type_reference = element.find("r:TYPE/r:SPEC-OBJECT-TYPE-REF", NS)
    type_name = types.get(type_reference.text, "") if type_reference is not None else ""
    values = {}
    for value in element.iterfind("r:VALUES/*", NS):
        definition = value.find("r:DEFINITION/*", NS)
        if definition is not None and definition.text in names:
            values[names[definition.text]] = value_of(value, enums)
    return SpecObject(
        element.get("IDENTIFIER", ""), element.get("LONG-NAME", ""), type_name, values
    )


def value_of(value: ElementTree.Element, enums: dict) -> Value:
    """A value as text: THE-VALUE, an XHTML THE-VALUE's words, or enum names."""
    if value.get("THE-VALUE") is not None:
        return Value(value.get("THE-VALUE"))
    xhtml = value.find("r:THE-VALUE", NS)
    if xhtml is not None:
        return xhtml_value(xhtml)
    chosen = value.iterfind("r:VALUES/r:ENUM-VALUE-REF", NS)
    return Value(", ".join(enums.get(each.text, "") for each in chosen))


def xhtml_value(element: ElementTree.Element) -> Value:
    tags = {local_name(each.tag) for each in element.iter()}
    return Value(
        " ".join("".join(words_of(element)).split()),
        has_picture=bool(tags & PICTURE_TAGS),
        has_table=bool(tags & TABLE_TAGS),
    )


def words_of(element: ElementTree.Element) -> list[str]:
    """An XHTML element's text, with a space where a block (a paragraph, a
    line break, a cell) ends, and none inside a line (`<b>FPGA</b>'s`)."""
    pieces = [element.text or ""]
    for child in element:
        pieces += words_of(child)
        if local_name(child.tag) in BLOCK_TAGS:
            pieces.append(" ")
        pieces.append(child.tail or "")
    return pieces


def local_name(tag) -> str:
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def tree(parent: ElementTree.Element, objects: dict) -> list[Node]:
    nodes = []
    for hierarchy in parent.iterfind("r:CHILDREN/r:SPEC-HIERARCHY", NS):
        reference = hierarchy.find("r:OBJECT/r:SPEC-OBJECT-REF", NS)
        if reference is None or reference.text not in objects:
            raise ReqifError(f"a hierarchy node names no known object: {reference}")
        nodes.append(Node(objects[reference.text], tree(hierarchy, objects)))
    return nodes


def unplaced(objects: dict, specifications: list[Specification]) -> list[SpecObject]:
    placed = {
        node.spec_object.identifier
        for specification in specifications
        for node in walk(specification.nodes)
    }
    return [each for key, each in objects.items() if key not in placed]


def walk(nodes: list[Node]):
    """Every node, depth first, in document order."""
    for node in nodes:
        yield node
        yield from walk(node.children)

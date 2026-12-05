"""
hdl_architect.core.names - names scoped by package, as in SysML.

A definition's identity is its qualified name: the packages it is in, then
its name (`user_lib::uart`; `DroneSys::Scenarios::ArmMotors` for one in a
package inside a file's package). A part def is a namespace too: an action
def it owns is `XbarIp::Xbar::ForwardRead` (schema 0.13). A name has to be
unique only in its own namespace, so a vendor library, a user library and a
project may each have a `uart` (the user, 2026-12-05).

How a reference is read (stricter than SysML, so that no reader guesses):

    bare name, inside a part def   the part def's own definition, if it has one
    bare name                      the one package-level definition so named
    qualified, e.g. Xbar::Forward  the definition whose qualified name ends so

A bare name that two packages define is ambiguous: it must be written
qualified. (SysML would pick by the package's imports; SysON, checked
2026-12-05, silently takes the first import, so the model never relies on
that.) Which definitions a package may use at all (its imports) is checked
by the model reader, not here.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Entry:
    """One definition and where it is."""

    qualified: str  # e.g. "user_lib::uart"
    kind: str  # the collection it is in: "partDefs", "actionDefs", ...
    definition: dict
    package: str  # its file's package: imports are per file (nested ones share)
    file: object  # the file it is in (a Path, or a file id in the editor)
    owner: str | None = None  # the part def that owns it, if any (qualified)

    @property
    def name(self) -> str:
        return self.definition["name"]


class Ambiguous(Exception):
    """A bare name that more than one package defines."""

    def __init__(self, name: str, candidates: list[str]):
        self.name = name
        self.candidates = sorted(candidates)
        listed = ", ".join(self.candidates)
        super().__init__(f"'{name}' is ambiguous: write one of {listed}")


class Clash(Exception):
    """Two definitions with one qualified name."""

    def __init__(self, first: Entry, second: Entry):
        self.first = first
        self.second = second
        super().__init__(
            f"{second.qualified} declared in both {first.file} and {second.file}"
        )


def last_part(name: str | None) -> str:
    """`Pkg::Uart` -> `Uart`."""
    return (name or "").split("::")[-1]


def is_qualified(name: str) -> bool:
    return "::" in name


def owner_of(qualified: str) -> str:
    """`Pkg::Xbar::Forward` -> `Pkg::Xbar`."""
    return qualified.rsplit("::", 1)[0]


@dataclass
class NameIndex:
    """Every definition, by qualified name, and the reading rules above."""

    by_qualified: dict[str, Entry] = field(default_factory=dict)
    by_name: dict[str, list[Entry]] = field(default_factory=dict)

    def add(self, entry: Entry) -> None:
        """Index a definition; Clash if its qualified name is taken."""
        if entry.qualified in self.by_qualified:
            raise Clash(self.by_qualified[entry.qualified], entry)
        self.by_qualified[entry.qualified] = entry
        self.by_name.setdefault(entry.name, []).append(entry)

    def find(
        self, name: str, kinds=None, owner: str | None = None, lenient=False
    ) -> Entry | None:
        """The definition a reference means, or None if there is none.
        `kinds`: only these collections (e.g. ("partDefs",)). `owner`: the
        qualified name of the part def the reference is written in.
        `lenient`: a bare name nothing outside a part def has may mean the
        one action def a part def owns by that name (for a name typed into
        an operation; never for a reference in the model)."""
        if not name:
            return None
        own = self._owned(name, owner, kinds)
        if own is not None:
            return own
        found = self.candidates(name, kinds)
        if not found and lenient and not is_qualified(name):
            found = self._all_owned(name, kinds)
        if len(found) > 1:
            raise Ambiguous(name, [entry.qualified for entry in found])
        return found[0] if found else None

    def candidates(self, name: str, kinds=None) -> list[Entry]:
        """Every definition a reference could mean, ignoring the reader's owner."""
        entries = self.by_name.get(last_part(name), [])
        if kinds is not None:
            entries = [entry for entry in entries if entry.kind in kinds]
        if is_qualified(name):
            return [entry for entry in entries if _ends_with(entry.qualified, name)]
        return [entry for entry in entries if entry.owner is None]

    def _all_owned(self, name: str, kinds) -> list[Entry]:
        entries = self.by_name.get(name, [])
        return [
            entry
            for entry in entries
            if entry.owner is not None and (kinds is None or entry.kind in kinds)
        ]

    def _owned(self, name: str, owner: str | None, kinds) -> Entry | None:
        if owner is None or is_qualified(name):
            return None
        entry = self.by_qualified.get(f"{owner}::{name}")
        if entry is None or (kinds is not None and entry.kind not in kinds):
            return None
        return entry

    def reference(self, qualified: str, owner: str | None = None) -> str:
        """The shortest way to write a reference to a definition from inside
        `owner` (or from a package): its bare name when that means it, else
        the shortest qualified name that does."""
        parts = qualified.split("::")
        for start in range(len(parts) - 1, -1, -1):
            text = "::".join(parts[start:])
            if self._means(text, qualified, owner):
                return text
        return qualified

    def _means(self, text: str, qualified: str, owner: str | None) -> bool:
        try:
            entry = self.find(text, owner=owner)
        except Ambiguous:
            return False
        return entry is not None and entry.qualified == qualified

    def entries(self):
        return self.by_qualified.values()


def _ends_with(qualified: str, name: str) -> bool:
    return qualified == name or qualified.endswith("::" + name)

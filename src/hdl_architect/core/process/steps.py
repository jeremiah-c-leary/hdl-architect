"""The steps of the design process, as the PROCESS pane draws them (the
process outline, 2026-12-19). A step with steps inside is a BPMN
sub-process: it folds, and its badge sums its steps' findings, each once.
Steps HA has no rules for yet are greyed: Scaffold Design, Implement,
Build and the SDD only need other steps done, and that is deferred (the
user, 2026-12-19: "I want to see how the rest of the design works out").
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    slug: str
    name: str
    steps: tuple[Step, ...] = ()
    greyed: bool = False

    def walk(self):
        """This step and every step inside it, depth first."""
        yield self
        for inner in self.steps:
            yield from inner.walk()


def step(name: str, *steps: Step, greyed: bool = False) -> Step:
    return Step(slug_of(name), name, tuple(steps), greyed)


def slug_of(name: str) -> str:
    """ "Select FPGA Device" -> "select-fpga-device" (what --step takes)."""
    return name.lower().replace(" ", "-")


PROCESS = step(
    "Process",
    step(
        "Create Quote",
        step("Create System Model"),
        step("Decompose FPGA"),
        step("Estimate"),
        step("Select FPGA Device"),
    ),
    step(
        "Develop",
        step("Import Requirements"),
        step(
            "Detail Architecture",
            step("Define Clocks"),
            step("Define Resets"),
            step("Clock Domain Crossing"),
            step("Memory Map"),
        ),
        step("Define Behaviour"),
        step("Trace Requirements"),
        step("Scaffold Design", greyed=True),
        step("Implement", greyed=True),
        step("Build", greyed=True),
        step("Document", step("SDD", greyed=True)),
    ),
)


def step_named(slug: str) -> Step | None:
    return next((each for each in PROCESS.walk() if each.slug == slug), None)


def path_to(slug: str) -> list[Step]:
    """The steps from the top down to `slug`'s, the top left out."""
    return find_path(PROCESS, slug)[1:]


def find_path(here: Step, slug: str) -> list[Step]:
    if here.slug == slug:
        return [here]
    for inner in here.steps:
        found = find_path(inner, slug)
        if found:
            return [here, *found]
    return []

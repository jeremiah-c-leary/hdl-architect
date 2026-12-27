"""The activities of the design process, as the PROCESS pane draws them
(the process outline, 2026-12-19), in BPMN's terms: a sub-process has
activities inside (it folds, and its badge sums their findings, each
once); a task has none. The code still calls each one a Step (process
phases outline, P4). Activities HA has no rules for yet are greyed:
Scaffold Design, Implement, Build and the SDD only need others done, and
that is deferred (the user, 2026-12-19: "I want to see how the rest of
the design works out").
"""

from __future__ import annotations

from dataclasses import dataclass

TASK, SUB_PROCESS = "task", "sub-process"


@dataclass(frozen=True)
class Step:
    slug: str
    name: str
    steps: tuple[Step, ...] = ()
    greyed: bool = False
    purpose: str = ""  # what the step is for, one line (its window says it)

    @property
    def kind(self) -> str:
        """BPMN's word for it: a sub-process has activities inside, a task
        has none (the owner, 2026-12-27: HA says task and sub-process)."""
        return SUB_PROCESS if self.steps else TASK

    def label(self) -> str:
        """ "Detail Architecture (sub-process)"."""
        return f"{self.name} ({self.kind})"

    def walk(self):
        """This step and every step inside it, depth first."""
        yield self
        for inner in self.steps:
            yield from inner.walk()


def step(name: str, *steps: Step, greyed: bool = False) -> Step:
    slug = slug_of(name)
    return Step(slug, name, tuple(steps), greyed, PURPOSES.get(slug, ""))


# What each step is for: the first line of its window.
PURPOSES = {
    "create-quote": "enough of the design to price it: the system, the "
    "FPGA's blocks, their size and a device.",
    "create-system-model": "the FPGA in its system: the hardware it talks "
    "to, the interfaces between them, and their standards and documents.",
    "decompose-fpga": "the FPGA broken down into subsystems and blocks, "
    "each described, with ports that say their interfaces.",
    "estimate": "each block's resources, so the FPGA's total is known.",
    "select-fpga-device": "the device the design is for, with room to spare.",
    "develop": "the design detailed enough to build: its requirements, "
    "architecture, behaviour and documents.",
    "import-requirements": "the requirements the design must meet, from "
    "the requirements tool.",
    "detail-architecture": "the clocks, resets, clock domain crossings and "
    "memory map: the structure the RTL is written to.",
    "define-clocks": "every clock on a net, and every port saying the "
    "clock it is synchronous to.",
    "define-resets": "every reset on a net, with its reset style.",
    "clock-domain-crossing": "the clocks in groups, and every crossing "
    "between them reviewed.",
    "memory-map": "every block with registers at its address, with no " "overlaps.",
    "define-behaviour": "what the FPGA does: scenarios, and the actions "
    "and items each part performs.",
    "trace-requirements": "every requirement reaching a part that meets it.",
    "scaffold-design": "the design's files and cores written from the "
    "model (not checked by HA yet).",
    "implement": "the RTL written and verified (not checked by HA yet).",
    "build": "the bitstream built for the device (not checked by HA yet).",
    "document": "the design's documents, generated from the model.",
    "sdd": "the Software Design Description (not checked by HA yet).",
}


def slug_of(name: str) -> str:
    """ "Select FPGA Device" -> "select-fpga-device" (what --activity takes)."""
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

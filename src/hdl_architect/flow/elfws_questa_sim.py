"""An ELFWS parser for a Questa simulation log with UVM (the platform register
test's platform_test.log). `ha scaffold` copies this file, as it is, to the
top's gen/tb/platform/elfws_questa_sim.py; use it with
`elfws report --parser <that file> ...`.

Each message's ID is its severity and its own ID, so a waiver names both and
cannot hide an error by accident:

    # ** Warning: (vsim-3015) ...           Warning/vsim-3015
    # ** Warning: NUMERIC_STD."=": ...      Warning/NUMERIC_STD
    # ** Error: ...                         Error/<id>
    # UVM_WARNING file(1) @ 5: x [ID] ...   UVM_WARNING/ID
    # UVM_ERROR, UVM_FATAL                  likewise

A Questa message's next line (`Time: ... Instance: ...`) is part of its
message, so a waiver can name the instance. UVM_INFO and Notes are not
warnings; neither is the summary (`UVM_ERROR :    0`).
"""

import re

from elfws import warning, warning_list

HEADER_LINES = 40
QUESTA = re.compile(r"^\*\* (Warning|Error|Fatal)(?: \(suppressible\))?: (.*)$")
CODE = re.compile(r"^\((\w+-\d+)\)\s*(.*)$")
FIRST_WORD = re.compile(r"^([A-Za-z]\w*)")
UVM = re.compile(r"^(UVM_WARNING|UVM_ERROR|UVM_FATAL) (?!:).*?\[([^\]]+)\]\s*(.*)$")
CONTINUATION = "   "


def get_vendor():
    return ["Siemens", "Mentor Graphics"]


def get_tool_name():
    return "questa_sim"


def without_prefix(line):
    """A transcript line without Questa's `# `."""
    line = line.rstrip("\n")
    if line.startswith("# "):
        return line[2:]
    return line[1:] if line == "#" else line


def is_logfile(lines):
    for number, line in enumerate(lines):
        text = without_prefix(line)
        if text.startswith("vsim ") or "Questa" in text:
            return True
        if number == HEADER_LINES:
            return False
    return False


def extract_warnings(lines):
    found = warning_list.WarningList()
    texts = [without_prefix(line) for line in lines]
    for index, text in enumerate(texts):
        message = questa_message(text, texts, index) or uvm_message(text)
        if message is not None:
            warning_id, said = message
            found.add_warning(warning.LogWarning(warning_id, said, None, index + 1))
    return found


def questa_message(text, texts, index):
    """(ID, message) of a `** Warning:` line, its next line included."""
    match = QUESTA.match(text)
    if match is None:
        return None
    severity, said = match.groups()
    code = CODE.match(said)
    if code:
        name, said = code.groups()
    else:
        word = FIRST_WORD.match(said)
        name = word.group(1) if word else "message"
    following = texts[index + 1] if index + 1 < len(texts) else ""
    if following.startswith(CONTINUATION):
        said = f"{said} {following.strip()}"
    return f"{severity}/{name}", said


def uvm_message(text):
    match = UVM.match(text)
    if match is None:
        return None
    severity, name, said = match.groups()
    return f"{severity}/{name}", said

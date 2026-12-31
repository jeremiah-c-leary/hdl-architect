"""An ELFWS parser for the log of an `ha` command (the user, 2026-12-31: the
SDD's warnings checked with ELFWS, as the tests' are). `ha scaffold` copies
this file, as it is, to the workspace's gen/elfws_ha.py; `doit sdd` uses it
with `elfws report --parser gen/elfws_ha.py ...`.

HA reports each problem as one line, and the ID is the text before its first
colon, so a waiver names a section or a process rule (a warning with no
such ID, like "warning: 'title_page' should hold keys", has the ID `warning`):

    warning: 4.2: nothing takes pulse at ...     4.2
    warning: scenario_001: ... no description    scenario_001
    error: needs ha.toml with [model] ...        error
    Traceback (most recent call last):           error

The log starts with the command, as `doit sdd` writes it (`$ ha gen sdd
...`), so a log with nothing to report is still recognised as ha's. An error,
or a crash, is reported as a warning with the ID `error`, so the
check fails on it like any warning no rule waives.
"""

import re

from elfws import warning, warning_list

HEADER_LINES = 40
WARNING = re.compile(r"^warning: (.*)$")
WITH_ID = re.compile(r"^([^:\s]+): (.*)$")
ERROR = re.compile(r"^error: (.*)$")
CRASH = "Traceback (most recent call last):"
COMMAND = "$ ha "


def get_vendor():
    return ["hdl-architect"]


def get_tool_name():
    return "ha"


def is_logfile(lines):
    for number, line in enumerate(lines):
        text = line.rstrip("\n")
        if text.startswith(COMMAND) or ha_message(text) is not None:
            return True
        if number == HEADER_LINES:
            return False
    return False


def extract_warnings(lines):
    found = warning_list.WarningList()
    for index, line in enumerate(lines):
        message = ha_message(line.rstrip("\n"))
        if message is not None:
            warning_id, said = message
            found.add_warning(warning.LogWarning(warning_id, said, None, index + 1))
    return found


def ha_message(text):
    """(ID, message) of a warning, an error or a crash; None for other lines."""
    match = WARNING.match(text)
    if match is not None:
        return warning_message(match.group(1))
    match = ERROR.match(text)
    if match is not None:
        return "error", match.group(1)
    if text == CRASH:
        return "error", "ha stopped with a Python error (the lines after it say where)"
    return None


def warning_message(said):
    """(its ID, the rest) when the text starts with one, else ("warning", it)."""
    match = WITH_ID.match(said)
    if match is None:
        return "warning", said
    return match.group(1), match.group(2)

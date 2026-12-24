"""Reads the formatting rules document for the tests that compare the code with it."""

from __future__ import annotations

import functools
import re
from pathlib import Path

import pytest

__all__ = ["RULES_DOC", "rules_text", "section", "table_rows"]

RULES_DOC = Path(__file__).parents[1] / "docs" / "song-sheet-formatting-rules.md"
HEADING = re.compile(r"^#{2,3} (\d+A?(?:\.\d+)?)\.?\s")
ANY_HEADING = re.compile(r"^#+\s")


@functools.cache
def rules_text() -> str:
    """Return the rules document's text, failing with a clear message when it is not there."""
    if not RULES_DOC.is_file():
        pytest.fail(f"the rules document is missing: {RULES_DOC}")
    return RULES_DOC.read_text(encoding="utf-8")


def section(number: str) -> list[str]:
    """Return the lines under the heading numbered ``number`` (for example ``2.6``).

    The section ends at the next heading of any kind, numbered or not. Fails the test when the
    heading is not in the document, so a renumbered rules document is reported instead of read
    as empty.
    """
    lines: list[str] = []
    inside = False
    for line in rules_text().splitlines():
        match = HEADING.match(line)
        if match:
            inside = match.group(1) == number
            continue
        if ANY_HEADING.match(line):
            inside = False
            continue
        if inside:
            lines.append(line)
    if not lines:
        pytest.fail(f"the rules document has no section {number}")
    return lines


def table_rows(number: str) -> list[list[str]]:
    """Return the cells of every body row of the first table in section ``number``.

    The header row and the ``|---|`` separator are left out, and code and bold marks are
    removed from every cell. Fails the test when the section has no table.
    """
    lines = [line for line in section(number) if line.startswith("|")]
    if len(lines) < 3:
        pytest.fail(f"the rules document has no table in section {number}")
    return [
        [
            cell.strip().replace("`", "").replace("**", "")
            for cell in line.strip().strip("|").split("|")
        ]
        for line in lines[2:]
    ]

"""Tests of the installed `song-chart` skill against the real commands (local).

The skill lives in the user's Claude configuration folder, outside this repository
(2026-12-24 spec, section 5). These tests fail, never skip, when it is not there.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

import pytest

from songsheets.cli import COMMANDS
from tests.skill_text import faults, uses

pytestmark = pytest.mark.local

SKILL = Path.home() / ".claude" / "skills" / "song-chart" / "SKILL.md"
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
NAME_LINE = re.compile(r"^name: (\S+)$", re.MULTILINE)


@functools.cache
def skill_text() -> str:
    """Return the installed skill's text, failing with a clear message when it is missing."""
    if not SKILL.is_file():
        pytest.fail("the song-chart skill is not installed: ~/.claude/skills/song-chart/SKILL.md")
    return SKILL.read_text(encoding="utf-8")


class TestInstalledSongChartSkill:
    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `song-chart`.

        Function under test: none; this reads the installed skill file
        """
        # Arrange
        front_matter = FRONT_MATTER.match(skill_text())
        assert front_matter is not None

        # Act
        name = NAME_LINE.search(front_matter.group(1))

        # Assert
        assert name is not None
        assert name.group(1) == "song-chart"

    def test_names_the_four_commands_it_is_built_on(self) -> None:
        """When the skill's code is read, uses should find build, import, check and meta.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        named = {use.command for use in uses(skill_text())}

        # Assert
        assert {"build", "import", "check", "meta"} <= named

    def test_names_no_command_or_option_that_sheets_lacks(self) -> None:
        """When the skill is compared with the real commands, faults should find nothing.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = uses(skill_text())

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []

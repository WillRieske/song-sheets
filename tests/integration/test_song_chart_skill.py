"""Tests of the installed `song-chart` skill against the real commands (local).

The skill lives in the user's Claude configuration folder, outside this repository
(2026-12-24 spec, section 5). These tests fail, never skip, when it is not there.
"""

from __future__ import annotations

import pytest

from songsheets.cli import COMMANDS
from tests.skill_text import faults, front_matter_name, installed_skill, uses

pytestmark = pytest.mark.local


def skill_text() -> str:
    """Return the installed skill's text, failing with a clear message when it is missing."""
    return installed_skill("song-chart")


class TestInstalledSongChartSkill:
    """Tests of the installed skill file against :mod:`songsheets.cli`'s commands."""

    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `song-chart`.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(skill_text())

        # Assert
        assert name == "song-chart"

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

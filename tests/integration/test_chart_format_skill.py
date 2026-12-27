"""Tests of the installed `chart-format` skill against the real commands (local).

The skill lives in the user's Claude configuration folder, outside this repository
(2026-12-26 spec, section 5.1). These tests fail, never skip, when it is not there.
"""

from __future__ import annotations

import pytest

from songsheets.cli import COMMANDS
from tests.skill_text import Use, faults, front_matter_name, installed_skill, uses

pytestmark = pytest.mark.local

SHEET_OPTIONS = frozenset({"--key", "--numbers", "--lyrics", "--congregation"})
"""The options of `sheets build` that ask for a sheet."""

TARGET_OPTIONS = frozenset({"--out", "--as", "--overwrite"})
"""The options of `sheets build` that say where the sheet goes."""


def builds() -> list[Use]:
    """Return each use of `sheets build` in the installed skill."""
    return [use for use in uses(installed_skill("chart-format")) if use.command == "build"]


def with_option(found: list[Use], option: str) -> list[Use]:
    """Return the uses in ``found`` written with ``option``."""
    return [use for use in found if option in use.options]


class TestInstalledChartFormatSkill:
    """Tests of the installed skill file against :mod:`songsheets.cli`'s commands."""

    def test_front_matter_names_the_skill(self) -> None:
        """When the skill file is read, its front matter should name `chart-format`.

        Function under test: :func:`tests.skill_text.front_matter_name`
        """
        # Arrange & Act
        name = front_matter_name(installed_skill("chart-format"))

        # Assert
        assert name == "chart-format"

    def test_names_the_four_commands_it_is_built_on(self) -> None:
        """When the skill's code is read, uses should find check, build, import and meta.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        named = {use.command for use in uses(installed_skill("chart-format"))}

        # Assert
        assert {"check", "build", "import", "meta"} <= named

    def test_names_no_command_or_option_that_sheets_lacks(self) -> None:
        """When the skill is compared with the real commands, faults should find nothing.

        Function under test: :func:`tests.skill_text.faults`
        """
        # Arrange
        found = uses(installed_skill("chart-format"))

        # Act
        lines = faults(found, COMMANDS)

        # Assert
        assert lines == []


class TestChartFormatSafeWrites:
    """Tests that the installed skill writes sheets only by the safe path (spec 5.1)."""

    def test_builds_a_trial_first_and_writes_beside_the_old_sheet(self) -> None:
        """When the skill's builds are read, some should have --out and some --as.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        found = builds()

        # Assert
        assert with_option(found, "--out")
        assert with_option(found, "--as")

    def test_compares_the_trial_sheet_with_the_old_one(self) -> None:
        """When the skill's checks are read, some use of check should have --against.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        checks = [use for use in uses(installed_skill("chart-format")) if use.command == "check"]

        # Assert
        assert with_option(checks, "--against")

    def test_replaces_only_the_old_sheet_by_its_own_name(self) -> None:
        """When a build has --overwrite, it should have neither --as nor --out.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange & Act
        replacing = with_option(builds(), "--overwrite")

        # Assert
        assert replacing
        assert [use for use in replacing if {"--as", "--out"} & set(use.options)] == []

    def test_never_builds_in_the_song_folder_without_a_target(self) -> None:
        """When a build asks for a sheet, it should say where the sheet goes.

        Function under test: :func:`tests.skill_text.uses`
        """
        # Arrange
        asking = [use for use in builds() if SHEET_OPTIONS & set(use.options)]

        # Act
        plain = [use for use in asking if not TARGET_OPTIONS & set(use.options)]

        # Assert
        assert asking
        assert plain == []

"""Unit tests for songsheets.render.programs."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.render.errors import ProgramMissingError, RenderTimeoutError
from songsheets.render.programs import Program, find_program

ENV_VAR = "SONGSHEETS_TEST_LOREM"


def _program(tmp_path: Path, env_var: str | None = ENV_VAR) -> Program:
    """Return a stand-in program installed, if anywhere, under ``tmp_path / "gs"``."""
    return Program(
        name="Lorem",
        env_var=env_var,
        path_names=("lorem.exe",),
        install_folders=((tmp_path / "gs", "gs*/bin/lorem.exe"),),
        hint="Install Lorem.",
    )


def _touch(path: Path) -> Path:
    """Create an empty file at ``path``, with its folders, and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


class TestFindProgram:
    """Tests of find_program."""

    def test_the_environment_variable_wins(self, tmp_path: Path) -> None:
        """When the environment variable names a file, find_program should return it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        given = _touch(tmp_path / "elsewhere" / "lorem.exe")
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path), environ={ENV_VAR: str(given)}, search_path=str(on_path.parent)
        )

        # Assert
        assert found == given

    def test_an_environment_variable_naming_no_file_is_an_error(self, tmp_path: Path) -> None:
        """When the environment variable names no file, find_program should raise.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: the program is on the search path too, but a wrong setting is not ignored.
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        missing = tmp_path / "missing.exe"

        # Act
        with pytest.raises(ProgramMissingError) as caught:
            find_program(
                _program(tmp_path), environ={ENV_VAR: str(missing)}, search_path=str(on_path.parent)
            )

        # Assert
        assert caught.value.program == "Lorem"
        assert ENV_VAR in str(caught.value)
        assert str(missing) in str(caught.value)

    @pytest.mark.parametrize("value", ["", "   "])
    def test_an_empty_environment_variable_is_ignored(self, tmp_path: Path, value: str) -> None:
        """When the environment variable is empty, find_program should search the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path), environ={ENV_VAR: value}, search_path=str(on_path.parent)
        )

        # Assert
        assert found.samefile(on_path)

    def test_the_path_comes_before_the_install_folders(self, tmp_path: Path) -> None:
        """When the program is on the path and installed, find_program should take the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        _touch(tmp_path / "gs" / "gs10.07.1" / "bin" / "lorem.exe")

        # Act
        found = find_program(_program(tmp_path), environ={}, search_path=str(on_path.parent))

        # Assert
        assert found.samefile(on_path)

    def test_the_highest_installed_version_wins(self, tmp_path: Path) -> None:
        """When two versions are installed, find_program should take the higher number.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: as text, "gs9.56.1" sorts after "gs10.07.1"; as numbers it is older.
        _touch(tmp_path / "gs" / "gs9.56.1" / "bin" / "lorem.exe")
        newest = _touch(tmp_path / "gs" / "gs10.07.1" / "bin" / "lorem.exe")

        # Act
        found = find_program(_program(tmp_path), environ={}, search_path=str(tmp_path / "none"))

        # Assert
        assert found == newest

    def test_a_program_with_no_environment_variable_is_still_found(self, tmp_path: Path) -> None:
        """When a program has no environment variable, find_program should search the path.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")

        # Act
        found = find_program(
            _program(tmp_path, env_var=None), environ={}, search_path=str(on_path.parent)
        )

        # Assert
        assert found.samefile(on_path)

    def test_a_missing_program_names_every_place_looked(self, tmp_path: Path) -> None:
        """When the program is nowhere, find_program should list each place and the fix.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        program = _program(tmp_path)

        # Act
        with pytest.raises(ProgramMissingError) as caught:
            find_program(program, environ={}, search_path=str(tmp_path / "none"))

        # Assert
        message = str(caught.value)
        assert message.startswith("Lorem was not found.")
        assert "PATH, for lorem.exe" in message
        assert str(tmp_path / "gs" / "gs*/bin/lorem.exe") in message
        assert message.endswith("Install Lorem.")
        assert caught.value.looked_in == (
            "PATH, for lorem.exe",
            str(tmp_path / "gs" / "gs*/bin/lorem.exe"),
        )


class TestProgramMissingError:
    """Tests of ProgramMissingError's message."""

    def test_no_places_reads_nowhere(self) -> None:
        """When nothing was searched, ProgramMissingError should say it looked nowhere.

        Function under test: :class:`songsheets.render.errors.ProgramMissingError`
        """
        assert str(ProgramMissingError("Lorem", [], "Ipsum.")) == (
            "Lorem was not found. Looked in: nowhere. Ipsum."
        )


class TestRenderTimeoutError:
    """Tests of RenderTimeoutError's message."""

    def test_no_processes_left_says_everything_was_stopped(self) -> None:
        """When nothing was left running, RenderTimeoutError should say all was stopped.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 2.5)

        # Assert
        assert error.left_running == ()
        assert str(error) == (
            "Lorem did not finish within 2.5 seconds and was stopped, "
            "with every process it started."
        )

    def test_processes_left_running_are_named(self) -> None:
        """When processes were left running, RenderTimeoutError should name their ids.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 120, left_running=[30, 40])

        # Assert
        assert error.left_running == (30, 40)
        assert str(error).startswith("Lorem did not finish within 120 seconds and was stopped;")
        assert "were not stopped: 30, 40. Check them in Task Manager." in str(error)

"""Unit tests for songsheets.render.programs."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets.render.errors import (
    ProgramMissingError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from songsheets.render.programs import ONLYOFFICE, POWERSHELL, Program, find_program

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

    def test_a_program_in_the_current_folder_is_not_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the program is only in the current folder, find_program should not return it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: Windows puts the current folder ahead of PATH for a bare name.
        planted = _touch(tmp_path / "work" / "lorem.exe")
        monkeypatch.chdir(planted.parent)
        monkeypatch.setenv("PATH", "")

        # Act
        with pytest.raises(ProgramMissingError):
            find_program(_program(tmp_path), environ={})

    @pytest.mark.parametrize("entry", [".", "work", "", "C:work"])
    def test_a_path_entry_that_is_not_an_absolute_folder_is_ignored(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entry: str
    ) -> None:
        """When PATH holds a relative entry, find_program should not look in it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        _touch(tmp_path / "work" / "lorem.exe")
        monkeypatch.chdir(tmp_path)

        # Act
        with pytest.raises(ProgramMissingError):
            find_program(_program(tmp_path), environ={}, search_path=entry)

    def test_every_entry_of_the_search_path_is_tried_in_order(self, tmp_path: Path) -> None:
        """When PATH holds several folders, find_program should take the first that has it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        first = _touch(tmp_path / "first" / "lorem.exe")
        _touch(tmp_path / "second" / "lorem.exe")
        search_path = os.pathsep.join(
            [str(tmp_path / "empty"), f'"{first.parent}"', str(tmp_path / "second")]
        )

        # Act
        found = find_program(_program(tmp_path), environ={}, search_path=search_path)

        # Assert
        assert found.samefile(first)

    def test_an_install_first_program_is_taken_from_its_install_folder(
        self, tmp_path: Path
    ) -> None:
        """When install_first is set and both exist, find_program should take the install.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        installed = _touch(tmp_path / "gs" / "gs1" / "bin" / "lorem.exe")
        program = replace(_program(tmp_path), install_first=True)

        # Act
        found = find_program(program, environ={}, search_path=str(on_path.parent))

        # Assert
        assert found == installed

    def test_an_install_first_program_still_falls_back_to_the_path(self, tmp_path: Path) -> None:
        """When install_first is set and nothing is installed, find_program should use PATH.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        on_path = _touch(tmp_path / "on-path" / "lorem.exe")
        program = replace(_program(tmp_path), install_first=True)

        # Act
        found = find_program(program, environ={}, search_path=str(on_path.parent))

        # Assert
        assert found.samefile(on_path)

    def test_windows_powershell_is_taken_from_the_system_folder_first(self) -> None:
        """When PowerShell is installed, POWERSHELL should look in the system folder first.

        Function under test: :data:`songsheets.render.programs.POWERSHELL`
        """
        assert POWERSHELL.install_first
        assert POWERSHELL.install_folders[0][0].parts[-3:] == (
            "System32",
            "WindowsPowerShell",
            "v1.0",
        )

    @pytest.mark.parametrize("quote", ['"', "'"])
    def test_a_quoted_environment_variable_is_unquoted(self, tmp_path: Path, quote: str) -> None:
        """When the environment variable holds a quoted path, find_program should unquote it.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        given = _touch(tmp_path / "elsewhere" / "lorem.exe")

        # Act
        found = find_program(_program(tmp_path), environ={ENV_VAR: f"{quote}{given}{quote}"})

        # Assert
        assert found == given

    @pytest.mark.parametrize(
        "value",
        ["lorem.exe", r"bin\lorem.exe", '"lorem.exe"', r"\lorem.exe", "C:lorem.exe"],
        ids=["bare name", "relative folder", "quoted", "rooted without a drive", "drive-relative"],
    )
    def test_an_environment_variable_that_is_not_an_absolute_path_is_an_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
    ) -> None:
        """When the environment variable is not an absolute path, find_program should raise.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange: the relative names would find these files from the current folder.
        _touch(tmp_path / "lorem.exe")
        _touch(tmp_path / "bin" / "lorem.exe")
        monkeypatch.chdir(tmp_path)

        # Act
        with pytest.raises(ProgramMissingError) as caught:
            find_program(_program(tmp_path), environ={ENV_VAR: value})

        # Assert
        assert caught.value.looked_in == (
            f"{ENV_VAR}={value.strip(chr(34))}, which is not an absolute path",
        )

    def test_only_one_pair_of_quotes_is_removed(self, tmp_path: Path) -> None:
        """When the environment variable holds a doubly quoted path, find_program should raise.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        given = _touch(tmp_path / "elsewhere" / "lorem.exe")

        # Act & Assert
        with pytest.raises(ProgramMissingError, match=ENV_VAR):
            find_program(_program(tmp_path), environ={ENV_VAR: f'""{given}""'})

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

    def test_the_environment_variable_names_the_onlyoffice_converter(self, tmp_path: Path) -> None:
        """When SONGSHEETS_X2T names a file, find_program should return it for OnlyOffice.

        Function under test: :func:`songsheets.render.programs.find_program`
        """
        # Arrange
        converter = tmp_path / "x2t.exe"
        converter.write_bytes(b"")

        # Act
        found = find_program(ONLYOFFICE, environ={"SONGSHEETS_X2T": str(converter)})

        # Assert
        assert found == converter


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

    def test_a_process_left_running_with_a_reason_gives_the_reason(self) -> None:
        """When a left process has a reason, RenderTimeoutError should give it, not "told apart".

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 120, left_running=[30], left_reason="lorem ipsum")

        # Assert
        assert str(error) == (
            "Lorem did not finish within 120 seconds and was stopped; it may have left a "
            "process running (30): lorem ipsum. Check it in Task Manager."
        )

    def test_a_kept_process_asks_the_user_to_save_and_close_it(self) -> None:
        """When a process was kept for a user's document, RenderTimeoutError should say so.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError(
            "Lorem", 120, left_running=[30], left_reason="lorem ipsum", kept=True
        )

        # Assert: ending it in Task Manager would lose the user's document.
        message = str(error)
        assert error.kept is True
        assert "Task Manager" not in message
        assert "(30): lorem ipsum" in message
        assert "Save it there, then close Word." in message

    def test_a_process_left_running_with_no_id_is_still_reported(self) -> None:
        """When a process may be left but its id is unknown, RenderTimeoutError should say so.

        Function under test: :class:`songsheets.render.errors.RenderTimeoutError`
        """
        # Arrange & Act
        error = RenderTimeoutError("Lorem", 120, left_reason="the search for it failed")

        # Assert
        assert error.left_running == ()
        assert error.left_reason == "the search for it failed"
        assert str(error) == (
            "Lorem did not finish within 120 seconds and was stopped; it may have left a "
            "process running whose id is not known (the search for it failed). "
            "Check for it in Task Manager."
        )


class TestWordLeftRunningWarning:
    """Tests of WordLeftRunningWarning's message."""

    def test_a_word_that_may_hang_points_to_task_manager(self) -> None:
        """When Word may be hung, WordLeftRunningWarning should say to check Task Manager.

        Function under test: :class:`songsheets.render.errors.WordLeftRunningWarning`
        """
        # Arrange & Act
        warning = WordLeftRunningWarning([30], "lorem")

        # Assert
        assert warning.kept is False
        assert str(warning) == (
            "Microsoft Word may still be running (process 30): lorem. Check it in Task Manager."
        )

    def test_a_kept_word_asks_the_user_to_save_and_close_it(self) -> None:
        """When Word was kept for a user's document, the warning should say to save and close it.

        Function under test: :class:`songsheets.render.errors.WordLeftRunningWarning`
        """
        # Arrange & Act
        warning = WordLeftRunningWarning([30], "lorem", kept=True)

        # Assert: ending it in Task Manager would lose the user's document.
        message = str(warning)
        assert warning.kept is True
        assert "Task Manager" not in message
        assert "process 30" in message
        assert "a document of yours is open" in message
        assert "Save it there, then close Word." in message

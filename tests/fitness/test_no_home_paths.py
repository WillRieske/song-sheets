"""Fitness functions: no tracked file holds a home folder path that names a user.

The pre-commit hook `no-private-terms` checks the same and the user's private terms too, but
it runs only where it is installed, and a push with `--no-verify` skips it. CI has no
`.private-terms`, so this backstop checks the part that needs no list, over every tracked file.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from check_no_private_terms import TERMS_FILE_NAME, find_problems
from check_no_song_words import MEDIA_KINDS, READ_ERRORS, read_lines

REPO = Path(__file__).resolve().parents[2]


def _git(*args: str) -> str:
    """Run git in the repository root and return its output."""
    done = subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=True
    )
    return done.stdout


def _tracked_files() -> list[Path]:
    """Return every tracked file that exists in the working tree."""
    names = _git("ls-files", "-z").split("\0")
    return [REPO / name for name in names if name and (REPO / name).is_file()]


class TestTrackedFiles:
    """Tests over the repository's own tracked files."""

    def test_there_are_tracked_files_to_check(self) -> None:
        """When the tracked files are listed, there should be some, so the scan is not empty.

        Function under test: `git ls-files`, as the scan below reads it
        """
        # Arrange
        expected_file = REPO / "pyproject.toml"

        # Act
        files = _tracked_files()

        # Assert
        assert expected_file in files

    def test_no_tracked_file_holds_a_home_folder_path(self) -> None:
        """When every tracked file is read, none should hold a home folder path naming a user.

        Function under test: :func:`check_no_private_terms.find_problems`
        """
        # Arrange
        files = [path for path in _tracked_files() if path.suffix.lower() not in MEDIA_KINDS]

        # Act
        found = []
        for path in files:
            try:
                lines = read_lines(path)
            except READ_ERRORS:
                found.append(f"{path.relative_to(REPO)}: could not be read")
                continue
            found.extend(
                f"{path.relative_to(REPO)}:{number}: {reason}"
                for number, reason in find_problems(lines, ())
            )

        # Assert
        assert found == []

    def test_the_terms_file_is_ignored_by_git(self) -> None:
        """When git is asked about the terms file, it should say the file is ignored.

        Function under test: `.gitignore`
        """
        # Arrange
        name = TERMS_FILE_NAME

        # Act
        ignored = _git("check-ignore", "--no-index", name).strip()

        # Assert
        assert ignored == name

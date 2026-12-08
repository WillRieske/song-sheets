"""Unit tests for :mod:`songsheets.files`, the file-safety layer (spec section 7.2).

Every test works in pytest's ``tmp_path``; file names and contents are Lorem Ipsum.
"""

from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.files import (
    BACKUPS_FOLDER,
    LOCK_PREFIX,
    LOCK_SUFFIX,
    TEMP_PREFIX,
    TEMP_SUFFIX,
)


class TestNames:
    """Tests of the folder and file names :mod:`songsheets.files` uses."""

    def test_backups_folder_is_never_read(self) -> None:
        """When profile's never-read folders are listed, they should hold the backups folder.

        Function under test: :data:`songsheets.files.BACKUPS_FOLDER`
        """
        assert BACKUPS_FOLDER in profile.NEVER_READ_FOLDERS

    @pytest.mark.parametrize("sheet_suffix", [".docx", ".cho", ".lnk", ".txt"])
    def test_temporary_files_never_look_like_sheets(self, sheet_suffix: str) -> None:
        """When a temporary file is named, its ending should be none a command reads.

        Function under test: :data:`songsheets.files.TEMP_SUFFIX`
        """
        assert sheet_suffix != TEMP_SUFFIX

    def test_lock_names_are_libreoffice_lock_names(self) -> None:
        """When a lock file name is built, it should be LibreOffice's ``.~lock.<name>#``.

        Function under test: :data:`songsheets.files.LOCK_PREFIX`
        """
        assert f"{LOCK_PREFIX}Lorem Ipsum - G.docx{LOCK_SUFFIX}" == ".~lock.Lorem Ipsum - G.docx#"

    def test_temporary_names_are_not_lock_names(self) -> None:
        """When the temporary prefix is compared with the lock prefix, they should differ.

        Function under test: :data:`songsheets.files.TEMP_PREFIX`
        """
        assert not TEMP_PREFIX.startswith(LOCK_PREFIX)

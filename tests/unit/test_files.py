"""Unit tests for :mod:`songsheets.files`, the file-safety layer (spec section 7.2).

Every test works in pytest's ``tmp_path``; file names and contents are Lorem Ipsum.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.files import (
    BACKUPS_FOLDER,
    LOCK_PREFIX,
    LOCK_SUFFIX,
    TEMP_PREFIX,
    TEMP_SUFFIX,
    FileLockedError,
    LockFile,
    ensure_unlocked,
    find_lock,
    lock_message,
    lock_path,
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


_LOCK_TIME = datetime(2026, 12, 5, 14, 32)
"""A lock file's modified time in the lock tests (local time)."""


def _make_lock(folder: Path, name: str) -> Path:
    """Write a LibreOffice-style lock file for ``name`` in ``folder``, dated ``_LOCK_TIME``."""
    lock = folder / f".~lock.{name}#"
    lock.write_text(",lorem,ipsum,05.12.2026 14:32,file:///lorem;", encoding="utf-8")
    stamp = _LOCK_TIME.timestamp()
    os.utime(lock, (stamp, stamp))
    return lock


def _make_word_lock(folder: Path, lock_name: str) -> Path:
    """Write a Word-style owner file called ``lock_name`` in ``folder``, dated ``_LOCK_TIME``.

    Its contents stand in for the user name Word writes there.
    """
    lock = folder / lock_name
    lock.write_bytes(b"sit amet")
    stamp = _LOCK_TIME.timestamp()
    os.utime(lock, (stamp, stamp))
    return lock


class TestLockPath:
    """Tests of :func:`songsheets.files.lock_path`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - G.docx", ".~lock.Lorem Ipsum - G.docx#"),
            ("Lorem Ipsum - #.docx", ".~lock.Lorem Ipsum - #.docx#"),
            ("Lorem Ipsum.cho", ".~lock.Lorem Ipsum.cho#"),
        ],
    )
    def test_names_the_lock_beside_the_file(self, tmp_path: Path, name: str, expected: str) -> None:
        """When a file's lock is named, lock_path should give ``.~lock.<name>#`` beside it.

        Function under test: :func:`songsheets.files.lock_path`
        """
        assert lock_path(tmp_path / name) == tmp_path / expected


class TestFindLock:
    """Tests of :func:`songsheets.files.find_lock`."""

    def test_no_lock(self, tmp_path: Path) -> None:
        """When no lock file sits beside a file, find_lock should return None.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")

        # Act
        found = find_lock(target)

        # Assert
        assert found is None

    def test_a_lock_for_the_file(self, tmp_path: Path) -> None:
        """When the file's own lock sits beside it, find_lock should return it with its date.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - #.docx"
        lock = _make_lock(tmp_path, "Lorem Ipsum - #.docx")

        # Act
        found = find_lock(target)

        # Assert
        assert found == LockFile(path=lock, target=target, modified=_LOCK_TIME)

    def test_a_lock_for_another_file(self, tmp_path: Path) -> None:
        """When only another chart's lock is in the folder, find_lock should return None.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        _make_lock(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - #.docx")

        # Assert
        assert found is None

    def test_a_lock_in_other_letter_case(self, tmp_path: Path) -> None:
        """When the lock's name differs only in letter case, find_lock should still find it.

        Windows file names ignore letter case, so LibreOffice's lock is that file's lock.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        _make_lock(tmp_path, "lorem ipsum - g.docx")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None

    def test_the_lock_is_left_alone(self, tmp_path: Path) -> None:
        """When a lock is found, find_lock should leave the lock file as it was.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        lock = _make_lock(tmp_path, "Lorem Ipsum - G.docx")
        before = lock.read_bytes()

        # Act
        find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert lock.read_bytes() == before

    @pytest.mark.parametrize(
        ("name", "lock_name"),
        [
            pytest.param("Lorem.docx", "~$Lorem.docx", id="6 characters or fewer"),
            pytest.param("Lorem I.docx", "~$orem I.docx", id="7 characters"),
            pytest.param("Lorem Ipsum - G.docx", "~$rem Ipsum - G.docx", id="8 or more"),
        ],
    )
    def test_a_word_lock_for_the_file(self, tmp_path: Path, name: str, lock_name: str) -> None:
        """When Word's owner file for the file is in the folder, find_lock should return it.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / name
        target.write_bytes(b"lorem ipsum")
        lock = _make_word_lock(tmp_path, lock_name)

        # Act
        found = find_lock(target)

        # Assert
        assert found == LockFile(path=lock, target=target, modified=_LOCK_TIME)

    @pytest.mark.parametrize(
        "lock_name",
        [
            pytest.param("~$rem Ipsum - #.docx", id="another chart's lock"),
            pytest.param("~$sum - G.docx", id="the lock of a shorter name"),
        ],
    )
    def test_an_unrelated_word_lock(self, tmp_path: Path, lock_name: str) -> None:
        """When a ``~$`` file is not the file's Word lock, find_lock should return None.

        ``~$sum - G.docx`` is Word's lock for ``Ipsum - G.docx``: the end of the target's name,
        but more than two characters shorter.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        _make_word_lock(tmp_path, lock_name)

        # Act
        found = find_lock(target)

        # Assert
        assert found is None

    def test_a_word_lock_in_other_letter_case(self, tmp_path: Path) -> None:
        """When Word's lock differs only in letter case, find_lock should still find it.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        lock = _make_word_lock(tmp_path, "~$REM IPSUM - G.DOCX")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None
        assert found.path == lock


class TestLockMessage:
    """Tests of :func:`songsheets.files.lock_message`."""

    def test_names_the_file_the_date_and_the_fix(self, tmp_path: Path) -> None:
        """When a lock is described, lock_message should name the file, date and the fix.

        Function under test: :func:`songsheets.files.lock_message`
        """
        # Arrange
        lock = LockFile(
            path=tmp_path / ".~lock.Lorem Ipsum - G.docx#",
            target=tmp_path / "Lorem Ipsum - G.docx",
            modified=_LOCK_TIME,
        )

        # Act
        message = lock_message(lock)

        # Assert
        assert message == (
            "Lorem Ipsum - G.docx is open in another program: its lock file "
            ".~lock.Lorem Ipsum - G.docx# is dated 2026-12-05 14:32. If no program has it "
            "open, a crash left the lock behind; delete .~lock.Lorem Ipsum - G.docx# to "
            "clear it."
        )

    def test_a_word_lock_says_it_is_hidden(self, tmp_path: Path) -> None:
        """When Word's lock is described, it should say the lock is hidden, not its contents.

        Function under test: :func:`songsheets.files.lock_message`
        """
        # Arrange
        _make_word_lock(tmp_path, "~$rem Ipsum - G.docx")
        lock = find_lock(tmp_path / "Lorem Ipsum - G.docx")
        assert lock is not None

        # Act
        message = lock_message(lock)

        # Assert
        assert message == (
            "Lorem Ipsum - G.docx is open in another program: its lock file "
            "~$rem Ipsum - G.docx is dated 2026-12-05 14:32. If no program has it open, a "
            "crash left the lock behind; delete ~$rem Ipsum - G.docx to clear it. It is a "
            "hidden file: turn on Hidden items in File Explorer's View menu to see it."
        )
        assert "sit amet" not in message


class TestEnsureUnlocked:
    """Tests of :func:`songsheets.files.ensure_unlocked`."""

    def test_nothing_locked(self, tmp_path: Path) -> None:
        """When no target has a lock, ensure_unlocked should return without an error.

        Function under test: :func:`songsheets.files.ensure_unlocked`
        """
        # Arrange
        targets = [tmp_path / "Lorem Ipsum - G.docx", tmp_path / "Lorem Ipsum - #.docx"]

        # Act & Assert
        ensure_unlocked(targets)

    def test_every_lock_is_named(self, tmp_path: Path) -> None:
        """When two of three targets are locked, ensure_unlocked should name both locks.

        Function under test: :func:`songsheets.files.ensure_unlocked`
        """
        # Arrange
        first = _make_lock(tmp_path, "Lorem chords.docx")
        second = _make_lock(tmp_path, "Lorem lyrics.docx")
        targets = [
            tmp_path / "Lorem chords.docx",
            tmp_path / "Lorem chords (large print).docx",
            tmp_path / "Lorem lyrics.docx",
        ]

        # Act
        with pytest.raises(FileLockedError) as caught:
            ensure_unlocked(targets)

        # Assert
        assert [lock.path for lock in caught.value.locks] == [first, second]
        assert first.name in str(caught.value)
        assert second.name in str(caught.value)
        assert first.exists()
        assert second.exists()

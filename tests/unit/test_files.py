"""Unit tests for :mod:`songsheets.files`, the file-safety layer (spec section 7.2).

Every test works in pytest's ``tmp_path``; file names and contents are Lorem Ipsum.
"""

from __future__ import annotations

import ctypes
import itertools
import json
import logging
import os
import stat
from collections.abc import Callable
from datetime import datetime
from io import BufferedWriter
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets import files, profile
from songsheets.files import (
    BACKUPS_FOLDER,
    LOCK_PREFIX,
    LOCK_SUFFIX,
    TEMP_PREFIX,
    TEMP_SUFFIX,
    AsNameError,
    BackupError,
    FileLockedError,
    FileSafetyError,
    LockFile,
    ProposedName,
    TargetExistsError,
    WriteError,
    backup_names,
    check_as_name,
    ensure_unlocked,
    find_lock,
    lock_message,
    lock_path,
    make_backup,
    proposed_name,
    refusal,
    replace_with_backup,
    write_new,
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

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        # Windows file names ignore letter case, so LibreOffice's lock is that file's lock.
        _make_lock(tmp_path, "lorem ipsum - g.docx")

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None

    @pytest.mark.parametrize(
        "lock_name",
        [
            pytest.param(".~lock.Lorem Ipsum - G.docx#", id="LibreOffice"),
            pytest.param("~$rem Ipsum - G.docx", id="Word"),
        ],
    )
    def test_the_lock_is_left_alone(self, tmp_path: Path, lock_name: str) -> None:
        """When a lock is found, find_lock should leave the lock file as it was.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        lock = _make_word_lock(tmp_path, lock_name)
        before = lock.read_bytes()

        # Act
        found = find_lock(tmp_path / "Lorem Ipsum - G.docx")

        # Assert
        assert found is not None
        assert lock.read_bytes() == before
        assert lock.exists()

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

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        # ``~$sum - G.docx`` is Word's lock for ``Ipsum - G.docx``: the end of the target's
        # name, but more than two characters shorter.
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

    @pytest.mark.parametrize(
        ("dropped", "is_lock"),
        [
            pytest.param(0, True, id="no character dropped"),
            pytest.param(1, True, id="one dropped"),
            pytest.param(2, True, id="two dropped"),
            pytest.param(3, False, id="three dropped"),
        ],
    )
    def test_a_word_lock_may_drop_up_to_two_characters(
        self, tmp_path: Path, dropped: int, is_lock: bool
    ) -> None:
        """When a ``~$`` file drops some leading characters, find_lock should allow only two.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        name = "Lorem Ipsum - G.docx"
        _make_word_lock(tmp_path, f"~${name[dropped:]}")

        # Act
        found = find_lock(tmp_path / name)

        # Assert
        assert (found is not None) is is_lock

    @pytest.mark.parametrize(
        ("name", "other_name"),
        [
            pytest.param("~$Lorem.docx", "~$Lorem.docx", id="same case"),
            pytest.param("~$Lorem.docx", "~$LOREM.DOCX", id="other case"),
        ],
    )
    def test_a_file_is_not_its_own_word_lock(
        self, tmp_path: Path, name: str, other_name: str
    ) -> None:
        """When the only ``~$`` file is the target itself, find_lock should return None.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        (tmp_path / other_name).write_bytes(b"lorem ipsum")

        # Act
        found = find_lock(tmp_path / name)

        # Assert
        assert found is None

    def test_a_bare_word_prefix_is_not_a_lock(self, tmp_path: Path) -> None:
        """When a file is named just ``~$``, find_lock should not take it for a lock.

        Function under test: :func:`songsheets.files.find_lock`
        """
        # Arrange
        _make_word_lock(tmp_path, "~$")

        # Act
        found = find_lock(tmp_path / "ab")

        # Assert
        assert found is None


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

    def test_a_word_lock_is_named(self, tmp_path: Path) -> None:
        """When a target has Word's lock, ensure_unlocked should refuse and name that lock.

        Function under test: :func:`songsheets.files.ensure_unlocked`
        """
        # Arrange
        lock = _make_word_lock(tmp_path, "~$rem Ipsum - G.docx")

        # Act
        with pytest.raises(FileLockedError) as caught:
            ensure_unlocked([tmp_path / "Lorem Ipsum - G.docx"])

        # Assert
        assert [found.path for found in caught.value.locks] == [lock]
        assert lock.name in str(caught.value)
        assert lock.exists()


def _names(folder: Path) -> list[str]:
    """Return the names of everything in ``folder``, sorted, temporary files included."""
    return sorted(path.name for path in folder.iterdir())


def _fail_on_call(
    number: int, error: BaseException | None = None
) -> Callable[[BufferedWriter], None]:
    """Return a ``_flush_to_disk`` that raises on its ``number``-th call and works otherwise.

    The bytes are already written when it raises, so the write fails halfway. It raises
    ``error``, or an ``OSError`` for a full disk when none is given.
    """
    real = files._flush_to_disk
    calls = 0

    def flush(handle: BufferedWriter) -> None:
        nonlocal calls
        calls += 1
        if calls == number:
            raise error or OSError("lorem ipsum: the disk is full")
        real(handle)

    return flush


def _refuse(self: Path, target: Path) -> Path:
    """Stand in for ``Path.rename`` or ``Path.replace`` when the file is open elsewhere."""
    raise PermissionError("lorem ipsum: the file is in use")


def _interrupt(self: Path, target: Path) -> Path:
    """Stand in for ``Path.rename`` or ``Path.replace`` when the user presses Ctrl+C."""
    raise KeyboardInterrupt


def _interrupt_pause(seconds: float) -> None:
    """Stand in for ``_pause`` when the user presses Ctrl+C during a wait."""
    raise KeyboardInterrupt


@pytest.fixture(autouse=True)
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record each wait between rename tries instead of sleeping, so no test waits."""
    waited: list[float] = []
    monkeypatch.setattr(files, "_pause", waited.append)
    return waited


def _set_attributes(path: Path, attributes: int) -> None:
    """Set ``path``'s Windows attributes to exactly ``attributes`` (a test file only)."""
    assert ctypes.windll.kernel32.SetFileAttributesW(str(path), attributes)


_KEPT = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


def _kept_attributes(path: Path) -> int:
    """Return only the Hidden and System bits of ``path``'s attributes."""
    return path.stat().st_file_attributes & _KEPT


class TestWriteNew:
    """Tests of :func:`songsheets.files.write_new`."""

    def test_writes_the_file(self, tmp_path: Path) -> None:
        """When the name is free, write_new should write the bytes and leave nothing else.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum.cho"

        # Act
        write_new(target, b"{title: Lorem Ipsum}\n")

        # Assert
        assert target.read_bytes() == b"{title: Lorem Ipsum}\n"
        assert _names(tmp_path) == ["Lorem Ipsum.cho"]

    def test_the_temporary_file_is_in_the_same_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file is written, write_new should rename a temporary file from its folder.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        renamed: list[Path] = []
        real_rename = Path.rename

        def record(self: Path, target: Path) -> Path:
            renamed.append(self)
            return real_rename(self, target)

        monkeypatch.setattr(Path, "rename", record)

        # Act
        write_new(tmp_path / "Lorem Ipsum - G.docx", b"lorem ipsum")

        # Assert
        assert len(renamed) == 1
        assert renamed[0].parent == tmp_path
        assert renamed[0].name.startswith(TEMP_PREFIX)
        assert renamed[0].name.endswith(TEMP_SUFFIX)

    def test_an_existing_file_is_refused(self, tmp_path: Path) -> None:
        """When the name is taken, write_new should refuse and leave the file as it was.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(TargetExistsError, match=r"Lorem Ipsum - G\.docx already exists"):
            write_new(target, b"dolor sit amet")

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_locked_name_is_refused(self, tmp_path: Path) -> None:
        """When a lock file sits beside the name, write_new should refuse and write nothing.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        lock = _make_lock(tmp_path, "Lorem chords.docx")

        # Act
        with pytest.raises(FileLockedError):
            write_new(tmp_path / "Lorem chords.docx", b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == [lock.name]

    def test_a_write_that_fails_halfway_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the write fails halfway, write_new should leave no file and no temporary file.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum - G\.docx"):
            write_new(target, b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []

    def test_a_later_run_writes_normally(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a write failed halfway, write_new should write the file on the next run.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))
        with pytest.raises(WriteError):
            write_new(target, b"lorem ipsum")

        # Act
        write_new(target, b"lorem ipsum")

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_rename_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename fails, write_new should leave no file and no temporary file.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        monkeypatch.setattr(Path, "rename", _refuse)

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum - G\.docx"):
            write_new(tmp_path / "Lorem Ipsum - G.docx", b"lorem ipsum")

        # Assert
        assert len(pauses) == files.RENAME_TRIES - 1
        assert _names(tmp_path) == []

    def test_an_interrupted_rename_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C stops the final rename, write_new should leave no temporary file.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        monkeypatch.setattr(Path, "rename", _interrupt)

        # Act
        with pytest.raises(KeyboardInterrupt):
            write_new(tmp_path / "Lorem Ipsum - G.docx", b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []

    def test_a_rename_refused_once_succeeds_on_the_next_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the rename is refused once as in use, write_new should try again and write.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        real_rename = Path.rename
        tries: list[Path] = []

        def busy_once(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == 1:
                return _refuse(self, destination)
            return real_rename(self, destination)

        monkeypatch.setattr(Path, "rename", busy_once)

        # Act
        write_new(target, b"lorem ipsum")

        # Assert
        assert tries == [target, target]
        assert pauses == [files.RENAME_WAIT]
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_name_taken_just_before_the_rename_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When another program makes the file just before the rename, write_new should refuse.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"

        def taken(self: Path, destination: Path) -> Path:
            destination.write_bytes(b"sit amet")
            raise FileExistsError(destination)

        monkeypatch.setattr(Path, "rename", taken)

        # Act
        with pytest.raises(TargetExistsError, match=r"Lorem Ipsum - G\.docx already exists"):
            write_new(target, b"lorem ipsum")

        # Assert
        assert pauses == []
        assert target.read_bytes() == b"sit amet"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_missing_folder_is_a_write_error(self, tmp_path: Path) -> None:
        """When the folder does not exist, write_new should raise WriteError, not make it.

        Function under test: :func:`songsheets.files.write_new`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum" / "Lorem Ipsum.cho"

        # Act
        with pytest.raises(WriteError, match=r"could not write Lorem Ipsum\.cho"):
            write_new(target, b"lorem ipsum")

        # Assert
        assert _names(tmp_path) == []


_NOW = datetime(2026, 12, 5, 14, 32, 10)
"""The time of the first backup in the backup tests."""


class TestBackupNames:
    """Tests of :func:`songsheets.files.backup_names`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            (
                "Lorem Ipsum - G.docx",
                [
                    "Lorem Ipsum - G 2026-12-05.docx",
                    "Lorem Ipsum - G 2026-12-05 1432.docx",
                    "Lorem Ipsum - G 2026-12-05 1432 (2).docx",
                    "Lorem Ipsum - G 2026-12-05 1432 (3).docx",
                ],
            ),
            (
                "Lorem Ipsum.cho",
                [
                    "Lorem Ipsum 2026-12-05.cho",
                    "Lorem Ipsum 2026-12-05 1432.cho",
                    "Lorem Ipsum 2026-12-05 1432 (2).cho",
                    "Lorem Ipsum 2026-12-05 1432 (3).cho",
                ],
            ),
            (
                "Lorem Ipsum - D,E (blues).docx",
                [
                    "Lorem Ipsum - D,E (blues) 2026-12-05.docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432.docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432 (2).docx",
                    "Lorem Ipsum - D,E (blues) 2026-12-05 1432 (3).docx",
                ],
            ),
        ],
    )
    def test_date_then_time_then_count(self, name: str, expected: list[str]) -> None:
        """When names are tried in turn, backup_names should give date, time, then a count.

        Function under test: :func:`songsheets.files.backup_names`
        """
        assert list(itertools.islice(backup_names(name, _NOW), 4)) == expected

    @given(st.datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2099, 12, 31)))
    def test_names_are_distinct_and_have_no_colon(self, now: datetime) -> None:
        """When any time is used, backup_names should give distinct names with no colon.

        Function under test: :func:`songsheets.files.backup_names`
        """
        # Act
        names = list(itertools.islice(backup_names("Lorem Ipsum - G.docx", now), 6))

        # Assert
        assert len(set(names)) == 6
        assert not any(":" in name for name in names)


class TestMakeBackup:
    """Tests of :func:`songsheets.files.make_backup`."""

    def test_first_backup(self, tmp_path: Path) -> None:
        """When a file is backed up, make_backup should make _backups and copy it by date.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        backup = make_backup(original, now=_NOW)

        # Assert
        assert backup == tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert original.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]
        assert _names(tmp_path / "_backups") == ["Lorem Ipsum - G 2026-12-05.docx"]

    def test_three_backups_in_one_minute(self, tmp_path: Path, pauses: list[float]) -> None:
        """When a file is backed up three times in a minute, none should be replaced.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        contents = [b"lorem", b"ipsum", b"dolor"]

        # Act
        backups = []
        for content in contents:
            original.write_bytes(content)
            backups.append(make_backup(original, now=_NOW))

        # Assert
        assert [backup.name for backup in backups] == [
            "Lorem Ipsum - G 2026-12-05.docx",
            "Lorem Ipsum - G 2026-12-05 1432.docx",
            "Lorem Ipsum - G 2026-12-05 1432 (2).docx",
        ]
        assert pauses == []
        assert [backup.read_bytes() for backup in backups] == contents
        assert _names(tmp_path / "_backups") == sorted(backup.name for backup in backups)

    def test_an_existing_backups_folder_is_used(self, tmp_path: Path) -> None:
        """When _backups already holds other backups, make_backup should add one beside them.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        folder = tmp_path / "_backups"
        folder.mkdir()
        (folder / "Lorem Ipsum - # 2026-11-01.docx").write_bytes(b"sit amet")
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        make_backup(original, now=_NOW)

        # Assert
        assert _names(folder) == [
            "Lorem Ipsum - # 2026-11-01.docx",
            "Lorem Ipsum - G 2026-12-05.docx",
        ]
        assert (folder / "Lorem Ipsum - # 2026-11-01.docx").read_bytes() == b"sit amet"

    def test_backups_folder_cannot_be_made(self, tmp_path: Path) -> None:
        """When _backups cannot be made, make_backup should stop with BackupError.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        (tmp_path / "_backups").write_bytes(b"not a folder")
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert original.read_bytes() == b"lorem ipsum"
        assert (tmp_path / "_backups").read_bytes() == b"not a folder"

    def test_a_copy_that_fails_halfway_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy fails halfway, make_backup should remove it and the folder it made.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_copy_keeps_an_existing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the copy fails into an existing _backups, make_backup should keep the folder.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        folder = tmp_path / "_backups"
        folder.mkdir()
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(BackupError):
            make_backup(original, now=_NOW)

        # Assert
        assert folder.is_dir()
        assert _names(folder) == []

    def test_a_backup_that_cannot_be_renamed_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the backup's rename fails, make_backup should leave no backup or temp file.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(Path, "rename", _refuse)

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert len(pauses) == files.RENAME_TRIES - 1
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_an_interrupted_copy_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C stops the copy halfway, make_backup should remove it and its folder.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1, KeyboardInterrupt()))

        # Act
        with pytest.raises(KeyboardInterrupt):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_folder_made_by_another_run_is_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When another run makes _backups first, a failed copy should leave that folder.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        real_mkdir = Path.mkdir

        def lose_the_race(self: Path, *args: object, **kwargs: object) -> None:
            real_mkdir(self)
            raise FileExistsError(self)

        monkeypatch.setattr(Path, "mkdir", lose_the_race)
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(1))

        # Act
        with pytest.raises(BackupError):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_an_interrupted_backup_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C stops the backup's rename, make_backup should leave no backup or folder.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        monkeypatch.setattr(Path, "rename", _interrupt)

        # Act
        with pytest.raises(KeyboardInterrupt):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_rename_refused_once_succeeds_on_the_next_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the backup's rename is refused once as in use, make_backup should try again.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        expected = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        real_rename = Path.rename
        tries: list[Path] = []

        def busy_once(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == 1:
                return _refuse(self, destination)
            return real_rename(self, destination)

        monkeypatch.setattr(Path, "rename", busy_once)

        # Act
        backup = make_backup(original, now=_NOW)

        # Assert
        assert backup == expected
        assert tries == [expected, expected]
        assert pauses == [files.RENAME_WAIT]
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path / "_backups") == ["Lorem Ipsum - G 2026-12-05.docx"]

    def test_every_backup_name_taken(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When every name tried is taken, make_backup should raise BackupError, leave nothing.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"
        original.write_bytes(b"lorem ipsum")
        folder = tmp_path / "_backups"
        folder.mkdir()
        taken = list(itertools.islice(backup_names(original.name, _NOW), 3))
        for name in taken:
            (folder / name).write_bytes(b"sit amet")
        monkeypatch.setattr(files, "MAX_NAME_TRIES", 3)

        # Act
        with pytest.raises(BackupError, match="3 backup names are taken"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(folder) == sorted(taken)
        assert all((folder / name).read_bytes() == b"sit amet" for name in taken)
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_missing_original(self, tmp_path: Path) -> None:
        """When the file to back up is not there, make_backup should raise BackupError.

        Function under test: :func:`songsheets.files.make_backup`
        """
        # Arrange
        original = tmp_path / "Lorem Ipsum - G.docx"

        # Act
        with pytest.raises(BackupError, match=r"could not back up Lorem Ipsum - G\.docx"):
            make_backup(original, now=_NOW)

        # Assert
        assert _names(tmp_path) == []


class TestReplaceWithBackup:
    """Tests of :func:`songsheets.files.replace_with_backup`."""

    @staticmethod
    def _chart(folder: Path) -> Path:
        """Write the existing chart the tests replace and return its path."""
        target = folder / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        return target

    def test_a_different_file_is_backed_up_then_replaced(self, tmp_path: Path) -> None:
        """When the new bytes differ, replace_with_backup should back up, then write.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert backup is not None
        assert backup == tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert target.read_bytes() == b"dolor sit amet"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]
        assert _names(backup.parent) == ["Lorem Ipsum - G 2026-12-05.docx"]

    def test_the_same_bytes_write_nothing(self, tmp_path: Path) -> None:
        """When the file already holds the new bytes, it should write and back up nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        backup = replace_with_backup(target, b"lorem ipsum", now=_NOW)

        # Assert
        assert backup is None
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_file_that_changed_since_it_was_checked_is_refused_before_any_backup(
        self, tmp_path: Path
    ) -> None:
        """When the file no longer holds the expected bytes, replace_with_backup should refuse.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        with pytest.raises(WriteError, match="changed after it was checked"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW, expected=b"older lorem")

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_file_that_still_holds_the_expected_bytes_is_replaced(self, tmp_path: Path) -> None:
        """When the file holds the expected bytes, replace_with_backup should back up and write.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW, expected=b"lorem ipsum")

        # Assert
        assert backup is not None
        assert target.read_bytes() == b"dolor sit amet"

    def test_a_locked_file_is_refused_before_any_backup(self, tmp_path: Path) -> None:
        """When a lock sits beside the file, replace_with_backup should refuse, no backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        lock = _make_lock(tmp_path, target.name)

        # Act
        with pytest.raises(FileLockedError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == sorted([lock.name, target.name])

    def test_no_backup_means_no_write(self, tmp_path: Path) -> None:
        """When the backup cannot be made, replace_with_backup should stop and write nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        (tmp_path / "_backups").write_bytes(b"not a folder")

        # Act
        with pytest.raises(BackupError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_twice_in_one_day(self, tmp_path: Path) -> None:
        """When a file is replaced twice in a day, there should be two backups, neither lost.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        later = datetime(2026, 12, 5, 16, 5)

        # Act
        first = replace_with_backup(target, b"dolor sit amet", now=_NOW)
        second = replace_with_backup(target, b"consectetur", now=later)

        # Assert
        assert first is not None
        assert second is not None
        assert first.name == "Lorem Ipsum - G 2026-12-05.docx"
        assert second.name == "Lorem Ipsum - G 2026-12-05 1605.docx"
        assert first.read_bytes() == b"lorem ipsum"
        assert second.read_bytes() == b"dolor sit amet"
        assert target.read_bytes() == b"consectetur"

    def test_a_write_that_fails_halfway(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the new file's write fails halfway, the original and folder should be as before.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        # The first flush is the backup's, the second the new file's.
        target = self._chart(tmp_path)
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(2))

        # Act
        with pytest.raises(WriteError, match="the backup just made was removed"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_failed_rename_removes_the_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename fails, it should say the file may be open and undo the backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        monkeypatch.setattr(Path, "replace", _refuse)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert "the backup just made was removed" in str(caught.value)
        assert len(pauses) == files.RENAME_TRIES - 1
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_an_interrupted_write_removes_the_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C stops the new file's write, the original and folder should be as before.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        # The first flush is the backup's, the second the new file's.
        target = self._chart(tmp_path)
        monkeypatch.setattr(files, "_flush_to_disk", _fail_on_call(2, KeyboardInterrupt()))

        # Act
        with pytest.raises(KeyboardInterrupt):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_an_interrupted_replace_removes_the_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C stops the final replace, it should leave the original and nothing else.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        monkeypatch.setattr(Path, "replace", _refuse)
        monkeypatch.setattr(files, "_pause", _interrupt_pause)

        # Act
        with pytest.raises(KeyboardInterrupt):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_an_interrupt_after_a_successful_replace_keeps_the_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Ctrl+C arrives just after the replace worked, the backup should be kept.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        # The temporary file being gone is the proof that the file was replaced.
        target = self._chart(tmp_path)
        real_replace = Path.replace

        def replace_then_interrupt(self: Path, destination: Path) -> Path:
            real_replace(self, destination)
            raise KeyboardInterrupt

        monkeypatch.setattr(Path, "replace", replace_then_interrupt)

        # Act
        with pytest.raises(KeyboardInterrupt):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"dolor sit amet"
        backup = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_failed_rename_keeps_older_backups(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the final rename fails, older backups and the _backups folder should stay.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        folder = tmp_path / "_backups"
        folder.mkdir()
        older = folder / "Lorem Ipsum - G 2026-11-01.docx"
        older.write_bytes(b"sit amet")
        monkeypatch.setattr(Path, "replace", _refuse)

        # Act
        with pytest.raises(WriteError):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert _names(folder) == ["Lorem Ipsum - G 2026-11-01.docx"]
        assert older.read_bytes() == b"sit amet"

    def test_a_rename_refused_twice_succeeds_on_the_third_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename is refused twice as in use, it should succeed on try three.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_replace = Path.replace
        tries: list[Path] = []

        def busy_twice(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) <= 2:
                return _refuse(self, destination)
            return real_replace(self, destination)

        monkeypatch.setattr(Path, "replace", busy_twice)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert tries == [target, target, target]
        assert pauses == [files.RENAME_WAIT, files.RENAME_WAIT]
        assert target.read_bytes() == b"dolor sit amet"
        assert backup is not None
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_rename_refused_every_time_gives_up_after_five_tries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When every try is refused as in use, it should stop after 5 and leave nothing new.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        tries: list[Path] = []

        def always_busy(self: Path, destination: Path) -> Path:
            tries.append(destination)
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", always_busy)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == 5
        assert len(pauses) == 4
        assert sum(pauses) == pytest.approx(2.0)
        assert "the backup just made was removed" in str(caught.value)
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_another_rename_error_is_not_tried_again(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the final rename fails other than as in use, it should stop after one try.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        tries: list[Path] = []

        def broken(self: Path, destination: Path) -> Path:
            tries.append(destination)
            raise OSError("lorem ipsum: the device is not ready")

        monkeypatch.setattr(Path, "replace", broken)

        # Act
        with pytest.raises(WriteError, match="may be open in an editor"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == 1
        assert pauses == []
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_read_only_file_is_refused_before_any_backup(
        self, tmp_path: Path, pauses: list[float]
    ) -> None:
        """When the file is read-only, replace_with_backup should say so and make no backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        target.chmod(stat.S_IREAD)

        # Act
        try:
            with pytest.raises(WriteError, match=r"Lorem Ipsum - G\.docx is read-only") as caught:
                replace_with_backup(target, b"dolor sit amet", now=_NOW)
        finally:
            target.chmod(stat.S_IWRITE)

        # Assert
        assert "nothing was written" in str(caught.value)
        assert pauses == []
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_the_same_bytes_in_a_read_only_file_are_not_an_error(self, tmp_path: Path) -> None:
        """When a read-only file already holds the new bytes, replace_with_backup returns None.

        The same-bytes check comes before the read-only one, so a finished print copy that
        is already right is not reported as a problem.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        target.chmod(stat.S_IREAD)

        # Act
        try:
            backup = replace_with_backup(target, b"lorem ipsum", now=_NOW)
        finally:
            target.chmod(stat.S_IWRITE)

        # Assert
        assert backup is None
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_changed_read_only_file_is_reported_as_changed_first(self, tmp_path: Path) -> None:
        """When a read-only file differs from ``expected``, replace_with_backup says it changed.

        The check against ``expected`` comes before the read-only one.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        target.chmod(stat.S_IREAD)

        # Act
        try:
            with pytest.raises(WriteError, match="changed after it was checked"):
                replace_with_backup(target, b"dolor sit amet", now=_NOW, expected=b"consectetur")
        finally:
            target.chmod(stat.S_IWRITE)

        # Assert
        assert target.read_bytes() == b"lorem ipsum"

    def test_a_backups_file_is_refused_before_anything_is_written(self, tmp_path: Path) -> None:
        """When _backups is a file, replace_with_backup should raise BackupError, writing nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        (tmp_path / "_backups").write_bytes(b"not a folder")

        # Act & Assert
        with pytest.raises(BackupError, match="not a folder"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)
        assert target.read_bytes() == b"lorem ipsum"

    def test_a_target_changed_during_the_wait_is_left_as_the_other_program_wrote_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When another program rewrites the file during the wait, nothing should be written.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_replace = Path.replace
        tries: list[Path] = []

        def other_program_writes(self: Path, destination: Path) -> Path:
            tries.append(destination)
            destination.write_bytes(b"consectetur adipiscing")
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", other_program_writes)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        monkeypatch.setattr(Path, "replace", real_replace)
        assert str(caught.value) == (
            "Lorem Ipsum - G.docx changed while it was being replaced; nothing was written. "
            "A copy of the file as it was read is in _backups. Run the command again."
        )
        assert len(tries) == 1
        assert len(pauses) == 1
        assert target.read_bytes() == b"consectetur adipiscing"
        backup = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]
        assert _names(backup.parent) == [backup.name]

    def test_a_target_changed_during_the_read_stops_before_any_backup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When another program writes between the stat and the read, no backup should be made.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_read = Path.read_bytes

        def other_program_writes_first(self: Path) -> bytes:
            self.write_bytes(b"consectetur adipiscing")
            return real_read(self)

        monkeypatch.setattr(Path, "read_bytes", other_program_writes_first)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced") as caught:
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert str(caught.value) == (
            "Lorem Ipsum - G.docx changed while it was being replaced; nothing was written. "
            "Run the command again."
        )
        assert "backup" not in str(caught.value)
        assert real_read(target) == b"consectetur adipiscing"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_target_changed_before_the_first_try_is_not_replaced(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file changes before the first replace, replace should never be called.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_write_temp = files._write_temp
        tries: list[Path] = []

        def write_temp_then_other_program_writes(folder: Path, data: bytes) -> Path:
            temp = real_write_temp(folder, data)
            target.write_bytes(b"consectetur adipiscing")
            return temp

        def count(self: Path, destination: Path) -> Path:
            tries.append(destination)
            return self

        monkeypatch.setattr(files, "_write_temp", write_temp_then_other_program_writes)
        monkeypatch.setattr(Path, "replace", count)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert tries == []
        assert target.read_bytes() == b"consectetur adipiscing"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_target_deleted_during_the_wait_is_not_recreated(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When another program deletes the file during the wait, nothing should be written.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        def other_program_deletes(self: Path, destination: Path) -> Path:
            destination.unlink()
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", other_program_deletes)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert not target.exists()
        backup = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["_backups"]

    def test_a_target_changed_before_the_last_try_is_not_replaced(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the file changes after four refused tries, the fifth should not be made.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        tries: list[Path] = []

        def other_program_writes_last(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == files.RENAME_TRIES - 1:
                destination.write_bytes(b"consectetur adipiscing")
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", other_program_writes_last)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == files.RENAME_TRIES - 1
        assert len(pauses) == files.RENAME_TRIES - 1
        assert target.read_bytes() == b"consectetur adipiscing"
        backup = tmp_path / "_backups" / "Lorem Ipsum - G 2026-12-05.docx"
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_the_same_size_with_a_new_modified_time_counts_as_changed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file is rewritten at the same length, the changed time should be noticed.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        old = target.stat()

        def other_program_writes(self: Path, destination: Path) -> Path:
            destination.write_bytes(b"lorem ipsuX")
            os.utime(destination, ns=(old.st_atime_ns, old.st_mtime_ns + 5_000_000_000))
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", other_program_writes)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"lorem ipsuX"
        assert target.stat().st_size == old.st_size

    def test_a_new_size_with_the_old_modified_time_counts_as_changed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file's length changes but its time is put back, the change should be noticed.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        old = target.stat()

        def other_program_writes(self: Path, destination: Path) -> Path:
            destination.write_bytes(b"consectetur adipiscing")
            os.utime(destination, ns=(old.st_atime_ns, old.st_mtime_ns))
            return _refuse(self, destination)

        monkeypatch.setattr(Path, "replace", other_program_writes)

        # Act
        with pytest.raises(WriteError, match="changed while it was being replaced"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"consectetur adipiscing"
        assert target.stat().st_mtime_ns == old.st_mtime_ns

    def test_an_unchanged_target_is_replaced_after_one_refused_try(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pauses: list[float]
    ) -> None:
        """When the first try is refused and the file is untouched, the retry should replace it.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        real_replace = Path.replace
        tries: list[Path] = []

        def busy_once(self: Path, destination: Path) -> Path:
            tries.append(destination)
            if len(tries) == 1:
                return _refuse(self, destination)
            return real_replace(self, destination)

        monkeypatch.setattr(Path, "replace", busy_once)

        # Act
        backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert len(tries) == 2
        assert pauses == [files.RENAME_WAIT]
        assert target.read_bytes() == b"dolor sit amet"
        assert backup is not None
        assert backup.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx", "_backups"]

    def test_a_hidden_file_comes_back_hidden(self, tmp_path: Path) -> None:
        """When the old file is Hidden, the new file should be Hidden and nothing more.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        _set_attributes(target, stat.FILE_ATTRIBUTE_HIDDEN)

        # Act
        replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"dolor sit amet"
        assert _kept_attributes(target) == stat.FILE_ATTRIBUTE_HIDDEN
        assert target.stat().st_file_attributes == (
            stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_ARCHIVE
        )

    def test_an_attribute_other_than_hidden_and_system_is_not_copied(self, tmp_path: Path) -> None:
        """When the old file is also not content indexed, the new file should not be.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        _set_attributes(
            target, stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_NOT_CONTENT_INDEXED
        )

        # Act
        replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"dolor sit amet"
        assert target.stat().st_file_attributes == (
            stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_ARCHIVE
        )

    def test_a_hidden_system_file_comes_back_with_both(self, tmp_path: Path) -> None:
        """When the old file is Hidden and System, the new file should have both.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        both = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
        _set_attributes(target, both)

        # Act
        replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert target.read_bytes() == b"dolor sit amet"
        assert _kept_attributes(target) == both

    def test_a_plain_file_stays_plain(self, tmp_path: Path) -> None:
        """When the old file has neither attribute, the new file should have neither.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        # Act
        replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert _kept_attributes(target) == 0

    def test_a_failing_attribute_call_does_not_fail_the_replace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """When the attributes cannot be set, the replace should still succeed and warn.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)
        _set_attributes(target, stat.FILE_ATTRIBUTE_HIDDEN)

        def refuse(path: Path, attributes: int) -> None:
            raise OSError("lorem ipsum: access denied")

        monkeypatch.setattr(files, "_set_attributes", refuse)

        # Act
        with caplog.at_level(logging.WARNING, logger="songsheets.files"):
            backup = replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        assert backup is not None
        assert target.read_bytes() == b"dolor sit amet"
        assert any("Lorem Ipsum - G.docx" in record.getMessage() for record in caplog.records)

    def test_a_file_that_cannot_be_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file cannot be read, replace_with_backup should raise WriteError, no backup.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = self._chart(tmp_path)

        def locked(self: Path) -> bytes:
            raise PermissionError("lorem ipsum: the file is in use")

        monkeypatch.setattr(Path, "read_bytes", locked)

        # Act
        with pytest.raises(WriteError, match=r"could not read Lorem Ipsum - G\.docx"):
            replace_with_backup(target, b"dolor sit amet", now=_NOW)

        # Assert
        monkeypatch.undo()
        assert target.read_bytes() == b"lorem ipsum"
        assert _names(tmp_path) == ["Lorem Ipsum - G.docx"]

    def test_a_missing_file(self, tmp_path: Path) -> None:
        """When the file to replace is not there, replace_with_backup should write nothing.

        Function under test: :func:`songsheets.files.replace_with_backup`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"

        # Act
        with pytest.raises(FileSafetyError, match="does not exist"):
            replace_with_backup(target, b"lorem ipsum", now=_NOW)

        # Assert
        assert _names(tmp_path) == []


class TestRefusal:
    """Tests of :func:`songsheets.files.refusal`."""

    def test_a_writable_file_is_not_refused(self, tmp_path: Path) -> None:
        """When a file can be replaced, refusal should give None.

        Function under test: :func:`songsheets.files.refusal`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")

        # Act
        reason = refusal(target)

        # Assert
        assert reason is None

    def test_a_read_only_file_is_refused_with_the_reason_a_replace_gives(
        self, tmp_path: Path
    ) -> None:
        """When a file is read-only, refusal should give the reason replace_with_backup gives.

        Function under test: :func:`songsheets.files.refusal`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        target.chmod(stat.S_IREAD)

        # Act
        try:
            reason = refusal(target)
            with pytest.raises(WriteError) as caught:
                replace_with_backup(target, b"dolor sit amet", now=_NOW)
        finally:
            target.chmod(stat.S_IWRITE)

        # Assert
        assert reason is not None
        assert "read-only" in reason
        assert str(caught.value) == reason

    def test_a_backups_file_is_refused(self, tmp_path: Path) -> None:
        """When _backups beside the file is a file, refusal should say no backup can be made.

        Function under test: :func:`songsheets.files.refusal`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        (tmp_path / "_backups").write_bytes(b"not a folder")

        # Act
        reason = refusal(target)

        # Assert
        assert reason is not None
        assert "could not back up" in reason

    def test_a_missing_file_is_not_refused(self, tmp_path: Path) -> None:
        """When the file is not there, refusal should give None: the replace reports that.

        Function under test: :func:`songsheets.files.refusal`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"

        # Act
        reason = refusal(target)

        # Assert
        assert reason is None


class TestNameProblem:
    """Tests of :func:`songsheets.files.name_problem`."""

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            pytest.param("Lorem - G (a:b).docx", "Windows does not allow", id="colon"),
            pytest.param("Lorem/ipsum.docx", "without a folder", id="slash"),
            pytest.param("Lorem .docx ", "a space", id="trailing space"),
            pytest.param("NUL.docx", "a device", id="device"),
        ],
    )
    def test_a_name_windows_cannot_hold(self, name: str, message: str) -> None:
        """When the name breaks a Windows rule, name_problem should say why.

        Function under test: :func:`songsheets.files.name_problem`
        """
        # Act
        problem = files.name_problem(name)

        # Assert
        assert problem is not None and message in problem

    def test_a_name_with_parentheses_is_fine(self) -> None:
        """When the name is plain, name_problem should return None.

        Function under test: :func:`songsheets.files.name_problem`
        """
        # Act, Assert
        assert files.name_problem("Lorem - G (no bridge).docx") is None


class TestCheckAsName:
    """Tests of :func:`songsheets.files.check_as_name`."""

    @pytest.mark.parametrize(
        ("name", "suffix"),
        [
            ("Lorem Ipsum - G (new).docx", ".docx"),
            ("Lorem Ipsum - G alt.DOCX", ".docx"),
            ("Lorem Ipsum (second).cho", ".cho"),
        ],
    )
    def test_a_free_bare_name(self, tmp_path: Path, name: str, suffix: str) -> None:
        """When the name is bare, ends right and is free, check_as_name should return its path.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        assert check_as_name(name, folder=tmp_path, suffix=suffix) == tmp_path / name

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            pytest.param("Lorem/Lorem Ipsum.docx", "without a folder", id="forward slash"),
            pytest.param("Lorem\\Lorem Ipsum.docx", "without a folder", id="backslash"),
            pytest.param("..\\Lorem Ipsum.docx", "without a folder", id="parent folder"),
            pytest.param("C:Lorem Ipsum.docx", "Windows does not allow", id="drive"),
            pytest.param("Lorem Ipsum.doc", "must end in .docx", id="other ending"),
            pytest.param("Lorem Ipsum.docx.txt", "must end in .docx", id="ending not last"),
            pytest.param(".docx", "must end in .docx", id="ending only"),
            pytest.param("", "must end in .docx", id="empty"),
            pytest.param("Lorem Ipsum.docx ", "must end in .docx", id="trailing space"),
            pytest.param(" Lorem Ipsum.docx", "a space", id="leading space"),
            pytest.param("Lorem?.docx", "Windows does not allow", id="question mark"),
            pytest.param("Lorem\tIpsum.docx", "Windows does not allow", id="control"),
            pytest.param("CON.docx", "a device", id="device name"),
            pytest.param("com1.docx", "a device", id="device name in lower case"),
            pytest.param("~songsheets-lorem.docx", "temporary", id="temporary prefix"),
            pytest.param(".~lock.Lorem.docx", "lock", id="lock prefix"),
            pytest.param("~$Lorem.docx", "lock", id="Word lock prefix"),
        ],
    )
    def test_a_bad_name_is_refused(self, tmp_path: Path, name: str, message: str) -> None:
        """When the name is not a bare, valid file name, check_as_name should refuse it.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Act
        with pytest.raises(AsNameError) as caught:
            check_as_name(name, folder=tmp_path, suffix=".docx")

        # Assert
        assert str(caught.value).startswith("--as ")
        assert message in str(caught.value)
        assert _names(tmp_path) == []

    def test_the_other_file_type_is_refused(self, tmp_path: Path) -> None:
        """When a ``.docx`` name is given where ``.cho`` is expected, check_as_name should refuse.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Act
        with pytest.raises(AsNameError, match=r"must end in \.cho"):
            check_as_name("Lorem Ipsum.docx", folder=tmp_path, suffix=".cho")

        # Assert
        assert _names(tmp_path) == []

    def test_an_existing_name_is_returned_when_allowed(self, tmp_path: Path) -> None:
        """When the name exists and allow_existing is set, check_as_name should return its path.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Arrange
        existing = tmp_path / "Lorem Ipsum - G (new).docx"
        existing.write_bytes(b"lorem ipsum")

        # Act
        target = check_as_name(existing.name, folder=tmp_path, suffix=".docx", allow_existing=True)

        # Assert
        assert target == existing
        assert existing.read_bytes() == b"lorem ipsum"

    def test_a_bad_name_is_refused_even_when_existing_is_allowed(self, tmp_path: Path) -> None:
        """When allow_existing is set, check_as_name should still refuse a bad name.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        with pytest.raises(AsNameError, match="without a folder"):
            check_as_name("a/b.docx", folder=tmp_path, suffix=".docx", allow_existing=True)

    @pytest.mark.parametrize("name", ["Lorem Ipsum - G (new).docx", "lorem ipsum - g (new).docx"])
    def test_an_existing_name_is_refused(self, tmp_path: Path, name: str) -> None:
        """When the name exists, in any letter case, check_as_name should refuse it.

        Function under test: :func:`songsheets.files.check_as_name`
        """
        # Arrange
        existing = tmp_path / "Lorem Ipsum - G (new).docx"
        existing.write_bytes(b"lorem ipsum")

        # Act
        with pytest.raises(AsNameError, match="already exists") as caught:
            check_as_name(name, folder=tmp_path, suffix=".docx")

        # Assert
        assert str(caught.value) == (f"--as {name!r}: {name} already exists in {tmp_path.name}")
        assert "even with --overwrite" not in str(caught.value)
        assert existing.read_bytes() == b"lorem ipsum"


class TestProposedName:
    """Tests of :func:`songsheets.files.proposed_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - G.docx", "Lorem Ipsum - G (new).docx"),
            ("Lorem Ipsum - G (blues).docx", "Lorem Ipsum - G (blues) (new).docx"),
            ("Lorem Ipsum - lyrics.docx", "Lorem Ipsum - lyrics (new).docx"),
        ],
    )
    def test_the_usual_name_with_new(self, tmp_path: Path, name: str, expected: str) -> None:
        """When the name is taken, proposed_name should add `` (new)``, with no warning.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / name
        target.write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == ProposedName(name=expected, warning=None)

    @pytest.mark.parametrize(
        ("existing", "expected_name", "expected_warning"),
        [
            pytest.param(
                ["Lorem Ipsum - G (new 2).docx"],
                "Lorem Ipsum - G (new).docx",
                None,
                id="(new) free",
            ),
            pytest.param(
                ["Lorem Ipsum - G (new).docx"],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="(new 2)",
            ),
            pytest.param(
                ["Lorem Ipsum - G (new).docx", "Lorem Ipsum - G (new 2).docx"],
                "Lorem Ipsum - G (new 3).docx",
                "2 (new) copies of Lorem Ipsum - G.docx already exist in this folder; "
                "consider tidying up the file names.",
                id="(new 3)",
            ),
            pytest.param(
                [
                    "Lorem Ipsum - G (new).docx",
                    "Lorem Ipsum - G (new 2).docx",
                    "Lorem Ipsum - G (new 4).docx",
                ],
                "Lorem Ipsum - G (new 3).docx",
                "3 (new) copies of Lorem Ipsum - G.docx already exist in this folder; "
                "consider tidying up the file names.",
                id="a gap",
            ),
            pytest.param(
                ["Lorem Ipsum - G (NEW).docx"],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="other letter case",
            ),
            pytest.param(
                [
                    "Lorem Ipsum - G (new).docx",
                    "Lorem Ipsum - # (new).docx",
                    "Lorem Ipsum - G (new) alt.docx",
                ],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="other files not counted",
            ),
            pytest.param(
                ["Lorem Ipsum - G (new).docx", "Dolor Lorem Ipsum - G (new).docx"],
                "Lorem Ipsum - G (new 2).docx",
                "1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
                "consider tidying up the file names.",
                id="a longer name ending the same way not counted",
            ),
        ],
    )
    def test_other_new_copies(
        self,
        tmp_path: Path,
        existing: list[str],
        expected_name: str,
        expected_warning: str | None,
    ) -> None:
        """When (new) copies exist, proposed_name should take the first free name and warn.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        # The warning comes from ``(new 2)`` on and counts every ``(new)`` copy of the file.
        target = tmp_path / "Lorem Ipsum - G.docx"
        for name in [target.name, *existing]:
            (tmp_path / name).write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == ProposedName(name=expected_name, warning=expected_warning)

    def test_a_folder_is_not_counted_as_a_copy(self, tmp_path: Path) -> None:
        """When a folder has a (new) name, proposed_name should not count it as a copy.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        (tmp_path / "Lorem Ipsum - G (new).docx").mkdir()
        (tmp_path / "Lorem Ipsum - G (new 3).docx").write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target)

        # Assert
        assert proposed == ProposedName(
            name="Lorem Ipsum - G (new 2).docx",
            warning="1 (new) copy of Lorem Ipsum - G.docx already exists in this folder; "
            "consider tidying up the file names.",
        )

    def test_every_name_taken(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When every name tried is taken, proposed_name should raise FileSafetyError.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        for name in [target.name, "Lorem Ipsum - G (new).docx", "Lorem Ipsum - G (new 2).docx"]:
            (tmp_path / name).write_bytes(b"lorem ipsum")
        monkeypatch.setattr(files, "MAX_NAME_TRIES", 2)

        # Act & Assert
        with pytest.raises(FileSafetyError, match=r"no free name .* 2 names are taken"):
            proposed_name(target)

    def test_the_proposed_name_passes_as(self, tmp_path: Path) -> None:
        """When the proposed name is given to ``--as``, check_as_name should accept it.

        Function under test: :func:`songsheets.files.proposed_name`
        """
        # Arrange
        target = tmp_path / "Lorem Ipsum - G.docx"
        target.write_bytes(b"lorem ipsum")
        (tmp_path / "Lorem Ipsum - G (new).docx").write_bytes(b"lorem ipsum")

        # Act
        proposed = proposed_name(target).name

        # Assert
        assert check_as_name(proposed, folder=tmp_path, suffix=".docx") == tmp_path / proposed


class TestRecordWrittenInAnotherLetterCase:
    """Tests of :func:`songsheets.files.record_written` for a name in another letter case."""

    @pytest.mark.skipif(os.name != "nt", reason="letter case is ignored on Windows only")
    def test_an_entry_in_another_letter_case_is_replaced_not_kept(self, tmp_path: Path) -> None:
        """When the name is recorded in another letter case, the new spelling should replace it.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        (tmp_path / "Lorem Ipsum - G.docx").write_bytes(b"lorem")
        files.record_written(tmp_path / "Lorem Ipsum - G.docx", b"lorem")
        other = tmp_path / "LOREM IPSUM - g.DOCX"

        # Act
        files.record_written(other, b"ipsum")

        # Assert
        record = json.loads((tmp_path / BACKUPS_FOLDER / files.RECORD_NAME).read_text("utf-8"))
        assert list(record) == ["LOREM IPSUM - g.DOCX"]

    def test_an_entry_of_another_name_is_kept(self, tmp_path: Path) -> None:
        """When another file is recorded, recording this one should keep that entry.

        Function under test: :func:`songsheets.files.record_written`
        """
        # Arrange
        files.record_written(tmp_path / "Lorem Ipsum - A.docx", b"lorem")

        # Act
        files.record_written(tmp_path / "Lorem Ipsum - G.docx", b"ipsum")

        # Assert
        record = json.loads((tmp_path / BACKUPS_FOLDER / files.RECORD_NAME).read_text("utf-8"))
        assert sorted(record) == ["Lorem Ipsum - A.docx", "Lorem Ipsum - G.docx"]

"""Tests for judging a service's files and writing them without destroying an edit."""

from __future__ import annotations

import re
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from songsheets import cli, files, render
from songsheets.commands import CommandError
from songsheets.commands import service as service_module
from songsheets.commands.service import (
    Judged,
    Planned,
    State,
    judge,
    page_counts,
    plan_service,
    run_service,
)
from songsheets.docx_io import Document, Line, Paragraph, Run, from_bytes, to_bytes
from songsheets.profile import SONGS_ENV
from songsheets.service import hymnal as hymnal_module
from songsheets.service.resolve import combined_file_names
from songsheets.service.shortcuts import ShortcutState, judge_shortcut, shortcut_bytes
from tests.service_folder import FIRST_SONG, make_service
from tests.service_tree import write_source

pytestmark = pytest.mark.usefixtures("lorem_license")

NAMES = combined_file_names(date(2026, 1, 4))
CHORDS = NAMES.chords
LYRICS = NAMES.lyrics
REAL_FIND_DEFAULTS = hymnal_module.find_defaults


@pytest.fixture(autouse=True)
def no_defaults_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ignore any real service-defaults.txt above the temporary folder."""
    monkeypatch.setattr("songsheets.service.hymnal.find_defaults", lambda folder: None)


def run(
    description: Path,
    root: Path,
    *,
    overwrite: bool = False,
    discard: bool = False,
    count_pages: Callable[[Path], str | None] = lambda docx: None,
) -> tuple[int, list[str]]:
    """Run the command; return its exit status and everything it said, in order."""
    said: list[str] = []
    code = run_service(
        description,
        root / "Songs",
        overwrite=overwrite,
        discard_edits=discard,
        echo=said.append,
        warn=said.append,
        count_pages=count_pages,
    )
    return code, said


def with_an_edit(document: Document, text: str = "Lorem edited") -> Document:
    """Return ``document`` with one more paragraph, as a person typing in it would add."""
    extra = Paragraph((Line((Run(text, 12),), 12),))
    return replace(document, paragraphs=(*document.paragraphs, extra))


def edit_by_hand(path: Path) -> bytes:
    """Edit a written file's content as a person would; return the bytes it now holds."""
    data = to_bytes(with_an_edit(from_bytes(path.read_bytes())))
    path.write_bytes(data)
    return data


def append_trailing_bytes(path: Path) -> bytes:
    """Change a file's bytes but not its content, as an editor re-saving it might."""
    data = path.read_bytes() + b"edited"
    path.write_bytes(data)
    return data


def change_the_inputs(description: Path, verse: int = 7) -> None:
    """Change the reading's last verse, which both combined files print, so both differ."""
    text = description.read_text(encoding="utf-8")
    changed = re.sub(r"(reading Lorem 1:2, )\d+( ESV)", rf"\g<1>{verse}\g<2>", text)
    assert changed != text
    description.write_text(changed, encoding="utf-8")


def change_the_chords_only(description: Path) -> None:
    """Rename an item that only the chords file prints, so only that build differs."""
    text = description.read_text(encoding="utf-8").replace("item Prayer Time", "item Prayer")
    description.write_text(text, encoding="utf-8")


def snapshot(folder: Path) -> dict[str, int]:
    """Return each file's name and modified time (files only), to see what a run touched."""
    return {path.name: path.stat().st_mtime_ns for path in folder.iterdir() if path.is_file()}


def backups_in(description: Path) -> list[str]:
    """Return the sorted names in the service folder's ``_backups`` folder."""
    folder = description.parent / "_backups"
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


@contextmanager
def read_only(path: Path) -> Iterator[None]:
    """Make ``path`` Read-only for the block, and writable again after it."""
    path.chmod(stat.S_IREAD)
    try:
        yield
    finally:
        path.chmod(stat.S_IWRITE)


def a_shortcut(description: Path, root: Path) -> Planned:
    """Return the first planned shortcut of the service."""
    planned = plan_service(description, root / "Songs").files
    return next(item for item in planned if item.document is None)


def point_elsewhere(shortcut: Planned, folder: Path) -> bytes:
    """Overwrite a shortcut so it opens ``folder``; return the bytes it now holds."""
    data = shortcut_bytes(folder)
    shortcut.target.write_bytes(data)
    return data


class TestRunService:
    def test_a_first_run_writes_every_file(self, tmp_path: Path) -> None:
        """When nothing exists yet, run_service should write the files and exit 0.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert (description.parent / CHORDS).is_file()
        assert (description.parent / LYRICS).is_file()
        assert len(list(description.parent.glob("*.lnk"))) == 2
        assert any(line.startswith(f"wrote {CHORDS}") for line in said)

    def test_a_first_run_records_the_word_files_it_wrote(self, tmp_path: Path) -> None:
        """When the files are written, run_service should record each Word file, not a shortcut.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        run(description, tmp_path)

        # Assert
        folder = description.parent
        assert files.judge_written(folder / CHORDS) is files.Written.UNCHANGED
        assert files.judge_written(folder / LYRICS) is files.Written.UNCHANGED
        shortcut = a_shortcut(description, tmp_path)
        assert files.judge_written(shortcut.target) is files.Written.NEVER

    def test_a_second_run_with_nothing_changed_writes_nothing(self, tmp_path: Path) -> None:
        """When every file is the same, run_service should write nothing and say each is the same.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        before = snapshot(description.parent)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert snapshot(description.parent) == before
        assert f"{CHORDS}: the same as this build" in said

    def test_stops_and_notes_go_to_warn_and_results_go_to_echo(self, tmp_path: Path) -> None:
        """When a run stops, run_service should send the stop to warn and the results to echo.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        said: list[str] = []
        warned: list[str] = []

        # Act
        code = run_service(
            description,
            tmp_path / "Songs",
            overwrite=False,
            discard_edits=False,
            echo=said.append,
            warn=warned.append,
            count_pages=lambda docx: None,
        )

        # Assert
        assert code == 1
        assert any("--overwrite" in line for line in warned)
        assert warned[-1] == "nothing was written"
        assert said[0].startswith("hymnal:")
        assert not any("--overwrite" in line for line in said)

    def test_a_stale_build_stops_the_run_without_overwrite(self, tmp_path: Path) -> None:
        """When a file differs and no flag is given, run_service should write nothing at all.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        (description.parent / LYRICS).unlink()
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == old
        assert not (description.parent / LYRICS).exists()
        assert any(CHORDS in line and "--overwrite" in line for line in said)

    def test_overwrite_replaces_a_stale_build_after_a_backup(self, tmp_path: Path) -> None:
        """When a stale build is overwritten, run_service should back it up, then replace it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        assert (description.parent / CHORDS).read_bytes() != old
        backups = list((description.parent / "_backups").glob("1-4-26 chords *.docx"))
        assert [backup.read_bytes() for backup in backups] == [old]

    def test_overwrite_backs_up_only_the_file_it_replaces(self, tmp_path: Path) -> None:
        """When only one file differs, run_service should back up that file and no other.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        lyrics = (description.parent / LYRICS).read_bytes()
        change_the_chords_only(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        names = backups_in(description)
        assert len(names) == 2
        assert files.RECORD_NAME in names
        assert any(name.startswith("1-4-26 chords ") for name in names)
        assert (description.parent / LYRICS).read_bytes() == lyrics

    def test_overwrite_alone_never_replaces_a_hand_edited_file(self, tmp_path: Path) -> None:
        """When a file was edited by hand, run_service with --overwrite should stop and keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edited = edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == edited
        assert any("edited by hand" in line and "--discard-edits" in line for line in said)
        advice = "Carry the edits into the service description or the songs, then rerun with"
        assert any(advice in line for line in said)

    def test_a_hand_edit_stops_the_other_files_too(self, tmp_path: Path) -> None:
        """When one file is hand-edited, run_service should write nothing else, shortcuts included.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        lyrics = (description.parent / LYRICS).read_bytes()
        change_the_inputs(description)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)
        plan = plan_service(description, tmp_path / "Songs")
        lyrics_plan = next(item for item in plan.files if item.target.name == LYRICS)
        assert judge(lyrics_plan).state is State.STALE

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / LYRICS).read_bytes() == lyrics
        assert shortcut.target.read_bytes() == elsewhere
        assert backups_in(description) == [files.RECORD_NAME]

    def test_discard_edits_backs_up_the_edited_file_and_replaces_it(self, tmp_path: Path) -> None:
        """When both flags are given, run_service should keep the edit in _backups and replace.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edited = edit_by_hand(description.parent / CHORDS)
        built = plan_service(description, tmp_path / "Songs").files[0].data

        # Act
        code, _ = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        assert code == 0
        backups = list((description.parent / "_backups").glob("1-4-26 chords *.docx"))
        assert [backup.read_bytes() for backup in backups] == [edited]
        assert (description.parent / CHORDS).read_bytes() == built

    def test_a_readable_file_the_tool_never_wrote_counts_as_hand_edited(
        self, tmp_path: Path
    ) -> None:
        """When a differing file has no record, run_service with --overwrite should keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        built = plan_service(description, tmp_path / "Songs").files[0]
        assert built.document is not None
        own = to_bytes(with_an_edit(built.document))
        (description.parent / CHORDS).write_bytes(own)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == own
        assert any("--discard-edits" in line for line in said)

    def test_a_file_that_is_not_a_word_file_is_kept_and_named(self, tmp_path: Path) -> None:
        """When the existing file cannot be read as a Word file, run_service should keep it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / CHORDS).write_bytes(b"the user's own file")

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == b"the user's own file"
        assert any("cannot be read as a Word file" in line for line in said)

    def test_a_folder_where_a_file_belongs_stops_the_run_without_a_traceback(
        self, tmp_path: Path
    ) -> None:
        """When a folder sits where a Word file belongs, run_service should stop, not raise.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent / CHORDS).mkdir()

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert not (description.parent / LYRICS).exists()
        assert any("it cannot be read" in line for line in said)
        assert said[-1] == "nothing was written"

    def test_a_stopped_run_is_finished_by_running_again(self, tmp_path: Path) -> None:
        """When an earlier run wrote some files, run_service should write only the missing ones.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        chords = (description.parent / CHORDS).stat().st_mtime_ns
        (description.parent / LYRICS).unlink()

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert (description.parent / LYRICS).is_file()
        assert (description.parent / CHORDS).stat().st_mtime_ns == chords
        assert any(line.startswith(f"wrote {LYRICS}") for line in said)

    def test_a_lock_file_stops_the_run_before_anything_is_written(self, tmp_path: Path) -> None:
        """When a file to write is open in an editor, run_service should write nothing.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        files.lock_path(description.parent / LYRICS).write_text("", encoding="utf-8")

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert any(".~lock." in line for line in said)

    @pytest.mark.parametrize(
        "make_lock",
        [
            pytest.param(files.lock_path, id="LibreOffice"),
            pytest.param(lambda path: path.with_name("~$" + path.name[2:]), id="Word"),
        ],
    )
    def test_a_lock_file_stops_even_a_run_with_overwrite_and_makes_no_backup(
        self, tmp_path: Path, make_lock: Callable[[Path], Path]
    ) -> None:
        """When a file to replace is open in an editor, run_service should keep it, with no backup.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)
        make_lock(description.parent / CHORDS).write_text("", encoding="utf-8")

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == old
        assert backups_in(description) == [files.RECORD_NAME]
        assert said[-1] == "nothing was written"

    def test_a_shortcut_pointing_elsewhere_stops_the_run_and_names_the_remedy(
        self, tmp_path: Path
    ) -> None:
        """When a shortcut of the same name opens another folder, run_service should stop.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert shortcut.target.read_bytes() == elsewhere
        assert any(
            shortcut.target.name in line and "points at" in line and "--overwrite" in line
            for line in said
        )

    def test_overwrite_replaces_a_shortcut_pointing_elsewhere_after_a_backup(
        self, tmp_path: Path
    ) -> None:
        """When --overwrite is given, run_service should back up a wrong shortcut and replace it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        elsewhere = point_elsewhere(shortcut, tmp_path)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 0
        assert shortcut.shortcut_target is not None
        judgment = judge_shortcut(shortcut.target, shortcut.shortcut_target)
        assert judgment.state is ShortcutState.SAME
        backups = [name for name in backups_in(description) if name.endswith(".lnk")]
        assert len(backups) == 1
        backup = description.parent / "_backups" / backups[0]
        assert backup.read_bytes() == elsewhere

    def test_a_folder_where_a_shortcut_belongs_stops_the_run_even_with_overwrite(
        self, tmp_path: Path
    ) -> None:
        """When a shortcut's place cannot be read, run_service should write nothing, flags or not.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        shortcut.target.mkdir()

        # Act
        code, said = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert not (description.parent / LYRICS).exists()
        assert backups_in(description) == []
        assert any(shortcut.target.name in line and "cannot be read" in line for line in said)
        assert not any("--discard-edits" in line for line in said)
        assert said[-1] == "nothing was written"

    def test_a_word_file_the_disk_refuses_to_read_stops_the_run_even_with_both_flags(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a Word file cannot be read, run_service should write nothing, even with both flags.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        before = {path.name: path.read_bytes() for path in description.parent.glob("*.docx")}
        real = Path.read_bytes

        def refuse(self: Path) -> bytes:
            if self.name == CHORDS:
                raise PermissionError("lorem denied")
            return real(self)

        monkeypatch.setattr(Path, "read_bytes", refuse)
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path, overwrite=True, discard=True)

        # Assert
        monkeypatch.undo()
        assert code == 1
        assert {
            path.name: path.read_bytes() for path in description.parent.glob("*.docx")
        } == before
        assert backups_in(description) == [files.RECORD_NAME]
        assert any(CHORDS in line and "lorem denied" in line for line in said)
        assert said[-1] == "nothing was written"

    def test_a_file_changed_after_it_was_judged_is_not_replaced(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file changes between judging and replacing, run_service should keep the change.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        real = files.ensure_unlocked
        changed: list[bytes] = []

        def edit_then_check(targets: object) -> None:
            real(targets)  # type: ignore[arg-type]
            if not changed:
                changed.append(edit_by_hand(description.parent / CHORDS))

        monkeypatch.setattr(files, "ensure_unlocked", edit_then_check)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == changed[0]
        assert any(line.startswith(f"stopped at {CHORDS}: ") for line in said)

    def test_a_deleted_record_does_not_block_the_next_replace(self, tmp_path: Path) -> None:
        """When the record is gone, run_service should record the same files and replace later.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        (description.parent / "_backups" / files.RECORD_NAME).unlink()
        code_same, said = run(description, tmp_path)
        old = (description.parent / CHORDS).read_bytes()
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code_same == 0
        assert f"{CHORDS}: the same as this build" in said
        assert code == 0
        assert (description.parent / CHORDS).read_bytes() != old

    @pytest.mark.parametrize("after_a_hand_edit", [False, True])
    def test_a_second_replace_is_not_blocked_as_a_hand_edit(
        self, tmp_path: Path, after_a_hand_edit: bool
    ) -> None:
        """When the tool replaced a file itself, run_service should replace it again.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        if after_a_hand_edit:
            edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)
        first, _ = run(description, tmp_path, overwrite=True, discard=after_a_hand_edit)
        change_the_inputs(description, verse=8)

        # Act
        second, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert first == 0
        assert second == 0

    def test_a_file_the_same_by_content_is_not_recorded_so_a_later_edit_is_kept(
        self, tmp_path: Path
    ) -> None:
        """When a file differs only in bytes, run_service should not record it as its own work.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        resaved = append_trailing_bytes(description.parent / CHORDS)
        code_same, said = run(description, tmp_path)
        change_the_inputs(description)

        # Act
        code, _ = run(description, tmp_path, overwrite=True)

        # Assert
        assert code_same == 0
        assert f"{CHORDS}: the same as this build" in said
        assert code == 1
        assert (description.parent / CHORDS).read_bytes() == resaved

    def test_a_write_that_fails_says_where_it_stopped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a replace fails, run_service should name the file it stopped at and return 1.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)

        def refuse(target: Path, data: bytes, **options: object) -> Path | None:
            raise files.WriteError("lorem refused")

        monkeypatch.setattr(files, "replace_with_backup", refuse)

        # Act
        code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert f"stopped at {CHORDS}: lorem refused" in said

    def test_a_record_that_cannot_be_saved_is_said_and_a_rerun_finishes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the record fails after a write, run_service should say so; running again finishes.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        def refuse(target: Path, data: bytes) -> None:
            raise files.WriteError("lorem refused")

        with monkeypatch.context() as patched:
            patched.setattr(files, "record_written", refuse)

            # Act
            first, said = run(description, tmp_path)
        lyrics_after_first = (description.parent / LYRICS).exists()
        second, _ = run(description, tmp_path)

        # Assert
        assert first == 1
        assert f"wrote {CHORDS}, but could not record it: lorem refused" in said
        assert (description.parent / CHORDS).is_file()
        assert not lyrics_after_first
        assert second == 0
        assert (description.parent / LYRICS).is_file()
        assert files.judge_written(description.parent / CHORDS) is files.Written.UNCHANGED

    def test_a_read_only_file_stops_the_run_before_any_file_is_replaced(
        self, tmp_path: Path
    ) -> None:
        """When the second of two stale files is Read-only, run_service should write nothing.

        The first file must not be replaced and then the run stop at the second: the folder
        would hold a new chords file beside an old lyrics file (spec section 4.3).

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        chords, lyrics = description.parent / CHORDS, description.parent / LYRICS
        before = (chords.read_bytes(), lyrics.read_bytes())
        backups = backups_in(description)

        # Act
        with read_only(lyrics):
            code, said = run(description, tmp_path, overwrite=True)

        # Assert
        assert code == 1
        assert (chords.read_bytes(), lyrics.read_bytes()) == before
        assert backups_in(description) == backups
        assert any(LYRICS in line and "read-only" in line for line in said)
        assert said[-1] == "nothing was written"

    def test_a_read_only_file_is_reported_by_the_flag_rule_first_without_overwrite(
        self, tmp_path: Path
    ) -> None:
        """When a stale file is Read-only and --overwrite is not given, the stop asks for it.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)

        # Act
        with read_only(description.parent / LYRICS):
            code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert any("--overwrite" in line for line in said)
        assert not any("read-only" in line for line in said)

    def test_a_folder_that_cannot_be_listed_stops_the_run_without_a_traceback(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the lock check cannot list the folder, run_service should write nothing.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        real_iterdir = Path.iterdir

        def unreadable(self: Path) -> Iterator[Path]:
            if self == description.parent:
                raise PermissionError("lorem folder gone")
            return real_iterdir(self)

        monkeypatch.setattr(Path, "iterdir", unreadable)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert not (description.parent / CHORDS).exists()
        assert any("lorem folder gone" in line for line in said)
        assert said[-1] == "nothing was written"

    def test_a_folder_that_stops_listing_mid_run_says_what_was_written(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When listing fails during the writes, run_service should stop and say what was done.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        real = files.ensure_unlocked
        calls: list[object] = []

        def fails_on_the_third_call(targets: object) -> None:
            calls.append(targets)
            if len(calls) == 3:
                raise OSError("lorem folder gone")
            real(targets)  # type: ignore[arg-type]

        monkeypatch.setattr(files, "ensure_unlocked", fails_on_the_third_call)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert (description.parent / CHORDS).is_file()
        assert f"stopped at {LYRICS}: lorem folder gone" in said
        assert said[-1] == f"already written in this run: {CHORDS}"

    def test_a_run_that_cannot_count_pages_says_so(self, tmp_path: Path) -> None:
        """When no engine gives a page count, run_service should say so for each Word file.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code, said = run(description, tmp_path, count_pages=lambda docx: None)

        # Assert
        assert code == 0
        expected = "no page count (OnlyOffice and LibreOffice gave none)"
        assert [line for line in said if "no page count" in line] == [
            f"{CHORDS}: {expected}",
            f"{LYRICS}: {expected}",
        ]

    def test_a_stop_names_each_file_and_prints_a_legend_and_differences(
        self, tmp_path: Path
    ) -> None:
        """When two files stop a run, run_service should name both and give each a legend.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        change_the_inputs(description)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        assert sum(line.startswith(f"{CHORDS}: ") for line in said) == 1
        assert sum(line.startswith(f"{LYRICS}: ") for line in said) == 1
        legends = [line for line in said if "in your file only" in line]
        assert len(legends) == 2
        assert all(line.startswith("    ") for line in legends)
        assert len([line for line in said if line.startswith("    ")]) > len(legends)

    def test_more_than_twelve_difference_lines_are_capped_and_counted(self, tmp_path: Path) -> None:
        """When a file differs in many lines, run_service should print twelve and count the rest.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        built = from_bytes((description.parent / CHORDS).read_bytes())
        many = built
        for number in range(20):
            many = with_an_edit(many, f"Lorem edited {number}")
        (description.parent / CHORDS).write_bytes(to_bytes(many))

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        indented = [line for line in said if line.startswith("    ")]
        assert len(indented) == 1 + 12 + 1
        counted = re.fullmatch(r"    and (\d+) more", indented[-1])
        assert counted is not None
        assert int(counted.group(1)) >= 8

    def test_a_file_the_same_by_content_but_holding_more_is_not_called_untouched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a same file holds what the comparison cannot see, run_service should say so.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        append_trailing_bytes(description.parent / CHORDS)
        real = from_bytes

        def with_a_picture(data: bytes, name: str = "document") -> Document:
            return replace(real(data, name), left_behind={"pictures": 1})

        monkeypatch.setattr(service_module, "from_bytes", with_a_picture)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert any(
            line.startswith(f"{CHORDS}: the same as this build, but") and "pictures" in line
            for line in said
        )

    def test_page_counts_are_said_for_each_word_file_and_not_for_a_shortcut(
        self, tmp_path: Path
    ) -> None:
        """When counting works, run_service should say one count per Word file after writing.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code, said = run(description, tmp_path, count_pages=lambda docx: "2 pages in OnlyOffice")

        # Assert
        assert code == 0
        counted = [line for line in said if line.endswith(": 2 pages in OnlyOffice")]
        assert sorted(line.split(":")[0] for line in counted) == sorted([CHORDS, LYRICS])

    def test_says_which_hymnal_it_used_and_where_that_came_from(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a run starts, run_service should first say the hymnal and the choice's source.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        (description.parent.parent / "service-defaults.txt").write_text(
            "hymnal: TWC\n", encoding="utf-8"
        )
        monkeypatch.setattr("songsheets.service.hymnal.find_defaults", REAL_FIND_DEFAULTS)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert said[0].startswith("hymnal: TWC (")
        assert "service-defaults.txt" in said[0]

    def test_with_nothing_set_it_says_none(self, tmp_path: Path) -> None:
        """When no hymnal is set anywhere, run_service should say none and why.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert said[0] == "hymnal: none (no hymnal is set)"

    def test_both_flags_together_stop_the_command(self, tmp_path: Path) -> None:
        """When --hymnal and --no-hymnal are both given, run_service should raise CommandError.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act & Assert
        with pytest.raises(CommandError, match="cannot both be given"):
            run_service(
                description,
                tmp_path / "Songs",
                overwrite=False,
                discard_edits=False,
                echo=lambda line: None,
                warn=lambda line: None,
                count_pages=lambda docx: None,
                hymnal="TWC",
                no_hymnal=True,
            )


WIDE_LINE = "Lorem ipsum dolor sit amet " * 14
WIDE_BODY = ("{key: G}", "{start_of_verse: Verse 1}", f"[G]{WIDE_LINE}", "{end_of_verse}")
"""A song body with a line far wider than its column, which a chart notes and does not cut."""
LAYOUT = "check the layout:"


def with_a_wide_line(root: Path) -> Path:
    """Make the Lorem service whose first song has a line wider than its column."""
    description = make_service(root)
    write_source(root / "Songs" / FIRST_SONG, title="Lorem Title One", body=WIDE_BODY)
    return description


class TestRunServiceLayoutNotes:
    """Tests of where `service` prints the notes about a line wider than its column."""

    def test_they_come_last_under_a_heading_when_the_run_writes(self, tmp_path: Path) -> None:
        """When a song has a layout note, run_service should print it after every other note.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = with_a_wide_line(tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        heading = said.index(LAYOUT)
        layout = said[heading + 1]
        assert layout.startswith("  song 1, ")
        assert layout.endswith("wider than the column and is not cut")
        assert said.count(LAYOUT) == 1
        notes = [i for i, line in enumerate(said) if line.startswith("note: ")]
        assert notes
        assert max(notes) < heading
        assert not any(line.startswith("note: ") and "wider than" in line for line in said)

    def test_they_come_last_when_the_run_stops(self, tmp_path: Path) -> None:
        """When the run stops, run_service should print the layout notes before the stop.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = with_a_wide_line(tmp_path)
        run(description, tmp_path)
        (description.parent / CHORDS).write_bytes(b"not a Word file")

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 1
        heading = said.index(LAYOUT)
        notes = [i for i, line in enumerate(said) if line.startswith("note: ")]
        assert max(notes) < heading
        assert said[-1] == "nothing was written"
        assert sum("wider than" in line for line in said) == 1

    def test_they_come_again_when_every_file_is_already_the_same(self, tmp_path: Path) -> None:
        """When a rerun finds every file the same, run_service should still print the layout notes.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = with_a_wide_line(tmp_path)
        run(description, tmp_path)

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        assert not any(line.startswith("wrote ") for line in said)
        assert any("the same as this build" in line for line in said)
        heading = said.index(LAYOUT)
        assert said[heading + 1].endswith("wider than the column and is not cut")
        assert sum("wider than" in line for line in said) == 1

    def test_a_heading_wider_than_its_column_is_printed_under_the_heading(
        self, tmp_path: Path
    ) -> None:
        """When a reading heading cannot be shortened, run_service should print its layout note.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        reference = "Lorem 1:2; Lorem 3:4; Lorem 5:6; Lorem 7:8; Lorem 9:10; Lorem 11:12"
        description = make_service(
            tmp_path,
            lines=[
                "date: 2026-01-04",
                "",
                f"item Responsive Reading | reading {reference} NIV | text: Lorem ipsum.",
                f"song {FIRST_SONG} | key G",
            ],
        )

        # Act
        code, said = run(description, tmp_path)

        # Assert
        assert code == 0
        heading = said.index(LAYOUT)
        assert said[heading + 1].endswith("; check the layout")
        assert "reading heading wider than its column" in said[heading + 1]

    def test_no_heading_when_there_is_none(self, tmp_path: Path) -> None:
        """When no line is too wide, run_service should print no layout heading.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert LAYOUT not in said


class TestJudge:
    def test_a_missing_file_is_missing(self, tmp_path: Path) -> None:
        """When the target is not there, judge should say MISSING.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.MISSING

    def test_a_file_with_the_builds_bytes_is_the_same(self, tmp_path: Path) -> None:
        """When the file holds exactly the build's bytes, judge should say SAME.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.SAME
        assert judged.differences == ()

    def test_a_file_with_the_builds_content_and_other_bytes_is_the_same(
        self, tmp_path: Path
    ) -> None:
        """When only the bytes differ, judge should say SAME.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        append_trailing_bytes(description.parent / CHORDS)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.SAME

    def test_an_older_build_is_stale(self, tmp_path: Path) -> None:
        """When the file is what a run wrote but the inputs changed, judge should say STALE.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.STALE
        assert judged.compared
        assert judged.differences

    def test_what_the_comparison_cannot_see_is_named(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file that differs holds a page header, judge should name it first.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        planned = plan_service(description, tmp_path / "Songs").files[0]
        monkeypatch.setattr(
            service_module,
            "from_bytes",
            lambda data, name: replace(from_bytes(data, name), left_behind={"headers": 1}),
        )

        # Act
        judged = judge(planned)

        # Assert
        assert "(1 headers), which a replace would lose" in judged.differences[0]
        assert len(judged.differences) > 1

    def test_a_stale_read_only_file_says_why_a_replace_would_be_refused(
        self, tmp_path: Path
    ) -> None:
        """When a file to replace is Read-only, judge should keep its state and give the reason.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        change_the_inputs(description)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        with read_only(planned.target):
            judged = judge(planned)

        # Assert
        assert judged.state is State.STALE
        assert judged.refused is not None
        assert "read-only" in judged.refused

    @pytest.mark.parametrize("state", [State.STALE, State.EDITED, State.ELSEWHERE])
    def test_a_replaceable_judgment_without_its_bytes_is_refused(
        self, tmp_path: Path, state: State
    ) -> None:
        """When a replaceable Judged has no ``existing`` bytes, constructing it should fail.

        Without them the replace could not refuse a file that changed after it was judged.

        Function under test: :class:`songsheets.commands.service.Judged`
        """
        # Arrange
        planned = Planned(tmp_path / "lorem.docx", b"", None)

        # Act & Assert
        with pytest.raises(ValueError, match="needs its bytes"):
            Judged(planned, state)

    def test_a_readable_file_that_was_edited_is_hand_edited(self, tmp_path: Path) -> None:
        """When a recorded file was changed after it was written, judge should say EDITED.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        run(description, tmp_path)
        edit_by_hand(description.parent / CHORDS)
        planned = plan_service(description, tmp_path / "Songs").files[0]

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.EDITED
        assert judged.compared
        assert judged.differences

    def test_a_file_that_is_not_a_word_file_is_hand_edited(self, tmp_path: Path) -> None:
        """When the existing file cannot be read as a Word file, judge should say EDITED.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]
        planned.target.write_bytes(b"not a word file")

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.EDITED
        assert judged.differences
        assert not judged.compared

    def test_a_file_that_cannot_be_read_is_unreadable_not_an_error(self, tmp_path: Path) -> None:
        """When the disk refuses to read the target, judge should say UNREADABLE, not raise.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        planned = plan_service(description, tmp_path / "Songs").files[0]
        planned.target.mkdir()

        # Act
        judged = judge(planned)

        # Assert
        assert judged.state is State.UNREADABLE
        assert "cannot be read" in judged.differences[0]

    def test_a_shortcut_is_missing_the_same_or_elsewhere(self, tmp_path: Path) -> None:
        """When a shortcut is absent, right or wrong, judge should say MISSING, SAME or ELSEWHERE.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        missing = judge(shortcut).state
        shortcut.target.write_bytes(shortcut.data)
        same = judge(shortcut).state
        point_elsewhere(shortcut, tmp_path)

        # Act
        elsewhere = judge(shortcut)

        # Assert
        assert (missing, same, elsewhere.state) == (State.MISSING, State.SAME, State.ELSEWHERE)
        assert elsewhere.differences[0].startswith("it points at ")

    def test_a_folder_where_a_shortcut_belongs_is_unreadable_not_an_error(
        self, tmp_path: Path
    ) -> None:
        """When a folder sits where a shortcut belongs, judge should say UNREADABLE, not raise.

        Function under test: :func:`songsheets.commands.service.judge`
        """
        # Arrange
        description = make_service(tmp_path)
        shortcut = a_shortcut(description, tmp_path)
        shortcut.target.mkdir()

        # Act
        judged = judge(shortcut)

        # Assert
        assert judged.state is State.UNREADABLE


class TestPageCounts:
    @staticmethod
    def engines(
        monkeypatch: pytest.MonkeyPatch,
        *,
        only: int | Exception,
        libre: int | Exception,
    ) -> None:
        """Make each engine give a page count, or raise the exception it is given."""

        def convert(docx: Path, out_dir: Path, extension: str, **options: object) -> Path:
            if isinstance(libre, Exception):
                raise libre
            return out_dir / "libre.pdf"

        def onlyoffice(docx: Path, out_dir: Path, **options: object) -> Path:
            if isinstance(only, Exception):
                raise only
            return out_dir / "only.pdf"

        def count(pdf: Path) -> int:
            wanted = only if pdf.name == "only.pdf" else libre
            assert isinstance(wanted, int)
            return wanted

        monkeypatch.setattr(render, "convert", convert)
        monkeypatch.setattr(render, "onlyoffice_to_pdf", onlyoffice)
        monkeypatch.setattr(render, "page_count", count)

    @staticmethod
    def missing() -> render.ProgramMissingError:
        """Return the error a program that is not installed gives."""
        return render.ProgramMissingError("Lorem", ["nowhere"], "Install it.")

    def test_two_engines_that_agree_give_one_count(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice and LibreOffice agree, page_counts should give OnlyOffice's count.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=2, libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted == "2 pages in OnlyOffice"

    def test_two_engines_that_disagree_give_both_counts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the engines disagree, page_counts should give both counts.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=3, libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted == "3 pages in OnlyOffice (2 in LibreOffice)"

    def test_without_onlyoffice_the_count_is_libreoffices_with_a_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When OnlyOffice is missing, page_counts should give LibreOffice's count and say so.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=self.missing(), libre=2)

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted is not None
        assert counted.startswith("2 pages in LibreOffice")
        assert "OnlyOffice" in counted

    def test_with_neither_engine_there_is_no_count(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When both engines fail, page_counts should give None, not raise.

        Function under test: :func:`songsheets.commands.service.page_counts`
        """
        # Arrange
        self.engines(monkeypatch, only=self.missing(), libre=OSError("lorem"))

        # Act
        counted = page_counts(tmp_path / "lorem.docx")

        # Assert
        assert counted is None


class TestMain:
    def test_the_service_command_is_registered(self) -> None:
        """When the command list is read, it should hold the service command.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Arrange / Act
        names = [command.name for command in cli.COMMANDS]

        # Assert
        assert "service" in names

    def test_discard_edits_alone_is_refused(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When --discard-edits is given without --overwrite, main should refuse with status 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)

        # Act
        code = cli.main(["service", str(description), "--discard-edits"])

        # Assert
        assert code == 1
        assert "sheets service: --discard-edits needs --overwrite" in capsys.readouterr().err

    def test_an_unset_songs_folder_is_refused(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When the Songs folder variable is unset, main should refuse and name the variable.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = cli.main(["service", str(description)])

        # Assert
        assert code == 1
        error = capsys.readouterr().err
        assert error.startswith("sheets service: ")
        assert SONGS_ENV in error

    def test_the_hymnal_flag_is_said_first_and_a_run_writes_the_files(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --hymnal TWC is given, main should say the hymnal first and then write.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        # Act
        code = cli.main(["service", str(description), "--hymnal", "TWC"])

        # Assert
        assert code == 0
        assert capsys.readouterr().out.splitlines()[0] == "hymnal: TWC (--hymnal)"
        assert (description.parent / CHORDS).is_file()


class TestRunServiceTwoHymnals:
    """Tests of :func:`songsheets.commands.service.run_service`: the hymnal line for a list."""

    def test_the_description_lists_the_hymnals_in_the_first_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the description lists two hymnals, run_service should say both, then the source.

        Function under test: :func:`songsheets.commands.service.run_service`
        """
        # Arrange
        description = make_service(tmp_path)
        text = description.read_text(encoding="utf-8").replace("hymnal 133", "hymnal TWC 133")
        description.write_text(text.replace("\n\n", "\nhymnal: TWC, GSC\n\n", 1), encoding="utf-8")
        (tmp_path / "service-defaults.txt").write_text("hymnal-acronym: GSC GS\n", encoding="utf-8")
        monkeypatch.setattr("songsheets.service.hymnal.find_defaults", REAL_FIND_DEFAULTS)

        # Act
        _, said = run(description, tmp_path)

        # Assert
        assert said[0] == "hymnal: TWC, GS (the service description)"

    def test_the_hymnal_flag_takes_a_list(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When --hymnal TWC,GSC is given, main should say the list and the flag as its source.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        description = make_service(tmp_path)
        text = description.read_text(encoding="utf-8").replace("hymnal 133", "hymnal TWC 133")
        description.write_text(text, encoding="utf-8")
        (tmp_path / "service-defaults.txt").write_text("hymnal-acronym: GSC GS\n", encoding="utf-8")
        monkeypatch.setattr("songsheets.service.hymnal.find_defaults", REAL_FIND_DEFAULTS)
        monkeypatch.setenv(SONGS_ENV, str(tmp_path / "Songs"))
        monkeypatch.setattr(service_module, "page_counts", lambda docx: None)

        # Act
        code = cli.main(["service", str(description), "--hymnal", "TWC,GSC"])

        # Assert
        assert code == 0
        assert capsys.readouterr().out.splitlines()[0] == "hymnal: TWC, GS (--hymnal)"

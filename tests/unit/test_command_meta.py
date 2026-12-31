"""Unit tests for `sheets meta` (`sheets meta` spec; parent spec 12.4)."""

from __future__ import annotations

import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from songsheets import files
from songsheets.chordpro import read
from songsheets.cli import COMMANDS, main
from songsheets.commands import CommandError
from songsheets.commands.meta import Details, Edit, plan_edits, read_details, run_meta
from songsheets.files import lock_path
from songsheets.profile import SONGS_ENV
from songsheets.service.hymnal import Hymnal, song_number
from tests.service_tree import make_songs_tree, write_source


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return a fresh Lorem Ipsum Songs folder."""
    return make_songs_tree(tmp_path)


def write_text(path: Path, text: str) -> Path:
    """Write ``text`` to ``path`` as UTF-8 bytes, exactly as given; return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def shown(edits: list[Edit]) -> list[tuple[str, str]]:
    """Return each edit's shown path and role."""
    return [(edit.shown, edit.role) for edit in edits]


class TestReadDetails:
    """Tests of :func:`songsheets.commands.meta.read_details`."""

    def test_no_option_is_refused(self) -> None:
        """When no option is given, read_details should name the three options.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"give at least one of --ccli, --copyright, --composer and --hymnal",
        ):
            read_details(None, None, None)

    @pytest.mark.parametrize("value", ["#1234", "12 34", "CCLI Song # 1234", ""])
    def test_a_ccli_that_is_not_digits_is_refused(self, value: str) -> None:
        """When --ccli is not digits alone, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="digits only"):
            read_details(value, None, None)

    @pytest.mark.parametrize("value", ["© 2001 Lorem", "(c) 2001 Lorem", "(C)2001 Lorem"])
    def test_a_leading_copyright_sign_is_left_off_with_a_note(self, value: str) -> None:
        """When --copyright starts with a copyright sign, read_details should drop it and say so.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details(None, value, None)

        # Assert
        assert details == Details(
            changes={"copyright": "2001 Lorem"},
            notes=("the copyright sign was left off --copyright; the build adds it",),
        )

    def test_a_pasted_ccli_line_is_refused(self) -> None:
        """When --copyright holds CCLI, read_details should ask for the parts.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="holds 'CCLI'"):
            read_details(None, "Lorem ccli License # 1", None)

    @pytest.mark.parametrize("value", ["", "©", " "])
    def test_an_empty_value_is_refused(self, value: str) -> None:
        """When --composer or --copyright is empty after the sign, read_details should refuse.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="is empty; meta never removes a line"):
            read_details(None, value, None)

    def test_a_value_that_would_not_read_back_is_refused(self) -> None:
        """When --composer has a trailing space, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="--composer"):
            read_details(None, None, "Lorem ")

    @pytest.mark.parametrize("value", ["", "Lorem } Ipsum"])
    def test_a_composer_that_is_empty_or_holds_a_brace_is_refused(self, value: str) -> None:
        """When --composer is empty or holds a bare }, read_details should name --composer.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="--composer"):
            read_details(None, None, value)

    def test_the_values_given_are_kept_in_house_order(self) -> None:
        """When all three are given, read_details should key them composer, copyright, ccli.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details("1234567", "2001 Lorem", "Ipsum Dolor")

        # Assert
        assert list(details.changes.items()) == [
            ("composer", "Ipsum Dolor"),
            ("copyright", "2001 Lorem"),
            ("ccli", "1234567"),
        ]
        assert details.notes == ()


class TestPlanEdits:
    """Tests of :func:`songsheets.commands.meta.plan_edits`."""

    def test_the_source_first_then_arrangements_and_others(self, songs: Path) -> None:
        """When a folder holds a source, two arrangements and a stray copy, plan_edits sorts them.

        It adds a missing line to the source only, and changes the arrangements that hold the
        line. The source comes first, then the rest in ``source_files`` order, which on Windows
        ignores letter case (``blues.cho`` sorts before ``Dolor Sit 2.cho``).

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        arranged = "{title: Dolor}\n{copyright: Old}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        write_text(folder / "Lorem version" / "lorem.cho", "{title: Dolor}\n{x_arrangement: l}\n")
        write_text(folder / "Dolor Sit 2.cho", "{title: Dolor}\n")

        # Act
        edits = plan_edits(folder, {"copyright": "New"}, None)

        # Assert
        assert shown(edits) == [
            ("Dolor Sit.cho", "source"),
            ("blues.cho", "arrangement"),
            ("Dolor Sit 2.cho", "other"),
            ("Lorem version/lorem.cho", "arrangement"),
        ]
        source, blues, other, lorem = edits
        assert source.result is not None and source.result.added == ("copyright",)
        assert other.result is None and other.new == other.old
        assert blues.new == b"{title: Dolor}\n{copyright: New}\n{x_arrangement: blues}\n"
        assert lorem.result is not None and lorem.result.missing == ("copyright",)
        assert lorem.new == lorem.old

    def test_with_arrangement_only_that_file_and_a_missing_line_is_added(self, songs: Path) -> None:
        """When --arrangement is given, plan_edits should edit only that file, adding a line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n")

        # Act
        edits = plan_edits(folder, {"ccli": "5"}, "Blues")

        # Assert
        assert shown(edits) == [("blues.cho", "arrangement")]
        assert edits[0].new == b"{title: Dolor}\n{meta: ccli 5}\n{x_arrangement: blues}\n"

    def test_a_folder_with_no_source_is_refused(self, songs: Path) -> None:
        """When the song folder has no source, plan_edits should say to import one first.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem.cho").unlink()

        # Act / Assert
        with pytest.raises(CommandError, match="Lorem: no song source; import one first"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_an_unknown_arrangement_is_refused(self, songs: Path) -> None:
        """When no file holds the arrangement, plan_edits should list those found.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")

        # Act / Assert
        with pytest.raises(CommandError, match="arrangements found: blues"):
            plan_edits(folder, {"ccli": "5"}, "jazz")

    @pytest.mark.parametrize("arrangement", [None, "blues"])
    def test_a_source_holding_an_arrangement_is_refused(
        self, songs: Path, arrangement: str | None
    ) -> None:
        """When the song's own source holds {x_arrangement}, plan_edits should refuse it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Lorem"
        write_text(folder / "Lorem.cho", "{title: Lorem}\n{x_arrangement: blues}\n")

        # Act / Assert
        with pytest.raises(CommandError, match="own source may not hold"):
            plan_edits(folder, {"ccli": "5"}, arrangement)

    def test_two_files_with_one_arrangement_name_are_refused(self, songs: Path) -> None:
        """When two files hold the same arrangement name, plan_edits should name both.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")
        write_source(folder / "Lorem version", "other", "Blues")

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"two files hold the arrangement 'Blues': blues\.cho; Lorem version/other\.cho",
        ):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_is_not_utf8_is_refused(self, songs: Path) -> None:
        """When a .cho is not UTF-8, plan_edits should name it.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        (folder / "stray.cho").write_bytes(b"{title: L\xf6rem}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: not UTF-8 text"):
            plan_edits(folder, {"ccli": "5"}, None)

    def test_a_file_that_does_not_read_is_refused(self, songs: Path) -> None:
        """When a .cho is not a song source, plan_edits should name it and the line.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "stray.cho", "{title: Lorem}\n{start_of_verse}\n")

        # Act / Assert
        with pytest.raises(CommandError, match=r"stray\.cho: line 2"):
            plan_edits(folder, {"ccli": "5"}, None)


@contextmanager
def read_only(path: Path) -> Iterator[None]:
    """Make ``path`` Read-only for the block, then writable again."""
    path.chmod(stat.S_IREAD)
    try:
        yield
    finally:
        path.chmod(stat.S_IWRITE)


def run(
    songs: Path, details: Details, song: str = "Dolor Sit", arrangement: str | None = None
) -> tuple[int, list[str], list[str]]:
    """Run meta on ``song``; return the status, the result lines and the notes."""
    said: list[str] = []
    notes: list[str] = []
    code = run_meta(songs, song, arrangement, details, echo=said.append, warn=notes.append)
    return code, said, notes


def ccli(number: str) -> Details:
    """Return the details for ``--ccli number`` alone."""
    return read_details(number, None, None)


def backups(folder: Path) -> list[str]:
    """Return the names in ``folder``'s ``_backups``, or none when it is not there."""
    place = folder / "_backups"
    return sorted(path.name for path in place.iterdir()) if place.is_dir() else []


class TestRunMeta:
    """Tests of :func:`songsheets.commands.meta.run_meta`."""

    def test_ccli_alone_changes_one_line_after_a_backup(self, songs: Path) -> None:
        """When --ccli is given, run_meta should back the source up and change that one line.

        A byte order mark and CRLF endings are kept (parent 12.4, `meta --ccli` alone).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        old = chr(0xFEFF) + "{title: Dolor}\r\n# kept\r\n{meta: ccli 7654321}\r\n{key: G}\r\n"
        source = write_text(folder / "Dolor Sit.cho", old)

        # Act
        code, said, notes = run(songs, ccli("1234567"))

        # Assert
        assert code == 0
        assert source.read_bytes() == old.replace("7654321", "1234567").encode("utf-8")
        [backup] = backups(folder)
        assert (folder / "_backups" / backup).read_bytes() == old.encode("utf-8")
        assert said == [f"changed  Dolor Sit.cho: ccli changed (backup _backups/{backup})"]
        assert notes == ["the Word sheets are unchanged; build them again to get the new line"]

    def test_built_charts_are_not_touched(self, songs: Path) -> None:
        """When the folder holds built charts, run_meta should leave their bytes alone.

        Parent 12.4, `meta` for one song with two built charts.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        charts = [folder / "Dolor Sit - G.docx", folder / "Dolor Sit - #.docx"]
        for chart in charts:
            chart.write_bytes(b"lorem chart")

        # Act
        code, _, _ = run(songs, read_details("5", "2001 Lorem", "Ipsum"))

        # Assert
        assert code == 0
        assert [chart.read_bytes() for chart in charts] == [b"lorem chart", b"lorem chart"]
        assert "{meta: ccli 5}" in (folder / "Dolor Sit.cho").read_text(encoding="utf-8")

    def test_the_same_value_writes_nothing_and_makes_no_backup(self, songs: Path) -> None:
        """When the source already holds the number, run_meta should write nothing (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 5}\n")

        # Act
        code, said, notes = run(songs, ccli("5"))

        # Assert
        assert code == 0
        assert said == ["same     Dolor Sit.cho", "nothing changed"]
        assert notes == []
        assert backups(folder) == []

    def test_arrangements_with_and_without_the_option(self, songs: Path) -> None:
        """When a source and an arrangement both hold {copyright}, run_meta should change both.

        Each gets its own backup, the arrangement's in its version subfolder's ``_backups``.
        With --arrangement, only the arrangement changes (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        version = folder / "Lorem version"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{copyright: Old}\n")
        blues = write_text(
            version / "blues.cho", "{title: Dolor}\n{copyright: Old}\n{x_arrangement: blues}\n"
        )

        # Act
        code, said, _ = run(songs, read_details(None, "Mid", None))
        only, said_only, _ = run(songs, read_details(None, "New", None), arrangement="blues")

        # Assert
        assert (code, only) == (0, 0)
        assert said[1].startswith("changed  Lorem version/blues.cho: copyright changed (backup ")
        assert len(backups(folder)) == 1
        assert "{copyright: Mid}" in (folder / "Dolor Sit.cho").read_text(encoding="utf-8")
        assert "{copyright: New}" in blues.read_text(encoding="utf-8")
        assert len(backups(version)) == 2
        assert len(said_only) == 1

    def test_arrangement_lines_are_never_added_and_others_are_listed(self, songs: Path) -> None:
        """When an arrangement lacks a field and another holds none, run_meta should say so.

        A stray .cho is listed as skipped. The lines come in ``source_files`` order, which on
        Windows ignores letter case: blues, Dolor Sit 2, jazz.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        write_text(folder / "blues.cho", arranged)
        write_text(folder / "jazz.cho", "{title: Dolor}\n{x_arrangement: jazz}\n")
        write_text(folder / "Dolor Sit 2.cho", "{title: Dolor}\n")

        # Act
        code, said, _ = run(songs, read_details("2", "Lorem", None))

        # Assert
        assert code == 0
        assert said[0].startswith("changed  Dolor Sit.cho: copyright added, ccli changed (backup ")
        assert said[1].startswith(
            "changed  blues.cho: ccli changed; copyright not added, an arrangement keeps the "
            "lines it has (backup "
        )
        assert said[2] == "skipped  Dolor Sit 2.cho: not the song source or an arrangement"
        assert said[3] == "left     jazz.cho: holds none of copyright, ccli"

    def test_a_copyright_sign_note_is_given(self, songs: Path) -> None:
        """When the copyright had a sign, run_meta should pass the note on before the rest.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Act
        code, _, notes = run(songs, read_details(None, "© Lorem", None))

        # Assert
        assert code == 0
        assert notes[0] == "the copyright sign was left off --copyright; the build adds it"

    def test_a_folder_with_no_source_writes_nothing(self, songs: Path) -> None:
        """When the song has no source, run_meta should refuse (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        (songs / "Dolor Sit" / "Dolor Sit.cho").unlink()

        # Act / Assert
        with pytest.raises(CommandError, match="no song source; import one first"):
            run(songs, ccli("5"))
        assert backups(songs / "Dolor Sit") == []

    def test_an_unknown_song_is_refused(self, songs: Path) -> None:
        """When no song folder has the name, run_meta should say so.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Act / Assert
        with pytest.raises(CommandError, match="no such song"):
            run(songs, ccli("5"), song="Nemo")

    def test_a_read_only_arrangement_stops_the_run_before_any_write(self, songs: Path) -> None:
        """When one arrangement is Read-only, run_meta should change no file at all.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        blues = write_text(
            folder / "blues.cho", "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        )

        # Act / Assert
        with (
            read_only(blues),
            pytest.raises(
                CommandError, match=r"^blues\.cho is read-only, so nothing was written; clear"
            ),
        ):
            run(songs, ccli("2"))
        assert "{meta: ccli 1}" in source.read_text(encoding="utf-8")
        assert backups(folder) == []

    def test_a_lock_file_stops_the_run_before_any_write(self, songs: Path) -> None:
        """When a lock file sits beside the source, run_meta should write nothing.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        source = songs / "Dolor Sit" / "Dolor Sit.cho"
        lock_path(source).write_text("", encoding="utf-8")

        # Act / Assert
        with pytest.raises(CommandError, match="nothing was written"):
            run(songs, ccli("2"))
        assert "ccli" not in source.read_text(encoding="utf-8")

    def test_a_failed_final_rename_leaves_the_source_and_no_backup(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the rename keeps failing, run_meta should stop and say the file may be open.

        The source keeps its bytes and its backup is removed (parent 12.4).

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        before = (folder / "Dolor Sit.cho").read_bytes()

        def refuse(self: Path, target: Path) -> Path:
            raise PermissionError(13, "in use")

        monkeypatch.setattr(Path, "replace", refuse)
        monkeypatch.setattr(files, "_pause", lambda seconds: None)

        # Act / Assert
        with pytest.raises(CommandError, match="may be open in an editor"):
            run(songs, ccli("2"))
        assert (folder / "Dolor Sit.cho").read_bytes() == before
        assert backups(folder) == []

    def test_a_failure_part_way_names_the_files_already_changed(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second file fails, run_meta should name the first as changed.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        real = files.replace_with_backup

        def fail_on_blues(
            target: Path, data: bytes, *, expected: bytes | None = None
        ) -> Path | None:
            if target.name == "blues.cho":
                raise files.WriteError("could not replace blues.cho")
            return real(target, data, expected=expected)

        monkeypatch.setattr(files, "replace_with_backup", fail_on_blues)
        message = (
            r"^could not replace blues\.cho\. Already changed: "
            r"Dolor Sit\.cho \(backup _backups/.*\)\. The other files were not touched\.$"
        )
        said: list[str] = []
        notes: list[str] = []

        # Act / Assert
        with pytest.raises(CommandError, match=message):
            run_meta(songs, "Dolor Sit", None, ccli("2"), echo=said.append, warn=notes.append)
        assert len(said) == 1 and said[0].startswith(
            "changed  Dolor Sit.cho: ccli changed (backup "
        )
        assert notes == ["the Word sheets are unchanged; build them again to get the new line"]

    def test_a_failure_that_does_not_name_the_file_gets_its_path_in_front(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a write fails with a message that lacks the file's name, run_meta adds the path.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")

        def fail(target: Path, data: bytes, *, expected: bytes | None = None) -> Path | None:
            raise files.WriteError("the disk is full.")

        monkeypatch.setattr(files, "replace_with_backup", fail)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"^Dolor Sit\.cho: the disk is full\. The other files were not touched\.$",
        ):
            run(songs, ccli("2"))

    def test_an_interrupt_after_a_write_still_reports_what_was_changed(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the second file's write is interrupted, run_meta reports the first and re-raises.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        write_text(folder / "blues.cho", arranged)
        real = files.replace_with_backup

        def interrupt_on_blues(
            target: Path, data: bytes, *, expected: bytes | None = None
        ) -> Path | None:
            if target.name == "blues.cho":
                raise KeyboardInterrupt
            return real(target, data, expected=expected)

        monkeypatch.setattr(files, "replace_with_backup", interrupt_on_blues)
        said: list[str] = []
        notes: list[str] = []

        # Act
        with pytest.raises(KeyboardInterrupt):
            run_meta(songs, "Dolor Sit", None, ccli("2"), echo=said.append, warn=notes.append)

        # Assert
        assert len(said) == 1 and said[0].startswith(
            "changed  Dolor Sit.cho: ccli changed (backup "
        )
        assert notes == ["the Word sheets are unchanged; build them again to get the new line"]

    def test_every_lock_file_is_named_at_once(self, songs: Path) -> None:
        """When lock files sit beside two files that would change, run_meta should name both.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        arranged = "{title: Dolor}\n{meta: ccli 1}\n{x_arrangement: blues}\n"
        blues = write_text(folder / "blues.cho", arranged)
        for path in (source, blues):
            lock_path(path).write_text("", encoding="utf-8")

        # Act / Assert
        with pytest.raises(CommandError, match=r"nothing was written$") as caught:
            run(songs, ccli("2"))
        assert "Dolor Sit.cho is open" in str(caught.value)
        assert "blues.cho is open" in str(caught.value)
        assert backups(folder) == []

    def test_a_folder_that_cannot_be_listed_for_locks_stops_the_run(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the lock check raises OSError, run_meta should write nothing and say why.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n")
        before = source.read_bytes()

        def cannot_list(targets: object) -> None:
            raise OSError("access denied")

        monkeypatch.setattr(files, "ensure_unlocked", cannot_list)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"^could not look for lock files \(access denied\); nothing was written$",
        ):
            run(songs, ccli("2"))
        assert source.read_bytes() == before
        assert backups(folder) == []

    def test_an_arrangement_with_the_same_ccli_and_no_copyright_is_the_same(
        self, songs: Path
    ) -> None:
        """When an arrangement holds the ccli but lacks the copyright, run_meta says it is the same.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 5}\n{copyright: A}\n")
        arranged = "{title: Dolor}\n{meta: ccli 5}\n{x_arrangement: blues}\n"
        blues = write_text(folder / "blues.cho", arranged)

        # Act
        code, said, notes = run(songs, read_details("5", "A", None))

        # Assert
        assert code == 0
        assert said == [
            "same     Dolor Sit.cho",
            "same     blues.cho; copyright not added, an arrangement keeps the lines it has",
            "nothing changed",
        ]
        assert notes == []
        assert blues.read_text(encoding="utf-8") == arranged


class TestMain:
    """Tests of `sheets meta` through :func:`songsheets.cli.main`."""

    def test_the_meta_command_is_registered(self) -> None:
        """When the command list is read, it should hold the meta command.

        Function under test: :data:`songsheets.cli.COMMANDS`
        """
        # Act
        names = [command.name for command in COMMANDS]

        # Assert
        assert "meta" in names

    def test_no_option_is_refused_before_the_songs_folder_is_read(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no option is given and no Songs folder is set, main should name the options.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = main(["meta", "Dolor Sit"])

        # Assert
        assert code == 1
        assert "sheets meta: give at least one of" in capsys.readouterr().err

    def test_an_unset_songs_folder_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the Songs folder variable is not set, main should say so and exit with 1.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.delenv(SONGS_ENV, raising=False)

        # Act
        code = main(["meta", "Dolor Sit", "--ccli", "5"])

        # Assert
        assert code == 1
        assert "sheets meta: the Songs folder is not set" in capsys.readouterr().err

    def test_the_command_changes_the_source(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When run with --composer, main should set it and print the result line.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(songs))

        # Act
        code = main(["meta", "dolor sit", "--composer", "Lorem Ipsum"])

        # Assert
        assert code == 0
        out = capsys.readouterr().out
        assert out.startswith("changed  Dolor Sit.cho: composer added (backup _backups/")

    def test_the_hymnal_option_sets_the_number_of_that_hymnal(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When run with --hymnal, main should write the hymnal line and print the result.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(songs))

        # Act
        code = main(["meta", "dolor sit", "--hymnal", "twc 77"])

        # Assert
        assert code == 0
        assert "hymnal added" in capsys.readouterr().out
        text = (songs / "Dolor Sit" / "Dolor Sit.cho").read_text(encoding="utf-8")
        assert "{meta: hymnal TWC 77}" in text
        assert song_number(read(text), Hymnal("TWC", "TWC")) == "77"


class TestHymnalOption:
    """Tests of ``--hymnal`` in :func:`read_details`, :func:`plan_edits` and :func:`run_meta`."""

    @pytest.mark.parametrize(
        ("value", "expected"), [("TWC 77", ("TWC", "77")), ("twc 77", ("TWC", "77"))]
    )
    def test_a_code_and_a_number_are_read(self, value: str, expected: tuple[str, str]) -> None:
        """When --hymnal holds a code and digits, read_details should give the code in capitals.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details(None, None, None, value)

        # Assert
        assert details.hymnal == expected
        assert details.changes == {}

    @pytest.mark.parametrize(
        ("value", "message"),
        [
            ("77", "a hymnal code and a number"),
            ("TWC", "a hymnal code and a number"),
            ("TWC 77a", "a hymnal code and a number"),
            ("TWC 7 7", "a hymnal code and a number"),
            ("none 7", "not a hymnal code"),
            ("a/b 7", "short word"),
        ],
    )
    def test_a_value_that_is_not_a_code_and_a_number_is_refused(
        self, value: str, message: str
    ) -> None:
        """When --hymnal is not a checked code and digits, read_details should refuse it.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act / Assert
        with pytest.raises(CommandError, match=message):
            read_details(None, None, None, value)

    def test_hymnal_counts_as_an_option(self) -> None:
        """When only --hymnal is given, read_details should not ask for another option.

        Function under test: :func:`songsheets.commands.meta.read_details`
        """
        # Act
        details = read_details(None, None, None, "TWC 1")

        # Assert
        assert details.fields == ("hymnal",)

    def test_a_run_with_hymnal_alone_adds_the_line_to_the_source(self, songs: Path) -> None:
        """When only a hymnal is given, plan_edits should still edit the source.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "Dolor Sit.cho", "{title: Dolor Sit}\n")

        # Act
        [edit] = plan_edits(folder, {}, None, ("TWC", "77"))

        # Assert
        assert edit.new == b"{title: Dolor Sit}\n{meta: hymnal TWC 77}\n"

    def test_ccli_and_hymnal_in_one_run_make_one_backup(self, songs: Path) -> None:
        """When --ccli and --hymnal are both given, run_meta should write once, after one backup.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = write_text(folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: hymnal TWC 7}\n")

        # Act
        code, said, _ = run(songs, read_details("5", None, None, "twc 77"))

        # Assert
        assert code == 0
        assert source.read_bytes() == b"{title: Dolor}\n{meta: ccli 5}\n{meta: hymnal TWC 77}\n"
        [backup] = backups(folder)
        assert said == [
            f"changed  Dolor Sit.cho: ccli added, hymnal changed (backup _backups/{backup})"
        ]

    def test_an_arrangement_with_the_line_changes_and_one_without_is_left(
        self, songs: Path
    ) -> None:
        """When arrangements differ in holding the line, run_meta should change only the holder.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        holder = write_text(
            folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n{meta: hymnal TWC 7}\n"
        )
        bare = write_text(folder / "jazz.cho", "{title: Dolor}\n{x_arrangement: jazz}\n")

        # Act
        code, said, _ = run(songs, read_details(None, None, None, "TWC 77"))

        # Assert
        assert code == 0
        assert holder.read_bytes().endswith(b"{meta: hymnal TWC 77}\n")
        assert bare.read_bytes() == b"{title: Dolor}\n{x_arrangement: jazz}\n"
        assert "left     jazz.cho: holds none of hymnal" in said

    def test_the_result_is_read_by_song_number(self, songs: Path) -> None:
        """When the hymnal is set, song_number should read the number back.

        Function under test: :func:`songsheets.service.hymnal.song_number`
        """
        # Arrange
        source = songs / "Dolor Sit" / "Dolor Sit.cho"

        # Act
        run(songs, read_details(None, None, None, "TWC 77"))

        # Assert
        assert song_number(read(source.read_text(encoding="utf-8")), Hymnal("TWC", "TWC")) == "77"

    def test_a_refused_file_means_nothing_is_written(self, songs: Path) -> None:
        """When an arrangement has two lines for the code, run_meta should write nothing.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = folder / "Dolor Sit.cho"
        old = source.read_bytes()
        write_text(
            folder / "blues.cho",
            "{title: Dolor}\n{x_arrangement: blues}\n{meta: hymnal TWC 7}\n{meta: hymnal TWC 8}\n",
        )

        # Act / Assert
        with pytest.raises(CommandError, match=r"blues\.cho: a second"):
            run(songs, read_details(None, None, None, "TWC 77"))
        assert source.read_bytes() == old
        assert backups(folder) == []

    def test_hymnal_with_arrangement_changes_only_that_file(self, songs: Path) -> None:
        """When --hymnal and --arrangement are given, plan_edits should add the line there only.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n")

        # Act
        edits = plan_edits(folder, {}, "blues", ("TWC", "77"))

        # Assert
        [edit] = edits
        assert edit.new == b"{title: Dolor}\n{x_arrangement: blues}\n{meta: hymnal TWC 77}\n"

    def test_changed_and_missing_fields_of_both_halves_are_reported(self, songs: Path) -> None:
        """When ccli changes and hymnal is added or missing, plan_edits should report each.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(
            folder / "Dolor Sit.cho", "{title: Dolor}\n{meta: ccli 1}\n{meta: hymnal TWC 7}\n"
        )
        write_text(folder / "blues.cho", "{title: Dolor}\n{x_arrangement: blues}\n{meta: ccli 5}\n")

        # Act
        source, blues = plan_edits(folder, {"ccli": "5"}, None, ("TWC", "77"))

        # Assert
        assert source.result is not None
        assert source.result.changed == ("ccli", "hymnal")
        assert blues.result is not None
        assert blues.result.missing == ("hymnal",)

    def test_an_arrangement_that_holds_the_same_number_is_the_same(self, songs: Path) -> None:
        """When an arrangement already holds the hymnal number, run_meta should say it is the same.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_text(
            folder / "blues.cho",
            "{title: Dolor}\n{x_arrangement: blues}\n{meta: hymnal TWC 77}\n",
        )

        # Act
        _, said, _ = run(songs, read_details(None, None, None, "TWC 77"))

        # Assert
        assert "same     blues.cho" in said

    def test_a_refusal_in_the_ccli_half_writes_nothing(self, songs: Path) -> None:
        """When a file is refused, run_meta should write nothing, though --hymnal is good.

        Function under test: :func:`songsheets.commands.meta.run_meta`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        source = folder / "Dolor Sit.cho"
        old = source.read_bytes()
        write_text(
            folder / "blues.cho",
            "{title: Dolor}\n{x_arrangement: blues}\n{meta: ccli 1}\n{meta: ccli 2}\n",
        )

        # Act / Assert
        with pytest.raises(CommandError, match=r"blues\.cho"):
            run(songs, read_details("5", None, None, "TWC 77"))
        assert source.read_bytes() == old
        assert backups(folder) == []

    def test_added_fields_of_both_halves_are_reported(self, songs: Path) -> None:
        """When ccli and hymnal are both new to the source, plan_edits should report both added.

        Function under test: :func:`songsheets.commands.meta.plan_edits`
        """
        # Arrange
        folder = songs / "Dolor Sit"

        # Act
        [edit] = plan_edits(folder, {"ccli": "5"}, None, ("TWC", "77"))

        # Assert
        assert edit.result is not None
        assert edit.result.added == ("ccli", "hymnal")

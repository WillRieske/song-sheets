"""Tests of how `sheets build` names the sheets it writes (spec of 2026-12-20, section 1)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from songsheets.check import Sheet, kind_from_name
from songsheets.commands.sheet_names import (
    SheetKind,
    folder_sheets,
    is_older_folder,
    lyrics_target,
    name_start,
    sheet_name,
    skip_note,
    start_of,
)
from songsheets.importers.names import passed_over, read_chart_name


def touch(folder: Path, name: str, mtime: int) -> Path:
    """Make an empty file ``name`` in ``folder`` saved at ``mtime`` (seconds)."""
    path = folder / name
    path.write_bytes(b"")
    os.utime(path, (mtime, mtime))
    return path


class TestSheetName:
    """Tests of :func:`songsheets.commands.sheet_names.sheet_name`."""

    @pytest.mark.parametrize(
        ("kind", "keys", "arrangement", "skip", "expected"),
        [
            (SheetKind.KEYED, ("G",), None, (), "Lorem - G.docx"),
            (SheetKind.KEYED, ("G", "A"), None, (), "Lorem - G,A.docx"),
            (SheetKind.NUMBERS, (), None, (), "Lorem - #.docx"),
            (SheetKind.SLIDE, (), None, (), "Lorem - lyrics.docx"),
            (SheetKind.CONGREGATION, (), None, (), "Lorem - lyrics (congregation sheet).docx"),
            (SheetKind.KEYED, ("G",), "blues", (), "Lorem - G (blues).docx"),
            (
                SheetKind.KEYED,
                ("G",),
                None,
                ("Bridge", "Chorus#2"),
                "Lorem - G (no bridge, no chorus 2).docx",
            ),
            (
                SheetKind.KEYED,
                ("G",),
                "blues",
                ("Bridge",),
                "Lorem - G (blues, no bridge).docx",
            ),
            (SheetKind.SLIDE, (), None, ("Bridge",), "Lorem - lyrics (no bridge).docx"),
            (
                SheetKind.CONGREGATION,
                (),
                "blues",
                ("Bridge",),
                "Lorem - lyrics (congregation sheet, blues, no bridge).docx",
            ),
        ],
    )
    def test_names_follow_the_rules_document(
        self,
        kind: SheetKind,
        keys: tuple[str, ...],
        arrangement: str | None,
        skip: tuple[str, ...],
        expected: str,
    ) -> None:
        """When a sheet is named, sheet_name should give the house name and notes in order.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Act
        name = sheet_name("Lorem", kind, keys=keys, arrangement=arrangement, skip=skip)

        # Assert
        assert name == expected

    @pytest.mark.parametrize("kind", list(SheetKind), ids=lambda kind: kind.name.lower())
    def test_a_written_name_is_read_back(self, kind: SheetKind) -> None:
        """When a sheet is named with notes, kind_from_name and start_of should read it back.

        Every name build writes must be readable by `sheets check`, the folder scan and
        `sheets service` (spec decision B10); `SheetKind` and `Sheet` share their values.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Arrange
        name = sheet_name(
            "Lorem - Ipsum", kind, keys=("G", "A"), arrangement="blues", skip=("Chorus#2",)
        )

        # Act
        read = kind_from_name(name)

        # Assert
        assert (read.sheet.value, start_of(name)) == (kind.value, "Lorem - Ipsum")

    @pytest.mark.parametrize(
        ("kind", "keys", "changes", "arrangement", "skip", "expected"),
        [
            (
                SheetKind.KEYED,
                ("A",),
                ("no key change",),
                None,
                (),
                "Lorem - A (no key change).docx",
            ),
            (
                SheetKind.NUMBERS,
                (),
                ("chorus repeated",),
                None,
                (),
                "Lorem - # (chorus repeated).docx",
            ),
            (
                SheetKind.KEYED,
                ("A",),
                ("no key change", "chorus repeated"),
                "blues",
                ("Verse 2",),
                "Lorem - A (blues, no key change, chorus repeated, no verse 2).docx",
            ),
            (
                SheetKind.SLIDE,
                (),
                ("no key change",),
                "blues",
                ("Verse 2",),
                "Lorem - lyrics (blues, no verse 2).docx",
            ),
            (
                SheetKind.CONGREGATION,
                (),
                ("no key change", "chorus repeated"),
                "blues",
                ("Verse 2",),
                "Lorem - lyrics (congregation sheet, blues, no verse 2).docx",
            ),
        ],
        ids=[
            "keyed, no key change",
            "numbers, chorus repeated",
            "keyed, both changes, arrangement and skip",
            "slide lyrics have no changes",
            "congregation lyrics have no changes",
        ],
    )
    def test_a_changed_chart_names_the_changes_after_the_arrangement(
        self,
        kind: SheetKind,
        keys: tuple[str, ...],
        changes: tuple[str, ...],
        arrangement: str | None,
        skip: tuple[str, ...],
        expected: str,
    ) -> None:
        """When a chart is changed, sheet_name should note it before the skips; lyrics have none.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Act
        name = sheet_name(
            "Lorem", kind, keys=keys, arrangement=arrangement, skip=skip, changes=changes
        )

        # Assert
        assert name == expected

    @pytest.mark.parametrize("kind", [SheetKind.KEYED, SheetKind.NUMBERS])
    def test_a_changed_chart_name_is_read_back(self, kind: SheetKind) -> None:
        """When a chart's name holds the changes, check and import should read it back.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Arrange
        name = sheet_name(
            "Lorem",
            kind,
            keys=("A",),
            arrangement="blues",
            skip=("Verse 2",),
            changes=("no key change", "chorus repeated"),
        )

        # Act
        read = read_chart_name(name)

        # Assert
        assert kind_from_name(name).sheet.value == kind.value
        assert read is not None
        assert read.note == "blues, no key change, chorus repeated, no verse 2"
        assert (read.numbers, read.keys) == (
            kind is SheetKind.NUMBERS,
            ("A",) * (kind is SheetKind.KEYED),
        )
        assert passed_over(name, "Lorem") is not None

    def test_a_keyed_chart_needs_a_key(self) -> None:
        """When a keyed chart is named with no key, sheet_name should refuse.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        with pytest.raises(ValueError, match="at least one key"):
            sheet_name("Lorem", SheetKind.KEYED)


class TestSkipNote:
    """Tests of :func:`songsheets.commands.sheet_names.skip_note`."""

    @pytest.mark.parametrize(
        ("name", "note"),
        [("Bridge", "no bridge"), ("Chorus#2", "no chorus 2"), ("Pre-Chorus", "no pre-chorus")],
    )
    def test_a_skipped_section_note(self, name: str, note: str) -> None:
        """When a section is skipped, skip_note should give 'no' and its name in lower case.

        Function under test: :func:`songsheets.commands.sheet_names.skip_note`
        """
        assert skip_note(name) == note


class TestStartOf:
    """Tests of :func:`songsheets.commands.sheet_names.start_of`."""

    @pytest.mark.parametrize(
        ("name", "start"),
        [
            ("Lorem Ipsum - G.docx", "Lorem Ipsum"),
            ("Lorem - Ipsum - G.docx", "Lorem - Ipsum"),
            ("Lorem Ipsum - G (blues, no bridge).docx", "Lorem Ipsum"),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", "Lorem Ipsum"),
            ("Lorem - lyrics (congregation sheet) (new).docx", "Lorem"),
            ("Lorem - G capo 2.docx", "Lorem"),
            ("Lorem (Live) - G.docx", "Lorem (Live)"),
            ("Lorem Jr. - G.docx", "Lorem Jr."),
            ("Lorem.docx", ""),
        ],
        ids=[
            "plain",
            "dash in the title",
            "notes",
            "congregation note",
            "stacked notes",
            "key note",
            "title in parentheses",
            "dot in the title",
            "no dash",
        ],
    )
    def test_the_part_before_the_last_dash(self, name: str, start: str) -> None:
        """When a sheet's name is read, start_of should give the part before its last dash.

        Function under test: :func:`songsheets.commands.sheet_names.start_of`
        """
        assert start_of(name) == start


class TestFolderSheets:
    """Tests of :func:`songsheets.commands.sheet_names.folder_sheets`."""

    def test_newest_first_ties_by_later_name_and_others_passed_over(self, tmp_path: Path) -> None:
        """When a folder is scanned, folder_sheets should list sheets newest first.

        Function under test: :func:`songsheets.commands.sheet_names.folder_sheets`
        """
        # Arrange
        touch(tmp_path, "Lorem - G.docx", 100)
        touch(tmp_path, "Lorem - #.docx", 200)
        touch(tmp_path, "Lorem - lyrics.docx", 200)
        touch(tmp_path, "~$rem - G.docx", 300)
        touch(tmp_path, "1-4-26 chords.docx", 300)
        touch(tmp_path, "Lorem notes.docx", 300)
        touch(tmp_path, "Lorem.cho", 300)
        (tmp_path / "Sub - G.docx").mkdir()

        # Act
        found = folder_sheets(tmp_path)

        # Assert
        assert [sheet.path.name for sheet in found] == [
            "Lorem - lyrics.docx",
            "Lorem - #.docx",
            "Lorem - G.docx",
        ]
        assert found[0].kind.sheet is Sheet.SLIDE_LYRICS

    def test_a_tie_goes_to_the_later_name_in_alphabetical_order(self, tmp_path: Path) -> None:
        """When two sheets were saved in the same second, the later name should come first.

        Names compare ignoring letter case, as they do on Windows: ``lorem - A`` is not later
        than ``Lorem - G`` just because a lower-case letter sorts after a capital.

        Function under test: :func:`songsheets.commands.sheet_names.folder_sheets`
        """
        # Arrange
        touch(tmp_path, "lorem - A.docx", 200)
        touch(tmp_path, "Lorem - G.docx", 200)

        # Act
        found = folder_sheets(tmp_path)

        # Assert
        assert [sheet.path.name for sheet in found] == ["Lorem - G.docx", "lorem - A.docx"]


class TestNameStart:
    """Tests of :func:`songsheets.commands.sheet_names.name_start`."""

    def test_from_the_newest_sheet(self, tmp_path: Path) -> None:
        """When the folder holds sheets, name_start should take the newest one's start.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum Dolor Sit Amet"
        folder.mkdir()
        touch(folder, "Old Lorem - #.docx", 100)
        touch(folder, "Lorem Ipsum - lyrics.docx", 200)

        # Act & Assert
        assert name_start(folder, folder) == "Lorem Ipsum"

    def test_a_sheet_with_no_start_is_passed_over(self, tmp_path: Path) -> None:
        """When the newest sheet's name has no start, name_start should use the next one's.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum Dolor Sit Amet"
        folder.mkdir()
        touch(folder, " - G.docx", 300)
        touch(folder, "Lorem - #.docx", 200)

        # Act & Assert
        assert name_start(folder, folder) == "Lorem"

    def test_the_folder_name_when_there_is_no_sheet(self, tmp_path: Path) -> None:
        """When the folder holds no sheet, name_start should give the folder's name.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        folder = tmp_path / "Lorem Ipsum"
        folder.mkdir()

        # Act & Assert
        assert name_start(folder, folder) == "Lorem Ipsum"

    def test_a_version_subfolder_with_sheets_uses_its_own(self, tmp_path: Path) -> None:
        """When a version subfolder holds sheets, name_start should read them before the song's.

        The song folder's sheet is the newer one, so a merge of the two folders that takes the
        newest would give ``Lorem``, not ``Lorem K``.

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        song = tmp_path / "Lorem Ipsum"
        version = song / "Karen version"
        version.mkdir(parents=True)
        touch(song, "Lorem - G.docx", 200)
        touch(version, "Lorem K - G.docx", 100)

        # Act & Assert
        assert name_start(version, song) == "Lorem K"

    @pytest.mark.parametrize(
        ("parent_sheet", "expected"), [("Lorem - G.docx", "Lorem"), (None, "Lorem Ipsum")]
    )
    def test_an_empty_version_subfolder_uses_the_song_folder(
        self, tmp_path: Path, parent_sheet: str | None, expected: str
    ) -> None:
        """When a version subfolder holds no sheet, name_start should use the song's (B7).

        Function under test: :func:`songsheets.commands.sheet_names.name_start`
        """
        # Arrange
        song = tmp_path / "Lorem Ipsum"
        version = song / "Karen version"
        version.mkdir(parents=True)
        if parent_sheet is not None:
            touch(song, parent_sheet, 100)

        # Act & Assert
        assert name_start(version, song) == expected


class TestIsOlderFolder:
    """Tests of :func:`songsheets.commands.sheet_names.is_older_folder`."""

    def test_a_folder_with_a_ppt_lyrics_sheet_is_older(self, tmp_path: Path) -> None:
        """When a folder holds a PPT lyrics sheet, is_older_folder should be True.

        Function under test: :func:`songsheets.commands.sheet_names.is_older_folder`
        """
        # Arrange
        touch(tmp_path, "Lorem - PPT Lyrics (blues).docx", 100)

        # Act & Assert
        assert is_older_folder(tmp_path)

    def test_a_folder_without_one_is_not(self, tmp_path: Path) -> None:
        """When a folder holds no PPT lyrics sheet, is_older_folder should be False.

        Function under test: :func:`songsheets.commands.sheet_names.is_older_folder`
        """
        # Arrange
        touch(tmp_path, "Lorem - lyrics.docx", 100)
        touch(tmp_path, "Lorem - G.docx", 100)

        # Act & Assert
        assert not is_older_folder(tmp_path)

    def test_a_lock_file_does_not_make_a_folder_older(self, tmp_path: Path) -> None:
        """When only a Word lock file is named PPT lyrics, is_older_folder should be False.

        Function under test: :func:`songsheets.commands.sheet_names.is_older_folder`
        """
        # Arrange
        touch(tmp_path, "~$Lorem - PPT lyrics.docx", 100)

        # Act & Assert
        assert not is_older_folder(tmp_path)


class TestSheetNameOlder:
    """Tests of the ``older`` parameter of :func:`songsheets.commands.sheet_names.sheet_name`."""

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (SheetKind.SLIDE, "Lorem - PPT lyrics (blues, no bridge).docx"),
            (
                SheetKind.CONGREGATION,
                "Lorem - lyrics (congregation sheet, blues, no bridge).docx",
            ),
            (SheetKind.NUMBERS, "Lorem - # (blues, no bridge).docx"),
        ],
    )
    def test_only_the_slide_sheet_changes(self, kind: SheetKind, expected: str) -> None:
        """When older is set, sheet_name should give the slide sheet a PPT lyrics tail only.

        Function under test: :func:`songsheets.commands.sheet_names.sheet_name`
        """
        # Act
        name = sheet_name("Lorem", kind, arrangement="blues", skip=("Bridge",), older=True)

        # Assert
        assert name == expected


class TestLyricsTarget:
    """Tests of :func:`songsheets.commands.sheet_names.lyrics_target`."""

    def test_not_older_gives_todays_names(self, tmp_path: Path) -> None:
        """When the folder is not older, lyrics_target should give the usual names.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Act
        slide = lyrics_target(tmp_path, "Lorem", SheetKind.SLIDE)
        congregation = lyrics_target(tmp_path, "Lorem", SheetKind.CONGREGATION)

        # Assert
        assert slide == tmp_path / "Lorem - lyrics.docx"
        assert congregation == tmp_path / "Lorem - lyrics (congregation sheet).docx"

    def test_a_slide_sheet_in_an_older_folder_is_ppt_lyrics(self, tmp_path: Path) -> None:
        """When the folder is older with no match, the slide target should be PPT lyrics.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Arrange
        touch(tmp_path, "Lorem - lyrics.docx", 100)

        # Act
        target = lyrics_target(tmp_path, "Lorem", SheetKind.SLIDE, skip=("Bridge",), older=True)

        # Assert
        assert target == tmp_path / "Lorem - PPT lyrics (no bridge).docx"

    def test_a_slide_sheet_keeps_the_name_of_a_matching_file(self, tmp_path: Path) -> None:
        """When a file matches ignoring case and spaces, the slide target should be its name.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Arrange
        touch(tmp_path, "Lorem -  PPT Lyrics.docx", 100)

        # Act
        target = lyrics_target(tmp_path, "Lorem", SheetKind.SLIDE, older=True)

        # Assert
        assert target == tmp_path / "Lorem -  PPT Lyrics.docx"

    def test_a_congregation_sheet_takes_the_plain_lyrics_file(self, tmp_path: Path) -> None:
        """When the plain lyrics file is there, the congregation target should be it.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Arrange
        touch(tmp_path, "Lorem - PPT lyrics.docx", 100)
        touch(tmp_path, "LOREM - Lyrics.docx", 100)

        # Act
        target = lyrics_target(tmp_path, "Lorem", SheetKind.CONGREGATION, older=True)

        # Assert
        assert target == tmp_path / "LOREM - Lyrics.docx"

    def test_a_congregation_sheet_without_the_plain_file_has_its_usual_name(
        self, tmp_path: Path
    ) -> None:
        """When no plain lyrics file is there, the congregation target should be the usual one.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Arrange
        touch(tmp_path, "Lorem - PPT lyrics.docx", 100)

        # Act
        target = lyrics_target(tmp_path, "Lorem", SheetKind.CONGREGATION, older=True)

        # Assert
        assert target == tmp_path / "Lorem - lyrics (congregation sheet).docx"

    def test_a_lock_file_and_a_folder_never_match(self, tmp_path: Path) -> None:
        """When only a lock file or a folder has the name, lyrics_target should not use it.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        # Arrange
        touch(tmp_path, "Lorem - PPT lyrics.docx", 100)
        touch(tmp_path, "~$Lorem - lyrics.docx", 100)
        (tmp_path / "Lorem - Lyrics.docx").mkdir()

        # Act
        target = lyrics_target(tmp_path, "Lorem", SheetKind.CONGREGATION, older=True)

        # Assert
        assert target == tmp_path / "Lorem - lyrics (congregation sheet).docx"

    def test_a_chart_is_refused(self, tmp_path: Path) -> None:
        """When given a chart kind, lyrics_target should refuse.

        Function under test: :func:`songsheets.commands.sheet_names.lyrics_target`
        """
        with pytest.raises(ValueError, match="not a lyrics sheet"):
            lyrics_target(tmp_path, "Lorem", SheetKind.NUMBERS, older=True)

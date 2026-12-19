"""Unit tests for songsheets.service.resolve (design sections 4.3 and 4.4, D16, table 12.4).

The Songs folder is the Lorem Ipsum tree of ``tests/service_tree.py``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.service.description import parse_description
from songsheets.service.model import ServiceError, ServiceSection
from songsheets.service.resolve import (
    CombinedNames,
    PlannedShortcut,
    ResolvedService,
    combined_file_names,
    planned_shortcuts,
    resolve,
)
from tests.service_tree import make_songs_tree, write_source

SERVICE = """\
date: 2026-01-04
readings-from: notes.docx
item CTW | reading Psalm 1:1-2 ESV | paragraphs 2 @3f9a
song lorem ipsum | key D
song Dolor Sit | key G | arrangement blues
item Prayer
song mashup- Lorem + Ipsum | key G
song Amet Consectetur | key C | chart: alt. 2
lyrics-file: skip last 1 song
"""
"""A Lorem service: a song in another letter case, an arrangement, a mashup, and a song
pasted from an existing chart inside a container folder."""


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return the Lorem Songs folder, with a blues arrangement and an alt. 2 chart."""
    songs = make_songs_tree(tmp_path)
    write_source(songs / "Dolor Sit", name="Dolor Sit blues", arrangement="blues")
    (songs / "Christmas songs" / "Amet Consectetur" / "Amet - C alt. 2.docx").write_bytes(b"")
    return songs


@pytest.fixture
def service_folder(tmp_path: Path) -> Path:
    """Return a service folder that holds the notes file."""
    folder = tmp_path / "2026-01-04"
    folder.mkdir()
    (folder / "notes.docx").write_bytes(b"")
    return folder


def resolved_service(songs: Path, service_folder: Path, text: str = SERVICE) -> ResolvedService:
    """Return ``text`` read and resolved against the Lorem tree."""
    return resolve(parse_description(text), songs, service_folder)


class TestResolve:
    """Tests of :func:`songsheets.service.resolve.resolve`."""

    def test_finds_every_song(self, songs: Path, service_folder: Path) -> None:
        """When every song exists, resolve should give each its folder, source and chart.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange & Act
        resolved = resolved_service(songs, service_folder)

        # Assert
        assert [(song.folder, song.source, song.chart) for song in resolved.songs] == [
            (songs / "Lorem Ipsum", songs / "Lorem Ipsum" / "Lorem Ipsum.cho", None),
            (songs / "Dolor Sit", songs / "Dolor Sit" / "Dolor Sit blues.cho", None),
            (
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum",
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum" / "mashup- Lorem + Ipsum.cho",
                None,
            ),
            (
                songs / "Christmas songs" / "Amet Consectetur",
                songs / "Christmas songs" / "Amet Consectetur" / "Amet Consectetur.cho",
                songs / "Christmas songs" / "Amet Consectetur" / "Amet - C alt. 2.docx",
            ),
        ]

    def test_keeps_the_order_and_the_notes_file(self, songs: Path, service_folder: Path) -> None:
        """When resolved, the service should keep its order, sections and notes file.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange & Act
        resolved = resolved_service(songs, service_folder)

        # Assert
        assert [
            item.heading if isinstance(item, ServiceSection) else item.entry.number
            for item in resolved.items
        ] == ["CTW", 1, 2, "Prayer", 3, 4]
        assert resolved.readings_from == service_folder / "notes.docx"
        assert resolved.folder == service_folder
        assert [song.entry.number for song in resolved.lyrics_songs] == [1, 2, 3]

    def test_no_lyrics_file_gives_no_lyrics_songs(self, songs: Path, service_folder: Path) -> None:
        """When the description has ``lyrics-file: none``, resolve should give no lyrics songs.

        Every song is still resolved.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        text = SERVICE.replace("lyrics-file: skip last 1 song", "lyrics-file: none")

        # Act
        resolved = resolved_service(songs, service_folder, text)

        # Assert
        assert resolved.lyrics_songs == ()
        assert [song.entry.number for song in resolved.songs] == [1, 2, 3, 4]

    def test_reports_every_song_it_cannot_find(self, songs: Path, service_folder: Path) -> None:
        """When songs are missing, resolve should raise, naming each line and song.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        (songs / "Lorem" / "Lorem.cho").unlink()
        text = "\n".join(
            [
                "date: 2026-01-04",
                "song Lorem | key G",
                "song Lorem Ipsum Dolor | key G",
                "song Twice | key G",
                "song Dolor Sit | key G | arrangement jazz",
                "song Lorem Ipsum | key G | chart: alt. 9",
            ]
        )

        # Act
        with pytest.raises(ServiceError) as caught:
            resolved_service(songs, service_folder, text)

        # Assert
        assert caught.value.problems == (
            "line 2: Lorem: no song source; import one first",
            "line 3: no such song: 'Lorem Ipsum Dolor' (no song folder has that name)",
            "line 4: the song 'Twice' is in 2 places: Psalms\\Twice; Twice",
            "line 5: Dolor Sit: no source holds the arrangement 'jazz'; arrangements found: blues",
            "line 6: Lorem Ipsum: no chart's name carries the note 'alt. 9'",
        )

    def test_a_chart_song_with_no_source_resolves_without_one(
        self, songs: Path, service_folder: Path
    ) -> None:
        """When a chart: song has no song source, resolve should leave its source None.

        Its chart is pasted, so the source is not needed to find the song. Its shortcut
        opens the song folder.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        folder = songs / "Christmas songs" / "Amet Consectetur"
        (folder / "Amet Consectetur.cho").unlink()

        # Act
        resolved = resolved_service(songs, service_folder)

        # Assert
        amet = resolved.songs[3]
        assert amet.source is None
        assert amet.chart == folder / "Amet - C alt. 2.docx"
        assert planned_shortcuts(resolved)[3].target == folder

    def test_a_chart_song_with_an_ambiguous_arrangement_still_fails(
        self, songs: Path, service_folder: Path
    ) -> None:
        """When two sources hold a chart: song's arrangement, resolve should report that.

        Only a folder with no song source may leave the source None.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        folder = songs / "Christmas songs" / "Amet Consectetur"
        (folder / "Amet version").mkdir()
        write_source(folder, name="Amet one", arrangement="blues")
        write_source(folder / "Amet version", name="Amet two", arrangement="blues")
        text = (
            "date: 2026-01-04\nsong Amet Consectetur | key C | arrangement blues | chart: alt. 2\n"
        )

        # Act
        with pytest.raises(ServiceError) as caught:
            resolved_service(songs, service_folder, text)

        # Assert
        assert len(caught.value.problems) == 1
        assert (
            "line 2: Amet Consectetur: 2 sources hold the arrangement 'blues'"
            in (caught.value.problems[0])
        )

    def test_a_chart_song_with_a_missing_arrangement_still_fails(
        self, songs: Path, service_folder: Path
    ) -> None:
        """When no source holds a chart: song's arrangement, resolve should report that.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        text = (
            "date: 2026-01-04\nsong Amet Consectetur | key C | arrangement jazz | chart: alt. 2\n"
        )

        # Act
        with pytest.raises(ServiceError) as caught:
            resolved_service(songs, service_folder, text)

        # Assert
        assert caught.value.problems == (
            "line 2: Amet Consectetur: no source holds the arrangement 'jazz'; "
            "arrangements found: none",
        )

    def test_notes_file_missing(self, songs: Path, service_folder: Path) -> None:
        """When a bare notes file name is not found, resolve should say it looked in the folder.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        (service_folder / "notes.docx").unlink()

        # Act & Assert
        with pytest.raises(
            ServiceError,
            match=r"^readings-from: 'notes\.docx' was not found; looked for notes\.docx in the "
            r"service folder$",
        ):
            resolved_service(songs, service_folder)

    def test_notes_file_by_relative_path(self, songs: Path, service_folder: Path) -> None:
        """When the notes file is a relative path, resolve should take it from the folder.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        (service_folder.parent / "notes.docx").write_bytes(b"")
        text = SERVICE.replace("readings-from: notes.docx", "readings-from: ../notes.docx")

        # Act
        resolved = resolved_service(songs, service_folder, text)

        # Assert
        assert resolved.readings_from is not None
        assert resolved.readings_from.resolve() == (service_folder.parent / "notes.docx").resolve()

    def test_notes_file_by_relative_path_missing(self, songs: Path, service_folder: Path) -> None:
        """When a relative notes path is not found, resolve should name its file, from the folder.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        text = SERVICE.replace("readings-from: notes.docx", "readings-from: ../lorem/notes.docx")

        # Act & Assert
        with pytest.raises(
            ServiceError,
            match=r"^readings-from: '\.\./lorem/notes\.docx' was not found; looked for "
            r"notes\.docx from the service folder$",
        ):
            resolved_service(songs, service_folder, text)

    def test_notes_file_by_absolute_path(
        self, songs: Path, service_folder: Path, tmp_path: Path
    ) -> None:
        """When the notes file is an absolute path, resolve should use it as it is.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        notes = elsewhere / "notes.docx"
        notes.write_bytes(b"")
        text = SERVICE.replace("readings-from: notes.docx", f"readings-from: {notes}")

        # Act
        resolved = resolved_service(songs, service_folder, text)

        # Assert
        assert resolved.readings_from == notes

    def test_notes_file_by_absolute_path_missing(
        self, songs: Path, service_folder: Path, tmp_path: Path
    ) -> None:
        """When an absolute notes path is not found, resolve should print only its file name.

        Function under test: :func:`songsheets.service.resolve.resolve`
        """
        # Arrange
        missing = tmp_path / "elsewhere" / "notes.docx"
        text = SERVICE.replace("readings-from: notes.docx", f"readings-from: {missing}")

        # Act
        with pytest.raises(ServiceError) as caught:
            resolved_service(songs, service_folder, text)

        # Assert
        assert caught.value.problems == (
            "readings-from: 'notes.docx' was not found; the path given was absolute",
        )


class TestCombinedFileNames:
    """Tests of :func:`songsheets.service.resolve.combined_file_names`."""

    @pytest.mark.parametrize(
        ("day", "stem"),
        [
            pytest.param(date(2026, 1, 4), "1-4-26", id="no leading zeros"),
            pytest.param(date(2026, 11, 22), "11-22-26", id="two-digit month and day"),
            pytest.param(date(2030, 12, 6), "12-6-30", id="another year"),
            pytest.param(date(2105, 3, 1), "3-1-05", id="a year ending 05"),
        ],
    )
    def test_combined_file_names(self, day: date, stem: str) -> None:
        """When given a service date, combined_file_names should use the m-d-yy form (D16).

        Function under test: :func:`songsheets.service.resolve.combined_file_names`
        """
        # Arrange & Act
        names = combined_file_names(day)

        # Assert
        assert names == CombinedNames(
            chords=f"{stem} chords.docx",
            large_print=f"{stem} chords (large print).docx",
            lyrics=f"{stem} lyrics.docx",
        )


class TestPlannedShortcuts:
    """Tests of :func:`songsheets.service.resolve.planned_shortcuts`."""

    def test_one_per_song_numbered_in_order(self, songs: Path, service_folder: Path) -> None:
        """When a service is resolved, planned_shortcuts should give one shortcut per song.

        Each is numbered in service order, named from the folder's own spelling, and opens
        the song folder, a mashup's and a container song's included.

        Function under test: :func:`songsheets.service.resolve.planned_shortcuts`
        """
        # Arrange
        resolved = resolved_service(songs, service_folder)

        # Act
        planned = planned_shortcuts(resolved)

        # Assert
        assert planned == (
            PlannedShortcut(service_folder / "1-Lorem Ipsum - Shortcut.lnk", songs / "Lorem Ipsum"),
            PlannedShortcut(service_folder / "2-Dolor Sit - Shortcut.lnk", songs / "Dolor Sit"),
            PlannedShortcut(
                service_folder / "3-mashup- Lorem + Ipsum - Shortcut.lnk",
                songs / "Dolor Sit" / "mashup- Lorem + Ipsum",
            ),
            PlannedShortcut(
                service_folder / "4-Amet Consectetur - Shortcut.lnk",
                songs / "Christmas songs" / "Amet Consectetur",
            ),
        )

    def test_an_arrangement_in_a_version_subfolder(self, songs: Path, service_folder: Path) -> None:
        """When an arrangement's source is in a subfolder, planned_shortcuts should open it.

        The shortcut is still named from the song folder.

        Function under test: :func:`songsheets.service.resolve.planned_shortcuts`
        """
        # Arrange
        version = songs / "Dolor Sit" / "Lorem version"
        write_source(version, name="Dolor Sit jazz", arrangement="jazz")
        resolved = resolved_service(
            songs, service_folder, "date: 2026-01-04\nsong Dolor Sit | key G | arrangement jazz\n"
        )

        # Act
        planned = planned_shortcuts(resolved)

        # Assert
        assert planned == (PlannedShortcut(service_folder / "1-Dolor Sit - Shortcut.lnk", version),)

"""Unit tests for songsheets.service.songs (design section 4.3, test table 12.4).

The Songs folder is the Lorem Ipsum tree of ``tests/service_tree.py``, made in a temporary
folder for each test.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from songsheets.service.songs import (
    SongLookupError,
    find_song_folder,
    find_variant_chart,
    song_folders,
    song_source,
    source_files,
    version_subfolder_of,
)
from tests.service_tree import SONG_FOLDERS, make_songs_tree, write_source


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """Return a fresh Lorem Ipsum Songs folder."""
    return make_songs_tree(tmp_path)


class TestSongFolders:
    """Tests of :func:`songsheets.service.songs.song_folders`."""

    def test_every_song_folder_and_nothing_else(self, songs: Path) -> None:
        """When the tree is walked, song_folders should yield each song folder once.

        Container folders, ``__`` folders, version and never-read subfolders and a mashup
        inside a mashup are not song folders.

        Function under test: :func:`songsheets.service.songs.song_folders`
        """
        # Arrange & Act
        found = {folder.relative_to(songs).as_posix() for folder in song_folders(songs)}

        # Assert
        assert found == set(SONG_FOLDERS)

    def test_without_mashups(self, songs: Path) -> None:
        """When mashups are not wanted, song_folders should leave out mashups in song folders.

        A mashup directly in a container folder is still yielded: it is a song folder there.

        Function under test: :func:`songsheets.service.songs.song_folders`
        """
        # Arrange & Act
        found = {
            folder.relative_to(songs).as_posix() for folder in song_folders(songs, mashups=False)
        }

        # Assert
        assert found == set(SONG_FOLDERS) - {"Dolor Sit/mashup- Lorem + Ipsum"}


class TestFindSongFolder:
    """Tests of :func:`songsheets.service.songs.find_song_folder`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            pytest.param("Lorem Ipsum", "Lorem Ipsum", id="exact name"),
            pytest.param("LOREM IPSUM", "Lorem Ipsum", id="letter case ignored"),
            pytest.param("Lorem", "Lorem", id="never the folder with parentheses"),
            pytest.param("Lorem (Ipsum)", "Lorem (Ipsum)", id="the folder with parentheses"),
            pytest.param("Lorem, Ipsum", "Lorem, Ipsum", id="a comma"),
            pytest.param("Lorem's Ipsum (Dolor)", "Lorem's Ipsum (Dolor)", id="an apostrophe"),
            pytest.param(
                "L" + chr(0xF6) + "rem (Ipsum)", "L" + chr(0xF6) + "rem (Ipsum)", id="an accent"
            ),
            pytest.param(
                "Lo" + chr(0x308) + "rem (ipsum)",
                "L" + chr(0xF6) + "rem (Ipsum)",
                id="an accent typed as two characters",
            ),
            pytest.param("Amet Consectetur", "Christmas songs/Amet Consectetur", id="container"),
            pytest.param("Psalm 1 Lorem", "Psalms/Psalm 1 Lorem", id="the other container"),
            pytest.param(
                "mashup- Lorem + Ipsum",
                "Dolor Sit/mashup- Lorem + Ipsum",
                id="a mashup inside its song folder",
            ),
            pytest.param(
                "MASHUP- lorem + ipsum",
                "Dolor Sit/mashup- Lorem + Ipsum",
                id="a mashup in any letter case",
            ),
            pytest.param(
                "mashup- Lorem + Dolor",
                "Christmas songs/mashup- Lorem + Dolor",
                id="a mashup directly in a container",
            ),
        ],
    )
    def test_finds(self, songs: Path, name: str, expected: str) -> None:
        """When a song folder has the name, find_song_folder should return it.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act
        folder = find_song_folder(songs, name)

        # Assert
        assert folder == songs / expected

    @pytest.mark.parametrize(
        "name",
        [
            pytest.param("Psalms", id="a container folder"),
            pytest.param("Christmas songs", id="the other container folder"),
            pytest.param("Lorem version", id="a version subfolder"),
            pytest.param("_backups", id="a never-read folder"),
            pytest.param("mashup- Inner", id="a mashup inside a mashup"),
            pytest.param("mashup- Deeper", id="a mashup inside a container's mashup"),
            pytest.param("Template", id="inside a __ folder"),
            pytest.param("Sed Do", id="another folder inside a __ folder"),
            pytest.param("__Old", id="a __ folder in a container"),
            pytest.param("Lorem Ipsum Dolor", id="no folder at all"),
            pytest.param("Lorem Ips", id="only the first words"),
        ],
    )
    def test_no_such_song(self, songs: Path, name: str) -> None:
        """When no song folder has the name, find_song_folder should raise, naming the song.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongLookupError, match=rf"^no such song: '{re.escape(name)}'"):
            find_song_folder(songs, name)

    def test_two_places(self, songs: Path) -> None:
        """When two song folders have the name, find_song_folder should raise, listing both.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange & Act
        with pytest.raises(SongLookupError) as caught:
            find_song_folder(songs, "twice")

        # Assert
        assert str(caught.value) == ("the song 'twice' is in 2 places: Psalms\\Twice; Twice")

    def test_one_mashup_in_two_song_folders(self, songs: Path) -> None:
        """When two song folders hold a mashup of one name, find_song_folder should list both.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange
        (songs / "Lorem" / "mashup- Lorem + Ipsum").mkdir()

        # Act
        with pytest.raises(SongLookupError) as caught:
            find_song_folder(songs, "mashup- Lorem + Ipsum")

        # Assert
        assert str(caught.value) == (
            "the song 'mashup- Lorem + Ipsum' is in 2 places: "
            "Dolor Sit\\mashup- Lorem + Ipsum; Lorem\\mashup- Lorem + Ipsum"
        )

    def test_a_container_inside_a_container_is_a_song(self, tmp_path: Path) -> None:
        """When a container folder holds a folder named like a container, it is a song.

        Function under test: :func:`songsheets.service.songs.find_song_folder`
        """
        # Arrange
        songs = tmp_path / "Songs"
        (songs / "Christmas songs" / "Psalms").mkdir(parents=True)

        # Act
        folder = find_song_folder(songs, "Psalms")

        # Assert
        assert folder == songs / "Christmas songs" / "Psalms"


class TestSongSource:
    """Tests of :func:`songsheets.service.songs.song_source`."""

    def test_own_source(self, songs: Path) -> None:
        """When no arrangement is asked for, song_source should give ``<folder name>.cho``.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Lorem"

        # Act
        source = song_source(folder)

        # Assert
        assert source == folder / "Lorem.cho"

    def test_no_source(self, songs: Path) -> None:
        """When the folder has no source, song_source should say to import one first.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem.cho").unlink()

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Lorem: no song source; import one first$"):
            song_source(folder)

    @pytest.mark.parametrize(
        ("place", "asked"),
        [
            pytest.param(".", "blues", id="beside the source, any file name"),
            pytest.param("Lorem version", "Lorem version", id="in a version subfolder"),
            pytest.param(".", "BLUES", id="letter case ignored"),
        ],
    )
    def test_arrangement(self, songs: Path, place: str, asked: str) -> None:
        """When an arrangement is asked for, song_source should give the file that holds it.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        written = asked if place != "." else "blues"
        expected = write_source(folder / place, name="Dolor Sit (lorem)", arrangement=written)

        # Act
        source = song_source(folder, asked)

        # Assert
        assert source == expected

    def test_arrangement_not_found(self, songs: Path) -> None:
        """When no source holds the arrangement, song_source should list the ones found.

        Sources in never-read and mashup subfolders are not looked at.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, name="Dolor Sit jazz", arrangement="jazz")
        write_source(folder / "_backups", name="Dolor Sit old", arrangement="blues")
        write_source(folder / "mashup- Lorem + Ipsum", name="other", arrangement="blues")

        # Act & Assert
        with pytest.raises(
            SongLookupError,
            match=r"^Dolor Sit: no source holds the arrangement 'blues'; arrangements found: "
            r"jazz$",
        ):
            song_source(folder, "blues")

    def test_arrangement_twice(self, songs: Path) -> None:
        """When two sources hold the arrangement, song_source should list both.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, name="Dolor Sit blues", arrangement="blues")
        write_source(folder / "Lorem version", name="Lorem version", arrangement="Blues")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"2 sources hold the arrangement 'blues'"):
            song_source(folder, "blues")

    def test_unreadable_source(self, songs: Path) -> None:
        """When a source read while looking is broken, song_source should name it.

        Function under test: :func:`songsheets.service.songs.song_source`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        (folder / "Dolor Sit broken.cho").write_text("{start_of_verse}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Dolor Sit: Dolor Sit broken\.cho: line 1"):
            song_source(folder, "blues")


class TestFindVariantChart:
    """Tests of :func:`songsheets.service.songs.find_variant_chart`."""

    @pytest.mark.parametrize(
        "file_name",
        [
            pytest.param("Lorem - C alt. 2.docx", id="after a space"),
            pytest.param("Lorem - C (alt. 2).docx", id="in parentheses"),
            pytest.param("Lorem - C ALT. 2.DOCX", id="letter case ignored"),
        ],
    )
    def test_finds(self, songs: Path, file_name: str) -> None:
        """When one chart carries the note, find_variant_chart should return it.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        for name in (
            file_name,
            "Lorem - C.docx",
            "~$rem - C alt. 2.docx",
            "Lorem - C alt. 22.docx",
        ):
            (folder / name).write_bytes(b"")

        # Act
        chart = find_variant_chart(folder, "alt. 2")

        # Assert
        assert chart == folder / file_name

    def test_none(self, songs: Path) -> None:
        """When no chart carries the note, find_variant_chart should raise, naming it.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        (folder / "Lorem - C.docx").write_bytes(b"")

        # Act & Assert
        with pytest.raises(SongLookupError, match=r"^Lorem: no chart's name carries the note"):
            find_variant_chart(folder, "alt. 2")

    def test_two(self, songs: Path) -> None:
        """When two charts carry the note, find_variant_chart should raise, listing both.

        Function under test: :func:`songsheets.service.songs.find_variant_chart`
        """
        # Arrange
        folder = songs / "Lorem"
        for name in ("Lorem - C alt. 2.docx", "Lorem - D alt. 2.docx"):
            (folder / name).write_bytes(b"")

        # Act & Assert
        with pytest.raises(
            SongLookupError,
            match=r"^Lorem: 2 charts carry the note 'alt\. 2': Lorem - C alt\. 2\.docx; "
            r"Lorem - D alt\. 2\.docx$",
        ):
            find_variant_chart(folder, "alt. 2")


class TestSourceFiles:
    """Tests of :func:`songsheets.service.songs.source_files`."""

    def test_sources_in_the_folder_and_version_subfolders_only(self, songs: Path) -> None:
        """When a song folder holds sources in several places, source_files should list them.

        It lists the folder's own and its version subfolders', not a mashup's or ``_backups``'.
        The folder's own come in the case-blind order ``Path`` sorting gives on Windows.

        Function under test: :func:`songsheets.service.songs.source_files`
        """
        # Arrange
        folder = songs / "Dolor Sit"
        write_source(folder, "blues", "blues")
        write_source(folder / "Lorem version", "lorem", "Lorem version")
        write_source(folder / "_backups", "Dolor Sit 2026-12-20")

        # Act
        found = source_files(folder)

        # Assert
        assert [path.relative_to(folder).as_posix() for path in found] == [
            "blues.cho",
            "Dolor Sit.cho",
            "Lorem version/lorem.cho",
        ]


class TestVersionSubfolderOf:
    """Tests of :func:`songsheets.service.songs.version_subfolder_of`."""

    def test_a_version_subfolder_gives_its_song_folder(self, songs: Path) -> None:
        """When a folder is a version subfolder, version_subfolder_of should give its song folder.

        Function under test: :func:`songsheets.service.songs.version_subfolder_of`
        """
        # Act
        found = version_subfolder_of(songs / "Dolor Sit" / "Lorem version", songs)

        # Assert
        assert found == songs / "Dolor Sit"

    @pytest.mark.parametrize(
        "relative",
        [
            "Dolor Sit/_backups",
            "Dolor Sit/mashup- Lorem + Ipsum",
            "Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner",
            "Dolor Sit",
        ],
    )
    def test_a_folder_that_is_no_version_subfolder_gives_none(
        self, songs: Path, relative: str
    ) -> None:
        """When a folder is a never-read, mashup or song folder, version_subfolder_of gives None.

        Function under test: :func:`songsheets.service.songs.version_subfolder_of`
        """
        # Act
        found = version_subfolder_of(songs / relative, songs)

        # Assert
        assert found is None

    def test_a_folder_outside_the_songs_folder_gives_none(
        self, songs: Path, tmp_path: Path
    ) -> None:
        """When a folder is outside the Songs folder, version_subfolder_of should give None.

        Function under test: :func:`songsheets.service.songs.version_subfolder_of`
        """
        # Arrange
        outside = tmp_path / "Lorem version"
        outside.mkdir()

        # Act
        found = version_subfolder_of(outside, songs)

        # Assert
        assert found is None

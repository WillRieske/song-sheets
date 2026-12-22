"""Tests of `sheets import` up to writing: the request, the place and what the folder adds."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets.commands import CommandError
from songsheets.commands import import_song as import_module
from songsheets.commands.import_song import (
    Place,
    Request,
    find_place,
    folder_lyrics_sheet,
    located,
    located_request,
    plain_keyed_charts,
    reference_key,
    sheet_hint,
)
from songsheets.importers import SourceKind
from songsheets.service.songs import song_folders
from tests.docx_helpers import copy_sample
from tests.import_helpers import listing, lorem_songs, refuse_key, saved, sourceless


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder; every song folder in it has a source."""
    return lorem_songs(tmp_path)


def keyed(folder: Path, name: str, stamp: int = 1_000_000) -> Path:
    """Put a Lorem keyed chart called ``name`` in ``folder``, saved at ``stamp``."""
    return saved(copy_sample(folder, name, "keyed"), stamp)


class TestFindPlace:
    """Tests of :func:`songsheets.commands.import_song.find_place`."""

    def test_a_folder_with_no_source_gets_one_named_after_it(self, songs: Path) -> None:
        """When the song folder has no source, find_place should target <folder name>.cho.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        chart = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")

        # Act
        place = find_place(Request(chart), songs)

        # Assert
        assert place == Place(folder.resolve(), folder.resolve() / "Lorem Ipsum.cho", folder)

    @pytest.mark.parametrize("name", ["Lorem Ipsum - #.DOCX", "Lorem Ipsum.doc", "notes.txt"])
    def test_a_docx_doc_or_txt_name_is_accepted(self, songs: Path, name: str) -> None:
        """When the file is a .docx, .doc or .txt in any letter case, find_place should accept it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, name, "numbers")

        # Act
        place = find_place(Request(file), songs)

        # Assert
        assert place.folder == folder.resolve()

    def test_a_missing_file_is_refused(self, songs: Path) -> None:
        """When the file does not exist, located_request should refuse it as no such file.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        before = listing(songs / "Lorem Ipsum")

        # Act / Assert
        with pytest.raises(CommandError, match="no such file"):
            find_place(
                located_request(Request(songs / "Lorem Ipsum" / "Missing.docx"), songs), songs
            )
        assert listing(songs / "Lorem Ipsum") == before

    def test_a_folder_given_as_the_file_is_refused(self, songs: Path) -> None:
        """When the file is a folder, find_place should refuse it as not a file.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        before = listing(songs / "Lorem Ipsum")

        # Act / Assert
        with pytest.raises(CommandError, match="not a file"):
            find_place(Request(songs / "Lorem Ipsum"), songs)
        assert listing(songs / "Lorem Ipsum") == before

    def test_another_file_type_is_refused(self, songs: Path) -> None:
        """When the file is a .pdf, find_place should say import reads three types only.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        file = folder / "notes.pdf"
        file.write_bytes(b"")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"import reads \.docx, \.doc and \.txt files only"):
            find_place(Request(file), songs)
        assert listing(folder) == before

    @pytest.mark.parametrize(
        "relative",
        [
            "Christmas songs",
            "Dolor Sit/_backups",
            "__About, Other/Template",
            "Dolor Sit/mashup- Lorem + Ipsum/mashup- Inner",
        ],
    )
    def test_a_file_outside_every_song_folder_is_refused(self, songs: Path, relative: str) -> None:
        """When the file is in a folder that is no song folder, find_place should refuse it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / relative
        file = copy_sample(folder, "Lorem - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match="not inside a song folder of the Songs folder"):
            find_place(Request(file), songs)
        assert listing(folder) == before

    def test_a_file_outside_the_songs_folder_is_refused(self, songs: Path, tmp_path: Path) -> None:
        """When the file is outside the Songs folder, find_place should refuse it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        file = copy_sample(tmp_path, "Lorem - #.docx", "numbers")
        before = listing(tmp_path)

        # Act / Assert
        with pytest.raises(CommandError, match="not inside a song folder of the Songs folder"):
            find_place(Request(file), songs)
        assert listing(tmp_path) == before

    def test_a_file_in_a_version_subfolder_is_refused(self, songs: Path) -> None:
        """When the file is in a version subfolder, find_place should say it is not built yet.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Dolor Sit" / "Lorem version"
        file = copy_sample(folder, "Dolor Sit - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=(
                "in a version subfolder of Dolor Sit; importing an arrangement is not built yet"
            ),
        ):
            find_place(Request(file), songs)
        assert listing(folder) == before

    @pytest.mark.parametrize(
        "relative", ["Dolor Sit/mashup- Lorem + Ipsum", "Christmas songs/Amet Consectetur"]
    )
    def test_a_mashup_or_container_song_folder_is_the_place(
        self, songs: Path, relative: str
    ) -> None:
        """When the file is in a mashup or a container's song folder, find_place should use it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs, relative)
        file = copy_sample(folder, "Lorem - #.docx", "numbers")

        # Act
        place = find_place(Request(file), songs)

        # Assert
        assert place == Place(folder.resolve(), folder.resolve() / f"{folder.name}.cho", folder)

    def test_a_relative_file_path_is_resolved_against_the_current_folder(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file path is relative, find_place should resolve it against the current folder.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        monkeypatch.chdir(folder)

        # Act
        place = find_place(Request(Path("Lorem Ipsum - #.docx")), songs)

        # Assert
        assert place.folder == folder.resolve()

    def test_a_missing_words_file_is_refused(self, songs: Path) -> None:
        """When the --words file does not exist, find_place should refuse it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        request = Request(file, words=folder / "Missing - lyrics.docx")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"--words.*no such file"):
            find_place(request, songs)
        assert listing(folder) == before

    def test_a_words_file_that_is_not_a_docx_is_refused(self, songs: Path) -> None:
        """When the --words file is a .txt, find_place should say it must be a .docx sheet.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        words = folder / "words.txt"
        words.write_text("Lorem ipsum\n", encoding="utf-8")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"--words.*must be a \.docx lyrics sheet"):
            find_place(Request(file, words=words), songs)
        assert listing(folder) == before

    def test_a_words_path_that_is_a_folder_is_refused(self, songs: Path) -> None:
        """When the --words path is a folder, find_place should refuse it as not a file.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        words = folder / "Lorem words"
        words.mkdir()
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"--words .*Lorem words: not a file"):
            find_place(Request(file, words=words), songs)
        assert listing(folder) == before

    def test_a_file_directly_in_the_songs_folder_is_refused(self, songs: Path) -> None:
        """When the file is directly in the Songs folder, find_place should refuse it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        file = copy_sample(songs, "Lorem - #.docx", "numbers")
        before = listing(songs)

        # Act / Assert
        with pytest.raises(CommandError, match="not inside a song folder of the Songs folder"):
            find_place(Request(file), songs)
        assert listing(songs) == before

    def test_a_source_in_another_letter_case_counts_as_the_source(self, songs: Path) -> None:
        """When the source's name differs in letter case, find_place should treat it as the source.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        (folder / "Lorem Ipsum.cho").rename(folder / "lOREM iPSUM.cho")
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"already has a song source, lOREM iPSUM\.cho"):
            find_place(Request(file), songs)
        assert listing(folder) == before

    def test_the_file_is_checked_before_the_words_file(self, songs: Path) -> None:
        """When the file is in no song folder and --words is missing, the file should be refused.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Christmas songs"
        file = copy_sample(folder, "Lorem - #.docx", "numbers")
        request = Request(file, words=folder / "Missing - lyrics.docx")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match="not inside a song folder of the Songs folder"):
            find_place(request, songs)
        assert listing(folder) == before

    @pytest.mark.parametrize("as_name", [None, "Lorem Ipsum (import).cho"])
    def test_a_folder_named_like_the_source_is_refused(
        self, songs: Path, as_name: str | None
    ) -> None:
        """When a folder is named like the source, find_place should refuse, with or without --as.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        (folder / "Lorem Ipsum.cho").mkdir()
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"Lorem Ipsum\.cho: is a folder, not a song source"):
            find_place(Request(file, as_name=as_name), songs)
        assert listing(folder) == before

    def test_a_song_folder_reached_through_a_link_is_named_by_its_entry(
        self, songs: Path, tmp_path: Path
    ) -> None:
        """When a song folder is a link, find_place should name the source after the link.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        real = tmp_path / "elsewhere" / "Real Name"
        real.mkdir(parents=True)
        entry = songs / "Linked Name"
        try:
            entry.symlink_to(real, target_is_directory=True)
        except OSError:
            if sys.platform != "win32":
                pytest.skip("links cannot be made here")
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(entry), str(real)],
                check=True,
                capture_output=True,
            )
        file = copy_sample(entry, "Linked Name - #.docx", "numbers")

        # Act
        place = find_place(Request(file), songs)

        # Assert
        assert place == Place(real.resolve(), real.resolve() / "Linked Name.cho", entry)

    def test_a_folder_with_a_source_is_not_changed_without_as(self, songs: Path) -> None:
        """When the folder has a source and no --as is given, find_place should refuse and say --as.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"already has a song source, Lorem Ipsum\.cho, which was not changed.*--as",
        ):
            find_place(Request(file), songs)
        assert listing(folder) == before

    def test_as_in_a_folder_with_no_source_is_refused(self, songs: Path) -> None:
        """When --as is given and the folder has no source, find_place should refuse.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match="--as: Lorem Ipsum has no song source yet"):
            find_place(Request(file, as_name="Lorem Ipsum (import).cho"), songs)
        assert listing(folder) == before

    @pytest.mark.parametrize("as_name", ["sub/x.cho", "x.txt", "Lorem Ipsum.cho"])
    def test_a_bad_as_name_is_refused(self, songs: Path, as_name: str) -> None:
        """When --as names a path, another type or an existing file, find_place should refuse.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        # Act / Assert
        with pytest.raises(CommandError, match=r"^--as"):
            find_place(Request(file, as_name=as_name), songs)
        assert listing(folder) == before

    def test_as_naming_an_existing_file_says_import_never_replaces(self, songs: Path) -> None:
        """When --as names an existing file, find_place should say import never replaces one.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"already exists in Lorem Ipsum; import never replaces a source or file",
        ) as caught:
            find_place(Request(file, as_name="Lorem Ipsum.cho"), songs)
        assert "--overwrite" not in str(caught.value)

    def test_as_gives_the_target_beside_the_source(self, songs: Path) -> None:
        """When --as names a new .cho in a folder with a source, find_place should target it.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")

        # Act
        place = find_place(Request(file, as_name="Lorem Ipsum (import).cho"), songs)

        # Assert
        assert place.target == folder.resolve() / "Lorem Ipsum (import).cho"

    def test_a_songs_folder_that_cannot_be_listed_is_refused(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the Songs folder cannot be listed, find_place should refuse and write nothing.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)

        def failing(root: Path) -> Iterator[Path]:
            raise OSError("denied")

        monkeypatch.setattr("songsheets.commands.import_song.song_folders", failing)

        # Act / Assert
        with pytest.raises(CommandError, match="could not be listed: denied"):
            find_place(Request(file), songs)
        assert listing(folder) == before

    def test_a_folder_that_cannot_be_listed_for_the_source_is_refused(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder cannot be listed to look for the source, find_place should refuse.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)
        real_song_folders = song_folders
        real_iterdir = Path.iterdir
        armed: list[bool] = []

        def song_folders_then_arm(root: Path) -> Iterator[Path]:
            found = list(real_song_folders(root))
            armed.append(True)
            return iter(found)

        def failing_iterdir(self: Path) -> object:
            if armed and self == folder.resolve():
                raise OSError("denied")
            return real_iterdir(self)

        monkeypatch.setattr("songsheets.commands.import_song.song_folders", song_folders_then_arm)
        monkeypatch.setattr(Path, "iterdir", failing_iterdir)

        # Act / Assert
        with pytest.raises(CommandError, match="could not be listed: denied"):
            find_place(Request(file), songs)
        monkeypatch.undo()
        assert listing(folder) == before

    def test_a_file_that_cannot_be_checked_is_refused(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When checking the file raises an operating system error, find_place should refuse.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        before = listing(folder)
        real_is_file = Path.is_file

        def failing_is_file(self: Path) -> bool:
            if self.name == file.name:
                raise OSError("denied")
            return real_is_file(self)

        monkeypatch.setattr(Path, "is_file", failing_is_file)

        # Act / Assert
        with pytest.raises(CommandError, match=r"Lorem Ipsum - #\.docx: cannot be read: denied"):
            find_place(Request(file), songs)
        monkeypatch.undo()
        assert listing(folder) == before

    def test_a_file_and_a_words_file_relative_to_the_songs_folder_are_found(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When both paths are relative to the Songs folder, find_place should find them.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        copy_sample(folder, "Lorem Ipsum - lyrics.docx", "keyed")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        monkeypatch.chdir(elsewhere)
        request = Request(
            Path("Lorem Ipsum") / "Lorem Ipsum - #.docx",
            words=Path("Lorem Ipsum") / "Lorem Ipsum - lyrics.docx",
        )

        # Act
        place = find_place(located_request(request, songs), songs)

        # Assert
        assert place.folder == folder.resolve()

    def test_a_words_file_found_nowhere_names_both_places(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a relative --words file is in neither place, find_place should say both.

        Function under test: :func:`songsheets.commands.import_song.find_place`
        """
        # Arrange
        folder = sourceless(songs)
        file = copy_sample(folder, "Lorem Ipsum - #.docx", "numbers")
        monkeypatch.chdir(tmp_path)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"^--words Missing\.docx: no such file, here or in the Songs folder$",
        ):
            find_place(located_request(Request(file, words=Path("Missing.docx")), songs), songs)


class TestPlainKeyedCharts:
    """Tests of :func:`songsheets.commands.import_song.plain_keyed_charts`."""

    def test_the_newest_chart_comes_first(self, tmp_path: Path) -> None:
        """When two keyed charts were saved at different times, the newer should come first.

        Function under test: :func:`songsheets.commands.import_song.plain_keyed_charts`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - G.docx", 1_000_000)
        keyed(tmp_path, "Lorem Ipsum - A.docx", 2_000_000)

        # Act
        found = plain_keyed_charts(tmp_path, tmp_path.name)

        # Assert
        assert [path.name for path, _ in found] == ["Lorem Ipsum - A.docx", "Lorem Ipsum - G.docx"]

    def test_charts_saved_in_the_same_second_come_later_name_first(self, tmp_path: Path) -> None:
        """When two charts were saved in the same second, the later name should come first.

        Function under test: :func:`songsheets.commands.import_song.plain_keyed_charts`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - A.docx")
        keyed(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = plain_keyed_charts(tmp_path, tmp_path.name)

        # Assert
        assert [path.name for path, _ in found] == ["Lorem Ipsum - G.docx", "Lorem Ipsum - A.docx"]

    def test_a_same_second_tie_ignores_letter_case(self, tmp_path: Path) -> None:
        """When two charts were saved in the same second, the later name should win ignoring case.

        Function under test: :func:`songsheets.commands.import_song.plain_keyed_charts`
        """
        # Arrange
        keyed(tmp_path, "a Lorem - G.docx")
        keyed(tmp_path, "B Lorem - A.docx")

        # Act
        found = plain_keyed_charts(tmp_path, tmp_path.name)

        # Assert
        assert [path.name for path, _ in found] == ["B Lorem - A.docx", "a Lorem - G.docx"]

    def test_the_fraction_of_a_second_does_not_order_charts(self, tmp_path: Path) -> None:
        """When two charts differ only in a fraction of a second, the name should order them.

        Function under test: :func:`songsheets.commands.import_song.plain_keyed_charts`
        """
        # Arrange
        first = copy_sample(tmp_path, "Lorem Ipsum - A.docx", "keyed")
        second = copy_sample(tmp_path, "Lorem Ipsum - G.docx", "keyed")
        os.utime(first, (1_000_000.9, 1_000_000.9))
        os.utime(second, (1_000_000.1, 1_000_000.1))

        # Act
        found = plain_keyed_charts(tmp_path, tmp_path.name)

        # Assert
        assert [path.name for path, _ in found] == ["Lorem Ipsum - G.docx", "Lorem Ipsum - A.docx"]

    @pytest.mark.parametrize(
        "name",
        [
            "Lorem Ipsum - G (large print).docx",
            "Lorem Ipsum - C alt. 2.docx",
            "Lorem Ipsum (blues) - G.docx",
            "Lorem Ipsum - #.docx",
            "~$rem Ipsum - G.docx",
        ],
    )
    def test_a_chart_with_a_note_or_no_key_is_not_plain(self, tmp_path: Path, name: str) -> None:
        """When a chart's name has a note, no key or Word's lock prefix, it should be left out.

        Function under test: :func:`songsheets.commands.import_song.plain_keyed_charts`
        """
        # Arrange
        keyed(tmp_path, name)

        # Act
        found = plain_keyed_charts(tmp_path, tmp_path.name)

        # Assert
        assert found == []


class TestReferenceKey:
    """Tests of :func:`songsheets.commands.import_song.reference_key`."""

    def test_the_newest_plain_keyed_chart_gives_the_key(self, tmp_path: Path) -> None:
        """When two keyed charts exist, reference_key should give the newer one's key.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - G.docx", 1_000_000)
        keyed(tmp_path, "Lorem Ipsum - A.docx", 2_000_000)

        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lambda _: None)

        # Assert
        assert found == ("A", "Lorem Ipsum - A.docx")

    def test_two_charts_saved_in_the_same_second_give_the_later_name(self, tmp_path: Path) -> None:
        """When two charts were saved in the same second, reference_key should use the later name.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - A.docx")
        keyed(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lambda _: None)

        # Assert
        assert found == ("G", "Lorem Ipsum - G.docx")

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - Bm.docx", "Bm"),
            ("Lorem Ipsum - G#.docx", "G#"),
            ("Lorem Ipsum - D,E.docx", "D"),
            ("Lorem Ipsum - G.doc", "G"),
        ],
    )
    def test_a_minor_key_a_key_pair_and_a_doc_chart_count(
        self, tmp_path: Path, name: str, expected: str
    ) -> None:
        """When the only chart has a minor key, two keys or a .doc type, it should be used.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Arrange
        keyed(tmp_path, name)

        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lambda _: None)

        # Assert
        assert found == (expected, name)

    def test_charts_that_are_not_plain_give_no_key(self, tmp_path: Path) -> None:
        """When no chart is a plain keyed chart, reference_key should give None.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Arrange
        for name in (
            "Lorem Ipsum - G (large print).docx",
            "Lorem Ipsum - C alt. 2.docx",
            "Lorem Ipsum (blues) - G.docx",
            "Lorem Ipsum - #.docx",
            "~$rem Ipsum - G.docx",
        ):
            keyed(tmp_path, name)

        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lambda _: None)

        # Assert
        assert found is None

    def test_a_key_the_source_refuses_is_passed_over_with_a_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the newest chart's key is refused, reference_key should echo why and use the next.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - G.docx", 1_000_000)
        keyed(tmp_path, "Lorem Ipsum - A.docx", 2_000_000)

        monkeypatch.setattr(import_module, "source_key", refuse_key("A"))
        lines: list[str] = []

        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lines.append)

        # Assert
        assert found == ("G", "Lorem Ipsum - G.docx")
        assert len(lines) == 1
        assert lines[0].startswith("not used for the key: Lorem Ipsum - A.docx")

    def test_a_folder_with_no_chart_gives_none(self, tmp_path: Path) -> None:
        """When the folder holds no chart, reference_key should give None.

        Function under test: :func:`songsheets.commands.import_song.reference_key`
        """
        # Act
        found = reference_key(tmp_path, tmp_path.name, echo=lambda _: None)

        # Assert
        assert found is None


class TestSheetHint:
    """Tests of :func:`songsheets.commands.import_song.sheet_hint`."""

    def test_a_congregation_sheet_by_its_name(self, tmp_path: Path) -> None:
        """When the name says congregation sheet, sheet_hint should give CONGREGATION_SHEET.

        Function under test: :func:`songsheets.commands.import_song.sheet_hint`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - lyrics (congregation sheet).docx", "lyrics")

        # Act
        hint = sheet_hint(path)

        # Assert
        assert hint is SourceKind.CONGREGATION_SHEET

    def test_a_plain_lyrics_sheet_beside_a_ppt_lyrics_sheet_is_a_congregation_sheet(
        self, tmp_path: Path
    ) -> None:
        """When a plain lyrics sheet is beside a PPT sheet, sheet_hint should say congregation.

        Function under test: :func:`songsheets.commands.import_song.sheet_hint`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - lyrics.docx", "lyrics")
        copy_sample(tmp_path, "Lorem Ipsum - PPT lyrics.docx", "lyrics")

        # Act
        hint = sheet_hint(path)

        # Assert
        assert hint is SourceKind.CONGREGATION_SHEET

    def test_a_ppt_lyrics_sheet_is_a_slide_sheet(self, tmp_path: Path) -> None:
        """When the name ends in PPT lyrics, sheet_hint should give SLIDE_SHEET.

        Function under test: :func:`songsheets.commands.import_song.sheet_hint`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - PPT lyrics.docx", "lyrics")

        # Act
        hint = sheet_hint(path)

        # Assert
        assert hint is SourceKind.SLIDE_SHEET

    @pytest.mark.parametrize(
        "name", ["Lorem Ipsum - lyrics.docx", "Lorem Ipsum - G.docx", "notes.txt", "Odd name.docx"]
    )
    def test_a_name_that_settles_nothing_gives_none(self, tmp_path: Path, name: str) -> None:
        """When a lone plain lyrics sheet, a chart or an odd name is given, it should give None.

        Function under test: :func:`songsheets.commands.import_song.sheet_hint`
        """
        # Arrange
        path = copy_sample(tmp_path, name, "lyrics")

        # Act
        hint = sheet_hint(path)

        # Assert
        assert hint is None


class TestFolderLyricsSheet:
    """Tests of :func:`songsheets.commands.import_song.folder_lyrics_sheet`."""

    def test_a_slide_sheet_wins_over_a_newer_congregation_sheet(self, tmp_path: Path) -> None:
        """When both kinds exist, folder_lyrics_sheet should give the slide sheet.

        Function under test: :func:`songsheets.commands.import_song.folder_lyrics_sheet`
        """
        # Arrange
        slide = saved(copy_sample(tmp_path, "Lorem Ipsum - lyrics.docx", "lyrics"), 1_000_000)
        saved(
            copy_sample(tmp_path, "Lorem Ipsum - lyrics (congregation sheet).docx", "lyrics"),
            2_000_000,
        )

        # Act
        found = folder_lyrics_sheet(tmp_path)

        # Assert
        assert found == slide

    def test_in_an_older_folder_the_ppt_lyrics_sheet_is_the_slide_sheet(
        self, tmp_path: Path
    ) -> None:
        """When a folder holds PPT lyrics and plain lyrics, folder_lyrics_sheet gives PPT lyrics.

        Function under test: :func:`songsheets.commands.import_song.folder_lyrics_sheet`
        """
        # Arrange
        slide = saved(copy_sample(tmp_path, "Lorem Ipsum - PPT lyrics.docx", "lyrics"), 1_000_000)
        saved(copy_sample(tmp_path, "Lorem Ipsum - lyrics.docx", "lyrics"), 2_000_000)

        # Act
        found = folder_lyrics_sheet(tmp_path)

        # Assert
        assert found == slide

    def test_only_a_congregation_sheet_is_given(self, tmp_path: Path) -> None:
        """When only a congregation sheet exists, folder_lyrics_sheet should give it.

        Function under test: :func:`songsheets.commands.import_song.folder_lyrics_sheet`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - lyrics (congregation sheet).docx", "lyrics")
        keyed(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = folder_lyrics_sheet(tmp_path)

        # Assert
        assert found == path

    def test_no_lyrics_sheet_gives_none(self, tmp_path: Path) -> None:
        """When the folder holds no lyrics sheet, folder_lyrics_sheet should give None.

        Function under test: :func:`songsheets.commands.import_song.folder_lyrics_sheet`
        """
        # Arrange
        keyed(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        found = folder_lyrics_sheet(tmp_path)

        # Assert
        assert found is None


class TestLocated:
    """Tests of :func:`songsheets.commands.import_song.located`."""

    def test_a_path_found_where_the_command_runs_is_used_as_given(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a relative path exists in the working directory, located should return it as is.

        Function under test: :func:`songsheets.commands.import_song.located`
        """
        # Arrange
        here = tmp_path / "here"
        here.mkdir()
        (here / "Lorem.docx").write_bytes(b"")
        (songs / "Lorem.docx").write_bytes(b"")
        monkeypatch.chdir(here)

        # Act
        found = located(Path("Lorem.docx"), songs)

        # Assert
        assert found == Path("Lorem.docx")

    def test_a_path_found_only_in_the_songs_folder_is_joined_to_it(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a relative path exists only in the Songs folder, located should join them.

        Function under test: :func:`songsheets.commands.import_song.located`
        """
        # Arrange
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        monkeypatch.chdir(elsewhere)
        relative = Path("Lorem Ipsum") / "Lorem Ipsum.cho"

        # Act
        found = located(relative, songs)

        # Assert
        assert found == songs / relative

    def test_a_relative_path_found_nowhere_names_both_places(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a relative path is in neither place, located should say both were tried.

        Function under test: :func:`songsheets.commands.import_song.located`
        """
        # Arrange
        monkeypatch.chdir(tmp_path)

        # Act / Assert
        with pytest.raises(
            CommandError,
            match=r"Missing\.docx: no such file, here or in the Songs folder$",
        ):
            located(Path("Missing.docx"), songs)

    def test_a_full_path_found_nowhere_is_not_looked_for_twice(self, songs: Path) -> None:
        """When a full path does not exist, located should not mention the Songs folder.

        Function under test: :func:`songsheets.commands.import_song.located`
        """
        # Arrange
        missing = songs / "Missing.docx"

        # Act / Assert
        with pytest.raises(CommandError) as raised:
            located(missing, songs)
        assert str(raised.value) == f"{missing}: no such file"

    def test_a_path_the_system_cannot_check_is_a_refusal(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the operating system cannot say whether a path exists, located should refuse.

        Function under test: :func:`songsheets.commands.import_song.located`
        """

        # Arrange
        def failing_exists(self: Path) -> bool:
            raise OSError("denied")

        monkeypatch.setattr(Path, "exists", failing_exists)

        # Act / Assert
        with pytest.raises(CommandError) as raised:
            located(Path("Lorem.docx"), songs)
        assert str(raised.value) == "Lorem.docx: cannot be read: denied"


class TestLocatedRequest:
    """Tests of :func:`songsheets.commands.import_song.located_request`."""

    def test_a_file_the_system_cannot_check_is_a_refusal(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file cannot be checked, located_request should refuse naming the file.

        Function under test: :func:`songsheets.commands.import_song.located_request`
        """

        # Arrange
        def failing_exists(self: Path) -> bool:
            raise OSError("denied")

        monkeypatch.setattr(Path, "exists", failing_exists)

        # Act / Assert
        with pytest.raises(CommandError, match=r"^Lorem\.docx: cannot be read: denied$"):
            located_request(Request(Path("Lorem.docx")), songs)

    def test_a_words_file_that_cannot_be_checked_is_left_as_given(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When only the --words file cannot be checked, located_request should leave it as given.

        Function under test: :func:`songsheets.commands.import_song.located_request`
        """
        # Arrange
        chart = songs / "Lorem Ipsum" / "Lorem Ipsum - G.docx"
        words = Path("Lyrics.docx")
        real_exists = Path.exists

        def failing_exists(self: Path) -> bool:
            if self == words:
                raise OSError("denied")
            return real_exists(self)

        monkeypatch.setattr(Path, "exists", failing_exists)
        chart.write_bytes(b"")

        # Act
        found = located_request(Request(chart, words=words), songs)

        # Assert
        assert found == Request(chart, words=words)

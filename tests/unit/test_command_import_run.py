"""Tests of `sheets import` from reading on: what it prints, writes and refuses."""

from __future__ import annotations

import argparse
import contextlib
import re
import shutil
import zipfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest

from songsheets import chordpro, cli, compose, files
from songsheets.chordpro import LineKind, Section
from songsheets.commands import CommandError
from songsheets.commands import import_song as import_module
from songsheets.commands.build import LEGEND
from songsheets.commands.import_song import Request, run_import
from songsheets.docx_io import Line as DocxLine
from songsheets.docx_io import Run, to_bytes
from songsheets.importers import Imported, ImportOptions, import_file
from songsheets.render import Page, RenderError, process
from tests.build_tree import font_width_draw
from tests.chart_helpers import authors, ccli, chart, spacer, title
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES, copy_sample, write_docx
from tests.import_helpers import (
    OPTIONS,
    add_footer,
    add_line_the_build_lacks,
    lorem_songs,
    refuse_key,
    saved,
    sourceless,
    write_built,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

KEYED = "Lorem Ipsum - G.docx"
NUMBERS = "Lorem Ipsum - #.docx"
SLIDE_SHEET = "Lorem Ipsum - PPT lyrics.docx"
CONGREGATION_SHEET = "Lorem Ipsum - lyrics (congregation sheet).docx"
WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CHORDS_TEXT = "Lorem Ipsum\nDolor Sit\n\nVerse 1\nG         C\nLorem ipsum dolor sit\n"
"""A chords-over-words text file: a header and one verse of one line."""


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder; every song folder in it has a source."""
    return lorem_songs(tmp_path)


def copy_as_docx(source: Path, folder: Path) -> Path:
    """Stand in for LibreOffice: copy the keyed Lorem chart into ``folder`` as a .docx."""
    path = folder / f"{source.stem}.docx"
    shutil.copy(FIXTURES / "lorem-sample-keyed.docx", path)
    return path


def quoted_three_words(printed: list[str], lyrics: list[str]) -> list[str]:
    """Return each printed line that holds three words in a row of one lyric line."""
    triples = {
        tuple(words[index : index + 3])
        for words in (re.findall(r"\w+", line.lower()) for line in lyrics)
        for index in range(len(words) - 2)
    }
    return [
        line
        for line in printed
        if any(
            tuple(words[index : index + 3]) in triples
            for words in [re.findall(r"\w+", line.lower())]
            for index in range(len(words) - 2)
        )
    ]


def spy_on_work_folders(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Record each work folder the command makes; the list fills as the command runs."""
    made: list[Path] = []
    real = process.work_folder

    @contextlib.contextmanager
    def spy(**options: bool) -> Iterator[Path]:
        with real(**options) as folder:
            made.append(folder)
            yield folder

    monkeypatch.setattr(import_module, "work_folder", spy)
    return made


def run(
    songs: Path,
    file: Path,
    *,
    words: Path | None = None,
    as_name: str | None = None,
    draw: Callable[[Path], Sequence[Page]] = font_width_draw,
    to_docx: Callable[[Path, Path], Path] = copy_as_docx,
) -> tuple[int, list[str]]:
    """Run the import of ``file`` with the font-width drawing; return status and lines.

    Every run also holds to rule 7.1: no printed line quotes three words in a row of a lyric
    line of the source it wrote.
    """
    printed: list[str] = []
    status = run_import(
        Request(file, words, as_name),
        songs,
        license_number=LICENSE,
        echo=printed.append,
        draw=draw,
        to_docx=to_docx,
    )
    lyrics: list[str] = []
    for path in songs.rglob("*.cho"):
        for item in chordpro.read_file(path).body:
            lines = item.lines if isinstance(item, Section) else (item,)
            lyrics += [line.lyric for line in lines if line.kind is LineKind.LYRIC]
    assert quoted_three_words(printed, lyrics) == []
    return status, printed


def lyrics_sheet(path: Path, *blocks: Sequence[str]) -> Path:
    """Write a Word lyrics sheet of ``blocks`` (a block is lines, blank-separated) at ``path``."""
    body: list[DocxLine] = []
    for block in blocks:
        body += [DocxLine(runs=(Run(text, 14),), break_size=14) for text in block]
        body.append(spacer())
    document = chart(title("Lorem Ipsum"), authors("Dolor Sit"), spacer(), *body, ccli())
    path.write_bytes(to_bytes(document))
    return path


class TestRunImport:
    """Tests of :func:`songsheets.commands.import_song.run_import`."""

    def test_a_numbers_chart_becomes_the_folders_source(self, songs: Path) -> None:
        """When a numbers chart is imported into a folder with no source, it should be written.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        (folder / "Lorem Ipsum.cho").unlink()
        chart_path = write_built(folder, numbers=True)
        write_built(folder, numbers=False)  # Lorem Ipsum - G.docx gives the reference key
        before = chart_path.read_bytes()

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        source = folder / "Lorem Ipsum.cho"
        assert status == 0
        assert printed[0] == "Lorem Ipsum/"
        assert printed[1] == "  read: Lorem Ipsum - #.docx (house chart, in numbers)"
        assert printed[2] == (
            "  key: G, from Lorem Ipsum - G.docx (the folder's newest plain keyed chart)"
        )
        assert printed[-1] == "  Lorem Ipsum.cho: written"
        assert chordpro.read(source.read_text(encoding="utf-8")).key == "G"
        assert source.read_bytes().count(b"\r") == 0
        assert chart_path.read_bytes() == before

    def test_the_written_file_reads_back_as_the_imported_song(self, songs: Path) -> None:
        """When a chart is imported, run_import should write the song import_file gives.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        # Act
        run(songs, chart_path)

        # Assert
        written = chordpro.read_file(folder / "Lorem Ipsum.cho")
        assert written == import_file(chart_path, OPTIONS).song

    @pytest.mark.parametrize(
        ("relative", "first"),
        [
            ("Dolor Sit/mashup- Lorem + Ipsum", "Dolor Sit/mashup- Lorem + Ipsum/"),
            ("Christmas songs/Amet Consectetur", "Christmas songs/Amet Consectetur/"),
        ],
    )
    def test_the_first_line_is_the_folder_under_the_songs_folder(
        self, songs: Path, relative: str, first: str
    ) -> None:
        """When the folder is a mashup or in a container, the first line should show its path.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs, relative)
        chart_path = write_built(folder, numbers=False)

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert printed[0] == first
        assert (folder / f"{folder.name}.cho").is_file()

    def test_as_writes_a_second_source_and_leaves_the_first_as_it_was(self, songs: Path) -> None:
        """When --as names a file, run_import should write it and not touch the source.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = songs / "Lorem Ipsum"
        source = folder / "Lorem Ipsum.cho"
        source_bytes = source.read_bytes()
        chart_path = write_built(folder, numbers=False)

        # Act
        status, printed = run(songs, chart_path, as_name="Lorem Ipsum (import).cho")

        # Assert
        written = folder / "Lorem Ipsum (import).cho"
        assert status == 0
        assert source.read_bytes() == source_bytes
        assert "x_arrangement" not in written.read_text(encoding="utf-8")
        assert printed[-1] == "  Lorem Ipsum (import).cho: written"

    @pytest.mark.parametrize(
        ("keyed_name", "expected"),
        [
            (
                "Lorem Ipsum - Bm.docx",
                "  key: D, from Bm, the key of Lorem Ipsum - Bm.docx "
                "(the folder's newest plain keyed chart)",
            ),
            (
                "Lorem Ipsum - G#.docx",
                "  key: Ab, from G#, the key of Lorem Ipsum - G#.docx "
                "(the folder's newest plain keyed chart)",
            ),
            (
                "Lorem Ipsum - D,E.docx",
                "  key: D, from Lorem Ipsum - D,E.docx (the folder's newest plain keyed chart)",
            ),
            (
                "Lorem Ipsum - G.doc",
                "  key: G, from Lorem Ipsum - G.doc (the folder's newest plain keyed chart)",
            ),
            (None, "  key: C (the folder has no plain keyed chart)"),
        ],
    )
    def test_a_numbers_chart_prints_where_its_key_came_from(
        self, songs: Path, keyed_name: str | None, expected: str
    ) -> None:
        """When a numbers chart is imported, run_import should say where its key came from.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=True)
        if keyed_name is not None:
            copy_sample(folder, keyed_name, "keyed")

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert printed[2] == expected

    def test_a_keyed_chart_prints_the_importers_key_origin(self, songs: Path) -> None:
        """When a keyed chart is imported, run_import should print its key origin.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        origin = import_file(chart_path, OPTIONS).key_origin

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert origin is not None
        assert printed[2] == f"  key: {origin}"

    def test_a_lyrics_sheet_has_no_key(self, songs: Path) -> None:
        """When a lyrics sheet is imported, run_import should print that it has no key.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        sheet = copy_sample(folder, SLIDE_SHEET, "lyrics")

        # Act
        _, printed = run(songs, sheet)

        # Assert
        assert printed[2] == "  key: none (words only)"

    def test_the_counts_are_those_of_the_imported_song(self, songs: Path) -> None:
        """When a chart is imported, run_import should count its sections and chords.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        song = import_file(chart_path, OPTIONS).song
        sections = [item for item in song.body if isinstance(item, Section)]
        chords = sum(
            len(line.chords) for item in sections for line in item.lines if line.chords
        ) + sum(
            1
            for item in sections
            for line in item.lines
            if line.kind is LineKind.CHORDS_ONLY
            for token in line.tokens
            if token != "|" and not token.startswith("*")
        )
        annotations = sum(
            mark.annotation for item in sections for line in item.lines for mark in line.chords
        )

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert f"  sections: {len(sections)}; chords: {chords - annotations}" in printed

    def test_a_lyrics_sheet_has_sections_and_no_chords(self, songs: Path) -> None:
        """When a lyrics sheet is imported, run_import should print its sections and no chords.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        sheet = copy_sample(folder, SLIDE_SHEET, "lyrics")
        sections = sum(isinstance(item, Section) for item in import_file(sheet, OPTIONS).song.body)

        # Act
        _, printed = run(songs, sheet)

        # Assert
        assert f"  sections: {sections}; no chords" in printed

    def test_a_note_line_does_not_add_chords_to_the_count(self, songs: Path) -> None:
        """When a source has a note line `intro: [G] [C]`, run_import should not count its chords.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        song = chordpro.read(
            "{title: Lorem Ipsum}\n{key: G}\n\n{start_of_verse: Verse 1}\n"
            "{comment_italic: intro: [G] [C]}\n[G]Lorem ipsum [C]dolor\nSit amet\n"
            "{end_of_verse}\n"
        )
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
        chart_path = folder / KEYED
        chart_path.write_bytes(to_bytes(built.document))

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert "  sections: 1; chords: 2" in printed

    def test_a_chart_with_notes_lists_each_note(self, songs: Path) -> None:
        """When the importer notes something, run_import should list each note under notes.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        text = folder / "Lorem Ipsum - C.txt"
        text.write_bytes(b"Lorem\r\n\r\nVerse 1\r\nC\r\nLorem\x92s ipsum\r\n")
        notes = [str(note) for note in import_file(text, OPTIONS).notes]

        # Act
        _, printed = run(songs, text)

        # Assert
        start = printed.index("  notes:")
        assert len(notes) >= 2
        assert printed[start + 1 : start + 1 + len(notes)] == [f"    {note}" for note in notes]

    def test_a_chart_with_no_notes_says_none(self, songs: Path) -> None:
        """When the importer notes nothing, run_import should print `notes: none`.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        chart_path = write_built(sourceless(songs), numbers=False, corrected=True)

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert "  notes: none" in printed

    def test_what_was_left_behind_is_counted_but_tabs_are_not_listed(self, songs: Path) -> None:
        """When a chart holds a picture, a comment and a tab, run_import should list the first two.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        runs_xml = (
            "<w:r><w:drawing/></w:r><w:r><w:commentReference w:id='0'/></w:r><w:r><w:tab/></w:r>"
        )
        with zipfile.ZipFile(chart_path) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        body = members["word/document.xml"].decode("utf-8")
        members["word/document.xml"] = body.replace("</w:p>", f"{runs_xml}</w:p>", 1).encode()
        with zipfile.ZipFile(chart_path, "w") as archive:
            for name, data in members.items():
                archive.writestr(name, data)

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert "  left behind: pictures 1, comments 1" in printed
        assert not any("tabs" in line and line.startswith("  left behind") for line in printed)

    def test_a_chart_with_nothing_left_behind_prints_no_such_line(self, songs: Path) -> None:
        """When nothing was left behind, run_import should print no `left behind:` line.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        chart_path = write_built(sourceless(songs), numbers=False)

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert not any(line.startswith("  left behind:") for line in printed)

    @pytest.mark.parametrize(
        ("names", "target", "expected"),
        [
            (
                ("Lorem Ipsum - lyrics.docx", SLIDE_SHEET),
                "Lorem Ipsum - lyrics.docx",
                "  read: Lorem Ipsum - lyrics.docx (congregation lyrics sheet, by its name)",
            ),
            (
                (SLIDE_SHEET,),
                SLIDE_SHEET,
                f"  read: {SLIDE_SHEET} (slide lyrics sheet, by its name)",
            ),
            (
                ("Lorem Ipsum - lyrics.docx",),
                "Lorem Ipsum - lyrics.docx",
                "  read: Lorem Ipsum - lyrics.docx (slide lyrics sheet)",
            ),
        ],
    )
    def test_a_lyrics_sheet_says_when_its_name_gave_the_kind(
        self, songs: Path, names: tuple[str, ...], target: str, expected: str
    ) -> None:
        """When a lyrics sheet is imported, run_import should say if its name gave the kind.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        for name in names:
            copy_sample(folder, name, "lyrics")

        # Act
        _, printed = run(songs, folder / target)

        # Assert
        assert printed[1] == expected

    def test_a_chart_beside_a_matching_sheet_has_no_line_divided(self, songs: Path) -> None:
        """When the folder's lyrics sheet divides nothing, run_import should say so.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        copy_sample(folder, "Lorem Ipsum - lyrics.docx", "lyrics")

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert "  compared with Lorem Ipsum - lyrics.docx: no line divided" in printed

    def test_a_chart_line_the_sheet_divides_is_listed(self, songs: Path) -> None:
        """When the sheet divides a chart line in two, run_import should list the line.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        song = chordpro.read(
            "{title: Lorem Ipsum}\n{key: G}\n\n{start_of_verse: Verse 1}\n"
            "[G]Lorem ipsum dolor sit amet consectetur adipiscing elit\n{end_of_verse}\n"
        )
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
        chart_path = folder / KEYED
        chart_path.write_bytes(to_bytes(built.document))
        lyrics_sheet(
            folder / "Lorem Ipsum - lyrics.docx",
            ["Lorem ipsum dolor sit amet", "Consectetur adipiscing elit"],
        )

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        start = printed.index("  compared with Lorem Ipsum - lyrics.docx:")
        assert printed[start + 1] == (
            "    Verse 1, line 1: the lyrics sheet divides this line in two"
        )

    def test_a_sheet_that_cannot_be_imported_is_not_compared(self, songs: Path) -> None:
        """When the folder's lyrics sheet holds no text, run_import should say it was not compared.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        write_docx(folder / "Lorem Ipsum - lyrics.docx", [])

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert any(
            line.startswith("  not compared with Lorem Ipsum - lyrics.docx: ") for line in printed
        )

    def test_a_lyrics_sheet_is_not_compared_with_a_sheet(self, songs: Path) -> None:
        """When a lyrics sheet is imported, run_import should print no `compared with` line.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        sheet = copy_sample(folder, SLIDE_SHEET, "lyrics")

        # Act
        _, printed = run(songs, sheet)

        # Assert
        assert not any("compared with" in line and "round trip" not in line for line in printed)

    def test_a_folder_that_cannot_be_listed_for_its_sheet_stops_the_run(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder cannot be listed for a lyrics sheet, run_import should refuse.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        def failing(folder: Path) -> Path | None:
            raise OSError("disk")

        monkeypatch.setattr(import_module, "folder_lyrics_sheet", failing)

        # Act & Assert
        with pytest.raises(CommandError, match=r"could not be listed: disk"):
            run(songs, chart_path)
        assert not (folder / "Lorem Ipsum.cho").exists()

    def test_a_folder_that_cannot_be_listed_for_its_key_stops_the_run(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the folder cannot be listed for the reference key, run_import should refuse.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        def failing(folder: Path, folder_name: str, echo: object) -> tuple[str, str] | None:
            raise OSError("disk")

        monkeypatch.setattr(import_module, "reference_key", failing)

        # Act & Assert
        with pytest.raises(CommandError, match=r"could not be listed: disk"):
            run(songs, chart_path)

    def test_a_large_print_chart_is_imported_with_a_warning_and_no_round_trip(
        self, songs: Path
    ) -> None:
        """When a large print chart is imported, run_import should warn and skip the round trip.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = copy_sample(folder, "Lorem Ipsum - G (large print).docx", "keyed")

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert printed[2] == "  warning: a large print chart: its line cuts go into the source"
        assert printed[-2] == (
            "  round trip: not run: a large print chart is laid out at 14 pt, "
            "which is not built yet"
        )
        assert (folder / "Lorem Ipsum.cho").is_file()

    def test_a_partial_chart_is_imported_with_a_warning_and_a_round_trip(self, songs: Path) -> None:
        """When a chorus only chart is imported, run_import should warn and run the round trip.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = copy_sample(folder, "Lorem Ipsum - # chorus only.docx", "numbers")

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert printed[2] == (
            "  warning: a partial chart: the source lacks the sections it leaves out"
        )
        assert any(line.startswith("  round trip: built again as") for line in printed)

    def test_a_toolkit_built_chart_comes_back_with_only_the_four_corrected_chords_moved(
        self, songs: Path
    ) -> None:
        """When a toolkit-built chart is imported, the round trip should list only the four moved.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        before = sorted(path.name for path in folder.iterdir())

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert sorted(path.name for path in folder.iterdir()) == sorted(
            [*before, "Lorem Ipsum.cho"]
        )
        assert printed[-8:] == [
            "  round trip: built again as a keyed chart and compared with Lorem Ipsum - G.docx",
            "    4 chords moved",
            "    largest move: 10.01 pt",
            "    line 27 (Dolor sit): G moved 2.78 pt right",
            "    line 29 (Ut enim): G/B moved 10.01 pt right",
            "    line 35 (Duis aute): G/B moved 2.23 pt right",
            "    line 65 (Accusantium doloremque): Am moved 2.23 pt right",
            "  Lorem Ipsum.cho: written",
        ]

    def test_a_chord_that_moved_is_listed_and_the_status_stays_0(self, songs: Path) -> None:
        """When one chord stands elsewhere, run_import should list it and still write the source.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False, corrected=True)
        last_chord_moved(chart_path, chart_path)

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert "    1 chord moved" in printed
        assert "    line 7 (Lorem ipsum): C moved 3.34 pt right" in printed
        assert (folder / "Lorem Ipsum.cho").is_file()

    def test_a_drawing_that_fails_does_not_stop_the_import(self, songs: Path) -> None:
        """When the drawing fails, run_import should say so and still write the source.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        last_chord_moved(chart_path, chart_path)

        def stopped(path: Path) -> Sequence[Page]:
            raise RenderError("stopped")

        # Act
        status, printed = run(songs, chart_path, draw=stopped)

        # Assert
        assert status == 0
        assert "  round trip: not run: stopped" in printed
        assert (folder / "Lorem Ipsum.cho").is_file()

    def test_a_chart_with_a_footer_does_not_stop_the_import(self, songs: Path) -> None:
        """When the chart has a page footer, run_import should skip the round trip and write.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        add_footer(chart_path)

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 0
        assert any(line.startswith("  round trip: not run: ") for line in printed)
        assert (folder / "Lorem Ipsum.cho").is_file()

    def test_a_line_the_build_lacks_comes_with_the_legend(self, songs: Path) -> None:
        """When the chart has a line the build lacks, run_import should print the legend.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        add_line_the_build_lacks(chart_path)

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        heading = next(line for line in printed if line.startswith("  round trip: built again"))
        assert printed[printed.index(heading) + 3] == f"    {LEGEND}"

    def test_a_text_file_has_no_drawn_chart_to_compare_with(self, songs: Path) -> None:
        """When a text chart is imported, run_import should say it has nothing to compare with.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        text = folder / "Lorem Ipsum - G.txt"
        text.write_text(CHORDS_TEXT, encoding="utf-8")

        # Act
        status, printed = run(songs, text)

        # Assert
        assert status == 0
        assert printed[-2] == (
            "  round trip: not run: a text file has no drawn chart to compare with"
        )

    def test_a_lyrics_sheet_has_no_chords_to_round_trip(self, songs: Path) -> None:
        """When a lyrics sheet is imported, run_import should say the source has no chords.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        sheet = copy_sample(sourceless(songs), SLIDE_SHEET, "lyrics")

        # Act
        _, printed = run(songs, sheet)

        # Assert
        assert printed[-2] == "  round trip: not run: the source has no chords"

    def test_a_chart_in_a_folder_with_a_refused_key_chart_names_it(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a keyed chart's key is refused, a numbers chart should name it after `read:`.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=True)
        older = copy_sample(folder, KEYED, "keyed")
        newer = copy_sample(folder, "Lorem Ipsum - A.docx", "keyed")
        saved(older, 1_000_000)
        saved(newer, 2_000_000)

        monkeypatch.setattr(import_module, "source_key", refuse_key("A"))

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert printed[2] == "  not used for the key: Lorem Ipsum - A.docx: lorem ipsum"

    def test_a_keyed_chart_prints_no_line_on_a_refused_key_chart(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a keyed chart is imported, run_import should not print the refused charts.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        copy_sample(folder, "Lorem Ipsum - A.docx", "keyed")

        monkeypatch.setattr(import_module, "source_key", refuse_key("A"))

        # Act
        _, printed = run(songs, chart_path)

        # Assert
        assert not any(line.startswith("  not used for the key") for line in printed)

    def test_an_old_doc_chart_is_converted_and_read(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a .doc chart is imported, run_import should read its converted copy.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        old = folder / "Lorem Ipsum - G.doc"
        old.write_bytes(b"lorem ipsum")
        before = sorted(path.name for path in folder.iterdir())
        made = spy_on_work_folders(monkeypatch)

        # Act
        status, printed = run(songs, old)

        # Assert
        assert status == 0
        assert printed[1] == (
            "  read: Lorem Ipsum - G.doc (house chart, converted from .doc by LibreOffice)"
        )
        assert len(made) == 1
        assert not made[0].exists()
        assert any(line.startswith("  round trip: built again") for line in printed)
        assert old.read_bytes() == b"lorem ipsum"
        assert (folder / "Lorem Ipsum.cho").is_file()
        assert not (folder / KEYED).exists()
        assert sorted(path.name for path in folder.iterdir()) == sorted(
            [*before, "Lorem Ipsum.cho"]
        )

    @pytest.mark.parametrize("error", [RenderError("stopped"), OSError("disk")])
    def test_a_conversion_that_fails_stops_the_run(
        self, songs: Path, error: Exception, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the .doc cannot be converted, run_import should refuse and write nothing.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        old = folder / "Lorem Ipsum - G.doc"
        old.write_bytes(b"lorem ipsum")

        def failing(source: Path, target: Path) -> Path:
            raise error

        made = spy_on_work_folders(monkeypatch)

        # Act & Assert
        with pytest.raises(CommandError, match=r"Lorem Ipsum - G\.doc: could not be converted"):
            run(songs, old, to_docx=failing)
        assert sorted(path.name for path in folder.iterdir()) == ["Lorem Ipsum - G.doc"]
        assert len(made) == 1
        assert not made[0].exists()

    def test_an_import_error_on_the_converted_copy_names_the_doc(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the converted copy cannot be imported, the error should name the .doc.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        old = folder / "Lorem Ipsum - G.doc"
        old.write_bytes(b"lorem ipsum")

        def empty_copy(source: Path, target: Path) -> Path:
            path = target / f"{source.stem}.docx"
            write_docx(path, [])
            return path

        made = spy_on_work_folders(monkeypatch)

        # Act & Assert
        with pytest.raises(CommandError) as raised:
            run(songs, old, to_docx=empty_copy)
        assert str(raised.value).startswith("Lorem Ipsum - G.doc: ")
        assert ".docx" not in str(raised.value)
        assert len(made) == 1
        assert not made[0].exists()

    def test_a_write_that_fails_says_nothing_was_written(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the write fails, run_import should print the message and exit with status 1.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        def failing(target: Path, data: bytes) -> None:
            raise files.WriteError("could not write x")

        monkeypatch.setattr(files, "write_new", failing)

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 1
        assert printed[-2:] == ["  could not write x", "nothing was written"]
        assert not (folder / "Lorem Ipsum.cho").exists()

    def test_a_disk_that_fails_the_write_says_nothing_was_written(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the disk fails the write, run_import should say why and exit with status 1.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        def failing(target: Path, data: bytes) -> None:
            raise OSError("disk")

        monkeypatch.setattr(files, "write_new", failing)

        # Act
        status, printed = run(songs, chart_path)

        # Assert
        assert status == 1
        assert printed[-2:] == [
            "  Lorem Ipsum.cho: could not be written: disk",
            "nothing was written",
        ]

    def test_a_path_that_cannot_be_resolved_is_refused(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file's path cannot be resolved, run_import should refuse naming the file.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)
        real = Path.resolve

        def failing(self: Path, strict: bool = False) -> Path:
            if self == chart_path:
                raise OSError(5, "disk")
            return real(self, strict=strict)

        monkeypatch.setattr(Path, "resolve", failing)
        printed: list[str] = []

        # Act & Assert
        with pytest.raises(CommandError, match=r"Lorem Ipsum - G\.docx: cannot be read: disk"):
            run_import(
                Request(chart_path),
                songs,
                license_number=LICENSE,
                echo=printed.append,
                draw=font_width_draw,
                to_docx=copy_as_docx,
            )
        assert printed == []

    def test_a_source_that_cannot_be_written_prints_nothing_and_writes_nothing(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the song source cannot be written out, run_import should refuse with no report.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chart_path = write_built(folder, numbers=False)

        def failing(song: object) -> str:
            raise chordpro.ChordProError("x")

        monkeypatch.setattr(import_module, "write", failing)
        printed: list[str] = []

        # Act & Assert
        with pytest.raises(CommandError, match=r"Lorem Ipsum\.cho: the song source could not be"):
            run_import(
                Request(chart_path),
                songs,
                license_number=LICENSE,
                echo=printed.append,
                draw=font_width_draw,
                to_docx=copy_as_docx,
            )
        assert printed == []
        assert not (folder / "Lorem Ipsum.cho").exists()

    def test_an_import_that_is_refused_prints_nothing(self, songs: Path) -> None:
        """When the file cannot be imported, run_import should refuse before any line is printed.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        broken = folder / KEYED
        write_docx(broken, [])
        printed: list[str] = []

        # Act & Assert
        with pytest.raises(CommandError):
            run_import(
                Request(broken),
                songs,
                license_number=LICENSE,
                echo=printed.append,
                draw=font_width_draw,
                to_docx=copy_as_docx,
            )
        assert printed == []
        assert not (folder / "Lorem Ipsum.cho").exists()


def emmanuel(folder: Path, header: str = "V1 64 bpm Key: G") -> tuple[Path, Path]:
    """Write a chords text file of short fragments and a lyrics sheet of longer lines.

    Returns the chords file and the lyrics sheet. The chords file has the road map line
    ``header``, which the congregation sheet lacks.
    """
    chords = folder / "Lorem Ipsum - G.txt"
    chords.write_text(
        f"Lorem Ipsum\nDolor Sit\n{header}\n\nVerse 1\nG    C\nLorem ipsum\nD\ndolor sit amet\n",
        encoding="utf-8",
    )
    sheet = lyrics_sheet(folder / CONGREGATION_SHEET, ["Lorem ipsum dolor sit amet"])
    return chords, sheet

    def test_a_title_with_more_marks_than_the_folders_name_is_kept(self, songs: Path) -> None:
        """When a text file's title has commas the folder lacks, the source should keep them.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        text = folder / "Lorem Ipsum - G.txt"
        text.write_text(CHORDS_TEXT.replace("Lorem Ipsum", "Lorem, Ipsum", 1), encoding="utf-8")

        # Act
        status, printed = run(songs, text)

        # Assert
        assert status == 0
        assert chordpro.read_file(folder / "Lorem Ipsum.cho").title == "Lorem, Ipsum"
        assert all("spelling" not in line for line in printed)

    def test_each_path_is_located_once(self, songs: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When run_import is given a file, it should look the path up once.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        text = folder / "Lorem Ipsum - G.txt"
        text.write_text(CHORDS_TEXT, encoding="utf-8")
        calls: list[Path] = []
        real = import_module.located

        def counting(path: Path, root: Path, *, option: str = "") -> Path:
            calls.append(path)
            return real(path, root, option=option)

        monkeypatch.setattr(import_module, "located", counting)

        # Act
        run(songs, text)

        # Assert
        assert calls == [text]

    def test_the_folders_name_goes_to_the_chord_file_of_a_words_import(
        self, songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When --words is given, run_import should pass the folder's name for the chord file.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        chords, words = emmanuel(sourceless(songs))
        names: list[tuple[str, str | None]] = []
        real = import_file

        def spy(path: Path, options: ImportOptions | None = None) -> Imported:
            names.append((path.name, options.song_name if options else None))
            return real(path, options)

        monkeypatch.setattr(import_module, "import_file", spy)

        # Act
        run(songs, chords, words=words)

        # Assert
        assert (chords.name, "Lorem Ipsum") in names
        assert (words.name, None) in names

    def test_a_file_relative_to_the_songs_folder_is_imported(
        self, songs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the file is given relative to the Songs folder, run_import should import it.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        (folder / "Lorem Ipsum - G.txt").write_text(CHORDS_TEXT, encoding="utf-8")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        monkeypatch.chdir(elsewhere)

        # Act
        status, _ = run(songs, Path("Lorem Ipsum") / "Lorem Ipsum - G.txt")

        # Assert
        assert status == 0
        assert (folder / "Lorem Ipsum.cho").is_file()


class TestRunImportWithWords:
    """Tests of :func:`songsheets.commands.import_song.run_import` with ``--words``."""

    def test_the_chords_and_the_words_are_merged_into_the_source(self, songs: Path) -> None:
        """When --words is given, run_import should write the chords on the sheet's words.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chords, sheet = emmanuel(folder)

        # Act
        status, printed = run(songs, chords, words=sheet)

        # Assert
        written = chordpro.read_file(folder / "Lorem Ipsum.cho")
        lyric = [line for item in written.body if isinstance(item, Section) for line in item.lines]
        assert status == 0
        assert [line.lyric for line in lyric] == ["Lorem ipsum dolor sit amet"]
        assert [mark.text for mark in lyric[0].chords] == ["G", "C", "D"]
        assert written.key == "G"
        assert printed[-1] == "  Lorem Ipsum.cho: written"

    def test_the_notes_come_in_three_groups_and_there_is_no_round_trip(self, songs: Path) -> None:
        """When --words is given, run_import should print three note groups and skip the trip.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chords, sheet = emmanuel(folder)

        # Act
        _, printed = run(songs, chords, words=sheet)

        # Assert
        headings = [line for line in printed if line.startswith("  notes on ")]
        assert [line.split(":")[0] for line in headings] == [
            f"  notes on {chords.name}",
            f"  notes on {sheet.name}",
            "  notes on joining them",
        ]
        assert "  round trip: not run: the chords and the words came from two files" in printed
        assert not any("compared with" in line and "round trip" not in line for line in printed)

    @pytest.mark.parametrize(
        ("header", "filled", "tempo"),
        [
            ("V1 64 bpm Key: G", "tempo, roadmap", "64"),
            ("64 bpm Key: G", "tempo", "64"),
        ],
    )
    def test_header_fields_the_sheet_lacks_are_filled_from_the_chords_file(
        self, songs: Path, header: str, filled: str, tempo: str
    ) -> None:
        """When the chords file has fields the sheet lacks, run_import should fill them in.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chords, sheet = emmanuel(folder, header)

        # Act
        _, printed = run(songs, chords, words=sheet)

        # Assert
        assert f"  filled from {chords.name}: {filled}" in printed
        written = chordpro.read_file(folder / "Lorem Ipsum.cho")
        assert written.tempo == tempo
        assert (written.roadmap is not None) == filled.endswith("roadmap")

    def test_words_that_do_not_match_are_refused_without_the_words(self, songs: Path) -> None:
        """When the words do not match the chords file, run_import should name the place only.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chords, _ = emmanuel(folder)
        other = lyrics_sheet(folder / CONGREGATION_SHEET, ["Tempor incididunt ut labore"])

        # Act & Assert
        with pytest.raises(CommandError) as raised:
            run(songs, chords, words=other)
        assert str(raised.value) == "Verse 1, line 1: the words do not match the chords file"
        assert not (folder / "Lorem Ipsum.cho").exists()

    def test_a_file_with_no_chords_is_refused_with_words(self, songs: Path) -> None:
        """When <file> is a lyrics sheet, run_import should refuse it with --words.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        sheet = copy_sample(folder, SLIDE_SHEET, "lyrics")
        other = copy_sample(folder, CONGREGATION_SHEET, "congregation")

        # Act & Assert
        with pytest.raises(CommandError) as raised:
            run(songs, sheet, words=other)
        assert str(raised.value) == (
            f"{SLIDE_SHEET}: holds no chords; --words takes the chords from <file> and the "
            "words from the lyrics sheet"
        )

    def test_a_words_file_with_chords_is_refused(self, songs: Path) -> None:
        """When the --words file is a chart, run_import should refuse it.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        folder = sourceless(songs)
        chords, _ = emmanuel(folder)
        words = write_built(folder, numbers=False)

        # Act & Assert
        with pytest.raises(CommandError) as raised:
            run(songs, chords, words=words)
        assert str(raised.value) == (
            f"--words {words.name}: holds chord lines; it must be a lyrics sheet"
        )


class TestQuotedThreeWords:
    """Tests of the rule 7.1 check the tests of this file use."""

    def test_three_words_in_a_row_of_a_lyric_line_are_found(self) -> None:
        """When a printed line holds three words of a lyric line, the check should return it.

        Function under test: :func:`tests.unit.test_command_import_run.quoted_three_words`
        """
        assert quoted_three_words(["  ipsum dolor sit"], ["Lorem ipsum dolor sit amet"]) == [
            "  ipsum dolor sit"
        ]

    def test_two_words_of_a_lyric_line_are_allowed(self) -> None:
        """When a printed line holds two words of a lyric line, the check should return none.

        Function under test: :func:`tests.unit.test_command_import_run.quoted_three_words`
        """
        assert quoted_three_words(["  Lorem ipsum - G.docx"], ["Lorem ipsum dolor sit"]) == []

    def test_three_words_inside_parentheses_are_found(self) -> None:
        """When a quote sits inside parentheses, the check should return the line.

        Function under test: :func:`tests.unit.test_command_import_run.quoted_three_words`
        """
        assert quoted_three_words(
            ["  line 7 (Lorem ipsum dolor sit)"], ["Lorem ipsum dolor sit amet"]
        ) == ["  line 7 (Lorem ipsum dolor sit)"]

    def test_two_words_inside_parentheses_are_allowed(self) -> None:
        """When only two words sit inside parentheses, the check should return none.

        Function under test: :func:`tests.unit.test_command_import_run.quoted_three_words`
        """
        assert quoted_three_words(["  line 7 (Lorem ipsum)"], ["Lorem ipsum dolor sit amet"]) == []


class TestCommand:
    """Tests of the `import` command through :func:`songsheets.cli.run`."""

    def test_the_help_of_both_files_says_a_relative_path_is_looked_for_in_the_songs_folder(
        self,
    ) -> None:
        """When the help of file and --words is read, it should say where a path is looked for.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        parser = argparse.ArgumentParser()
        import_module.COMMAND.add_arguments(parser)

        # Act
        helps = {action.dest: " ".join((action.help or "").split()) for action in parser._actions}

        # Assert
        assert "then in the Songs folder" in helps["file"]
        assert "then in the Songs folder" in helps["words"]

    def test_no_songs_folder_is_a_refusal(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When SONGSHEETS_SONGS is not set, the command should exit 1 naming `sheets import`.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        monkeypatch.delenv("SONGSHEETS_SONGS", raising=False)

        # Act
        status = cli.run(["import", "Lorem Ipsum - G.docx"], cli.COMMANDS)

        # Assert
        assert status == 1
        assert capsys.readouterr().err.startswith("sheets import: ")

    def test_no_license_number_is_a_refusal_naming_the_variable(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
    ) -> None:
        """When the CCLI license variable is not set, the command should exit 1 naming it.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_SONGS", str(tmp_path))
        monkeypatch.delenv("SONGSHEETS_CCLI_LICENSE", raising=False)

        # Act
        status = cli.run(["import", "Lorem Ipsum - G.docx"], cli.COMMANDS)

        # Assert
        assert status == 1
        error = capsys.readouterr().err
        assert error.startswith("sheets import: ")
        assert "SONGSHEETS_CCLI_LICENSE" in error

    def test_the_arguments_reach_the_request(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When --words and --as are given, the command should pass them in its request.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_SONGS", str(tmp_path))
        recorded: list[tuple[Request, Path, str]] = []

        def stand_in(request: Request, root: Path, *, license_number: str, **_: object) -> int:
            recorded.append((request, root, license_number))
            return 0

        monkeypatch.setattr(import_module, "run_import", stand_in)

        # Act
        status = cli.run(
            ["import", "chart.docx", "--words", "words.docx", "--as", "Lorem (import).cho"],
            cli.COMMANDS,
        )

        # Assert
        assert status == 0
        assert recorded == [
            (
                Request(Path("chart.docx"), Path("words.docx"), "Lorem (import).cho"),
                tmp_path,
                LICENSE,
            )
        ]

    def test_the_file_alone_leaves_the_options_out(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """When only <file> is given, the command should pass no words and no name.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        monkeypatch.setenv("SONGSHEETS_SONGS", str(tmp_path))
        recorded: list[Request] = []

        def stand_in(request: Request, root: Path, **_: object) -> int:
            recorded.append(request)
            return 0

        monkeypatch.setattr(import_module, "run_import", stand_in)

        # Act
        cli.run(["import", "chart.docx"], cli.COMMANDS)

        # Assert
        assert recorded == [Request(Path("chart.docx"), None, None)]

    def test_the_command_is_named_import(self) -> None:
        """When the command is read, its name and arguments should be those of `sheets import`.

        Function under test: :func:`songsheets.commands.import_song.COMMAND`
        """
        # Arrange
        parser = argparse.ArgumentParser()

        # Act
        import_module.COMMAND.add_arguments(parser)

        # Assert
        assert import_module.COMMAND.name == "import"
        assert parser.parse_args(["x.docx"]).file == Path("x.docx")

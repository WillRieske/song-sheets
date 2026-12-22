"""Unit tests for the :mod:`songsheets.importers` entry points (spec sections 4.1 and 12.3).

The Lorem Ipsum samples in ``tests/fixtures`` are imported whole; other files are built
in ``tmp_path``. A sample is copied under a chart's file name first, because the name gives a
keyed chart its key.
"""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, write
from songsheets.docx_io import Document, Run, read_docx
from songsheets.docx_io import Line as DocxLine
from songsheets.importers import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
    import_file,
    import_text,
    import_word,
)
from songsheets.importers.lines import TAB_MARKER, word_lines
from songsheets.importers.lyrics_sheet import NO_CHORUS_NOTE
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    chords,
    label,
    lyric,
    roadmap,
    section,
    spacer,
    title,
)
from tests.docx_helpers import write_body, write_docx

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SONG = "Lorem Ipsum Dolor Sit"
LABELS = ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
COPYRIGHT = (
    "0000 Lorem Ipsum Publishing (Admin. by Dolor Sit, Inc.) Amet Consectetur Music "
    "(Admin. by Dolor Sit, Inc.)"
)


def sample(tmp_path: Path, fixture: str, name: str) -> Path:
    """Copy a Lorem sample into ``tmp_path`` under the file name ``name``; return the copy."""
    copy = tmp_path / name
    shutil.copyfile(FIXTURES / fixture, copy)
    return copy


def labels(result: Imported) -> list[str]:
    """Return the label of each section of the imported song."""
    return [item.label for item in result.song.body if isinstance(item, Section)]


def tabbed(line: DocxLine) -> DocxLine:
    """Return ``line`` with its first space read as a tab (the marker ``import_file`` asks for)."""
    runs = list(line.runs)
    for index, run in enumerate(runs):
        if " " in run.text:
            runs[index] = replace(run, text=run.text.replace(" ", TAB_MARKER, 1))
            break
    return replace(line, runs=tuple(runs))


def tab_chart(*, tab_on: set[int]) -> Document:
    """Return a house chart whose lines (numbered from 1) in ``tab_on`` each hold a tab."""
    lines = [
        title("Lorem ipsum"),
        authors("Dolor sit"),
        roadmap("V1"),
        spacer(),
        label("Verse 1 amet"),
        chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
        lyric("Lorem ipsum dolor"),
        spacer(),
        label("Chorus"),
        chords("Sit amet consectetur", {0: "G", 4: "C"}),
        lyric("Sit amet consectetur"),
        lyric("Elit sed do"),
        ccli(),
    ]
    return chart(
        *(tabbed(line) if number in tab_on else line for number, line in enumerate(lines, 1))
    )


class TestImportFile:
    """Tests of :func:`songsheets.importers.import_file`."""

    def test_a_word_file_with_a_tab_is_read_with_the_tab_marked(self, tmp_path: Path) -> None:
        """When a Word lyrics sheet holds a tab, import_file should note its line.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - lyrics.docx"
        write_body(
            path,
            "<w:p><w:r><w:t>Lorem</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Ipsum</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Dolor</w:t><w:tab/><w:t>sit amet</w:t></w:r></w:p>",
        )

        # Act
        result = import_file(path)

        # Assert
        tab_notes = [found.text for found in result.notes if "tab" in found.text]
        assert tab_notes == ["line 3 held a tab, read as a space"]
        assert result.left_behind["tabs"] == 1
        assert "Dolor sit amet" in write(result.song)

    def test_the_numbers_sample(self, tmp_path: Path) -> None:
        """When the numbers sample is imported with reference key G, it should hold G letters.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-numbers.docx", f"{SONG} - #.docx")

        # Act
        result = import_file(path, ImportOptions(numbers_key="G", ccli_license="00000"))

        # Assert
        song = result.song
        assert (result.kind, result.numbers) == (SourceKind.HOUSE_CHART, True)
        assert (song.title, song.key, song.tempo, song.roadmap) == (
            SONG,
            "G",
            "64",
            "V1-C-V2-C-V3-CC",
        )
        assert song.composer == "Consectetur Adipiscing, Tempor Incididunt"
        assert (song.ccli, song.copyright) == ("0000000", COPYRIGHT)
        assert labels(result) == LABELS
        first = song.body[0]
        assert isinstance(first, Section)
        assert first.lines[0] == Line(
            LineKind.COMMENT, text="lorem & ipsum solum; intro: 1st linea x2"
        )
        assert first.lines[1] == Line(
            LineKind.LYRIC,
            "Lorem ipsum dolor sit amet",
            (ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )
        text = write(song)
        assert "[C]Dolor [D]sit amet [G]lorem  [*adde dolor, sit amet]\n" in text
        assert "[G]lorem[Am] | [Em]            [C]    [*^unus ictus]\n" in text
        assert "[C]Aliqua enim [B]ad mi[Em]nim\n" in text
        # The hand-made numbers chart holds the Em of line 17 over the last letter of a word,
        # which is no syllable start; with the four the toolkit's sample has, that is five.
        assert [(note.kind, note.text) for note in result.notes] == [
            (NoteKind.CHANGED, f"{where}: 1 chord moved to the nearest syllable")
            for where in (
                "Verse 1, line 17",
                "Chorus, line 27",
                "Chorus, line 29",
                "Verse 2, line 35",
                "Verse 3, line 65",
            )
        ]
        assert result.left_behind == {}

    def test_the_keyed_sample(self, tmp_path: Path) -> None:
        """When the keyed sample is imported, its key should come from its file name.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-keyed.docx", f"{SONG} - G.Docx")

        # Act
        result = import_file(path, ImportOptions(ccli_license="00000"))

        # Assert
        assert (result.kind, result.numbers) == (SourceKind.HOUSE_CHART, False)
        assert (result.song.key, result.key_origin) == ("G", "G, from the file name")
        assert labels(result) == LABELS
        assert result.song.body[0].lines[1].chords[:2] == (  # type: ignore[union-attr]
            ChordMark(0, "G"),
            ChordMark(18, "G/B"),
        )
        assert [(note.kind, note.text) for note in result.notes] == [
            (NoteKind.CHANGED, f"{where}: 1 chord moved to the nearest syllable")
            for where in (
                "Chorus, line 27",
                "Chorus, line 29",
                "Verse 2, line 35",
                "Verse 3, line 65",
            )
        ]

    def test_the_slide_lyrics_sample(self, tmp_path: Path) -> None:
        """When the slide lyrics sample is imported, it should give words and a road map.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = sample(tmp_path, "lorem-sample-lyrics.docx", f"{SONG} - lyrics.docx")

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert result.song.key is None
        verses = ["V1", "V2", "V3"]
        choruses = ["C", "C", "CC"]
        assert result.song.roadmap == "-".join(
            token for pair in zip(verses, choruses, strict=True) for token in pair
        )
        assert labels(result) == ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
        assert [len(item.lines) for item in result.song.body] == [8, 4, 8, 8]  # type: ignore[union-attr]
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_an_old_congregation_sample_with_a_bold_chorus_gives_one_block_per_section(
        self, tmp_path: Path
    ) -> None:
        """When an old congregation sample is imported, it should give one block per section.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        name = f"{SONG} - lyrics (congregation sheet).docx"
        path = sample(tmp_path, "lorem-sample-congregation-bold.docx", name)

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert result.song.roadmap is None
        assert labels(result) == ["Verse 1", "Chorus", "Verse 2", "Verse 3"]
        assert [len(item.lines) for item in result.song.body] == [8, 4, 8, 8]  # type: ignore[union-attr]
        assert f"guessed: {NO_CHORUS_NOTE}" not in [str(note) for note in result.notes]

    def test_a_congregation_sample_with_no_bold_chorus_gives_verses_and_a_note(
        self, tmp_path: Path
    ) -> None:
        """When a congregation sheet has no bold block, import_file should not guess a chorus.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        name = f"{SONG} - lyrics (congregation sheet).docx"
        path = sample(tmp_path, "lorem-sample-congregation.docx", name)

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert labels(result) == ["Verse 1", "Verse 2", "Verse 3", "Verse 4"]
        assert result.song.roadmap is None
        assert f"guessed: {NO_CHORUS_NOTE}" in [str(note) for note in result.notes]

    @pytest.mark.parametrize(
        ("fixture", "name", "options"),
        [
            ("lorem-sample-numbers.docx", f"{SONG} - #.docx", ImportOptions(numbers_key="G")),
            ("lorem-sample-keyed.docx", f"{SONG} - G.docx", ImportOptions()),
            ("lorem-sample-lyrics.docx", f"{SONG} - lyrics.docx", ImportOptions()),
            (
                "lorem-sample-congregation.docx",
                f"{SONG} - lyrics (congregation sheet).docx",
                ImportOptions(),
            ),
            (
                "lorem-sample-congregation-bold.docx",
                f"{SONG} - lyrics (congregation sheet).docx",
                ImportOptions(),
            ),
        ],
    )
    def test_notes_never_hold_three_words_of_a_line(
        self, tmp_path: Path, fixture: str, name: str, options: ImportOptions
    ) -> None:
        """When a sample is imported, no note should hold three words in a row of its lines.

        Rule under test: spec section 7.1, print structure, never the words.
        """
        # Arrange
        path = sample(tmp_path, fixture, name)
        lines = [line.text.split() for line in word_lines(read_docx(path))]
        runs = {" ".join(words[i : i + 3]) for words in lines for i in range(len(words) - 2)}

        # Act
        result = import_file(path, options)

        # Assert
        assert not [str(found) for found in result.notes if any(run in str(found) for run in runs)]

    def test_an_old_doc_is_refused(self, tmp_path: Path) -> None:
        """When given a ``.DOC`` file, import_file should say to convert a copy first.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.DOC"
        path.write_bytes(b"not a Word file")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"Lorem - G\.DOC: an old \.doc file"):
            import_file(path)

    def test_another_file_type_is_refused(self, tmp_path: Path) -> None:
        """When given a PDF, import_file should refuse it.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.pdf"
        path.write_bytes(b"%PDF")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"\.docx and \.txt"):
            import_file(path)

    @pytest.mark.parametrize("suffix", [".docx", ".txt"])
    def test_a_missing_file_is_an_import_error_naming_the_file(
        self, tmp_path: Path, suffix: str
    ) -> None:
        """When the file does not exist, import_file should raise SongImportError by file name.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / f"Lorem - G{suffix}"

        # Act
        with pytest.raises(SongImportError) as caught:
            import_file(path)

        # Assert
        message = str(caught.value)
        assert message.startswith(f"Lorem - G{suffix}: ")
        assert str(tmp_path) not in message

    @pytest.mark.parametrize("suffix", [".docx", ".txt"])
    def test_a_folder_is_an_import_error_naming_the_folder(
        self, tmp_path: Path, suffix: str
    ) -> None:
        """When the path is a folder, import_file should raise SongImportError by its name.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / f"Lorem - G{suffix}"
        path.mkdir()

        # Act
        with pytest.raises(SongImportError) as caught:
            import_file(path)

        # Assert
        message = str(caught.value)
        assert message.startswith(f"Lorem - G{suffix}: ")
        assert str(tmp_path) not in message

    def test_a_docx_that_is_not_a_zip_does_not_print_its_folder(self, tmp_path: Path) -> None:
        """When a ``.docx`` is not a Word file, the error should not hold its full path.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.docx"
        path.write_bytes(b"not a zip")

        # Act
        with pytest.raises(SongImportError) as caught:
            import_file(path)

        # Assert
        message = str(caught.value)
        assert message.startswith("Lorem - G.docx: ")
        assert str(tmp_path) not in message

    def test_a_text_file_error_starts_with_the_file_name(self, tmp_path: Path) -> None:
        """When a text file cannot be imported, the error should start with the file name.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - G.txt"
        path.write_text("Lorem\n\nIpsum dolor\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(SongImportError, match=r"^Lorem - G\.txt: no chord lines"):
            import_file(path)

    def test_a_windows_1252_text_file_is_read(self, tmp_path: Path) -> None:
        """When a text file is not UTF-8, import_file should read it as Windows-1252.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - C.TXT"
        path.write_bytes(b"Lorem\r\n\r\nVerse 1\r\nC\r\nLorem\x92s ipsum\r\n")

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.TEXT_CHART
        assert result.song.body[0].lines[0].lyric == "Lorem" + chr(0x2019) + "s ipsum"  # type: ignore[union-attr]

    def test_a_windows_1252_text_file_is_noted_as_a_guess(self, tmp_path: Path) -> None:
        """When a text file is read as Windows-1252, import_file should note the guess.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - C.txt"
        path.write_bytes(b"Lorem\r\n\r\nVerse 1\r\nC\r\nLorem\x92s ipsum\r\n")

        # Act
        result = import_file(path)

        # Assert
        assert [(found.kind, found.text) for found in result.notes] == [
            (NoteKind.GUESSED, "the file is not UTF-8; it was read as Windows-1252"),
            (NoteKind.LEFT_OUT, "CCLI line not read: the file has none"),
        ]

    def test_a_byte_windows_1252_leaves_undefined_is_noted_by_line(self, tmp_path: Path) -> None:
        """When a byte has no Windows-1252 character, import_file should note its line.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - C.txt"
        path.write_bytes(b"Lorem\r\n\r\nVerse 1\r\nC\r\nLorem\x81 ipsum\r\n")

        # Act
        result = import_file(path)

        # Assert
        assert [(found.kind, found.text) for found in result.notes] == [
            (NoteKind.GUESSED, "the file is not UTF-8; it was read as Windows-1252"),
            (NoteKind.LEFT_OUT, "line 5: a character could not be read and was replaced"),
            (NoteKind.LEFT_OUT, "CCLI line not read: the file has none"),
        ]

    @pytest.mark.parametrize("encoding", ["utf-16", "utf-16-be"])
    def test_a_utf_16_text_file_is_read_by_its_byte_order_mark(
        self, tmp_path: Path, encoding: str
    ) -> None:
        """When a text file starts with a UTF-16 byte order mark, import_file should read it.

        Function under test: :func:`songsheets.importers.import_file`
        """
        # Arrange
        path = tmp_path / "Lorem - C.txt"
        text = "Lorem\r\n\r\nVerse 1\r\nC\r\nLorem ipsum\r\n"
        bom = b"" if encoding == "utf-16" else b"\xfe\xff"
        path.write_bytes(bom + text.encode(encoding))

        # Act
        result = import_file(path)

        # Assert
        assert result.kind is SourceKind.TEXT_CHART
        assert [found for found in result.notes if "UTF-8" in found.text] == []
        assert result.song.body[0].lines[0].lyric == "Lorem ipsum"  # type: ignore[union-attr]

    def test_a_chart_with_pictures_and_comments_counts_them(self, tmp_path: Path) -> None:
        """When a chart holds pictures, comments and marks, import_file should count them.

        Function under test: :func:`songsheets.importers.import_file`
        """

        # Arrange
        def run(text: str, props: str = "") -> str:
            return f"<w:r><w:rPr>{props}</w:rPr><w:t xml:space='preserve'>{text}</w:t></w:r>"

        paragraphs = [
            run("Lorem", "<w:b/><w:sz w:val='32'/>"),
            run("Verse 1", "<w:b/><w:sz w:val='24'/>"),
            run("G", "<w:b/><w:sz w:val='24'/>"),
            run("Lorem", "<w:sz w:val='24'/><w:highlight w:val='yellow'/>")
            + run(" ipsum", "<w:sz w:val='24'/><w:u w:val='single'/>")
            + "<w:r><w:drawing/></w:r><w:r><w:commentReference w:id='0'/></w:r>",
        ]
        body = "".join(f"<w:p>{inner}</w:p>" for inner in paragraphs)
        path = tmp_path / "Lorem - G.docx"
        namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        head = f'<?xml version="1.0"?><w:document xmlns:w="{namespace}">'
        document_xml = f"{head}<w:body>{body}</w:body></w:document>"
        write_docx(path, parts={"word/document.xml": document_xml})

        # Act
        result = import_file(path)

        # Assert
        assert result.song.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (Line(LineKind.LYRIC, "Lorem ipsum", (ChordMark(0, "G"),)),),
            ),
        )
        assert result.left_behind == {
            "highlights": 1,
            "underlined text": 1,
            "pictures": 1,
            "comments": 1,
        }


class TestImportWord:
    """Tests of :func:`songsheets.importers.import_word`."""

    def test_another_font_is_noted(self) -> None:
        """When a chart uses a font other than Arial, import_word should note the guess.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        calibri = DocxLine(runs=(Run("Lorem", 12, font="Calibri"),), break_size=12)
        document = chart(
            title("Lorem"),
            authors("Ipsum"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "G"}),
            calibri,
            ccli(),
        )

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        assert result.notes[-1].kind is NoteKind.GUESSED
        assert "Calibri" in result.notes[-1].text

    def test_a_chart_with_no_house_formatting_is_a_loose_chart(self) -> None:
        """When chord lines are found only by content, import_word should read a loose chart.

        Function under test: :func:`songsheets.importers.import_word`
        """

        # Arrange
        def regular(line: DocxLine) -> DocxLine:
            return replace(line, runs=tuple(replace(run, bold=False) for run in line.runs))

        document = chart(
            *(
                regular(line)
                for line in (
                    title("Lorem"),
                    spacer(),
                    label("VERSE 1:"),
                    chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
                    lyric("Lorem ipsum dolor"),
                )
            )
        )

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        assert result.kind is SourceKind.LOOSE_CHART

    @pytest.mark.parametrize(("tabs", "count"), [(1, "1 tab"), (3, "3 tabs")])
    def test_tabs_in_the_file_are_noted_as_a_guess(self, tabs: int, count: str) -> None:
        """When the Word file held tabs, import_word should note them, never their line text.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            authors("Ipsum"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "G"}),
            lyric("Lorem"),
            ccli(),
        )
        document = replace(document, left_behind={"tabs": tabs})

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        tab_notes = [found for found in result.notes if "tab" in found.text]
        assert [found.kind for found in tab_notes] == [NoteKind.GUESSED]
        assert tab_notes[0].text.startswith(f"the file held {count}, which")
        assert "check the chords" in tab_notes[0].text

    def test_a_file_with_no_tabs_has_no_tab_note(self) -> None:
        """When the Word file held no tab, import_word should make no note about tabs.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor sit"), ccli())

        # Act
        result = import_word(document, "Lorem - lyrics.docx")

        # Assert
        assert not [found for found in result.notes if "tab" in found.text]

    @pytest.mark.parametrize(
        ("tab_on", "expected"),
        [
            pytest.param(
                {6},
                "line 6 holds a tab, so the chords cannot be placed; "
                "replace the tab with spaces and import again",
                id="chord line",
            ),
            pytest.param(
                {7},
                "line 7 holds a tab, so the chords cannot be placed; "
                "replace the tab with spaces and import again",
                id="lyric under a chord line",
            ),
            pytest.param(
                {10, 6, 7},
                "lines 6, 7 and 10 hold tabs, so the chords cannot be placed; "
                "replace each tab with spaces and import again",
                id="several lines, in order",
            ),
            pytest.param(
                {2, 12, 10},
                "line 10 holds a tab, so the chords cannot be placed; "
                "replace the tab with spaces and import again",
                id="other tab lines are not named",
            ),
        ],
    )
    def test_a_tab_on_a_chord_line_or_the_lyric_under_it_is_refused(
        self, tab_on: set[int], expected: str
    ) -> None:
        """When a chord line or its lyric holds a tab, import_word should refuse, naming lines.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = tab_chart(tab_on=tab_on)

        # Act & Assert
        with pytest.raises(SongImportError) as raised:
            import_word(document, "Lorem - G.docx")
        assert str(raised.value) == expected

    def test_a_tab_on_a_chord_only_line_with_nothing_under_it_is_refused(self) -> None:
        """When an intro chord line holds a tab, import_word should refuse it, naming the line.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(
            title("Lorem ipsum"),
            spacer(),
            label("Intro"),
            tabbed(chord_line("G C")),
            spacer(),
            label("Verse 1"),
            chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
            lyric("Lorem ipsum dolor"),
        )

        # Act & Assert
        with pytest.raises(SongImportError, match=r"^line 4 holds a tab, so the chords"):
            import_word(document, "Lorem - G.docx")

    def test_a_tab_on_a_label_under_a_chord_only_line_is_noted_not_refused(self) -> None:
        """When a label under a chord-only line holds a tab, import_word should note it.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(
            title("Lorem ipsum"),
            spacer(),
            label("Intro"),
            chord_line("G C"),
            tabbed(label("Verse 1 amet")),
            chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
            lyric("Lorem ipsum dolor"),
        )

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        tab_notes = [found.text for found in result.notes if "tab" in found.text]
        assert tab_notes == ["line 5 held a tab, read as a space"]

    def test_a_tab_on_a_loose_chart_chord_line_is_refused(self) -> None:
        """When a loose chart's chord line holds a tab, import_word should refuse it too.

        Function under test: :func:`songsheets.importers.import_word`
        """

        # Arrange
        def regular(line: DocxLine) -> DocxLine:
            return replace(line, runs=tuple(replace(run, bold=False) for run in line.runs))

        document = chart(
            *(
                regular(line)
                for line in (
                    title("Lorem"),
                    spacer(),
                    label("VERSE 1:"),
                    tabbed(chords("Lorem ipsum dolor", {0: "G", 6: "C"})),
                    lyric("Lorem ipsum dolor"),
                )
            )
        )

        # Act & Assert
        with pytest.raises(SongImportError, match=r"^line 4 holds a tab, so the chords"):
            import_word(document, "Lorem - G.docx")

    def test_a_tab_on_another_line_is_read_as_a_space_and_noted(self) -> None:
        """When only title, label and free lyric lines hold tabs, import_word should note them.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = tab_chart(tab_on={1, 5, 12})

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        tab_notes = [found for found in result.notes if "tab" in found.text]
        assert [(found.kind, found.text) for found in tab_notes] == [
            (NoteKind.GUESSED, "lines 1, 5 and 12 held a tab, read as a space")
        ]
        assert result.song.title == "Lorem ipsum"
        assert TAB_MARKER not in write(result.song)
        assert all(TAB_MARKER not in found.text for found in result.notes)

    def test_a_single_tab_line_is_noted_in_the_singular(self) -> None:
        """When one other line holds a tab, import_word should name that line.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = tab_chart(tab_on={2})

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        texts = [found.text for found in result.notes if "tab" in found.text]
        assert texts == ["line 2 held a tab, read as a space"]

    def test_a_lyrics_sheet_with_tabs_is_never_refused(self) -> None:
        """When a lyrics sheet holds tabs, import_word should read them as spaces and note them.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            authors("Ipsum"),
            spacer(),
            tabbed(lyric("Dolor sit amet")),
            tabbed(lyric("Elit sed do")),
            ccli(),
        )

        # Act
        result = import_word(document, "Lorem - lyrics.docx")

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        tab_notes = [found for found in result.notes if "tab" in found.text]
        assert [(found.kind, found.text) for found in tab_notes] == [
            (NoteKind.GUESSED, "lines 4 and 5 held a tab, read as a space")
        ]
        assert "Dolor sit amet" in write(result.song)
        assert TAB_MARKER not in write(result.song)

    def test_a_chart_with_no_tab_is_unchanged_and_has_no_tab_note(self) -> None:
        """When no line holds a tab, import_word should make no tab note.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = tab_chart(tab_on=set())

        # Act
        result = import_word(document, "Lorem - G.docx")

        # Assert
        assert not [found for found in result.notes if "tab" in found.text]
        assert "[G]Lorem [C]ipsum dolor" in write(result.song)

    def test_a_lyrics_sheet_is_told_from_a_chart(self) -> None:
        """When a Word file has no chord lines, import_word should read it as a lyrics sheet.

        Function under test: :func:`songsheets.importers.import_word`
        """
        # Arrange
        document = chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor sit"), ccli())

        # Act
        result = import_word(document, "Lorem - lyrics.docx")

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET


class TestImportText:
    """Tests of :func:`songsheets.importers.import_text`."""

    def test_a_text_file_with_no_chords_is_refused(self) -> None:
        """When a text file has no chord lines, import_text should refuse it.

        Function under test: :func:`songsheets.importers.import_text`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError, match="no chord lines"):
            import_text("Lorem\n\nIpsum dolor\n", "Lorem.txt")

    def test_a_numbered_line_starts_its_verse(self) -> None:
        """When a line of words starts with a verse number, it should start that verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G     C\n3. Lorem ipsum dolor\n"

        # Act
        result = import_text(text, "Lorem - G.txt")

        # Assert
        verse = section(result.song)
        assert verse.label == "Verse 3"
        assert verse.lines[0].lyric == "Lorem ipsum dolor"
        assert verse.lines[0].lead_in is None
        assert [(mark.index, mark.text) for mark in verse.lines[0].chords] == [(0, "G"), (6, "C")]

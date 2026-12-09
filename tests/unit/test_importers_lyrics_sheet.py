"""Unit tests for :mod:`songsheets.importers.lyrics_sheet` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.chordpro import Line, LineKind, Section, SectionKind
from songsheets.docx_io import Document, Run
from songsheets.docx_io import Line as DocxLine
from songsheets.importers.lines import word_lines
from songsheets.importers.lyrics_sheet import read_lyrics_sheet
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
)
from tests.chart_helpers import authors, ccli, chart, spacer, title


def words(text: str, *, bold: bool = False) -> DocxLine:
    """Return a 14 pt lyrics-sheet line, bold for a chorus."""
    return DocxLine(runs=(Run(text, 14, bold=bold),), break_size=14, break_bold=bold)


def marker(text: str) -> DocxLine:
    """Return a bold 12 pt repeat marker line."""
    return DocxLine(runs=(Run(text, 12, bold=True),), break_size=7)


def note(text: str) -> DocxLine:
    """Return an italic 12 pt note line, such as a blank-slide note."""
    return DocxLine(runs=(Run(text, 12, italic=True),), break_size=12)


def sheet(*body: DocxLine) -> Document:
    """Return a lyrics sheet: title, authors, spacer, ``body``, spacer, CCLI line."""
    return chart(title("Lorem Ipsum"), authors("Dolor Sit"), spacer(), *body, spacer(), ccli())


def read(document: Document) -> Imported:
    """Return what read_lyrics_sheet gives for ``document``."""
    return read_lyrics_sheet(word_lines(document), ImportOptions())


def lines(*texts: str) -> tuple[Line, ...]:
    """Return song source lyric lines with no chords."""
    return tuple(Line(LineKind.LYRIC, text) for text in texts)


class TestReadLyricsSheet:
    """Tests of :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`."""

    def test_a_slide_sheet_gives_sections_and_a_road_map(self) -> None:
        """When a slide sheet has verses, a bold chorus and markers, they should give a road map.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            words("Dolor sit"),
            spacer(),
            words("Amet lorem", bold=True),
            words("Ipsum dolor", bold=True),
            spacer(),
            words("Sit amet"),
            marker("(Chorus x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert result.song.key is None
        assert result.song.roadmap == "V1-C-V2-CC"
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse 1", lines("Lorem ipsum", "Dolor sit")),
            Section(SectionKind.CHORUS, "Chorus", lines("Amet lorem", "Ipsum dolor")),
            Section(SectionKind.VERSE, "Verse 2", lines("Sit amet")),
        )
        assert (result.song.title, result.song.composer) == ("Lorem Ipsum", "Dolor Sit")
        assert (result.song.ccli, result.song.copyright) == (
            "0000000",
            "0000 Lorem Ipsum Publishing",
        )
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_an_x2_marker_doubles_the_block_above_it(self) -> None:
        """When ``(x2)`` sits under the chorus, the chorus token should be doubled.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            marker("(x2)"),
            spacer(),
            words("Sit amet"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-CC-V2-C"

    def test_a_congregation_sheet_has_no_road_map(self) -> None:
        """When a sheet has long blocks and no markers, it should be a congregation sheet.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        verse = [
            words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Lorem", "Ipsum")
        ]
        document = sheet(*verse, spacer(), words("Amet lorem", bold=True))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert result.song.roadmap is None
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED, NoteKind.LEFT_OUT]

    def test_spaced_hyphens_are_joined(self) -> None:
        """When an old sheet breaks a word with spaced hyphens, the word should be joined.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("lo - rem ipsum"), marker("(Chorus)"))

        # Act
        result = read(document)

        # Assert
        assert result.song.body == (Section(SectionKind.VERSE, "Verse 1", lines("lorem ipsum")),)
        assert NoteKind.CHANGED in [found.kind for found in result.notes]

    def test_a_second_bold_block_with_other_words_is_chorus_2(self) -> None:
        """When two bold blocks hold different words, the second should be ``Chorus 2``.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem", bold=True),
            spacer(),
            words("Ipsum", bold=True),
            spacer(),
            words("Lorem", bold=True),
            marker("(Verse 1)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Chorus", "Chorus 2"]  # type: ignore[union-attr]
        assert result.song.roadmap == "C-C2-C-V1"
        assert [(found.kind, found.text) for found in result.notes] == [
            (NoteKind.GUESSED, "line 6: a bold block with other words read as Chorus 2"),
            (NoteKind.GUESSED, "line 9: a repeat marker names a section the sheet does not have"),
        ]

    def test_plain_slides_in_a_row_are_one_verse(self) -> None:
        """When plain slides follow each other, they should be one verse until a chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        first = [words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit")]
        second = [words(text) for text in ("Amet", "Lorem", "Ipsum", "Dolor")]
        document = sheet(
            *first,
            spacer(),
            *second,
            spacer(),
            words("Sit amet", bold=True),
            spacer(),
            words("Lorem ipsum"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        body = result.song.body
        assert [(item.label, len(item.lines)) for item in body] == [  # type: ignore[union-attr]
            ("Verse 1", 8),
            ("Chorus", 1),
            ("Verse 2", 1),
        ]
        assert result.song.roadmap == "V1-C-V2-C"
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_a_blank_slide_ends_a_verse(self) -> None:
        """When a blank-slide note sits between plain slides, it should end the verse.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            note("[instrumental: blank slide]"),
            spacer(),
            words("Dolor sit"),
            marker("(Verse 1)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Verse 1", "Verse 2"]  # type: ignore[union-attr]
        assert result.song.roadmap == "V1-V2-V1"
        assert [found.kind for found in result.notes] == [NoteKind.LEFT_OUT, NoteKind.GUESSED]

    def test_slide_breaks_the_four_line_rule_would_move_are_noted(self) -> None:
        """When a joined verse's slides are not cut four lines at a time, it should be noted.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem"),
            words("Ipsum"),
            words("Dolor"),
            spacer(),
            words("Sit"),
            words("Amet"),
            words("Lorem"),
            marker("(x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [len(item.lines) for item in result.song.body] == [6]  # type: ignore[union-attr]
        assert result.song.roadmap == "V1-V1"
        assert [str(found) for found in result.notes] == [
            "left out: Verse 1: its slide breaks (3, 3 lines) are not kept; a slide sheet built "
            "from the source cuts it 6",
            "guessed: plain slides in a row were joined into one verse, up to each chorus, "
            "repeat marker or blank slide; check where the verses divide",
        ]

    def test_a_title_holding_the_church_license_is_dropped_and_noted(self) -> None:
        """When the title holds the church's license number, it should be dropped, not noted.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = chart(
            title("Lorem 0012345"), authors("Dolor Sit"), spacer(), words("Lorem ipsum"), spacer()
        )

        # Act
        result = read_lyrics_sheet(word_lines(document), ImportOptions(ccli_license="0012345"))

        # Assert
        assert result.song.title is None
        assert any("title" in found.text for found in result.notes)
        assert all("0012345" not in found.text for found in result.notes)


class TestReadLyricsSheetMarkers:
    """Tests of how read_lyrics_sheet tells a repeat marker from a line in parentheses."""

    def test_a_line_in_parentheses_that_is_no_marker_is_kept_as_words(self) -> None:
        """When an echo line is wholly in parentheses, it should stay a lyric line.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"), words("(Dolor sit)"), words("(Dolor x2)"))

        # Act
        result = read(document)

        # Assert
        assert result.song.body == (
            Section(
                SectionKind.VERSE, "Verse 1", lines("Lorem ipsum", "(Dolor sit)", "(Dolor x2)")
            ),
        )
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED, NoteKind.GUESSED]

    def test_a_count_written_before_the_x_is_read_like_one_after_it(self) -> None:
        """When a marker reads ``(2x)``, it should double the block above like ``(x2)``.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            marker("(2x)"),
            spacer(),
            words("Sit amet"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-CC-V2-C"

    def test_a_count_marker_after_a_blank_line_repeats_the_block_above(self) -> None:
        """When ``(x2)`` follows a blank line, it should still double the block before it.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            spacer(),
            marker("(x2)"),
            spacer(),
            words("Sit amet"),
            marker("(Chorus)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-CC-V2-C"
        assert all(found.kind is not NoteKind.LEFT_OUT for found in result.notes)

    def test_refrain_is_read_as_the_chorus(self) -> None:
        """When a marker says ``(Refrain)``, it should repeat the chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Amet lorem", bold=True), spacer(), words("Lorem"), marker("(Refrain)")
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "C-V1-C"

    def test_a_marker_for_a_section_the_sheet_lacks_is_noted(self) -> None:
        """When a marker names a chorus the sheet does not have, it should be noted by line.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"), marker("(Chorus)"))

        # Act
        result = read(document)

        # Assert
        assert [(found.kind, found.text) for found in result.notes] == [
            (NoteKind.GUESSED, "line 5: a repeat marker names a section the sheet does not have"),
            (
                NoteKind.GUESSED,
                "plain slides in a row were joined into one verse, up to each chorus, "
                "repeat marker or blank slide; check where the verses divide",
            ),
        ]

    def test_a_chorus_repeated_with_other_case_or_punctuation_is_the_same_chorus(self) -> None:
        """When a bold block differs from the chorus only in case or punctuation, it is the chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem, ipsum", bold=True),
            spacer(),
            words("Dolor sit"),
            spacer(),
            words("LOREM ipsum!", bold=True),
            marker("(Verse 1)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [item.label for item in result.song.body] == ["Chorus", "Verse 1"]  # type: ignore[union-attr]
        assert result.song.roadmap == "C-V1-C-V1"

    def test_a_block_longer_than_a_slide_is_a_verse_of_its_own(self) -> None:
        """When a slide sheet has a long block, it should not join the verses around it.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        long_block = [
            words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Sed", "Do")
        ]
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            *long_block,
            spacer(),
            words("Dolor sit"),
            marker("(x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert [(item.label, len(item.lines)) for item in result.song.body] == [  # type: ignore[union-attr]
            ("Verse 1", 1),
            ("Verse 2", 7),
            ("Verse 3", 1),
        ]
        assert result.song.roadmap == "V1-V2-V3-V3"
        assert "line 6: a block longer than a slide was kept as a verse of its own" in [
            found.text for found in result.notes
        ]


class TestReadLyricsSheetNotes:
    """Tests of the notes and errors of read_lyrics_sheet."""

    def test_a_different_license_is_noted_without_its_number(self) -> None:
        """When the CCLI line names another license, the note should not hold the number.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"))

        # Act
        result = read_lyrics_sheet(word_lines(document), ImportOptions(ccli_license="11111"))

        # Assert
        texts = [found.text for found in result.notes]
        assert "the CCLI line names a different license number; it was not kept" in texts
        assert all("11111" not in text and "00000" not in text for text in texts)

    def test_a_sheet_with_no_words_is_an_error(self) -> None:
        """When a sheet holds only a title, authors and CCLI line, read_lyrics_sheet should raise.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet()

        # Act & Assert
        with pytest.raises(SongImportError, match="the lyrics sheet holds no words"):
            read(document)


class TestReadLyricsSheetBracketsAndBraces:
    """Tests of how read_lyrics_sheet turns brackets and braces into parentheses."""

    def test_brackets_in_the_title_and_the_words_become_parentheses(self) -> None:
        """When the title and a line hold brackets or braces, the sheet should still import.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = chart(
            title("Lorem [Ipsum]"),
            authors("Dolor Sit"),
            spacer(),
            words("Lorem {ipsum}"),
            spacer(),
            ccli(),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.title == "Lorem (Ipsum)"
        assert result.song.body[0].lines == lines("Lorem (ipsum)")  # type: ignore[union-attr]
        texts = [note.text for note in result.notes if note.kind is NoteKind.CHANGED]
        assert texts == [
            "line 4: brackets or braces were changed to parentheses",
            "the title line held brackets or braces; changed to parentheses",
        ]

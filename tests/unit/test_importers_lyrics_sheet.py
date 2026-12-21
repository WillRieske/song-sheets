"""Unit tests for :mod:`songsheets.importers.lyrics_sheet` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.chordpro import Line, LineKind, Section, SectionKind
from songsheets.docx_io import Document, Run
from songsheets.docx_io import Line as DocxLine
from songsheets.importers.lines import word_lines
from songsheets.importers.lyrics_sheet import NO_CHORUS_NOTE, read_lyrics_sheet
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
)
from tests.chart_helpers import authors, ccli, chart, section, sections_of, spacer, title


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
        """When a slide sheet has a chorus and markers, read_lyrics_sheet should give a road map.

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
        """When ``(x2)`` sits under the chorus, read_lyrics_sheet should double the chorus.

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
        """When long blocks have no markers, read_lyrics_sheet should find a congregation sheet.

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

    def test_a_congregation_sheet_with_no_bold_block_says_no_chorus_was_found(self) -> None:
        """When a congregation sheet has no bold block, read_lyrics_sheet should say so.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        verse = [
            words(text) for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Lorem", "Ipsum")
        ]
        document = sheet(*verse, spacer(), words("Amet lorem"))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert f"guessed: {NO_CHORUS_NOTE}" in [str(note) for note in result.notes]
        assert all(section.kind is SectionKind.VERSE for section in result.song.body)

    def test_a_slide_sheet_with_no_bold_block_gets_no_chorus_note(self) -> None:
        """When a slide sheet has no bold block, read_lyrics_sheet should not say no chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem"), marker("(x2)"))

        # Act
        result = read(document)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert f"guessed: {NO_CHORUS_NOTE}" not in [str(note) for note in result.notes]

    def test_spaced_hyphens_are_joined(self) -> None:
        """When an old sheet has spaced hyphens, read_lyrics_sheet should join the word.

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
        """When two bold blocks differ, read_lyrics_sheet should label the second ``Chorus 2``.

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
        assert [item.label for item in sections_of(result.song)] == ["Chorus", "Chorus 2"]
        assert result.song.roadmap == "C-C2-C-V1"
        assert [(found.kind, found.text) for found in result.notes] == [
            (NoteKind.GUESSED, "line 6: a bold block with other words read as Chorus 2"),
            (NoteKind.GUESSED, "line 9: a repeat marker names a section the sheet does not have"),
        ]

    def test_plain_slides_in_a_row_are_one_verse(self) -> None:
        """When plain slides run in a row, read_lyrics_sheet should make one verse up to a chorus.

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
        body = sections_of(result.song)
        assert [(item.label, len(item.lines)) for item in body] == [
            ("Verse 1", 8),
            ("Chorus", 1),
            ("Verse 2", 1),
        ]
        assert result.song.roadmap == "V1-C-V2-C"
        assert [found.kind for found in result.notes] == [NoteKind.GUESSED]

    def test_a_blank_slide_ends_a_verse(self) -> None:
        """When a blank-slide note sits between slides, read_lyrics_sheet should end the verse.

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
        assert [item.label for item in sections_of(result.song)] == ["Verse 1", "Verse 2"]
        assert result.song.roadmap == "V1-V2-V1"
        assert [found.kind for found in result.notes] == [NoteKind.LEFT_OUT, NoteKind.GUESSED]

    def test_slide_breaks_the_four_line_rule_would_move_are_noted(self) -> None:
        """When joined slides are not cut four lines each, read_lyrics_sheet should note it.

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
        assert [len(item.lines) for item in sections_of(result.song)] == [6]
        assert result.song.roadmap == "V1-V1"
        assert [str(found) for found in result.notes] == [
            "left out: Verse 1: its slide breaks (3, 3 lines) are not kept; a slide sheet built "
            "from the source cuts it 6",
            "guessed: plain slides in a row were joined into one verse, up to each chorus, "
            "repeat marker or blank slide; check where the verses divide",
        ]

    def test_a_title_holding_the_church_license_is_dropped_and_noted(self) -> None:
        """When the title holds a license number, read_lyrics_sheet should drop it, not note it.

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

    def test_a_line_in_parentheses_that_is_no_marker_is_kept_as_words(self) -> None:
        """When an echo line is all in parentheses, read_lyrics_sheet should keep it as lyrics.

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
        """When a marker reads ``(2x)``, read_lyrics_sheet should double the block above it.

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

    def test_a_count_spelled_with_a_space_is_read_like_one_without(self) -> None:
        """When a marker reads ``(Chorus x 2)`` or ``(2 x)``, read_lyrics_sheet should repeat it.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            marker("(2 x)"),
            spacer(),
            words("Sit amet"),
            marker("(Chorus x 2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-CC-V2-CC"
        assert all(found.kind is not NoteKind.LEFT_OUT for found in result.notes)

    def test_a_parenthesized_line_with_a_label_word_kept_as_words_is_noted(self) -> None:
        """When a line in parentheses holds a label word, read_lyrics_sheet should note its line.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"), words("(Repeat Chorus)"))

        # Act
        result = read(document)

        # Assert
        assert section(result.song).lines == lines("Lorem ipsum", "(Repeat Chorus)")
        assert (
            NoteKind.GUESSED,
            "line 5: a line in parentheses was kept as words; it may have been meant as a "
            "repeat marker",
        ) in [(found.kind, found.text) for found in result.notes]

    def test_a_count_right_after_a_label_marker_repeats_that_marker(self) -> None:
        """When ``(x2)`` follows ``(Chorus)``, read_lyrics_sheet should repeat the chorus.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(
            words("Lorem ipsum"),
            spacer(),
            words("Amet lorem", bold=True),
            spacer(),
            words("Sit amet"),
            marker("(Chorus)"),
            marker("(x2)"),
        )

        # Act
        result = read(document)

        # Assert
        assert result.song.roadmap == "V1-C-V2-CC"
        assert all(found.kind is not NoteKind.LEFT_OUT for found in result.notes)

    def test_a_count_marker_after_a_blank_line_repeats_the_block_above(self) -> None:
        """When ``(x2)`` follows a blank line, read_lyrics_sheet should double the block above it.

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
        """When a marker says ``(Refrain)``, read_lyrics_sheet should repeat the chorus.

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
        """When a marker names a missing chorus, read_lyrics_sheet should note it by line.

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
        """When case or punctuation differs, read_lyrics_sheet should match the same chorus.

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
        assert [item.label for item in sections_of(result.song)] == ["Chorus", "Verse 1"]
        assert result.song.roadmap == "C-V1-C-V1"

    def test_a_block_longer_than_a_slide_is_a_verse_of_its_own(self) -> None:
        """When a slide sheet has a long block, read_lyrics_sheet should not join the verses.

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
        assert [(item.label, len(item.lines)) for item in sections_of(result.song)] == [
            ("Verse 1", 1),
            ("Verse 2", 7),
            ("Verse 3", 1),
        ]
        assert result.song.roadmap == "V1-V2-V3-V3"
        assert "line 6: a block longer than a slide was kept as a verse of its own" in [
            found.text for found in result.notes
        ]

    def test_a_different_license_is_noted_without_its_number(self) -> None:
        """When the CCLI line names another license, read_lyrics_sheet should not note the number.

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

    def test_brackets_in_the_title_and_the_words_become_parentheses(self) -> None:
        """When brackets or braces appear, read_lyrics_sheet should still import the sheet.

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
        assert section(result.song).lines == lines("Lorem (ipsum)")
        texts = [note.text for note in result.notes if note.kind is NoteKind.CHANGED]
        assert texts == [
            "line 4: brackets or braces were changed to parentheses",
            "the title line held brackets or braces; changed to parentheses",
        ]

    def test_a_given_congregation_kind_overrides_a_slide_guess(self) -> None:
        """When the kind given is congregation, read_lyrics_sheet should not read a slide sheet.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"), spacer(), words("Dolor sit"))
        options = ImportOptions(sheet_kind=SourceKind.CONGREGATION_SHEET)

        # Act
        result = read_lyrics_sheet(word_lines(document), options)

        # Assert
        texts = [found.text for found in result.notes]
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert [item.kind for item in sections_of(result.song)] == [
            SectionKind.VERSE,
            SectionKind.VERSE,
        ]
        assert result.song.roadmap is None
        assert (
            "read as a congregation lyrics sheet, as its name says; its blocks and repeat "
            "markers look like a slide sheet"
        ) in texts
        assert not any(
            text.startswith("read as a slide lyrics sheet: no repeat markers") for text in texts
        )

    def test_a_congregation_sheet_given_with_a_repeat_marker_gets_no_road_map(self) -> None:
        """When a congregation sheet has a repeat marker, read_lyrics_sheet should note no road map.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        document = sheet(words("Lorem ipsum"), marker("(x2)"), spacer(), words("Dolor sit"))
        options = ImportOptions(sheet_kind=SourceKind.CONGREGATION_SHEET)

        # Act
        result = read_lyrics_sheet(word_lines(document), options)

        # Assert
        assert result.kind is SourceKind.CONGREGATION_SHEET
        assert result.song.roadmap is None
        assert any("no road map" in found.text for found in result.notes)

    def test_a_given_slide_kind_overrides_a_congregation_guess(self) -> None:
        """When the kind given is slide, read_lyrics_sheet should not read a congregation sheet.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        verse = [
            words(text)
            for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Sed", "Do", "Eiusmod")
        ]
        document = sheet(*verse)
        options = ImportOptions(sheet_kind=SourceKind.SLIDE_SHEET)

        # Act
        result = read_lyrics_sheet(word_lines(document), options)

        # Assert
        assert result.kind is SourceKind.SLIDE_SHEET
        assert (
            "read as a slide lyrics sheet, as its name says; it has no repeat markers and a "
            "block longer than a slide"
        ) in [found.text for found in result.notes]

    @pytest.mark.parametrize("kind", [SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET])
    def test_a_given_kind_equal_to_the_guess_changes_nothing(self, kind: SourceKind) -> None:
        """When the kind given is the guessed kind, read_lyrics_sheet should give the same song.

        Function under test: :func:`songsheets.importers.lyrics_sheet.read_lyrics_sheet`
        """
        # Arrange
        if kind is SourceKind.SLIDE_SHEET:
            body = [words("Lorem ipsum"), spacer(), words("Dolor sit")]
        else:
            body = [
                words(text)
                for text in ("Lorem", "Ipsum", "Dolor", "Sit", "Amet", "Sed", "Do", "Eiusmod")
            ]
        lines_ = word_lines(sheet(*body))

        # Act
        guessed = read_lyrics_sheet(lines_, ImportOptions())
        given = read_lyrics_sheet(lines_, ImportOptions(sheet_kind=kind))

        # Assert
        assert guessed.kind is kind
        assert given.song == guessed.song
        assert not any(found.text.startswith("read as a") for found in given.notes)

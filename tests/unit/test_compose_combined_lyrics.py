"""Tests for the combined lyrics file."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from songsheets.compose import ComposeError, slide_lyrics
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    combined_chords,
    combined_lyrics,
    lyrics_block,
    lyrics_outline,
)
from songsheets.compose.model import BlockKind
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CCLI_LICENSE_ENV, PACKET_LYRICS
from songsheets.service.model import Reading, ServiceSection
from tests.compose_helpers import (
    LICENSE,
    all_lines,
    entry,
    license_words_in,
    song_of,
    text_of,
    texts,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)
VT = chr(0x0B)
"""A vertical tab: Word's line break when pasted, which a Word file cannot hold."""
SOURCE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{x_roadmap: V1-C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Sit amet consectetur",
    "{end_of_chorus}",
)


def lyrics(*source: str) -> Document:
    """Return the slide lyrics sheet of the Lorem source, built as the command builds it."""
    return slide_lyrics(song_of(*(source or SOURCE)), with_license=False).document


def reading_part(
    heading: str = "CTW", *, lyrics_heading: bool = False, in_lyrics: bool = True
) -> SectionPart:
    """Return a section with a reading of one leader line and one line everyone reads."""
    section = ServiceSection(
        line=1,
        heading=heading,
        reading=Reading("Lorem 1:2, 6", "ESV", text="x"),
        lyrics_heading=lyrics_heading,
        in_lyrics=in_lyrics,
    )
    return SectionPart(section, ("Lorem ipsum.", "All: Dolor sit."))


EMPTY = Document((), lyrics().page)
TITLE = Line((Run("Lorem Ipsum", 14.0, bold=True),), 14.0)
WORDS = Line((Run("Dolor sit amet", 14.0),), 14.0)
SPACER = Line((), 12.0)
NOTE = Line((Run("[instrumental: blank slide]", 12.0, italic=True),), 12.0)
CCLI = Line((Run("CCLI Song # 0000000", 6.0),), 6.0)
HEAD = [TITLE, SPACER, WORDS, SPACER]
NOTE_CASES = {
    "between verses": (
        [*HEAD, NOTE, SPACER, WORDS, SPACER, CCLI],
        [*HEAD, WORDS, SPACER, CCLI],
    ),
    "last, then a spacer": ([*HEAD, NOTE, SPACER, CCLI], [*HEAD, CCLI]),
    "last, no spacer": ([*HEAD, NOTE, CCLI], [*HEAD, CCLI]),
}
"""Slide lyrics lines holding a blank-slide note, and the same lines without it."""
PARTS = (
    reading_part(),
    SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY),
    SectionPart(ServiceSection(line=3, heading="Prayer Time")),
    SongPart(entry(2, "Lorem Ipsum"), EMPTY, lyrics()),
)


def sheet_of(*lines: Line) -> Document:
    """Return a one-paragraph slide lyrics sheet made of ``lines``."""
    return Document((Paragraph(tuple(lines)),), EMPTY.page)


class TestCombinedLyrics:
    """Tests of :func:`songsheets.compose.combined.combined_lyrics`."""

    def test_a_reading_is_a_heading_paragraph_then_a_text_paragraph(self) -> None:
        """When a section has a reading, combined_lyrics should print two paragraphs for it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        heading, text = paragraphs[1], paragraphs[2]
        assert [text_of(line) for line in heading.lines] == ["Lorem 1:2, 6 ESV"]
        assert heading.spacing_after == 0
        assert all(run.bold for run in heading.lines[0].runs)
        assert [text_of(line) for line in text.lines] == ["Lorem ipsum.", "All: Dolor sit."]
        assert [run.bold for run in text.lines[1].runs] == [True, False]

    def test_a_section_with_no_reading_is_not_printed(self) -> None:
        """When a section has no reading, combined_lyrics should leave it out.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        printed = texts(combined_lyrics(DAY, PARTS).document)

        # Assert
        assert "Prayer Time" not in printed
        assert not any(text.startswith("CTW") for text in printed)

    def test_a_reading_that_is_not_in_the_lyrics_is_left_out(self) -> None:
        """When a reading is not in the lyrics, combined_lyrics should leave it out.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (reading_part("Responsive Reading", lyrics_heading=True, in_lyrics=False),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert "Lorem 1:2, 6 ESV" not in printed
        assert "Responsive Reading" not in printed
        assert "Lorem ipsum." not in printed

    def test_a_reading_that_is_not_in_the_lyrics_is_in_the_chords_file(self) -> None:
        """When a reading is not in the lyrics, combined_chords should still print it.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        parts = (reading_part("Responsive Reading", in_lyrics=False),)

        # Act
        printed = texts(combined_chords(DAY, parts).document)

        # Assert
        assert "Lorem ipsum." in printed

    def test_the_first_paragraph_is_the_date_in_regular_12_point(self) -> None:
        """When the file is built, combined_lyrics should start it with the date, regular 12 pt.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        first = combined_lyrics(DAY, PARTS).document.paragraphs[0]

        # Assert
        (line,) = first.lines
        assert [(run.text, run.size, run.bold) for run in line.runs] == [
            ("January 4, 2026", 12.0, False)
        ]

    def test_a_lyrics_heading_is_a_paragraph_of_one_line_above_the_reference(self) -> None:
        """When a section asks for its heading, combined_lyrics should print it as its own line.

        The heading, the reference and the text are three paragraphs, and each heading is one
        line: the bulletin command reads a paragraph whose first line is all bold and that
        has more lines after it as a song, which would hide the reading's text.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (reading_part("Responsive Reading", lyrics_heading=True),)

        # Act
        paragraphs = combined_lyrics(DAY, parts).document.paragraphs

        # Assert
        heading_paragraphs = paragraphs[1:3]
        assert [text_of(p.lines[0]) for p in heading_paragraphs] == [
            "Responsive Reading",
            "Lorem 1:2, 6 ESV",
        ]
        assert all(len(p.lines) == 1 for p in heading_paragraphs)
        assert all(run.bold for p in heading_paragraphs for run in p.lines[0].runs)
        assert [p.spacing_after for p in heading_paragraphs] == [0, 0]
        text_lines = [text_of(line) for line in paragraphs[3].lines]
        assert text_lines == ["Lorem ipsum.", "All: Dolor sit."]

    def test_reading_and_hymnal_paragraphs_are_not_column_starts_and_have_8_points_after(
        self,
    ) -> None:
        """When a reading's text or a hymnal song is printed, combined_lyrics should space it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        text, hymnal = paragraphs[2], paragraphs[3]
        assert [p.column_break_before for p in (text, hymnal)] == [False, False]
        assert [p.spacing_after for p in (text, hymnal)] == [160, 160]

    def test_a_hymnal_song_with_no_words_is_only_its_title_and_number(self) -> None:
        """When a hymnal song has no words, combined_lyrics should print its line and no words.

        A hymnal song in the skipped tail of ``lyrics-file: skip last N songs`` (no words
        given) still gets its line: the bulletin command reads the printed title from it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY, None),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert printed == ["January 4, 2026", "Amet Consectetur  #133"]

    def test_a_hymnal_song_with_words_is_its_number_line_and_then_its_words(self) -> None:
        """When a hymnal song has words, combined_lyrics should print the number, then words.

        The number line starts a column and has no space after it; the words' paragraph
        starts no column, its first line all bold, with 8 points after it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY, lyrics()),)

        # Act
        paragraphs = combined_lyrics(DAY, parts).document.paragraphs

        # Assert
        number, words = paragraphs[1], paragraphs[2]
        assert [text_of(line) for line in number.lines] == ["Amet Consectetur  #133"]
        assert text_of(words.lines[0]) == "Lorem Ipsum"
        assert all(run.bold for run in words.lines[0].runs)
        assert [p.column_break_before for p in (number, words)] == [True, False]
        assert [p.spacing_after for p in (number, words)] == [0, 160]

    def test_a_number_only_line_has_8_points_after_it(self) -> None:
        """When a hymnal song has no words, combined_lyrics should leave 8 points after it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY),)

        # Act
        paragraph = combined_lyrics(DAY, parts).document.paragraphs[1]

        # Assert
        assert (paragraph.column_break_before, paragraph.spacing_after) == (False, 160)

    def test_a_song_with_no_hymnal_number_and_no_words_prints_nothing(self) -> None:
        """When a song has neither a hymnal number nor words, combined_lyrics should leave it out.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        parts = (SongPart(entry(1, "Lorem Ipsum"), EMPTY),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        assert printed == ["January 4, 2026"]

    def test_a_hymnal_song_is_its_title_and_number(self) -> None:
        """When a song is from the hymnal, combined_lyrics should print its title and number.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        paragraphs = combined_lyrics(DAY, PARTS).document.paragraphs

        # Assert
        (line,) = paragraphs[3].lines
        assert [(run.text, run.bold) for run in line.runs] == [
            ("Amet Consectetur", True),
            ("  #133", False),
        ]

    def test_a_song_printed_in_full_starts_a_column_with_only_its_title_bold(self) -> None:
        """When a song's words are printed, combined_lyrics should start a column, chorus not bold.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        song = combined_lyrics(DAY, PARTS).document.paragraphs[4]

        # Assert
        assert song.column_break_before is True
        bold = [text_of(line) for line in song.lines if any(run.bold for run in line.runs)]
        assert bold == ["Lorem Ipsum"]
        assert "Sit amet consectetur" in [text_of(line) for line in song.lines]

    def test_a_songs_ccli_line_has_no_license_number(self) -> None:
        """When a song's words are printed, combined_lyrics should end them before the license.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange: the same song built with its license kept does print the words and number
        kept = texts(slide_lyrics(song_of(*SOURCE)).document)
        assert license_words_in(kept)
        assert f"CCLI License # {LICENSE}" in " ".join(kept)

        # Act
        printed = texts(combined_lyrics(DAY, PARTS).document)

        # Assert
        ccli = [text for text in printed if text.startswith("CCLI Song # 0000000")]
        assert len(ccli) == 1
        assert "0000 Lorem Ipsum Publishing" in ccli[0]
        assert not license_words_in(printed)

    def test_the_footer_carries_the_license_line(self) -> None:
        """When the file is built, combined_lyrics should give it the license footer.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        footer = combined_lyrics(DAY, PARTS).document.footer

        # Assert
        assert footer is not None
        assert footer.center[0].text == f"CCLI License # {LICENSE}"

    def test_a_missing_license_number_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license variable is not set, combined_lyrics should refuse to build.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV, raising=False)

        # Act & Assert
        with pytest.raises(ComposeError, match="license number is not set"):
            combined_lyrics(DAY, PARTS)

    @pytest.mark.parametrize("number", ["133a", "\u0663", "1 3", "", "-1", "1\x0b"], ids=repr)
    def test_a_hymnal_number_that_is_not_plain_digits_is_refused(self, number: str) -> None:
        """When a hymnal song's number is not ASCII digits, combined_lyrics should refuse it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        part = SongPart(entry(1, "Amet Consectetur", hymnal=number), EMPTY)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"Amet Consectetur.*whole number"):
            combined_lyrics(DAY, (part,))

    def test_the_date_is_set_at_the_sheets_date_size(self) -> None:
        """When the sheet names a date size, combined_lyrics should print the date at that size.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        sheet = replace(PACKET_LYRICS, date_pt=9.0)

        # Act
        first = combined_lyrics(DAY, PARTS, sheet).document.paragraphs[0]

        # Assert
        assert [(run.text, run.size) for run in first.lines[0].runs] == [("January 4, 2026", 9.0)]

    def test_a_sheet_with_no_date_size_is_refused(self) -> None:
        """When the sheet has no date size, combined_lyrics should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        sheet = replace(PACKET_LYRICS, date_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="date size"):
            combined_lyrics(DAY, PARTS, sheet)

    def test_a_ccli_line_pasted_into_the_copyright_prints_clean_with_no_license(self) -> None:
        """When a song's copyright holds a whole CCLI line, the lyrics file should print it clean.

        The song source has no ``{meta: ccli}`` line: its copyright holds the song number, the
        sign, the publisher and the license number, and the year is a directive of its own. The
        printed line has one sign, the year and no license number (that is the footer's).

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        sign = chr(0xA9)
        source = (
            "{title: Lorem Ipsum}",
            "{composer: Dolor Sit}",
            f"{{copyright: CCLI Song # 0000000 {sign} Lorem Ipsum Publishing "
            "(w. by Dolor Sit) CCLI License # 99999}",
            "{year: 2001}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum dolor",
            "{end_of_verse}",
        )
        parts = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, lyrics(*source)),)

        # Act
        printed = texts(combined_lyrics(DAY, parts).document)

        # Assert
        ccli = [text for text in printed if "CCLI Song" in text]
        assert ccli == [f"CCLI Song # 0000000 {sign} 2001 Lorem Ipsum Publishing (w. by Dolor Sit)"]
        assert not license_words_in(printed)
        assert "99999" not in " ".join(printed)

    @pytest.mark.parametrize(
        "part",
        [
            reading_part(f"Respon{VT}sive", lyrics_heading=True),
            SectionPart(
                ServiceSection(
                    line=1,
                    heading="CTW",
                    reading=Reading("Lorem 1:2", f"E{VT}SV", text="x"),
                ),
                ("Lorem ipsum.",),
            ),
            SongPart(entry(1, f"Amet{VT}Consectetur", hymnal="133"), EMPTY),
        ],
        ids=["section heading", "translation", "hymnal song name"],
    )
    def test_text_a_word_file_cannot_hold_is_refused(self, part: SectionPart | SongPart) -> None:
        """When a printed string holds a control character, combined_lyrics should refuse it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError):
            combined_lyrics(DAY, (part,))

    @pytest.mark.parametrize("case", list(NOTE_CASES))
    def test_a_note_for_the_slide_builder_is_left_out(self, case: str) -> None:
        """When a song's slide lyrics hold a blank-slide note, combined_lyrics should drop it.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange
        noted, plain = NOTE_CASES[case]
        with_note = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, sheet_of(*noted)),)
        without = (SongPart(entry(1, "Lorem Ipsum"), EMPTY, sheet_of(*plain)),)

        # Act
        printed = texts(combined_lyrics(DAY, with_note).document)

        # Assert
        assert printed == texts(combined_lyrics(DAY, without).document)
        assert not any(text.startswith("[") for text in printed)
        assert "Dolor sit amet" in printed


class TestCombinedLyricsChurch:
    """Tests of the church name in :func:`songsheets.compose.combined.combined_lyrics`."""

    def test_the_first_line_names_the_church(self) -> None:
        """When a church is given, combined_lyrics should print it after the date.

        Function under test: :func:`songsheets.compose.combined.combined_lyrics`
        """
        # Arrange & Act
        built = combined_lyrics(DAY, (), church="Lorem Ipsum Church")

        # Assert
        assert texts(built.document)[0] == "January 4, 2026  Lorem Ipsum Church"
        assert built.notes == ()

    def test_the_outline_holds_the_date_lines_notes(self) -> None:
        """When the name is too long, lyrics_outline should keep the date line's notes.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        name = "Lorem Ipsum " * 40

        # Act
        outline = lyrics_outline(DAY, (), church=name.strip())

        # Assert
        assert outline.notes == ("the date line is wider than the column and is not cut",)
        assert combined_lyrics(DAY, (), church=name.strip()).notes == outline.notes

    def test_no_church_gives_no_notes(self) -> None:
        """When no church is given, lyrics_outline should hold no notes.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange & Act
        outline = lyrics_outline(DAY, ())

        # Assert
        assert outline.notes == ()


class TestLyricsBlock:
    """Tests of :func:`songsheets.compose.combined.lyrics_block`."""

    def test_only_the_title_stays_bold(self) -> None:
        """When a slide lyrics sheet is made ready, lyrics_block should keep only the title bold.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = lyrics()
        assert any(run.bold for line in all_lines(document)[1:] for run in line.runs)

        # Act
        lines = all_lines(lyrics_block(document))

        # Assert
        assert all(run.bold for run in lines[0].runs)
        assert not any(run.bold for line in lines[1:] for run in line.runs)
        assert not any(line.break_bold for line in lines[1:])

    def test_the_result_is_one_paragraph_of_the_same_words(self) -> None:
        """When a slide lyrics sheet is made ready, lyrics_block should keep every line's words.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = lyrics()

        # Act
        block = lyrics_block(document)

        # Assert
        assert len(block.paragraphs) == 1
        assert texts(block) == texts(document)

    def test_a_ccli_line_is_kept_whole_even_if_its_copyright_says_license(self) -> None:
        """When the copyright text holds "CCLI License", lyrics_block should not cut it short.

        The slide lyrics sheet is built with no license number, so nothing is cut here.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        source = tuple(
            "{copyright: 0000 CCLI License Lorem}" if line.startswith("{copyright") else line
            for line in SOURCE
        )

        # Act
        printed = texts(lyrics_block(lyrics(*source)))

        # Assert
        assert any(text.endswith("0000 CCLI License Lorem") for text in printed)

    def test_a_note_before_the_title_leaves_the_title_bold(self) -> None:
        """When a sheet starts with a note, lyrics_block should still keep the title bold.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = sheet_of(NOTE, SPACER, TITLE, SPACER, WORDS, SPACER, CCLI)

        # Act
        lines = all_lines(lyrics_block(document))

        # Assert
        assert text_of(lines[0]) == "Lorem Ipsum"
        assert all(run.bold for run in lines[0].runs)
        assert not any(run.bold for line in lines[1:] for run in line.runs)

    def test_a_blank_slide_note_and_the_spacer_after_it_are_dropped(self) -> None:
        """When a sheet holds a blank-slide note, lyrics_block should drop it and its spacer.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = sheet_of(TITLE, SPACER, NOTE, SPACER, WORDS, SPACER, CCLI)

        # Act
        printed = texts(lyrics_block(document))

        # Assert
        assert printed == ["Lorem Ipsum", "", "Dolor sit amet", "", "CCLI Song # 0000000"]

    def test_a_blank_first_line_is_kept(self) -> None:
        """When a sheet's first line is blank, lyrics_block should keep that line.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = sheet_of(SPACER, TITLE, WORDS)

        # Act
        printed = texts(lyrics_block(document))

        # Assert
        assert printed == ["", "Lorem Ipsum", "Dolor sit amet"]

    def test_only_one_blank_line_goes_with_a_note(self) -> None:
        """When a note is followed by two blank lines, lyrics_block should keep the second.

        Function under test: :func:`songsheets.compose.combined.lyrics_block`
        """
        # Arrange
        document = sheet_of(TITLE, SPACER, NOTE, SPACER, SPACER, WORDS)

        # Act
        printed = texts(lyrics_block(document))

        # Assert
        assert printed == ["Lorem Ipsum", "", "", "Dolor sit amet"]


class TestLyricsOutline:
    """Tests of :func:`songsheets.compose.combined.lyrics_outline`."""

    def test_a_heading_wider_than_the_column_is_abbreviated_and_noted(self) -> None:
        """When a reading heading is wider than the column, lyrics_outline should abbreviate it.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        reference = "1 Thessalonians 5:16-18; 2 Corinthians 13:11-14; Philippians 4:4-7"
        section = ServiceSection(
            line=1, heading="Lorem", reading=Reading(reference, "NIV", text="x")
        )
        part = SectionPart(section, ("Lorem ipsum.",))

        # Act
        outline = lyrics_outline(DAY, (part,))

        # Assert
        paragraph = outline.blocks[1].paragraphs[0]
        assert len(paragraph.lines) == 1
        heading = paragraph.lines[0]
        assert text_of(heading).startswith("1 Thess. 5:16-18; 2 Cor. 13:11-14;")
        assert all(run.bold for run in heading.runs)
        assert outline.notes
        assert outline.notes[0].startswith("reading heading abbreviated to fit its column: ")

    def test_a_hymnal_song_with_words_is_one_song_block_of_two_paragraphs(self) -> None:
        """When a hymnal song has words, lyrics_outline should make one SONG block of two.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        parts = (SongPart(entry(1, "Amet Consectetur", hymnal="133"), EMPTY, lyrics()),)

        # Act
        block = lyrics_outline(DAY, parts).blocks[1]

        # Assert
        assert (block.kind, block.name, len(block.paragraphs)) == (
            BlockKind.SONG,
            "Amet Consectetur",
            2,
        )

"""Tests for turning a combined chords file into its large print copy."""

from __future__ import annotations

import pytest

from songsheets.check import Kind, Sheet, check_document
from songsheets.compose import ComposeError
from songsheets.compose.large_print import ColumnBreak, Layout, Spot, large_print_copy
from songsheets.compose.text import run_width
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.profile import ALLOWANCE, PACKET, PACKET_LARGE_PRINT
from tests.chart_helpers import (
    authors,
    ccli,
    chord_line,
    chords,
    label,
    lyric,
    roadmap,
    spacer,
    title,
)
from tests.compose_helpers import chord_starts, text_of, texts

BODY = PACKET.body_pt
LARGE = PACKET_LARGE_PRINT.body_pt
FIRST, SECOND = "Lorem ipsum dolor sit amet,", "Consectetur adipiscing elit sed"
WIDE = f"{FIRST} {SECOND[0].lower()}{SECOND[1:]}"
PAGE = PageSetup(
    margin_top=PACKET.margin_top,
    margin_bottom=PACKET.margin_bottom,
    margin_left=PACKET.margin_left,
    margin_right=PACKET.margin_right,
)
FOOTER = Footer((Run("CCLI License # 0000000", 6),), 12)


def cued_chords(text: str, cue: str) -> Line:
    """Return a chord line with ``cue`` two spaces after its last chord."""
    line = chord_line(f"{text}  ")
    return Line((*line.runs, Run(cue, 11, bold=True, italic=True)), BODY, break_bold=True)


def numbered_title(text: str, number: str) -> Line:
    """Return a title line with a hymnal number after it."""
    line = title(text)
    return Line((*line.runs, Run(f"  ({number})", BODY)), line.break_size, break_bold=True)


def song(*body: Line, heading: Line | None = None, end: Line | None = None) -> Paragraph:
    """Return a song's paragraph: its header, a spacer, ``body``, a spacer and its last line."""
    header = (heading or title("Lorem Ipsum"), authors("Dolor Sit"), roadmap("V1-V2"))
    return Paragraph(
        (*header, spacer(), *body, spacer(), end or ccli("CCLI Song # 0000000")), spacing_after=160
    )


def file_of(*paragraphs: Paragraph) -> Document:
    """Return a combined chords file of ``paragraphs`` with the packet's page and footer."""
    return Document(paragraphs, PAGE, FOOTER)


def built(*body: Line, layout: Layout | None = None) -> tuple[list[str], tuple[str, ...]]:
    """Return the section lines (after the header) of a one-song file, and the notes."""
    result = large_print_copy(file_of(song(*body)), layout or Layout())
    return texts(result.document)[4:-2], result.notes


class TestLargePrintCopy:
    """large_print_copy: sizes, chord places, wide lines, headers and a person's layout."""

    # ---------- sizes (rules 2.6) ----------

    def test_every_element(self) -> None:
        """When a song is enlarged, large_print_copy should give each element its large print size.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(label("Verse 1", "quietly"), chord_line("G"), lyric("Lorem ipsum")))
        sheet = PACKET_LARGE_PRINT

        # Act
        lines = large_print_copy(packet, Layout()).document.paragraphs[0].lines

        # Assert
        sizes = [line.runs[0].size if line.runs else line.break_size for line in lines]
        assert sizes == [
            sheet.title_pt,
            sheet.authors_pt,
            LARGE,
            sheet.spacer_pt,
            LARGE,
            LARGE,
            LARGE,
            sheet.spacer_pt,
            sheet.ccli_pt,
        ]
        assert lines[4].runs[-1].size == sheet.cue_pt

    def test_small_chord_word(self) -> None:
        """When a chord holds a small word, large_print_copy should set the word at 11 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = Line((Run("D", BODY, bold=True), Run("sus", 10, bold=True)), BODY, break_bold=True)

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        assert [run.size for run in result.document.paragraphs[0].lines[5].runs] == [14, 11]

    def test_ordinal_in_a_cue(self) -> None:
        """When a cue holds an ordinal, large_print_copy should make its ending superscript (2.5).

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(label("Verse 1", "2nd half"), chord_line("G"), lyric("Lorem")))

        # Act
        runs = large_print_copy(packet, Layout()).document.paragraphs[0].lines[4].runs

        # Assert
        assert [run.text for run in runs if run.superscript] == ["nd"]

    def test_page_and_footer_are_kept(self) -> None:
        """When a file is enlarged, large_print_copy should keep its page setup and footer.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(label("Verse 1"), chord_line("G"), lyric("Lorem")))

        # Act
        result = large_print_copy(packet, Layout()).document

        # Assert
        assert (result.page, result.footer) == (PAGE, FOOTER)

    def test_the_result_keeps_the_rules(self) -> None:
        """When a file with a cut line is enlarged, check_document should find nothing wrong.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(label("Verse 1"), chords(WIDE, {0: "G", 28: "D"}), lyric(WIDE)))

        # Act
        result = large_print_copy(packet, Layout()).document

        # Assert
        assert check_document(result, Kind(Sheet.COMBINED_CHORDS, large_print=True)) == []

    # ---------- chords stay over their syllables at 14 pt ----------

    def test_each_chord_is_over_its_letter(self) -> None:
        """When a line fits, large_print_copy should put each chord where its letter is at 14 pt.

        The regular line is itself up to the allowance off, and so is the copy.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit"
        packet = file_of(song(label("Verse 1"), chords(words, {0: "G", 12: "C"}), lyric(words)))

        # Act
        line = large_print_copy(packet, Layout()).document.paragraphs[0].lines[5]

        # Assert
        wanted = run_width(Run(words[:12], LARGE))
        starts = dict(chord_starts(line))
        assert starts["G"] == 0
        assert abs(starts["C"] - wanted) <= 2 * ALLOWANCE

    def test_a_cue_on_the_chord_line_keeps_two_spaces(self) -> None:
        """When a cue follows a chord, large_print_copy should keep two spaces between.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), cued_chords("G", "cresc."), lyric("Lorem ipsum"))

        # Assert
        assert lines[1].startswith("G  ") and lines[1].endswith("cresc.")

    # ---------- a pair wider than the column is cut in two ----------

    def test_cut_after_punctuation(self) -> None:
        """When a line is too wide, large_print_copy should cut it and give each half its chords.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, notes = built(label("Verse 1"), chords(WIDE, {0: "G", 28: "D"}), lyric(WIDE))

        # Assert
        assert [line.strip() for line in lines] == ["Verse 1", "G", FIRST, "D", SECOND]
        assert notes == ("line cut in two: Lorem ipsum ... / Consectetur adipiscing ...",)

    @pytest.mark.parametrize(
        ("start", "expected"),
        [(0, ["G", FIRST, SECOND]), (28, [FIRST, "G", SECOND])],
        ids=["chords in the first half", "chords in the second half"],
    )
    def test_a_half_with_no_chords(self, start: int, expected: list[str]) -> None:
        """When one half has no chords, large_print_copy should leave no blank line above it (2.3).

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), chords(WIDE, {start: "G"}), lyric(WIDE))

        # Assert
        assert lines[1:] == expected

    def test_a_line_with_no_chords(self) -> None:
        """When a wide line has no chords, large_print_copy should cut it with no chord lines.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), chord_line("G"), lyric("Lorem"), lyric(WIDE))

        # Assert
        assert lines == ["Verse 1", "G", "Lorem", FIRST, SECOND]

    def test_a_chord_line_cue_goes_with_its_half(self) -> None:
        """When a chord-line cue is over the first half, large_print_copy should keep it there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), cued_chords("G", "cresc."), lyric(WIDE))

        # Assert
        assert lines == ["Verse 1", "G  cresc.", FIRST, SECOND]

    def test_never_cut_at_or_inside_a_trailing_cue(self) -> None:
        """When only a cue makes a line too wide, large_print_copy should not cut the cue off.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit"

        # Act
        lines, _ = built(
            label("Verse 1"), chord_line("G"), lyric(words, "consectetur adipiscing elit sed do")
        )

        # Assert
        assert not any(line.lower().startswith("consectetur") for line in lines)

    def test_chords_past_the_words_move_under(self) -> None:
        """When only the chords run past the column, large_print_copy should move them under.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"

        # Act
        lines, notes = built(
            label("Verse 1"), chord_line("G" + " " * 66 + "G#m7 | F#m7 | C#m7"), lyric(words)
        )

        # Assert
        assert lines == ["Verse 1", "G", words, "G#m7 | F#m7 | C#m7"]
        assert notes == ("chords moved under the line: Lorem ipsum ...",)

    def test_chords_moved_under_never_start_with_a_bar(self) -> None:
        """When the first mark past the words is a bar, large_print_copy should leave it above.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"
        bar = chords(words, {0: "G", len(words) + 2: "|"})
        run = chord_line(text_of(bar) + " G#m7 | F#m7 | C#m7")

        # Act
        lines, _ = built(label("Verse 1"), run, lyric(words))

        # Assert
        assert lines[1].endswith("|")
        assert lines[3] == "G#m7 | F#m7 | C#m7"

    def test_a_line_that_cannot_be_cut_is_reported(self) -> None:
        """When no cut makes both halves fit, large_print_copy should leave the line and say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        word = "Lorem" * 12

        # Act
        lines, notes = built(label("Verse 1"), chord_line("G"), lyric(word))

        # Assert
        assert lines == ["Verse 1", "G", word]
        assert len(notes) == 1 and notes[0].endswith("is wider than the column and is not cut")

    def test_a_reading_is_left_to_wrap(self) -> None:
        """When a long line is part of a reading, large_print_copy should leave it whole.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        reading = Paragraph((lyric(WIDE + " " + WIDE),), spacing_after=160)
        after = song(label("Verse 1"), chord_line("G"), lyric("Lorem"))
        after = Paragraph((*after.lines, lyric(WIDE)), spacing_after=160)

        # Act
        result = large_print_copy(file_of(reading, after), Layout())

        # Assert
        assert texts(result.document)[0] == WIDE + " " + WIDE
        assert texts(result.document)[-1] == WIDE
        assert result.notes == ()

    # ---------- titles and one-line notes that are too wide at the larger size ----------

    def test_hymnal_number_moves_to_the_authors_line(self) -> None:
        """When a title and number are too wide, large_print_copy should move the number (3A 6b).

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(heading=numbered_title("Lorem Ipsum Dolor Sit Amet", "140")))

        # Act
        lines = texts(large_print_copy(packet, Layout()).document)

        # Assert
        assert lines[:2] == ["Lorem Ipsum Dolor Sit Amet", "(140) Dolor Sit"]

    def test_a_long_title_is_set_smaller(self) -> None:
        """When a title alone is too wide, large_print_copy should make it just small enough.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(heading=title("Lorem Ipsum Dolor Sit Amet Elit")))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        large = result.document.paragraphs[0].lines[0].runs[0]
        assert LARGE < large.size < PACKET_LARGE_PRINT.title_pt
        assert run_width(large) <= PACKET_LARGE_PRINT.column_width
        assert result.notes == (f"title set at {large.size:g} pt: Lorem Ipsum ...",)

    def test_a_long_passage_note_is_set_at_the_regular_size(self) -> None:
        """When an interlude note is too wide at 14 pt, large_print_copy should set it at 12 (2.7).

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        note = Line((Run("Interlude: " + "G | D | A | E | " * 4 + "D", BODY, bold=True),), 7)

        # Act
        result = large_print_copy(file_of(song(note)), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[4].runs[0].size == BODY

    def test_a_repeat_cue_joins_the_chords_under_it(self) -> None:
        """When a repeat cue stands over a chord-only line, large_print_copy should join them.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        cue = Line((Run("repeat to Lorem", 11, bold=True, italic=True),), BODY)

        # Act
        lines, _ = built(
            label("Verse 1"), chord_line("G"), lyric("Lorem"), cue, chord_line("C | G x2")
        )

        # Assert
        assert lines[-1] == "repeat to Lorem  C | G x2"

    # ---------- the column breaks and spacing a person chose for one sunday ----------

    def test_column_breaks(self) -> None:
        """When breaks name a song and a section, large_print_copy should start columns there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (
            label("Verse 1"),
            chord_line("G"),
            lyric("Lorem"),
            spacer(),
            label("Verse 2"),
            chord_line("C"),
        )
        packet = file_of(song(*body, lyric("Dolor"), heading=numbered_title("Lorem Ipsum", "140")))
        layout = Layout(
            column_breaks=(
                ColumnBreak(Spot("Lorem Ipsum")),
                ColumnBreak(Spot("Lorem Ipsum", "Verse 2")),
            )
        )

        # Act
        paragraphs = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["Lorem Ipsum  (140)", "Verse 2"]
        assert all(p.column_break_before for p in paragraphs)
        assert text_of(paragraphs[0].lines[-1]) == "Lorem"

    def test_a_break_to_the_right_column(self) -> None:
        """When a break asks for the right column, large_print_copy should leave one column empty.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum"), right_column=True),))

        # Act
        paragraphs = large_print_copy(file_of(song()), layout).document.paragraphs

        # Assert
        assert [p.column_break_before for p in paragraphs] == [True, True]
        assert texts(Document(paragraphs[:1], PAGE)) == [""]

    def test_spacing_marks(self) -> None:
        """When spacing marks are given, large_print_copy should shrink, drop and close those gaps.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (
            label("Verse 1"),
            chord_line("G"),
            lyric("Lorem"),
            spacer(),
            label("Verse 2"),
            chord_line("C"),
        )
        layout = Layout(
            small_spacer_above=(Spot("Lorem Ipsum", "Verse 2"),),
            no_spacer_above=(Spot("Lorem Ipsum", "CCLI"),),
            no_gap_after=(Spot("Lorem Ipsum", "CCLI"),),
        )

        # Act
        (paragraph,) = large_print_copy(
            file_of(song(*body, lyric("Dolor"))), layout
        ).document.paragraphs

        # Assert
        assert paragraph.lines[7].break_size == PACKET.spacer_pt
        assert text_of(paragraph.lines[-2]) == "Dolor"
        assert paragraph.spacing_after == 0

    def test_a_mark_with_no_line_is_refused(self) -> None:
        """When a mark names a line that is not there, large_print_copy should name the mark.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", "Verse 1")),))

        # Act / Assert
        with pytest.raises(ComposeError, match="no place for the column break at Verse 1"):
            large_print_copy(file_of(song(label("Verse 10"))), layout)

    def test_the_regular_files_breaks_are_dropped(self) -> None:
        """When a song was divided to fit the regular file, large_print_copy should rejoin it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        whole = song(label("Verse 1"), chord_line("G"), lyric("Lorem"))
        rest = Paragraph(
            (label("Verse 2"), chord_line("C"), lyric("Dolor")), column_break_before=True
        )

        # Act
        paragraphs = large_print_copy(file_of(whole, rest), Layout()).document.paragraphs

        # Assert
        assert len(paragraphs) == 1
        assert not paragraphs[0].column_break_before

    def test_a_title_with_no_authors_line(self) -> None:
        """When a song has no authors line, large_print_copy should give the number its own line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        heading = numbered_title("Lorem Ipsum Dolor Sit Amet", "140")
        packet = file_of(Paragraph((heading, roadmap("V1-V2"), spacer(), label("Verse 1"))))

        # Act
        lines = texts(large_print_copy(packet, Layout()).document)

        # Assert
        assert lines[:3] == ["Lorem Ipsum Dolor Sit Amet", "(140)", "V1-V2"]

    def test_a_title_may_shrink_to_the_body_size(self) -> None:
        """When a title fits only at 14 pt, large_print_copy should use it and still find it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        name = "Lorem Ipsum Dolor Sit Amet Consecte"
        layout = Layout(column_breaks=(ColumnBreak(Spot(name)),))

        # Act
        (paragraph,) = large_print_copy(
            file_of(song(heading=title(name))), layout
        ).document.paragraphs

        # Assert
        assert paragraph.lines[0].runs[0].size == LARGE
        assert paragraph.column_break_before

    def test_a_wide_chord_only_line_is_reported(self) -> None:
        """When a chord line with no words is too wide, large_print_copy should say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        _, notes = built(label("Verse 1"), chord_line("G#m7 F#m7 C#m7 | " * 4 + "B"))

        # Assert
        assert notes == ("G#m7 F#m7 ...: the chord line is wider than the column and is not cut",)

    def test_a_wide_label_line_is_reported(self) -> None:
        """When a label's cue makes its line too wide, large_print_copy should say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        _, notes = built(
            label("Verse 1"), chord_line("G"), lyric("Lorem"), label("Verse 2", "dolor sit " * 6)
        )

        # Assert
        assert notes == ("Verse 2 ...: the line is wider than the column and is not cut",)

    def test_a_repeat_cue_over_chords_with_words_is_kept_apart(self) -> None:
        """When the chords under a repeat cue have a lyric, large_print_copy should not join them.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        cue = Line((Run("repeat to Lorem", 11, bold=True, italic=True),), BODY)

        # Act
        lines, _ = built(label("Verse 1"), cue, chord_line("G"), lyric("Dolor sit"))

        # Assert
        assert lines == ["Verse 1", "repeat to Lorem", "G", "Dolor sit"]

    def test_then_is_dropped_to_fit(self) -> None:
        """When a repeat cue fits only without "then", large_print_copy should drop it and say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "repeat to Lorem ipsum dolor sit amet"
        cue = Line((Run(f"{words} then", 11, bold=True, italic=True),), BODY)

        # Act
        lines, notes = built(label("Verse 1"), cue, chord_line("C | G | F"))

        # Assert
        assert lines[-1] == f"{words}  C | G | F"
        assert notes == ("'then' dropped to fit one line: repeat to ...",)

    def test_a_capital_after_a_quotation_mark(self) -> None:
        """When the second half opens a quotation, large_print_copy should capitalize its word.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = f"{FIRST} \u201cconsectetur adipiscing elit\u201d"

        # Act
        lines, _ = built(label("Verse 1"), chord_line("G"), lyric(words))

        # Assert
        assert lines[-1] == "\u201cConsectetur adipiscing elit\u201d"

    def test_a_public_domain_credit_ends_a_song(self) -> None:
        """When a song ends with its credit, large_print_copy should leave what follows whole.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        credit = ccli("\u00a9 Lorem: Public Domain")
        whole = song(label("Verse 1"), chord_line("G"), lyric("Lorem"), end=credit)
        packet = file_of(Paragraph((*whole.lines, lyric(WIDE))))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert texts(result.document)[-1] == WIDE

    def test_two_songs_of_one_title(self) -> None:
        """When a song is in the file twice, large_print_copy should place its marks in order.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem"))
        spot = Spot("Lorem Ipsum")
        layout = Layout(column_breaks=(ColumnBreak(spot), ColumnBreak(spot, right_column=True)))

        # Act
        result = large_print_copy(file_of(song(*body), song(*body)), layout)

        # Assert
        starts = [text_of(paragraph.lines[0]) for paragraph in result.document.paragraphs]
        assert starts == ["Lorem Ipsum", "", "Lorem Ipsum"]

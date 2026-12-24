"""Tests for turning a combined chords file into its large print copy."""

from __future__ import annotations

import pytest

from songsheets.check import Kind, Sheet, check_document
from songsheets.compose import ComposeError
from songsheets.compose.large_print import ColumnBreak, Layout, Spot, large_print
from songsheets.compose.text import run_width
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.profile import ALLOWANCE, PACKET, PACKET_LARGE_PRINT

BODY = PACKET.body_pt
LARGE = PACKET_LARGE_PRINT.body_pt
SPACER = Line((), PACKET.spacer_pt)
WIDE = "Lorem ipsum dolor sit amet, consectetur adipiscing elit sed"
FIRST, SECOND = "Lorem ipsum dolor sit amet,", "Consectetur adipiscing elit sed"
PAGE = PageSetup(
    margin_top=PACKET.margin_top,
    margin_bottom=PACKET.margin_bottom,
    margin_left=PACKET.margin_left,
    margin_right=PACKET.margin_right,
)
FOOTER = Footer((Run("CCLI License # 0000000", 6),), 12)


def lyric(text: str, cue: str = "") -> Line:
    """Return a lyric line, with ``cue`` two spaces after the words when there is one."""
    runs = [Run(text, BODY)]
    if cue:
        runs += [Run("  ", BODY), Run(cue, PACKET.cue_pt or 0, bold=True, italic=True)]
    return Line(tuple(runs), BODY)


def chords(text: str, cue: str = "") -> Line:
    """Return a chord line, with ``cue`` two spaces after the last chord when there is one."""
    runs = [Run(text, BODY, bold=True)]
    if cue:
        runs += [Run("  ", BODY, bold=True), Run(cue, 11, bold=True, italic=True)]
    return Line(tuple(runs), BODY, break_bold=True)


def over(words: str, *starts: tuple[str, int]) -> Line:
    """Return a chord line with each chord over a character of ``words``, to the nearest space."""
    text = ""
    space = run_width(Run(" ", BODY, bold=True))
    for chord, index in starts:
        wanted = run_width(Run(words[:index], BODY)) if index else 0
        gap = wanted - run_width(Run(text, BODY, bold=True)) if text else wanted
        text += " " * round(gap / space) + chord
    return chords(text)


def label(text: str, cue: str = "") -> Line:
    """Return a section label line, with a cue when there is one."""
    runs = [Run(text, BODY, bold=True)]
    if cue:
        runs += [Run("  ", BODY, bold=True), Run(cue, 11, bold=True, italic=True)]
    return Line(tuple(runs), BODY, break_bold=True)


def song(*body: Line, title: str = "Lorem Ipsum", number: str = "") -> Paragraph:
    """Return a song's paragraph: title, authors, road map, ``body`` and its CCLI line."""
    heading = [Run(title, PACKET.title_pt, bold=True)]
    if number:
        heading.append(Run(f"  ({number})", BODY))
    return Paragraph(
        (
            Line(tuple(heading), PACKET.title_break_pt, break_bold=True),
            Line((Run("Dolor Sit", PACKET.authors_pt, italic=True),), PACKET.authors_break_pt),
            Line((Run("V1-V2", BODY, bold=True),), PACKET.spacer_pt),
            SPACER,
            *body,
            SPACER,
            Line((Run("CCLI Song # 0000000", PACKET.ccli_pt),), PACKET.ccli_pt),
        ),
        spacing_after=160,
    )


def file_of(*paragraphs: Paragraph) -> Document:
    """Return a combined chords file of ``paragraphs`` with the packet's page and footer."""
    return Document(paragraphs, PAGE, FOOTER)


def text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def texts(document: Document) -> list[str]:
    """Return the text of every line of a document."""
    return [text_of(line) for paragraph in document.paragraphs for line in paragraph.lines]


def built(*body: Line, layout: Layout | None = None) -> tuple[list[str], tuple[str, ...]]:
    """Return the section lines (after the header) of a one-song file, and the notes."""
    result = large_print(file_of(song(*body)), layout or Layout())
    return texts(result.document)[4:-2], result.notes


def start_of(line: Line, chord: str) -> int:
    """Return where ``chord`` starts on a chord line, in millipoints."""
    at = 0
    for run in line.runs:
        if chord in run.text:
            return at + run_width(Run(run.text[: run.text.index(chord)], run.size, run.bold))
        at += run_width(run)
    raise AssertionError(f"{chord} is not on the line")


class TestSizes:
    """The sizes of rules document 2.6."""

    def test_every_element(self) -> None:
        """When a song is enlarged, large_print should give each element its large print size.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(label("Verse 1", "quietly"), chords("G"), lyric("Lorem ipsum")))
        sheet = PACKET_LARGE_PRINT

        # Act
        lines = large_print(packet, Layout()).document.paragraphs[0].lines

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
        """When a chord holds a small word, large_print should set the word at 11 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        chord = Line((Run("D", BODY, bold=True), Run("sus", 10, bold=True)), BODY, break_bold=True)

        # Act
        result = large_print(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        assert [run.size for run in result.document.paragraphs[0].lines[5].runs] == [14, 11]

    def test_ordinal_in_a_cue(self) -> None:
        """When a cue holds an ordinal, large_print should make its ending superscript (2.5).

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(label("Verse 1", "2nd half"), chords("G"), lyric("Lorem")))

        # Act
        runs = large_print(packet, Layout()).document.paragraphs[0].lines[4].runs

        # Assert
        assert [run.text for run in runs if run.superscript] == ["nd"]

    def test_page_and_footer_are_kept(self) -> None:
        """When a file is enlarged, large_print should keep its page setup and footer.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(label("Verse 1"), chords("G"), lyric("Lorem")))

        # Act
        result = large_print(packet, Layout()).document

        # Assert
        assert (result.page, result.footer) == (PAGE, FOOTER)

    def test_the_result_keeps_the_rules(self) -> None:
        """When a file with a cut line is enlarged, check_document should find nothing wrong.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(label("Verse 1"), over(WIDE, ("G", 0), ("D", 28)), lyric(WIDE)))

        # Act
        result = large_print(packet, Layout()).document

        # Assert
        assert check_document(result, Kind(Sheet.COMBINED_CHORDS, large_print=True)) == []


class TestChordPlaces:
    """Chords stay over their syllables at 14 pt."""

    def test_each_chord_is_over_its_letter(self) -> None:
        """When a line fits, large_print should put each chord where its letter is at 14 pt.

        The regular line is itself up to half a space off, which the larger size scales.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        words = "Lorem ipsum dolor sit"
        packet = file_of(song(label("Verse 1"), over(words, ("G", 0), ("C", 12)), lyric(words)))
        half_a_space = run_width(Run(" ", LARGE, bold=True)) // 2

        # Act
        line = large_print(packet, Layout()).document.paragraphs[0].lines[5]

        # Assert
        wanted = run_width(Run(words[:12], LARGE))
        assert start_of(line, "G") == 0
        assert abs(start_of(line, "C") - wanted) <= half_a_space + ALLOWANCE

    def test_a_cue_on_the_chord_line_keeps_two_spaces(self) -> None:
        """When a cue follows a chord, large_print should keep at least two spaces between them.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Act
        lines, _ = built(label("Verse 1"), chords("G", "cresc."), lyric("Lorem ipsum"))

        # Assert
        assert lines[1].startswith("G  ") and lines[1].endswith("cresc.")


class TestWideLines:
    """A pair wider than the column is cut in two (rules 2.9 item 7)."""

    def test_cut_after_punctuation(self) -> None:
        """When a line is too wide, large_print should cut it and give each half its chords.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Act
        lines, notes = built(label("Verse 1"), over(WIDE, ("G", 0), ("D", 28)), lyric(WIDE))

        # Assert
        assert [line.strip() for line in lines] == ["Verse 1", "G", FIRST, "D", SECOND]
        assert notes == ("line cut in two: Lorem ipsum ... / Consectetur adipiscing ...",)

    @pytest.mark.parametrize(
        ("start", "expected"),
        [(0, ["G", FIRST, SECOND]), (28, [FIRST, "G", SECOND])],
        ids=["chords in the first half", "chords in the second half"],
    )
    def test_a_half_with_no_chords(self, start: int, expected: list[str]) -> None:
        """When one half has no chords, large_print should leave no blank line above it (2.3).

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Act
        lines, _ = built(label("Verse 1"), over(WIDE, ("G", start)), lyric(WIDE))

        # Assert
        assert lines[1:] == expected

    def test_a_line_with_no_chords(self) -> None:
        """When a wide line has no chords, large_print should cut it with no chord lines.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Act
        lines, _ = built(label("Verse 1"), chords("G"), lyric("Lorem"), lyric(WIDE))

        # Assert
        assert lines == ["Verse 1", "G", "Lorem", FIRST, SECOND]

    def test_a_chord_line_cue_goes_with_its_half(self) -> None:
        """When a chord-line cue is over the first half, large_print should keep it there.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Act
        lines, _ = built(label("Verse 1"), chords("G", "cresc."), lyric(WIDE))

        # Assert
        assert lines == ["Verse 1", "G  cresc.", FIRST, SECOND]

    def test_never_cut_at_or_inside_a_trailing_cue(self) -> None:
        """When only a cue makes a line too wide, large_print should not cut the cue off.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        words = "Lorem ipsum dolor sit"

        # Act
        lines, _ = built(
            label("Verse 1"), chords("G"), lyric(words, "consectetur adipiscing elit sed do")
        )

        # Assert
        assert not any(line.lower().startswith("consectetur") for line in lines)

    def test_chords_past_the_words_move_under(self) -> None:
        """When only the chords run past the column, large_print should move them under the line.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"

        # Act
        lines, notes = built(
            label("Verse 1"), chords("G" + " " * 66 + "G#m7 | F#m7 | C#m7"), lyric(words)
        )

        # Assert
        assert lines == ["Verse 1", "G", words, "G#m7 | F#m7 | C#m7"]
        assert notes == ("chords moved under the line: Lorem ipsum ...",)

    def test_chords_moved_under_never_start_with_a_bar(self) -> None:
        """When the first mark past the words is a bar, large_print should leave it above.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"
        bar = over(words + "  ", ("G", 0), ("|", len(words) + 2))
        run = chords(text_of(bar) + " G#m7 | F#m7 | C#m7")

        # Act
        lines, _ = built(label("Verse 1"), run, lyric(words))

        # Assert
        assert lines[1].endswith("|")
        assert lines[3] == "G#m7 | F#m7 | C#m7"

    def test_a_line_that_cannot_be_cut_is_reported(self) -> None:
        """When no cut makes both halves fit, large_print should leave the line and say so.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        word = "Lorem" * 12

        # Act
        lines, notes = built(label("Verse 1"), chords("G"), lyric(word))

        # Assert
        assert lines == ["Verse 1", "G", word]
        assert len(notes) == 1 and notes[0].endswith("is wider than the column and is not cut")

    def test_a_reading_is_left_to_wrap(self) -> None:
        """When a long line is part of a reading, large_print should leave it whole.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        reading = Paragraph((lyric(WIDE + " " + WIDE),), spacing_after=160)
        after = song(label("Verse 1"), chords("G"), lyric("Lorem"))
        after = Paragraph((*after.lines, lyric(WIDE)), spacing_after=160)

        # Act
        result = large_print(file_of(reading, after), Layout())

        # Assert
        assert texts(result.document)[0] == WIDE + " " + WIDE
        assert texts(result.document)[-1] == WIDE
        assert result.notes == ()


class TestHeaders:
    """Titles and one-line notes that are too wide at the larger size."""

    def test_hymnal_number_moves_to_the_authors_line(self) -> None:
        """When a title and number are too wide, large_print should move the number (3A 6b).

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(title="Lorem Ipsum Dolor Sit Amet", number="140"))

        # Act
        lines = texts(large_print(packet, Layout()).document)

        # Assert
        assert lines[:2] == ["Lorem Ipsum Dolor Sit Amet", "(140) Dolor Sit"]

    def test_a_long_title_is_set_smaller(self) -> None:
        """When a title alone is too wide, large_print should make it just small enough.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        packet = file_of(song(title="Lorem Ipsum Dolor Sit Amet Elit"))

        # Act
        result = large_print(packet, Layout())

        # Assert
        title = result.document.paragraphs[0].lines[0].runs[0]
        assert LARGE < title.size < PACKET_LARGE_PRINT.title_pt
        assert run_width(title) <= PACKET_LARGE_PRINT.column_width
        assert result.notes == (f"title set at {title.size:g} pt: Lorem Ipsum ...",)

    def test_a_long_passage_note_is_set_at_the_regular_size(self) -> None:
        """When an interlude note is too wide at 14 pt, large_print should set it at 12 (2.7).

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        note = Line((Run("Interlude: " + "G | D | A | E | " * 4 + "D", BODY, bold=True),), 7)

        # Act
        result = large_print(file_of(song(note)), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[4].runs[0].size == BODY

    def test_a_repeat_cue_joins_the_chords_under_it(self) -> None:
        """When a repeat cue stands over a chord-only line, large_print should join them.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        cue = Line((Run("repeat to Lorem", 11, bold=True, italic=True),), BODY)

        # Act
        lines, _ = built(label("Verse 1"), chords("G"), lyric("Lorem"), cue, chords("C | G x2"))

        # Assert
        assert lines[-1] == "repeat to Lorem  C | G x2"


class TestLayout:
    """The column breaks and spacing a person chose for one Sunday."""

    def test_column_breaks(self) -> None:
        """When breaks name a song and a section, large_print should start columns there.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        body = (
            label("Verse 1"),
            chords("G"),
            lyric("Lorem"),
            SPACER,
            label("Verse 2"),
            chords("C"),
        )
        packet = file_of(song(*body, lyric("Dolor"), number="140"))
        layout = Layout(
            column_breaks=(
                ColumnBreak(Spot("Lorem Ipsum")),
                ColumnBreak(Spot("Lorem Ipsum", "Verse 2")),
            )
        )

        # Act
        paragraphs = large_print(packet, layout).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["Lorem Ipsum  (140)", "Verse 2"]
        assert all(p.column_break_before for p in paragraphs)
        assert text_of(paragraphs[0].lines[-1]) == "Lorem"

    def test_a_break_to_the_right_column(self) -> None:
        """When a break asks for the right column, large_print should leave one column empty.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum"), right_column=True),))

        # Act
        paragraphs = large_print(file_of(song()), layout).document.paragraphs

        # Assert
        assert [p.column_break_before for p in paragraphs] == [True, True]
        assert texts(Document(paragraphs[:1], PAGE)) == [""]

    def test_spacing_marks(self) -> None:
        """When spacing marks are given, large_print should shrink, drop and close those gaps.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        body = (
            label("Verse 1"),
            chords("G"),
            lyric("Lorem"),
            SPACER,
            label("Verse 2"),
            chords("C"),
        )
        layout = Layout(
            small_spacer_above=(Spot("Lorem Ipsum", "Verse 2"),),
            no_spacer_above=(Spot("Lorem Ipsum", "CCLI"),),
            no_gap_after=(Spot("Lorem Ipsum", "CCLI"),),
        )

        # Act
        (paragraph,) = large_print(file_of(song(*body, lyric("Dolor"))), layout).document.paragraphs

        # Assert
        assert paragraph.lines[7].break_size == PACKET.spacer_pt
        assert text_of(paragraph.lines[-2]) == "Dolor"
        assert paragraph.spacing_after == 0

    def test_a_mark_with_no_line_is_refused(self) -> None:
        """When a mark names a line that is not there, large_print should name the mark.

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", "Verse 1")),))

        # Act / Assert
        with pytest.raises(ComposeError, match="no place for the column break at Verse 1"):
            large_print(file_of(song(label("Verse 10"))), layout)

    def test_the_regular_files_breaks_are_dropped(self) -> None:
        """When a song was divided to fit the regular file, large_print should rejoin it (3A 10).

        Function under test: :func:`songsheets.compose.large_print.large_print`
        """
        # Arrange
        whole = song(label("Verse 1"), chords("G"), lyric("Lorem"))
        rest = Paragraph((label("Verse 2"), chords("C"), lyric("Dolor")), column_break_before=True)

        # Act
        paragraphs = large_print(file_of(whole, rest), Layout()).document.paragraphs

        # Assert
        assert len(paragraphs) == 1
        assert not paragraphs[0].column_break_before

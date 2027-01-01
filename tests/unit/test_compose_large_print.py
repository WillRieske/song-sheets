"""Tests for turning a combined chords file into its large print copy."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from songsheets.check import Kind, Sheet, check_document
from songsheets.compose import large_print as large
from songsheets.compose.chordline import Spelling, chord_runs, lyric_lines, note_line
from songsheets.compose.combined import date_line
from songsheets.compose.large_print import (
    ColumnBreak,
    Layout,
    LayoutError,
    Spot,
    large_print_copy,
    large_print_outline,
)
from songsheets.compose.model import BlockKind
from songsheets.compose.readings import section_lines
from songsheets.compose.sections import sections
from songsheets.compose.text import DRAWN_MARGIN, SYMBOL_FONT, cue_runs, run_width
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.profile import (
    ALLOWANCE,
    CHART,
    CHART_LARGE_PRINT,
    PACKET,
    PACKET_LARGE_PRINT,
    SheetProfile,
)
from songsheets.service.model import Reading, ServiceSection
from tests.chart_helpers import (
    authors,
    ccli,
    chord_line,
    chords,
    label,
    lyric,
    note,
    roadmap,
    spacer,
    title,
)
from tests.compose_helpers import all_lines, chord_starts, song_of, text_of, texts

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

REPEAT_CUE = Line((Run("repeat to Lorem", 11, bold=True, italic=True),), BODY)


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


def set_limit(monkeypatch: pytest.MonkeyPatch, name: str, millipoints: int) -> None:
    """Set the module's limit ``name``, so that a test can stand exactly on it."""
    monkeypatch.setattr(f"songsheets.compose.large_print.{name}", millipoints)


TAIL_WORDS = "Lorem ipsum dolor sit amet consectet"
TAIL_OVER = {0: "G", 17: "D", 27: "Bm"}
CLOSED_UP = "Lorem ipsum ...: chords after the last word closed up"
MOVED_UNDER = "chords moved under the line: Lorem ipsum ..."


B_WORDS = "Lorem ipsum dolor sit amet, sed elit dolore"
B_OVER = {0: "G", 18: "D", 37: "A"}
B_CLOSED_UP = "Lorem ipsum ...: chords after the last word closed up"


def b_run(tail: str, over: dict[int, str] | None = None) -> Line:
    """Return a regular chord line over ``B_WORDS`` with the text ``tail`` after its chords."""
    return chord_line(text_of(chords(B_WORDS, over or B_OVER)) + tail)


def tail_run(tail: str, over: dict[int, str] | None = None) -> Line:
    """Return a regular chord line over ``TAIL_WORDS`` with the text ``tail`` after its chords."""
    return chord_line(text_of(chords(TAIL_WORDS, over or TAIL_OVER)) + tail)


IN_C = Spelling("C", "C")
NUMBERS = Spelling("C", None)
UNREADABLE = "could not be read and kept its old sizes"
NBSP = "\u00a0"


def regular_chords(*names: str, spelling: Spelling = IN_C) -> Line:
    """Return a regular chord line of ``names``, each as the chart composer draws it."""
    runs: list[Run] = []
    for name in names:
        if runs:
            runs.append(Run("  ", BODY, bold=True))
        runs.extend(chord_runs(name, spelling, PACKET))
    return Line(tuple(runs), BODY, break_bold=True)


def chord_parts(line: Line) -> list[tuple[str, float, bool, str]]:
    """Return each run of a line that holds more than spaces: its text, size, superscript, font."""
    return [
        (run.text.strip(), run.size, run.superscript, run.font)
        for run in line.runs
        if run.text.strip()
    ]


def regular_note(text: str) -> Line:
    """Return a passage note as the chart composer draws it on the regular sheet."""
    return note_line(text, IN_C, PACKET, (), "a note")


def unreadable_in(line: Line, *chords_named: str) -> Line:
    """Return ``line`` with each bold chord of the names given written ``name?``."""
    runs = tuple(
        replace(run, text=f"{run.text}?")
        if run.bold and not run.italic and run.text in chords_named
        else run
        for run in line.runs
    )
    return replace(line, runs=runs)


def chord_line_of(*body: Line) -> Line:
    """Return the chord line (the sixth line) of a one-song copy of ``body``."""
    return (
        large_print_copy(file_of(song(label("Verse 1"), *body)), Layout())
        .document.paragraphs[0]
        .lines[5]
    )


ARIAL = "Arial"


DAY = date(2027, 1, 10)
# A name too wide for the large print date line at 14 and 12 pt, and not yet at the floor.
LONG_CHURCH = "Lorem Ipsum Dolor Sit Amet Consectetur Adipiscing Elit Sed"


def date_paragraph(*runs: Run) -> Paragraph:
    """Return a first paragraph: a date line of ``runs``, a blank line and a plain line."""
    return Paragraph(
        (Line(runs, 12), Line((), PACKET.spacer_pt), Line((Run("Lorem", BODY),), BODY)),
        spacing_after=160,
    )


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
        """When a chord holds a small word, large_print_copy should set it at 15 pt superscript.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = Line((Run("D", BODY, bold=True), Run("sus", 10, bold=True)), BODY, break_bold=True)

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        runs = result.document.paragraphs[0].lines[5].runs
        assert [(run.text, run.size, run.superscript) for run in runs] == [
            ("D", 14, False),
            ("sus", 15, True),
        ]

    def test_a_raised_chord_number_is_15_pt_superscript(self) -> None:
        """When a chord holds a 12 pt superscript number, large_print_copy should set it at 15 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = Line(
            (Run("G", BODY, bold=True), Run("7", BODY, bold=True, superscript=True)),
            BODY,
            break_bold=True,
        )

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        runs = result.document.paragraphs[0].lines[5].runs
        assert [(run.text, run.size, run.bold, run.superscript) for run in runs] == [
            ("G", 14, True, False),
            ("7", 15, True, True),
        ]

    def test_no_run_comes_out_bold_11_pt(self) -> None:
        """When a song with small words and raised numbers is enlarged, no run should be bold 11 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = Line(
            (
                Run("D", BODY, bold=True),
                Run("sus", 10, bold=True),
                Run("4", BODY, bold=True, superscript=True),
            ),
            BODY,
            break_bold=True,
        )
        packet = file_of(song(label("Verse 1"), chord, lyric("Lorem")))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        runs = [run for line in all_lines(result.document) for run in line.runs]
        assert not [run for run in runs if run.bold and not run.italic and run.size == 11]

    def test_ordinal_in_a_cue(self) -> None:
        """When a cue holds an ordinal, large_print_copy should make its ending superscript.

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
        """When one half has no chords, large_print_copy should leave no blank line above it.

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
        run = chord_line(text_of(bar) + " G#m7 | F#m7 | C#m7 | G#m7 | F#m7 | C#m7 | G#m7")

        # Act
        lines, _ = built(label("Verse 1"), run, lyric(words))

        # Assert
        assert lines[1].endswith("|")
        assert lines[3].startswith("G#m7 |")

    def test_a_tail_of_chords_after_the_last_word_is_closed_up_to_fit(self) -> None:
        """When closing up the tail makes the chord line fit, large_print_copy should do so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # As typed, the last A goes under the line; closed up, with two spaces before the bar
        # and one after it, everything fits on the chord line.
        run = tail_run("        A     | A")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert len(lines) == 3
        assert lines[1].endswith("Bm         A  | A")
        assert notes == (CLOSED_UP,)

    def test_a_tail_that_fits_as_typed_is_not_changed(self) -> None:
        """When the tail fits the column, large_print_copy should leave the chord line alone.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = tail_run("   | A")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert len(lines) == 3
        assert lines[1].endswith("Bm    | A")
        assert notes == ()

    def test_a_closed_up_tail_leaves_the_chords_over_the_words(self) -> None:
        """When the tail is closed up, large_print_copy should not move a chord over a word.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        plain = chord_line_of(tail_run(""), lyric(TAIL_WORDS))

        # Act
        closed = chord_line_of(tail_run("        A     | A"), lyric(TAIL_WORDS))

        # Assert
        assert dict(chord_starts(closed))["G"] == dict(chord_starts(plain))["G"]
        for name in ("D", "Bm"):
            assert dict(chord_starts(closed))[name] == dict(chord_starts(plain))[name]

    def test_a_tail_of_chords_with_no_bar_is_closed_up(self) -> None:
        """When the tail has no bar, large_print_copy should close it up with one space between.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = tail_run("            A     E     D")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert len(lines) == 3
        assert lines[1].endswith("Bm          A E D")
        assert notes == (CLOSED_UP,)

    def test_a_turnaround_too_wide_closed_up_keeps_its_first_bar_on_top(self) -> None:
        """When the closed up tail is too wide, large_print_copy should move it after one bar.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # The bar at 34 and Fmaj at 36 both start within the last word's width, so the chord
        # line used to end "| Fmaj" with "| G6" alone under the words.
        run = tail_run(" | G6 | A | D | A | D", {**TAIL_OVER, 34: "|", 36: "Fmaj"})

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert lines[1].endswith("Bm        |")
        assert lines[3] == "Fmaj | G6 | A | D | A | D"
        assert notes == (MOVED_UNDER,)

    def test_a_bar_in_the_last_word_starts_a_tail_that_is_closed_up(self) -> None:
        """When a bar follows the last word's chord, large_print_copy should close up from it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # The bar at 34 and Fmaj at 36 start within the last word; the bar closes the measure,
        # so the tail is "| Fmaj | G6" and it is closed up, the bar starting before the words end.
        run = tail_run(" | G6", {**TAIL_OVER, 34: "|", 36: "Fmaj"})

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert len(lines) == 3
        assert lines[1].endswith("Bm    | Fmaj  | G6")
        assert notes == (CLOSED_UP,)

    def test_a_tail_that_starts_with_a_chord_moves_whole(self) -> None:
        """When the tail starts with a chord, large_print_copy should move all of it under.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = tail_run("              A | Fmaj | G6 | A | D | A")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert lines[1].endswith("Bm")
        assert lines[3] == "A | Fmaj | G6 | A | D | A"
        assert notes == (MOVED_UNDER,)

    def test_a_chord_first_tail_too_wide_to_close_up_never_starts_before_the_words_end(
        self,
    ) -> None:
        """When a chord-first tail is too wide at the end of the words, it should not slide left.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = tail_run("              A | Fmaj | G6 | A | D | A | E | F | G")
        words_width = run_width(Run(TAIL_WORDS, LARGE))

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(TAIL_WORDS))

        # Assert
        assert lines[3].startswith("A | Fmaj")
        assert notes == (MOVED_UNDER,)
        assert all(
            start < words_width for _, start in chord_starts(chord_line_of(run, lyric(TAIL_WORDS)))
        )

    def test_closing_up_is_tried_at_the_column_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the column is as wide as a closed up line, large_print_copy should use it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (tail_run("        A     | A"), lyric(TAIL_WORDS))

        def chord_line_at(limit: int) -> Line:
            set_limit(monkeypatch, "_WIDEST", limit)
            return chord_line_of(*body)

        def width(line: Line) -> int:
            return sum(map(run_width, line.runs))

        spaced = width(chord_line_of(*body))

        # Act
        at_spaced = chord_line_at(spaced)
        fewer = chord_line_at(spaced - 1)
        at_fewest = chord_line_at(width(fewer))
        fewest = chord_line_at(width(fewer) - 1)

        # Assert
        assert text_of(at_spaced).endswith("A  | A")
        assert text_of(at_fewest).endswith("A | A")
        assert all(run.bold for run in at_spaced.runs) and at_spaced.break_bold
        assert text_of(fewer).endswith("A | A")
        assert width(fewer) == spaced - run_width(Run(" ", LARGE, bold=True))
        assert text_of(fewest).endswith("Bm         A")  # one less and the bar goes under

    def test_a_fine_space_before_the_tail_is_bold(self) -> None:
        """When the tail's first gap needs a fine space, large_print_copy should draw it bold.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        fine_found = False

        # Act
        for spaces in range(1, 12):
            line = chord_line_of(tail_run(" " * spaces + "A     | A"), lyric(TAIL_WORDS))
            fine_found = fine_found or any(0 < run.size < LARGE for run in line.runs)
            assert all(run.bold for run in line.runs)

        # Assert
        assert fine_found

    def test_a_last_chord_at_the_end_of_the_last_word_cuts_the_line_in_two(self) -> None:
        """When the last chord sits at the end of the words, large_print_copy should cut the line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # No bar anywhere: "Gadd9" starts about where the words end, so it is no tail. It was
        # moved under the line, with "Bm7" alone over the words.
        run = b_run("  Gadd9", {**B_OVER, 37: "Bm7"})

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))

        # Assert
        assert notes == ("line cut in two: Lorem ipsum ... / Amet, sed ...",)
        assert lines[3].endswith("Bm7   Gadd9")
        assert lines[4] == "Amet, sed elit dolore"

    def test_a_second_chord_over_the_last_word_stays_over_the_word(self) -> None:
        """When a second chord sits over the last word, large_print_copy should not move it under.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = b_run("  E  F  G  A  B  C  D  E  F")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))

        # Assert
        assert lines[1].endswith("A  E  F")
        assert lines[2] == B_WORDS
        assert lines[3] == "G  A  B  C  D  E  F"
        assert notes == (MOVED_UNDER,)

    def test_a_tail_that_starts_with_a_bar_slides_left_to_fit(self) -> None:
        """When closing up needs room, large_print_copy should start the bar before the words end.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # The words end at 263760 and the column is 272600; the chord "A" over the last word is
        # 10108 wide. With the bar held at the end of the words the line is 281732 wide.
        run = b_run("     |  A")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))
        printed_line = chord_line_of(run, lyric(B_WORDS))

        # Assert
        assert len(lines) == 3
        assert lines[1].endswith("A    | A")
        assert notes == (B_CLOSED_UP,)
        assert sum(map(run_width, printed_line.runs)) <= 272_600

    def test_a_bar_slides_left_only_as_far_as_the_column_needs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the column is narrower, large_print_copy should slide the bar just as far more.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (b_run("     |  A"), lyric(B_WORDS))
        space = run_width(Run(" ", LARGE, bold=True))

        def printed_at(limit: int) -> Line:
            set_limit(monkeypatch, "_WIDEST", limit)
            return chord_line_of(*body)

        # Act
        wide = printed_at(272_600)
        narrow = printed_at(272_600 - 2 * space)

        # Assert
        assert 272_600 - space < sum(map(run_width, wide.runs)) <= 272_600
        assert 272_600 - 3 * space < sum(map(run_width, narrow.runs)) <= 272_600 - 2 * space
        assert dict(chord_starts(narrow))["|"] < dict(chord_starts(wide))["|"]

    def test_a_bar_that_fits_where_it_is_wanted_does_not_slide(self) -> None:
        """When the bar fits at the end of the words, large_print_copy should leave it there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = b_run("     |")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))

        # Assert
        assert lines[1].endswith("A     |")
        assert notes == ()

    def test_the_first_chord_of_a_tail_keeps_two_spaces_after_the_chord_before(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the fewest spaces are used, large_print_copy should still leave two before a chord.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        # "Gadd9" over the short last word runs past the end of the words, so the tail's first
        # chord follows it at the fewest spaces the rules allow.
        words = "Lorem ipsum dolor sit amet do"
        run = chord_line(
            text_of(chords(words, {0: "G", 18: "D", 27: "Gadd9"})) + " " * 24 + "A     | A"
        )
        body = (run, lyric(words))
        spaced = sum(map(run_width, chord_line_of(*body).runs))
        set_limit(monkeypatch, "_WIDEST", spaced - 1)

        # Act
        fewest = text_of(chord_line_of(*body))

        # Assert
        assert fewest.endswith("Gadd9  A | A")

    def test_leading_bars_of_a_moved_tail_stay_on_the_chord_line(self) -> None:
        """When two bars start a tail that moves, large_print_copy should keep both on top.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = b_run("   |  |  Fmaj  | G6 | A | D | A | D")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))

        # Assert
        assert lines[1].endswith("A   |  |")
        assert lines[3] == "Fmaj  | G6 | A | D | A | D"
        assert notes == (MOVED_UNDER,)

    def test_leading_bars_that_do_not_fit_on_top_move_under_with_the_rest(self) -> None:
        """When the bars do not fit the chord line, large_print_copy should move them too.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        run = b_run("     |" + " " * 20 + "|  Fmaj  | G6 | A | D | A | D")

        # Act
        lines, notes = built(label("Verse 1"), run, lyric(B_WORDS))

        # Assert
        assert lines[1].endswith("A     |")
        assert lines[3].startswith("|")
        assert notes == (MOVED_UNDER,)

    def test_a_fine_space_before_a_closed_up_tail_is_bold(self) -> None:
        """When closing up needs a fine space before the tail, large_print_copy should bold it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet, sed elit"
        typed = text_of(chords(words, {0: "G", 18: "D"})) + " " * (len(words) - 11) + "A     | A"

        # Act
        line = chord_line_of(chord_line(typed), lyric(words))

        # Assert
        assert any(0 < run.size < LARGE for run in line.runs)
        assert all(run.bold for run in line.runs)

    def test_a_leading_bar_is_kept_on_top_when_the_line_is_exactly_as_wide_as_the_column(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the chord line with the bar is as wide as the column, the bar should stay on top.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"
        bar = chords(words, {0: "G", len(words) + 2: "|"})
        body = (
            chord_line(text_of(bar) + " G#m7 | F#m7 | C#m7 | G#m7 | F#m7 | C#m7 | G#m7"),
            lyric(words),
        )
        with_bar = sum(map(run_width, chord_line_of(*body).runs))

        # Act
        set_limit(monkeypatch, "_WIDEST", with_bar)
        fits = chord_line_of(*body)
        set_limit(monkeypatch, "_WIDEST", with_bar - 1)
        too_wide = chord_line_of(*body)

        # Assert
        assert text_of(fits).endswith("|")
        assert not text_of(too_wide).endswith("|")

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
        result = large_print_copy(packet, Layout())

        # Assert
        assert texts(result.document)[:2] == ["Lorem Ipsum Dolor Sit Amet", "(140) Dolor Sit"]
        assert result.notes == ("hymnal number moved under the title: Lorem Ipsum ...",)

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
        """When an interlude note is too wide at 14 pt, large_print_copy should set it at 12.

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
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem"))

        # Act
        lines, _ = built(*body, REPEAT_CUE, chord_line("C | G x2"))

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

    @pytest.mark.parametrize(
        ("layout", "starts"),
        [
            (Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum")),)), "Lorem Ipsum  (GS 311)"),
            (
                Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum (GS 311)")),)),
                "Lorem Ipsum  (GS 311)",
            ),
            (Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", "Verse 2")),)), "Verse 2"),
        ],
        ids=["title", "title with acronym", "line"],
    )
    def test_column_breaks_find_a_title_with_a_hymnal_acronym(
        self, layout: Layout, starts: str
    ) -> None:
        """When a title ends with an acronym and number, large_print_copy should still find it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), spacer(), label("Verse 2"), chord_line("C"))
        packet = file_of(song(*body, heading=numbered_title("Lorem Ipsum", "GS 311")))

        # Act
        paragraphs = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs if p.column_break_before] == [starts]
        assert text_of(paragraphs[0].lines[0]) == "Lorem Ipsum  (GS 311)"

    def test_an_acronym_that_is_too_wide_moves_to_the_authors_line(self) -> None:
        """When a title and its acronym are too wide, large_print_copy should move both.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(heading=numbered_title("Lorem Ipsum Dolor Sit Amet", "GS 311")))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert texts(result.document)[:2] == ["Lorem Ipsum Dolor Sit Amet", "(GS 311) Dolor Sit"]

    def test_a_title_keeps_its_own_parentheses(self) -> None:
        """When a title ends in parentheses that are not a hymnal label, it should be found whole.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(heading=title("Lorem (Ipsum 23)")))
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem (Ipsum 23)")),))

        # Act
        paragraphs = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert text_of(paragraphs[0].lines[0]) == "Lorem (Ipsum 23)"
        assert paragraphs[0].column_break_before

    def test_the_outline_names_a_song_without_its_acronym(self) -> None:
        """When a title has an acronym and number, large_print_outline should leave them out.

        Function under test: :func:`songsheets.compose.large_print.large_print_outline`
        """
        # Arrange
        packet = file_of(song(heading=numbered_title("Lorem Ipsum", "GS 311")))

        # Act
        outline, _ = large_print_outline(packet, Layout())

        # Assert
        assert [(b.kind, b.name) for b in outline.blocks] == [(BlockKind.SONG, "Lorem Ipsum")]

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
        with pytest.raises(LayoutError, match="no place for the column break at Verse 1"):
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
        """When a repeat cue fits only without "then", large_print_copy should drop it.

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

    @pytest.mark.parametrize("named", ["Lorem ipsum", "G"], ids=["words", "chords"])
    def test_a_break_never_parts_chords_from_words(self, named: str) -> None:
        """When a break names a line of words or chords, large_print_copy should refuse it (3A 9d).

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem ipsum"))
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", named)),))

        # Act / Assert
        with pytest.raises(LayoutError, match=f"no place for the column break at {named}"):
            large_print_copy(file_of(song(*body)), layout)

    def test_a_mark_passes_over_words_to_its_label(self) -> None:
        """When words start as a label does, large_print_copy should put the mark at the label.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Bridge ipsum"), spacer())
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", "Bridge")),))
        packet = file_of(song(*body, label("Bridge"), chord_line("C"), lyric("Dolor")))

        # Act
        _, second = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert text_of(second.lines[0]) == "Bridge"

    def test_breaks_find_the_right_song(self) -> None:
        """When two songs share a label, large_print_copy should break only the song named.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem"))
        packet = file_of(song(*body), song(*body, heading=title("Dolor Sit")))
        layout = Layout(column_breaks=(ColumnBreak(Spot("dolor sit", "Verse 1")),))

        # Act
        paragraphs = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["Lorem Ipsum", "Dolor Sit", "Verse 1"]
        assert [p.column_break_before for p in paragraphs] == [False, False, True]

    def test_several_breaks_in_one_song(self) -> None:
        """When one song has three breaks, large_print_copy should keep every line in its part.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = [
            line
            for number in "1234"
            for line in (label(f"Verse {number}"), chord_line("G"), lyric("Lorem"), spacer())
        ]
        spots = [Spot("Lorem Ipsum", f"Verse {number}") for number in "234"]
        layout = Layout(
            column_breaks=tuple(ColumnBreak(spot) for spot in spots), no_gap_after=(spots[1],)
        )

        # Act
        paragraphs = large_print_copy(file_of(song(*body[:-1])), layout).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs[1:]] == ["Verse 2", "Verse 3", "Verse 4"]
        assert [len(p.lines) for p in paragraphs] == [7, 3, 3, 5]
        assert [p.spacing_after for p in paragraphs] == [160, 160, 0, 160]

    def test_a_missing_blank_line_is_refused(self) -> None:
        """When a spacing mark names a line with none above, large_print_copy should refuse it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem"), label("Verse 2"))
        spot = Spot("Lorem Ipsum", "Verse 2")

        # Act / Assert
        with pytest.raises(LayoutError, match="removed blank line above Verse 2"):
            large_print_copy(file_of(song(*body)), Layout(no_spacer_above=(spot,)))
        with pytest.raises(LayoutError, match="smaller blank line above Verse 2"):
            large_print_copy(file_of(song(*body)), Layout(small_spacer_above=(spot,)))

    def test_the_next_songs_break_is_dropped(self) -> None:
        """When a new song starts with a column break, large_print_copy should drop it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        second = replace(song(heading=title("Dolor Sit")), column_break_before=True)

        # Act
        paragraphs = large_print_copy(file_of(song(), second), Layout()).document.paragraphs

        # Assert
        assert [p.column_break_before for p in paragraphs] == [False, False]

    def test_a_section_with_no_break_stays_apart(self) -> None:
        """When a paragraph starts with a label but no break, large_print_copy should not join it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        rest = Paragraph((label("Verse 2"), chord_line("C"), lyric("Dolor")))

        # Act
        result = large_print_copy(file_of(song(), rest), Layout())

        # Assert
        assert len(result.document.paragraphs) == 2

    @pytest.mark.parametrize(("before", "after"), [(0, 0), (1, 0), (0, 2), (1, 1)])
    def test_one_blank_line_where_a_song_is_rejoined(self, before: int, after: int) -> None:
        """When a divided song is rejoined, large_print_copy should leave one spacer at the join.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (title("Lorem Ipsum"), label("Verse 1"), chord_line("G"), lyric("Lorem"))
        rest = (label("Verse 2"), chord_line("C"), lyric("Dolor"))
        packet = file_of(
            Paragraph((*lines, *[spacer()] * before)),
            Paragraph((*[Line((), 16)] * after, *rest), column_break_before=True),
        )

        # Act
        (whole,) = large_print_copy(packet, Layout()).document.paragraphs

        # Assert
        assert [text_of(line) for line in whole.lines[3:6]] == ["Lorem", "", "Verse 2"]
        assert whole.lines[4].break_size == PACKET_LARGE_PRINT.spacer_pt

    @pytest.mark.parametrize(
        ("rest", "joined"),
        [
            ((label("Verse 2"), chord_line("C"), lyric("Dolor")), ["Lorem", "", "Verse 2"]),
            ((chord_line("C"), lyric("Dolor")), ["Lorem", "C", "Dolor"]),
        ],
        ids=["a section", "inside a section"],
    )
    def test_a_song_divided_by_an_empty_column_comes_back_as_one_song(
        self, rest: tuple[Line, ...], joined: list[str]
    ) -> None:
        """When an empty column divides a song, large_print_copy should join the two parts.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (title("Lorem Ipsum"), label("Verse 1"), chord_line("G"), lyric("Lorem"))
        empty_column = Paragraph((Line((), 16),), column_break_before=True)
        packet = file_of(Paragraph(lines), empty_column, Paragraph(rest, column_break_before=True))

        # Act
        (whole,) = large_print_copy(packet, Layout()).document.paragraphs

        # Assert
        assert [text_of(line) for line in whole.lines[3 : 3 + len(joined)]] == joined
        assert not whole.column_break_before
        assert text_of(whole.lines[-1]) == "Dolor"

    def test_a_break_inside_a_section_is_closed_up(self) -> None:
        """When a section goes on after a break, large_print_copy should join it with no blank line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (title("Lorem Ipsum"), label("Verse 1"), chord_line("G"), lyric("Lorem"))
        rest = Paragraph((chord_line("C"), lyric("Dolor")), column_break_before=True)

        # Act
        result = large_print_copy(file_of(Paragraph(lines), rest), Layout())

        # Assert
        assert texts(result.document)[2:] == ["G", "Lorem", "C", "Dolor"]

    def test_a_part_with_only_a_hard_space_is_dropped(self) -> None:
        """When a break leaves only a hard space before it, large_print_copy should drop that part.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        hard_space = Line((Run(chr(0xA0), BODY),), BODY)
        packet = file_of(Paragraph((hard_space, title("Lorem Ipsum"), label("Verse 1"))))
        layout = Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum")),))

        # Act
        (paragraph,) = large_print_copy(packet, layout).document.paragraphs

        # Assert
        assert text_of(paragraph.lines[0]) == "Lorem Ipsum"

    def test_a_bar_that_does_not_fit_moves_under(self) -> None:
        """When a closing bar makes the chords too wide, large_print_copy should move it under.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"
        over = chords(words, {0: "G", len(words) - 1: "Fmaj7"})
        run = chord_line(text_of(over) + " | C | D | E")

        # Act
        lines, _ = built(label("Verse 1"), run, lyric(words))

        # Assert
        assert lines[1].endswith("Fmaj7")
        assert lines[3] == "| C | D | E"

    def test_wide_chords_over_the_last_word_are_reported(self) -> None:
        """When chords run past the column with others moved, large_print_copy should say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet consectet"
        over = chords(words, {0: "G", len(words) - 1: "C#m7/G#"})

        # Act
        _, notes = built(label("Verse 1"), chord_line(text_of(over) + "  C D"), lyric(words))

        # Assert
        assert notes[-1].endswith("the chord line is wider than the column and is not cut")

    def test_wide_lines_before_the_first_chords(self) -> None:
        """When a wide line comes before a song's chords, large_print_copy should cut or report it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (
            title("Lorem Ipsum"),
            roadmap("V1-V2-V3-V4-V5-V6-V7-V8-V9-B8-B9-Tag", tempo="72"),
            label("Verse 1", "dolor sit " * 6),
            lyric(WIDE),
        )

        # Act
        result = large_print_copy(file_of(Paragraph(lines)), Layout())

        # Assert
        assert texts(result.document)[-2:] == [FIRST, SECOND]
        assert [text.partition(":")[0] for text in result.notes] == [
            "V1-V2-V3-V4-V5-V6-V7-V8-V9-B8-B9-Tag 72 ...",
            "Verse 1 ...",
            "line cut in two",
        ]

    def test_a_reading_inside_a_song_is_left_whole(self) -> None:
        """When a song holds a reading, large_print_copy should let it wrap until the next label.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        verse = (chord_line("G"), lyric("Lorem"))

        # Act
        lines, notes = built(
            label("Verse 1"), *verse, label("Reading"), lyric(WIDE), label("Verse 2"), lyric(WIDE)
        )

        # Assert
        assert lines == ["Verse 1", "G", "Lorem", "Reading", WIDE, "Verse 2", FIRST, SECOND]
        assert len(notes) == 1

    def test_a_note_with_bold_chords_is_set_at_the_regular_size(self) -> None:
        """When a wide note holds bold chords, large_print_copy should set it at 12 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        wide = note("outro:", bold_chords="G#m7 | F#m7 | C#m7 | B7 | G#m7 | F")

        # Act
        result = large_print_copy(file_of(song(wide)), Layout())

        # Assert
        assert {run.size for run in result.document.paragraphs[0].lines[4].runs} == {BODY}
        assert result.notes == ("note set at 12 pt: outro: G#m7 ...",)

    def test_a_note_that_fits_grows(self) -> None:
        """When a passage note fits at 14 pt, large_print_copy should set it at 14 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        result = large_print_copy(file_of(song(note("intro:", "lorem ipsum"))), Layout())

        # Assert
        assert {run.size for run in result.document.paragraphs[0].lines[4].runs} == {LARGE}
        assert result.notes == ()

    def test_a_cue_over_words_with_no_chords_goes_with_its_half(self) -> None:
        """When only a cue stands over a wide line, large_print_copy should keep it over its half.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        cue = Line((Run(" " * 52 + "cresc.", 11, bold=True, italic=True),), BODY)

        # Act
        lines, _ = built(label("Verse 1"), cue, lyric(WIDE))

        # Assert
        assert [line.strip() for line in lines] == ["Verse 1", FIRST, "cresc.", SECOND]

    def test_a_chord_only_line_keeps_its_spaces(self) -> None:
        """When a chord-only line holds small words, large_print_copy should keep its typed spaces.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """

        # Arrange
        def bold(text: str, size: float = BODY) -> Run:
            """Return a bold run."""
            return Run(text, size, bold=True)

        line = Line(
            (bold("G F"), bold("maj", 10), bold("7 | C"), bold("add", 10), bold("9    D")), 12
        )

        # Act
        result = large_print_copy(file_of(song(label("Intro"), line)), Layout())

        # Assert
        large = result.document.paragraphs[0].lines[5]
        assert text_of(large) == "G Fmaj7 | Cadd9    D"
        assert [run.size for run in large.runs] == [14, 15, 14, 15, 14]

    @pytest.mark.parametrize(
        ("words", "first"),
        [
            (
                "Lorem ipsum dolor sit, amet consectetur adipiscing elit sed do",
                "Lorem ipsum dolor sit,",
            ),
            (
                "Lorem ipsum, dolor sit amet consectetur adipiscing elit sed do",
                "Lorem ipsum, dolor sit amet",
            ),
            (
                "Lorem ipsum dolor \u201csit,\u201d amet consectetur adipiscing elit sed",
                "Lorem ipsum dolor \u201csit,\u201d",
            ),
            (
                "Lorem ipsum dolor sit\u2014 amet consectetur adipiscing elit sed do",
                "Lorem ipsum dolor sit\u2014",
            ),
            (
                "Lorem ipsum dolor sit con - sec - tetur adipiscing elit sed do",
                "Lorem ipsum dolor sit",
            ),
            (
                "Lorem ipsum dolor sit amet- consectetur adipiscing elit",
                "Lorem ipsum dolor sit",
            ),
            (
                "Lorem, ipsum dolor sit amet consectetur adipiscing",
                "Lorem, ipsum dolor sit amet",
            ),
        ],
        ids=[
            "after a comma",
            "comma too early",
            "comma in quotes",
            "dash",
            "not in a word",
            "not after a hyphen",
            "comma too early with both halves fitting",
        ],
    )
    def test_where_a_line_is_cut(self, words: str, first: str) -> None:
        """When a line can be cut in several places, large_print_copy should take the best.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), chord_line("G"), lyric(words))

        # Assert
        assert lines[2] == first

    def test_the_indent_is_no_place_to_cut(self) -> None:
        """When an indented line has one long word, large_print_copy should not cut at the indent.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, notes = built(label("Verse 1"), chord_line("G"), lyric("     " + "Lorem" * 12))

        # Assert
        assert lines[-1] == "     " + "Lorem" * 12
        assert len(notes) == 1

    def test_a_chord_after_a_wider_capital(self) -> None:
        """When a cut widens the first letter, large_print_copy should move later chords with it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = f"{FIRST} tempor incididunt ut labore"
        at = words.index("incididunt")
        packet = file_of(song(label("Verse 1"), chords(words, {0: "G", at: "C"}), lyric(words)))

        # Act
        lines = large_print_copy(packet, Layout()).document.paragraphs[0].lines

        # Assert
        wanted = run_width(Run("Tempor ", LARGE))
        assert text_of(lines[8]).startswith("Tempor ")
        assert abs(dict(chord_starts(lines[7]))["C"] - wanted) <= 2 * ALLOWANCE

    def test_a_chord_of_several_pieces_stays_whole(self) -> None:
        """When a chord has small and raised pieces, large_print_copy should keep it in one piece.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = Line(
            (
                Run("G  F", BODY, bold=True),
                Run("#", BODY, bold=True, superscript=True),
                Run("m", BODY, bold=True),
                Run("7", BODY, bold=True, superscript=True),
            ),
            BODY,
            break_bold=True,
        )

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lo"))), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[5]
        assert text_of(line) == "G  F#m7"
        assert all(run.bold for run in line.runs)

    def test_crowded_marks_keep_their_least_gaps(self) -> None:
        """When marks crowd a line, large_print_copy should keep their least gaps.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """

        # Arrange
        def bold(text: str, size: float, *, italic: bool = False) -> Run:
            """Return a bold run."""
            return Run(text, size, bold=True, italic=italic)

        # The first chord is drawn as a regular file has it (sus at 10 pt), so it is as wide as
        # the large print chord and the fixed position asks for less than one space.
        line = Line(
            (
                bold("G", BODY),
                bold("sus", 10),
                bold(" ", 2),
                bold("C", BODY),
                bold("p", 11, italic=True),
            ),
            12,
        )

        # Act
        lines, _ = built(label("Verse 1"), line, lyric("Lorem"))

        # Assert
        assert lines[1] == "Gsus C  p"

    def test_a_fine_space_lands_a_chord(self) -> None:
        """When whole spaces miss a letter, large_print_copy should add a fine space.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet"
        found = []

        # Act
        for at in (6, 8, 12, 14, 18, 22):
            line = chords(words, {at: "C"})
            result = large_print_copy(file_of(song(label("Verse 1"), line, lyric(words))), Layout())
            large = result.document.paragraphs[0].lines[5]
            found.append((at, dict(chord_starts(large))["C"], {run.size for run in large.runs}))

        # Assert
        for at, start, _ in found:
            assert abs(start - run_width(Run(words[:at], LARGE))) <= 2 * ALLOWANCE
        assert any(sizes != {LARGE} for _, _, sizes in found)

    def test_a_title_too_wide_at_any_size_is_reported(self) -> None:
        """When no size makes a title fit, large_print_copy should set it at 14 pt and say so.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        result = large_print_copy(file_of(song(heading=title("Lorem Ipsum " * 4))), Layout())

        # Assert
        assert result.notes == (
            "title set at 14 pt: Lorem Ipsum ...",
            "Lorem Ipsum ...: the title is wider than the column and is not cut",
        )

    def test_an_authors_line_that_starts_with_the_number(self) -> None:
        """When a regular file's number is on the authors line, large_print_copy should keep it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        names = "Dolor Sit, Amet Consectetur, tr. Adipiscing Elit, Sed Do Eiusmod"
        by = Line((Run("(140) ", BODY), *authors(names).runs), BODY)
        packet = file_of(Paragraph((title("Lorem Ipsum"), by, roadmap("V1"), label("Verse 1"))))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert texts(result.document)[1] == f"(140) {names}"

    def test_a_title_at_the_smallest_title_size(self) -> None:
        """When a song's title is at 14 pt, large_print_copy should still take it as the title.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        heading = Line((Run("Lorem Ipsum", PACKET.title_break_pt, bold=True),), 14, break_bold=True)
        packet = file_of(song(label("Verse 1"), heading=heading))

        # Act
        result = large_print_copy(
            packet, Layout(column_breaks=(ColumnBreak(Spot("Lorem Ipsum", "Verse 1")),))
        )

        # Assert
        assert len(result.document.paragraphs) == 2

    def test_a_size_the_rules_do_not_name(self) -> None:
        """When a run has a size of its own, large_print_copy should grow it with the body.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = Line((Run("Lorem ", BODY), Run("ipsum", 9)), BODY)

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), words)), Layout())

        # Assert
        assert [run.size for run in result.document.paragraphs[0].lines[5].runs] == [LARGE, 10.5]

    def test_a_cut_keeps_the_runs_of_each_half(self) -> None:
        """When a wide line has several runs, large_print_copy should cut it in the right run.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = Line(
            (
                Run(f"{FIRST} consectetur ", BODY),
                Run("adipiscing", BODY, italic=True),
                Run(" elit", BODY),
            ),
            BODY,
        )

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), words)), Layout())

        # Assert
        first, second = result.document.paragraphs[0].lines[5:7]
        assert text_of(first) == FIRST
        assert [(run.text, run.italic) for run in second.runs] == [
            ("Consectetur ", False),
            ("adipiscing", True),
            (" elit", False),
        ]

    def test_italic_words_are_cut_as_words(self) -> None:
        """When a wide line ends in plain italics, large_print_copy should cut inside them.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = Line(
            (
                Run("Lorem ", BODY),
                Run("ipsum dolor sit amet, consectetur elit sed", BODY, italic=True),
            ),
            BODY,
        )

        # Act
        lines, _ = built(label("Verse 1"), words)

        # Assert
        assert lines[1:] == [FIRST, "Consectetur elit sed"]

    def test_a_line_that_ends_in_dots(self) -> None:
        """When a wide line's last word has no letters, large_print_copy should still cut it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Act
        lines, _ = built(label("Verse 1"), lyric(f"{WIDE} ..."))

        # Assert
        assert lines[1:] == [FIRST, f"{SECOND} ..."]

    def test_a_tail_of_chords_that_cannot_close_up_moves_under_from_its_first_chord(self) -> None:
        """When a tail of chords is too wide closed up, large_print_copy should move all of it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit"

        # Act
        lines, _ = built(
            label("Verse 1"),
            chord_line("G" + " " * 35 + "C    D    Em    Am    F    G    C    Bm    E    Dm    A"),
            lyric(words),
        )

        # Assert
        assert lines[1:3] == ["G", words]
        assert lines[3].startswith("C")

    def test_a_cue_past_the_words_is_not_moved_under(self) -> None:
        """When only a cue runs past the column, large_print_copy should cut the words instead.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet"

        # Act
        lines, notes = built(
            label("Verse 1"),
            cued_chords("G" + " " * 28, "lorem ipsum dolor sit amet"),
            lyric(words),
        )

        # Assert
        assert not any("moved under" in text for text in notes)
        assert len(lines) == 5

    def test_a_cue_that_starts_past_the_words_is_not_moved_under(self) -> None:
        """When only a cue starts past the words, large_print_copy should cut the words instead.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = cued_chords("G" + " " * 43, "repeat to Chorus")

        # Act
        lines, _ = built(label("Verse 1"), chord, lyric("Lorem ipsum dolor sit amet"))

        # Assert
        stripped = [line.strip() for line in lines[1:]]
        assert stripped == ["G", "Lorem ipsum", "repeat to Chorus", "Dolor sit amet"]

    def test_chords_that_all_start_past_the_words(self) -> None:
        """When no chord is over the words, large_print_copy should cut them, with no blank line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = chord_line(" " * 30 + "G#m7 | F#m7 | C#m7 | B")

        # Act
        lines, _ = built(label("Verse 1"), chord, lyric("Lorem ipsum"))

        # Assert
        assert [line.strip() for line in lines[1:]] == [
            "Lorem",
            "G#m7   | F#m7   | C#m7   | B",
            "Ipsum",
        ]

    def test_a_repeat_cue_at_the_end_of_a_song(self) -> None:
        """When a repeat cue's chords end the file, large_print_copy should join the two.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(Paragraph((title("Lorem Ipsum"), REPEAT_CUE, chord_line("G"))))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert len(result.document.paragraphs[0].lines) == 2

    def test_a_repeat_cue_over_the_last_words(self) -> None:
        """When a file ends in a cue, chords and words, large_print_copy should not join them.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (title("Lorem Ipsum"), REPEAT_CUE, chord_line("G"), lyric("Lorem"))

        # Act
        result = large_print_copy(file_of(Paragraph(lines)), Layout())

        # Assert
        assert texts(result.document)[1:] == ["repeat to Lorem", "G", "Lorem"]

    # ---------- lines that stand exactly on a limit ----------

    @pytest.mark.parametrize(
        ("body", "heading"),
        [
            ((), numbered_title("Lorem Ipsum Dolor", "140")),
            ((label("Intro"), chord_line("G#m7 | F#m7 | C#m7 | B")), None),
            ((label("Verse 1"), chord_line("G"), lyric("Lorem ipsum dolor sit amet")), None),
            ((note("intro:", "lorem ipsum dolor sit amet"),), None),
            ((label("Verse 1"), REPEAT_CUE, chord_line("C | G x2")), None),
            ((label("Verse 1"), chord_line("G"), lyric(WIDE)), None),
            (
                (
                    label("Verse 1"),
                    chord_line("G" + " " * 66 + "G#m7 | F#m7 | C#m7"),
                    lyric("Lorem ipsum dolor sit amet consectet"),
                ),
                None,
            ),
            (
                (
                    label("Verse 1"),
                    chord_line("G" + " " * 66 + "| G#m7 | F#m7 | C#m7"),
                    lyric("Lorem ipsum dolor sit amet consectet"),
                ),
                None,
            ),
        ],
        ids=[
            "title",
            "chord-only line",
            "words",
            "passage note",
            "joined repeat cue",
            "half of a cut line",
            "words with chords moved under",
            "chords with their closing bar",
        ],
    )
    def test_a_line_exactly_as_wide_as_the_column_fits(
        self, body: tuple[Line, ...], heading: Line | None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the widest line just fills the column, large_print_copy should change nothing.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(song(*body, heading=heading))
        roomy = large_print_copy(packet, Layout())
        widest = max(sum(map(run_width, line.runs)) for line in all_lines(roomy.document))
        set_limit(monkeypatch, "_WIDEST", widest)

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert texts(result.document) == texts(roomy.document)
        assert result == roomy

    def test_a_short_half_of_exactly_the_least_share(self) -> None:
        """When punctuation leaves exactly 35% of a line, large_print_copy should cut after it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        first, second = "Magna eiusmod,", "ut incididunt tempor adipiscing"
        share = run_width(Run(first, LARGE)) / run_width(Run(f"{first} {second}", LARGE))
        assert share == 0.35

        # Act
        lines, _ = built(label("Verse 1"), chord_line("G"), lyric(f"{first} {second}"))

        # Assert
        assert lines[2:] == [first, "Ut incididunt tempor adipiscing"]

    def test_a_short_half_just_under_the_least_share(self) -> None:
        """When punctuation leaves under 35% of a line, large_print_copy should cut elsewhere.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Sed adipiscing, sit lorem consectetur tempor"
        share = run_width(Run("Sed adipiscing,", LARGE)) / run_width(Run(words, LARGE))
        assert 0.34 < share < 0.35

        # Act
        lines, _ = built(label("Verse 1"), lyric(words))

        # Assert
        assert lines[1:] == ["Sed adipiscing, sit lorem", "Consectetur tempor"]

    def test_a_line_in_the_last_point_of_the_column_is_cut(self) -> None:
        """When a line leaves less than 1 pt of the column free, large_print_copy should cut it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Magna elit adipiscing aliqua adipiscing amet"
        free = PACKET_LARGE_PRINT.column_width - run_width(Run(words, LARGE))
        assert 0 < free < 1_000

        # Act
        lines, _ = built(label("Verse 1"), lyric(words))

        # Assert
        assert lines[1:] == ["Magna elit adipiscing", "Aliqua adipiscing amet"]

    def test_a_chord_one_space_past_the_words_stays_above(self) -> None:
        """When a chord is exactly one space past the words, large_print_copy should keep it there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Ipsum do ut ad"
        before = "Am" + " " * 19
        place = round(run_width(Run(before, BODY, bold=True)) * LARGE / BODY)
        assert place == run_width(Run(f"{words} ", LARGE))
        under = "G#m7 | F#m7 | C#m7 | B | E"

        # Act
        lines, _ = built(label("Verse 1"), chord_line(f"{before}C  {under}"), lyric(words))

        # Assert
        assert [line.split() for line in lines[1:3]] == [["Am", "C"], words.split()]
        assert lines[3:] == [under]

    def test_a_chord_two_spaces_past_the_words_moves_under(self) -> None:
        """When a chord is two spaces past the words, large_print_copy should move it under them.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Ipsum do ut ad"
        before = "Am" + " " * 20
        place = round(run_width(Run(before, BODY, bold=True)) * LARGE / BODY)
        assert place == run_width(Run(f"{words}  ", LARGE))
        under = "C  G#m7 | F#m7 | C#m7 | B | E | A | D"

        # Act
        lines, _ = built(label("Verse 1"), chord_line(f"{before}{under}"), lyric(words))

        # Assert
        assert lines[1:] == ["Am", words, under]

    @pytest.mark.parametrize(
        ("spaces", "is_after"),
        [(42, False), (43, True)],
        ids=["just before the cut", "just after the cut"],
    )
    def test_a_chord_exactly_at_the_same_place_limit(
        self, spaces: int, is_after: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a chord is just near enough to a cut, large_print_copy should start a half with it.

        It goes over the second half once, and does not move with the wider capital.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = f"{FIRST} tempor incididunt ut labore"
        place = round(run_width(Run("G" + " " * spaces, BODY, bold=True)) * LARGE / BODY)
        after_cut = place - run_width(Run(f"{FIRST} ", LARGE))
        assert after_cut != 0
        assert (after_cut > 0) == is_after
        set_limit(monkeypatch, "_SAME_PLACE", abs(after_cut))
        packet = file_of(song(label("Verse 1"), chord_line("G" + " " * spaces + "C"), lyric(words)))

        # Act
        lines = large_print_copy(packet, Layout()).document.paragraphs[0].lines[5:9]

        # Assert
        second = "Tempor incididunt ut labore"
        assert [text_of(line).strip() for line in lines] == ["G", FIRST, "C", second]
        assert abs(dict(chord_starts(lines[2]))["C"] - max(0, after_cut)) <= ALLOWANCE

    @pytest.mark.parametrize(
        ("spaces", "is_near"),
        [(41, True), (42, False)],
        ids=["1.5 pt before the cut", "2.4 pt after the cut"],
    )
    def test_only_a_chord_within_2_pt_of_a_cut_belongs_to_it(
        self, spaces: int, is_near: bool
    ) -> None:
        """When a chord is within 2 pt of a cut, large_print_copy should start a half with it.

        A chord farther past the cut stays over its own letter, which the wider capital moves.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        first, second = "Elit dolor eiusmod sit dolor,", "tempor labore ipsum adipiscing"
        place = round(run_width(Run("G" + " " * spaces, BODY, bold=True)) * LARGE / BODY)
        after_cut = place - run_width(Run(f"{first} ", LARGE))
        assert 1_000 < abs(after_cut) < 3_000
        assert (abs(after_cut) <= 2_000) == is_near
        grown = run_width(Run("T", LARGE)) - run_width(Run("t", LARGE))
        chord = chord_line("G" + " " * spaces + "C")
        packet = file_of(song(label("Verse 1"), chord, lyric(f"{first} {second}")))

        # Act
        lines = large_print_copy(packet, Layout()).document.paragraphs[0].lines[5:9]

        # Assert
        capital = "Tempor labore ipsum adipiscing"
        assert [text_of(line).strip() for line in lines] == ["G", first, "C", capital]
        expected = 0 if is_near else after_cut + grown
        assert abs(dict(chord_starts(lines[2]))["C"] - expected) <= ALLOWANCE

    # ---------- where a cut may go, and what a cut keeps ----------

    def test_an_indented_word_that_fits_alone_is_not_cut_off(self) -> None:
        """When only an indent makes one word too wide, large_print_copy should not cut there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "     " + "Lorem" * 6 + "dolo"

        # Act
        lines, notes = built(label("Verse 1"), chord_line("G"), lyric(words))

        # Assert
        assert lines == ["Verse 1", "G", words]
        assert len(notes) == 1 and notes[0].endswith("is wider than the column and is not cut")

    def test_a_cut_after_a_first_word_of_one_letter(self) -> None:
        """When a line fits only if cut after its first letter, large_print_copy should cut there.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        word = "Lorem" * 6 + "dolo"

        # Act
        lines, _ = built(label("Verse 1"), chord_line("G"), lyric(f"O {word}"))

        # Assert
        assert lines == ["Verse 1", "G", "O", word]

    def test_a_capital_in_the_run_after_a_quotation_mark(self) -> None:
        """When a quotation mark has a run of its own, large_print_copy should keep the capital.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = Line(
            (Run(f"{FIRST} \u201c", BODY), Run("consectetur adipiscing elit", BODY, italic=True)),
            BODY,
        )

        # Act
        lines, _ = built(label("Verse 1"), words)

        # Assert
        assert lines[1:] == [FIRST, "\u201cConsectetur adipiscing elit"]

    def test_words_under_chords_with_no_label_before_them(self) -> None:
        """When a paragraph starts with chords, large_print_copy should cut its wide lines too.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        lines = (chord_line("G"), lyric("Lorem"), lyric(WIDE))

        # Act
        result = large_print_copy(file_of(Paragraph(lines)), Layout())

        # Assert
        assert texts(result.document) == ["G", "Lorem", FIRST, SECOND]

    # ---------- the format of what is laid out anew ----------

    def test_chord_lines_end_in_a_bold_break(self) -> None:
        """When chord lines are laid out anew, large_print_copy should keep their breaks bold.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric("Lorem"), chord_line("C | D"))

        # Act
        lines = large_print_copy(file_of(song(*body)), Layout()).document.paragraphs[0].lines

        # Assert
        assert [(text_of(line), line.break_bold) for line in lines[5:8]] == [
            ("G", True),
            ("Lorem", False),
            ("C | D", True),
        ]

    def test_a_fine_space_is_bold(self) -> None:
        """When a fine space lands a chord, large_print_copy should set it bold as the chords are.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet"
        body = (label("Verse 1"), chords(words, {22: "C"}), lyric(words))

        # Act
        runs = large_print_copy(file_of(song(*body)), Layout()).document.paragraphs[0].lines[5].runs

        # Assert
        assert any(run.size != LARGE for run in runs)
        assert all(run.bold for run in runs)

    def test_a_joined_repeat_cue_keeps_its_format(self) -> None:
        """When a repeat cue joins its chords, large_print_copy should format it as any cue.

        Its ordinal ending is superscript, and the gap after it is part of the cue.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        cue = Line((Run("repeat to 2nd Lorem", 11, bold=True, italic=True),), BODY)
        size = PACKET_LARGE_PRINT.cue_pt or LARGE

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), cue, chord_line("C"))), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[5].runs == (
            Run("repeat to 2", size, bold=True, italic=True),
            Run("nd", size, bold=True, italic=True, superscript=True),
            Run(" Lorem  ", size, bold=True, italic=True),
            Run("C", LARGE, bold=True),
        )

    def test_a_flat_before_a_word_is_set_apart(self) -> None:
        """When a chord is Abmaj7, large_print_copy should style it as one chord.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = regular_chords("Abmaj7")

        # Act
        line = chord_line_of(chord, lyric("Lorem"))

        # Assert
        assert chord_parts(line) == [
            ("A", 14, False, ARIAL),
            ("b", 16, True, ARIAL),
            ("maj7", 15, True, ARIAL),
        ]

    def test_chords_keep_their_parts(self) -> None:
        """When a line holds slash, minor and sharp chords, large_print_copy should style each.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        regular = regular_chords("G/B", "D/F#", "Am7", "F#9")

        # Act
        whole = chord_line_of(regular, lyric("Lorem ipsum dolor sit amet"))

        # Assert
        assert chord_parts(whole) == [
            ("G/", 14, False, ARIAL),
            ("B", 13, False, ARIAL),
            ("D/", 14, False, ARIAL),
            ("F", 13, False, ARIAL),
            ("#", 14, True, ARIAL),
            ("A", 14, False, ARIAL),
            ("m", 13, False, ARIAL),
            ("7", 15, True, ARIAL),
            ("F", 14, False, ARIAL),
            ("#", 16, True, ARIAL),
            ("9", 15, True, ARIAL),
        ]

    def test_chords_keep_their_places_over_their_syllables(self) -> None:
        """When a line holds slash, minor and sharp chords, large_print_copy should place each.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        words = "Lorem ipsum dolor sit amet"
        marks = {0: "G/B", 12: "D/F#", 22: "Am7"}
        chord = chords(words, marks)

        # Act
        line = chord_line_of(chord, lyric(words))

        # Assert
        starts = dict(chord_starts(line))
        for index, name in marks.items():
            wanted = run_width(Run(words[:index], LARGE))
            assert abs(starts[name] - wanted) <= 2 * ALLOWANCE

    def test_numbers_chords_keep_the_flat_in_the_symbol_font(self) -> None:
        """When a numbers chord line holds 6m7 and 5/flat 7, large_print_copy should style each.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = regular_chords("Am7", "G/Bb", spelling=NUMBERS)

        # Act
        line = chord_line_of(chord, lyric("Lorem"))

        # Assert
        assert chord_parts(line) == [
            ("6", 14, False, ARIAL),
            ("m", 13, False, ARIAL),
            ("7", 15, True, ARIAL),
            ("5/", 14, False, ARIAL),
            ("\u266d", 13, False, SYMBOL_FONT),
            ("7", 13, False, ARIAL),
        ]

    def test_a_bar_and_a_repeat_count_are_bold_14_with_no_note(self) -> None:
        """When a chord line holds a bar and x2, large_print_copy should make them bold 14.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = chord_line("G | D x2")

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[5]
        assert {(run.size, run.bold, run.superscript) for run in line.runs} == {(14, True, False)}
        assert "|" in text_of(line)
        assert "x2" in text_of(line)
        assert result.notes == ()

    def test_a_repeat_cue_that_does_not_join_names_an_unreadable_chord_once(self) -> None:
        """When a repeat cue cannot join a chord line, large_print_copy should note it once.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = chord_line(f"G{NBSP}D" + "  Am7" * 9)

        # Act
        lines, notes = built(label("Verse 1"), REPEAT_CUE, chord)

        # Assert
        assert lines[1] == "repeat to Lorem"
        assert [note for note in notes if UNREADABLE in note] == [f"G D ...: a chord {UNREADABLE}"]

    def test_an_unreadable_mark_keeps_its_old_sizes_and_is_named(self) -> None:
        """When a mark does not read as a chord, large_print_copy should map it run by run.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = chord_line(f"G{NBSP}D")

        # Act
        result = large_print_copy(file_of(song(label("Verse 1"), chord, lyric("Lorem"))), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[5]
        assert chord_parts(line) == [(f"G{NBSP}D", 14, False, ARIAL)]
        assert result.notes == (f"G D: a chord {UNREADABLE}",)

    def test_chords_of_a_passage_note_are_styled_whole(self) -> None:
        """When a passage note fits at 14 pt, large_print_copy should style each of its chords.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = regular_note("Interlude: [G] | [Dsus4] lorem [Am7]")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size, r.bold, r.italic, r.superscript) for r in line.runs] == [
            ("Interlude:", 14, True, True, False),
            (" ", 14, False, True, False),
            ("G", 14, True, False, False),
            (" | ", 14, False, True, False),
            ("D", 14, True, False, False),
            ("sus4", 15, True, False, True),
            (" lorem ", 14, False, True, False),
            ("A", 14, True, False, False),
            ("m", 13, True, False, False),
            ("7", 15, True, False, True),
        ]
        assert result.notes == ()

    def test_a_6_sharp_4_chord_of_a_chord_line_is_restyled_whole(self) -> None:
        """When a chord line holds F6#4, large_print_copy should set it as F and a 15 pt 6#4.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chords = regular_chords("F6#4", "D6#4")

        # Act
        line = chord_line_of(chords, lyric("Lorem ipsum"))

        # Assert
        assert [(text, size, raised) for text, size, raised, _ in chord_parts(line)] == [
            ("F", 14, False),
            ("6#4", 15, True),
            ("D", 14, False),
            ("6#4", 15, True),
        ]

    def test_a_6_sharp_4_chord_of_a_passage_note_is_read_whole(self) -> None:
        """When a note holds [F6#4], large_print_copy should style it as one chord, with no note.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = regular_note("Interlude: [F6#4] | [G]")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size, r.superscript) for r in line.runs[2:4]] == [
            ("F", 14, False),
            ("6#4", 15, True),
        ]
        assert result.notes == ()

    def test_two_chords_that_touch_are_styled_each_as_its_own(self) -> None:
        """When a note holds [G][D/F#], large_print_copy should style G and D/F# separately.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = regular_note("Interlude: [G][D/F#]")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        # The run GD/ is two chords styled on their own, G and the D/ of D/F#, joined because
        # they have one look.
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size, r.superscript) for r in line.runs[2:]] == [
            ("GD/", 14, False),
            ("F", 13, False),
            ("#", 14, True),
        ]
        assert result.notes == ()

    def test_a_note_too_wide_for_14_pt_keeps_the_regular_chords(self) -> None:
        """When a note is too wide at 14 pt, large_print_copy should keep every run as it was.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = regular_note("Interlude: " + "[G][D/F#] | [Dsus4] " * 2 + "lorem [Am7]")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[4].runs == packet_note.runs
        assert result.notes == ("note set at 12 pt: Interlude: GD/F# ...",)

    def test_a_cue_on_a_chord_line_is_unchanged(self) -> None:
        """(guard) When a cue follows a chord, large_print_copy should set it as before.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = cued_chords("G", "1st time only")

        # Act
        line = chord_line_of(chord, lyric("Lorem"))

        # Assert
        cue = cue_runs(
            "1st time only", PACKET_LARGE_PRINT.cue_pt or LARGE, superscript_ordinals=True
        )
        assert line.runs[-len(cue) :] == tuple(cue)

    def test_a_bold_10_pt_run_off_a_chord_line_keeps_its_size(self) -> None:
        """When a bold 10 pt run is on a line that is no chord line, large_print_copy keeps 10 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        other = Line((Run("Lorem", 10, bold=True),), BODY, break_bold=True)

        # Act
        line = chord_line_of(other)

        # Assert
        assert [(r.text, r.size, r.superscript) for r in line.runs] == [("Lorem", 10, False)]

    def test_an_unreadable_mark_maps_its_small_words_and_raised_numbers(self) -> None:
        """When a mark reads as no chord, large_print_copy should set its small words at 15 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        mark = Line(
            (
                Run("G", BODY, bold=True),
                Run("sus", 10, bold=True),
                Run("2", BODY, bold=True, superscript=True),
                Run(f"{NBSP}D", BODY, bold=True),
            ),
            BODY,
            break_bold=True,
        )

        # Act
        line = chord_line_of(mark, lyric("Lorem"))

        # Assert
        assert [(r.text, r.size, r.superscript) for r in line.runs] == [
            ("G", 14, False),
            ("sus2", 15, True),
            (f"{NBSP}D", 14, False),
        ]

    def test_a_date_alone_is_the_date_lines_own(self) -> None:
        """When the first line is a date, large_print_copy should give date_line's line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run("January 10, 2027", 12)))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert result.document.paragraphs[0].lines[0] == date_line(DAY, None, PACKET_LARGE_PRINT)[0]
        assert result.notes == ()

    def test_a_church_name_is_set_at_12_pt_after_the_date_at_14(self) -> None:
        """When the date is followed by a name, large_print_copy should set 14 pt then 12 pt.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run("January 10, 2027  Lorem Ipsum Church", 12)))

        # Act
        line = large_print_copy(packet, Layout()).document.paragraphs[0].lines[0]

        # Assert
        assert [(run.text, run.size) for run in line.runs] == [
            ("January 10, 2027", 14),
            ("  Lorem Ipsum Church", 12),
        ]

    def test_one_space_before_the_name_is_written_as_two(self) -> None:
        """When one space separates the date and the name, large_print_copy should write two.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run("January 10, 2027 Lorem Ipsum Church", 12)))

        # Act
        line = large_print_copy(packet, Layout()).document.paragraphs[0].lines[0]

        # Assert
        assert line == date_line(DAY, "Lorem Ipsum Church", PACKET_LARGE_PRINT)[0]
        assert line.runs[-1].text == "  Lorem Ipsum Church"

    def test_a_long_name_is_built_from_14_and_12_and_set_smaller(self) -> None:
        """When the name is long, large_print_copy should step the sizes down and note it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run(f"January 10, 2027  {LONG_CHURCH}", 11)))
        expected, expected_notes = date_line(DAY, LONG_CHURCH, PACKET_LARGE_PRINT)

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert expected_notes
        assert result.document.paragraphs[0].lines[0] == expected
        assert result.document.paragraphs[0].lines[0].runs[0].size < 14
        assert result.notes == expected_notes

    @pytest.mark.parametrize("first", ["Lorem ipsum dolor", "February 30, 2027  Lorem"])
    def test_a_first_line_that_is_no_date_is_enlarged_run_by_run(self, first: str) -> None:
        """When the first line is no date, large_print_copy should enlarge its runs as before.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run(first, 12)))

        # Act
        line = large_print_copy(packet, Layout()).document.paragraphs[0].lines[0]

        # Assert
        assert line == Line((Run(first, 14),), 14)

    def test_the_other_lines_of_the_paragraph_are_as_before(self) -> None:
        """When the date line is built again, large_print_copy should leave the next lines alone.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = file_of(date_paragraph(Run("January 10, 2027  Lorem Ipsum Church", 12)))

        # Act
        lines = large_print_copy(packet, Layout()).document.paragraphs[0].lines

        # Assert
        assert lines[1:] == (
            Line((), PACKET_LARGE_PRINT.spacer_pt),
            Line((Run("Lorem", LARGE),), LARGE),
        )

    def test_a_date_shaped_line_of_a_later_paragraph_is_enlarged_run_by_run(self) -> None:
        """When only the second paragraph opens with a date, large_print_copy should not rebuild it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        text = "January 10, 2027  Lorem Ipsum Church"
        packet = file_of(
            date_paragraph(Run("Lorem ipsum dolor", 12)),
            Paragraph((Line((Run(text, 12),), 12),), spacing_after=160),
        )

        # Act
        line = large_print_copy(packet, Layout()).document.paragraphs[1].lines[0]

        # Assert
        assert line == Line((Run(text, 14),), 14)

    def test_a_blank_line_above_the_date_is_padding_and_the_date_is_found(self) -> None:
        """When a blank line comes first, large_print_copy should drop it and rebuild the date.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        date = Line((Run("January 10, 2027  Lorem Ipsum Church", 12),), 12)
        paragraph = Paragraph((Line((), 7), date, Line((Run("Lorem", BODY),), BODY)))

        # Act
        lines = large_print_copy(file_of(paragraph), Layout()).document.paragraphs[0].lines

        # Assert
        assert lines[0] == date_line(DAY, "Lorem Ipsum Church", PACKET_LARGE_PRINT)[0]
        assert len(lines) == 2

    def test_an_unreadable_chord_in_a_passage_note_is_named_once_by_the_note(self) -> None:
        """When a note that fits at 14 pt holds two unreadable marks, large_print_copy notes once.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = unreadable_in(regular_note("Interlude: [G] | [D] lorem"), "G", "D")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[4].runs[2].size == 14
        assert result.notes == (f"Interlude: G? ...: a chord {UNREADABLE}",)

    def test_an_unreadable_chord_in_a_note_set_at_12_pt_is_not_named(self) -> None:
        """When a note with an unreadable mark falls back to 12 pt, only that is noted.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        text = "Interlude: [G] [D/F#] | [Dsus4] [D/F#] | [Dsus4] lorem [Am7]"
        packet_note = unreadable_in(regular_note(text), "G")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        assert result.document.paragraphs[0].lines[4].runs == packet_note.runs
        assert result.notes == ("note set at 12 pt: Interlude: G? ...",)

    def test_a_repeat_cue_that_joins_a_chord_line_names_an_unreadable_chord_once(self) -> None:
        """When a repeat cue joins a line with an unreadable chord, large_print_copy notes it once.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        chord = chord_line(f"G{NBSP}D")

        # Act
        lines, notes = built(label("Verse 1"), REPEAT_CUE, chord)

        # Assert
        assert lines[1].startswith("repeat to Lorem") and "D" in lines[1]
        assert notes == (f"G D: a chord {UNREADABLE}",)

    def test_touching_chords_where_one_does_not_read_are_divided_at_the_second(self) -> None:
        """When a note holds a chord touching an unreadable mark, large_print_copy styles the chord.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = unreadable_in(regular_note("Interlude: [Am7][G]"), "G")

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size, r.superscript) for r in line.runs[2:]] == [
            ("A", 14, False),
            ("m", 13, False),
            ("7", 15, True),
            ("G?", 14, False),
        ]
        assert result.notes == (f"Interlude: Am7G?: a chord {UNREADABLE}",)

    @pytest.mark.parametrize(
        ("after", "text", "sizes"),
        [
            pytest.param(Run("7", BODY, bold=True, superscript=True), "7", 15, id="superscript"),
            pytest.param(Run("D", BODY - 3, bold=True), "D", 10.5, id="smaller-run"),
        ],
    )
    def test_a_capital_or_digit_in_a_raised_or_smaller_run_starts_no_chord(
        self, after: Run, text: str, sizes: float
    ) -> None:
        """When a mark that is no chord follows a chord in such a run, the whole stretch is one.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = Line(
            (
                Run("Interlude: ", BODY, bold=True, italic=True),
                Run("Am", BODY, bold=True),
                after,
                Run("?", BODY, bold=True),
            ),
            BODY,
        )

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        # No chord starts at the raised 7 or the small D, so Am is not cut off and restyled.
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size) for r in line.runs[1:]] == [("Am", 14), (text, sizes), ("?", 14)]
        assert result.notes == (f"Interlude: Am{text}?: a chord {UNREADABLE}",)

    def test_a_lowercase_letter_in_a_chord_stretch_starts_no_chord(self) -> None:
        """When a stretch holds a lowercase word and a mark, it is no chord and is not cut.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = Line(
            (
                Run("Interlude: ", BODY, bold=True, italic=True),
                Run("Amd", BODY, bold=True),
                Run("?", BODY, bold=True),
            ),
            BODY,
        )

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size) for r in line.runs[1:]] == [("Amd?", 14)]
        assert result.notes == (f"Interlude: Amd?: a chord {UNREADABLE}",)

    def test_a_repeat_count_in_a_passage_note_is_kept_whole(self) -> None:
        """When a note holds a repeat count such as x2, large_print_copy should style it as one.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet_note = Line(
            (Run("Interlude: ", BODY, bold=True, italic=True), Run("x2", BODY, bold=True)), BODY
        )

        # Act
        result = large_print_copy(file_of(song(packet_note)), Layout())

        # Assert
        line = result.document.paragraphs[0].lines[4]
        assert [(r.text, r.size) for r in line.runs[1:]] == [("x2", 14)]
        assert result.notes == ()


def reading_file(reference: str, translation: str, heading: str) -> Document:
    """Return a regular file that holds one reading's heading and its text."""
    section = ServiceSection(
        line=1, heading=heading, reading=Reading(reference, translation, text="x")
    )
    lines = section_lines(section, ("Lorem ipsum.",), PACKET)
    return file_of(Paragraph(tuple(lines), spacing_after=160))


class TestReadingHeading:
    """large_print_copy: a reading heading wider than its column at the larger size."""

    def test_a_wide_heading_is_abbreviated_at_the_larger_size_with_a_note(self) -> None:
        """When a reading heading is too wide at large print, large_print_copy should abbreviate it.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = reading_file("2 Corinthians 13:11-14", "LSB", "Responsive Reading")

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        heading = result.document.paragraphs[0].lines[0]
        assert text_of(heading) == "Responsive Reading: 2 Cor. 13:11-14 LSB"
        assert [run.size for run in heading.runs] == [14, 14, 10]
        assert result.notes == ("reading heading abbreviated to fit its column: 2 Cor. 13:11-14",)

    def test_a_heading_that_fits_stays_whole(self) -> None:
        """When a reading heading fits at large print, large_print_copy should leave it whole.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        packet = reading_file("Psalm 1:1-2", "ESV", "Reading")

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        assert text_of(result.document.paragraphs[0].lines[0]) == "Reading: Psalm 1:1-2 ESV"
        assert result.notes == ()


class TestDateLineAndAcronymTogether:
    """large_print_copy: a file with a church name on its date line and a hymnal acronym."""

    def test_the_date_line_is_rebuilt_and_the_title_keeps_its_acronym(self) -> None:
        """When both features are in one file, large_print_copy should carry both over.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        first = date_paragraph(Run("January 10, 2027  Lorem Ipsum Church", 12))
        packet = file_of(first, song(heading=numbered_title("Lorem Ipsum", "GS 311")))

        # Act
        result = large_print_copy(packet, Layout())

        # Assert
        document = result.document
        assert (
            document.paragraphs[0].lines[0]
            == date_line(DAY, "Lorem Ipsum Church", PACKET_LARGE_PRINT)[0]
        )
        assert text_of(document.paragraphs[1].lines[0]) == "Lorem Ipsum  (GS 311)"
        assert result.notes == ()


class TestParityWithTheSourcePath:
    """Tests that the converter and the source path print a line's chords the same way."""

    @pytest.mark.parametrize(
        "text",
        [
            "[G]Lorem ipsum [D]dolor sit amet, [Bm]consectet     [A]     | [A]",
            "[G]Lorem ipsum dolor [D]sit amet, sed elit [A]dolore     |  [A]",
            "[G]Lorem ipsum [D]dolor sit amet, [Bm]consectet | | [A] | [E] | [G6] | [A] | [D]",
            "[G]Lorem ipsum [D]dolor sit amet, [Bm]consectet     [A]      [E]",
        ],
    )
    def test_the_same_line_prints_the_same_chord_lines(
        self, monkeypatch: pytest.MonkeyPatch, text: str
    ) -> None:
        """When both paths get one line, they should print the same text on every line.

        Function under test: :func:`songsheets.compose.large_print.large_print_copy`
        """
        # Arrange
        source = sections(song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}"))[0].lines[0]
        regular = lyric_lines(source, Spelling("G", "G"), CHART, "Verse 1, line 1", [])
        column = PACKET_LARGE_PRINT.column_width - DRAWN_MARGIN
        monkeypatch.setattr(SheetProfile, "column_width", property(lambda _: column))

        # Act
        from_source = lyric_lines(
            source, Spelling("G", "G"), CHART_LARGE_PRINT, "Verse 1, line 1", []
        )
        from_converter, _ = built(label("Verse 1"), *regular)

        # Assert
        assert [text_of(line) for line in from_source] == from_converter[1:]


class TestSplitTail:
    """Tests of the division of a chord line into the marks over the words and its tail."""

    LAST_START = run_width(Run("Lorem ipsum dolor sit amet ", LARGE))
    RUNS = (Run(TAIL_WORDS, LARGE),)
    EDGE = 240_000

    @staticmethod
    def mark(name: str, at: int) -> large._Mark:
        """Return a chord named ``name`` starting ``at`` millipoints in."""
        return large._Mark((Run(name, LARGE, bold=True),), at, False, 1)

    @staticmethod
    def bar(at: int) -> large._Mark:
        """Return a bar starting ``at`` millipoints in."""
        return large._Mark((Run("|", LARGE, bold=True),), at, False, 1)

    def split(self, marks: list[large._Mark]) -> tuple[list[str], list[str]]:
        """Return the names on each side of the split, at the edge ``EDGE``."""
        over, tail = large._split_tail(marks, self.RUNS, self.EDGE)
        return [m.runs[0].text for m in over], [m.runs[0].text for m in tail]

    def test_the_chord_at_the_last_word_ends_the_marks_over_the_words(self) -> None:
        """When a bar follows the chord at the last word, _split_tail should start the tail there.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        bar = large._Mark((Run("|", LARGE, bold=True),), 200_000, False, 1)
        marks = [self.mark("G", 0), self.mark("Bm", self.LAST_START), bar]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["G", "Bm"], ["|"])

    def test_a_chord_just_within_the_same_place_belongs_to_the_last_word(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a chord is exactly the same-place distance before the word, it is its chord.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        set_limit(monkeypatch, "_SAME_PLACE", 3_000)
        near = self.mark("Bm", self.LAST_START - 3_000)
        far = self.mark("C", self.LAST_START - 3_001)
        rest = large._Mark((Run("|", LARGE, bold=True),), 200_000, False, 1)

        # Act
        with_near = self.split([near, rest])
        with_far = self.split([far, rest])

        # Assert
        assert with_near == (["Bm"], ["|"])
        assert with_far == (["C", "|"], [])

    def test_a_chord_exactly_at_the_edge_is_still_the_last_words_chord(self) -> None:
        """When a chord starts at the edge, _split_tail should count it, and not one past it.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        at_edge = [self.mark("A", self.EDGE), self.bar(self.EDGE)]
        past_edge = [self.mark("A", self.EDGE + 1), self.bar(self.EDGE + 1)]

        # Act
        first = self.split(at_edge)
        second = self.split(past_edge)

        # Assert
        assert first == (["A"], ["|"])
        assert second == ([], ["A", "|"])

    def test_a_bar_at_the_edge_is_kept_with_the_marks_over_the_words(self) -> None:
        """When no chord is at the last word, _split_tail should keep a bar at the edge above.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        bar = large._Mark((Run("|", LARGE, bold=True),), self.EDGE, False, 1)
        marks = [self.mark("G", 0), bar, self.mark("A", self.EDGE + 1)]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["G", "|"], ["A"])

    def test_a_mark_at_the_same_place_as_the_chord_of_the_last_word_is_in_its_tail(self) -> None:
        """When a bar starts where that chord does, _split_tail should put it in the tail.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        bar = large._Mark((Run("|", LARGE, bold=True),), self.EDGE, False, 1)
        marks = [self.mark("A", self.EDGE), bar, self.mark("E", self.EDGE + 5)]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["A"], ["|", "E"])

    def test_with_no_chord_at_the_last_word_the_marks_past_the_edge_are_the_tail(self) -> None:
        """When no chord belongs to the last word, _split_tail should split at the edge.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        marks = [self.mark("G", 0), self.mark("D", 50_000), self.mark("A", self.EDGE + 1)]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["G", "D"], ["A"])

    def test_a_bar_is_never_the_chord_of_the_last_word(self) -> None:
        """When the only mark at the last word is a bar, _split_tail should not anchor on it.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        bar = large._Mark((Run("|", LARGE, bold=True),), self.LAST_START, False, 1)
        marks = [self.mark("G", 0), bar, self.mark("E", 200_000)]

        # Act
        over, tail = large._split_tail(marks, self.RUNS, self.EDGE)

        # Assert
        assert (len(over), len(tail)) == (3, 0)

    def test_a_chord_after_the_chord_of_the_last_word_stays_over_the_word(self) -> None:
        """When a second chord follows the last word's chord, _split_tail should split at the edge.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        marks = [
            self.mark("Bm", self.LAST_START),
            self.mark("E", self.LAST_START + 10_000),
            self.mark("A", self.EDGE + 1),
        ]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["Bm", "E"], ["A"])

    def test_a_cue_after_the_chord_of_the_last_word_is_not_a_bar(self) -> None:
        """When a cue follows the last word's chord, _split_tail should split at the edge.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        cue = large._Mark((Run("repeat", LARGE, bold=True, italic=True),), 200_000, True, 2)
        marks = [self.mark("Bm", self.LAST_START), cue]

        # Act
        over, tail = large._split_tail(marks, self.RUNS, self.EDGE)

        # Assert
        assert (len(over), len(tail)) == (2, 0)

    def test_a_bar_before_the_end_of_the_words_after_that_chord_starts_the_tail(self) -> None:
        """When a bar follows the last word's chord inside the words, _split_tail starts the tail.

        Function under test: :func:`songsheets.compose.large_print._split_tail`
        """
        # Arrange
        marks = [
            self.mark("Bm", self.LAST_START),
            self.bar(self.LAST_START + 1),
            self.mark("E", 220_000),
        ]

        # Act
        result = self.split(marks)

        # Assert
        assert result == (["Bm"], ["|", "E"])

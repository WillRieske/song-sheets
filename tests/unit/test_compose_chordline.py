"""Unit tests for :mod:`songsheets.compose.chordline` (spec section 5, rows of 12.2)."""

import dataclasses

import pytest

from songsheets.chordpro import Line as SourceLine
from songsheets.chordpro import LineKind
from songsheets.compose.chordline import (
    Spelling,
    chord_runs,
    chords_only_line,
    cue_line,
    holds_brackets,
    lyric_lines,
    note_line,
    sheet_widths,
    styled_runs,
)
from songsheets.compose.model import TOO_WIDE, ComposeError, is_layout_note
from songsheets.compose.sections import sections
from songsheets.compose.text import SYMBOL_FONT, run_width
from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.placement import Widths
from songsheets.profile import ALLOWANCE, CHART, CHART_LARGE_PRINT, LARGE_PRINT_CHORDS
from tests.compose_helpers import chord_starts, sheet_with_column_width, song_of, text_of

FLAT_SIGN = chr(0x266D)
IN_G = Spelling("G", "G")
NUMBERS_IN_G = Spelling("G", None)
SPACE = 3336


def source_line(text: str) -> SourceLine:
    """Return the one line of a Lorem section holding ``text``."""
    song = song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}")
    return sections(song)[0].lines[0]


def lyric_lines_in_g(line: SourceLine) -> tuple[Line, ...]:
    """Return ``lyric_lines`` of ``line`` in G on the chart sheet, at ``Verse 1, line 1``.

    The notes it would collect are dropped; tests that look at notes call ``lyric_lines``.
    """
    return lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])


def syllable_x(lyric: str, index: int) -> int:
    """Return where character ``index`` of a printed regular 12 pt lyric starts."""
    return run_width(Run(lyric[:index], 12)) if index else 0


def words_just_under_the_column() -> str:
    """Return Lorem words, as many as fit in a column at 12 pt, so a cue after them overflows."""
    words = "Lorem"
    while text_width(words + " ipsum", 12) <= CHART.column_width:
        words += " ipsum"
    return words


def chord_line_one_cue_space_short() -> tuple[SourceLine, int]:
    """Return a chord-only line that fits the column counting one space before its cue, not two.

    Also returns that width. Chords and bars are added until the line is within one space of the
    column's edge.
    """
    space = text_width(" ", 12, Face.BOLD)
    for chords in range(1, 60):
        for bars in range(0, 12):
            tokens = ["G"] * chords + ["|"] * bars
            widths = [run_width(Run(token, 12, bold=True)) for token in [*tokens, "cresc."]]
            widths[-1] = run_width(Run("cresc.", 11, bold=True, italic=True))
            naive = sum(widths) + space * (len(widths) - 1)
            if naive <= CHART.column_width < naive + space:
                text = " ".join(f"[{token}]" if token != "|" else "|" for token in tokens)
                return source_line(f"{text} [*cresc.]"), naive
    raise AssertionError("no chord line found")


class TestHoldsBrackets:
    """Tests of :func:`songsheets.compose.chordline.holds_brackets`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Lorem [C] ipsum", True, id="a bracket"),
            pytest.param("Lorem ipsum", False, id="no bracket"),
        ],
    )
    def test_a_note_holds_brackets_when_it_has_one(self, text: str, expected: bool) -> None:
        """When a comment has or lacks a square bracket, holds_brackets should say which.

        Function under test: :func:`songsheets.compose.chordline.holds_brackets`
        """
        # Arrange & Act
        found = holds_brackets(text)

        # Assert
        assert found is expected


class TestSpelling:
    """Tests of :meth:`songsheets.compose.chordline.Spelling.pieces`."""

    @pytest.mark.parametrize(
        ("spelling", "name", "expected"),
        [
            pytest.param(IN_G, "D/F#", "D/F#", id="same key keeps spelling"),
            pytest.param(Spelling("G", "A"), "D/F#", "E/G#", id="moved up a step"),
            pytest.param(NUMBERS_IN_G, "D/F#", "5/7", id="numbers"),
            pytest.param(Spelling("C", None), "Bb", FLAT_SIGN + "7", id="numbers flat sign"),
        ],
    )
    def test_spelled_for_the_sheet(self, spelling: Spelling, name: str, expected: str) -> None:
        """When a source chord is spelled, pieces should move it or count it from the key.

        Function under test: :meth:`songsheets.compose.chordline.Spelling.pieces`
        """
        # Arrange & Act
        pieces = spelling.pieces(name)

        # Assert
        assert "".join(piece.text for piece in pieces) == expected


def bold(text: str, size: float = 12, *, superscript: bool = False, font: str = "Arial") -> Run:
    """Return a bold run, as a regular chart's chord is made of."""
    return Run(text, size, bold=True, superscript=superscript, font=font)


def flat_sign(size: float = 12, *, superscript: bool = False) -> Run:
    """Return the numbers chart's flat sign: bold, in the symbol font."""
    return bold(FLAT_SIGN, size, superscript=superscript, font=SYMBOL_FONT)


REGULAR_CHORD_RUNS = [
    ("C", (bold("C"),), (bold("1"),)),
    ("Am", (bold("Am"),), (bold("6m"),)),
    ("Am7", (bold("Am"), bold("7", superscript=True)), (bold("6m"), bold("7", superscript=True))),
    ("Bb", (bold("B"), bold("b", superscript=True)), (flat_sign(), bold("7"))),
    (
        "Bbmaj7",
        (bold("B"), bold("b", superscript=True), bold("maj", 10), bold("7", superscript=True)),
        (flat_sign(), bold("7"), bold("maj", 10), bold("7", superscript=True)),
    ),
    (
        "F#m7",
        (bold("F"), bold("#", superscript=True), bold("m"), bold("7", superscript=True)),
        (bold("#", superscript=True), bold("4m"), bold("7", superscript=True)),
    ),
    (
        "Dsus4",
        (bold("D"), bold("sus", 10), bold("4", superscript=True)),
        (bold("2"), bold("sus", 10), bold("4", superscript=True)),
    ),
    ("Gsus", (bold("G"), bold("sus", 10)), (bold("5"), bold("sus", 10))),
    (
        "Cadd9",
        (bold("C"), bold("add", 10), bold("9", superscript=True)),
        (bold("1"), bold("add", 10), bold("9", superscript=True)),
    ),
    ("Bdim", (bold("B"), bold("dim", 10)), (bold("7"), bold("dim", 10))),
    ("Caug", (bold("C"), bold("aug", 10)), (bold("1"), bold("aug", 10))),
    (
        "Cm7b5",
        (bold("Cm"), bold("7b5", superscript=True)),
        (
            bold("1m"),
            bold("7", superscript=True),
            flat_sign(superscript=True),
            bold("5", superscript=True),
        ),
    ),
    (
        "C7b9",
        (bold("C"), bold("7b9", superscript=True)),
        (
            bold("1"),
            bold("7", superscript=True),
            flat_sign(superscript=True),
            bold("9", superscript=True),
        ),
    ),
    ("G/B", (bold("G/B"),), (bold("5/7"),)),
    (
        "D/F#",
        (bold("D/F"), bold("#", superscript=True)),
        (bold("2/"), bold("#", superscript=True), bold("4")),
    ),
    (
        "Eb/Bb",
        (bold("E"), bold("b", superscript=True), bold("/B"), bold("b", superscript=True)),
        (flat_sign(), bold("3/"), flat_sign(), bold("7")),
    ),
    ("C69", (bold("C"), bold("69", superscript=True)), (bold("1"), bold("69", superscript=True))),
    (
        "F6#4",
        (bold("F"), bold("6#4", superscript=True)),
        (bold("4"), bold("6#4", superscript=True)),
    ),
    (
        "D6#4",
        (bold("D"), bold("6#4", superscript=True)),
        (bold("2"), bold("6#4", superscript=True)),
    ),
    ("N.C.", (bold("N.C."),), (bold("N.C."),)),
]
"""Each chord name with the runs a regular chart prints: in C keyed, then in numbers."""


def large(text: str, size: float = 14, *, superscript: bool = False, font: str = "Arial") -> Run:
    """Return a bold run of a large print chord."""
    return bold(text, size, superscript=superscript, font=font)


LARGE_PRINT_ROWS = [
    ("Abmaj7", (large("A"), large("b", 16, superscript=True), large("maj7", 15, superscript=True))),
    ("Ab", (large("A"), large("b", 15, superscript=True))),
    (
        "Abm7",
        (
            large("A"),
            large("b", 15, superscript=True),
            large("m", 13),
            large("7", 15, superscript=True),
        ),
    ),
    ("Am7", (large("A"), large("m", 13), large("7", 15, superscript=True))),
    ("Dsus4", (large("D"), large("sus4", 15, superscript=True))),
    ("G/B", (large("G/"), large("B", 13))),
    ("D/F#", (large("D/"), large("F", 13), large("#", 14, superscript=True))),
    (
        "Eb/Bb",
        (
            large("E"),
            large("b", 15, superscript=True),
            large("/"),
            large("B", 13),
            large("b", 14, superscript=True),
        ),
    ),
    ("F#9", (large("F"), large("#", 16, superscript=True), large("9", 15, superscript=True))),
    ("F#7", (large("F"), large("#7", 15, superscript=True))),
    ("C69", (large("C"), large("69", 15, superscript=True))),
    ("F6#4", (large("F"), large("6#4", 15, superscript=True))),
]
"""Each row of the design's 2.5 for a keyed chart, as runs after joining."""


class TestChordRuns:
    """Tests of :func:`songsheets.compose.chordline.chord_runs`."""

    def test_pieces_become_bold_runs(self) -> None:
        """When Fsus4 is typeset, chord_runs should give bold F, small sus, superscript 4.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange & Act
        runs = chord_runs("Fsus4", IN_G, CHART)

        # Assert
        assert runs == (
            Run("F", 12, bold=True),
            Run("sus", 10, bold=True),
            Run("4", 12, bold=True, superscript=True),
        )

    def test_the_numbers_flat_sign_is_full_size_in_the_symbol_font(self) -> None:
        """When Bb is written in numbers in C, chord_runs should give a full-size flat sign.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange & Act
        runs = chord_runs("Bb", Spelling("C", None), CHART)

        # Assert
        assert runs == (Run(FLAT_SIGN, 12, bold=True, font=SYMBOL_FONT), Run("7", 12, bold=True))

    @pytest.mark.parametrize(("name", "keyed", "numbers"), REGULAR_CHORD_RUNS)
    def test_a_regular_chart_chord_keeps_its_runs(
        self, name: str, keyed: tuple[Run, ...], numbers: tuple[Run, ...]
    ) -> None:
        """When a chord is written on the chart, chord_runs should give the runs of rules 2.4.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange
        in_c = Spelling("C", "C")
        in_numbers = Spelling("C", None)

        # Act
        keyed_runs = chord_runs(name, in_c, CHART)
        number_runs = chord_runs(name, in_numbers, CHART)

        # Assert
        assert (keyed_runs, number_runs) == (keyed, numbers)

    def test_abmaj7_has_its_2_5_row(self) -> None:
        """When Abmaj7 is written on the large print chart, chord_runs should give its 2.5 row.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange
        spelling = Spelling("C", "C")

        # Act
        runs = chord_runs("Abmaj7", spelling, CHART_LARGE_PRINT)

        # Assert
        assert runs == LARGE_PRINT_ROWS[0][1]

    def test_a_sheet_without_a_chord_style_is_refused(self) -> None:
        """When a sheet has no chord style, chord_runs should raise ComposeError naming it.

        Function under test: :func:`songsheets.compose.chordline.chord_runs`
        """
        # Arrange
        sheet = dataclasses.replace(CHART, chord_style=None)

        # Act
        with pytest.raises(ComposeError) as raised:
            chord_runs("C", Spelling("C", "C"), sheet)

        # Assert
        assert sheet.name in str(raised.value)


class TestStyledRuns:
    """Tests of :func:`songsheets.compose.chordline.styled_runs`."""

    @pytest.mark.parametrize(("name", "expected"), LARGE_PRINT_ROWS)
    def test_a_keyed_chord_in_large_print_has_the_runs_of_design_2_5(
        self, name: str, expected: tuple[Run, ...]
    ) -> None:
        """When a keyed chord is styled for large print, styled_runs should give its 2.5 row.

        Function under test: :func:`songsheets.compose.chordline.styled_runs`
        """
        # Arrange
        pieces = Spelling("C", "C").pieces(name)

        # Act
        runs = styled_runs(pieces, LARGE_PRINT_CHORDS)

        # Assert
        assert runs == expected

    def test_a_numbers_minor_seventh_in_large_print(self) -> None:
        """When Am7 is styled in numbers for large print, styled_runs should give 6, m and 7.

        Function under test: :func:`songsheets.compose.chordline.styled_runs`
        """
        # Arrange
        pieces = Spelling("C", None).pieces("Am7")

        # Act
        runs = styled_runs(pieces, LARGE_PRINT_CHORDS)

        # Assert
        assert runs == (large("6"), large("m", 13), large("7", 15, superscript=True))

    def test_a_numbers_bass_flat_in_large_print_is_the_bass_size_in_the_symbol_font(self) -> None:
        """When G/Bb is styled in numbers for large print, styled_runs should give 13 pt flat.

        Function under test: :func:`songsheets.compose.chordline.styled_runs`
        """
        # Arrange
        pieces = Spelling("C", None).pieces("G/Bb")

        # Act
        runs = styled_runs(pieces, LARGE_PRINT_CHORDS)

        # Assert
        assert runs == (large("5/"), large(FLAT_SIGN, 13, font=SYMBOL_FONT), large("7", 13))

    def test_neighbors_of_one_size_and_font_are_joined(self) -> None:
        """When a chord's neighbors come out alike, styled_runs should join them.

        Function under test: :func:`songsheets.compose.chordline.styled_runs`
        """
        # Arrange
        pieces = Spelling("C", "C").pieces("G/B")

        # Act
        runs = styled_runs(pieces, dataclasses.replace(LARGE_PRINT_CHORDS, bass_pt=14))

        # Assert
        assert runs == (large("G/B"),)


class TestSheetWidths:
    """Tests of :func:`songsheets.compose.chordline.sheet_widths`."""

    def test_chart_widths(self) -> None:
        """When a chart's widths are read, sheet_widths should give spec 12.2's numbers.

        Function under test: :func:`songsheets.compose.chordline.sheet_widths`
        """
        # Arrange & Act
        widths = sheet_widths(CHART)

        # Assert
        assert widths == Widths(
            space=3336,
            fine=((2, 556), (4, 1112), (6, 1668), (8, 2224), (10, 2780)),
            hyphen=10668,
        )


class TestLyricLines:
    """Tests of :func:`songsheets.compose.chordline.lyric_lines`."""

    def test_each_chord_sits_over_its_syllable(self) -> None:
        """When a line with chords inside words is built, each chord should be within 0.8 pt.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem ipsum dolor [G/B]sit am[C]et")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed == "Lorem ipsum dolor sit amet"
        wanted = [0, printed.index("sit"), printed.index("et")]
        starts = [x for _, x in chord_starts(chords)]
        assert all(
            abs(x - syllable_x(printed, at)) <= ALLOWANCE
            for x, at in zip(starts, wanted, strict=True)
        )
        assert notes == []
        assert chords.break_bold and chords.break_size == 12
        assert lyric.runs == (Run("Lorem ipsum dolor sit amet", 12),)

    def test_a_line_with_no_chords_has_no_chord_line(self) -> None:
        """When a lyric line has no chord, lyric_lines should give the lyric line alone.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange & Act
        lines = lyric_lines(source_line("Lorem ipsum dolor"), IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert lines == (Line((Run("Lorem ipsum dolor", 12),), 12),)

    def test_a_crowded_pair_on_neighboring_words_spreads_the_lyric(self) -> None:
        """When Fmaj7 is too wide for its word, lyric_lines should spread the words (rule 10).

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[Fmaj7]Lo, [G7]ipsum")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed.startswith("Lo,  ")
        assert printed.endswith(" ipsum") and printed.count("\n") == 0
        second = chord_starts(chords)[1][1]
        assert abs(second - syllable_x(printed, printed.index("ipsum"))) <= ALLOWANCE
        assert notes == []

    def test_crowded_chords_inside_a_word_get_a_spaced_hyphen(self) -> None:
        """When two chords crowd one word on a line with room, a spaced hyphen should split it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[Am7]Lo[Dsus4]rem ipsum")
        notes: list[str] = []

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        printed = text_of(lyric)
        assert printed.startswith("Lo - ")
        second = chord_starts(chords)[1][1]
        assert abs(second - syllable_x(printed, printed.index("rem"))) <= ALLOWANCE
        assert notes == []

    def test_a_lead_in_chord_indents_the_lyric(self) -> None:
        """When a line has a lead-in chord, lyric_lines should start it at the left edge.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[A7/C#] Lorem [D]ipsum")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        printed = text_of(lyric)
        starts = chord_starts(chords)
        assert starts[0] == ("A7/C#", 0)
        assert printed.startswith("  ") and printed.lstrip() == "Lorem ipsum"
        assert syllable_x(printed, printed.index("L")) > 0
        assert abs(starts[1][1] - syllable_x(printed, printed.index("ipsum"))) <= ALLOWANCE

    def test_chords_past_the_words_keep_their_distance_and_runs_one_space(self) -> None:
        """When chords follow the last word, lyric_lines should place them past the words.

        A run typed one space apart stays one space apart, bars included (D28).

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem   [A] [E] | [D]")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "Lorem"
        assert text_of(chords).endswith("A E | D")
        start_of_a = chord_starts(chords)[1][1]
        assert start_of_a >= run_width(Run("Lorem", 12)) + 2 * SPACE - ALLOWANCE

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("[Em]Lorem [Em]do [D]", "6m      6m  5", id="one chord after"),
            pytest.param("[Em]Lorem [Em]do [D] [C]", "6m      6m  5 4", id="a run after"),
            pytest.param("[Em]Lorem [Em]do | [D]", "6m      6m  | 5", id="a bar after"),
        ],
    )
    def test_a_chord_after_a_wide_last_word_chord_is_two_spaces_after_it(
        self, text: str, expected: str
    ) -> None:
        """When the last word's chord runs long, lyric_lines should follow it by two spaces.

        The first chord or bar after the last word goes two spaces after the chord before it
        (rules document 2.3, chord line item 5); a run after it stays one space apart (2.4,
        item 3).

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(text)

        # Act
        chords, lyric = lyric_lines(line, NUMBERS_IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "Lorem do"
        assert text_of(chords) == expected

    def test_a_chord_after_a_lead_in_chord_is_two_spaces_after_it(self) -> None:
        """When a lead-in chord runs past the words, lyric_lines should follow it by two spaces.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[A7/C#] Lo [D]")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "  Lo"
        assert text_of(chords) == "A7/C#  D"

    def test_a_cue_after_the_words_is_on_the_lyric_line(self) -> None:
        """When an annotation follows the words, lyric_lines should print it after the lyric.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[C]Dolor sit amet lorem    [*cresc.]")

        # Act
        _, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert lyric.runs == (
            Run("Dolor sit amet lorem    ", 12),
            Run("cresc.", 11, bold=True, italic=True),
        )

    def test_a_cue_typed_close_still_gets_two_spaces(self) -> None:
        """When an annotation is typed right after the words, it should still be two spaces on.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[C]Dolor sit[*^unus ictus]")

        # Act
        _, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert text_of(lyric) == "Dolor sit  ^unus ictus"

    def test_a_bar_over_the_words_is_a_bar_not_a_cue(self) -> None:
        """When an annotation is exactly a bar, lyric_lines should print a bold body-size bar.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem [*|]ipsum")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        bar_runs = [run for run in chords.runs if "|" in run.text]
        assert text_of(chords).split() == ["G", "|"]
        assert bar_runs
        assert all(run.bold and not run.italic and run.size == 12 for run in bar_runs)
        assert text_of(lyric) == "Lorem ipsum"

    def test_a_cue_inside_the_words_is_placed_like_a_chord(self) -> None:
        """When an annotation sits inside the words, it should be on the chord line, italic.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[G]Lorem [*cresc.]ipsum")

        # Act
        chords, _ = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert Run("cresc.", 11, bold=True, italic=True) in chords.runs

    def test_a_chord_that_cannot_be_read_names_the_line(self) -> None:
        """When a chord name is not supported, lyric_lines should name the line, not its words.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[CM]Lorem ipsum")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 1: .*capital M"):
            lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

    def test_a_character_with_no_width_names_the_line(self) -> None:
        """When a lyric holds a character in neither font, lyric_lines should name the line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(f"[G]Lorem {chr(0x1F600)} ipsum")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 1: no width for"):
            lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

    def test_a_line_wider_than_the_column_is_reported(self) -> None:
        """When a line is wider than the column, lyric_lines should report it and not cut it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        words = " ".join(["Lorem ipsum dolor sit amet"] * 4)
        notes: list[str] = []

        # Act
        lines = lyric_lines(source_line(f"[G]{words}"), IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        assert len(lines) == 2
        assert notes == ["Verse 1, line 1: the line is wider than the column and is not cut"]

    def test_a_lyric_line_with_no_chords_wider_than_the_column_is_reported(self) -> None:
        """When a lyric line with no chords is too wide, lyric_lines should report it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        words = " ".join(["Lorem ipsum dolor sit amet"] * 4)
        notes: list[str] = []

        # Act
        lines = lyric_lines(source_line(words), IN_G, CHART, "Verse 1, line 2", notes)

        # Assert
        assert len(lines) == 1
        assert notes == ["Verse 1, line 2: the line is wider than the column and is not cut"]

    @pytest.mark.parametrize("chord", ["", "[G]"], ids=["no chords", "a chord"])
    def test_a_cue_after_the_words_can_make_the_line_too_wide(self, chord: str) -> None:
        """When a cue after the last word pushes the line past the column, it is reported.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        words = words_just_under_the_column()
        notes: list[str] = []

        # Act
        lines = lyric_lines(
            source_line(f"{chord}{words} [*cresc.]"), IN_G, CHART, "Verse 1, line 3", notes
        )

        # Assert
        assert text_width(words, 12) <= CHART.column_width
        assert sum(run_width(run) for run in lines[-1].runs) > CHART.column_width
        assert notes == ["Verse 1, line 3: the line is wider than the column and is not cut"]

    def test_a_lyric_line_exactly_as_wide_as_the_column_is_not_reported(self) -> None:
        """When a lyric line is exactly the column's width, lyric_lines should add no note.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        words = "Lorem ipsum dolor"
        sheet = sheet_with_column_width(CHART, run_width(Run(words, 12)))
        notes: list[str] = []

        # Act
        lyric_lines(source_line(words), IN_G, sheet, "Verse 1, line 1", notes)

        # Assert
        assert sheet.column_width == run_width(Run(words, 12))
        assert notes == []

    def test_a_cue_typed_before_a_bar_keeps_the_spaces_typed(self) -> None:
        """When a cue sits right before a bar, lyric_lines should keep the spaces typed before it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("Lorem ipsum     [*cresc.]|")

        # Act
        _, lyric = lyric_lines_in_g(line)

        # Assert
        assert lyric.runs == (
            Run("Lorem ipsum     ", 12),
            Run("cresc.", 11, bold=True, italic=True),
        )

    def test_a_chord_at_the_end_of_the_words_is_placed_past_them(self) -> None:
        """When a chord ends the words, lyric_lines should place it past them, not over them.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("Lorem[G]")

        # Act
        chords, lyric = lyric_lines_in_g(line)

        # Assert
        assert text_of(lyric) == "Lorem"
        assert text_of(chords).strip() == "G"
        # Ten spaces at the body size are as wide as "Lorem", the words the chord sits after.
        assert len(text_of(chords)) - 1 == 10

    @pytest.mark.parametrize(
        ("text", "typed"),
        [
            pytest.param("Lorem  [G]   [*cresc.]", 3, id="after a chord"),
            pytest.param("Lorem   |     [*cresc.]", 5, id="after a bar"),
            pytest.param("Lorem    [*cresc.]  |", 4, id="before a bar"),
        ],
    )
    def test_a_cue_is_spaced_from_the_mark_before_it_not_after_it(
        self, text: str, typed: int
    ) -> None:
        """When a cue follows a chord or bar past the words, lyric_lines should keep its spaces.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(text)

        # Act
        _, lyric = lyric_lines_in_g(line)

        # Assert
        assert lyric.runs == (
            Run("Lorem" + " " * typed, 12),
            Run("cresc.", 11, bold=True, italic=True),
        )

    @pytest.mark.parametrize(
        ("source", "last"),
        [
            pytest.param("[C]Lorem ipsum |", " |", id="a bar after the words"),
            pytest.param("[C]Lorem ipsum [G]", " G", id="two chords"),
        ],
    )
    def test_the_spaces_on_a_chord_line_are_bold(self, source: str, last: str) -> None:
        """When a bar or a second chord is placed, lyric_lines should print the spaces bold.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(source)

        # Act
        chords, _ = lyric_lines_in_g(line)

        # Assert
        assert len(chords.runs) == 1
        assert chords.runs[0].bold
        assert chords.runs[0].text.startswith("C ") and chords.runs[0].text.endswith(last)

    def test_a_fine_space_between_chords_is_bold(self) -> None:
        """When a gap needs a fine space, lyric_lines should print that one space bold.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[C]Lorem [G]ipsum")

        # Act
        chords, _ = lyric_lines_in_g(line)

        # Assert
        fine = [run for run in chords.runs if run.size < 12]
        assert [run.text for run in fine] == [" "]
        assert all(run.bold for run in fine)

    def test_a_line_that_fits_is_not_reported(self) -> None:
        """When a lyric line and its cue fit the column, lyric_lines should add no note.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lyric_lines(source_line("[G]Lorem ipsum [*cresc.]"), IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        assert notes == []

    def test_two_chords_on_one_syllable_are_reported_without_the_words(self) -> None:
        """When two chords share a syllable, lyric_lines should pass on the report, no quote.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lyric_lines(source_line("[A][E]Lorem ipsum"), IN_G, CHART, "Verse 1, line 1", notes)

        # Assert
        assert len(notes) == 1
        assert notes[0].startswith("Verse 1, line 1: Chord 2 sits ")
        assert notes[0].endswith(" pt past its syllable")
        assert "Lorem" not in notes[0] and '"' not in notes[0]

    @pytest.mark.parametrize(
        "text", ["Lorem\x01ipsum", "[G]Lorem\x01ipsum", "Lorem [*a\x01b]ipsum"]
    )
    def test_a_control_character_is_refused_with_its_place_and_code_point(self, text: str) -> None:
        """When a lyric line holds a control character, lyric_lines should name place and code.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line(text)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 2: .*U\+0001") as caught:
            lyric_lines(line, IN_G, CHART, "Verse 1, line 2", [])
        assert "Lorem" not in str(caught.value)

    def test_a_chord_over_a_space_moves_to_the_next_word(self) -> None:
        """When a chord is written over a space, lyric_lines should put it over the next word.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("Lorem[G] ipsum")

        # Act
        chords, lyric = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert abs(chord_starts(chords)[0][1] - syllable_x(text_of(lyric), 6)) <= ALLOWANCE

    def test_a_lone_lead_in_chord_still_has_a_chord_line(self) -> None:
        """When a line has only a lead-in chord, lyric_lines should print a chord line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        line = source_line("[A] Lorem ipsum")

        # Act
        lines = lyric_lines(line, IN_G, CHART, "Verse 1, line 1", [])

        # Assert
        assert len(lines) == 2 and text_of(lines[0]).strip() == "A"


class TestChordsOnlyLine:
    """Tests of :func:`songsheets.compose.chordline.chords_only_line`."""

    def test_chords_and_bars_are_one_space_apart(self) -> None:
        """When a chord-only line is built, chords_only_line should space items by one space.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[A] [E] | [D]")
        assert line.kind is LineKind.CHORDS_ONLY

        # Act
        printed = chords_only_line(line, IN_G, CHART, "Intro, line 1", [])

        # Assert
        assert printed == Line((Run("A E | D", 12, bold=True),), 12, True, False)

    def test_numbers_and_a_cue(self) -> None:
        """When a chord-only line is numbered and ends in a cue, the cue should be two spaces on.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[G] [C] [*cresc.]")

        # Act
        printed = chords_only_line(line, NUMBERS_IN_G, CHART, "Intro, line 1", [])

        # Assert
        assert printed.runs == (
            Run("1 4  ", 12, bold=True),
            Run("cresc.", 11, bold=True, italic=True),
        )

    def test_a_chord_line_wider_than_the_column_is_reported(self) -> None:
        """When a chord-only line is too wide, chords_only_line should report it.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line(" ".join(["[G]"] * 40))
        notes: list[str] = []

        # Act
        chords_only_line(line, IN_G, CHART, "Intro, line 1", notes)

        # Assert
        assert notes == ["Intro, line 1: the chord line is wider than the column and is not cut"]

    def test_the_second_space_before_a_cue_counts_toward_the_width(self) -> None:
        """When a cue's two spaces push a chord line past the column, it should be reported.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line, printed_width = chord_line_one_cue_space_short()
        notes: list[str] = []

        # Act
        printed = chords_only_line(line, IN_G, CHART, "Intro, line 1", notes)

        # Assert
        assert printed_width <= CHART.column_width
        assert sum(run_width(run) for run in printed.runs) > CHART.column_width
        assert notes == ["Intro, line 1: the chord line is wider than the column and is not cut"]

    def test_a_chord_line_exactly_as_wide_as_the_column_is_not_reported(self) -> None:
        """When a chord line is exactly the column's width, chords_only_line should add no note.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[G] [C] [D]")
        width = sum(run_width(run) for run in chords_only_line(line, IN_G, CHART, "x", []).runs)
        sheet = sheet_with_column_width(CHART, width)
        notes: list[str] = []

        # Act
        chords_only_line(line, IN_G, sheet, "Intro, line 1", notes)

        # Assert
        assert sheet.column_width == width
        assert notes == []

    def test_a_control_character_in_a_cue_is_refused(self) -> None:
        """When a chord-only line's cue holds a control character, it should be refused.

        Function under test: :func:`songsheets.compose.chordline.chords_only_line`
        """
        # Arrange
        line = source_line("[G] [*a\x01b]")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Intro, line 1: .*U\+0001"):
            chords_only_line(line, IN_G, CHART, "Intro, line 1", [])


class TestNoteLine:
    """Tests of :func:`songsheets.compose.chordline.note_line`."""

    def test_label_bold_italic_description_italic_section_name_bold(self) -> None:
        """When an instrumental note is built, note_line should follow rules 2.7.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line(
            "instrumental: organ, last two lines of Bridge",
            IN_G,
            CHART,
            ("Verse 1", "Bridge"),
            "a note",
        )

        # Assert
        assert line == Line(
            (
                Run("instrumental:", 12, bold=True, italic=True),
                Run(" organ, last two lines of ", 12, italic=True),
                Run("Bridge", 12, bold=True, italic=True),
            ),
            12,
        )

    def test_bracketed_chords_are_bold_not_italic_and_spelled(self) -> None:
        """When a note holds chords, note_line should print them bold, in the sheet's spelling.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line("intro: [G] [C] [D] x2", NUMBERS_IN_G, CHART, (), "a note")

        # Assert
        assert line.runs == (
            Run("intro:", 12, bold=True, italic=True),
            Run(" ", 12, italic=True),
            Run("1", 12, bold=True),
            Run(" ", 12, italic=True),
            Run("4", 12, bold=True),
            Run(" ", 12, italic=True),
            Run("5", 12, bold=True),
            Run(" x2", 12, italic=True),
        )

    def test_the_longest_section_label_is_matched_first(self) -> None:
        """When one label starts another, note_line should bold the longer label whole.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line("Lorem Chorus 2 ipsum", IN_G, CHART, ("Chorus", "Chorus 2"), "a note")

        # Assert
        assert line.runs == (
            Run("Lorem ", 12, italic=True),
            Run("Chorus 2", 12, bold=True, italic=True),
            Run(" ipsum", 12, italic=True),
        )

    def test_a_chord_that_cannot_be_read_names_the_place(self) -> None:
        """When a note holds a bad chord, note_line should name the place.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=r"^item 2 outside the sections: "):
            note_line("intro: [Hm7]", IN_G, CHART, (), "item 2 outside the sections")

    def test_a_bracket_before_the_colon_leaves_no_bold_head(self) -> None:
        """When the text before the first colon holds a bracket, note_line has no bold head.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act
        line = note_line("[G] intro: lorem", IN_G, CHART, (), "a note")

        # Assert
        assert not any(run.bold and run.italic for run in line.runs)
        assert text_of(line) == "G intro: lorem"

    def test_a_control_character_is_refused(self) -> None:
        """When a note holds a control character, note_line should name the place.

        Function under test: :func:`songsheets.compose.chordline.note_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=r"^Intro, line 1: .*U\+0001"):
            note_line("intro: a\x01b", IN_G, CHART, (), "Intro, line 1")


class TestCueLine:
    """Tests of :func:`songsheets.compose.chordline.cue_line`."""

    def test_a_cue_on_its_own_line(self) -> None:
        """When a cue stands alone, cue_line should print it bold italic at 11 pt.

        Function under test: :func:`songsheets.compose.chordline.cue_line`
        """
        # Arrange & Act
        line = cue_line("piano only", CHART)

        # Assert
        assert line == Line((Run("piano only", 11, bold=True, italic=True),), 12)


class TestIsLayoutNote:
    """Tests of :func:`songsheets.compose.model.is_layout_note` on the notes of a wide line."""

    def test_both_wide_notes_are_layout_notes(self) -> None:
        """When a lyric line and a chord line are too wide, their notes should be layout notes.

        Function under test: :func:`songsheets.compose.model.is_layout_note`
        """
        # Arrange
        notes: list[str] = []
        wide = source_line(" ".join(["[G]"] * 40))
        chords_only_line(wide, IN_G, CHART, "Intro, line 1", notes)
        words = " ".join(["Lorem ipsum dolor sit amet"] * 4)
        lyric_lines(source_line(f"[G]{words}"), IN_G, CHART, "Verse 1, line 1", notes)

        # Act & Assert
        assert len(notes) == 2
        assert all(note.endswith(TOO_WIDE) and is_layout_note(note) for note in notes)

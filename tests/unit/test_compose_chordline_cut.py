"""Unit tests for the trailing run and the cut in :mod:`songsheets.compose.chordline`.

Spec ``2026-12-26-build-large-print-design.md`` section 2. Widths are at 14 pt on the large
print chart (column 288000 millipoints), measured with ``metrics.text_width``.
"""

import pytest

from songsheets.chordpro import Line as SourceLine
from songsheets.compose.chordline import Spelling, lyric_lines
from songsheets.compose.model import TOO_WIDE
from songsheets.compose.sections import sections
from songsheets.compose.text import runs_width
from songsheets.docx_io import Line
from songsheets.metrics import text_width
from songsheets.profile import CHART, CHART_LARGE_PRINT, SheetProfile
from tests.compose_helpers import chord_starts, song_of, text_of

IN_G = Spelling("G", "G")
WHERE = "Verse 1, line 1"
SYLLABLE_TOLERANCE = 800


def source_line(text: str) -> SourceLine:
    """Return the one line of a Lorem section holding ``text``."""
    song = song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}")
    return sections(song)[0].lines[0]


def printed(text: str, notes: list[str] | None = None) -> tuple[Line, ...]:
    """Return ``lyric_lines`` of ``text`` in G on the large print chart, at ``Verse 1, line 1``."""
    return lyric_lines(
        source_line(text), IN_G, CHART_LARGE_PRINT, WHERE, [] if notes is None else notes
    )


def texts_of(lines: tuple[Line, ...]) -> list[str]:
    """Return the text of each line."""
    return [text_of(line) for line in lines]


def start_of(chord_line: Line, name: str) -> int:
    """Return where chord ``name`` starts on ``chord_line``, in millipoints."""
    return dict(chord_starts(chord_line))[name]


class TestLyricLinesLargePrint:
    """Tests of :func:`songsheets.compose.chordline.lyric_lines` on a large print sheet."""

    def test_a_line_that_fits_is_two_lines_and_no_note(self) -> None:
        """When a line fits at 14 pt, lyric_lines should return a chord line and a lyric line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed("[G]Lorem ipsum [D]dolor", notes)

        # Assert
        assert len(lines) == 2
        assert text_of(lines[1]) == "Lorem ipsum dolor"
        assert notes == []

    def test_a_wide_line_is_cut_after_the_comma_near_the_middle(self) -> None:
        """When a wide line has a comma near its middle, lyric_lines should cut after it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # The whole line is 439614 wide (over 288000). Cut after "amet,": halves 172718 and
        # 266112 (the second half is capitalized; "Consec" is 6 characters).
        notes: list[str] = []

        # Act
        lines = printed(
            "Lorem ip[G]sum dolor sit amet, consec[D]tetur adipiscing elit sed do eiusmod", notes
        )

        # Assert
        assert len(lines) == 4
        assert text_of(lines[1]) == "Lorem ipsum dolor sit amet,"
        assert text_of(lines[3]) == "Consectetur adipiscing elit sed do eiusmod"
        assert notes == [f"{WHERE}: cut in two for the column"]
        for chord_line, lyric_line, name, syllable in (
            (lines[0], lines[1], "G", "Lorem ip"),
            (lines[2], lines[3], "D", "Consec"),
        ):
            expected = text_width(text_of(lyric_line)[: len(syllable)], 14)
            assert abs(start_of(chord_line, name) - expected) <= SYLLABLE_TOLERANCE

    def test_without_punctuation_the_most_even_halves_win(self) -> None:
        """When no gap follows punctuation, lyric_lines should cut where the halves are most even.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # Of the gaps whose halves both fit: after "amet" 172718 / ~266000, after
        # "consectetur" 245084 / 188300 (the more even), and the others leave a half over 288000.
        text = "Lorem [G]ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        assert texts_of(lines)[1:] == [
            "Lorem ipsum dolor sit amet consectetur",
            "Adipiscing elit sed do eiusmod",
        ]

    def test_a_comma_leaving_under_35_percent_is_not_chosen(self) -> None:
        """When a comma leaves a half under 35%, lyric_lines should cut elsewhere.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # Whole 315112. "Lorem," is 43568 (14%) and the rest fits, so without the 35% rule that
        # punctuated cut would win; the even cut after "amet" must win instead.
        text = "Lorem, ipsum dolor sit amet consectetur adipiscing"

        # Act
        lines = printed(text)

        # Assert
        assert texts_of(lines) == ["Lorem, ipsum dolor sit amet", "Consectetur adipiscing"]

    def test_of_equal_rank_the_earlier_gap_wins(self) -> None:
        """When two cuts rank the same, lyric_lines should take the earlier gap.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # Five words of eight digits, 326928 wide. Cut after the second word: 128436 and
        # 194600; after the third: 194600 and 128436. Both differ by 66164, so the earlier wins.
        text = "11111111 22222222 33333333 44444444 55555555"

        # Act
        lines = printed(text)

        # Assert
        assert texts_of(lines) == ["11111111 22222222", "33333333 44444444 55555555"]

    def test_a_chord_written_in_the_gap_goes_over_the_next_word(self) -> None:
        """When a chord is written in the gap, lyric_lines should put it over the next word.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "Lorem ipsum dolor sit amet, [C] consectetur adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        # The first half has no chord, so it is a lyric line alone: three lines in all.
        assert len(lines) == 3
        assert texts_of(lines)[0] == "Lorem ipsum dolor sit amet,"
        assert start_of(lines[1], "C") == 0
        assert text_of(lines[2]).startswith("Consectetur")

    def test_a_cue_and_a_bar_go_to_the_half_they_sit_over(self) -> None:
        """When a cue and a bar sit over the words, lyric_lines should keep each in its half.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "[*soft]Lorem ipsum dolor sit amet, consectetur [*|]adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        assert len(lines) == 4
        assert "soft" in text_of(lines[0]) and "|" not in text_of(lines[0])
        assert "|" in text_of(lines[2]) and "soft" not in text_of(lines[2])
        assert start_of(lines[0], "soft") == 0
        expected = text_width("Consectetur ", 14)
        assert abs(start_of(lines[2], "|") - expected) <= SYLLABLE_TOLERANCE

    def test_the_worked_example_of_the_spec_is_cut_after_the_comma(self) -> None:
        """When the spec's worked example is too wide, lyric_lines should cut it after the comma.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # Spec section 2.2, its words lengthened: the whole line is 475412 wide (over 288000);
        # cut after "adipiscing,": halves 234976 and 246652.
        notes: list[str] = []
        text = (
            "[A7] Lorem [D]ipsum consectetur adipiscing, [*|] dolor sit [G]amet consectetur "
            "sed amet [E] |  [*x2]"
        )

        # Act
        lines = printed(text, notes)

        # Assert
        assert len(lines) == 4
        assert text_of(lines[0]).startswith("A7")
        assert text_of(lines[1]).strip() == "Lorem ipsum consectetur adipiscing,"
        assert text_of(lines[3]).startswith("Dolor")
        assert text_of(lines[3]).endswith("amet  x2")
        assert chord_starts(lines[2])[0] == ("|", 0)
        assert text_of(lines[2]).endswith("E |")
        assert notes == [f"{WHERE}: cut in two for the column"]

    def test_a_lead_in_chord_stays_with_the_first_half(self) -> None:
        """When a line has a lead-in chord, lyric_lines should keep it and its indent in half one.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "[A7] Lorem ipsum dolor sit amet, consectetur [D]adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        assert len(lines) == 4
        assert text_of(lines[0]) == "A7"
        assert text_of(lines[1]).startswith(" ")
        assert text_of(lines[3]) == "Consectetur adipiscing elit sed do eiusmod"

    def test_a_first_half_with_no_chords_is_a_lyric_line_alone(self) -> None:
        """When the first half has no chord, lyric_lines should print its lyric line alone.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "Lorem ipsum dolor sit amet, consectetur [D]adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[0]) == "Lorem ipsum dolor sit amet,"
        assert "D" in text_of(lines[1])

    def test_a_wide_line_with_no_chords_is_two_lyric_lines(self) -> None:
        """When a wide line has no chords, lyric_lines should cut it into two lyric lines.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do eiusmod"

        # Act
        lines = printed(text)

        # Assert
        assert texts_of(lines) == [
            "Lorem ipsum dolor sit amet,",
            "Consectetur adipiscing elit sed do eiusmod",
        ]

    def test_an_end_of_line_cue_ends_the_second_half(self) -> None:
        """When a line ends in a cue, lyric_lines should print it last on the second half.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = "Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do [D]eiusmod  [*x2]"

        # Act
        lines = printed(text)

        # Assert
        assert text_of(lines[-1]) == "Consectetur adipiscing elit sed do eiusmod  x2"
        last = lines[-1].runs[-1]
        assert (last.text, last.bold, last.italic) == ("x2", True, True)

    def test_a_trailing_run_that_does_not_fit_moves_under_the_line(self) -> None:
        """When only the trailing run is too wide, lyric_lines should print it on a third line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # The words are 248976 wide (with G over the first); the run "E | A | E | A | E | A" would
        # run well past 288000 on the chord line.
        notes: list[str] = []
        text = "[G]Lorem ipsum dolor sit amet, consectetur [E] | [A] | [E] | [A] | [E] | [A]"

        # Act
        lines = printed(text, notes)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[1]) == "Lorem ipsum dolor sit amet, consectetur"
        assert text_of(lines[2]) == "E | A | E | A | E | A"
        assert notes == [f"{WHERE}: chords after the last word moved under the line"]

    def test_a_moved_run_on_a_line_with_no_chord_over_its_words(self) -> None:
        """When a line has no chord over its words, lyric_lines should move the run under it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # The words are about 249000 wide, which fits; with the run after them the chord line
        # would pass 288000, so the run moves to a line of its own.
        notes: list[str] = []
        text = "Lorem ipsum dolor sit amet, consectetur [E] | [A] | [E] | [A] | [E] | [A]"

        # Act
        lines = printed(text, notes)

        # Assert
        assert texts_of(lines) == [
            "Lorem ipsum dolor sit amet, consectetur",
            "E | A | E | A | E | A",
        ]
        assert notes == [f"{WHERE}: chords after the last word moved under the line"]

    def test_the_moved_run_leaves_the_end_cue_its_typed_spaces(self) -> None:
        """When a cue follows the moved run, lyric_lines should keep the spaces the full line gave.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # The cue is typed two spaces after the last chord; without the run it would count five.
        text = "[G]Lorem ipsum dolor sit amet, consectetur [E] | [A] | [E] | [A] | [E] | [A]  [*x2]"

        # Act
        lines = printed(text)

        # Assert
        assert text_of(lines[1]) == "Lorem ipsum dolor sit amet, consectetur  x2"
        assert text_of(lines[2]) == "E | A | E | A | E | A"

    def test_a_line_no_gap_can_cut_is_left_whole_and_noted(self) -> None:
        """When no cut leaves two halves that fit, lyric_lines should print the line whole.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        text = "Loremipsumdolorsitametconsecteturadipiscingelit sed"

        # Act
        lines = printed(text, notes)

        # Assert
        assert len(lines) == 1
        assert notes == [f"{WHERE}: the line is {TOO_WIDE}"]
        assert notes[0].endswith("wider than the column and is not cut")

    def test_an_off_syllable_report_names_its_half(self) -> None:
        """When a chord is off its syllable in a half, lyric_lines should name the half.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        text = "Lorem ipsum dolor sit amet, consectetur [A][E]adipiscing elit sed do eiusmod"

        # Act
        printed(text, notes)

        # Assert
        assert notes[0].startswith(f"{WHERE} (second half): Chord 2 sits ")
        assert "adipiscing" not in notes[0]
        assert notes[-1] == f"{WHERE}: cut in two for the column"


WORDS = "Lorem ipsum [D]dolor sit amet, [Bm]consectet"
"""A line of 37 characters, 14 pt wide; the words alone fit the column with room to spare."""
PLAIN = "Lorem ipsum dolor sit amet, consectet"
SLIDING_WORDS = "Lorem ipsum dolor sit amet, sed elit dolore"
SLIDING = "Lorem ipsum dolor [D]sit amet, sed elit [A]dolore"
"""A line of 43 characters; its words end at 263760, and the last word has a chord."""
CLOSED_UP = f"{WHERE}: chords after the last word closed up"
MOVED_UNDER = f"{WHERE}: chords after the last word moved under the line"


def narrowed(monkeypatch: pytest.MonkeyPatch, width: int) -> None:
    """Make every sheet's column ``width`` millipoints wide, so a test can stand on the limit."""
    monkeypatch.setattr(SheetProfile, "column_width", property(lambda _: width))


class TestChordsAfterTheLastWord:
    """Tests of the chords and bars after the last word on a large print line (spec 2.1)."""

    def test_a_tail_that_fits_is_left_as_typed(self) -> None:
        """When the chords after the last word fit, lyric_lines should change nothing.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} [A] | [A]", notes)

        # Assert
        assert len(lines) == 2
        assert text_of(lines[0]).endswith("Bm           A | A")
        assert notes == []

    def test_a_tail_is_closed_up_when_that_makes_the_line_fit(self) -> None:
        """When closing up the tail makes the chord line fit, lyric_lines should print one pair.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # Typed five spaces apart, the tail "A | A" passes the column; closed up it fits, with
        # two spaces before the bar and one after it.
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS}     [A]     | [A]", notes)

        # Assert
        assert texts_of(lines)[1] == "Lorem ipsum dolor sit amet, consectet"
        assert len(lines) == 2
        assert text_of(lines[0]).endswith("Bm          A  | A")
        assert notes == [CLOSED_UP]

    def test_a_closed_up_tail_keeps_its_chords_over_the_words(self) -> None:
        """When the tail is closed up, lyric_lines should leave each chord over its syllable.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        plain = printed("[G]Lorem ipsum [D]dolor sit amet, [Bm]consectet")[0]

        # Act
        lines = printed(f"[G]{WORDS}     [A]     | [A]")

        # Assert
        for name in ("G", "D", "Bm"):
            assert start_of(lines[0], name) == start_of(plain, name)

    def test_a_tail_of_chords_with_no_bar_is_closed_up(self) -> None:
        """When the tail has no bar, lyric_lines should close it up with one space between.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS}     [A]      [E]    [D]", notes)

        # Assert
        assert len(lines) == 2
        assert text_of(lines[0]).endswith("Bm          A E D")
        assert notes == [CLOSED_UP]

    def test_a_tail_too_wide_even_closed_up_moves_from_its_first_bar(self) -> None:
        """When the closed up tail is too wide, lyric_lines should keep the first bar on top.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} | [Fmaj] | [G6] | [A] | [D] | [A] | [D]", notes)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[0]).endswith("Bm           |")
        assert text_of(lines[2]) == "Fmaj | G6 | A | D | A | D"
        assert notes == [MOVED_UNDER]

    def test_a_tail_that_starts_with_a_chord_moves_whole(self) -> None:
        """When the tail starts with a chord, lyric_lines should move all of it under the line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} [A] | [Fmaj] | [G6] | [A] | [D] | [A]", notes)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[0]).endswith("Bm")
        assert text_of(lines[2]) == "A | Fmaj | G6 | A | D | A"
        assert notes == [MOVED_UNDER]

    def test_a_chord_first_tail_too_wide_to_close_up_never_starts_before_the_words_end(
        self,
    ) -> None:
        """When a chord-first tail is too wide at the words end, lyric_lines should not slide it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        words_width = text_width(PLAIN, CHART_LARGE_PRINT.body_pt)

        # Act
        lines = printed(
            f"[G]{WORDS} [A] | [Fmaj] | [G6] | [A] | [D] | [A] | [E] | [F] | [G]", notes
        )

        # Assert
        assert text_of(lines[2]).startswith("A | Fmaj")
        assert notes == [MOVED_UNDER]
        assert all(start < words_width for _, start in chord_starts(lines[0]))

    def test_a_tail_of_bars_only_keeps_the_old_way(self) -> None:
        """When the tail has no chord, lyric_lines should move all its bars under the line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} | | | | | | | | |", notes)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[2]).startswith("|")
        assert notes == [MOVED_UNDER]

    def test_a_lone_bar_after_the_words_moves_under_the_line(self) -> None:
        """When a single bar is all that is too wide, lyric_lines should move it under the line.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed("[G]Lorem ipsum dolor sit amet, consectetur adipi |", notes)

        # Assert
        assert texts_of(lines)[1:] == ["Lorem ipsum dolor sit amet, consectetur adipi", "|"]
        assert notes == [MOVED_UNDER]

    def test_a_bar_and_one_chord_after_the_words_keep_the_bar_on_top(self) -> None:
        """When a bar then one chord are too wide, lyric_lines should move only the chord.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed("[G]Lorem ipsum dolor sit amet, consectetur [Bm]ad | [A]", notes)

        # Assert
        assert text_of(lines[0]).endswith("|")
        assert text_of(lines[2]) == "A"
        assert notes == [MOVED_UNDER]

    def test_bars_alone_are_not_closed_up(self) -> None:
        """When only bars follow the words, lyric_lines should move them all, not close them up.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS}     |     |     |", notes)

        # Assert
        assert texts_of(lines)[2:] == ["| | |"]
        assert notes == [MOVED_UNDER]

    def test_a_chord_at_the_end_of_the_words_is_a_tail_chord(self) -> None:
        """When a chord sits right after the last letter, lyric_lines should close up its tail.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS}[A]       |       |       |", notes)

        # Assert
        assert len(lines) == 2
        assert notes == [CLOSED_UP]

    def test_a_chord_at_the_end_of_the_words_moves_under_with_the_tail(self) -> None:
        """When a tail starting at the last letter is too wide, lyric_lines should move it whole.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = f"[G]{WORDS}[A] | [Fmaj] | [G6] | [A] | [D] | [A] | [D]"

        # Act
        lines = printed(text)

        # Assert
        assert text_of(lines[0]).endswith("Bm")
        assert text_of(lines[2]) == "A | Fmaj | G6 | A | D | A | D"

    def test_a_bar_mark_after_the_words_stays_on_top_like_a_bar_character(self) -> None:
        """When the run starts with a ``[*|]`` bar, lyric_lines should keep it on top too.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        run = "[Fmaj] {bar} [G6] {bar} [A] {bar} [D] {bar} [A] {bar} [D]"
        by_mark = printed(f"[G]{WORDS} [*|] " + run.format(bar="[*|]"))
        by_character = printed(f"[G]{WORDS} | " + run.format(bar="|"))

        # Act
        lines = by_mark

        # Assert
        assert text_of(lines[0]) == text_of(by_character[0])
        assert text_of(lines[2]) == "Fmaj | G6 | A | D | A | D"

    def test_the_first_bar_stays_on_top_only_while_the_line_fits_with_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the column is exactly as wide as the line with its bar, the bar stays on top.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = f"[G]{WORDS} | [Fmaj] | [G6] | [A] | [D] | [A] | [D]"
        with_bar = runs_width(printed(text)[0].runs)

        # Act
        narrowed(monkeypatch, with_bar)
        fits = printed(text)
        narrowed(monkeypatch, with_bar - 1)
        too_wide = printed(text)

        # Assert
        assert text_of(fits[0]).endswith("|") and text_of(fits[2]).startswith("Fmaj")
        assert text_of(too_wide[0]).endswith("Bm") and text_of(too_wide[2]).startswith("| Fmaj")

    def test_the_closing_up_is_preferred_then_least_then_under_at_the_limit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the column is as wide as a layout, lyric_lines should use it; one less, the next.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = f"[G]{WORDS}     [A]     | [A]"
        spaced = runs_width(printed(text)[0].runs)
        narrowed(monkeypatch, spaced - 1)
        least = runs_width(printed(text)[0].runs)

        # Act
        at_least = printed(text)
        narrowed(monkeypatch, least - 1)
        under = printed(text)
        narrowed(monkeypatch, spaced)
        at_spaced = printed(text)

        # Assert
        assert text_of(at_spaced[0]).endswith("A  | A")
        assert text_of(at_least[0]).endswith("A | A")
        assert len(at_least) == 2
        assert len(under) == 3 and text_of(under[2]) == "A | A"

    def test_a_tail_that_starts_with_a_bar_slides_left_to_fit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When closing up needs room, lyric_lines should start the bar before the words end.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        # The words end at 263760 and the column is 272600. With the bar held at the end of the
        # words the chord line is wider than the column, and the last A went under the line.
        narrowed(monkeypatch, 272_600)
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{SLIDING}     |  [A]", notes)

        # Assert
        assert len(lines) == 2
        assert text_of(lines[0]).endswith("| A")
        assert start_of(lines[0], "|") < text_width(SLIDING_WORDS, 14)
        assert runs_width(lines[0].runs) <= 272_600
        assert notes == [CLOSED_UP]

    def test_a_bar_slides_left_only_as_far_as_the_column_needs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the column is narrower, lyric_lines should slide the bar just as far more.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        space = text_width(" ", CHART_LARGE_PRINT.body_pt)

        def chord_line_at(limit: int) -> Line:
            narrowed(monkeypatch, limit)
            return printed(f"[G]{SLIDING}     |  [A]")[0]

        # Act
        wide = chord_line_at(272_600)
        narrow = chord_line_at(272_600 - 2 * space)

        # Assert
        assert 272_600 - space < runs_width(wide.runs) <= 272_600
        assert 272_600 - 3 * space < runs_width(narrow.runs) <= 272_600 - 2 * space
        assert start_of(narrow, "|") < start_of(wide, "|")

    def test_a_bar_is_not_slid_when_the_line_fits_with_it_at_the_end_of_the_words(self) -> None:
        """When the bar fits at the end of the words, lyric_lines should leave it there.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        space = text_width(" ", CHART_LARGE_PRINT.body_pt)

        # Act
        lines = printed(f"[G]{WORDS}   |{' ' * 20}[A]", notes)

        # Assert
        assert text_of(lines[0]).endswith("| A")
        assert abs(start_of(lines[0], "|") - text_width(PLAIN, 14)) <= space
        assert notes == [CLOSED_UP]

    def test_leading_bars_of_a_moved_tail_stay_on_the_chord_line(self) -> None:
        """When two bars start a tail that moves, lyric_lines should keep both on top.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} | | [A] | [E] | [G6] | [A] | [D] | [A]", notes)

        # Assert
        assert len(lines) == 3
        assert text_of(lines[0]).endswith("Bm           | |")
        assert text_of(lines[2]) == "A | E | G6 | A | D | A"
        assert notes == [MOVED_UNDER]

    def test_leading_bars_written_as_marks_stay_on_the_chord_line(self) -> None:
        """When two ``[*|]`` bars start a tail that moves, lyric_lines should keep both on top.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        by_character = printed(f"[G]{WORDS} | | [A] | [E] | [G6] | [A] | [D] | [A]")

        # Act
        lines = printed(f"[G]{WORDS} [*|] [*|] [A] | [E] | [G6] | [A] | [D] | [A]")

        # Assert
        assert text_of(lines[0]) == text_of(by_character[0])
        assert text_of(lines[2]) == text_of(by_character[2])

    def test_two_bar_marks_at_one_place_can_split_when_only_one_fits_on_top(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When only one of two ``[*|]`` at one place fits on top, lyric_lines should split them.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        rest = " [A] | [E] | [G6] | [A] | [D] | [A]"
        one_bar = runs_width(printed(f"[G]{WORDS} [*|]{rest}")[0].runs)
        notes: list[str] = []
        narrowed(monkeypatch, one_bar)

        # Act
        lines = printed(f"[G]{WORDS} [*|][*|]{rest}", notes)

        # Assert
        assert text_of(lines[0]).count("|") == 1
        assert text_of(lines[2]) == "| A | E | G6 | A | D | A"
        assert notes == [MOVED_UNDER]

    def test_leading_bars_that_do_not_fit_on_top_move_under_with_the_rest(self) -> None:
        """When the second bar does not fit the chord line, lyric_lines should move it under.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []

        # Act
        lines = printed(f"[G]{WORDS} |{' ' * 30}| [A] | [E] | [G6] | [A] | [D] | [A]", notes)

        # Assert
        assert text_of(lines[0]).endswith("Bm           |")
        assert text_of(lines[2]) == "| A | E | G6 | A | D | A"
        assert notes == [MOVED_UNDER]

    def test_a_line_that_is_exactly_as_wide_as_the_column_is_left_as_typed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a line is as wide as the column, lyric_lines should not close it up.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        text = f"[G]{WORDS} [A] | [A]"
        as_typed = runs_width(printed(text)[0].runs)
        narrowed(monkeypatch, as_typed)
        notes: list[str] = []

        # Act
        fits = printed(text, notes)
        narrowed(monkeypatch, as_typed - 1)
        too_wide_notes: list[str] = []
        too_wide = printed(text, too_wide_notes)

        # Assert
        assert text_of(fits[0]).endswith("Bm           A | A") and notes == []
        assert len(too_wide) == 2 and too_wide_notes == [CLOSED_UP]

    def test_a_regular_sheet_is_not_closed_up_or_moved(self) -> None:
        """When a regular sheet has a long tail, lyric_lines should lay it out as typed.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        tail = " | [A] | [D]" * 8
        line = source_line(f"[G]{WORDS} [A]{tail}")

        # Act
        lines = lyric_lines(line, IN_G, CHART, WHERE, notes)

        # Assert
        assert len(lines) == 2
        assert not any("closed up" in note or "moved under" in note for note in notes)


class TestLyricLinesRegular:
    """Tests of :func:`songsheets.compose.chordline.lyric_lines` on a regular sheet."""

    def test_a_wide_line_is_not_cut(self) -> None:
        """When a line is too wide at 12 pt, lyric_lines should print it whole and note it.

        Function under test: :func:`songsheets.compose.chordline.lyric_lines`
        """
        # Arrange
        notes: list[str] = []
        line = source_line(
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do eiusmod do"
        )

        # Act
        lines = lyric_lines(line, IN_G, CHART, WHERE, notes)

        # Assert
        assert len(lines) == 1
        assert notes == [f"{WHERE}: the line is {TOO_WIDE}"]

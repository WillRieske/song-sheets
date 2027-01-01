"""Tests of the first pass of column fitting: every song at the top of a column."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import replace

import pytest

from songsheets.compose.model import Outline
from songsheets.docx_io import Document
from songsheets.fit import FitError
from songsheets.fit.passes import (
    FIRST_PASS_RENDERS,
    Fitted,
    Measure,
    _first_pass,
    _groups,
    _Meter,
    _State,
    _with_song_breaks,
    crossings,
    fit_chords,
    parted_pairs,
)
from tests.fit_helpers import (
    SimMeasure,
    date_block,
    outline_of,
    section_block,
    song_block,
)

_NOT_LONG_ENOUGH_NOTE = "column fitting stopped after 20 renders; check the layout"


def _line_texts(document: Document) -> list[str]:
    """Return the text of every line of the document, in order."""
    return ["".join(run.text for run in line.runs) for p in document.paragraphs for line in p.lines]


def _words(document: Document) -> list[str]:
    """Return the text of every line that has text, in order."""
    return [text for text in _line_texts(document) if text.strip()]


def fit_first(
    outline: Outline, measure: Measure, *, clock: Callable[[], float] = time.monotonic
) -> Fitted:
    """Run what fit_chords runs before its second pass: the breaks, then the first pass alone."""
    meter = _Meter(measure, clock)
    meter.allow(FIRST_PASS_RENDERS)
    state = _State()
    fitted, _ = _first_pass(_with_song_breaks(outline), meter, state, stanzas=False)
    return Fitted(fitted.document(), tuple(state.notes), meter.renders)


def _breaks(document: Document) -> list[bool]:
    """Return, per paragraph, whether a column break comes before it."""
    return [p.column_break_before for p in document.paragraphs]


class TestFirstPass:
    """Tests of the first pass, through the breaks and _first_pass."""

    def test_a_group_one_line_too_long_is_closed_up_at_its_heading(self) -> None:
        """When a column is one line too long, _first_pass should start the text on the heading.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Lines: date 1, section 2, song 12 = 15. Rows 14: the CCLI line spills (1 row).
        blocks = [
            date_block(),
            section_block("CTW", text=["Lorem ipsum dolor."]),
            song_block("Lorem One", [("Verse 1", 3)], column_break=False),
        ]
        outline = outline_of(blocks)
        total = sum(len(p.lines) for p in outline.document().paragraphs)
        measure = SimMeasure(rows=total - 1)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("started the text on the heading's line: CTW",)
        assert measure.calls == 2
        assert fitted.renders == 2
        assert not parted_pairs(fitted.document, measure(fitted.document))
        assert all(not p.column_break_before for p in fitted.document.paragraphs)

    def test_a_file_that_fits_is_drawn_once_and_left_alone(self) -> None:
        """When every group fits its column, _first_pass should draw once and change nothing.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        outline = outline_of(
            [
                date_block(),
                song_block("Lorem One", [("Verse 1", 3)]),
                song_block("Lorem Two", [("Verse 1", 3)]),
            ]
        )
        measure = SimMeasure(rows=12)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert measure.calls == 1
        assert fitted.notes == ()
        assert fitted.document == outline.document()

    def test_two_lines_too_long_close_the_heading_then_trim_the_song(self) -> None:
        """When a group is two lines too long, _first_pass should try fix a, then fix b.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Lines: date 1, section 2, song 12 = 15; rows 13, so the blank (10) and CCLI (11)
        # lines of the song spill. The heading fix leaves 14 lines (one over), the trim
        # takes two blank lines out: 12 lines fit.
        song = song_block("Lorem One", [("Verse 1", 3)], column_break=False)
        outline = outline_of(
            [date_block(), section_block("CTW", text=["Lorem ipsum dolor."]), song]
        )
        measure = SimMeasure(rows=13)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == (
            "started the text on the heading's line: CTW",
            "removed the blank lines at the edges of Lorem One",
        )
        assert measure.calls == 3
        before = [t for t in _words(outline.document()) if t.startswith(("G", "lorem", "Verse"))]
        after = [t for t in _words(fitted.document) if t.startswith(("G", "lorem", "Verse"))]
        assert after == before
        assert len(_line_texts(fitted.document)) == 12

    def test_one_line_too_long_with_no_section_trims_the_song_alone(self) -> None:
        """When a group has no section, _first_pass should go straight to fix b.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Lines: date 1 + song 12 = 13. Rows 12: the CCLI line spills.
        outline = outline_of(
            [date_block(), song_block("Lorem One", [("Verse 1", 3)], column_break=False)]
        )
        measure = SimMeasure(rows=12)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("removed the blank lines at the edges of Lorem One",)
        assert measure.calls == 2

    def test_a_song_three_lines_over_is_moved_without_trying_a_or_b(self) -> None:
        """When a group is three lines too long, _first_pass should move the song at once.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Date 1 + section 4 + song 12 lines; rows 13 hold the date, the section and song
        # lines 0..7. Lines 8, 9 and 11 are drawn past the column (line 10 is blank): 3 rows.
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."] * 3),
                song_block("Lorem One", [("Verse 1", 3)], column_break=False),
            ]
        )
        measure = SimMeasure(rows=13)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("moved Lorem One to the next column",)
        assert measure.calls == 2
        assert _breaks(fitted.document) == [False, False, True]

    def test_a_and_b_that_are_not_enough_are_put_back_before_the_song_moves(self) -> None:
        """When fixes a and b do not fit the group, _first_pass should undo them and move.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Date 1 + section 5 + song 10 lines (0 title, 1 authors, 2 blank, 3 Verse 1,
        # 4 chord, 5 lyric, 6 blank, 7 Chorus, 8 blank, 9 CCLI). Rows 12: song lines 0..5 fit;
        # lines 7 and 9 are drawn past the column: overflow 2 (a text row each) but four
        # lines (6..9) are out. Fix a gives one line back, fix b two: still the CCLI spills.
        # Then both are undone (draw 4) and the song moves (draw 5): its 10 lines fit.
        song = song_block("Lorem One", [("Verse 1", 1), ("Chorus", 0)], column_break=False)
        section = section_block("CTW", text=["Lorem ipsum dolor."] * 4)
        outline = outline_of([date_block(), section, song])
        measure = SimMeasure(rows=12)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("moved Lorem One to the next column",)
        assert measure.calls == 5
        assert len(fitted.document.paragraphs[1].lines) == 5
        assert len(fitted.document.paragraphs[2].lines) == 10
        assert _breaks(fitted.document) == [False, False, True]

    def test_a_song_alone_in_its_column_is_divided_before_the_crossing_label(self) -> None:
        """When a song is longer than its column, _first_pass should divide before a label.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Song lines: 0..2 header, 3 Verse 1, 4..7 pairs, 8 blank, 9 Chorus, 10..13 pairs,
        # 14 blank, 15 CCLI. Rows 12: line 12 (a chord line) is the first past the column.
        outline = outline_of(
            [date_block(), song_block("Lorem One", [("Verse 1", 2), ("Chorus", 2)])]
        )
        measure = SimMeasure(rows=12)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("divided Lorem One before Chorus",)
        first, second = fitted.document.paragraphs[1:]
        assert not first.lines[-1].runs
        assert len(first.lines) == 9
        assert second.column_break_before
        assert "".join(run.text for run in second.lines[0].runs) == "Chorus"
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_a_song_three_columns_long_is_divided_twice(self) -> None:
        """When a song fills three columns, _first_pass should divide it at two labels.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Lines: 0..2 header, Verse 1 3..8, Verse 2 9..14, Verse 3 15..20, CCLI 21. Rows 9:
        # the first column ends after line 8, the second after line 17 (inside Verse 3).
        sections = [("Verse 1", 2), ("Verse 2", 2), ("Verse 3", 2)]
        outline = outline_of([song_block("Lorem One", sections, column_break=False)])
        measure = SimMeasure(rows=9)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == (
            "divided Lorem One before Verse 2",
            "divided Lorem One before Verse 3",
        )
        assert len(fitted.document.paragraphs) == 3
        assert _breaks(fitted.document) == [False, True, True]

    def test_a_chord_line_at_a_columns_end_is_divided_before(self) -> None:
        """When a long section parts a chord line from its words, _first_pass should divide there.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # One section: 0..2 header, 3 label, pairs 4..13 (chords at even lines), 14 blank,
        # 15 CCLI. Rows 9: line 8 (a chord line) ends the column, its words (9) start the next.
        outline = outline_of([song_block("Lorem One", [("Verse 1", 5)], column_break=False)])
        measure = SimMeasure(rows=9)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("divided Lorem One inside a section, before a chord line",)
        first, second = fitted.document.paragraphs
        assert len(first.lines) == 8
        assert second.column_break_before
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_a_column_ending_between_lyric_and_chord_lines_is_left_with_a_note(self) -> None:
        """When no label and no parted pair can be used, _first_pass should leave the song.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Same song, rows 10: line 9 (words) ends the column and line 10 (chords) starts the
        # next, so no chord line is parted from its words.
        outline = outline_of([song_block("Lorem One", [("Verse 1", 5)], column_break=False)])
        measure = SimMeasure(rows=10)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem One is too long for one column and has no section label to divide at; "
            "check the layout",
        )
        assert measure.calls == 1
        assert fitted.document == outline.document()

    def test_a_spill_inside_the_first_section_does_not_divide_before_its_label(self) -> None:
        """When the spill is in a song's first section, _first_pass should not use its label.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Lines: 3 Verse 1, pairs 4..13, 14 blank, 15 Chorus, 16..17, 18 blank, 19 CCLI.
        # Rows 10: line 10 (a chord line) is first past the column; Chorus is after it.
        sections = [("Verse 1", 5), ("Chorus", 1)]
        outline = outline_of([song_block("Lorem One", sections, column_break=False)])
        measure = SimMeasure(rows=10)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem One is too long for one column and has no section label to divide at; "
            "check the layout",
        )
        assert len(fitted.document.paragraphs) == 1

    def test_a_section_that_runs_on_last_in_its_group_is_left_with_a_note(self) -> None:
        """When a section runs into the next column, _first_pass should say so and stop there.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Date 1 + section 11 = 12 lines in 8 rows: four lines run on. The song has a break.
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."] * 10),
                song_block("Lorem One", [("Verse 1", 1)]),
            ]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("CTW runs on into the next column; check the layout",)
        # The first render, and one with the section at the top of a column (spec 6): it is
        # longer than a column there too, so the break is taken out again.
        assert measure.calls == 2

    def test_a_section_that_runs_on_moves_the_song_after_it(self) -> None:
        """When a section runs on and a song follows in its group, _first_pass should move it.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."] * 10),
                song_block("Lorem One", [("Verse 1", 1)], column_break=False),
            ]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == (
            "moved Lorem One to the next column",
            "CTW runs on into the next column; check the layout",
        )
        # The first render, the section at the top of a column (taken out again: it is longer
        # than a column) and the song moved.
        assert measure.calls == 3
        assert _breaks(fitted.document) == [False, False, True]

    def test_a_failed_render_raises_fit_error(self) -> None:
        """When the second render fails, _first_pass should let the FitError out.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."]),
                song_block("Lorem One", [("Verse 1", 3)], column_break=False),
            ]
        )
        measure = SimMeasure(rows=14, fail_at=2)

        # Act & Assert
        with pytest.raises(FitError, match="simulated failure"):
            fit_first(outline, measure)

    def test_the_time_limit_keeps_the_first_layout_without_the_fix_that_was_not_drawn(
        self,
    ) -> None:
        """When time runs out before the second render, _first_pass should keep the first layout.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."]),
                song_block("Lorem One", [("Verse 1", 3)], column_break=False),
            ]
        )
        readings: Iterator[float] = iter([0.0, 0.0])

        def clock() -> float:
            return next(readings, 300.0)

        # Act
        fitted = fit_first(outline, SimMeasure(rows=14), clock=clock)

        # Assert
        assert fitted.notes == ("column fitting stopped after 300 seconds; check the layout",)
        assert fitted.document == outline.document()
        assert fitted.renders == 1

    def test_no_render_in_the_time_allowed_raises_fit_error(self) -> None:
        """When the time limit is over at the start, _first_pass should raise FitError.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        outline = outline_of([date_block()])
        readings: Iterator[float] = iter([0.0])

        def clock() -> float:
            return next(readings, 300.0)

        # Act & Assert
        with pytest.raises(FitError, match="no render was possible"):
            fit_first(outline, SimMeasure(rows=14), clock=clock)

    def test_every_song_after_the_first_gets_a_break_before_the_first_render(self) -> None:
        """When no song has a break, _first_pass should add one to each but the first.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        songs = [song_block(f"Lorem {n}", [("Verse 1", 1)], column_break=False) for n in "ABC"]
        outline = outline_of([date_block(), *songs])
        measure = SimMeasure(rows=12)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert _breaks(fitted.document) == [False, False, True, True]
        assert measure.calls == 1
        assert fitted.notes == ()

    def test_more_than_twenty_renders_stop_the_pass_with_a_note(self) -> None:
        """When the file needs more than 20 renders, _first_pass should stop at 20 and say so.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Each song is 10 lines in 9 rows: one text row spills, and trimming fixes it, so
        # each song costs one more render.
        songs = [song_block(f"Lorem {n:02d}", [("Verse 1", 2)]) for n in range(25)]
        outline = outline_of([date_block(), *songs])
        measure = SimMeasure(rows=9)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert measure.calls == 20
        assert fitted.renders == 20
        assert fitted.notes[-1] == _NOT_LONG_ENOUGH_NOTE
        assert len(fitted.notes) == 20
        assert "removed the blank lines at the edges of Lorem 19" not in fitted.notes

    def test_a_give_up_followed_by_a_stop_keeps_the_give_up_note(self) -> None:
        """When a bound stops the pass after a give-up, _first_pass should keep that note.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Date 1 + CTW 11 = 12 lines in 9 rows: three run on, too many for fix a, and the
        # song has a break, so the group is given up with a note. The song is 10 lines in
        # 9 rows: one spills, so fix b would follow, but only two renders are allowed: the
        # first and the section at the top of a column (spec 6), which is taken out again.
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=["Lorem ipsum dolor."] * 10),
                song_block("Lorem One", [("Verse 1", 2)]),
            ]
        )
        measure = SimMeasure(rows=9)
        meter = _Meter(measure, lambda: 0.0)
        meter.allow(2)
        state = _State()

        # Act
        fitted, _ = _first_pass(outline, meter, state, stanzas=False)

        # Assert
        assert state.notes == [
            "CTW runs on into the next column; check the layout",
            "column fitting stopped after 2 renders; check the layout",
        ]
        assert fitted is outline
        assert state.stopped

    def test_a_song_of_two_paragraphs_is_divided_before_a_label_of_the_second(self) -> None:
        """When a song is too long in its second paragraph, _first_pass should divide there.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # The song has 20 lines: lines 0-6 are its first paragraph, 7-19 its second (Chorus
        # at 7, Bridge at 13). Rows 16: line 16, a chord line of Bridge, is the first past
        # the column. The last label at or before it is Bridge, in the second paragraph.
        whole = song_block("Lorem One", [("Verse 1", 1), ("Chorus", 2), ("Bridge", 2)])
        lines = whole.paragraphs[0].lines
        paragraphs = (
            replace(whole.paragraphs[0], lines=lines[:7]),
            replace(whole.paragraphs[0], lines=lines[7:], column_break_before=False),
        )
        outline = outline_of([date_block(), replace(whole, paragraphs=paragraphs)])
        measure = SimMeasure(rows=16)

        # Act
        fitted = fit_first(outline, measure)

        # Assert
        assert fitted.notes == ("divided Lorem One before Bridge",)
        assert [len(p.lines) for p in fitted.document.paragraphs] == [1, 7, 6, 7]
        assert _breaks(fitted.document) == [False, True, False, True]


class TestGroups:
    """Tests of _groups."""

    def test_an_outline_with_no_paragraphs_has_no_groups(self) -> None:
        """When an outline holds no paragraph, _groups should return an empty list.

        Function under test: :func:`songsheets.fit.passes._groups`
        """
        # Arrange
        outline = outline_of([])

        # Act
        groups = _groups(outline)

        # Assert
        assert groups == []


class TestFitChordsEmpty:
    """Tests of fit_chords on a file with nothing in it."""

    def test_a_file_with_no_paragraphs_is_refused_before_any_render(self) -> None:
        """When the outline holds no text, fit_chords should raise FitError and not render.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        measure = SimMeasure(rows=10)

        # Act & Assert
        with pytest.raises(FitError, match="the file holds no text"):
            fit_chords(outline_of([]), measure)
        assert measure.calls == 0


class TestPartedPairs:
    """Tests of parted_pairs."""

    def test_a_chord_line_ending_a_column_is_parted_from_its_words(self) -> None:
        """When a chord line ends a column and its words start the next, it should be listed.

        Function under test: :func:`songsheets.fit.passes.parted_pairs`
        """
        # Arrange
        outline = outline_of([song_block("Lorem One", [("Verse 1", 5)], column_break=False)])
        document = outline.document()
        found = SimMeasure(rows=9)(document)

        # Act
        pairs = parted_pairs(document, found)

        # Assert
        assert pairs == [(0, 8)]

    def test_a_chord_line_with_its_words_in_the_column_is_not_parted(self) -> None:
        """When every chord line has its words under it, parted_pairs should be empty.

        Function under test: :func:`songsheets.fit.passes.parted_pairs`
        """
        # Arrange
        outline = outline_of([song_block("Lorem One", [("Verse 1", 5)], column_break=False)])
        document = outline.document()
        found = SimMeasure(rows=10)(document)

        # Act
        pairs = parted_pairs(document, found)

        # Assert
        assert pairs == []


class TestCrossings:
    """Tests of crossings."""

    @pytest.mark.parametrize(
        ("rows", "sections", "expected"),
        [
            pytest.param(9, [("Verse 1", 2), ("Verse 2", 2)], 0, id="at a label"),
            pytest.param(9, [("Verse 1", 5)], 2, id="a parted pair and a plain crossing"),
            pytest.param(10, [("Verse 1", 5)], 1, id="between lyric and chord line"),
            pytest.param(20, [("Verse 1", 5)], 0, id="no crossing"),
        ],
    )
    def test_a_song_is_only_allowed_to_cross_a_column_at_a_division_point(
        self, rows: int, sections: list[tuple[str, int]], expected: int
    ) -> None:
        """When a song crosses a column, crossings should count what is not at a label.

        Function under test: :func:`songsheets.fit.passes.crossings`
        """
        # Arrange
        outline = outline_of([song_block("Lorem One", sections, column_break=False)])
        found = SimMeasure(rows=rows)(outline.document())

        # Act
        count = crossings(outline, found, stanzas=False)

        # Assert
        assert count == expected

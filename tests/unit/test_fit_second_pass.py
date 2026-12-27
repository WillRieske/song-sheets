"""Tests of the second pass of column fitting and of the lone last column."""

from __future__ import annotations

import itertools
import random
from collections.abc import Callable
from dataclasses import replace

import pytest

from songsheets.compose.model import BlockKind, Outline, OutlineBlock
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.fit import FitError
from songsheets.fit import passes as passes_module
from songsheets.fit.landing import Landing, Measured, Row
from songsheets.fit.passes import (
    _edit_blocks,
    _first_pass,
    _Meter,
    _second_pass,
    _second_pass_is_due,
    _State,
    _with_song_breaks,
    breaks_a_limit,
    crossings,
    crossings_by_block,
    fit_chords,
    parted_pairs,
)
from songsheets.fit.steps import without_edge_blanks
from songsheets.profile import PACKET
from tests.fit_helpers import (
    SimMeasure,
    date_block,
    outline_of,
    section_block,
    song_block,
)

_UNDONE = "the second pass was tried and undone: the page count stayed at {pages}"
_SAVED = "the second pass saved a page: {before} pages to {after}"
_STOPPED_BY_TIME = "column fitting stopped after 400 seconds; check the layout"
_MOVED = "the last page's one column was moved to the right"
_ONE_COLUMN = "the last page holds one column; check the layout"


def _tight(
    title: str, sections: list[tuple[str, int]], *, column_break: bool = True
) -> OutlineBlock:
    """Return a song with its edge blank lines already removed, so step 4 has nothing to do."""
    block = song_block(title, sections, column_break=column_break)
    trimmed = without_edge_blanks(block)
    assert trimmed is not None
    return trimmed


def _measured(rows: list[tuple[int, int, int]], pages: int) -> Measured:
    """Return a measurement of ``rows`` (page, column, baseline), one line each.

    The columns are 1000 high, start at 0 and there are two to a page.
    """
    landings = {(0, n): Landing((Row(*row),)) for n, row in enumerate(rows)}
    return Measured(pages, landings, 2, 0, 1000)


def _pass_after_first(outline: Outline, measure: SimMeasure) -> tuple[Outline, Measured]:
    """Run the first pass alone and return what it gives."""
    meter = _Meter(measure, lambda: 0.0)
    meter.allow(20)
    return _first_pass(outline, meter, _State(), stanzas=False)


def _new_crossings(outline: Outline, rows: int) -> tuple[int, int]:
    """Return the crossings of the first pass's layout and of what the second pass leaves."""
    measure = SimMeasure(rows=rows)
    meter = _Meter(measure, lambda: 0.0)
    state = _State()
    meter.allow(20)
    first, first_measured = _first_pass(outline, meter, state, stanzas=False)
    before = crossings(first, first_measured, stanzas=False)
    meter.allow(16)
    result, result_measured = _second_pass(first, first_measured, meter, state)
    return before, crossings(result, result_measured, stanzas=False)


# --- the scenarios the tests build from; the row arithmetic is in each docstring ---------------


def _reading_outline() -> tuple[Outline, int]:
    """Return a file whose one 22-line reading runs into column 1, and the rows per column.

    Rows 20. The date and ``CTW`` (heading + 21 lines) are 23 rows: slot 0 holds 20 of them
    and 3 run into slot 1. Each song (8 lines) has a break: slots 2, 3 and 4, so 3 pages.
    Joined, the 21 lines are 6 rows (325 characters in rows of 60): the group is 8 rows and
    the songs take slots 1, 2 and 3, so 2 pages.
    """
    blocks = [
        date_block(),
        section_block("CTW", text=[f"Lorem ipsum {n}." for n in range(21)]),
        song_block("Lorem One", [("Verse 1", 1)]),
        song_block("Lorem Two", [("Verse 1", 1)]),
        song_block("Lorem Three", [("Verse 1", 1)]),
    ]
    return outline_of(blocks), 20


def _two_readings_outline() -> tuple[Outline, int]:
    """Return a file whose group of two readings needs both joined to save a page.

    Rows 20. Date 1 + ``CTW`` 18 + ``Scripture`` 18 = 37 rows: slot 0 holds 20, slot 1 the
    other 17; three songs take slots 2, 3 and 4: 3 pages. Each reading's 17 lines are 261
    characters: 5 rows joined. After ``CTW``: 1 + 6 + 18 = 25 rows, 5 in slot 1, the songs
    still in slots 2 to 4. After ``Scripture`` too: 13 rows, the songs in slots 1 to 3: 2 pages.
    """
    text = [f"Lorem ipsum {n}." for n in range(17)]
    blocks = [
        date_block(),
        section_block("CTW", text=text),
        section_block("Scripture", text=text),
        song_block("Lorem One", [("Verse 1", 1)]),
        song_block("Lorem Two", [("Verse 1", 1)]),
        song_block("Lorem Three", [("Verse 1", 1)]),
    ]
    return outline_of(blocks), 20


def _headings_outline() -> tuple[Outline, int]:
    """Return a file that three closed-up headings bring back to two pages.

    Rows 12. Date 1 + seven sections of 2 lines (a heading and one text line) = 15 rows: 12
    in slot 0 and 3 in slot 1 (``Sec6``'s text line and all of ``Sec7``). Three songs of 8
    lines take slots 2, 3 and 4: 3 pages. Each section has one text line, so nothing joins
    and no book is long. Closing ``Sec1``, ``Sec2`` and ``Sec3`` takes 3 rows: 12 rows, the
    songs in slots 1, 2 and 3: 2 pages.
    """
    blocks = [date_block()]
    blocks += [section_block(f"Sec{n}", text=["Lorem ipsum."]) for n in range(1, 8)]
    blocks += [song_block(f"Lorem {name}", [("Verse 1", 1)]) for name in ("One", "Two", "Three")]
    return outline_of(blocks), 12


def _wide_heading_outline() -> tuple[Outline, int]:
    """Return a file whose reading heading is wider than the column and wraps.

    Rows 12. Eleven one-line date blocks take rows 0 to 10; the heading (70 characters, rows
    of 60) takes rows 11 and 12, so its second row is in slot 1. Three songs (4 lines) take
    slots 2, 3 and 4: 3 pages. Abbreviated (50 characters, one row) the group is 12 rows and
    the songs take slots 1, 2 and 3: 2 pages.
    """
    heading = Line(
        (
            Run("Reading:", 12.0, bold=True),
            Run(" 1 Thessalonians 1:1; 2 Thessalonians 2:2; Deuteronomy 3:3 ", 12.0),
            Run("ESV", 10.0),
        ),
        12.0,
    )
    reading = OutlineBlock(BlockKind.SECTION, "Reading", (Paragraph((heading,)),))
    blocks = [date_block() for _ in range(11)] + [reading]
    blocks += [song_block(f"Lorem {name}", []) for name in ("One", "Two", "Three")]
    return outline_of(blocks), 12


def _break_outline() -> tuple[Outline, int]:
    """Return a file that one song's removed break brings back to one page.

    Rows 20. Date and ``Lorem A`` (6 lines, no break): 7 rows in slot 0. ``Lorem B`` (6
    lines) is in slot 1 and ``Lorem C`` (6 lines) in slot 2: 2 pages. The songs have no edge
    blank lines left. Without ``C``'s break it takes rows 6 to 11 of slot 1: 1 page.
    """
    blocks = [
        date_block(),
        _tight("Lorem A", [("Verse 1", 1)], column_break=False),
        _tight("Lorem B", [("Verse 1", 1)]),
        _tight("Lorem C", [("Verse 1", 1)]),
    ]
    return outline_of(blocks), 20


def _divide_outline() -> tuple[Outline, int]:
    """Return a file whose last two songs must lose their breaks, one of them divided.

    Rows 10, every song with its edge blank lines already removed. Date 1 + ``Lorem A`` 6 =
    7 rows in slot 0; ``Lorem B`` (6 lines) slot 1; ``Lorem C`` (title, authors, CCLI) slot 2;
    ``Lorem D`` (10 lines: 0 title, 1 authors, 2 Verse 1, 3 chords, 4 words, 5 blank, 6 Chorus,
    7 chords, 8 words, 9 CCLI) fills slot 3; ``Lorem E`` (3 lines) slot 4: 3 pages.
    """
    blocks = [
        date_block(),
        _tight("Lorem A", [("Verse 1", 1)], column_break=False),
        _tight("Lorem B", [("Verse 1", 1)]),
        _tight("Lorem C", []),
        _tight("Lorem D", [("Verse 1", 1), ("Chorus", 1)]),
        _tight("Lorem E", []),
    ]
    return outline_of(blocks), 10


def _dropped_outline() -> tuple[Outline, int]:
    """Return a file where the last song cannot go up, but the one before it can.

    Rows 9, songs without edge blank lines. Date + ``Lorem A`` (6 lines) is 7 rows in slot 0;
    ``Lorem B`` (6 lines) slot 1; ``Lorem C`` (3 lines) slot 2; ``Lorem D`` (6 lines: 0 title,
    1 authors, 2 Verse 1, 3 chords, 4 words, 5 CCLI) slot 3; ``Lorem E`` (6 lines) slot 4:
    3 pages. Without ``E``'s break it would start at row 6 of slot 3: lines 0 to 2 fit (rows 6
    to 8) and the chord line (3) is drawn in slot 4; ``E``'s only label is its first, which a
    division never uses, so the step is dropped. Without ``D``'s break it takes rows 3 to 8 of
    slot 2, and ``E``, with its break, takes slot 3: 2 pages.
    """
    blocks = [
        date_block(),
        _tight("Lorem A", [("Verse 1", 1)], column_break=False),
        _tight("Lorem B", [("Verse 1", 1)]),
        _tight("Lorem C", []),
        _tight("Lorem D", [("Verse 1", 1)]),
        _tight("Lorem E", [("Verse 1", 1)]),
    ]
    return outline_of(blocks), 9


def _stubborn_outline() -> tuple[Outline, int]:
    """Return a file that is due for the second pass where no step can be kept.

    Rows 10, songs without edge blank lines. Date + ``Lorem A`` (6 lines) is 7 rows in slot 0,
    ``Lorem B`` (6 lines) in slot 1, ``Lorem C`` (6 lines) in slot 2: 2 pages. Without ``C``'s
    break it takes rows 6 to 11 of slot 1: its chord line (row 9) ends the column and its
    words are in slot 2, a parted pair, and ``C`` has no second label: dropped. Without
    ``B``'s break it takes rows 7 to 12 of slot 0: its chord line is in slot 1: dropped.
    """
    blocks = [
        date_block(),
        _tight("Lorem A", [("Verse 1", 1)], column_break=False),
        _tight("Lorem B", [("Verse 1", 1)]),
        _tight("Lorem C", [("Verse 1", 1)]),
    ]
    return outline_of(blocks), 10


class TestSecondPassIsDue:
    """Tests of :func:`songsheets.fit.passes._second_pass_is_due`."""

    def test_one_page_is_not_due(self) -> None:
        """When the file has one page, _second_pass_is_due should be false.

        Function under test: :func:`songsheets.fit.passes._second_pass_is_due`
        """
        # Arrange
        measured = _measured([(1, 0, 100)], pages=1)

        # Act
        due = _second_pass_is_due(measured)

        # Assert
        assert not due

    def test_a_last_page_of_a_column_and_a_half_is_not_due(self) -> None:
        """When the last page is more than half full, _second_pass_is_due should be false.

        Function under test: :func:`songsheets.fit.passes._second_pass_is_due`
        """
        # Arrange
        # Page 2 holds 900 in its left column and 500 in its right: 1400 is over one column.
        measured = _measured([(2, 0, 900), (2, 1, 500)], pages=2)

        # Act
        due = _second_pass_is_due(measured)

        # Assert
        assert not due

    def test_a_nearly_empty_last_page_after_full_pages_is_not_due(self) -> None:
        """When the earlier pages are full, _second_pass_is_due should be false.

        Function under test: :func:`songsheets.fit.passes._second_pass_is_due`
        """
        # Arrange
        # Both columns of page 1 are used to 1000 (no free height); page 2 holds 100.
        measured = _measured([(1, 0, 1000), (1, 1, 1000), (2, 0, 100)], pages=2)

        # Act
        due = _second_pass_is_due(measured)

        # Assert
        assert not due

    def test_three_lines_on_the_last_page_with_room_before_is_due(self) -> None:
        """When the last page holds three lines and room is free before, it should be true.

        Function under test: :func:`songsheets.fit.passes._second_pass_is_due`
        """
        # Arrange
        # Page 1's left column is full; its right column has no text (1000 free). Page 2's
        # left column is used to 150: 1000 >= 150.
        rows = [(1, 0, 1000), (2, 0, 50), (2, 0, 100), (2, 0, 150)]
        measured = _measured(rows, pages=2)

        # Act
        due = _second_pass_is_due(measured)

        # Assert
        assert due


class TestSecondPass:
    """Tests of the second pass, through fit_chords."""

    def test_a_reading_is_run_together_first_and_the_pass_stops_when_a_page_is_saved(
        self,
    ) -> None:
        """When joining one reading saves the page, fit_chords should stop there.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _reading_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "CTW runs on into the next column; check the layout",
            "ran the reading together: CTW",
            _SAVED.format(before=3, after=2),
        )
        assert measure(fitted.document).page_count == 2
        assert fitted.renders == 2

    def test_the_first_reading_is_not_enough_and_the_second_is(self) -> None:
        """When two readings must be joined, fit_chords should join both and stop.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _two_readings_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Scripture runs on into the next column; check the layout",
            "ran the reading together: CTW",
            "ran the reading together: Scripture",
            _SAVED.format(before=3, after=2),
        )
        # One render for the first pass, one for each reading; no later step is drawn.
        assert measure.calls == 3
        assert measure(fitted.document).page_count == 2

    def test_a_heading_close_up_saves_the_page_when_readings_are_not_enough(self) -> None:
        """When no reading can be joined, fit_chords should close headings until a page is saved.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _headings_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Sec6 runs on into the next column; check the layout",
            "started the text on the heading's line: Sec1",
            "started the text on the heading's line: Sec2",
            "started the text on the heading's line: Sec3",
            _SAVED.format(before=3, after=2),
        )
        # One render for the first pass and one for each of the three headings.
        assert measure.calls == 4
        assert measure(fitted.document).page_count == 2

    def test_a_wide_heading_is_abbreviated_when_that_saves_a_page(self) -> None:
        """When a reference makes a heading wrap, fit_chords should abbreviate its books.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _wide_heading_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Reading runs on into the next column; check the layout",
            "abbreviated the reference of Reading",
            _SAVED.format(before=3, after=2),
        )
        assert "Reading: 1 Thess. 1:1; 2 Thess. 2:2; Deut. 3:3 ESV" in _texts(fitted.document)
        assert measure.calls == 2

    def test_a_song_starts_under_the_item_before_it_when_that_saves_a_page(self) -> None:
        """When removing a song's break saves a page, fit_chords should remove it and say so.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _break_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem C starts under the item before it",
            _SAVED.format(before=2, after=1),
        )
        assert [p.column_break_before for p in fitted.document.paragraphs] == [
            False,
            False,
            True,
            False,
        ]
        assert measure.calls == 2
        assert measure(fitted.document).page_count == 1

    def test_a_song_that_crosses_a_columns_end_is_divided_before_a_label(self) -> None:
        """When a song without its break crosses a column end, fit_chords should divide it.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # ``Lorem E`` first loses its break and stays in slot 4 (``Lorem D`` is full). Then
        # ``Lorem D`` loses its break: it starts at row 3 of slot 2, so its lines 0 to 6 take
        # rows 3 to 9 and its chord line (7) is in slot 3, not at a division point. It is
        # divided before ``Chorus`` (line 6): the second part is lines 6 to 9 in slot 3, rows 0
        # to 3, and ``Lorem E`` follows at rows 4 to 6. 2 pages.
        outline, rows = _divide_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem E starts under the item before it",
            "Lorem D starts under the item before it",
            _SAVED.format(before=3, after=2),
        )
        # One render for the first pass, one for E, and two for D (the second after dividing).
        assert measure.calls == 4
        after = measure(fitted.document)
        assert after.page_count == 2
        parts = [p for p in fitted.document.paragraphs if p.lines and p.lines[0].runs]
        chorus = next(p for p in parts if _texts_of(p)[0] == "Chorus")
        assert chorus.column_break_before
        assert not parted_pairs(fitted.document, after)

    def test_a_step_that_would_part_a_pair_is_dropped_and_the_next_one_tried(self) -> None:
        """When a step breaks a limit and cannot be divided, fit_chords should drop it.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _dropped_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem D starts under the item before it",
            _SAVED.format(before=3, after=2),
        )
        # One render for the first pass, one for E (dropped, not divided), one for D.
        assert measure.calls == 3
        breaks = [p.column_break_before for p in fitted.document.paragraphs]
        assert breaks == [False, False, True, True, False, True]
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_nothing_that_saves_a_page_leaves_the_first_pass_layout(self) -> None:
        """When no step saves a page, the second pass should undo all and say so once.

        Function under test: :func:`songsheets.fit.passes._second_pass`
        """
        # Arrange
        outline, rows = _stubborn_outline()
        measure = SimMeasure(rows=rows)
        first, first_measured = _pass_after_first(outline, measure)
        meter = _Meter(measure, lambda: 0.0)
        meter.allow(16)
        state = _State()

        # Act
        result, result_measured = _second_pass(first, first_measured, meter, state)

        # Assert
        assert (result, result_measured) == (first, first_measured)
        assert state.notes == [_UNDONE.format(pages=2)]
        # One render each for the two songs' steps; both are dropped.
        assert meter.renders == 2

    def test_the_bound_stops_the_pass_and_undoes_it(self) -> None:
        """When more than 16 steps do not save a page, fit_chords should stop after 16 renders.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Rows 20. The date is in slot 0 and each of 17 songs (title, authors, blank, CCLI)
        # in a column of its own, slots 1 to 17: 9 pages, the last holding two short songs.
        # Step 4 has 17 candidates; each one is kept and saves nothing.
        blocks = [date_block()]
        blocks += [song_block(f"Lorem {n:02d}", []) for n in range(17)]
        outline = outline_of(blocks)
        measure = SimMeasure(rows=20)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (_UNDONE.format(pages=9),)
        assert fitted.document == outline.document()
        assert measure.calls == 1 + 16
        assert fitted.renders == 17

    def test_a_section_closed_in_the_first_pass_is_not_a_candidate_again(self) -> None:
        """When the first pass closed a heading, the second pass should not close it again.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Rows 10. Date 1 + ``Sec`` (heading and two lines) 3 + ``Lorem A`` 8 = 12 rows: only
        # A's CCLI line is drawn past the column. The first pass closes ``Sec`` (11 rows, the
        # CCLI line still past) and trims ``Lorem A`` (9 rows). ``Lorem B`` and ``Lorem C``
        # (title, authors, blank, CCLI) are in slots 1 and 2: 2 pages. The second pass skips
        # ``Sec`` (closed) and ``Lorem A`` (trimmed); it trims B and C (3 lines each), then C
        # goes under B at rows 3 to 5: 1 page.
        blocks = [
            date_block(),
            section_block("Sec", text=["Lorem ipsum one.", "Lorem ipsum two."]),
            song_block("Lorem A", [("Verse 1", 1)], column_break=False),
            song_block("Lorem B", []),
            song_block("Lorem C", []),
        ]
        measure = SimMeasure(rows=10)

        # Act
        fitted = fit_chords(outline_of(blocks), measure)

        # Assert
        assert fitted.notes == (
            "started the text on the heading's line: Sec",
            "removed the blank lines at the edges of Lorem A",
            "removed the blank lines at the edges of Lorem B",
            "removed the blank lines at the edges of Lorem C",
            "Lorem C starts under the item before it",
            _SAVED.format(before=2, after=1),
        )
        # Three renders in the first pass; two trims and the break in the second.
        assert measure.calls == 6

    def test_a_pass_with_no_candidate_adds_no_note(self) -> None:
        """When no step has anything to change, the second pass should say nothing.

        Function under test: :func:`songsheets.fit.passes._second_pass`
        """
        # Arrange
        outline = outline_of([date_block(), _tight("Lorem A", [], column_break=False)])
        measure = SimMeasure(rows=20)
        first, first_measured = _pass_after_first(outline, measure)
        meter = _Meter(measure, lambda: 0.0)
        meter.allow(16)
        state = _State()

        # Act
        result, result_measured = _second_pass(first, first_measured, meter, state)

        # Assert
        assert (result, result_measured) == (first, first_measured)
        assert state.notes == []
        assert meter.renders == 0

    def test_the_result_has_no_more_crossings_than_the_first_pass_layout(self) -> None:
        """When the second pass is done, its result should have no new crossing or parted pair.

        Function under test: :func:`songsheets.fit.passes._second_pass`
        """
        # Arrange
        scenarios: list[Callable[[], tuple[Outline, int]]] = [
            _reading_outline,
            _two_readings_outline,
            _headings_outline,
            _wide_heading_outline,
            _break_outline,
            _divide_outline,
            _dropped_outline,
            _stubborn_outline,
        ]

        # Act
        counts = [_new_crossings(*scenario()) for scenario in scenarios]

        # Assert
        assert all(after <= before for before, after in counts)


def _trade_outline() -> tuple[Outline, int]:
    """Return a file where a step would part a pair while old crossings hide it in the total.

    Rows 10. The date and six songs of 1, 3 and 4 (with no break), 4, 3 and 1 sections of
    chord-and-lyric pairs. The first pass leaves two songs undivided, so the layout it gives
    already has crossings; the second pass removes the blank lines at the edges of one song
    and that parts a pair of a song that had none. Found by a seeded search of random files.
    """
    songs = [
        ("Song0", [1], True),
        ("Song1", [3, 4], True),
        ("Song2", [4, 3, 1, 2], False),
        ("Song3", [4, 4, 4], True),
        ("Song4", [3], False),
        ("Song5", [3], True),
    ]
    blocks = [date_block()]
    for title, pairs, with_break in songs:
        sections = [(f"Verse {n + 1}", count) for n, count in enumerate(pairs)]
        blocks.append(song_block(title, sections, column_break=with_break))
    return outline_of(blocks), 10


def _first_pass_state(
    outline: Outline, rows: int, *, allow: int = 20
) -> tuple[Outline, Measured, _Meter, _State]:
    """Run the first pass on ``outline`` with song breaks, and return it with its meter."""
    meter = _Meter(SimMeasure(rows=rows), lambda: 0.0)
    meter.allow(allow)
    state = _State()
    first, found = _first_pass(_with_song_breaks(outline), meter, state, stanzas=False)
    return first, found, meter, state


class TestCrossingsByBlock:
    """Tests of crossings_by_block and breaks_a_limit."""

    def test_the_counts_of_the_blocks_add_up_to_crossings(self) -> None:
        """When a layout has parted pairs, crossings_by_block should give counts that sum up.

        Function under test: :func:`songsheets.fit.passes.crossings_by_block`
        """
        # Arrange
        outline, rows = _trade_outline()
        first, found, _, _ = _first_pass_state(outline, rows)

        # Act
        by_block = crossings_by_block(first, found, stanzas=False)

        # Assert
        assert sorted(by_block) == list(range(len(first.blocks)))
        assert sum(pairs + other for pairs, other in by_block.values()) > 0
        assert sum(pairs + other for pairs, other in by_block.values()) == crossings(
            first, found, stanzas=False
        )
        assert sum(pairs for pairs, _ in by_block.values()) == len(
            parted_pairs(first.document(), found)
        )

    def test_a_block_with_no_song_has_no_crossing_of_its_own(self) -> None:
        """When a block is not a song and no chord line is parted, its counts should be zero.

        Function under test: :func:`songsheets.fit.passes.crossings_by_block`
        """
        # Arrange
        outline, rows = _reading_outline()
        first, found, _, _ = _first_pass_state(outline, rows)

        # Act
        by_block = crossings_by_block(first, found, stanzas=False)

        # Assert
        assert by_block[0] == (0, 0)
        assert by_block[1] == (0, 0)

    def test_a_block_over_its_own_count_breaks_a_limit_whatever_the_total(self) -> None:
        """When one block has more than its base and another fewer, breaks_a_limit should be True.

        Function under test: :func:`songsheets.fit.passes.breaks_a_limit`
        """
        # Arrange
        outline, rows = _trade_outline()
        first, found, _, _ = _first_pass_state(outline, rows)
        base = crossings_by_block(first, found, stanzas=False)
        owner = next(i for i, (pairs, other) in base.items() if pairs + other > 0)
        other_block = next(i for i in base if i != owner)
        pairs, others = base[owner]
        lowered = dict(base)
        lowered[owner] = (max(pairs - 1, 0), max(others - (0 if pairs else 1), 0))
        lowered[other_block] = (base[other_block][0] + 1, base[other_block][1] + 1)

        # Act
        same = breaks_a_limit(first, found, base, stanzas=False)
        traded = breaks_a_limit(first, found, lowered, stanzas=False)

        # Assert
        assert sum(map(sum, lowered.values())) >= sum(map(sum, base.values()))
        assert not same
        assert traded


class TestSecondPassPerBlock:
    """Tests of the limits the second pass holds each song to."""

    def test_a_step_that_parts_a_pair_is_dropped_while_old_crossings_hide_it(self) -> None:
        """When the total would stay down but a song gains a parted pair, the pass should drop it.

        Function under test: :func:`songsheets.fit.passes._second_pass`
        """
        # Arrange
        outline, rows = _trade_outline()
        first, found, meter, state = _first_pass_state(outline, rows)
        base = crossings_by_block(first, found, stanzas=False)
        meter.allow(16)

        # Act
        result, result_measured = _second_pass(first, found, meter, state)

        # Assert
        assert crossings(first, found, stanzas=False) > 0
        after = crossings_by_block(result, result_measured, stanzas=False)
        assert all(
            pairs <= base[index][0] and other <= base[index][1]
            for index, (pairs, other) in after.items()
        )

    def test_a_removed_break_that_is_divided_and_still_breaks_a_limit_is_undone(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a song's removed break and its division still break a limit, both are undone.

        Function under test: :func:`songsheets.fit.passes._second_pass`
        """
        # Arrange
        # Rows 12, songs without edge blank lines. The first pass gives 2 renders. In the
        # second, the last song without its break is parted; dividing it does not help, and
        # the song before it is tried next (one more render): 3 renders, nothing kept.
        blocks = [date_block()]
        for number, sections in enumerate(
            [[("Verse 1", 2), ("Verse 2", 1)], [("Verse 1", 1), ("Verse 2", 1)]]
        ):
            blocks.append(_tight(f"Lorem {number}", sections, column_break=number > 0))
        first, found, meter, state = _first_pass_state(outline_of(blocks), 12)
        notes = list(state.notes)
        used = meter.renders
        divided: list[bool] = []
        original = passes_module._divide_loose_song

        def spy(outline: Outline, measured: Measured, index: int) -> Outline | None:
            result = original(outline, measured, index)
            divided.append(result is not None)
            return result

        monkeypatch.setattr(passes_module, "_divide_loose_song", spy)
        meter.allow(16)

        # Act
        result, _ = _second_pass(first, found, meter, state)

        # Assert
        assert divided == [True]
        assert result == first
        assert meter.renders - used == 3
        assert state.notes == [*notes, _UNDONE.format(pages=found.page_count)]

    def test_a_render_that_fails_in_the_second_pass_comes_out_of_fit_chords(self) -> None:
        """When the measure raises FitError during the second pass, fit_chords should not catch it.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _reading_outline()
        probe = SimMeasure(rows=rows)
        _pass_after_first(outline, probe)
        measure = SimMeasure(rows=rows, fail_at=probe.calls + 1)

        # Act & Assert
        with pytest.raises(FitError, match="simulated failure"):
            fit_chords(outline, measure)
        assert measure.calls == probe.calls + 1

    def test_the_time_limit_in_the_second_pass_leaves_the_first_pass_layout(self) -> None:
        """When the time limit ends the second pass, fit_chords should keep the first layout.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _reading_outline()
        first, found, meter, state = _first_pass_state(outline, rows)
        reads = itertools.count()
        # The clock reads 0 for the start and each first-pass render, then 400 s.
        times = lambda: 0.0 if next(reads) <= meter.renders else 400.0  # noqa: E731

        # Act
        fitted = fit_chords(outline, SimMeasure(rows=rows), clock=times)

        # Assert
        assert fitted.document == first.document()
        assert fitted.notes == (*state.notes, _UNDONE.format(pages=found.page_count))
        assert fitted.renders == meter.renders


def _rebuilt(outline: Outline, document: Document) -> Outline:
    """Return ``outline`` with its blocks holding the paragraphs ``document`` has now.

    A block starts at the paragraph whose first run is the one its own first paragraph starts
    with; every paragraph after it, until the next block starts, belongs to it.
    """
    starts = {
        block.paragraphs[0].lines[0].runs[0].text: index
        for index, block in enumerate(outline.blocks)
    }
    owned: list[list[Paragraph]] = [[] for _ in outline.blocks]
    owner = 0
    for paragraph in document.paragraphs:
        first = paragraph.lines[0].runs[0].text if paragraph.lines[0].runs else None
        owner = starts.get(first, owner) if first is not None else owner
        owned[owner].append(paragraph)
    blocks = tuple(
        replace(block, paragraphs=tuple(paragraphs))
        for block, paragraphs in zip(outline.blocks, owned, strict=True)
    )
    return replace(outline, blocks=blocks)


def _random_outline(rng: random.Random) -> tuple[Outline, int]:
    """Return a random file of 2 to 7 blocks and a number of rows from 8 to 20."""
    blocks = [date_block()]
    for number in range(rng.randint(1, 6)):
        if rng.random() < 0.15:
            text = [f"Lorem ipsum {n}." for n in range(rng.randint(0, 10))]
            blocks.append(section_block(f"Sec{number}", text=text))
        else:
            sections = [(f"Verse {n + 1}", rng.randint(1, 4)) for n in range(rng.randint(1, 5))]
            blocks.append(song_block(f"Song{number}", sections, column_break=rng.random() < 0.7))
    return outline_of(blocks), rng.randint(8, 20)


class TestFitChordsRandomFiles:
    """A seeded run of fit_chords over random files."""

    def test_no_song_is_left_with_more_crossings_than_the_first_pass_gives(self) -> None:
        """When fit_chords fits random files, no song should gain a crossing of either kind.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        rng = random.Random(20261227)
        files = [_random_outline(rng) for _ in range(45)]

        # Act & Assert
        for outline, rows in files:
            first, found, _, _ = _first_pass_state(outline, rows)
            base = crossings_by_block(first, found, stanzas=False)
            fitted = fit_chords(outline, SimMeasure(rows=rows))
            drawn = SimMeasure(rows=rows)(fitted.document)
            after = crossings_by_block(_rebuilt(outline, fitted.document), drawn, stanzas=False)
            assert fitted.renders <= 37
            assert all(
                after[index][0] <= base[index][0] and after[index][1] <= base[index][1]
                for index in base
            )


def _texts(document: Document) -> list[str]:
    """Return the text of every line of the document, in order."""
    return ["".join(run.text for run in line.runs) for p in document.paragraphs for line in p.lines]


def _texts_of(paragraph: Paragraph) -> list[str]:
    """Return the text of every line of the paragraph."""
    return ["".join(run.text for run in line.runs) for line in paragraph.lines]


def _lone_outline() -> tuple[Outline, int]:
    """Return a file of two pages whose second holds one short song in its left column.

    Rows 8. Date + ``Lorem A`` (7 lines, no CCLI line) fill slot 0; ``Lorem B`` (8 lines)
    fills slot 1; ``Lorem C`` (4 lines) is alone in slot 2. The earlier pages have 0.5 rows
    free, ``C`` needs 3.75: the second pass is not due.
    """
    blocks = [
        date_block(),
        song_block("Lorem A", [("Verse 1", 1)], column_break=False, ccli=False),
        song_block("Lorem B", [("Verse 1", 1)]),
        song_block("Lorem C", []),
    ]
    return outline_of(blocks), 8


class _Bumped(SimMeasure):
    """A simulated renderer whose second drawing has one page more than the file needs."""

    def __call__(self, document: Document) -> Measured:
        """Draw as the base does, but give the second drawing an extra page."""
        found = super().__call__(document)
        if self.calls == 2:
            return replace(found, page_count=found.page_count + 1)
        return found


class TestLoneColumn:
    """Tests of the lone last column, through fit_chords."""

    def test_a_song_alone_in_the_left_column_is_moved_right(self) -> None:
        """When the last page's one column starts a song, fit_chords should move it right.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _lone_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (_MOVED,)
        assert measure.calls == 2
        after = measure(fitted.document)
        assert after.page_count == 2
        # Paragraph 3 is the spacer with the break; the song's title is line 0 of paragraph 4.
        assert fitted.document.paragraphs[3] == Paragraph(
            (Line((), PACKET.spacer_pt),), column_break_before=True
        )
        assert after.landings[(4, 0)].first.column == 1
        assert after.landings[(4, 0)].first.page == 2

    def test_one_page_is_left_alone(self) -> None:
        """When the file has one page, fit_chords should not move anything.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline = outline_of([date_block(), song_block("Lorem A", [("Verse 1", 1)])])
        measure = SimMeasure(rows=20)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 1

    def test_a_last_page_with_both_columns_is_left_alone(self) -> None:
        """When the last page has text in both columns, fit_chords should not move anything.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Rows 8. Date + A fills slot 0, B slot 1, C slot 2 and D slot 3 (8 lines each).
        blocks = [
            date_block(),
            song_block("Lorem A", [("Verse 1", 1)], column_break=False, ccli=False),
            song_block("Lorem B", [("Verse 1", 1)]),
            song_block("Lorem C", [("Verse 1", 1)]),
            song_block("Lorem D", [("Verse 1", 1)]),
        ]
        outline = outline_of(blocks)
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 1

    def test_a_last_page_that_starts_in_the_middle_of_a_section_is_reported(self) -> None:
        """When the last page starts mid-section, fit_chords should say to check the layout.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Rows 8. The date and ``Prayer`` (heading and 19 lines) are 21 rows: 8 in slot 0, 8 in
        # slot 1 and 5 in slot 2, the first of them line 15 of the section.
        outline = outline_of(
            [date_block(), section_block("Prayer", text=[f"Lorem ipsum {n}." for n in range(19)])]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == (
            "Prayer runs on into the next column; check the layout",
            _ONE_COLUMN,
        )
        assert fitted.document == outline.document()
        assert measure.calls == 1

    def test_a_move_that_adds_a_page_is_undone(self) -> None:
        """When the move would add a page, fit_chords should keep the layout as it was.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _lone_outline()
        measure = _Bumped(rows=rows)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 2

    def test_a_move_that_runs_out_of_time_leaves_the_layout_with_no_note(self) -> None:
        """When the time limit ends the move, fit_chords should leave the layout as it was.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # The clock reads 0 for the start and the first render, then 400 s.
        times = itertools.chain([0.0, 0.0], itertools.repeat(400.0))
        outline, rows = _lone_outline()
        measure = SimMeasure(rows=rows)

        # Act
        fitted = fit_chords(outline, measure, clock=lambda: next(times))

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 1

    def test_a_first_pass_stopped_by_time_skips_the_second_pass_but_not_the_move(self) -> None:
        """When the time limit stopped the first pass, fit_chords should skip the second pass.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Rows 8. Date + ``Lorem A`` (8 lines) are 9 rows: the CCLI line is past slot 0, so
        # the first pass wants a second render; ``Lorem C`` (4 lines) is alone in slot 2, and
        # the second pass would be due (it would try ``Lorem A``'s edge blank lines). The clock
        # reads 400 s at the second render only, so the move's render is allowed.
        times = itertools.chain([0.0, 0.0, 400.0], itertools.repeat(0.0))
        outline = _stopped_outline()
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_chords(outline, measure, clock=lambda: next(times))

        # Assert
        assert fitted.notes == (_STOPPED_BY_TIME, _MOVED)
        # One render for the first pass, none for the second pass, one for the move.
        assert measure.calls == 2
        assert fitted.document.paragraphs[0:2] == outline.document().paragraphs[0:2]

    def test_a_first_pass_stopped_by_its_bound_is_still_followed_by_the_move(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the render bound stopped the first pass, fit_chords should still move a column.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        monkeypatch.setattr(passes_module, "FIRST_PASS_RENDERS", 1)
        outline = _stopped_outline()
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_chords(outline, measure)

        # Assert
        assert fitted.notes == ("column fitting stopped after 1 renders; check the layout", _MOVED)
        assert measure.calls == 2
        after = measure(fitted.document)
        assert after.landings[(len(fitted.document.paragraphs) - 1, 0)].first.column == 1

    def test_a_render_that_fails_in_the_move_comes_out_of_fit_chords(self) -> None:
        """When the measure raises FitError during the lone column, fit_chords should not catch it.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        outline, rows = _lone_outline()
        measure = SimMeasure(rows=rows, fail_at=2)

        # Act & Assert
        with pytest.raises(FitError, match="simulated failure"):
            fit_chords(outline, measure)
        assert measure.calls == 2


def _stopped_outline() -> Outline:
    """Return the file whose first pass wants a second render and that ends with a lone column.

    Rows 8. Date + ``Lorem A`` (8 lines) are 9 rows: the CCLI line is past slot 0; ``Lorem C``
    (4 lines) is alone in slot 2 of 2 pages.
    """
    blocks = [
        date_block(),
        song_block("Lorem A", [("Verse 1", 1)], column_break=False),
        song_block("Lorem C", []),
    ]
    return outline_of(blocks)


class TestEditBlocks:
    """Tests of the edit of fixes a and b."""

    def test_a_block_that_is_already_marked_is_not_edited_again(self) -> None:
        """When a block's index is in ``marked``, _edit_blocks should leave the block alone.

        Function under test: :func:`songsheets.fit.passes._edit_blocks`
        """
        # Arrange
        outline = outline_of(
            [
                date_block(),
                song_block("Lorem A", [("Verse 1", 1)]),
                song_block("Lorem B", [("Verse 1", 1)]),
            ]
        )
        state = _State()
        marked = {1}
        edited_names: list[str] = []

        def edit(block: OutlineBlock) -> OutlineBlock | None:
            edited_names.append(block.name)
            return without_edge_blanks(block)

        # Act
        result = _edit_blocks(
            outline,
            [1, 2],
            kind=BlockKind.SONG,
            edit=edit,
            note="trimmed {name}",
            marked=marked,
            key=(0, 0),
            state=state,
        )

        # Assert
        assert result is not None
        assert edited_names == ["Lorem B"]
        assert result.blocks[1] == outline.blocks[1]
        assert result.blocks[2] != outline.blocks[2]
        assert marked == {1, 2}
        assert state.notes == ["trimmed Lorem B"]

    def test_a_group_whose_blocks_are_all_marked_is_not_changed(self) -> None:
        """When every block is marked, _edit_blocks should return None and note nothing.

        Function under test: :func:`songsheets.fit.passes._edit_blocks`
        """
        # Arrange
        outline = outline_of([date_block(), song_block("Lorem A", [("Verse 1", 1)])])
        state = _State()

        # Act
        result = _edit_blocks(
            outline,
            [1],
            kind=BlockKind.SONG,
            edit=without_edge_blanks,
            note="trimmed {name}",
            marked={1},
            key=(0, 0),
            state=state,
        )

        # Assert
        assert result is None
        assert state.notes == []
        assert state.saved == {}

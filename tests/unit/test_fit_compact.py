"""Tests of the compact layout of the chords file: the column planner's use in the passes.

The columns here are laid out by height (``SimMeasure(points=...)``), as the planner predicts.
A row of 12 pt text is 13.788 pt, so a song of one section with one pair (title, authors,
blank, label, chords, words, blank, CCLI) is 94.2 pt and 8 pt more after its paragraph.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from unittest import mock

from songsheets.compose.model import Outline, OutlineBlock
from songsheets.docx_io import Document, Line, Run
from songsheets.fit import passes as passes_module
from songsheets.fit.columns import own_breaks, read_back
from songsheets.fit.landing import Landing, Measured, Row, measured
from songsheets.fit.passes import (
    COMPACT_RENDERS,
    FIRST_PASS_RENDERS,
    Fitted,
    _airy,
    _compact,
    _first_pass,
    _Meter,
    _State,
    _with_air,
    _with_song_breaks,
    _wrap_notes,
    fit_chords,
    parted_pairs,
)
from tests.fit_helpers import (
    SimMeasure,
    date_block,
    outline_of,
    section_block,
    simulate,
    song_block,
)

_NO_LAYOUT = "no column layout saves a page: the page count stayed at {pages}"
_COMPACTED = "compacted the columns: {before} pages to {after}"
_MOVED = "the last page's one column was moved to the right"
_LOREM = "Lorem ipsum dolor."


def _song(name: str, *, column_break: bool = True) -> OutlineBlock:
    """Return a song of one section with one pair: 94.2 pt, then 8 pt of space after."""
    return song_block(name, [("Verse 1", 1)], column_break=column_break)


def _long_song(name: str) -> OutlineBlock:
    """Return a song of two sections (``Verse 1`` and ``Chorus``) with one pair each."""
    return song_block(name, [("Verse 1", 1), ("Chorus", 1)])


class _Lying(SimMeasure):
    """A simulated renderer whose columns are shorter than it says they are."""

    def __init__(self, claimed: float, real: float) -> None:
        """Report columns ``claimed`` points tall, and lay the text out in ``real`` points."""
        super().__init__(points=claimed)
        self.real = real

    def __call__(self, document: Document) -> Measured:
        """Draw ``document`` in the real column height and report the claimed one."""
        self.calls += 1
        found = measured(document, simulate(document, points=self.real, width=self.width))
        return replace(found, column_height=round((self.points or 0) * 1000))


def _fit(blocks: list[OutlineBlock], points: float) -> tuple[Fitted, SimMeasure, Outline]:
    """Run fit_chords on ``blocks`` in columns of ``points``; return it, the renderer, the file."""
    outline = outline_of(blocks)
    measure = SimMeasure(points=points)
    return fit_chords(outline, measure), measure, outline


def _breaks(document: Document) -> list[int]:
    """Return the index of every paragraph that has a column break before it."""
    return [n for n, paragraph in enumerate(document.paragraphs) if paragraph.column_break_before]


def _texts(document: Document, number: int) -> list[str]:
    """Return the text of every line of paragraph ``number``."""
    return ["".join(run.text for run in line.runs) for line in document.paragraphs[number].lines]


def _where(document: Document, measure: SimMeasure) -> list[tuple[int, int] | None]:
    """Return the page and column each paragraph's first line is in; None for a blank one."""
    found = measure(document)
    return [
        (landing.first.page, landing.first.column)
        if (landing := found.landings.get((number, 0))) is not None
        else None
        for number in range(len(document.paragraphs))
    ]


def _blank_paragraphs(document: Document) -> list[int]:
    """Return the paragraphs that are one blank line with no space after (section 5's lines)."""
    return [
        n
        for n, p in enumerate(document.paragraphs)
        if len(p.lines) == 1 and not p.lines[0].runs and p.spacing_after == 0
    ]


def _roomy(
    blocks: list[OutlineBlock], measure: SimMeasure, clock: Callable[[], float] = lambda: 0.0
) -> tuple[Outline, Measured, _Meter, _State]:
    """Run the first pass on ``blocks`` with a break before each song but the first.

    Return the layout, its measurement, the meter (with no render allowed) and the state.
    """
    meter = _Meter(measure, clock)
    meter.allow(FIRST_PASS_RENDERS)
    state = _State()
    outline, found = _first_pass(_with_song_breaks(outline_of(blocks)), meter, state, stanzas=False)
    return outline, found, meter, state


def _three_songs() -> list[OutlineBlock]:
    """Return the date, ``Lorem A`` (no break), a song of two sections, and ``Lorem C``.

    The songs are 94.2, 143.7 and 94.2 pt. The first pass puts the date and A in a column
    (116 pt), B in the next and C in the one after: 2 pages when the columns are 120 pt or
    more and B fits in one.
    """
    return [
        date_block(),
        _song("Lorem A", column_break=False),
        _long_song("Lorem B"),
        _song("Lorem C"),
    ]


class TestCompactedLayout:
    """Tests of which layout fit_chords gives when the planner saves a page."""

    def test_a_song_starts_under_the_item_before_it_when_that_saves_a_page(self) -> None:
        """When a song fits under the one before and saves a page, fit_chords should put it there.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 252 pt: the date and A are 116 pt; B (143.7 pt) does not fit under them;
        # C (94.2 pt) fits under B: 143.7 + 8 + 94.2 = 245.9. 3 columns, 2 pages, become 2, 1.
        blocks = _three_songs()

        # Act
        fitted, measure, _ = _fit(blocks, 252)

        # Assert
        assert fitted.notes == (
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        assert _breaks(fitted.document) == [2]
        assert _where(fitted.document, measure) == [(1, 0), (1, 0), (1, 1), (1, 1)]
        assert measure(fitted.document).page_count == 1
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_the_first_song_goes_under_the_date_when_that_saves_a_page(self) -> None:
        """When the second song fits under the first, fit_chords should say so and keep the third.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 270 pt: the date, A and B (116 + 8 + 143.7 = 267.7) are one column.
        blocks = _three_songs()

        # Act
        fitted, measure, _ = _fit(blocks, 270)

        # Assert
        assert fitted.notes == (
            "Lorem B starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        assert _breaks(fitted.document) == [3]
        assert _where(fitted.document, measure) == [(1, 0), (1, 0), (1, 0), (1, 1)]

    def test_a_song_that_crosses_a_columns_end_is_divided_before_a_label(self) -> None:
        """When a song under another crosses a column's end, fit_chords should divide it at a label.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 210 pt: the date and A are 116 pt, so B's first section (87.3 pt) fits
        # under them (203 pt) and its second does not: B is divided before ``Chorus``, whose
        # section starts the next column, and C follows it there (87.3 + 8 + 94.2 = 189.5).
        blocks = _three_songs()

        # Act
        fitted, measure, _ = _fit(blocks, 210)

        # Assert
        assert fitted.notes == (
            "Lorem B starts under the item before it",
            "divided Lorem B before Chorus",
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        # The date, A, B's first part, then B's second part and C.
        assert _breaks(fitted.document) == [3]
        assert _where(fitted.document, measure) == [(1, 0), (1, 0), (1, 0), (1, 1), (1, 1)]
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_the_blank_line_above_the_label_a_song_is_divided_at_is_dropped(self) -> None:
        """When a song is divided before a label, the blank line above the label should go.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = _three_songs()
        whole = _texts(outline_of(blocks).document(), 2)

        # Act
        fitted, _, _ = _fit(blocks, 210)

        # Assert
        first, second = _texts(fitted.document, 2), _texts(fitted.document, 3)
        assert whole == [*first, "", *second]
        assert first[-1] == "lorem ipsum dolor"
        assert second[0] == "Chorus"

    def test_a_pair_at_a_columns_foot_is_divided_before_its_chord_line(self) -> None:
        """When a pair does not fit at a column's foot, fit_chords should divide before its chords.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # B has one section of three pairs, so no label to divide at but the first. Columns
        # of 206 pt: its first two pairs fit under the date and A, the third does not.
        blocks = [
            date_block(),
            _song("Lorem A", column_break=False),
            song_block("Lorem B", [("Verse 1", 3)]),
            _song("Lorem C"),
        ]

        # Act
        fitted, measure, _ = _fit(blocks, 206)

        # Assert
        assert fitted.notes == (
            "Lorem B starts under the item before it",
            "divided Lorem B inside a section, before a chord line",
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        assert _texts(fitted.document, 3)[0] == "G    C"
        assert not parted_pairs(fitted.document, measure(fitted.document))

    def test_no_height_of_the_column_parts_a_pair_or_breaks_a_never(self) -> None:
        """When the column's height changes, fit_chords should never leave a parted pair.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [
            date_block(),
            _song("Lorem A", column_break=False),
            song_block("Lorem B", [("Verse 1", 3), ("Chorus", 2)]),
            _song("Lorem C"),
            _long_song("Lorem D"),
        ]
        outline = outline_of(blocks)

        # Act & Assert
        for points in range(100, 330, 7):
            measure = SimMeasure(points=points)
            fitted = fit_chords(outline, measure)
            drawn = measure(fitted.document)
            _, sound = read_back(
                _rebuilt(outline, fitted.document),
                drawn,
                whole_songs=False,
                own=own_breaks(outline),
            )
            assert not parted_pairs(fitted.document, drawn), points
            assert sound, points


def _rebuilt(outline: Outline, document: Document) -> Outline:
    """Return ``outline`` with its blocks holding the paragraphs ``document`` has now.

    A block starts at the paragraph whose first text is the one its own first paragraph has,
    and a divided block's later paragraphs follow it, until the next block starts.
    """
    starts = {
        "".join(run.text for run in block.paragraphs[0].lines[0].runs): index
        for index, block in enumerate(outline.blocks)
    }
    owned: list[list[object]] = [[] for _ in outline.blocks]
    owner = 0
    for paragraph in document.paragraphs:
        first = "".join(run.text for run in paragraph.lines[0].runs)
        owner = starts.get(first, owner) if first else owner
        owned[owner].append(paragraph)
    blocks = tuple(
        replace(block, paragraphs=tuple(paragraphs))  # type: ignore[arg-type]
        for block, paragraphs in zip(outline.blocks, owned, strict=True)
    )
    return replace(outline, blocks=blocks)


class TestChecking:
    """Tests of the drawing that checks a plan (spec section 4, "Checking")."""

    def test_a_plan_that_the_drawing_confirms_costs_one_drawing(self) -> None:
        """When the first plan is drawn as planned, _compact should use it after one render.

        Function under test: :func:`songsheets.fit.passes._compact`
        """
        # Arrange
        measure = SimMeasure(points=252)
        outline, found, meter, state = _roomy(_three_songs(), measure)
        meter.allow(COMPACT_RENDERS)

        # Act
        result, result_measured = _compact(outline, found, meter, state, whole_songs=False)

        # Assert
        assert (found.page_count, result_measured.page_count) == (2, 1)
        assert meter.renders - 1 == 1
        assert state.notes == [
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        ]
        assert result != outline

    def test_a_renderer_whose_columns_are_shorter_than_planned_makes_a_second_try(self) -> None:
        """When the first plan is drawn too long, _compact should plan again for a shorter column.

        Function under test: :func:`songsheets.fit.passes._compact`
        """
        # Arrange
        # The renderer says 252 pt and draws 245: B and C under each other (245.9 pt) are
        # planned for 250 pt and do not fit; the plan for 244 pt divides B at its label.
        measure = _Lying(252, 245)
        outline, found, meter, state = _roomy(_three_songs(), measure)
        meter.allow(COMPACT_RENDERS)
        used = meter.renders

        # Act
        _, result_measured = _compact(outline, found, meter, state, whole_songs=False)

        # Assert
        assert result_measured.page_count == 1
        assert meter.renders - used == 2
        assert state.notes == [
            "Lorem B starts under the item before it",
            "divided Lorem B before Chorus",
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        ]

    def test_three_misses_keep_the_roomy_layout(self) -> None:
        """When no plan is drawn as planned, _compact should keep the roomy layout and say so.

        Function under test: :func:`songsheets.fit.passes._compact`
        """
        # Arrange
        # The renderer says 252 pt and draws 150: the plans for 250, 244 and 238 are all
        # drawn too long; then the trims are tried, each with the same result.
        measure = _Lying(252, 150)
        outline, found, meter, state = _roomy(_three_songs(), measure)
        meter.allow(COMPACT_RENDERS)

        # Act
        result, result_measured = _compact(outline, found, meter, state, whole_songs=False)

        # Assert
        assert (result, result_measured) == (outline, found)
        assert state.notes == [_NO_LAYOUT.format(pages=2)]
        assert meter.renders - 1 == 7

    def test_the_bound_keeps_the_roomy_layout(self) -> None:
        """When the render bound is reached in the planner, _compact should keep the roomy layout.

        Function under test: :func:`songsheets.fit.passes._compact`
        """
        # Arrange
        measure = _Lying(252, 150)
        outline, found, meter, state = _roomy(_three_songs(), measure)
        used = meter.renders
        meter.allow(2)

        # Act
        result, result_measured = _compact(outline, found, meter, state, whole_songs=False)

        # Assert
        assert (result, result_measured) == (outline, found)
        assert meter.renders - used == 2
        assert state.notes == ["column fitting stopped after 3 renders; check the layout"]

    def test_the_time_limit_keeps_the_roomy_layout(self) -> None:
        """When the time limit is reached in the planner, _compact should keep the roomy layout.

        Function under test: :func:`songsheets.fit.passes._compact`
        """
        # Arrange
        # The clock reads 0 for the start and the render of the first pass, then 400 s.
        measure = SimMeasure(points=252)
        reads = itertools.count()
        clock: Callable[[], float] = lambda: 0.0 if next(reads) <= 1 else 400.0  # noqa: E731
        outline, found, meter, state = _roomy(_three_songs(), measure, clock)
        meter.allow(COMPACT_RENDERS)
        used = meter.renders

        # Act
        result, result_measured = _compact(outline, found, meter, state, whole_songs=False)

        # Assert
        assert (result, result_measured) == (outline, found)
        assert meter.renders == used
        assert state.notes == ["column fitting stopped after 400 seconds; check the layout"]


class TestAiry:
    """Tests of the choice of blank lines on odd drawings."""

    def test_a_column_that_holds_only_the_rest_of_a_line_is_left_alone(self) -> None:
        """When a line runs through a whole column, _airy should pass that column over.

        Function under test: :func:`songsheets.fit.passes._airy`
        """
        # Arrange
        outline = outline_of([date_block(), section_block("CTW", text=[_LOREM])])
        long = Landing((Row(1, 0, 20_000), Row(1, 1, 90_000), Row(2, 0, 10_000)))
        landings = {(0, 0): Landing((Row(1, 0, 10_000),)), (1, 0): long}
        drawn = Measured(2, landings, 2, 0, 100_000)

        # Act
        result = _airy(outline, drawn, set())

        # Assert
        assert result == (outline, 0)


class TestTrims:
    """Tests of the trims the planner uses (spec section 4, "With trims")."""

    def test_no_trim_is_made_when_the_plan_needs_none(self) -> None:
        """When the plan saves a page without trims, fit_chords should report none.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = _three_songs()

        # Act
        fitted, _, _ = _fit(blocks, 210)

        # Assert
        assert not any(note.startswith("removed") for note in fitted.notes)

    def test_the_first_trim_that_saves_a_page_is_the_only_one_made(self) -> None:
        """When one song's trim is enough, fit_chords should trim that song and no other.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 192 pt: B's divided part under A is 87.3 pt and 116 + 87.3 = 203 does not
        # fit; with A's edge blank lines gone (the 8 pt blank line above the title) it does.
        blocks = _three_songs()

        # Act
        fitted, _, outline = _fit(blocks, 192)

        # Assert
        assert fitted.notes == (
            "removed the blank lines at the edges of Lorem A",
            "Lorem B starts under the item before it",
            "divided Lorem B before Chorus",
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        assert _texts(fitted.document, 1) != _texts(outline.document(), 1)
        assert _texts(fitted.document, 2)[0] == _texts(outline.document(), 2)[0]
        assert _breaks(fitted.document) == [3]

    def test_the_songs_are_trimmed_in_file_order_until_a_page_is_saved(self) -> None:
        """When two trims are needed, fit_chords should make those of the first two songs.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 186 pt: A and B both lose their edge blank lines; C keeps them.
        blocks = _three_songs()

        # Act
        fitted, _, _ = _fit(blocks, 186)

        # Assert
        assert fitted.notes == (
            "removed the blank lines at the edges of Lorem A",
            "removed the blank lines at the edges of Lorem B",
            "Lorem B starts under the item before it",
            "divided Lorem B before Chorus",
            "Lorem C starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )

    def test_a_run_of_trims_that_fails_its_check_is_followed_by_a_longer_one(self) -> None:
        """When the first run of trims fails its check, fit_chords should trim one item more.

        Function under test: :func:`songsheets.fit.passes._trimmed_plan`
        """
        # Arrange
        # Columns of 192 pt, where trimming A alone would do. The first call plans without
        # trims; the second, with A trimmed, is made to fail.
        original = passes_module._planned
        calls = itertools.count(1)

        def planned(*args: Any, **options: Any) -> Any:
            return None if next(calls) == 2 else original(*args, **options)

        # Act
        with mock.patch.object(passes_module, "_planned", planned):
            fitted, _, _ = _fit(_three_songs(), 192)

        # Assert
        assert fitted.notes[:2] == (
            "removed the blank lines at the edges of Lorem A",
            "removed the blank lines at the edges of Lorem B",
        )
        assert fitted.notes[-1] == _COMPACTED.format(before=2, after=1)

    def test_the_sections_are_trimmed_before_the_songs(self) -> None:
        """When sections and songs can be trimmed, fit_chords should trim the sections first.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 184 pt: the reading's two trims come first, then songs A and B in order.
        blocks = [
            date_block(),
            section_block("CTW", text=[_LOREM] * 2),
            _song("Lorem A"),
            _song("Lorem B"),
            _song("Lorem C"),
        ]

        # Act
        fitted, _, _ = _fit(blocks, 184)

        # Assert
        assert fitted.notes == (
            "ran the reading together: CTW",
            "started the text on the heading's line: CTW",
            "removed the blank lines at the edges of Lorem A",
            "removed the blank lines at the edges of Lorem B",
            "Lorem A starts under the item before it",
            "Lorem C starts under the item before it",
            "added 2 blank lines above songs that start under an item",
            _COMPACTED.format(before=2, after=1),
        )


class TestBlankLines:
    """Tests of the blank lines above songs that start under an item (spec section 5)."""

    @staticmethod
    def _blocks() -> list[OutlineBlock]:
        """Return the date, a reading of two lines and three songs, each with a break."""
        return [
            date_block(),
            section_block("CTW", text=[_LOREM] * 2),
            _song("Lorem A"),
            _song("Lorem B"),
            _song("Lorem C"),
        ]

    def test_a_blank_line_goes_in_front_of_each_item_from_the_song_upward(self) -> None:
        """When the column has room for two lines, fit_chords should add them from the song up.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 301 pt: the date, CTW, A and B are one column; A is the only song that
        # starts under an item that is not a song.

        # Act
        fitted, _, _ = _fit(self._blocks(), 301)

        # Assert
        assert fitted.notes == (
            "Lorem A starts under the item before it",
            "Lorem B starts under the item before it",
            "added 2 blank lines above songs that start under an item",
            _COMPACTED.format(before=2, after=1),
        )
        # The paragraphs: the date, a blank line, CTW, a blank line, A, B, C. The date, the
        # column's first item, gets none.
        assert _blank_paragraphs(fitted.document) == [1, 3]
        assert _texts(fitted.document, 2)[0].startswith("CTW:")
        assert _texts(fitted.document, 4)[0] == "Lorem A"

    def test_only_as_many_blank_lines_as_fit_are_added(self) -> None:
        """When the column has room for one line, fit_chords should add one, in front of the song.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 286 pt: room for one 13.8 pt line, not for two.

        # Act
        fitted, _, _ = _fit(self._blocks(), 286)

        # Assert
        assert fitted.notes == (
            "Lorem A starts under the item before it",
            "Lorem B starts under the item before it",
            "added 1 blank line above songs that start under an item",
            _COMPACTED.format(before=2, after=1),
        )
        assert _blank_paragraphs(fitted.document) == [2]
        assert _texts(fitted.document, 3)[0] == "Lorem A"

    def test_no_blank_line_is_added_when_the_column_has_no_room(self) -> None:
        """When the column is full, fit_chords should add no blank line.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 271 pt: the first column holds 267 pt; one more line does not fit.

        # Act
        fitted, _, _ = _fit(self._blocks(), 271)

        # Assert
        assert fitted.notes == (
            "Lorem A starts under the item before it",
            "Lorem B starts under the item before it",
            _COMPACTED.format(before=2, after=1),
        )
        assert _blank_paragraphs(fitted.document) == []

    def test_a_song_that_had_no_break_gets_no_blank_line(self) -> None:
        """When the first song never had a break, fit_chords should leave it as it was.

        Function under test: :func:`songsheets.fit.passes._airy`
        """
        # Arrange
        measure = SimMeasure(points=301)
        outline = outline_of(
            [
                date_block(),
                section_block("CTW", text=[_LOREM] * 2),
                _song("Lorem A", column_break=False),
                _song("Lorem B"),
                _song("Lorem C"),
            ]
        )
        found = measure(outline.document())

        # Act
        airy, count = _airy(outline, found, broken=set())

        # Assert
        assert count == 0
        assert airy == outline

    def test_the_blank_lines_are_taken_out_when_a_column_start_moves(self) -> None:
        """When the drawing with the lines starts a column elsewhere, they should be taken out.

        Function under test: :func:`songsheets.fit.passes._with_air`
        """
        # Arrange
        # The layout of 301 pt columns has two lines to add. The drawing that checks them is
        # made in columns 30 pt shorter than the ones the room was counted for, so the lines
        # push the text over a column start.
        measure = SimMeasure(points=301)
        outline, found, meter, state = _roomy(self._blocks(), measure)
        meter.allow(COMPACT_RENDERS)
        compacted, drawn, _ = _compact_without_air(outline, found, meter, state)
        broken = {2, 3, 4}
        short = _Meter(_Lying(301, 271), lambda: 0.0)
        short.allow(1)
        notes: list[str] = []

        # Act
        result, result_measured = _with_air(compacted, drawn, broken, short, notes)

        # Assert
        assert notes == []
        assert result == compacted
        assert result_measured == drawn

    def test_the_blank_lines_are_kept_when_the_columns_start_where_they_did(self) -> None:
        """When the drawing with the lines starts every column where it did, they should stay.

        Function under test: :func:`songsheets.fit.passes._with_air`
        """
        # Arrange
        measure = SimMeasure(points=301)
        outline, found, meter, state = _roomy(self._blocks(), measure)
        meter.allow(COMPACT_RENDERS)
        compacted, drawn, _ = _compact_without_air(outline, found, meter, state)
        broken = {2, 3, 4}
        again = _Meter(measure, lambda: 0.0)
        again.allow(1)
        notes: list[str] = []

        # Act
        result, result_measured = _with_air(compacted, drawn, broken, again, notes)

        # Assert
        assert notes == ["added 2 blank lines above songs that start under an item"]
        assert _blank_paragraphs(result.document()) == [1, 3]
        assert result_measured.page_count == drawn.page_count


def _compact_without_air(
    outline: Outline, found: Measured, meter: _Meter, state: _State
) -> tuple[Outline, Measured, list[str]]:
    """Return the compact layout of a file, drawn, with the blank lines of section 5 left out."""
    with mock.patch.object(
        passes_module, "_with_air", lambda layout, drawn, *args, **kwargs: (layout, drawn)
    ):
        result, drawn = _compact(outline, found, meter, state, whole_songs=False)
    return result, drawn, list(state.notes)


class TestFirstPassSplitReading:
    """Tests of a reading that would split across two columns (spec section 6)."""

    @staticmethod
    def _first(blocks: list[OutlineBlock], points: float) -> tuple[_State, Measured, int]:
        """Run the first pass with columns of ``points``; return its state, drawing and renders."""
        measure = SimMeasure(points=points)
        _, found, meter, state = _roomy(blocks, measure)
        return state, found, meter.renders

    def test_a_reading_that_would_split_moves_to_the_top_of_a_column(self) -> None:
        """When a reading crosses a column's end and fits in one, the first pass should move it.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Columns of 140 pt: the date (21.8 pt) and ``Pre`` (a heading and 8 lines, 134 pt)
        # run over; on its own ``Pre`` fits. ``Lorem A`` follows it and then runs over too.
        blocks = [
            date_block(),
            section_block("Pre", text=[_LOREM] * 8),
            _song("Lorem A", column_break=False),
            _song("Lorem B"),
        ]

        # Act
        state, _, renders = self._first(blocks, 140)

        # Assert
        assert state.notes == [
            "moved Pre to the next column",
            "moved Lorem A to the next column",
        ]
        assert renders == 3

    def test_a_move_that_adds_a_page_is_taken_out_and_the_old_fix_goes_on(self) -> None:
        """When the move adds a page, the first pass should keep the old layout and its note.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Columns of 150 pt: ``Pre`` (a heading and 9 lines, 145.9 pt) runs over by two lines
        # and ``Post`` fits after them in the second column: 1 page. With ``Pre`` at the top of
        # the second column ``Post`` goes to a third: 2 pages.
        blocks = [
            date_block(),
            section_block("Pre", text=[_LOREM] * 9),
            section_block("Post", text=[_LOREM] * 2),
        ]

        # Act
        state, found, renders = self._first(blocks, 150)

        # Assert
        assert state.notes == ["Pre runs on into the next column; check the layout"]
        assert found.page_count == 1
        assert renders == 2

    def test_a_reading_taller_than_a_column_is_not_moved_or_drawn(self) -> None:
        """When a reading is taller than a column, the first pass should not draw it moved.

        Function under test: :func:`songsheets.fit.passes._first_pass`
        """
        # Arrange
        # Columns of 150 pt: ``Pre`` (a heading and 12 lines) is 187 pt.
        blocks = [
            date_block(),
            section_block("Pre", text=[_LOREM] * 12),
            _song("Lorem A", column_break=False),
        ]

        # Act
        state, _, renders = self._first(blocks, 150)

        # Assert
        # One drawing for the file and one with the song moved; none with ``Pre`` moved.
        assert state.notes == [
            "moved Lorem A to the next column",
            "Pre runs on into the next column; check the layout",
        ]
        assert renders == 2


class TestReports:
    """Tests of the notes of the compact pass (spec section 4, "What is reported")."""

    def test_the_notes_come_in_the_order_of_the_spec(self) -> None:
        """When a layout is compacted, fit_chords should report trims, songs, lines, then the page.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [
            date_block(),
            section_block("CTW", text=[_LOREM] * 2),
            _song("Lorem A"),
            _song("Lorem B"),
            _song("Lorem C"),
        ]

        # Act
        fitted, _, _ = _fit(blocks, 169)

        # Assert
        assert fitted.notes == (
            "ran the reading together: CTW",
            "started the text on the heading's line: CTW",
            "removed the blank lines at the edges of Lorem A",
            "removed the blank lines at the edges of Lorem B",
            "removed the blank lines at the edges of Lorem C",
            "Lorem A starts under the item before it",
            "Lorem C starts under the item before it",
            "added 2 blank lines above songs that start under an item",
            _COMPACTED.format(before=2, after=1),
        )

    def test_when_no_page_is_saved_the_roomy_notes_stay_and_one_is_added(self) -> None:
        """When no layout saves a page, fit_chords should keep the first pass's notes and add one.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        # Columns of 120 pt: the date and A are 116 pt, B (143.7 pt) is longer than a column
        # and is divided before ``Chorus``; no layout does better than 2 pages.
        blocks = _three_songs()

        # Act
        fitted, _, _ = _fit(blocks, 120)

        # Assert
        assert fitted.notes == (
            "divided Lorem B before Chorus",
            _NO_LAYOUT.format(pages=2),
        )

    def test_a_first_pass_stopped_by_its_bound_adds_no_note_of_the_compact_pass(self) -> None:
        """When the first pass stopped at its bound, fit_chords should not run the planner.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        measure = SimMeasure(points=252)

        # Act
        with mock.patch.object(passes_module, "FIRST_PASS_RENDERS", 1):
            fitted = fit_chords(outline_of(_long_blocks()), measure)

        # Assert
        assert fitted.notes[0] == "column fitting stopped after 1 renders; check the layout"
        assert not any(note.startswith(("no column layout", "compacted")) for note in fitted.notes)

    def test_a_file_of_one_page_gets_no_note_of_the_compact_pass(self) -> None:
        """When the file has one page, fit_chords should say nothing about columns.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [date_block(), _song("Lorem A", column_break=False)]

        # Act
        fitted, measure, _ = _fit(blocks, 252)

        # Assert
        assert fitted.notes == ()
        assert measure.calls == 1


def _long_blocks() -> list[OutlineBlock]:
    """Return a file whose first pass wants more than one render at 252 pt."""
    return [
        date_block(),
        section_block("CTW", text=[_LOREM] * 25),
        _song("Lorem A", column_break=False),
        _song("Lorem B"),
    ]


def _cue_line(text: str) -> Line:
    """Return a line with only a cue: bold and italic."""
    return Line((Run(text, 12.0, bold=True, italic=True),), 12.0)


def _wrapping_song() -> OutlineBlock:
    """Return a song with a long road map line, a long cue at a label and a long cue line.

    Each of the three is more than 60 characters, so it takes two rows of the simulated
    renderer.
    """
    whole = song_block("Lorem W", [("Verse 1", 1), ("Chorus", 1)])
    lines = list(whole.paragraphs[0].lines)
    road = Line(
        (Run("Verse 1, Chorus, Verse 1, Chorus, Verse 1, Chorus, Verse 1, Chorus, Verse 1", 10.0),),
        10.0,
    )
    chorus = next(n for n, line in enumerate(lines) if line.runs and line.runs[0].text == "Chorus")
    lines[chorus] = Line(
        (
            Run("Chorus", 12.0, bold=True),
            Run(
                " (Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do)",
                12.0,
                italic=True,
            ),
        ),
        12.0,
    )
    lines.insert(
        chorus + 1, _cue_line("Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do")
    )
    lines.insert(3, road)
    paragraph = replace(whole.paragraphs[0], lines=tuple(lines))
    return replace(whole, paragraphs=(paragraph,))


class TestLinesThatWrap:
    """Tests of the notes on lines that take two rows or more (spec section 7)."""

    def test_each_kind_of_line_is_named_without_its_words(self) -> None:
        """When the planner ran and three lines wrap, fit_chords should name each of them.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [date_block(), _wrapping_song(), _song("Lorem B"), _song("Lorem C")]

        # Act
        fitted, _, _ = _fit(blocks, 400)

        # Assert
        assert fitted.notes[-4:] == (
            _COMPACTED.format(before=2, after=1),
            "Lorem W: the road map line takes 2 lines; shorter words would save space",
            "Lorem W: the cue at Chorus takes 2 lines; shorter words would save space",
            "Lorem W: a cue line takes 2 lines; shorter words would save space",
        )

    def test_the_lines_are_named_when_no_layout_saves_a_page_too(self) -> None:
        """When no page is saved, fit_chords should still name the lines that wrap, last.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [date_block(), _wrapping_song(), _song("Lorem B")]

        # Act
        fitted, _, _ = _fit(blocks, 150)

        # Assert
        assert fitted.notes[-4:] == (
            _NO_LAYOUT.format(pages=2),
            "Lorem W: the road map line takes 2 lines; shorter words would save space",
            "Lorem W: the cue at Chorus takes 2 lines; shorter words would save space",
            "Lorem W: a cue line takes 2 lines; shorter words would save space",
        )

    def test_an_authors_line_that_wraps_is_not_named(self) -> None:
        """When a song's title or authors line wraps, _wrap_notes should not name it.

        Function under test: :func:`songsheets.fit.passes._wrap_notes`
        """
        # Arrange
        outline = outline_of([_song("Lorem A")])
        rows = {(0, (0, 0)): 2, (0, (0, 1)): 2}

        # Act
        notes = _wrap_notes(outline, rows)

        # Assert
        assert notes == []

    def test_a_file_of_one_page_names_no_line(self) -> None:
        """When the file has one page, the planner does not run and no line is named.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [date_block(), _wrapping_song()]

        # Act
        fitted, _, _ = _fit(blocks, 600)

        # Assert
        assert fitted.notes == ()


class TestLoneLastColumn:
    """Tests of the lone last column after the planner (spec section 9)."""

    def test_a_song_alone_on_the_last_page_is_moved_right_after_compacting(self) -> None:
        """When the compact layout ends with one column on the last page, it should move right.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange
        blocks = [
            date_block(),
            _song("Lorem 0", column_break=False),
            song_block("Lorem 1", [("Verse 1", 2), ("Chorus", 2)]),
            song_block("Lorem 2", [("Verse 1", 2), ("Chorus", 2)]),
            song_block("Lorem 3", [("Verse 1", 2), ("Chorus", 2)]),
            _song("Lorem 4"),
        ]

        # Act
        fitted, measure, _ = _fit(blocks, 110)

        # Assert
        assert fitted.notes == (
            "divided Lorem 1 before Chorus",
            "divided Lorem 2 before Chorus",
            "divided Lorem 3 before Chorus",
            _COMPACTED.format(before=6, after=5),
            _MOVED,
        )
        last = len(fitted.document.paragraphs) - 1
        assert _where(fitted.document, measure)[last] == (5, 1)

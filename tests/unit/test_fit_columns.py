"""Tests of the column planner (compaction spec sections 2 to 4)."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

from songsheets.compose.model import BlockKind, Outline, OutlineBlock
from songsheets.docx_io import Line, Paragraph, Run
from songsheets.fit.columns import (
    ColumnPlan,
    ColumnStart,
    Harm,
    Place,
    Strip,
    laid_out,
    own_breaks,
    plan_columns,
    read_back,
    strips,
)
from songsheets.fit.steps import divided
from tests.fit_helpers import (
    SimMeasure,
    date_block,
    lyrics_song_block,
    outline_of,
    reading_block,
    section_block,
    song_block,
)

HEIGHT = 200_000
"""A column's height in millipoints (200 pt) for most tests."""
COLUMNS = 2
_LETTERS = {
    None: ".",
    Place.ITEM: "I",
    Place.LABEL: "L",
    Place.INSIDE: "i",
    Place.RUN_ON: "r",
}
_VERSE = [("Verse 1", 1), ("Chorus", 1)]


def _song(*sections: tuple[str, int]) -> OutlineBlock:
    """Return a chart with no column break before it."""
    return song_block("Lorem", list(sections), column_break=False)


def _reading(lines: int = 3) -> OutlineBlock:
    """Return a short service section of ``lines`` lines of text."""
    return section_block("Lorem", text=("lorem",) * lines)


def _line(text: str, *, bold: bool = False, italic: bool = False, size: float = 12.0) -> Line:
    """Return a line of one run."""
    return Line((Run(text, size, bold=bold, italic=italic),), size)


def _chart(*lines: Line) -> OutlineBlock:
    """Return a chart of one paragraph made of ``lines``."""
    return OutlineBlock(BlockKind.SONG, "Lorem", (Paragraph(tuple(lines), spacing_after=160),))


def _head() -> list[Line]:
    """Return the title, the author line and a spacer."""
    return [
        _line("Lorem", bold=True, size=16.0),
        _line("Lorem Ipsum", italic=True, size=10.0),
        Line((), 7.0),
    ]


def _chords() -> Line:
    """Return a line of chords."""
    return _line("G    C", bold=True)


def _words() -> Line:
    """Return a line of words."""
    return _line("lorem ipsum dolor")


def _label() -> Line:
    """Return a section label."""
    return _line("Chorus", bold=True)


def _cue() -> Line:
    """Return a cue line: bold and italic."""
    return _line("lorem ipsum", bold=True, italic=True)


def _found(
    blocks: Sequence[OutlineBlock],
    height: int = HEIGHT,
    rows: dict[tuple[int, tuple[int, int]], int] | None = None,
    *,
    whole_songs: bool = False,
) -> tuple[Strip, ...]:
    """Return the strips of a file of ``blocks``."""
    return strips(outline_of(blocks), rows or {}, height, whole_songs=whole_songs)


def _marks(found: Sequence[Strip]) -> str:
    """Return one letter for the place of each strip."""
    return "".join(_LETTERS[strip.place] for strip in found)


def _plan(
    blocks: Sequence[OutlineBlock],
    height: int = HEIGHT,
    *,
    limit: int = 2,
    rows: dict[tuple[int, tuple[int, int]], int] | None = None,
    whole_songs: bool = False,
) -> ColumnPlan | None:
    """Return the planner's plan for a file of ``blocks``."""
    return plan_columns(
        outline_of(blocks),
        rows or {},
        height,
        COLUMNS,
        whole_songs=whole_songs,
        limit=limit,
    )


def _forced(*at: int) -> ColumnPlan:
    """Return a plan that puts a column break at each strip of ``at``."""
    return ColumnPlan(tuple(ColumnStart(index, forced=True) for index in at), Harm(), 0)


def _drawn(
    outline: Outline, height: int = HEIGHT, *, own: frozenset[tuple[int, int]] | None = None
) -> tuple[int, Harm, bool]:
    """Draw ``outline`` by height and return its page count, its harm and whether it is sound."""
    found = SimMeasure(points=height / 1000)(outline.document())
    harm, sound = read_back(
        outline,
        found,
        whole_songs=False,
        own=own_breaks(outline) if own is None else own,
    )
    return found.page_count, harm, sound


def _with_breaks(
    blocks: Sequence[OutlineBlock], *at: int, height: int = HEIGHT
) -> tuple[int, Harm, bool]:
    """Lay a file out with a column break at each strip of ``at``, draw it and read it back."""
    outline = outline_of(blocks)
    found = strips(outline, {}, height, whole_songs=False)
    return _drawn(laid_out(outline, found, _forced(*at)), height, own=own_breaks(outline))


def _starts(plan: ColumnPlan) -> tuple[int, ...]:
    """Return the strip index of each start of ``plan``."""
    return tuple(start.strip for start in plan.starts)


def _texts(outline: Outline) -> list[list[str]]:
    """Return the text of every line of every paragraph of the file, block by block."""
    return [
        ["".join(run.text for run in line.runs) for p in block.paragraphs for line in p.lines]
        for block in outline.blocks
    ]


class TestStrips:
    """Tests of :func:`songsheets.fit.columns.strips`."""

    def test_the_first_line_of_each_item_is_an_item_start(self) -> None:
        """When a file has a date, a section and a song, strips should mark each first line.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        blocks = [date_block(), _reading(2), _song(*_VERSE)]

        # Act
        found = _found(blocks)

        # Assert
        firsts = [strip for strip in found if strip.place is Place.ITEM]
        assert [(strip.block, strip.spot) for strip in firsts] == [
            (0, (0, 0)),
            (1, (0, 0)),
            (2, (0, 0)),
        ]

    def test_a_short_reading_has_no_other_start(self) -> None:
        """When a reading fits in a column, strips should allow no start but its first line.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([_reading(5)])

        # Assert
        assert _marks(found) == "I....."
        assert not any(strip.splits for strip in found)

    def test_a_chart_gets_its_places(self) -> None:
        """When a chart has a title, a header and three sections, strips should mark them all.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _song(("Verse 1", 1), ("Chorus", 2), ("Verse 2", 1))

        # Act
        found = _found([block])

        # Assert
        # title, author, spacer, label, pair, spacer | label, pair, pair, spacer | label,
        # pair, spacer, CCLI line
        assert _marks(found) == "I......L..i..L...i"

    def test_the_header_the_first_label_and_the_first_pair_have_no_start(self) -> None:
        """When a chart starts, strips should allow no start before its first pair has ended.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([_song(*_VERSE)])

        # Assert
        assert [strip.place for strip in found[1:6]] == [None] * 5

    def test_a_label_after_the_first_pair_is_a_label_start_and_its_next_line_is_not(self) -> None:
        """When a section follows the first, strips should let a column start at its label only.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([_song(*_VERSE)])

        # Assert
        assert [strip.place for strip in found[7:10]] == [Place.LABEL, None, None]

    def test_a_later_chord_line_is_an_inside_start_and_its_words_are_not(self) -> None:
        """When a section has two pairs, strips should let a column start at the second chords.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        found = _found([_song(("Verse 1", 1), ("Chorus", 2))])

        # Act
        places = [found[index].place for index in (10, 11)]

        # Assert
        assert places == [Place.INSIDE, None]
        assert found[10].leads
        assert not found[11].leads

    def test_only_the_ccli_line_may_be_split(self) -> None:
        """When a chart ends with its CCLI line, strips should let only that line split rows.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([_song(*_VERSE)])

        # Assert
        assert [index for index, strip in enumerate(found) if strip.splits] == [len(found) - 1]
        assert found[-1].place is Place.INSIDE

    def test_a_strip_has_its_height_rows_and_space_after(self) -> None:
        """When a file has a date, strips should give a twelve point row and 8 pt after it.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([date_block()], rows={(0, (0, 0)): 2})

        # Assert
        assert (found[0].height, found[0].rows, found[0].after) == (13_788, 2, 8_000)

    def test_a_blank_line_is_as_tall_as_its_break(self) -> None:
        """When a chart has a 7 pt spacer line, strips should mark it blank and 8.043 pt tall.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange & Act
        found = _found([_song(*_VERSE)])

        # Assert
        assert found[2].blank
        assert found[2].height == 8_043

    def test_a_chart_with_no_label_has_its_first_pair_and_then_inside_starts(self) -> None:
        """When a chart has no section label, strips should treat the first pair as the first.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(*_head(), _chords(), _words(), _chords(), _words())

        # Act
        found = _found([block])

        # Assert
        assert _marks(found) == "I....i."

    def test_a_chart_with_no_chords_counts_its_first_words_for_the_first_pair(self) -> None:
        """When a section has words and no chords, strips should end the opening at the first line.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(*_head(), _label(), _words(), _words(), _words())

        # Act
        found = _found([block])

        # Assert
        assert _marks(found) == "I....ii"

    def test_a_label_with_nothing_under_it_is_a_start_for_its_own_sake(self) -> None:
        """When a label has no words, strips should still let a column start at it.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(*_head(), _line("Verse 1", bold=True), _chords(), _words(), Line((), 7.0))
        block = OutlineBlock(
            BlockKind.SONG,
            "Lorem",
            (
                Paragraph(
                    (
                        *block.paragraphs[0].lines,
                        _label(),
                        Line((), 7.0),
                        _line("Bridge", bold=True),
                        _chords(),
                        _words(),
                    ),
                ),
            ),
        )

        # Act
        found = _found([block])

        # Assert
        assert _marks(found).count("L") == 2

    def test_a_section_of_chord_lines_only_has_an_inside_start_at_its_second_line(self) -> None:
        """When a section has only chord lines, strips should allow a start at the second one.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(
            *_head(),
            _line("Verse 1", bold=True),
            _chords(),
            _words(),
            Line((), 7.0),
            _label(),
            _chords(),
            _chords(),
            _chords(),
        )

        # Act
        found = _found([block])

        # Assert
        assert [strip.place for strip in found[7:]] == [
            Place.LABEL,
            None,
            Place.INSIDE,
            Place.INSIDE,
        ]
        assert not found[-2].leads

    def test_a_label_a_cue_and_a_pair_have_one_start_the_label(self) -> None:
        """When a label has a cue and then a pair, strips should allow no start but the label.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(
            *_head(),
            _line("Verse 1", bold=True),
            _chords(),
            _words(),
            Line((), 7.0),
            _label(),
            _cue(),
            _chords(),
            _words(),
        )

        # Act
        found = _found([block])

        # Assert
        assert [strip.place for strip in found[7:]] == [Place.LABEL, None, None, None]

    def test_a_cue_above_words_is_an_inside_start_and_its_words_are_not(self) -> None:
        """When a cue stands over a line of words, strips should let a column start at the cue.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(*_head(), _chords(), _words(), _cue(), _words())

        # Act
        found = _found([block])

        # Assert
        assert [strip.place for strip in found[-2:]] == [Place.INSIDE, None]
        assert found[-2].leads

    def test_a_repeat_cue_stays_with_the_line_above(self) -> None:
        """When a cue has no words under it, strips should allow no column to start at it.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _chart(*_head(), _chords(), _words(), _chords(), _words(), _cue())

        # Act
        found = _found([block])

        # Assert
        assert found[-1].place is None

    def test_a_chart_that_came_with_its_own_break_is_kept(self) -> None:
        """When a chart has a column break inside, strips should mark that line kept and on top.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = divided(_song(*_VERSE), (0, 7))

        # Act
        found = _found([block])

        # Assert
        assert [strip.kept for strip in found].count(True) == 1
        assert next(strip for strip in found if strip.kept).spot == (1, 0)
        assert found[0].top

    def test_a_break_that_is_not_the_charts_own_is_not_kept(self) -> None:
        """When ``own`` is empty, strips should not mark a break inside a song as the chart's.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        outline = outline_of([divided(_song(*_VERSE), (0, 7))])

        # Act
        found = strips(outline, {}, HEIGHT, whole_songs=False, own=frozenset())

        # Assert
        assert not any(strip.kept for strip in found)

    def test_a_reading_longer_than_a_column_runs_on_after_its_second_line(self) -> None:
        """When a reading is taller than a column, strips should allow starts from its third line.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = _reading(20)

        # Act
        found = _found([block], height=100_000)

        # Assert
        assert _marks(found) == "I.rrrrrrrrrrrrrrrrrrr"
        assert all(strip.splits for strip in found)

    def test_a_song_of_the_lyrics_file_has_one_start_when_it_fits(self) -> None:
        """When a lyrics song fits in a column, strips should allow a start at its title only.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = lyrics_song_block("Lorem", [4, 4], column_break=False)

        # Act
        found = _found([block], whole_songs=True)

        # Assert
        assert set(_marks(found)) == {"I", "."}
        assert _marks(found).count("I") == 1
        assert not found[0].top

    def test_a_lyrics_song_longer_than_a_column_starts_on_top_and_runs_on(self) -> None:
        """When a lyrics song is taller than a column, strips should put it on top and let it run.

        Function under test: :func:`songsheets.fit.columns.strips`
        """
        # Arrange
        block = lyrics_song_block("Lorem", [12, 12], column_break=False)

        # Act
        found = _found([block], height=150_000, whole_songs=True)

        # Assert
        assert found[0].top
        assert found[0].place is Place.ITEM
        assert Place.RUN_ON in {strip.place for strip in found}
        assert Place.INSIDE not in {strip.place for strip in found}


class TestPlanColumnsRules:
    """Tests of each rule of spec section 3 in :func:`songsheets.fit.columns.plan_columns`."""

    def test_fewer_pages_beat_a_song_under_a_song(self) -> None:
        """When three songs take two pages apart and one together, plan_columns should join them.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(*_VERSE), _song(*_VERSE), _song(*_VERSE)]
        tops = _with_breaks(blocks, 12, 24, height=240_000)

        # Act
        plan = _plan(blocks, 240_000)

        # Assert
        assert tops[0] == 2
        assert plan is not None
        assert plan.pages == 1
        assert plan.harm == Harm(under_songs=2, at_labels=1)

    def test_fewer_songs_under_a_song_beat_one_column(self) -> None:
        """When a song fits under another or on its own column, plan_columns should use the column.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [date_block(), _song(*_VERSE), _song(*_VERSE)]
        together = _with_breaks(blocks)

        # Act
        plan = _plan(blocks)

        # Assert
        assert plan is not None
        assert plan.pages == together[0] == 1
        assert together[1].under_songs == 1
        assert plan.harm == Harm(under_items=1)
        assert _starts(plan) == (13,)

    def test_fewer_inside_crossings_beat_a_crossing_at_a_label(self) -> None:
        """When a column can end at a label or inside a section, plan_columns picks the label.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 1), ("Chorus", 2), ("Verse 2", 1))]
        inside = _with_breaks(blocks, 10, height=135_000)

        # Act
        plan = _plan(blocks, 135_000)

        # Assert
        assert inside[0] == 1
        assert inside[1] == Harm(inside=1)
        assert plan is not None
        assert plan.pages == 1
        assert plan.harm == Harm(at_labels=1)
        assert _starts(plan) == (7,)

    def test_a_label_crossing_ranks_above_any_number_of_songs_under_items(self) -> None:
        """When two harms are compared, a label crossing should outweigh songs under items.

        No small file was found where the two trade off, so the order itself is tested.

        Function under test: :class:`songsheets.fit.columns.Harm`
        """
        # Arrange
        harms = [Harm(under_songs=1), Harm(inside=9), Harm(at_labels=9), Harm(under_items=9)]

        # Act
        ranked = sorted([*harms, Harm()])

        # Assert
        assert ranked == [Harm(), *reversed(harms)]

    def test_fewer_songs_under_an_item_beat_fewer_columns(self) -> None:
        """When a song fits under the date or on its own, plan_columns should start it a column.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [date_block(), _song(*_VERSE)]
        under = _with_breaks(blocks)

        # Act
        plan = _plan(blocks)

        # Assert
        assert under == (1, Harm(under_items=1), True)
        assert plan is not None
        assert plan.pages == 1
        assert plan.harm == Harm()
        assert _starts(plan) == (1,)

    def test_fewer_columns_beat_more_when_nothing_else_differs(self) -> None:
        """When two readings fit one column, plan_columns should start no second column.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_reading(3), _reading(3)]
        apart = _with_breaks(blocks, 4)

        # Act
        plan = _plan(blocks)

        # Assert
        assert apart == (1, Harm(), True)
        assert plan is not None
        assert plan.starts == ()
        assert plan.harm == Harm()

    def test_the_fuller_earlier_column_wins_a_tie(self) -> None:
        """When a third reading can follow either of two, plan_columns should fill column one.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_reading(5), _reading(5), _reading(5)]
        later = _with_breaks(blocks, 6)

        # Act
        plan = _plan(blocks)

        # Assert
        assert later == (1, Harm(), True)
        assert plan is not None
        assert plan.harm == Harm()
        assert _starts(plan) == (12,)


class TestPlanColumns:
    """Tests of the rest of :func:`songsheets.fit.columns.plan_columns`."""

    def test_a_pair_at_a_columns_foot_breaks_before_its_label(self) -> None:
        """When a pair does not fit at the foot, plan_columns should break before the label.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 1), ("Chorus", 2), ("Verse 2", 1))]

        # Act
        plan = _plan(blocks, 135_000)

        # Assert
        assert plan is not None
        assert plan.starts == (ColumnStart(7, 0, forced=True),)
        assert plan.harm == Harm(at_labels=1)

    def test_a_pair_at_a_columns_foot_breaks_before_its_chords_when_the_label_costs_a_page(
        self,
    ) -> None:
        """When a break before the label needs another page, plan_columns breaks before the chords.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 1), ("Chorus", 2), ("Verse 2", 1))]
        at_label = _with_breaks(blocks, 7, height=130_000)

        # Act
        plan = _plan(blocks, 130_000)

        # Assert
        assert at_label[0] == 2
        assert plan is not None
        assert plan.pages == 1
        assert plan.starts == (ColumnStart(10, 0, forced=True),)
        assert plan.harm == Harm(inside=1)

    def test_a_sections_first_pair_takes_its_label_along(self) -> None:
        """When a section's first pair does not fit whole, only its label may start the column.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 1), ("Chorus", 1))]
        height = 120_000
        found = _found(blocks, height)

        # Act
        plan = _plan(blocks, height)

        # Assert
        assert sum(strip.height for strip in found[:9]) < height
        assert sum(strip.height for strip in found[:10]) > height
        assert plan is not None
        assert plan.starts == (ColumnStart(7, 0, forced=True),)

    def test_a_blank_line_at_a_columns_end_makes_a_natural_start_at_the_blank(self) -> None:
        """When the blank before the CCLI line does not fit, the next column starts at the blank.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 3))]
        found = _found(blocks, 10**9)
        blank = len(found) - 2
        height = sum(strip.height * strip.rows + strip.after for strip in found[:blank])

        # Act
        plan = _plan(blocks, height)

        # Assert
        assert found[blank].blank
        assert plan is not None
        assert plan.starts == (ColumnStart(blank, 0, forced=False),)
        assert plan.harm == Harm(inside=1)
        assert plan.pages == 1

    def test_a_ccli_line_of_two_rows_may_end_a_column_between_its_rows(self) -> None:
        """When only the first row of the CCLI line fits, the next column starts at its second row.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 1))]
        found = _found(blocks, 10**9)
        last = len(found) - 1
        rows = {(0, found[last].spot): 2}
        height = sum(strip.height * strip.rows + strip.after for strip in found[:last]) + 7_000

        # Act
        plan = _plan(blocks, height, rows=rows)

        # Assert
        assert plan is not None
        assert plan.starts == (ColumnStart(last, 1, forced=False),)
        assert plan.harm == Harm(inside=1)

    def test_a_chart_with_its_own_break_starts_a_column_there_at_no_harm(self) -> None:
        """When a chart came with a break, plan_columns should keep that start at no cost.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [divided(_song(*_VERSE), (0, 7))]

        # Act
        plan = _plan(blocks)

        # Assert
        assert plan is not None
        assert plan.starts == (ColumnStart(7, 0, forced=True),)
        assert plan.harm == Harm()

    def test_a_long_reading_runs_on_into_the_next_column_at_no_harm(self) -> None:
        """When a reading is taller than a column, plan_columns should run it on at no harm.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [reading_block("Lorem 1:1", 20)]

        # Act
        plan = _plan(blocks, 150_000, whole_songs=True)

        # Assert
        assert plan is not None
        assert plan.harm == Harm()
        assert plan.pages == 2
        assert plan.starts == (ColumnStart(9), ColumnStart(18))

    def test_a_song_of_the_lyrics_file_is_never_split(self) -> None:
        """When two lyrics songs fill a column and two thirds, plan_columns splits neither.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [
            lyrics_song_block("Lorem", [3, 3], column_break=False),
            lyrics_song_block("Lorem", [3, 3], column_break=False),
        ]
        found = _found(blocks, HEIGHT, whole_songs=True)
        tops = [index for index, strip in enumerate(found) if strip.place is Place.ITEM]

        # Act
        plan = _plan(blocks, HEIGHT, whole_songs=True)

        # Assert
        assert plan is not None
        assert _starts(plan) == (tops[1],)

    def test_a_file_that_needs_three_inside_crossings_keeps_the_roomy_layout(self) -> None:
        """When saving a page needs three inside crossings, plan_columns should find no plan.

        Function under test: :func:`songsheets.fit.columns.plan_columns`
        """
        # Arrange
        blocks = [_song(("Verse 1", 21))]

        # Act
        within = _plan(blocks, limit=2)
        beyond = _plan(blocks, limit=3)

        # Assert
        assert within is None
        assert beyond is not None
        assert beyond.pages == 2
        assert beyond.harm.inside == 3


class TestLaidOut:
    """Tests of :func:`songsheets.fit.columns.laid_out`."""

    def test_two_breaks_in_one_song_make_three_paragraphs(self) -> None:
        """When a plan starts two columns inside one song, laid_out should divide it twice.

        Function under test: :func:`songsheets.fit.columns.laid_out`
        """
        # Arrange
        outline = outline_of([_song(("Verse 1", 1), ("Chorus", 2), ("Verse 2", 1))])
        found = strips(outline, {}, HEIGHT, whole_songs=False)

        # Act
        result = laid_out(outline, found, _forced(7, 13))

        # Assert
        paragraphs = result.blocks[0].paragraphs
        assert [p.column_break_before for p in paragraphs] == [False, True, True]
        assert [len(p.lines) for p in paragraphs] == [6, 5, 5]

    def test_the_blank_line_above_a_label_is_dropped_and_every_other_line_is_kept(self) -> None:
        """When a column starts at a label, laid_out should drop only the blank line above it.

        Function under test: :func:`songsheets.fit.columns.laid_out`
        """
        # Arrange
        outline = outline_of([_song(*_VERSE)])
        found = strips(outline, {}, HEIGHT, whole_songs=False)
        before = _texts(outline)[0]

        # Act
        result = laid_out(outline, found, _forced(7))

        # Assert
        after = _texts(result)[0]
        assert after == before[:6] + before[7:]
        assert len(before) - len(after) == 1

    def test_a_break_before_an_item_drops_the_blank_end_of_the_item_above(self) -> None:
        """When a column starts at a song, laid_out should drop the blank end of the item above.

        Function under test: :func:`songsheets.fit.columns.laid_out`
        """
        # Arrange
        above = _chart(*_head(), _chords(), _words(), Line((), 7.0))
        outline = outline_of([above, _song(*_VERSE)])
        found = strips(outline, {}, HEIGHT, whole_songs=False)
        start = next(i for i, strip in enumerate(found) if strip.block == 1)

        # Act
        result = laid_out(outline, found, _forced(start))

        # Assert
        assert result.blocks[1].paragraphs[0].column_break_before
        assert len(result.blocks[0].paragraphs[0].lines) == 5

    def test_a_natural_start_changes_nothing(self) -> None:
        """When a plan's start is natural, laid_out should return the file unchanged.

        Function under test: :func:`songsheets.fit.columns.laid_out`
        """
        # Arrange
        outline = outline_of([_song(*_VERSE)])
        found = strips(outline, {}, HEIGHT, whole_songs=False)
        plan = ColumnPlan((ColumnStart(len(found) - 1, 1),), Harm(), 1)

        # Act
        result = laid_out(outline, found, plan)

        # Assert
        assert result == outline

    def test_a_charts_own_break_is_kept_and_not_doubled(self) -> None:
        """When a chart has its own break, laid_out should leave it as it is.

        Function under test: :func:`songsheets.fit.columns.laid_out`
        """
        # Arrange
        outline = outline_of([divided(_song(*_VERSE), (0, 7))])
        found = strips(outline, {}, HEIGHT, whole_songs=False)
        plan = _plan(outline.blocks)
        assert plan is not None

        # Act
        result = laid_out(outline, found, plan)

        # Assert
        assert result == outline
        assert [p.column_break_before for p in result.blocks[0].paragraphs] == [False, True]


class TestNever:
    """The "never" rules of spec section 2, on random files."""

    def test_a_planned_layout_is_sound_and_has_the_plans_harm(self) -> None:
        """When sixty random files are planned, laid out and drawn, read_back should agree.

        Function under test: :func:`songsheets.fit.columns.read_back`
        """
        # Arrange
        rng = random.Random(2026)
        makers: list[Callable[[], OutlineBlock]] = [
            date_block,
            lambda: _reading(rng.randint(1, 8)),
            lambda: _song(*_VERSE),
            lambda: _song(("Verse 1", rng.randint(1, 3)), ("Chorus", rng.randint(1, 3))),
            lambda: _song(("Verse 1", 2), ("Chorus", 1), ("Bridge", 2)),
        ]
        planned = 0
        failures: list[str] = []

        # Act
        for number in range(60):
            blocks = [rng.choice(makers)() for _ in range(rng.randint(2, 6))]
            height = rng.choice([150_000, 200_000, 250_000, 300_000])
            outline = outline_of(blocks)
            found = strips(outline, {}, height, whole_songs=False)
            plan = plan_columns(outline, {}, height, COLUMNS, whole_songs=False)
            if plan is None:
                continue
            planned += 1
            pages, harm, sound = _drawn(
                laid_out(outline, found, plan), height, own=own_breaks(outline)
            )
            if not sound or harm != plan.harm or pages != plan.pages:
                failures.append(f"file {number}: {sound} {harm} {pages} against {plan}")

        # Assert
        assert planned >= 50
        assert failures == []

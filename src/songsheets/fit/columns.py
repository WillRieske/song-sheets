"""Choose where each column of a combined file starts, without drawing it (compaction spec).

The planner sees a file as strips, one for each line, with the height and the drawn rows of
each. It weighs every set of column starts the rules allow and returns the best one by a fixed
order of harms. Nothing here draws or writes; no message quotes a word of a song or a reading.
"""

from __future__ import annotations

import enum
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import NamedTuple

from songsheets.check import is_ccli_line, is_chord_line
from songsheets.compose.model import BlockKind, Outline, OutlineBlock
from songsheets.compose.text import label_of
from songsheets.docx_io import Line
from songsheets.fit.landing import Measured
from songsheets.fit.steps import Spot, divided, is_blank, is_cue_only, is_pair, with_break
from songsheets.profile import TWIPS_TO_MILLIPOINTS

MAX_INSIDE = 2
"""The most times songs may go on into the next column inside a section (spec section 3)."""

_LINE_HEIGHT = 1149
"""A row's height for each point of its largest text, in millipoints (Arial)."""

Rows = Mapping[tuple[int, Spot], int]
"""The drawn rows of each line, by block index and spot. A line that is not there has one."""

OwnBreaks = frozenset[tuple[int, int]]
"""Where charts came with a column break: the block, and how many lines with text of it
stand before the break. (Dividing a song changes its spots, but not these numbers.)"""


class Place(enum.Enum):
    """What it means when a column starts at a line."""

    ITEM = "item"
    LABEL = "label"
    INSIDE = "inside"
    RUN_ON = "run on"


@dataclass(frozen=True)
class Strip:
    """One line of the file as the planner sees it.

    ``place`` is None when no column may start at the line. ``splits`` says that a column may
    end between two of its rows. ``kept`` marks the line a chart's own column break stands
    before, and ``top`` a song's first line when the song must start at the top of a column.
    ``leads`` says that the line's words are directly under it.
    """

    block: int
    spot: Spot
    height: int
    rows: int
    after: int
    blank: bool
    place: Place | None
    splits: bool
    leads: bool
    kept: bool = False
    top: bool = False


class Harm(NamedTuple):
    """What a layout does to the songs, the worst first (spec section 3)."""

    under_songs: int = 0
    inside: int = 0
    at_labels: int = 0
    under_items: int = 0

    def plus(self, other: Harm) -> Harm:
        """Return the two harms added up."""
        return Harm(*(mine + its for mine, its in zip(self, other, strict=True)))


_NONE = Harm()
_BY_PLACE = {
    Place.ITEM: _NONE,
    Place.LABEL: Harm(at_labels=1),
    Place.INSIDE: Harm(inside=1),
    Place.RUN_ON: _NONE,
}


@dataclass(frozen=True)
class ColumnStart:
    """The strip a column starts with, the rows of it already drawn, and whether by a break."""

    strip: int
    row: int = 0
    forced: bool = False


@dataclass(frozen=True)
class ColumnPlan:
    """The starts of the second column and the later ones, their harm, and the page count."""

    starts: tuple[ColumnStart, ...]
    harm: Harm
    pages: int


def row_height(size: float) -> int:
    """Return the height of a row whose largest text has ``size`` points, in millipoints."""
    return round(_LINE_HEIGHT * size)


def _height(line: Line) -> int:
    """Return the height of one drawn row of ``line``, in millipoints."""
    sizes = [run.size for run in line.runs if run.text.strip()]
    return row_height(max(sizes, default=line.break_size))


def _chart_places(lines: list[Line]) -> list[Place | None]:
    """Return the place of each line of a chart (spec section 2)."""
    places: list[Place | None] = []
    body = False  # the first section's first pair is over
    opening = False  # between a label, or the first chords, and the end of a first pair
    started = False
    for index, line in enumerate(lines):
        if is_blank(line):
            places.append(None)
            continue
        above = lines[index - 1] if index else None
        under = lines[index + 1] if index + 1 < len(lines) else None
        is_label, chords, cue = label_of(line) is not None, is_chord_line(line), is_cue_only(line)
        leads = under is not None and is_pair(line, under)
        if not started:
            places.append(Place.ITEM)
        elif is_label:
            places.append(Place.LABEL if body else None)
        elif (
            not body
            or opening
            or (above is not None and is_pair(above, line))
            or (cue and not leads)
        ):
            places.append(None)
        else:
            places.append(Place.INSIDE)
        if is_label or (chords and not body):
            opening = True
        if opening and not is_label and not cue and not leads:
            opening, body = False, True
        started = True
    return places


def _plain_places(lines: list[Line], *, long: bool) -> list[Place | None]:
    """Return the places of an item that is kept whole, or runs on when longer than a column."""
    places: list[Place | None] = []
    seen = 0
    for line in lines:
        if is_blank(line):
            places.append(None)
            continue
        seen += 1
        places.append(Place.ITEM if seen == 1 else Place.RUN_ON if long and seen > 2 else None)
    return places


def own_breaks(outline: Outline) -> OwnBreaks:
    """Return the column breaks inside the songs of ``outline``, before any song is divided."""
    found: set[tuple[int, int]] = set()
    for number, block in enumerate(outline.blocks):
        texts = 0
        for index, paragraph in enumerate(block.paragraphs):
            if index and paragraph.column_break_before and block.kind is BlockKind.SONG:
                found.add((number, texts))
            texts += sum(not is_blank(line) for line in paragraph.lines)
    return frozenset(found)


def _block_strips(
    number: int,
    block: OutlineBlock,
    rows: Rows,
    height: int,
    own: OwnBreaks,
    *,
    whole_songs: bool,
) -> list[Strip]:
    """Return the strips of one block."""
    spots = [(pi, li) for pi, p in enumerate(block.paragraphs) for li in range(len(p.lines))]
    lines = [block.paragraphs[pi].lines[li] for pi, li in spots]
    after = [
        (block.paragraphs[pi].spacing_after or 0) * TWIPS_TO_MILLIPOINTS
        if li == len(block.paragraphs[pi].lines) - 1
        else 0
        for pi, li in spots
    ]
    counts = [rows.get((number, spot), 1) for spot in spots]
    tall = [_height(line) for line in lines]
    long = sum(h * n + a for h, n, a in zip(tall, counts, after, strict=True)) > height
    song = block.kind is BlockKind.SONG
    chart = song and not whole_songs
    places = _chart_places(lines) if chart else _plain_places(lines, long=long)
    texts = [sum(not is_blank(line) for line in lines[:at]) for at in range(len(lines))]
    kept = [
        chart
        and pi > 0
        and li == 0
        and block.paragraphs[pi].column_break_before
        and (number, texts[at]) in own
        for at, (pi, li) in enumerate(spots)
    ]
    top = any(kept) or (song and whole_songs and long)
    return [
        Strip(
            block=number,
            spot=spot,
            height=tall[at],
            rows=counts[at],
            after=after[at],
            blank=is_blank(lines[at]),
            place=places[at],
            splits=is_ccli_line(lines[at]) if chart else long,
            leads=chart and at + 1 < len(lines) and is_pair(lines[at], lines[at + 1]),
            kept=kept[at],
            top=top and places[at] is Place.ITEM,
        )
        for at, spot in enumerate(spots)
    ]


def strips(
    outline: Outline,
    rows: Rows,
    height: int,
    *,
    whole_songs: bool,
    own: OwnBreaks | None = None,
) -> tuple[Strip, ...]:
    """Return the lines of ``outline`` as strips, for columns ``height`` millipoints tall.

    With ``whole_songs`` (the lyrics file) no column starts inside a song that fits in one.
    ``own`` is :func:`own_breaks` of the file before it was laid out; without it every column
    break inside a song counts as the chart's own.
    """
    kept = own_breaks(outline) if own is None else own
    return tuple(
        strip
        for number, block in enumerate(outline.blocks)
        for strip in _block_strips(number, block, rows, height, kept, whole_songs=whole_songs)
    )


_Best = tuple[Harm, tuple[tuple[int, int], ...], tuple[ColumnStart, ...]]
"""The best way to a column start: its harm, its order in a tie, and the starts before it."""


class _Planner:
    """Finds the best column starts of one file (spec section 4, "The search")."""

    def __init__(self, outline: Outline, found: tuple[Strip, ...], height: int) -> None:
        """Remember the file."""
        self._strips = found
        self._kinds = [block.kind for block in outline.blocks]
        self._height = height
        self._ways: dict[ColumnStart, list[tuple[ColumnStart, Harm]]] = {}

    def _next_text(self, at: int) -> int:
        """Return the index of the first strip with text from ``at`` on (the end with none)."""
        while at < len(self._strips) and self._strips[at].blank:
            at += 1
        return at

    def under(self, strip: Strip) -> Harm:
        """Return the harm of an item that starts below the top of a column."""
        if self._kinds[strip.block] is not BlockKind.SONG or strip.block == 0:
            return _NONE
        above = self._kinds[strip.block - 1]
        return Harm(under_songs=1) if above is BlockKind.SONG else Harm(under_items=1)

    def ways(self, start: ColumnStart) -> list[tuple[ColumnStart, Harm]]:
        """Return each start the next column can have after ``start``, with its harm."""
        key = replace(start, forced=False)
        if key not in self._ways:
            self._ways[key] = list(self._each_way(key))
        return self._ways[key]

    def _each_way(self, start: ColumnStart) -> Iterator[tuple[ColumnStart, Harm]]:
        """Yield what :meth:`ways` returns, walking down the column."""
        used, harm = 0, _NONE
        top = self._next_text(start.strip)
        for at in range(start.strip, len(self._strips)):
            strip = self._strips[at]
            if strip.kept and at > start.strip:
                yield ColumnStart(at, forced=True), harm
                return
            if at > top and strip.place in (Place.ITEM, Place.LABEL):
                yield ColumnStart(at, forced=True), harm.plus(_BY_PLACE[strip.place])
                if strip.place is Place.ITEM:
                    if strip.top:
                        return
                    harm = harm.plus(self.under(strip))
            done = start.row if at == start.strip else 0
            left = strip.rows - done
            fit = min(left, max(0, self._height - used) // strip.height)
            if fit < left:
                yield from self._at_the_foot(start, at, done + fit, harm)
                return
            used += left * strip.height + strip.after
        yield ColumnStart(len(self._strips)), harm

    def _at_the_foot(
        self, start: ColumnStart, at: int, row: int, harm: Harm
    ) -> Iterator[tuple[ColumnStart, Harm]]:
        """Yield the starts that the column's end itself allows; strip ``at`` does not fit."""
        strip = self._strips[at]
        text = self._next_text(at)
        if text == len(self._strips):
            yield ColumnStart(text), harm
            return
        if row and strip.splits:
            more = _BY_PLACE[Place.INSIDE] if strip.place is Place.INSIDE else _NONE
            yield ColumnStart(at, row), harm.plus(more)
            return
        if strip.place is None and not strip.blank:
            # The words of a pair do not fit: the column can end before the line above them.
            text = at = at - 1
            if not self._strips[at].leads:
                return
        first = self._strips[text]
        if at <= start.strip or first.place is None:
            return
        forced = first.leads or first.place in (Place.ITEM, Place.LABEL)
        yield ColumnStart(text if forced else at, forced=forced), harm.plus(_BY_PLACE[first.place])

    def best(self, columns: int, limit: int) -> ColumnPlan | None:
        """Return the best plan with at most ``limit`` crossings inside a section, or None."""
        end = len(self._strips)
        layer: dict[tuple[int, int, int], _Best] = {(0, 0, 0): (_NONE, (), ())}
        ends: list[tuple[int, Harm, int, tuple[tuple[int, int], ...], tuple[ColumnStart, ...]]] = []
        count = 0
        while layer:
            count += 1
            pages = (count + columns - 1) // columns
            if ends and pages > min(way[0] for way in ends):
                break
            later: dict[tuple[int, int, int], _Best] = {}
            for (at, row, _), (harm, order, starts) in layer.items():
                for start, more in self.ways(ColumnStart(at, row)):
                    total = harm.plus(more)
                    if total.inside > limit:
                        continue
                    if start.strip == end:
                        ends.append((pages, total, count, order, starts))
                        continue
                    # A later start sorts first: the fuller earlier columns win a tie.
                    new = (total, (*order, (-start.strip, -start.row)), (*starts, start))
                    key = (start.strip, start.row, total.inside)
                    if key not in later or new[:2] < later[key][:2]:
                        later[key] = new
            layer = later
        if not ends:
            return None
        pages, harm, _, _, starts = min(ends, key=lambda item: item[:4])
        return ColumnPlan(starts, harm, pages)


def plan_columns(
    outline: Outline,
    rows: Rows,
    height: int,
    columns: int,
    *,
    whole_songs: bool,
    limit: int = MAX_INSIDE,
) -> ColumnPlan | None:
    """Return the best column starts for ``outline`` (spec section 3), or None with none allowed.

    ``height`` is a column's, in millipoints, and ``columns`` the number on a page. ``outline``
    has no column break but those its charts came with.
    """
    found = strips(outline, rows, height, whole_songs=whole_songs)
    return _Planner(outline, found, height).best(columns, limit)


def _closed_up(block: OutlineBlock) -> OutlineBlock:
    """Return ``block`` without the blank lines its last paragraph ends with."""
    lines = block.paragraphs[-1].lines if block.paragraphs else ()
    end = len(lines)
    while end and is_blank(lines[end - 1]):
        end -= 1
    if end in (0, len(lines)):
        return block
    last = replace(block.paragraphs[-1], lines=lines[:end])
    return replace(block, paragraphs=(*block.paragraphs[:-1], last))


def _divided_at(block: OutlineBlock, spot: Spot) -> OutlineBlock:
    """Return a song with a column break before ``spot``, the blank lines above it dropped."""
    pi, li = spot
    paragraph = block.paragraphs[pi]
    end = li
    while end and is_blank(paragraph.lines[end - 1]):
        end -= 1
    shorter = replace(paragraph, lines=(*paragraph.lines[:end], *paragraph.lines[li:]))
    paragraphs = (*block.paragraphs[:pi], shorter, *block.paragraphs[pi + 1 :])
    return divided(replace(block, paragraphs=paragraphs), (pi, end))


def laid_out(outline: Outline, found: tuple[Strip, ...], plan: ColumnPlan) -> Outline:
    """Return ``outline`` with the column breaks of ``plan``; ``found`` is its strips."""
    blocks = list(outline.blocks)
    for start in reversed(plan.starts):
        strip = found[start.strip]
        if not start.forced or strip.kept:
            continue
        at = strip.block
        if strip.place is Place.ITEM:
            blocks[at] = with_break(blocks[at])
            if at:  # a blank line that did not fit would take the next column
                blocks[at - 1] = _closed_up(blocks[at - 1])
        else:
            blocks[at] = _divided_at(blocks[at], strip.spot)
    return replace(outline, blocks=tuple(blocks))


def rows_of(outline: Outline, measured: Measured) -> dict[tuple[int, Spot], int]:
    """Return how many rows each line of ``outline`` was drawn on."""
    rows: dict[tuple[int, Spot], int] = {}
    number = 0
    for index, block in enumerate(outline.blocks):
        for pi, paragraph in enumerate(block.paragraphs):
            for li in range(len(paragraph.lines)):
                landing = measured.landings.get((number, li))
                if landing is not None:
                    rows[(index, (pi, li))] = len(landing.rows)
            number += 1
    return rows


def read_back(
    outline: Outline, measured: Measured, *, whole_songs: bool, own: OwnBreaks
) -> tuple[Harm, bool]:
    """Return the harm of a drawn layout, and whether it keeps every "never" (spec section 2).

    ``own`` is :func:`own_breaks` of the file before it was laid out.
    """
    found = strips(
        outline,
        rows_of(outline, measured),
        measured.column_height,
        whole_songs=whole_songs,
        own=own,
    )
    paragraphs = [
        (b, p) for b, block in enumerate(outline.blocks) for p in range(len(block.paragraphs))
    ]
    number = {key: at for at, key in enumerate(paragraphs)}
    planner = _Planner(outline, found, measured.column_height)
    harm, sound = _NONE, True
    last: int | None = None
    kept = False
    for strip in found:
        kept = kept or strip.kept
        landing = measured.landings.get((number[(strip.block, strip.spot[0])], strip.spot[1]))
        if landing is None:
            continue
        slots = [measured.slot(row) for row in landing.rows]
        if last is not None and slots[0] != last:
            if strip.place is None:
                sound = sound and kept
            elif not kept:
                harm = harm.plus(_BY_PLACE[strip.place])
        elif last is not None and strip.place is Place.ITEM:
            harm = harm.plus(planner.under(strip))
        if slots[0] != slots[-1]:
            sound = sound and strip.splits
            if strip.place is Place.INSIDE:
                harm = harm.plus(_BY_PLACE[Place.INSIDE])
        last, kept = slots[-1], False
    return harm, sound

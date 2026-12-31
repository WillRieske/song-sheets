"""The passes that fit a combined file to its columns (spec sections 3 to 7).

A pass draws the file through ``measure``, reads where each line landed, and changes the
layout one step at a time. Every function here is pure apart from calling ``measure`` and the
clock; no message quotes a word of a song or a reading, only a title, a heading or a label.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, replace

from songsheets.check import is_chord_line
from songsheets.compose.model import CHECK_THE_LAYOUT, BlockKind, Outline, OutlineBlock
from songsheets.compose.text import label_of
from songsheets.docx_io import Document
from songsheets.fit.columns import (
    MAX_INSIDE,
    ColumnPlan,
    Place,
    Rows,
    Strip,
    laid_out,
    own_breaks,
    plan_columns,
    read_back,
    row_height,
    rows_of,
    strips,
)
from songsheets.fit.landing import FitError, Landing, Measured
from songsheets.fit.steps import (
    Spot,
    abbreviated,
    blank_before,
    close_heading,
    divided,
    division_points,
    is_cue_only,
    is_pair,
    right_column,
    run_together,
    with_break,
    without_break,
    without_edge_blanks,
)

Measure = Callable[[Document], Measured]
"""Draw a document and say where each of its lines landed."""

FIRST_PASS_RENDERS = 20
SECOND_PASS_RENDERS = 16
COMPACT_RENDERS = 8
SPREAD_RENDERS = 6
FIT_TIME_LIMIT_S = 300.0
_SHORTER = (2_000, 8_000, 14_000)
"""How much shorter than drawn a column is planned, in millipoints, one try after another."""

_AIR_MARGIN = 2_000
"""How much of a column, in millipoints, stays free under added blank lines."""

_Key = tuple[int, int]
"""A group: its first paragraph's block index, then its offset in that block."""


@dataclass(frozen=True)
class Fitted:
    """A fitted file: its document, what fitting did, and how many renders it took."""

    document: Document
    notes: tuple[str, ...]
    renders: int


class _Spent(Exception):
    """The render bound or the time limit is reached."""

    def __init__(self, note: str) -> None:
        """Remember the note that reports why fitting stopped."""
        super().__init__(note)
        self.note = note


class _Meter:
    """Counts renders, and refuses one past a bound or past the time limit."""

    def __init__(self, measure: Measure, clock: Callable[[], float]) -> None:
        """Start the time limit now, with no render allowed yet."""
        self._measure = measure
        self._clock = clock
        self._started = clock()
        self._bound = 0
        self.renders = 0

    def allow(self, more: int) -> None:
        """Allow ``more`` renders beyond those already made."""
        self._bound = self.renders + more

    def __call__(self, outline: Outline) -> Measured:
        """Draw ``outline``'s document and read it.

        Raises:
            _Spent: The render bound or the time limit is reached.
            FitError: The render failed, or its text is not the document's.

        """
        elapsed = self._clock() - self._started
        if self.renders >= self._bound:
            raise _Spent(f"column fitting stopped after {self.renders} renders; {CHECK_THE_LAYOUT}")
        if elapsed >= FIT_TIME_LIMIT_S:
            raise _Spent(f"column fitting stopped after {int(elapsed)} seconds; {CHECK_THE_LAYOUT}")
        self.renders += 1
        return self._measure(outline.document())


class _State:
    """What the first pass has tried, kept for the second pass to read.

    A plain class, not a dataclass: it holds sets and dicts that change as the pass goes.
    """

    def __init__(self) -> None:
        """Start with nothing tried and no notes."""
        self.notes: list[str] = []
        self.closed: set[int] = set()
        self.trimmed: set[int] = set()
        self.tried: dict[_Key, set[str]] = {}
        self.saved: dict[_Key, Outline] = {}
        self.given_up: set[_Key] = set()
        self.fix_notes: dict[_Key, list[str]] = {}
        self.stopped = False
        self.last: tuple[Outline, Measured, tuple[str, ...]] | None = None
        self.first: tuple[Outline, Measured] | None = None
        self.unmoved: set[int] = set()


def _spans(outline: Outline) -> list[range]:
    """Return, for each block, the indexes its paragraphs have in the document."""
    spans: list[range] = []
    at = 0
    for block in outline.blocks:
        spans.append(range(at, at + len(block.paragraphs)))
        at += len(block.paragraphs)
    return spans


def _block_index(spans: list[range], paragraph: int) -> int:
    """Return the index of the block that holds the document paragraph."""
    return next(i for i, span in enumerate(spans) if paragraph in span)


def _groups(outline: Outline) -> list[tuple[range, _Key]]:
    """Return each group as its document paragraphs and its key, in file order.

    A group starts at paragraph 0 or at a paragraph with a column break before it.
    """
    paragraphs = outline.document().paragraphs
    if not paragraphs:
        return []
    spans = _spans(outline)
    starts = [i for i, p in enumerate(paragraphs) if i == 0 or p.column_break_before]
    ends = [*starts[1:], len(paragraphs)]
    groups: list[tuple[range, _Key]] = []
    for start, end in zip(starts, ends, strict=True):
        block = _block_index(spans, start)
        groups.append((range(start, end), (block, start - spans[block].start)))
    return groups


def _landings_of(group: range, measured: Measured) -> list[tuple[Spot, Landing]]:
    """Return the landings of the group's lines, in order."""
    return sorted(
        ((spot, landing) for spot, landing in measured.landings.items() if spot[0] in group),
        key=lambda item: item[0],
    )


def _too_long(group: range, measured: Measured) -> bool:
    """Whether the group's last drawn row is in a later column than its first."""
    found = _landings_of(group, measured)
    if not found:
        return False
    return measured.slot(found[-1][1].last) > measured.slot(found[0][1].first)


def _overflow(group: range, measured: Measured) -> int:
    """Return how many drawn rows of the group lie past the column it starts in."""
    found = _landings_of(group, measured)
    if not found:
        return 0
    first = measured.slot(found[0][1].first)
    rows = {
        (row.page, row.column, row.baseline)
        for _, landing in found
        for row in landing.rows
        if measured.slot(row) > first
    }
    return len(rows)


def _spill(group: range, measured: Measured) -> Spot:
    """Return the first line of the group with a row in a column after its first.

    Raises:
        ValueError: The group is not too long.

    """
    found = _landings_of(group, measured)
    first = measured.slot(found[0][1].first)
    for spot, landing in found:
        if any(measured.slot(row) > first for row in landing.rows):
            return spot
    raise ValueError("the group does not run past its first column")


def parted_pairs(document: Document, measured: Measured) -> list[Spot]:
    """Return each chord line whose words start in another column than it does.

    The two are a pair (:func:`songsheets.fit.steps.is_pair`) of the same paragraph.
    """
    pairs: list[Spot] = []
    for number, paragraph in enumerate(document.paragraphs):
        for index, line in enumerate(paragraph.lines[:-1]):
            here = measured.landings.get((number, index))
            under = measured.landings.get((number, index + 1))
            if here is None or under is None:
                continue
            if not is_chord_line(line) or not is_pair(line, paragraph.lines[index + 1]):
                continue
            if measured.slot(here.first) != measured.slot(under.first):
                pairs.append((number, index))
    return pairs


def crossings_by_block(
    outline: Outline, measured: Measured, *, stanzas: bool
) -> dict[int, tuple[int, int]]:
    """Return, for each block index, its parted pairs and its other crossings.

    A parted pair is a chord line whose words start in another column than it does. Another
    crossing is a line with text, in a song, that starts in another column than the line with
    text before it ended in (or that is drawn in two columns), when it is neither a division
    point nor the first line of a paragraph with a column break (rule 9d).
    """
    spans = _spans(outline)
    result = {index: (0, 0) for index in range(len(outline.blocks))}
    for number, _ in parted_pairs(outline.document(), measured):
        index = _block_index(spans, number)
        pairs, other = result[index]
        result[index] = (pairs + 1, other)
    for index, (block, span) in enumerate(zip(outline.blocks, spans, strict=True)):
        if block.kind is not BlockKind.SONG:
            continue
        # A lyrics song is never divided, so no crossing of it is allowed by a division point.
        points = set() if stanzas else set(division_points(block))
        earlier: Landing | None = None
        other = 0
        for pi, paragraph in enumerate(block.paragraphs):
            for li in range(len(paragraph.lines)):
                landing = measured.landings.get((span.start + pi, li))
                if landing is None:
                    continue
                parted = measured.slot(landing.first) != measured.slot(landing.last) or (
                    earlier is not None
                    and measured.slot(landing.first) != measured.slot(earlier.last)
                )
                allowed = (pi, li) in points or (li == 0 and paragraph.column_break_before)
                if parted and not allowed:
                    other += 1
                earlier = landing
        result[index] = (result[index][0], other)
    return result


def crossings(outline: Outline, measured: Measured, *, stanzas: bool) -> int:
    """Count the places a song is parted that rule 9d does not allow.

    That is each parted pair, plus each other crossing: see :func:`crossings_by_block`.
    """
    found = crossings_by_block(outline, measured, stanzas=stanzas)
    return sum(pairs + other for pairs, other in found.values())


def breaks_a_limit(
    outline: Outline,
    measured: Measured,
    base: dict[int, tuple[int, int]],
    *,
    stanzas: bool,
) -> bool:
    """Whether some block has more parted pairs, or more other crossings, than ``base`` says."""
    found = crossings_by_block(outline, measured, stanzas=stanzas)
    return any(
        pairs > base.get(index, (0, 0))[0] or other > base.get(index, (0, 0))[1]
        for index, (pairs, other) in found.items()
    )


def _replaced(outline: Outline, index: int, block: OutlineBlock) -> Outline:
    """Return ``outline`` with block ``index`` replaced."""
    blocks = list(outline.blocks)
    blocks[index] = block
    return replace(outline, blocks=tuple(blocks))


def _edit_blocks(
    outline: Outline,
    indexes: list[int],
    *,
    kind: BlockKind,
    edit: Callable[[OutlineBlock], OutlineBlock | None],
    note: str,
    marked: set[int],
    key: _Key,
    state: _State,
) -> Outline | None:
    """Apply ``edit`` to each block of ``kind`` among ``indexes``; None when none changes."""
    blocks = list(outline.blocks)
    notes: list[str] = []
    for index in indexes:
        block = blocks[index]
        if index in marked:
            continue
        edited = edit(block) if block.kind is kind else None
        if edited is None:
            continue
        blocks[index] = edited
        marked.add(index)
        notes.append(note.format(name=block.name))
    if not notes:
        return None
    state.saved.setdefault(key, outline)
    state.notes.extend(notes)
    state.fix_notes.setdefault(key, []).extend(notes)
    return replace(outline, blocks=tuple(blocks))


def _measure(outline: Outline, meter: _Meter, state: _State) -> Measured:
    """Draw ``outline``, and remember it as the last one drawn."""
    found = meter(outline)
    state.last = (outline, found, tuple(state.notes))
    if state.first is None:
        state.first = (outline, found)
    return found


def _put_back(outline: Outline, indexes: list[int], key: _Key, state: _State) -> Outline | None:
    """Return ``outline`` with the group's blocks as they were before fixes a and b."""
    saved = state.saved.pop(key, None)
    if saved is None:
        return None
    blocks = list(outline.blocks)
    for index in indexes:
        blocks[index] = saved.blocks[index]
        state.closed.discard(index)
        state.trimmed.discard(index)
    for note in state.fix_notes.pop(key, []):
        state.notes.remove(note)
    return replace(outline, blocks=tuple(blocks))


def _give_up(key: _Key, note: str, outline: Outline, state: _State) -> Outline:
    """Leave the group as it is, with ``note``, and never look at it again."""
    state.given_up.add(key)
    state.notes.append(note)
    if state.last is not None and state.last[0] is outline:
        state.last = (outline, state.last[1], tuple(state.notes))
    return outline


def _divide_song(
    outline: Outline,
    measured: Measured,
    group: range,
    index: int,
    spill: Spot,
    key: _Key,
    state: _State,
) -> Outline:
    """Divide the chart that starts the group, or give the group up (the chords file only)."""
    block = outline.blocks[index]
    offset = _spans(outline)[index].start
    here = (spill[0] - offset, spill[1])
    first = (group.start - offset, 0)
    usable = [spot for spot in division_points(block)[1:] if first < spot <= here]
    if usable:
        spot = usable[-1]
        line = block.paragraphs[spot[0]].lines[spot[1]]
        state.notes.append(f"divided {block.name} before {label_of(line)}")
        return _replaced(outline, index, divided(block, spot))
    for number, chord in parted_pairs(outline.document(), measured):
        parted = (number - offset, chord)
        if number in group and parted[0] in range(len(block.paragraphs)) and first < parted:
            state.notes.append(f"divided {block.name} inside a section, before a chord line")
            return _replaced(outline, index, divided(block, parted))
    note = (
        f"{block.name} is too long for one column and has no section label to divide at; "
        f"{CHECK_THE_LAYOUT}"
    )
    return _give_up(key, note, outline, state)


def _moved_whole(
    outline: Outline,
    measured: Measured,
    group: range,
    index: int,
    meter: _Meter,
    state: _State,
) -> Outline | None:
    """Start a reading that would split at the top of a column, or return None.

    None when it already starts its group, when it is longer than a column, and when the
    break adds a page; one that added a page is not tried again.
    """
    if index in state.unmoved:
        return None
    start = _spans(outline)[index].start
    if not any(spot[0] < start for spot, _ in _landings_of(group, measured)):
        return None
    height = sum(
        strip.height * strip.rows + strip.after
        for strip in strips(
            outline, rows_of(outline, measured), measured.column_height, whole_songs=False
        )
        if strip.block == index
    )
    if height > measured.column_height:
        return None
    block = outline.blocks[index]
    moved = _replaced(outline, index, with_break(block))
    found = _measure(moved, meter, state)
    if found.page_count > measured.page_count or _too_long(_spans(moved)[index], found):
        state.last = (outline, measured, tuple(state.notes))
        state.unmoved.add(index)
        return None
    state.notes.append(f"moved {block.name} to the next column")
    state.last = (moved, found, tuple(state.notes))
    return moved


def _fix_c(
    outline: Outline,
    measured: Measured,
    group: range,
    key: _Key,
    indexes: list[int],
    meter: _Meter,
    state: _State,
    *,
    stanzas: bool,
) -> Outline:
    """Fix c: move a song to the next column, divide it, or give the group up."""
    restored = _put_back(outline, indexes, key, state)
    if restored is not None:
        outline = restored
        measured = _measure(outline, meter, state)
        again = [(g, k) for g, k in _groups(outline) if k == key]
        if not again or not _too_long(again[0][0], measured):
            return outline
        group = again[0][0]
    spans = _spans(outline)
    spill = _spill(group, measured)
    index = _block_index(spans, spill[0])
    block = outline.blocks[index]
    if block.kind is BlockKind.SONG and group.start not in spans[index]:
        state.notes.append(f"moved {block.name} to the next column")
        return _replaced(outline, index, with_break(block))
    if block.kind is BlockKind.SONG and stanzas:
        note = f"{block.name} is too long for one column; {CHECK_THE_LAYOUT}"
        return _give_up(key, note, outline, state)
    if block.kind is BlockKind.SONG:
        return _divide_song(outline, measured, group, index, spill, key, state)
    moved = _moved_whole(outline, measured, group, index, meter, state)
    if moved is not None:
        return moved
    for later in range(index + 1, len(outline.blocks)):
        song = outline.blocks[later]
        if song.kind is BlockKind.SONG and spans[later] and spans[later].start in group:
            state.notes.append(f"moved {song.name} to the next column")
            return _replaced(outline, later, with_break(song))
    note = f"{block.name} runs on into the next column; {CHECK_THE_LAYOUT}"
    return _give_up(key, note, outline, state)


def _fix(
    outline: Outline,
    measured: Measured,
    group: range,
    key: _Key,
    meter: _Meter,
    state: _State,
    *,
    stanzas: bool,
) -> Outline:
    """Make the one change that the first pass makes to a group that is too long."""
    spans = _spans(outline)
    indexes = sorted({_block_index(spans, number) for number in group})
    tried = state.tried.setdefault(key, set())
    small = _overflow(group, measured) in (1, 2)
    if small and "a" not in tried:
        edited = _edit_blocks(
            outline,
            indexes,
            kind=BlockKind.SECTION,
            edit=close_heading,
            note="started the text on the heading's line: {name}",
            marked=state.closed,
            key=key,
            state=state,
        )
        if edited is not None:
            tried.add("a")
            return edited
    if small and "b" not in tried:
        edited = _edit_blocks(
            outline,
            indexes,
            kind=BlockKind.SONG,
            edit=without_edge_blanks,
            note="removed the blank lines at the edges of {name}",
            marked=state.trimmed,
            key=key,
            state=state,
        )
        if edited is not None:
            tried.add("b")
            return edited
    tried.add("c")
    return _fix_c(outline, measured, group, key, indexes, meter, state, stanzas=stanzas)


def _first_pass(
    outline: Outline, meter: _Meter, state: _State, *, stanzas: bool
) -> tuple[Outline, Measured]:
    """Change the layout until no group is longer than its column, or a bound is reached.

    The notes, and the blocks that fixes a and b changed, are left on ``state``.

    Raises:
        FitError: A render failed, or no render was possible in the time allowed.

    """
    try:
        while True:
            last = state.last
            if last is not None and last[0] is outline:
                measured = last[1]
            else:
                measured = _measure(outline, meter, state)
            for group, key in _groups(outline):
                if key not in state.given_up and _too_long(group, measured):
                    outline = _fix(outline, measured, group, key, meter, state, stanzas=stanzas)
                    break
            else:
                return outline, measured
    except _Spent as spent:
        if state.last is None:
            raise FitError("no render was possible in the time allowed") from spent
        kept, measured, notes = state.last
        state.notes[:] = [*notes, spent.note]
        state.stopped = True
        return kept, measured


def _used(measured: Measured) -> dict[int, int]:
    """Return, for each column with text, its lowest baseline less the top of the text area."""
    used: dict[int, int] = {}
    for landing in measured.landings.values():
        for row in landing.rows:
            slot = measured.slot(row)
            used[slot] = max(used.get(slot, 0), row.baseline - measured.column_top)
    return used


def _second_pass_is_due(measured: Measured) -> bool:
    """Whether the last page is less than half full and the pages before it have room (spec 4)."""
    if measured.page_count < 2:
        return False
    used = _used(measured)
    start = (measured.page_count - 1) * measured.columns
    last_used = sum(used.get(slot, 0) for slot in range(start, start + measured.columns))
    if last_used >= measured.column_height:
        return False
    free = sum(measured.column_height - used.get(slot, 0) for slot in range(start))
    return free >= last_used


def _trial(
    outline: Outline, step: int, index: int, state: _State
) -> tuple[OutlineBlock, str] | None:
    """Return block ``index`` changed by second-pass ``step`` and its note, or None."""
    block = outline.blocks[index]
    section = block.kind is BlockKind.SECTION
    song = block.kind is BlockKind.SONG
    name = block.name
    new: OutlineBlock | None = None
    note = ""
    if step == 1 and section:
        new, note = run_together(block), f"ran the reading together: {name}"
    elif step == 2 and section:
        new = abbreviated(block, outline.sheet.column_width)
        note = f"abbreviated the reference of {name}"
    elif step == 3 and section and index not in state.closed:
        new, note = close_heading(block), f"started the text on the heading's line: {name}"
    elif step == 4 and song and index not in state.trimmed:
        new = without_edge_blanks(block)
        note = f"removed the blank lines at the edges of {name}"
    return None if new is None else (new, note)


def _all_trimmed(outline: Outline, state: _State) -> Outline:
    """Return ``outline`` with every step of the second pass made in every block."""
    for step in range(1, 5):
        for index in range(len(outline.blocks)):
            trial = _trial(outline, step, index, state)
            if trial is not None:
                outline = _replaced(outline, index, trial[0])
    return outline


def _second_pass(
    outline: Outline, measured: Measured, meter: _Meter, state: _State
) -> tuple[Outline, Measured]:
    """Try the trims of spec 4 one by one until the page count drops (the chords file).

    One drawing with every trim made comes first: when it saves no page, none is tried. The
    notes of the steps kept are left on ``state``. When no step saves a page, or the render
    bound or the time limit is reached, every step is undone.

    Raises:
        FitError: A render failed, or its text is not the document's.

    """
    base = crossings_by_block(outline, measured, stanzas=False)
    pages = measured.page_count
    notes, closed, trimmed = list(state.notes), set(state.closed), set(state.trimmed)
    current = outline
    try:
        whole = _all_trimmed(outline, state)
        if whole is outline or meter(whole).page_count >= pages:
            return outline, measured
        for step in range(1, 5):
            for index in range(len(outline.blocks)):
                trial = _trial(current, step, index, state)
                if trial is None:
                    continue
                block, note = trial
                new = _replaced(current, index, block)
                found = meter(new)
                if breaks_a_limit(new, found, base, stanzas=False):
                    continue
                current = new
                state.notes.append(note)
                if step == 3:
                    state.closed.add(index)
                if step == 4:
                    state.trimmed.add(index)
                if found.page_count < pages:
                    state.notes.append(
                        f"the second pass saved a page: {pages} pages to {found.page_count}"
                    )
                    return current, found
    except _Spent:
        pass
    state.notes[:] = notes
    state.closed, state.trimmed = closed, trimmed
    return outline, measured


def _without_song_breaks(outline: Outline) -> Outline:
    """Return ``outline`` with no column break before a song (a chart's own breaks stay)."""
    blocks = [
        (without_break(block) or block) if block.kind is BlockKind.SONG else block
        for block in outline.blocks
    ]
    return replace(outline, blocks=tuple(blocks))


def _layout_notes(
    outline: Outline, found: tuple[Strip, ...], plan: ColumnPlan, broken: set[int]
) -> list[str]:
    """Say what ``plan`` does to each song and long reading, in file order.

    ``broken`` holds the songs that had a column break before the planner ran.
    """
    starts = {start.strip: start for start in plan.starts}
    notes: list[str] = []
    ran_on: set[int] = set()
    for at, strip in enumerate(found):
        block = outline.blocks[strip.block]
        start = starts.get(at)
        if start is None:
            if strip.place is Place.ITEM and strip.block in broken:
                notes.append(f"{block.name} starts under the item before it")
            continue
        text = (
            at
            if not strip.blank
            else next(later for later in range(at, len(found)) if not found[later].blank)
        )
        place = found[text].place
        line = block.paragraphs[found[text].spot[0]].lines[found[text].spot[1]]
        if strip.kept or (place is Place.ITEM and not start.row):
            continue
        if place is Place.LABEL:
            notes.append(f"divided {block.name} before {label_of(line)}")
        elif start.forced:
            what = "chord line" if is_chord_line(line) else "cue"
            notes.append(f"divided {block.name} inside a section, before a {what}")
        elif place is Place.INSIDE:
            notes.append(f"{block.name} runs on into the next column inside a section")
        elif strip.block not in ran_on:
            ran_on.add(strip.block)
            what = (
                "is too long for one column"
                if block.kind is BlockKind.SONG
                else "runs on into the next column"
            )
            notes.append(f"{block.name} {what}; {CHECK_THE_LAYOUT}")
    return notes


_Compacted = tuple[Outline, Measured, list[str]]


def _limit(base: Outline, roomy: tuple[Outline, Measured], *, whole_songs: bool) -> int:
    """Return how many crossings inside a section a plan may have (spec section 3)."""
    harm, _ = read_back(*roomy, whole_songs=whole_songs, own=own_breaks(base))
    return max(MAX_INSIDE, harm.inside)


def _planned(
    base: Outline,
    rows: Rows,
    roomy: tuple[Outline, Measured],
    broken: set[int],
    meter: _Meter,
    limit: int,
    *,
    whole_songs: bool,
    tries: int = len(_SHORTER),
) -> _Compacted | None:
    """Lay ``base`` out as the column planner says and check it by drawing it.

    Return the layout, its measurement and its notes, or None when no plan has fewer pages
    than ``roomy`` or none is drawn as planned.

    Raises:
        _Spent: The render bound or the time limit is reached.
        FitError: A render failed, or its text is not the document's.

    """
    measured = roomy[1]
    own = own_breaks(base)
    for shorter in _SHORTER[:tries]:
        height = measured.column_height - shorter
        plan = plan_columns(
            base, rows, height, measured.columns, whole_songs=whole_songs, limit=limit
        )
        if plan is None or plan.pages >= measured.page_count:
            return None
        found = strips(base, rows, height, whole_songs=whole_songs)
        new = laid_out(base, found, plan)
        drawn = meter(new)
        harm, sound = read_back(new, drawn, whole_songs=whole_songs, own=own)
        if sound and harm.inside <= limit and drawn.page_count < measured.page_count:
            return new, drawn, _layout_notes(base, found, plan, broken)
    return None


def _trimmed_plan(
    base: Outline,
    rows: Rows,
    roomy: tuple[Outline, Measured],
    broken: set[int],
    meter: _Meter,
) -> _Compacted | None:
    """Plan the columns of a chords file with as few items trimmed as save a page.

    An item gets all its trims or none; the sections come first, then the songs, each in file
    order. One drawing with every item trimmed gives the rows. When a layout does not pass its
    check, more items are trimmed, for as long as the drawings of one try last.

    Raises:
        _Spent: The render bound or the time limit is reached.
        FitError: A render failed, or its text is not the document's.

    """
    whole = _all_trimmed(base, _State())
    order = [
        index
        for kind in (BlockKind.SECTION, BlockKind.SONG)
        for index, block in enumerate(base.blocks)
        if block.kind is kind and whole.blocks[index] is not block
    ]
    if not order:
        return None
    drawn = rows_of(whole, meter(whole))
    started = meter.renders
    measured = roomy[1]
    height = measured.column_height - _SHORTER[0]
    limit = _limit(base, roomy, whole_songs=False)
    for count in range(1, len(order) + 1):
        some = set(order[:count])
        blocks = tuple(
            whole.blocks[index] if index in some else block
            for index, block in enumerate(base.blocks)
        )
        mixed = replace(base, blocks=blocks)
        mixed_rows = {key: n for key, n in rows.items() if key[0] not in some}
        mixed_rows.update({key: n for key, n in drawn.items() if key[0] in some})
        plan = plan_columns(
            mixed, mixed_rows, height, measured.columns, whole_songs=False, limit=limit
        )
        if plan is not None and plan.pages < measured.page_count:
            tries = started + len(_SHORTER) - meter.renders
            if tries <= 0:
                return None
            done = _planned(
                mixed, mixed_rows, roomy, broken, meter, limit, whole_songs=False, tries=tries
            )
            if done is not None:
                trims = _trim_notes(base, sorted(some))
                return done[0], done[1], [*trims, *done[2]]
    return None


def _trim_notes(base: Outline, indexes: list[int]) -> list[str]:
    """Return the note of every trim made in the blocks ``indexes``, in the order of spec 4."""
    notes: list[str] = []
    outline = base
    for step in range(1, 5):
        for index in indexes:
            trial = _trial(outline, step, index, _State())
            if trial is not None:
                outline = _replaced(outline, index, trial[0])
                notes.append(trial[1])
    return notes


def _wrap_notes(outline: Outline, rows: Rows) -> list[str]:
    """Name each road map line, label line and cue line of a song that takes two rows or more."""
    notes: list[str] = []
    for number, block in enumerate(outline.blocks):
        if block.kind is not BlockKind.SONG:
            continue
        header = True
        lines = [
            ((pi, li), line)
            for pi, p in enumerate(block.paragraphs)
            for li, line in enumerate(p.lines)
        ]
        for at, (spot, line) in enumerate(lines):
            label = label_of(line)
            header = header and label is None and not is_chord_line(line)
            count = rows.get((number, spot), 1)
            if count < 2:
                continue
            if label is not None:
                what = f"the cue at {label}"
            elif is_cue_only(line):
                what = "a cue line"
            elif header and at > 0 and not line.runs[0].italic:
                what = "the road map line"
            else:
                continue
            notes.append(
                f"{block.name}: {what} takes {count} lines; shorter words would save space"
            )
    return notes


def _column_firsts(measured: Measured) -> list[tuple[int, int]]:
    """Return each column a line with text starts in, and how many such lines start before it."""
    firsts: dict[int, int] = {}
    for count, spot in enumerate(sorted(measured.landings)):
        firsts.setdefault(measured.slot(measured.landings[spot].first), count)
    return sorted(firsts.items())


def _airy(outline: Outline, measured: Measured, broken: set[int]) -> tuple[Outline, int]:
    """Return ``outline`` with blank lines above songs that start under an item, and how many.

    ``broken`` holds the songs that had a column break before the planner ran; the others are
    left alone. In each column that ends at a break, or ends the file, the items from the lowest
    such song upward get one each while the column has the room (compaction spec, section 5).
    """
    spans = _spans(outline)
    paragraphs = outline.document().paragraphs
    starts = _starts(outline, measured)
    used = _used(measured)
    size = outline.sheet.body_pt
    line = row_height(size)
    texts = sorted(measured.landings)
    firsts = dict(_column_firsts(measured))
    chosen: list[int] = []
    for slot in sorted(firsts):  # a column holding only the rest of a line is left alone
        later = min((count for other, count in firsts.items() if other > slot), default=None)
        if later is not None:
            number = texts[later][0]
            if not paragraphs[number].column_break_before or texts[later - 1][0] == number:
                continue
        here = [
            index
            for index, start in enumerate(starts)
            if start == slot and spans[index].start > texts[firsts[slot]][0]
        ]
        songs = [
            index
            for index in here
            if index in broken and outline.blocks[index - 1].kind is not BlockKind.SONG
        ]
        if not songs:
            continue
        # The lowest row's part under its baseline is a quarter of its height at most.
        free = measured.column_height - used[slot] - line // 4 - _AIR_MARGIN
        for index in reversed([index for index in here if index <= songs[-1]]):
            if free < line:
                break
            chosen.append(index)
            free -= line
    blocks = list(outline.blocks)
    for index in chosen:
        blocks[index] = blank_before(blocks[index], size)
    return replace(outline, blocks=tuple(blocks)), len(chosen)


def _with_air(
    outline: Outline, measured: Measured, broken: set[int], meter: _Meter, notes: list[str]
) -> tuple[Outline, Measured]:
    """Add the blank lines of :func:`_airy` when one drawing shows that no column changes.

    When no drawing is left, the layout stays without them and nothing is reported: it is whole.
    """
    airy, count = _airy(outline, measured, broken)
    if not count:
        return outline, measured
    try:
        found = meter(airy)
    except _Spent:
        return outline, measured
    if found.page_count != measured.page_count or _column_firsts(found) != _column_firsts(measured):
        return outline, measured
    word = "line" if count == 1 else "lines"
    notes.append(f"added {count} blank {word} above songs that start under an item")
    return airy, found


def _compact(
    outline: Outline, measured: Measured, meter: _Meter, state: _State, *, whole_songs: bool
) -> tuple[Outline, Measured]:
    """Let the column planner save a page, or leave the roomy layout as it is.

    With ``whole_songs`` (the lyrics file) there are no trims, blank lines or notes on lines
    that wrap.

    Raises:
        FitError: A render failed, or its text is not the document's.

    """
    if state.first is None or measured.page_count < 2:
        return outline, measured
    first, drawn = state.first
    rows = rows_of(first, drawn)
    base = _without_song_breaks(first)
    broken = {i for i, block in enumerate(first.blocks) if base.blocks[i] is not block}
    roomy = (outline, measured)
    wraps = [] if whole_songs else _wrap_notes(first, rows)
    done: _Compacted | None = None
    try:
        limit = _limit(base, roomy, whole_songs=whole_songs)
        done = _planned(base, rows, roomy, broken, meter, limit, whole_songs=whole_songs)
        if done is None and not whole_songs:
            done = _trimmed_plan(base, rows, roomy, broken, meter)
    except _Spent as spent:
        state.notes.extend([spent.note, *wraps])
        return outline, measured
    pages = measured.page_count
    if done is None:
        state.notes.append(f"no column layout saves a page: the page count stayed at {pages}")
        state.notes.extend(wraps)
        return outline, measured
    new, found, notes = done
    if not whole_songs:
        new, found = _with_air(new, found, broken, meter, notes)
    notes.append(f"compacted the columns: {pages} pages to {found.page_count}")
    state.notes[:] = [*notes, *wraps]
    return new, found


def _lone_column(
    outline: Outline, measured: Measured, meter: _Meter, state: _State
) -> tuple[Outline, Measured]:
    """Move the left column of a last page that has only one to the right (spec 5).

    One render checks it: the page count must stay and the line must be in the right column,
    or the change is undone. When the page starts at a line a division cannot start at, the
    note says to check the layout. A spent bound or time limit leaves the layout as it was.

    Raises:
        FitError: The render failed, or its text is not the document's.

    """
    last = measured.page_count
    if last < 2 or measured.columns < 2:
        return outline, measured
    starts = [spot for spot, landing in measured.landings.items() if landing.first.page == last]
    on_page = [row for landing in measured.landings.values() for row in landing.rows]
    if not starts or any(row.column != 0 for row in on_page if row.page == last):
        return outline, measured
    first = min(starts)
    spans = _spans(outline)
    index = _block_index(spans, first[0])
    block = outline.blocks[index]
    spot = (first[0] - spans[index].start, first[1])
    points = division_points(block)
    line_there = block.paragraphs[spot[0]].lines[spot[1]]
    if spot[1] != 0 and spot not in points and not is_chord_line(line_there):
        state.notes.append(f"the last page holds one column; {CHECK_THE_LAYOUT}")
        return outline, measured
    moved = _replaced(outline, index, right_column(block, spot, outline.sheet.spacer_pt))
    try:
        found = meter(moved)
    except _Spent:
        return outline, measured
    line = _spans(moved)[index].start + spot[0] + 1 + (0 if spot[1] == 0 else 1)
    landing = found.landings.get((line, 0))
    if (
        found.page_count == last
        and landing is not None
        and landing.first.page == last
        and landing.first.column == 1
    ):
        state.notes.append("the last page's one column was moved to the right")
        return moved, found
    return outline, measured


def _with_song_breaks(outline: Outline) -> Outline:
    """Return ``outline`` with a column break before every song after the first."""
    blocks = list(outline.blocks)
    seen = False
    for index, block in enumerate(blocks):
        if block.kind is BlockKind.SONG:
            if seen:
                blocks[index] = with_break(block)
            seen = True
    return replace(outline, blocks=tuple(blocks))


def _refuse_empty(outline: Outline) -> None:
    """Raise FitError when the outline holds no paragraph: nothing in it can be measured."""
    if not outline.document().paragraphs:
        raise FitError("the file holds no text")


def fit_chords(
    outline: Outline, measure: Measure, *, clock: Callable[[], float] = time.monotonic
) -> Fitted:
    """Fit a combined chords file or a large print copy (spec sections 3 to 5).

    Raises:
        FitError: The file holds no text, a render failed, or its text is not the document's.

    """
    _refuse_empty(outline)
    outline = _with_song_breaks(outline)
    meter = _Meter(measure, clock)
    meter.allow(FIRST_PASS_RENDERS)
    state = _State()
    fitted, found = _first_pass(outline, meter, state, stanzas=False)
    if not state.stopped:
        pages = found.page_count
        if _second_pass_is_due(found):
            meter.allow(SECOND_PASS_RENDERS)
            fitted, found = _second_pass(fitted, found, meter, state)
        if found.page_count == pages:
            meter.allow(COMPACT_RENDERS)
            fitted, found = _compact(fitted, found, meter, state, whole_songs=False)
    meter.allow(1)
    fitted, found = _lone_column(fitted, found, meter, state)
    return Fitted(fitted.document(), tuple(state.notes), meter.renders)


def _starts(outline: Outline, measured: Measured) -> list[int | None]:
    """Return, for each block, the slot of its first drawn line (None with no text)."""
    starts: list[int | None] = []
    for span in _spans(outline):
        found = _landings_of(span, measured)
        starts.append(measured.slot(found[0][1].first) if found else None)
    return starts


def _candidates(outline: Outline, measured: Measured) -> list[int]:
    """Return the readings, hymns and songs that do not start a column (spec 6)."""
    result: list[int] = []
    for index, span in enumerate(_spans(outline)):
        block = outline.blocks[index]
        if block.kind not in (BlockKind.READING, BlockKind.HYMN, BlockKind.SONG):
            continue
        found = _landings_of(span, measured)
        if not found:
            continue
        slot = measured.slot(found[0][1].first)
        if any(
            measured.slot(row) == slot
            for spot, landing in measured.landings.items()
            if spot[0] < span.start
            for row in landing.rows
        ):
            result.append(index)
    return result


def _spread(
    outline: Outline, measured: Measured, meter: _Meter, state: _State
) -> tuple[Outline, Measured]:
    """Give the top candidates a blank line each, as many as keep the layout (spec 6).

    Raises:
        FitError: A render failed, or its text is not the document's.

    """
    candidates = _candidates(outline, measured)
    if not candidates:
        return outline, measured
    starts = _starts(outline, measured)
    base = crossings_by_block(outline, measured, stanzas=True)
    best = (0, outline, measured)

    def with_blanks(count: int) -> Outline:
        blocks = list(outline.blocks)
        for index in candidates[:count]:
            blocks[index] = blank_before(blocks[index], outline.sheet.body_pt)
        return replace(outline, blocks=tuple(blocks))

    def passes(count: int) -> bool:
        nonlocal best
        trial = with_blanks(count)
        found = meter(trial)
        ok = (
            found.page_count == measured.page_count
            and _starts(trial, found) == starts
            and not breaks_a_limit(trial, found, base, stanzas=True)
        )
        if ok:
            best = (count, trial, found)
        return ok

    try:
        total = len(candidates)
        if not passes(total):
            low, high = 0, total
            while high - low > 1:
                middle = (low + high) // 2
                if passes(middle):
                    low = middle
                else:
                    high = middle
    except _Spent:
        pass
    count, kept, kept_measured = best
    if count:
        word = "line" if count == 1 else "lines"
        state.notes.append(f"added {count} blank {word} to spread the page")
    return kept, kept_measured


def fit_lyrics(
    outline: Outline, measure: Measure, *, clock: Callable[[], float] = time.monotonic
) -> Fitted:
    """Fit a combined lyrics file: the first pass, then spread the page (spec section 6).

    No column break is added first: ``lyrics_outline`` starts every song printed in full
    with one.

    Raises:
        FitError: The file holds no text, a render failed, or its text is not the document's.

    """
    _refuse_empty(outline)
    meter = _Meter(measure, clock)
    meter.allow(FIRST_PASS_RENDERS)
    state = _State()
    fitted, found = _first_pass(outline, meter, state, stanzas=True)
    if not state.stopped:
        meter.allow(len(_SHORTER))
        fitted, found = _compact(fitted, found, meter, state, whole_songs=True)
        meter.allow(SPREAD_RENDERS)
        fitted, found = _spread(fitted, found, meter, state)
    return Fitted(fitted.document(), tuple(state.notes), meter.renders)

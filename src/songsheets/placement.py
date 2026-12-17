"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass
from itertools import pairwise

from songsheets.profile import (
    ALLOWANCE,
    MIN_CHORD_GAP_SPACES,
    MIN_LEAD_IN_INDENT_SPACES,
    SPACED_HYPHEN,
    TIGHT_CHORD_GAP_SPACES,
)


@dataclass(frozen=True)
class Widths:
    """Widths of the spacing pieces at one sheet's type size, in millipoints.

    ``space`` is a body-size space on the chord line; ``fine`` holds each fine space as
    (size in pt, width), smallest first; ``hyphen`` is the spaced hyphen ` - ` on the lyric line.
    """

    space: int
    fine: tuple[tuple[float, int], ...]
    hyphen: int

    def __post_init__(self) -> None:
        """Reject a width that is not a whole positive number, or a fine size that is not > 0."""
        widths: list[tuple[str, int]] = [("space", self.space), ("hyphen", self.hyphen)]
        sizes: list[tuple[str, float]] = []
        for size, width in self.fine:
            sizes.append((f"fine size {size}", size))
            widths.append((f"fine width at {size} pt", width))
        for width_name, width_value in widths:
            _require_whole(width_name, width_value)
        checked: list[tuple[str, float]] = [*widths, *sizes]
        for name, value in checked:
            if not value > 0:  # not ``<=``: NaN is neither
                raise ValueError(f"{name} must be positive, got {value}")


@dataclass(frozen=True)
class Gap:
    """The spaces typed before a chord: whole body spaces, then at most one fine space."""

    spaces: int
    fine_pt: float | None

    def width(self, widths: Widths) -> int:
        """Return how far this gap advances, in millipoints.

        Raises:
            ValueError: ``fine_pt`` is not one of the sizes in ``widths.fine``.

        """
        if self.fine_pt is None:
            return self.spaces * widths.space
        for size, fine in widths.fine:
            if size == self.fine_pt:
                return self.spaces * widths.space + fine
        available = [size for size, _ in widths.fine]
        raise ValueError(f"no fine space of {self.fine_pt} pt; available sizes: {available}")


def fill_gap(wanted: int, widths: Widths, *, min_spaces: int = 0) -> Gap:
    """Return the gap that lands closest to ``wanted`` millipoints (rule 2).

    The whole number of spaces that lands closest is used when it is no more than
    ``ALLOWANCE`` off. Otherwise the closest of some whole spaces plus one fine space is used,
    which can mean one whole space fewer. Never fewer than ``min_spaces`` whole spaces: where
    that minimum already overshoots, the minimum alone is the closest.
    """
    space = widths.space
    nearest = Gap(max(min_spaces, (2 * wanted + space) // (2 * space)), None)
    if abs(nearest.width(widths) - wanted) <= ALLOWANCE:
        return nearest
    # Each candidate is (miss, width, gap), so the width is computed once and breaks ties.
    candidates = [(abs(nearest.width(widths) - wanted), nearest.width(widths), nearest)]
    for size, fine in widths.fine:
        below = max(min_spaces, (wanted - fine) // space)
        for spaces in (below, below + 1):
            width = spaces * space + fine
            candidates.append((abs(width - wanted), width, Gap(spaces, size)))
    return min(candidates, key=lambda candidate: candidate[:2])[2]


@dataclass(frozen=True)
class ChordSpot:
    """One chord of a lyric line, as the caller measured it.

    ``width`` is the chord's own typeset width. ``offset`` is the width of the lyric text before
    its syllable (rule 1), or for a chord after the last word its wanted distance from the line
    start. ``word`` is the index of the word it sits over, None for a chord after the last word.
    ``break_at`` is, for a chord inside a word, the character index where its syllable starts;
    a chord with no word has none.

    Raises:
        ValueError: ``width`` is not positive, ``offset`` is negative, or either is not an int.

    """

    width: int
    offset: int
    word: int | None
    break_at: int | None = None

    def __post_init__(self) -> None:
        """Reject a chord with no width, a negative offset, or a width or offset not an int."""
        _require_whole("width", self.width)
        _require_whole("offset", self.offset)
        if self.width <= 0:
            raise ValueError(f"width must be positive, got {self.width}")
        if self.offset < 0:
            raise ValueError(f"offset must not be negative, got {self.offset}")


@dataclass(frozen=True)
class LineSpec:
    """One lyric line and its chords, measured at the sheet's own type size.

    ``lyric`` holds plain words with single spaces and ``word_starts`` the character index of
    each word. ``chords`` are in line order. ``space_lyric`` is the width of a regular space in
    the lyric's font, used for spreads, hyphen padding and the lead-in indent. ``lead_in`` is the
    width of a lead-in chord (rule 11), or None. ``trailing_run`` holds the widths of the chords
    and bar lines typed one space apart after the line's last chord, which heads the run
    (decision D28).

    Two chords may share a syllable (`Lo[A][E]rem`): the second cannot sit on it, so it is
    tightened and reported, never moved by a hyphen. A ``break_at`` must fall after the first
    letter of its word, on a letter of it. ``lead_in`` is searched for an indent in time
    proportional to ``lead_in / space_lyric`` plus ``Widths.space`` steps, so a caller keeps it
    to a real chord width.
    """

    lyric: str
    chords: tuple[ChordSpot, ...]
    word_starts: tuple[int, ...]
    lyric_width: int
    space_lyric: int
    column: int
    lead_in: int | None = None
    trailing_run: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        """Reject a bad space, lead-in or run width, and a chord pointing outside the line.

        Chords must come in lyric order, ``word_starts`` must be the start of each word of the
        lyric, and every width must be a whole number of millipoints. Not checked here: that a
        trailing run has a chord to head it (``layout_line`` does), and that ``lyric_width`` or
        the chord offsets agree with the lyric.
        """
        for name, value in [
            ("space_lyric", self.space_lyric),
            ("lyric_width", self.lyric_width),
            ("column", self.column),
        ]:
            _require_whole(name, value)
        if self.lead_in is not None:
            _require_whole("lead_in", self.lead_in)
        for number, width in enumerate(self.trailing_run, start=1):
            _require_whole(f"trailing_run item {number}", width)
        if self.space_lyric <= 0:
            raise ValueError(f"space_lyric must be positive, got {self.space_lyric}")
        starts = self.word_starts
        ascending = all(a < b for a, b in pairwise(starts))
        if not ascending or any(not 0 <= start < len(self.lyric) for start in starts):
            raise ValueError(
                "word_starts must ascend and start inside the lyric of"
                f" {len(self.lyric)} characters, got {starts}"
            )
        expected = tuple(
            index
            for index, letter in enumerate(self.lyric)
            if letter != " " and (index == 0 or self.lyric[index - 1] == " ")
        )
        if starts != expected:
            raise ValueError(
                f"word_starts must be the start of each word of the lyric, {expected}, got {starts}"
            )
        if self.lead_in is not None and self.lead_in <= 0:
            raise ValueError(f"lead_in must be positive, got {self.lead_in}")
        _require_positive_items("trailing_run", self.trailing_run)
        for number, chord in enumerate(self.chords, start=1):
            if chord.word is not None and not 0 <= chord.word < len(self.word_starts):
                raise ValueError(
                    f"chord {number} word {chord.word} is out of range"
                    f" for {len(self.word_starts)} words"
                )
            if chord.word is None and chord.break_at is not None:
                raise ValueError(
                    f"chord {number} has no word, so it cannot carry break_at {chord.break_at}"
                )
            if chord.break_at is not None and not 0 <= chord.break_at <= len(self.lyric):
                raise ValueError(
                    f"chord {number} break_at {chord.break_at} is outside"
                    f" the lyric of {len(self.lyric)} characters"
                )
            if chord.word is not None and chord.break_at is not None:
                first = self.word_starts[chord.word]
                last = self._word_end(chord.word) - 1
                if not first < chord.break_at <= last:
                    raise ValueError(
                        f"chord {number} break_at {chord.break_at} is not inside word"
                        f" {chord.word}, which has its letters at {first} to {last}"
                    )
        chars = [_syllable_char(self, chord) for chord in self.chords]
        for number, (before, after) in enumerate(pairwise(chars), start=2):
            if after < before:
                raise ValueError(
                    f"chord {number} sits over an earlier part of the lyric than chord {number - 1}"
                )

    def _word_end(self, word: int) -> int:
        """Return the index just past the last letter of word ``word``."""
        if word + 1 < len(self.word_starts):
            return self.word_starts[word + 1] - 1
        return len(self.lyric)


@dataclass(frozen=True)
class Placed:
    """Where one chord landed: its gap, its position, and its miss (positive is past).

    ``gap`` is measured from the end of the chord before it; ``position`` from the start of the
    line, counting any lead-in chord. ``miss`` is ``position`` less the chord's syllable in the
    lyric as printed.
    """

    gap: Gap
    position: int
    miss: int


@dataclass(frozen=True)
class LineLayout:
    """A laid-out line of a chord sheet.

    ``lyric`` is the lyric as printed, with its lead-in indent, spreads and spaced hyphens;
    ``indent`` is the number of regular spaces of that indent. A lead-in chord sits at the left
    edge with no gap and is not in ``chords``; ``chords`` match ``LineSpec.chords`` one for one,
    the first measured from the lead-in chord's end when there is one. ``run_gaps`` is the gap
    before each item of the trailing run. ``reports`` has one line per chord still more than
    ``ALLOWANCE`` off its syllable, numbered by its place in ``LineSpec.chords`` from 1 (the
    lead-in chord is not counted). ``width`` is the wider of the chord line and the lyric line.
    """

    lyric: str
    indent: int
    chords: tuple[Placed, ...]
    run_gaps: tuple[Gap, ...]
    reports: tuple[str, ...]
    width: int


@dataclass(frozen=True)
class _Insert:
    """Text added to the lyric before a character index, and its width."""

    at: int
    text: str
    width: int


def layout_line(spec: LineSpec, widths: Widths, *, has_room: bool | None = None) -> LineLayout:
    """Lay out one lyric line and its chords (rules 1 to 3, 9, 10 and 11).

    A crowded chord is fixed by spreading the lyric between words, else by tightening the gap,
    else by a spaced hyphen inside the word. Spreads and hyphens need room: the line with every
    one of them on it must fit the column, or none is used. ``has_room=True`` uses them anyway
    (the caller is going to cut the line); ``has_room=False`` never uses them. With
    ``has_room=None``, a result wider than ``spec.column`` means the line is to be cut (rule 6):
    lay it out again with ``has_room=True`` and cut that layout.

    A chord past the words (``word=None``) is placed where wanted, measured from the lyric as
    printed, so a spread earlier on the line moves it. The first one follows the chord before
    it, a lead-in chord included, by at least two spaces, even when that chord ends past the
    last letter (rules document 2.3, chord line item 5); one after another chord past the words
    may be one space after it, as in a run (2.4, item 3). It is never fixed with a spread or hyphen,
    and never reported. A lead-in chord (rule 11) indents the lyric.

    The guarantee: when the line is laid out, every chord over a word is within ``ALLOWANCE`` of
    its syllable in ``LineLayout.lyric`` or has a line in ``reports``. Each chord is measured
    again against the finished lyric, so a fix made for a later chord cannot hide a miss. A
    spaced hyphen is never put at or before an earlier chord's syllable, because that would
    move a chord already placed; two chords on one syllable are tightened and reported.

    Raises:
        ValueError: ``spec.trailing_run`` is set on a line with no chords, or no indent lets a
            chord over the first word follow the lead-in chord within the allowance.

    """
    if spec.trailing_run and not spec.chords:
        raise ValueError("a trailing run follows the line's last chord, and this line has none")
    if has_room is not False:
        fixed = _arrange(spec, widths, may_insert=True)
        if has_room or fixed.width <= spec.column:
            return fixed
    return _arrange(spec, widths, may_insert=False)


def layout_chord_only(chord_widths: tuple[int, ...]) -> tuple[Gap, ...]:
    """Return the gap before each chord or bar of a chord-only line.

    The first starts at the left edge; each one after it follows by one body space, whatever
    the widths. Not reported: whether the line fits a column.

    Raises:
        ValueError: a width in ``chord_widths`` is not positive.

    """
    _require_positive_items("chord_widths", chord_widths)
    return tuple(
        Gap(0 if index == 0 else TIGHT_CHORD_GAP_SPACES, None) for index in range(len(chord_widths))
    )


def _arrange(spec: LineSpec, widths: Widths, *, may_insert: bool) -> LineLayout:
    """Lay the line out, adding spreads and spaced hyphens only when ``may_insert``."""
    indent = _lead_in_indent(spec, widths)
    indent_width = indent * spec.space_lyric
    inserts: list[_Insert] = []
    x = 0 if spec.lead_in is None else spec.lead_in
    has_previous = spec.lead_in is not None
    previous_word: int | None = None
    previous_char: int | None = None
    previous_past_the_words = False
    gaps: list[Gap] = []
    positions: list[int] = []
    for chord in spec.chords:
        char = _syllable_char(spec, chord)
        syllable = chord.offset + indent_width + sum(i.width for i in inserts if i.at <= char)
        minimum = MIN_CHORD_GAP_SPACES if has_previous else 0
        gap = fill_gap(syllable - x, widths, min_spaces=minimum)
        # The first chord past the words keeps two spaces after the chord before it (a lead-in
        # chord included), however far that chord runs past the last letter (rules document
        # 2.3 item 5). Later ones are a run, one space apart when crowded (2.4 item 3).
        first_past_the_words = chord.word is None and has_previous and not previous_past_the_words
        if not first_past_the_words and x + gap.width(widths) - syllable > ALLOWANCE:
            gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
            overrun = x + widths.space - syllable
            insert = (
                _fix(spec, widths, chord, previous_word, previous_char, overrun)
                if may_insert
                else None
            )
            if insert is not None:
                inserts.append(insert)
                syllable += insert.width
                gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
        position = x + gap.width(widths)
        gaps.append(gap)
        positions.append(position)
        x = position + chord.width
        has_previous = True
        previous_word = chord.word
        previous_char = char
        previous_past_the_words = chord.word is None
    # Measure every chord again against the finished inserts (see the guarantee in layout_line).
    placed: list[Placed] = []
    reports: list[str] = []
    for number, (chord, gap, position) in enumerate(
        zip(spec.chords, gaps, positions, strict=True), start=1
    ):
        char = _syllable_char(spec, chord)
        syllable = chord.offset + indent_width + sum(i.width for i in inserts if i.at <= char)
        miss = position - syllable
        placed.append(Placed(gap, position, miss))
        if chord.word is not None and abs(miss) > ALLOWANCE:
            reports.append(
                f'Chord {number} on "{_quote(spec.lyric)}" sits {_points(abs(miss))} pt'
                f" {'past' if miss > 0 else 'short of'} its syllable"
            )
    run_gaps = tuple(Gap(TIGHT_CHORD_GAP_SPACES, None) for _ in spec.trailing_run)
    x += sum(widths.space + width for width in spec.trailing_run)
    lyric = spec.lyric
    for insert in sorted(inserts, key=lambda item: item.at, reverse=True):
        lyric = lyric[: insert.at] + insert.text + lyric[insert.at :]
    lyric_width = spec.lyric_width + indent_width + sum(i.width for i in inserts)
    return LineLayout(
        lyric=" " * indent + lyric,
        indent=indent,
        chords=tuple(placed),
        run_gaps=run_gaps,
        reports=tuple(reports),
        width=max(x, lyric_width),
    )


def _fix(
    spec: LineSpec,
    widths: Widths,
    chord: ChordSpot,
    previous_word: int | None,
    previous_char: int | None,
    overrun: int,
) -> _Insert | None:
    """Return the spread or spaced hyphen that brings a crowded chord within the allowance.

    ``overrun`` is how far past its syllable the chord would sit one whole space after the chord
    before it. A spread (rule 3 step 1) adds the fewest regular spaces before the chord's word;
    a spaced hyphen (step 3) goes at the syllable break, padded alternately after and before
    with the fewest regular spaces. None when tightening alone is enough or neither applies,
    and for a hyphen that would sit at or before the previous chord's syllable
    (``previous_char``), which would move a chord already placed.
    """
    beyond = overrun - ALLOWANCE
    if beyond <= 0 or chord.word is None:
        return None
    if chord.word != previous_word:
        count = -(-beyond // spec.space_lyric)
        return _Insert(spec.word_starts[chord.word], " " * count, count * spec.space_lyric)
    if chord.break_at is None or (previous_char is not None and chord.break_at <= previous_char):
        return None
    count = max(0, -(-(beyond - widths.hyphen) // spec.space_lyric))
    text = " " * (count // 2) + SPACED_HYPHEN + " " * (count - count // 2)
    return _Insert(chord.break_at, text, widths.hyphen + count * spec.space_lyric)


def _lead_in_indent(spec: LineSpec, widths: Widths) -> int:
    """Return the regular spaces a lead-in chord's line is indented by (rule 11).

    The fewest, at least two, that let a chord over the first word follow the lead-in chord by
    the normal gap and sit within the allowance. Two when no chord is over the first word: the
    line's first chord is then placed by rule 3 like any later chord. Zero for a line with no
    lead-in chord.

    Raises:
        ValueError: no indent works. The gap wanted grows by ``space_lyric`` per indent space.
            Once it is at least the minimum gap plus the widest fine space, neither the minimum
            nor the fine-space clamp in ``fill_gap`` binds, so what ``fill_gap`` picks depends
            only on the wanted gap modulo ``widths.space``. That remainder repeats within
            ``widths.space`` indents, so the search covers every indent up to that point and
            then one full period.

    """
    if spec.lead_in is None:
        return 0
    indent = MIN_LEAD_IN_INDENT_SPACES
    if not spec.chords or spec.chords[0].word != 0:
        return indent
    first = spec.chords[0]
    widest_fine = max((fine for _, fine in widths.fine), default=0)
    unclamped = MIN_CHORD_GAP_SPACES * widths.space + widest_fine
    # The offset is not negative, so it only moves the wanted gap further past the clamps.
    unclamped_from = (spec.lead_in + unclamped) // spec.space_lyric + 1
    for indent in range(MIN_LEAD_IN_INDENT_SPACES, unclamped_from + widths.space):
        syllable = first.offset + indent * spec.space_lyric
        gap = fill_gap(syllable - spec.lead_in, widths, min_spaces=MIN_CHORD_GAP_SPACES)
        if abs(spec.lead_in + gap.width(widths) - syllable) <= ALLOWANCE:
            return indent
    raise ValueError(
        f"no lyric indent lets chord 1 sit within {ALLOWANCE} of its syllable after the"
        " lead-in chord"
    )


def _require_whole(name: str, value: object) -> None:
    """Raise ValueError unless ``value`` is an int (a whole number of millipoints)."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} must be a whole number of millipoints, got {value}")


def _require_positive_items(field: str, values: tuple[int, ...]) -> None:
    """Raise ValueError naming ``field`` and the first item (from 1) that is not positive."""
    for number, value in enumerate(values, start=1):
        if value <= 0:
            raise ValueError(f"{field} item {number} must be positive, got {value}")


def _syllable_char(spec: LineSpec, chord: ChordSpot) -> int:
    """Return the character index of a chord's syllable; past the end for no word."""
    if chord.break_at is not None:
        return chord.break_at
    if chord.word is not None:
        return spec.word_starts[chord.word]
    return len(spec.lyric)


def _quote(lyric: str) -> str:
    """Return the first two words of a lyric, with an ellipsis when it has more."""
    words = lyric.split()
    return " ".join(words[:2]) + (" ..." if len(words) > 2 else "")


def _points(millipoints: int) -> str:
    """Return millipoints as points with two decimals, halves away from zero, no floats."""
    sign = "-" if millipoints < 0 else ""
    hundredths = (abs(millipoints) + 5) // 10
    return f"{sign}{hundredths // 100}.{hundredths % 100:02d}"

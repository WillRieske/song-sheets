"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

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
        """Reject a width or a fine-space size that is not positive."""
        named: list[tuple[str, float]] = [("space", self.space), ("hyphen", self.hyphen)]
        for size, width in self.fine:
            named.extend([(f"fine size {size}", size), (f"fine width at {size} pt", width)])
        for name, value in named:
            if value <= 0:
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
    ``break_at`` is, for a chord inside a word, the character index where its syllable starts.
    """

    width: int
    offset: int
    word: int | None
    break_at: int | None = None


@dataclass(frozen=True)
class LineSpec:
    """One lyric line and its chords, measured at the sheet's own type size.

    ``lyric`` holds plain words with single spaces and ``word_starts`` the character index of
    each word. ``chords`` are in line order. ``space_lyric`` is the width of a regular space in
    the lyric's font, used for spreads, hyphen padding and the lead-in indent. ``lead_in`` is the
    width of a lead-in chord (rule 11), or None. ``trailing_run`` holds the widths of the chords
    and bar lines typed one space apart after the line's last chord, which heads the run
    (decision D28).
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

        Not checked here: that a trailing run has a chord to head it (``layout_line`` does), and
        that ``lyric_width`` or the chord offsets agree with the lyric.
        """
        if self.space_lyric <= 0:
            raise ValueError(f"space_lyric must be positive, got {self.space_lyric}")
        if self.lead_in is not None and self.lead_in <= 0:
            raise ValueError(f"lead_in must be positive, got {self.lead_in}")
        _require_positive_items("trailing_run", self.trailing_run)
        for number, chord in enumerate(self.chords, start=1):
            if chord.word is not None and not 0 <= chord.word < len(self.word_starts):
                raise ValueError(
                    f"chord {number} word {chord.word} is out of range"
                    f" for {len(self.word_starts)} words"
                )
            if chord.break_at is not None and not 0 <= chord.break_at <= len(self.lyric):
                raise ValueError(
                    f"chord {number} break_at {chord.break_at} is outside"
                    f" the lyric of {len(self.lyric)} characters"
                )


@dataclass(frozen=True)
class Placed:
    """Where one chord landed: its gap, its position, and its miss (positive is past)."""

    gap: Gap
    position: int
    miss: int


@dataclass(frozen=True)
class LineLayout:
    """A laid-out line of a chord sheet.

    ``lyric`` is the lyric as printed, with its lead-in indent, spreads and spaced hyphens;
    ``indent`` is the number of regular spaces of that indent. A lead-in chord sits at the left
    edge with no gap; ``chords`` match ``LineSpec.chords`` one for one, the first measured from
    the lead-in chord's end when there is one. ``run_gaps`` is the gap before each item of the
    trailing run. ``reports`` has one line per chord still more than ``ALLOWANCE`` off its
    syllable. ``width`` is the wider of the chord line and the lyric line.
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
    printed, so a spread earlier on the line moves it; it follows the chord before it by one
    space when that chord is on the last word and ends past the last letter. It is never fixed
    with a spread or hyphen, and never reported. A lead-in chord (rule 11) indents the lyric.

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


def layout_chord_only(chord_widths: tuple[int, ...], widths: Widths) -> tuple[Gap, ...]:
    """Return the gap before each chord or bar of a chord-only line.

    The first starts at the left edge; each one after it follows by one body space, whatever
    the widths, so ``widths`` only fixes the sheet size the gaps belong to. Not reported:
    whether the line fits a column.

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
    placed: list[Placed] = []
    reports: list[str] = []
    x = 0 if spec.lead_in is None else spec.lead_in
    has_previous = spec.lead_in is not None
    previous_word: int | None = None
    last_word = len(spec.word_starts) - 1
    for number, chord in enumerate(spec.chords, start=1):
        char = _syllable_char(spec, chord)
        syllable = chord.offset + indent_width + sum(i.width for i in inserts if i.at <= char)
        lyric_end = spec.lyric_width + indent_width + sum(i.width for i in inserts)
        if chord.word is None and previous_word == last_word and x > lyric_end:
            gap = Gap(TIGHT_CHORD_GAP_SPACES, None)
        else:
            minimum = MIN_CHORD_GAP_SPACES if has_previous else 0
            gap = fill_gap(syllable - x, widths, min_spaces=minimum)
            if x + gap.width(widths) - syllable > ALLOWANCE:
                gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
                overrun = x + widths.space - syllable
                insert = _fix(spec, widths, chord, previous_word, overrun) if may_insert else None
                if insert is not None:
                    inserts.append(insert)
                    syllable += insert.width
                    gap = fill_gap(syllable - x, widths, min_spaces=TIGHT_CHORD_GAP_SPACES)
        position = x + gap.width(widths)
        miss = position - syllable
        placed.append(Placed(gap, position, miss))
        if chord.word is not None and abs(miss) > ALLOWANCE:
            reports.append(
                f'Chord {number} on "{_quote(spec.lyric)}" sits {_points(abs(miss))} pt'
                f" {'past' if miss > 0 else 'short of'} its syllable"
            )
        x = position + chord.width
        has_previous = True
        previous_word = chord.word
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
    spec: LineSpec, widths: Widths, chord: ChordSpot, previous_word: int | None, overrun: int
) -> _Insert | None:
    """Return the spread or spaced hyphen that brings a crowded chord within the allowance.

    ``overrun`` is how far past its syllable the chord would sit one whole space after the chord
    before it. A spread (rule 3 step 1) adds the fewest regular spaces before the chord's word;
    a spaced hyphen (step 3) goes at the syllable break, padded alternately after and before
    with the fewest regular spaces. None when tightening alone is enough or neither applies.
    """
    beyond = overrun - ALLOWANCE
    if beyond <= 0 or chord.word is None:
        return None
    if chord.word != previous_word:
        count = -(-beyond // spec.space_lyric)
        return _Insert(spec.word_starts[chord.word], " " * count, count * spec.space_lyric)
    if chord.break_at is None:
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

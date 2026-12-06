"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

from songsheets.profile import (
    ALLOWANCE,
    MIN_CHORD_GAP_SPACES,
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
    the lyric's font, used for spreads and hyphen padding.
    """

    lyric: str
    chords: tuple[ChordSpot, ...]
    word_starts: tuple[int, ...]
    lyric_width: int
    space_lyric: int
    column: int

    def __post_init__(self) -> None:
        """Reject a space width that is not positive, and a chord pointing outside the line."""
        if self.space_lyric <= 0:
            raise ValueError(f"space_lyric must be positive, got {self.space_lyric}")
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

    ``lyric`` is the lyric as printed, with its spreads and spaced hyphens. ``chords`` match
    ``LineSpec.chords`` one for one. ``reports`` has one line per chord still more than
    ``ALLOWANCE`` off its syllable. ``width`` is the wider of the chord line and the lyric line.
    """

    lyric: str
    chords: tuple[Placed, ...]
    reports: tuple[str, ...]
    width: int


@dataclass(frozen=True)
class _Insert:
    """Text added to the lyric before a character index, and its width."""

    at: int
    text: str
    width: int


def layout_line(spec: LineSpec, widths: Widths, *, has_room: bool | None = None) -> LineLayout:
    """Lay out one lyric line and its chords (rules 1 to 3, 9 and 10).

    A crowded chord is fixed by spreading the lyric between words, else by tightening the gap,
    else by a spaced hyphen inside the word. Spreads and hyphens need room: the line with every
    one of them on it must fit the column, or none is used. ``has_room=True`` uses them anyway
    (the caller is going to cut the line); ``has_room=False`` never uses them. With
    ``has_room=None``, a result wider than ``spec.column`` means the line is to be cut (rule 6):
    lay it out again with ``has_room=True`` and cut that layout.

    A chord past the words (``word=None``) is placed where wanted: it is never fixed with a
    spread or hyphen, and never reported.
    """
    if has_room is not False:
        fixed = _arrange(spec, widths, may_insert=True)
        if has_room or fixed.width <= spec.column:
            return fixed
    return _arrange(spec, widths, may_insert=False)


def _arrange(spec: LineSpec, widths: Widths, *, may_insert: bool) -> LineLayout:
    """Lay the line out, adding spreads and spaced hyphens only when ``may_insert``."""
    inserts: list[_Insert] = []
    placed: list[Placed] = []
    reports: list[str] = []
    x = 0
    has_previous = False
    previous_word: int | None = None
    for number, chord in enumerate(spec.chords, start=1):
        char = _syllable_char(spec, chord)
        syllable = chord.offset + sum(i.width for i in inserts if i.at <= char)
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
    lyric = spec.lyric
    for insert in sorted(inserts, key=lambda item: item.at, reverse=True):
        lyric = lyric[: insert.at] + insert.text + lyric[insert.at :]
    lyric_width = spec.lyric_width + sum(i.width for i in inserts)
    return LineLayout(
        lyric=lyric,
        chords=tuple(placed),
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

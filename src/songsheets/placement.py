"""Chord placement: turn "this chord sits over this syllable" into counts of spaces.

Section 5 of the design spec, rules 1, 2, 3, 9, 10 and 11. Every width is a whole number of
millipoints (thousandths of a point), so every comparison is exact. This module never measures
text: the caller hands it widths, which keeps it testable with exact numbers.
"""

from dataclasses import dataclass

from songsheets.profile import ALLOWANCE


@dataclass(frozen=True)
class Widths:
    """Widths of the spacing pieces at one sheet's type size, in millipoints.

    ``space`` is a body-size space on the chord line; ``fine`` holds each fine space as
    (size in pt, width), smallest first; ``hyphen`` is the spaced hyphen ` - ` on the lyric line.
    """

    space: int
    fine: tuple[tuple[float, int], ...]
    hyphen: int


@dataclass(frozen=True)
class Gap:
    """The spaces typed before a chord: whole body spaces, then at most one fine space."""

    spaces: int
    fine_pt: float | None

    def width(self, widths: Widths) -> int:
        """Return how far this gap advances, in millipoints."""
        fine = 0 if self.fine_pt is None else dict(widths.fine)[self.fine_pt]
        return self.spaces * widths.space + fine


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
    candidates = [nearest]
    for size, fine in widths.fine:
        below = max(min_spaces, (wanted - fine) // space)
        candidates.extend([Gap(below, size), Gap(below + 1, size)])
    return min(candidates, key=lambda gap: (abs(gap.width(widths) - wanted), gap.width(widths)))

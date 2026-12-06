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

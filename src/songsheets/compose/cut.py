"""The rule for cutting a line too wide for its column in two (rules document 2.9 item 7).

Shared by the large print chart built from a song source (``chordline``) and the large print
copy of a finished combined file (``large_print``), so the two cannot drift apart.
"""

from __future__ import annotations

import re

SHORTEST_HALF = 35
"""The least share of a line, in percent, that a cut after punctuation may leave."""

PUNCTUATION = (",", ";", ":", ".", "!", "?", chr(0x2013), chr(0x2014))
"""What a line is best cut after; the last two are the en dash and the em dash."""

CLOSING_QUOTES = "\"'" + chr(0x2019) + chr(0x201D)
"""Quotation marks that may stand between punctuation and the space after it."""

_LETTER = re.compile(r"\w")


def ends_punctuated(text: str) -> bool:
    """Whether ``text`` ends in punctuation a line is best cut after, a closing quote aside."""
    return text.rstrip(CLOSING_QUOTES)[-1:] in PUNCTUATION


def cut_rank(left: int, right: int, whole: int, punctuated: bool) -> tuple[bool, int]:
    """Return how good a cut is; a lower rank is a better cut.

    The best cut follows punctuation and leaves both halves long enough; after that, the
    halves most nearly equal win. ``left`` and ``right`` are the halves' widths and ``whole``
    the uncut line's, in one unit.
    """
    long_enough = min(left, right) * 100 >= whole * SHORTEST_HALF
    return (not (punctuated and long_enough), abs(left - right))


def capital_at(text: str) -> int | None:
    """Return the index of the first letter or digit of ``text``, where a capital goes."""
    found = _LETTER.search(text)
    return None if found is None else found.start()

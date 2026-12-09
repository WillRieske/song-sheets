"""Clean a lyric line for a song source (spec sections 4.1 and 5, rule 10).

A spaced hyphen between two parts of a word (``lo - rem``) is removed and the parts joined; a
hyphen with no spaces (``lorem-ipsum``) is part of the word and is kept; a hyphen at the end of
the line is left. A run of spaces, tabs and no-break spaces becomes one space, zero-width
spaces go, spaces at either end go, and a straight or modifier-letter apostrophe becomes a
curly one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CURLY_APOSTROPHE = chr(0x2019)
_APOSTROPHES = str.maketrans({chr(0x2BC): CURLY_APOSTROPHE, "'": CURLY_APOSTROPHE})
_ZERO_WIDTH = frozenset({chr(0x200B), chr(0xFEFF), chr(0x2060)})
_SPACED_HYPHEN = re.compile(r"(?<=[^\W\d_]) +- +(?=[^\W\d_])")


@dataclass(frozen=True)
class CleanLyric:
    """A cleaned lyric and where each character of the raw lyric went.

    ``index[i]`` is the position in ``text`` of raw character ``i``, or of the next character
    kept when ``i`` was dropped; ``index[len(raw)]`` is ``len(text)``. ``joined`` counts the
    words joined at spaced hyphens; ``end_hyphen`` says the line ends in a hyphen.
    """

    text: str
    index: tuple[int, ...]
    joined: int
    end_hyphen: bool


def clean_lyric(raw: str) -> CleanLyric:
    """Return ``raw`` cleaned for a song source, with the map from raw to clean positions."""
    text = "".join(" " if char.isspace() else char for char in raw.translate(_APOSTROPHES))
    dropped = [char in _ZERO_WIDTH for char in text]
    joined = 0
    previous_end = -1
    for match in _SPACED_HYPHEN.finditer(text):
        dropped[match.start() : match.end()] = [True] * (match.end() - match.start())
        if previous_end < 0 or " " in text[previous_end : match.start()]:
            joined += 1
        previous_end = match.end()
    out: list[str] = []
    index: list[int] = []
    for position, char in enumerate(text):
        index.append(len(out))
        if dropped[position] or (char == " " and (not out or out[-1] == " ")):
            continue
        out.append(char)
    while out and out[-1] == " ":
        out.pop()
    index.append(len(out))
    size = len(out)
    return CleanLyric(
        text="".join(out),
        index=tuple(min(position, size) for position in index),
        joined=joined,
        end_hyphen=raw.rstrip().endswith("-"),
    )

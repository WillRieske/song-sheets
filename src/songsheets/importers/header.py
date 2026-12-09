"""Read a chart's road map line: road map, tempo and ``Key:`` (spec section 4.1, rules 2.2).

The line is ``V1-C-V2-C    72 bpm       Key: G``; any part may be missing. A part that cannot
be read is listed in ``unread`` and never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN = r"(?:[A-Z]+\d*|[A-Z][a-z]{1,2}\d*)"
_ROADMAP = re.compile(rf"^\s*(?P<roadmap>{_TOKEN}(?:-{_TOKEN})+|[A-Z]{{1,4}}\d?)(?=\s|$)")
_TEMPO = re.compile(r"(?P<tempo>\d+(?:\s*-\s*\d+)?)\s*bpm\b", re.IGNORECASE)
_KEY = re.compile(r"\bKey:\s*(?P<key>(?-i:[A-G][#b]?m?)(?![\w#]))?", re.IGNORECASE)


@dataclass(frozen=True)
class HeaderLine:
    """The parts of a road map line.

    ``key`` is the key written after ``Key:``, or ``None`` when there is no ``Key:`` or
    nothing after it; ``has_key_field`` says a ``Key:`` was there. ``unread`` names each part
    that was not read (``tempo``, or ``text``), never its words.
    """

    roadmap: str | None
    tempo: str | None
    key: str | None
    has_key_field: bool
    unread: tuple[str, ...]


def read_header_line(text: str) -> HeaderLine | None:
    """Return the parts of a road map line, or ``None`` when it holds none of them."""
    roadmap = _ROADMAP.match(text)
    tempo = _TEMPO.search(text)
    key = _KEY.search(text)
    if roadmap is None and tempo is None and key is None:
        return None
    if roadmap is not None and "-" not in roadmap["roadmap"] and tempo is None and key is None:
        return None
    left = text
    for found in (roadmap, tempo, key):
        if found is not None:
            left = left.replace(found.group(0), " ", 1)
    unread: list[str] = []
    if left.strip():
        unread.append("tempo" if re.search(r"bpm", left, re.IGNORECASE) else "text")
    return HeaderLine(
        roadmap=roadmap["roadmap"] if roadmap is not None else None,
        tempo=re.sub(r"\s+", "", tempo["tempo"]) if tempo is not None else None,
        key=key["key"] if key is not None and key["key"] else None,
        has_key_field=key is not None,
        unread=tuple(unread),
    )

"""Read a chart's road map line: road map, tempo and ``Key:`` (spec section 4.1, rules 2.2).

The line is ``V1-C-V2-C    72 bpm       Key: G``; any part may be missing. A part that cannot
be read is listed in ``unread`` and never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN = r"(?:[A-Z]+\d*|[A-Z][a-z]{1,2}\d*)"
_DASHES = "-" + chr(0x2013) + chr(0x2014)  # a hyphen, an en dash or an em dash
_SEPARATOR = rf"\s*[{_DASHES}]\s*"
_MANY = rf"{_TOKEN}(?:{_SEPARATOR}{_TOKEN})+"
_ROADMAP_FIRST = re.compile(rf"^\s*(?P<roadmap>{_MANY}|[A-Z]{{1,4}}\d?)(?=\s|$)")
_ROADMAP_ELSEWHERE = re.compile(rf"(?<!\S)(?P<roadmap>{_MANY})(?=\s|$)")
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


def _hyphenated(roadmap: str) -> str:
    """Return a road map written with spaces or long dashes between its tokens, hyphen-joined."""
    return re.sub(rf"\s*[{_DASHES}]\s*", "-", roadmap)


def read_header_line(text: str) -> HeaderLine | None:
    """Return the parts of a road map line, or ``None`` when it holds none of them."""
    roadmap = _ROADMAP_FIRST.match(text) or _ROADMAP_ELSEWHERE.search(text)
    tempo = _TEMPO.search(text)
    key = _KEY.search(text)
    if roadmap is None and tempo is None and key is None:
        return None
    single = roadmap is not None and "-" not in _hyphenated(roadmap["roadmap"])
    if single and tempo is None and key is None:
        return None
    left = text
    spans = sorted(found.span() for found in (roadmap, tempo, key) if found is not None)
    for start, end in reversed(spans):
        left = left[:start] + " " + left[end:]
    unread: list[str] = []
    if left.strip():
        unread.append("tempo" if re.search(r"bpm", left, re.IGNORECASE) else "text")
    return HeaderLine(
        roadmap=_hyphenated(roadmap["roadmap"]) if roadmap is not None else None,
        tempo=re.sub(r"\s+", "", tempo["tempo"]) if tempo is not None else None,
        key=key["key"] if key is not None else None,
        has_key_field=key is not None,
        unread=tuple(unread),
    )

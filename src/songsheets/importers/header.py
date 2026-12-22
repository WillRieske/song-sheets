"""Read a chart's road map line: road map, tempo and ``Key:`` (spec section 4.1, rules 2.2).

The line is ``V1-C-V2-C    72 bpm       Key: G``; any part may be missing. A part that cannot
be read is listed in ``unread`` and never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TOKEN = r"(?:[A-Z]+\d*\*?|[A-Z][a-z]{1,2}\d*|(?:[A-Z]\*?)+)"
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
    rest: str = field(default="", compare=False)
    """The text left when the parts are taken out, trimmed; the authors, on an authors line."""


def _hyphenated(roadmap: str) -> str:
    """Return a road map written with spaces or long dashes between its tokens, hyphen-joined."""
    return re.sub(rf"\s*[{_DASHES}]\s*", "-", roadmap)


def leftover(text: str) -> str:
    """Return ``text`` with its road map, tempo and ``Key:`` taken out, trimmed."""
    roadmap = _ROADMAP_FIRST.match(text) or _ROADMAP_ELSEWHERE.search(text)
    spans = sorted(
        found.span() for found in (roadmap, _TEMPO.search(text), _KEY.search(text)) if found
    )
    for start, end in reversed(spans):
        text = text[:start] + " " + text[end:]
    return re.sub(r"\s+", " ", text).strip()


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
        rest=re.sub(r"\s+", " ", left).strip(),
    )


_CAPO = re.compile(r"\bcapo\s*\d+", re.IGNORECASE)
_TIME_SIGNATURE = re.compile(r"\b\d+/\d+\b")
_PARENTHESES = re.compile(r"\([^)]*\)")
_NOT_AUTHORS = re.compile(r"(?:tune:|vv\.)", re.IGNORECASE)
_EDGE = " ,;~"


def dropped_from_authors(rest: str) -> tuple[str, ...]:
    """Return what :func:`authors_in` takes out: ``capo``, ``time signature``, ``parentheses``."""
    found = (
        ("capo", _CAPO),
        ("time signature", _TIME_SIGNATURE),
        ("parentheses", _PARENTHESES),
    )
    return tuple(name for name, pattern in found if pattern.search(rest))


def authors_in(rest: str) -> str | None:
    """Return the authors in the text beside a tempo or ``Key:``, or ``None`` when there are none.

    A ``capo N``, a time signature and text in parentheses are taken out first. Text that starts
    with ``tune:`` or ``vv.`` is not authors, and neither is text left with no word in it.
    """
    text = rest.strip()
    if _NOT_AUTHORS.match(text):
        return None
    for pattern in (_CAPO, _TIME_SIGNATURE, _PARENTHESES):
        text = pattern.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(_EDGE + " ")
    return text if re.search(r"[^\W\d_]", text) else None

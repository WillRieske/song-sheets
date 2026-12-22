"""Read a chart's CCLI line into the song number, the copyright and the authors (spec 4.1).

The shapes read are the ones the catalog has: ``CCLI Song # N`` followed by the copyright,
with authors sometimes in the same line (``w. by ...``, or after a colon straight after the
number), and ending in ``CCLI License # N``, ``CCLI License: #N`` or ``CCLI License No. N``.
The copyright is kept as written, `` - `` included, without its copyright sign (the build
adds it). A line in any other shape gives ``None``, so nothing from it lands in ``{copyright}``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

COPYRIGHT_SIGN = chr(0xA9)
_LICENSE = re.compile(
    r"\s*CCLI\s+License\s*(?::\s*#?|#|No\.?)\s*(?P<number>\d+)\s*$", re.IGNORECASE
)
_SONG = re.compile(r"^CCLI\s+Song\s*(?:#|No\.?)\s*(?P<number>\d+)", re.IGNORECASE)
_SIGN = re.compile(rf"{COPYRIGHT_SIGN}|\(c\)", re.IGNORECASE)
# What a copyright or authors text must not hold: a license label in any spelling or a number sign
# with digits. Such a line is refused whole, so a license number is never kept (spec 7.1a).
_LEFTOVER = re.compile(r"\blicen[cs]e[ds]?\b|\blic\.|\bCCLI\b|#\s*\d", re.IGNORECASE)
_WRITTEN_BY = re.compile(r"\bw\.\s*by\b", re.IGNORECASE)
_LONG_NUMBER = re.compile(r"\d{6,}")
_PERMISSION = re.compile(r"\b(?:use[ds]?|permission)\b", re.IGNORECASE)


@dataclass(frozen=True)
class CcliLine:
    """The parts of a CCLI line. ``license`` is read only to be compared, never kept."""

    ccli: str | None
    copyright: str | None
    composer: str | None
    license: str | None = field(repr=False)


def _authors_and_rest(rest: str) -> tuple[str | None, str]:
    """Split the authors off ``rest``; return (authors, what is left)."""
    if rest.startswith(":"):
        sign = _SIGN.search(rest)
        cut = sign.start() if sign is not None else len(rest)
        return rest[1:cut].strip(" ,;") or None, rest[cut:]
    written = _WRITTEN_BY.search(rest)
    if written is None:
        return None, rest
    before, after = rest[: written.start()].strip(), rest[written.end() :]
    sign = _SIGN.search(after)
    cut = sign.start() if sign is not None else len(after)
    return after[:cut].strip(" ,;") or None, f"{before} {after[cut:]}".strip()


def read_ccli_line(text: str) -> CcliLine | None:
    """Return the parts of a CCLI line, or ``None`` when it is in a shape not read."""
    rest = " ".join(text.split())
    license_match = _LICENSE.search(rest)
    license_number = license_match["number"] if license_match is not None else None
    if license_match is not None:
        rest = rest[: license_match.start()]
    song = _SONG.match(rest)
    ccli = song["number"] if song is not None else None
    if song is not None:
        rest = rest[song.end() :]
    composer, rest = _authors_and_rest(rest.strip())
    rest = rest.strip()
    copyright_text = None
    if rest:
        sign = _SIGN.match(rest)
        if sign is None:
            return None
        copyright_text = rest[sign.end() :].strip() or None
    if ccli is None and copyright_text is None:
        return None
    if any(_LEFTOVER.search(part) for part in (copyright_text, composer) if part is not None):
        return None
    return CcliLine(ccli=ccli, copyright=copyright_text, composer=composer, license=license_number)


def credits_authors(text: str) -> str | None:
    """Return a line among the credits as the authors, or ``None`` when it cannot be.

    It cannot when it speaks of use or permission, or holds what a CCLI line must not keep (a
    license label, a number sign with digits, six digits in a row), so a license number never
    becomes authors.
    """
    authors = " ".join(text.split())
    if (
        not authors
        or _PERMISSION.search(authors)
        or _LEFTOVER.search(authors)
        or _LONG_NUMBER.search(authors)
    ):
        return None
    return authors

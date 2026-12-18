"""A hymnal's index: each hymn's number, first line and tune, kept in the user's Songs folder.

The index is made from listing pages the user saved from hymnary.org in a browser; this
module never requests a page itself.

Terms: not checked (2026-12-18).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

MIN_START = 8
"""A title must have this many letters and digits before it may match a first line's start."""

__all__ = [
    "MIN_START",
    "Hymn",
    "Listing",
    "Match",
    "find",
    "index_path",
    "opening",
    "parse_listing",
    "read_index",
    "write_text",
]


@dataclass(frozen=True)
class Hymn:
    """One hymn of a hymnal: its number, its first line and its tune's name."""

    number: str
    first_line: str
    tune: str


@dataclass(frozen=True)
class Listing:
    """What one saved page held: its hymns, and how many rows it had to leave out."""

    hymns: tuple[Hymn, ...]
    skipped: int


@dataclass(frozen=True)
class Match:
    """What an index says about a title.

    ``number`` is set only by an exact match of the title to a first line. ``guess`` is the
    one hymn whose first line the title only starts: a hint for the person, never a number.
    ``note`` says why a title that starts several first lines got nothing.
    """

    number: str | None
    guess: Hymn | None = None
    note: str | None = None


class _Rows(HTMLParser):
    """Collect each table row's cells as (tag, text) pairs, tag being ``td`` or ``th``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, str]]] = []
        self._tag = ""
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._tag = tag
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self.rows:
            self.rows[-1].append((self._tag, " ".join("".join(self._cell).split())))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_listing(html: str) -> Listing:
    """Read one saved listing page: its hymn rows, and a count of the rows left out.

    A hymn row has an all-digit number in its first cell and a first line in its second.
    A row of three or more cells whose first cell is a ``td`` with text but is not a hymn
    (``133a``, or no first line) is counted as skipped. Heading rows (``th`` cells) and the
    short rows above them are neither.

    The table's shape is assumed, not checked against a saved real page: each hymn is one
    ``tr`` whose cells are the number (plain ASCII digits, possibly inside a link), the first
    line and, optionally, the tune, in that order; rows above the column headings have fewer
    than three cells and the heading row's cells are ``th``.
    """
    parser = _Rows()
    parser.feed(html)
    hymns = []
    skipped = 0
    for cells in parser.rows:
        texts = [text for _, text in cells]
        if len(texts) >= 2 and texts[0].isascii() and texts[0].isdigit() and texts[1]:
            hymns.append(Hymn(texts[0], texts[1], texts[2] if len(texts) > 2 else ""))
        elif len(cells) >= 3 and cells[0][0] == "td" and texts[0]:
            skipped += 1
    return Listing(tuple(hymns), skipped)


def index_path(songs_root: Path, code: str) -> Path:
    """Return where the index of hymnal ``code`` is kept under the Songs folder."""
    return songs_root / "__About, Other" / "Hymnals" / f"{code.upper()}.tsv"


def write_text(hymns: Sequence[Hymn]) -> str:
    """Return an index file's text: one hymn a line, tab between number, first line and tune."""
    return "".join(f"{hymn.number}\t{hymn.first_line}\t{hymn.tune}\n" for hymn in hymns)


def read_index(path: Path) -> tuple[Hymn, ...]:
    """Read an index file; a line with fewer than two fields is skipped.

    Raises:
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    hymns = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) >= 2 and fields[0]:
            tune = fields[2] if len(fields) > 2 else ""
            hymns.append(Hymn(fields[0], fields[1], tune))
    return tuple(hymns)


def _key(text: str) -> str:
    """Reduce a title or a first line to its letters and digits in one case."""
    return "".join(character for character in text.casefold() if character.isalnum())


def opening(first_line: str) -> str:
    """Return a first line's first two words: the most a message may quote (rule 7.1)."""
    return " ".join(first_line.split()[:2])


def find(title: str, hymns: Sequence[Hymn]) -> Match:
    """Find the hymn a song's title names, by the hymns' first lines.

    Only an exact match of letters and digits gives a number. A title of at least
    ``MIN_START`` letters and digits that only starts exactly one first line gives no
    number, but names that hymn as a ``guess``. A title that starts several gives no number
    and a ``note`` listing them (numbers and first two words only); anything else gives
    nothing.
    """
    key = _key(title)
    if not key:
        return Match(None)
    exact = [hymn for hymn in hymns if _key(hymn.first_line) == key]
    if len(exact) == 1:
        return Match(exact[0].number)
    starts = exact or (
        [hymn for hymn in hymns if _key(hymn.first_line).startswith(key)]
        if len(key) >= MIN_START
        else []
    )
    if len(starts) == 1:
        return Match(None, starts[0])
    if starts:
        listed = "; ".join(f"{hymn.number} ({opening(hymn.first_line)}...)" for hymn in starts)
        return Match(
            None, note=f"the title starts more than one hymn's first line, so no number: {listed}"
        )
    return Match(None)

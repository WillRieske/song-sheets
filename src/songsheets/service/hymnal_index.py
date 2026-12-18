"""A hymnal's index: each hymn's number, first line and tune, kept in the user's Songs folder.

The index is made from listing pages the user saved from hymnary.org in a browser; this
module never requests a page itself.

Terms (read 2026-12-18): hymnary.org's robots.txt allows the ``/hymnal/`` listing pages and
asks for 5 seconds between requests; the site has no terms-of-use page and no export. A
security check (JavaScript) refuses pages fetched by a script, so pages are saved from a
browser. The parser was checked against real TWC pages the same day.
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


_BREAKS = frozenset({"br", "p", "div"})
"""Tags that end a line of text in a cell: the words either side are separate words."""
_CELLS = frozenset({"td", "th"})
_IGNORED = frozenset({"script", "style"})
"""Tags whose contents are code, not text."""


class _Table:
    """The rows of one table so far, and the cell being read."""

    def __init__(self) -> None:
        self.rows: list[list[tuple[str, str]]] = []
        self.row: list[tuple[str, str]] | None = None
        self.tag = ""
        self.cell: list[str] | None = None

    def end_cell(self) -> None:
        """Close the open cell, if any, into the open row."""
        if self.cell is not None and self.row is not None:
            self.row.append((self.tag, " ".join("".join(self.cell).split())))
        self.cell = None

    def end_row(self) -> None:
        """Close the open cell and the open row, if any."""
        self.end_cell()
        if self.row is not None:
            self.rows.append(self.row)
        self.row = None


class _Rows(HTMLParser):
    """Collect each table row's cells as (tag, text) pairs, tag being ``td`` or ``th``.

    A cell is closed by its end tag, by the next ``td``, ``th`` or ``tr`` and by the end of
    its row, because pages often leave those end tags out. A table inside a cell has rows of
    its own, which are collected too; its text is not part of the cell around it.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, str]]] = []
        self._tables: list[_Table] = []
        self._ignored = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORED:
            self._ignored += 1
        elif tag == "table":
            self._tables.append(_Table())
        elif not self._tables:
            return
        elif tag == "tr":
            self._tables[-1].end_row()
            self._tables[-1].row = []
        elif tag in _CELLS:
            table = self._tables[-1]
            table.end_cell()
            if table.row is not None:
                table.tag = tag
                table.cell = []
        elif tag in _BREAKS and self._tables[-1].cell is not None:
            self._tables[-1].cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORED:
            self._ignored = max(0, self._ignored - 1)
        elif not self._tables:
            return
        elif tag in _CELLS:
            self._tables[-1].end_cell()
        elif tag == "tr":
            self._tables[-1].end_row()
        elif tag == "table":
            table = self._tables.pop()
            table.end_row()
            self.rows.extend(table.rows)
        elif tag in _BREAKS and self._tables[-1].cell is not None:
            self._tables[-1].cell.append(" ")

    def close(self) -> None:
        super().close()
        while self._tables:
            table = self._tables.pop()
            table.end_row()
            self.rows.extend(table.rows)

    def handle_data(self, data: str) -> None:
        if self._tables and not self._ignored and self._tables[-1].cell is not None:
            self._tables[-1].cell.append(data)


def parse_listing(html: str) -> Listing:
    """Read one saved listing page: its hymn rows, and a count of the rows left out.

    A hymn row has an all-digit number in its first cell and a first line with a letter in
    its second. A row of three or more cells whose first cell is a ``td`` with text but is
    not a hymn (``133a``, no first line, or page numbers such as ``1 2 3``) is counted as
    skipped. Heading rows (``th`` cells) and the short rows above them are neither.

    The table's shape is assumed, not checked against a saved real page: each hymn is one
    ``tr`` whose cells are the number (plain ASCII digits, possibly inside a link), the first
    line and, optionally, the tune, in that order; rows above the column headings have fewer
    than three cells and the heading row's cells are ``th``. End tags may be missing, and a
    ``br``, ``p`` or ``div`` inside a cell is a space.
    """
    parser = _Rows()
    parser.feed(html)
    parser.close()
    hymns = []
    skipped = 0
    for cells in parser.rows:
        texts = [text for _, text in cells]
        if (
            len(texts) >= 2
            and texts[0].isascii()
            and texts[0].isdigit()
            and any(character.isalpha() for character in texts[1])
        ):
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
    number, but names that hymn as a ``guess``. A title that matches or starts several
    first lines gives no number and a ``note`` listing them (numbers and first two words
    only); anything else gives nothing.
    """
    key = _key(title)
    if not key:
        return Match(None)
    keyed = [(_key(hymn.first_line), hymn) for hymn in hymns]
    exact = [hymn for first, hymn in keyed if first == key]
    if len(exact) == 1:
        return Match(exact[0].number)
    starts = exact or (
        [hymn for first, hymn in keyed if first.startswith(key)] if len(key) >= MIN_START else []
    )
    if len(starts) == 1:
        return Match(None, starts[0])
    if starts:
        listed = "; ".join(f"{hymn.number} ({opening(hymn.first_line)}...)" for hymn in starts)
        why = (
            "more than one hymn has this first line"
            if exact
            else "the title starts more than one hymn's first line"
        )
        return Match(None, note=f"{why}, so no number: {listed}")
    return Match(None)

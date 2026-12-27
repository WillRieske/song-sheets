"""Read where each line of a drawn file landed: its page, column and baseline.

The caller renders a document and passes the characters Ghostscript read from the PDF;
:func:`measured` joins them to the document's own lines, in order, so it can say which row of
which column each line starts and ends on. Nothing here renders or writes a file. No message
quotes a word of a song or a reading, only a paragraph and a line number.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from songsheets import profile
from songsheets.docx_io import Document, Footer, PageSetup
from songsheets.render.positions import Page

_SAME_ROW = 5_500
"""The most a baseline may sit below its row's and still be on it, in millipoints."""
_FOOTER_LINE = 150
"""A footer's line is about 1.15 of its size tall; this is its size times 150 millipoints."""


class FitError(Exception):
    """Fitting cannot go on: a render failed, or the drawn text is not the document's."""


@dataclass(frozen=True)
class Row:
    """One drawn line of text: its page (from 1), column (from 0) and baseline (millipoints)."""

    page: int
    column: int
    baseline: int


@dataclass(frozen=True)
class Landing:
    """Where one line of the document was drawn: its rows, first to last (never empty)."""

    rows: tuple[Row, ...]

    @property
    def first(self) -> Row:
        """Return the row the line starts on."""
        return self.rows[0]

    @property
    def last(self) -> Row:
        """Return the row the line ends on."""
        return self.rows[-1]


@dataclass(frozen=True)
class Measured:
    """A drawn document: its page count and where every line with text landed.

    ``landings`` is keyed by paragraph index and line index, both from 0. ``column_top`` and
    ``column_height`` are the text area's top and height, in millipoints.
    """

    page_count: int
    landings: Mapping[tuple[int, int], Landing]
    columns: int
    column_top: int
    column_height: int

    def slot(self, row: Row) -> int:
        """Return the row's column counted through the file: page 1's first column is 0."""
        return (row.page - 1) * self.columns + row.column


def _footer_size(footer: Footer) -> float:
    """Return the largest size, in points, that the footer draws."""
    sizes = [run.size for run in footer.center]
    if footer.page_number_size is not None:
        sizes.append(footer.page_number_size)
    return max(sizes, default=0.0)


def text_area(page: PageSetup, footer: Footer | None) -> tuple[int, int, int | None]:
    """Return the text area's top and height, and the footer's band, all in millipoints.

    The band is the baseline below which a character is the footer's, or None with no footer.
    """
    scale = profile.TWIPS_TO_MILLIPOINTS
    top = page.margin_top * scale
    bottom = (page.page_height - page.margin_bottom) * scale
    if footer is None:
        return top, bottom - top, None
    size = _footer_size(footer)
    band = (page.page_height - page.footer_distance) * scale - round(size * 1000)
    bottom = min(bottom, band - round(size * _FOOTER_LINE))
    return top, bottom - top, band


def _column_of(page: PageSetup, left: int) -> int:
    """Return the column, from 0, that a character starting at ``left`` is in."""
    scale = profile.TWIPS_TO_MILLIPOINTS
    count = max(page.columns, 1)
    inside = page.page_width - page.margin_left - page.margin_right
    width = (inside - (count - 1) * page.column_gap) // count
    first = page.margin_left * scale
    pitch = (width + page.column_gap) * scale
    half_gap = page.column_gap * scale // 2
    return min(max((left - first + half_gap) // pitch, 0), count - 1)


def measured(document: Document, pages: Sequence[Page]) -> Measured:
    """Return where each line of ``document`` landed in the drawn ``pages``.

    The drawn characters that are not white space, and not the footer's, must be the
    document's own, in order.

    Raises:
        FitError: A line was not drawn as the file has it, or more text was drawn than it holds.

    """
    top, height, band = text_area(document.page, document.footer)
    drawn = [
        (page.number, char)
        for page in pages
        for char in page.chars
        if not char.text.isspace() and (band is None or char.baseline <= band)
    ]
    at = 0
    landings: dict[tuple[int, int], Landing] = {}
    for number, paragraph in enumerate(document.paragraphs):
        for index, line in enumerate(paragraph.lines):
            rows: list[Row] = []
            for letter in "".join(run.text for run in line.runs):
                if letter.isspace():
                    continue
                if at >= len(drawn) or drawn[at][1].text != letter:
                    raise FitError(
                        f"paragraph {number + 1}, line {index + 1} was not drawn as the file has it"
                    )
                page_number, char = drawn[at]
                at += 1
                column = _column_of(document.page, char.left)
                current = rows[-1] if rows else None
                if (
                    current is None
                    or current.page != page_number
                    or current.column != column
                    or char.baseline - current.baseline > _SAME_ROW
                ):
                    rows.append(Row(page_number, column, char.baseline))
                else:
                    rows[-1] = Row(page_number, column, max(current.baseline, char.baseline))
            if rows:
                landings[(number, index)] = Landing(tuple(rows))
    if at != len(drawn):
        raise FitError("more text was drawn than the file holds")
    return Measured(
        page_count=len(pages),
        landings=landings,
        columns=max(document.page.columns, 1),
        column_top=top,
        column_height=height,
    )

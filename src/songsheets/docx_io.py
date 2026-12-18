"""Read house-format Word chord charts into paragraphs, lines and formatted runs.

A house chart is one paragraph whose lines end in manual line breaks, with every format set
directly on the runs. This module keeps exactly what the house format uses (font, size, bold,
italic, superscript, the format of each line break, column breaks, page setup, the packet
footer) and counts what it cannot carry. It imports nothing else from the package.

``Document.left_behind`` counts, by these keys, each place the file holds something the model
cannot carry (a count is also the sign that a size or format may have been read wrongly):

- Text: ``underlined text``, ``colored text``, ``highlights``, ``hidden text``,
  ``strikethrough``, ``subscript``, ``capitals``, ``tabs``, ``symbols``, ``comments``,
  ``footnotes``, ``pictures``, ``links``, ``fields`` (a footer field other than the page number).
- Paragraphs: ``alignment``, ``indents``, ``space before``, ``lists``, ``fixed line heights``,
  ``section breaks``, ``page breaks`` (a page break, or a break-before setting).
- Whole file: ``tables``, ``content controls`` (in the body; the footer's is not counted, since
  the model footer has one), ``footers`` (a footer the file names but does not hold, and each
  footer beyond the one default footer: first-page, even-page or a second default),
  ``headers`` (each page header the section names; the model has none).
- Named styles: ``styles`` (text that gets its size from a style, directly or through a style
  it is based on, which is read at the file's default size) and ``style formatting`` (bold,
  italic, superscript or a font given by a style, which is read from the run only).
- Values out of range: ``sizes out of range`` (a ``w:sz`` that is negative or above 3276
  half-points, Word's largest, read as if not given) and ``page setup out of range`` (a page
  size, margin, distance, column count or column gap outside its range, read as Word's
  default). A size of 0 is read as not given and is not counted.

A tab in a run's text is dropped and counted under ``tabs``. A reader that needs the gap
(``notes``, where a reading may hold a tab) passes ``tab_text=" "`` to ``read_docx`` or
``from_bytes``; the tab is then read as that text and still counted.
The importers pass a marker character (a private-use one) as ``tab_text`` so that they can
name the lines that held a tab.
"""

import io
import math
import posixpath
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat
from xml.sax.saxutils import escape

# Each namespace address is written once; the reader uses it as a tag prefix (in braces) and
# the writer as plain text in attributes.
_URI_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_URI_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_URI_PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_W = "{" + _URI_W + "}"
_R = "{" + _URI_R + "}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_PACKAGE_REL = "{" + _URI_PACKAGE_REL + "}"
# A real chart's parts are 6 to 30 KB, and reading cost grows with the element count: a 4 MiB part
# of empty paragraphs took 9 s and a 2 MiB one 112 MB, so 8 MiB is still hundreds of times a real
# part while keeping a bomb to seconds, not minutes.
MAX_PART_BYTES = 8 * 1024 * 1024  # most one XML part may unpack to (a guard against zip bombs)
MAX_FILE_BYTES = 32 * 1024 * 1024  # largest .docx read_docx opens
_OFF_VALUES = ("0", "false", "off")
_PICTURE_TAGS = (_W + "drawing", _W + "pict", _W + "object", _MC + "AlternateContent")
# The sane range for what a file may hold. Word's largest text is 1638 pt (3276 half-points);
# no page, margin or gap is near a million twentieths of a point (694 inches); Word allows 45
# columns, and 100 leaves room. A value outside its range is read as not given and counted.
_MAX_HALF_POINTS = 3276
_MAX_TWIPS = 1_000_000
_MAX_COLUMNS = 100
_BUILT_IN_SIZE = 10.0  # Word's size when a file names none anywhere
_FALLBACK_FONT = "Calibri"  # a run whose font comes from a theme we do not read


class DocxError(ValueError):
    """A Word file cannot be read, or a document cannot be written as one."""


@dataclass(frozen=True)
class Run:
    """A stretch of text with one format. ``size`` is in points and always resolved."""

    text: str
    size: float
    bold: bool = False
    italic: bool = False
    superscript: bool = False
    font: str = "Arial"


@dataclass(frozen=True)
class Line:
    """One line of a paragraph and the format of the break (or paragraph mark) that ends it.

    An empty line is as tall as its break, so the break's size is kept.
    """

    runs: tuple[Run, ...]
    break_size: float
    break_bold: bool = False
    break_italic: bool = False


@dataclass(frozen=True)
class Paragraph:
    """Lines ended by manual breaks; the last line is ended by the paragraph mark.

    A column break is only ever the first thing in a paragraph, because LibreOffice ignores
    one in the middle. ``spacing_after`` and ``line_spacing`` are twentieths of a point (a
    ``line_spacing`` of 240 is single). A read always gives whole numbers: the spacing really in
    force, resolved through the paragraph's style and the file's defaults. ``None`` is allowed
    for a paragraph built in code and is written as 0 pt after and single spacing.
    """

    lines: tuple[Line, ...]
    column_break_before: bool = False
    spacing_after: int | None = 0
    line_spacing: int | None = 240


@dataclass(frozen=True)
class PageSetup:
    """Page size, margins and columns in twentieths of a point (the house format by default)."""

    page_width: int = 12240
    page_height: int = 15840
    margin_top: int = 432
    margin_bottom: int = 288
    margin_left: int = 288
    margin_right: int = 288
    columns: int = 2
    column_gap: int = 144
    header_distance: int = 720
    footer_distance: int = 720


@dataclass(frozen=True)
class Footer:
    """The packet footer: text centered, the page number right-aligned (rules 1.5 item 4).

    ``page_number_size`` is ``None`` for a footer with no page number.
    """

    center: tuple[Run, ...]
    page_number_size: float | None


@dataclass(frozen=True)
class Document:
    """A whole file. ``left_behind`` counts what the file holds that this model cannot carry.

    ``left_behind`` is information about the file that was read, so it is left out of
    equality: a document and the document read back from its bytes compare equal.
    """

    paragraphs: tuple[Paragraph, ...]
    page: PageSetup
    footer: Footer | None = None
    default_size: float = 11.0
    left_behind: dict[str, int] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class _Format:
    """The resolved format of one run element."""

    size: float
    bold: bool
    italic: bool
    superscript: bool
    font: str

    def run(self, text: str) -> Run:
        """Make a run of ``text`` in this format."""
        return Run(
            text=text,
            size=self.size,
            bold=self.bold,
            italic=self.italic,
            superscript=self.superscript,
            font=self.font,
        )


@dataclass(frozen=True)
class _SpacingStyles:
    """The paragraph spacing a file sets outside its paragraphs: defaults and named styles.

    ``after`` and ``line`` are what a paragraph gets when nothing else says (the file's
    ``w:pPrDefault``, else 0 pt after and single). ``by_style`` holds each paragraph style's own
    spacing (``None`` for a part it does not set) and ``based_on`` the style each is based on.
    """

    after: int = 0
    line: int = 240
    by_style: dict[str, tuple[int | None, int | None]] = field(default_factory=dict)
    based_on: dict[str, str] = field(default_factory=dict)
    default_id: str | None = None
    _cache: dict[str, tuple[int, int]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def resolve(self, style_id: str | None, own: tuple[int | None, int | None]) -> tuple[int, int]:
        """Return the spacing in force: defaults, then the style chain (base first), then own.

        Each style's result is kept, so a chain of any length is walked once in all. A chain
        that loops back on itself ends where it started to repeat.
        """
        start = style_id or self.default_id
        after, line = self._resolved(start) if start else (self.after, self.line)
        return (after if own[0] is None else own[0], line if own[1] is None else own[1])

    def _resolved(self, start: str) -> tuple[int, int]:
        """Return the spacing a style gives (its chain, base first), filling ``_cache``."""
        path: list[str] = []
        position: dict[str, int] = {}
        current: str | None = start
        while current and current not in self._cache and current not in position:
            position[current] = len(path)
            path.append(current)
            current = self.based_on.get(current)
        base = (self.after, self.line)
        if current and current in position:  # the chain loops: its loop is read all around
            head = path[: position[current]]
            loop = path[position[current] :]
            base = self._resolve_loop(loop)
        elif current:
            base = self._cache[current]
            head = path
        else:
            head = path
        for link in reversed(head):
            style_after, style_line = self.by_style.get(link, (None, None))
            base = (
                base[0] if style_after is None else style_after,
                base[1] if style_line is None else style_line,
            )
            self._cache[link] = base
        return self._cache[start]

    def _resolve_loop(self, loop: list[str]) -> tuple[int, int]:
        """Cache the spacing of each style in a loop; return the first one's."""
        size = len(loop)
        after, line = self.after, self.line
        for index in range(2 * size - 1, -1, -1):  # twice around, so each sees the whole loop
            style_after, style_line = self.by_style.get(loop[index % size], (None, None))
            after = after if style_after is None else style_after
            line = line if style_line is None else style_line
            if index < size:
                self._cache[loop[index]] = (after, line)
        return self._cache[loop[0]]


@dataclass
class _Context:
    """What reading needs from the whole file: its defaults and the running left-behind counts.

    ``sized_styles`` holds the ids of the styles that set a size (directly or through a style they
    are based on), apart from the default
    paragraph style (whose size is already the default). ``formatted_styles`` holds the ids of the
    styles that set bold, italic, superscript or a font, which the reader takes from the run only.
    Text that names one of either is counted. A tab in a run is read as ``tab_text`` (nothing, by
    default).
    """

    default_size: float
    default_font: str
    sized_styles: frozenset[str] = frozenset()
    formatted_styles: frozenset[str] = frozenset()
    spacing: _SpacingStyles = field(default_factory=_SpacingStyles)
    left: Counter[str] = field(default_factory=Counter)
    tab_text: str = ""

    def format_of(self, rpr: ET.Element | None, *, count: bool) -> _Format:
        """Resolve a run's properties; ``count`` also tallies formatting that cannot be kept."""
        half = _half_points_of(rpr, self.left) if rpr is not None else None
        font = _font_name(rpr.find(_W + "rFonts")) if rpr is not None else None
        vert = rpr.find(_W + "vertAlign") if rpr is not None else None
        if count and rpr is not None:
            self._count_unsupported(rpr)
        return _Format(
            size=half / 2 if half else self.default_size,
            bold=_is_on(rpr, "b"),
            italic=_is_on(rpr, "i"),
            superscript=vert is not None and vert.get(_W + "val") == "superscript",
            font=font or self.default_font,
        )

    def count_style(self, style_id: str | None) -> None:
        """Tally a use of a named style whose size or format the reader does not resolve."""
        if style_id in self.sized_styles:
            self.left["styles"] += 1
        if style_id in self.formatted_styles:
            self.left["style formatting"] += 1

    def count_paragraph(self, ppr: ET.Element) -> None:
        """Tally paragraph properties the model cannot carry."""
        alignment = ppr.find(_W + "jc")
        if alignment is not None and alignment.get(_W + "val", "left") not in ("left", "start"):
            self.left["alignment"] += 1
        indent = ppr.find(_W + "ind")
        if indent is not None and any(_is_nonzero(value) for value in indent.attrib.values()):
            self.left["indents"] += 1
        if _number(ppr.find(_W + "spacing"), "before", 0):
            self.left["space before"] += 1
        numbering = ppr.find(f"{_W}numPr/{_W}numId")
        if numbering is not None and numbering.get(_W + "val") != "0":
            self.left["lists"] += 1
        if _is_on(ppr, "pageBreakBefore"):
            self.left["page breaks"] += 1

    def _count_unsupported(self, rpr: ET.Element) -> None:
        """Tally what a run has that the model cannot carry (the house format never uses it)."""
        style = rpr.find(_W + "rStyle")
        self.count_style(style.get(_W + "val") if style is not None else None)
        for tag, key in _RUN_TOGGLES:
            if _is_on(rpr, tag):
                self.left[key] += 1
        vert = rpr.find(_W + "vertAlign")
        if vert is not None and vert.get(_W + "val") == "subscript":
            self.left["subscript"] += 1
        underline = rpr.find(_W + "u")
        if underline is not None and underline.get(_W + "val", "single") != "none":
            self.left["underlined text"] += 1
        color = rpr.find(_W + "color")
        if color is not None and color.get(_W + "val") not in (None, "auto", "000000"):
            self.left["colored text"] += 1
        highlight = rpr.find(_W + "highlight")
        if highlight is not None and highlight.get(_W + "val") != "none":
            self.left["highlights"] += 1


# Run toggles the model cannot carry, and what each is counted as.
_RUN_TOGGLES = (
    ("vanish", "hidden text"),
    ("strike", "strikethrough"),
    ("dstrike", "strikethrough"),
    ("caps", "capitals"),
    ("smallCaps", "capitals"),
)


def _is_nonzero(value: str) -> bool:
    """Whether an attribute value is a whole number other than zero."""
    try:
        return int(value) != 0
    except ValueError:
        return False


def _int_attr(element: ET.Element | None, name: str) -> int | None:
    """Read a ``w:`` attribute as a whole number, or ``None`` if absent or not a number."""
    if element is None:
        return None
    try:
        return int(element.get(_W + name) or "")
    except ValueError:
        return None


def _half_points_of(rpr: ET.Element, left: Counter[str]) -> int | None:
    """Read a run's ``w:sz`` in half-points, or ``None`` if not given, 0 or out of range.

    A size that is negative or above ``_MAX_HALF_POINTS`` is counted under ``sizes out of range``.
    """
    half = _int_attr(rpr.find(_W + "sz"), "val")
    if half is not None and not 0 <= half <= _MAX_HALF_POINTS:
        left["sizes out of range"] += 1
        return None
    return half or None


def _number(element: ET.Element | None, name: str, default: int) -> int:
    """Read a ``w:`` attribute as a whole number, or return ``default``."""
    value = _int_attr(element, name)
    return default if value is None else value


def _is_on(rpr: ET.Element | None, tag: str) -> bool:
    """Whether a toggle such as bold is on in these run properties."""
    element = rpr.find(_W + tag) if rpr is not None else None
    return element is not None and element.get(_W + "val") not in _OFF_VALUES


def _iter_runs(parent: ET.Element) -> Iterator[ET.Element]:
    """Yield every run under a paragraph, including those inside links, in document order."""
    for child in parent:
        if child.tag == _W + "r":
            yield child
        elif child.tag != _W + "pPr":
            yield from _iter_runs(child)


def _font_name(fonts: ET.Element | None) -> str | None:
    """Return the font a fonts element names for ordinary letters (a fallback for a theme font)."""
    if fonts is None:
        return None
    named = fonts.get(_W + "ascii") or fonts.get(_W + "hAnsi")
    if named:
        return named
    return _FALLBACK_FONT if any(key.endswith("Theme") for key in fonts.attrib) else None


def _spacing_of(ppr: ET.Element | None) -> tuple[int | None, int | None]:
    """Read the after and line spacing a ``w:pPr`` sets (a fixed line height counts as none)."""
    spacing = ppr.find(_W + "spacing") if ppr is not None else None
    line = _int_attr(spacing, "line")
    if spacing is not None and spacing.get(_W + "lineRule", "auto") != "auto":
        line = None
    return _int_attr(spacing, "after"), line


@dataclass(frozen=True)
class _Style:
    """One style of styles.xml, with the parts of it the reader looks at."""

    kind: str
    is_default: bool
    based_on: str | None
    rpr: ET.Element | None
    ppr: ET.Element | None


def _style_table(styles: ET.Element | None) -> dict[str, _Style]:
    """Read every style of styles.xml once, by id (a later style of the same id wins)."""
    table: dict[str, _Style] = {}
    if styles is None:
        return table
    for style in styles.iter(_W + "style"):
        kind = style.get(_W + "type", "")
        parent = style.find(_W + "basedOn")
        table[style.get(_W + "styleId", "")] = _Style(
            kind=kind,
            is_default=kind == "paragraph" and style.get(_W + "default") == "1",
            based_on=None if parent is None else parent.get(_W + "val", ""),
            rpr=style.find(_W + "rPr"),
            ppr=style.find(_W + "pPr"),
        )
    return table


def _spacing_styles(styles: ET.Element | None, table: dict[str, _Style]) -> _SpacingStyles:
    """Read the default paragraph spacing and each paragraph style's spacing from styles.xml."""
    if styles is None:
        return _SpacingStyles()
    after, line = _spacing_of(styles.find(f"{_W}docDefaults/{_W}pPrDefault/{_W}pPr"))
    paragraph_styles = {i: s for i, s in table.items() if s.kind == "paragraph"}
    return _SpacingStyles(
        after=0 if after is None else after,
        line=240 if line is None else line,
        by_style={i: _spacing_of(s.ppr) for i, s in paragraph_styles.items()},
        based_on={i: s.based_on for i, s in paragraph_styles.items() if s.based_on is not None},
        default_id=next((i for i, s in paragraph_styles.items() if s.is_default), None),
    )


def _through_chain(table: dict[str, _Style], own: set[str]) -> tuple[frozenset[str], bool]:
    """Find the styles that reach one of the ``own`` styles through their ``basedOn`` chain.

    The first result is the ids of the styles (the default paragraph style apart) that are in
    ``own`` or are based, however far up, on a style in it. The second says whether the default
    paragraph style is based on a style in ``own``. Each style is settled once, so the time
    grows with the number of styles however long the chains are; a chain that loops back on
    itself is read as far as the loop.
    """
    reaches: dict[str, bool] = {}

    def settle(start: str | None) -> bool:
        if not start:  # a style with no id cannot be named, so nothing reaches it
            return False
        path: list[str] = []
        position: dict[str, int] = {}
        current: str | None = start
        while current and current not in reaches and current not in position:
            position[current] = len(path)
            path.append(current)
            style = table.get(current)
            current = style.based_on if style is not None else None
        found = False
        head = path
        if current and current in position:  # a loop: every style in it sees all of it
            head = path[: position[current]]
            loop = path[position[current] :]
            found = any(link in own for link in loop)
            for link in loop:
                reaches[link] = found
        elif current:
            found = reaches[current]
        for link in reversed(head):
            found = found or link in own
            reaches[link] = found
        return reaches[start]

    reaching = frozenset(i for i, s in table.items() if not s.is_default and settle(i))
    default_id = next((i for i, s in table.items() if s.is_default), None)
    parent = table[default_id].based_on if default_id is not None else None
    return reaching, bool(parent) and settle(parent)


def _sets_unread_format(rpr: ET.Element | None, *, font: bool) -> bool:
    """Whether run properties set bold, italic, superscript or (if ``font``) a font."""
    if rpr is None:
        return False
    vert = rpr.find(_W + "vertAlign")
    return (
        _is_on(rpr, "b")
        or _is_on(rpr, "i")
        or (vert is not None and vert.get(_W + "val") == "superscript")
        or (font and rpr.find(_W + "rFonts") is not None)
    )


def _unresolved_styles(
    table: dict[str, _Style],
) -> tuple[frozenset[str], bool, frozenset[str], bool]:
    """Find what the reader cannot resolve through named styles.

    The results are: the ids of the styles that give a size (in their own run properties or in
    any style they are based on); whether the default paragraph style is based on one; the ids
    of the styles that give bold, italic, superscript or a font the same way; and whether the
    default paragraph style does (through its own bold, italic or superscript, which the
    reader does not take from a style, or through any style it is based on).
    """
    sized = {
        i
        for i, s in table.items()
        if not s.is_default and s.rpr is not None and s.rpr.find(_W + "sz") is not None
    }
    formatted = {
        i for i, s in table.items() if not s.is_default and _sets_unread_format(s.rpr, font=True)
    }
    sized_styles, default_sized = _through_chain(table, sized)
    formatted_styles, default_based = _through_chain(table, formatted)
    default_own = any(
        s.is_default and _sets_unread_format(s.rpr, font=False) for s in table.values()
    )
    return sized_styles, default_sized, formatted_styles, default_based or default_own


def _style_defaults(
    styles: ET.Element | None, table: dict[str, _Style], left: Counter[str]
) -> tuple[float, str]:
    """Return the size and font text with no style of its own gets.

    They are the document defaults, then the default paragraph style's own. A size out of
    range is counted in ``left``.
    """
    size, font = _BUILT_IN_SIZE, _FALLBACK_FONT
    if styles is None:
        return size, font
    defaults = styles.find(f"{_W}docDefaults/{_W}rPrDefault/{_W}rPr")
    sources = [] if defaults is None else [defaults]
    sources += [s.rpr for s in table.values() if s.is_default and s.rpr is not None]
    for rpr in sources:
        half = _half_points_of(rpr, left)
        if half:
            size = half / 2
        font = _font_name(rpr.find(_W + "rFonts")) or font
    return size, font


class _ParagraphReader:
    """Builds the paragraphs held by one ``w:p`` element (several if it holds column breaks)."""

    def __init__(self, spacing_after: int | None, line_spacing: int | None):
        self._spacing = (spacing_after, line_spacing)
        self.paragraphs: list[Paragraph] = []
        self._lines: list[Line] = []
        self._runs: list[Run] = []
        self._column_first = False

    def add_text(self, text: str, fmt: _Format) -> None:
        """Add text to the current line."""
        if text:
            self._runs.append(fmt.run(text))

    def end_line(self, fmt: _Format) -> None:
        """End the current line with a break of the given format."""
        self._lines.append(
            Line(
                runs=tuple(self._runs),
                break_size=fmt.size,
                break_bold=fmt.bold,
                break_italic=fmt.italic,
            )
        )
        self._runs = []

    def column_break(self, fmt: _Format) -> None:
        """Start a new column here: a break at the very start, or a split of the paragraph.

        A second break in a row splits too, leaving an empty paragraph for the empty column.
        """
        if not self._lines and not self._runs and not self._column_first:
            self._column_first = True
            return
        self.end_line(fmt)
        self._finish()
        self._column_first = True

    def finish(self, mark: _Format) -> None:
        """End the paragraph: its last line is ended by the paragraph mark."""
        self.end_line(mark)
        self._finish()

    def _finish(self) -> None:
        """Store the lines collected so far as one paragraph."""
        after, line = self._spacing
        self.paragraphs.append(
            Paragraph(
                lines=tuple(self._lines),
                column_break_before=self._column_first,
                spacing_after=after,
                line_spacing=line,
            )
        )
        self._lines = []
        self._column_first = False


def _read_run(run: ET.Element, reader: _ParagraphReader, context: _Context) -> None:
    """Feed one run's text, breaks and unsupported content to the paragraph reader."""
    fmt = context.format_of(run.find(_W + "rPr"), count=True)
    text = ""
    for child in run:
        tag = child.tag
        if tag == _W + "t":
            text += child.text or ""
        elif tag in (_W + "br", _W + "cr"):
            kind = child.get(_W + "type", "textWrapping") if tag == _W + "br" else "textWrapping"
            if kind == "page":
                context.left["page breaks"] += 1
                continue
            reader.add_text(text, fmt)
            text = ""
            if kind == "column":
                reader.column_break(fmt)
            else:
                reader.end_line(fmt)
        elif tag == _W + "tab":
            context.left["tabs"] += 1
            text += context.tab_text
        elif tag in (_W + "sym", _W + "noBreakHyphen", _W + "softHyphen", _W + "ptab"):
            context.left["symbols"] += 1
        elif tag in _PICTURE_TAGS:
            context.left["pictures"] += 1
        elif tag == _W + "commentReference":
            context.left["comments"] += 1
        elif tag == _W + "footnoteReference":
            context.left["footnotes"] += 1
    reader.add_text(text, fmt)


def _read_paragraph(paragraph: ET.Element, context: _Context) -> list[Paragraph]:
    """Read one ``w:p`` into paragraphs, resolving every size against the file's default."""
    ppr = paragraph.find(_W + "pPr")
    spacing = ppr.find(_W + "spacing") if ppr is not None else None
    if spacing is not None and spacing.get(_W + "lineRule", "auto") != "auto":
        context.left["fixed line heights"] += 1
    if ppr is not None and ppr.find(_W + "sectPr") is not None:
        context.left["section breaks"] += 1
    style = ppr.find(_W + "pStyle") if ppr is not None else None
    style_id = style.get(_W + "val") if style is not None else None
    context.count_style(style_id)
    if ppr is not None:
        context.count_paragraph(ppr)
    for _ in paragraph.iter(_W + "hyperlink"):
        context.left["links"] += 1
    for _ in paragraph.iter(_W + "sdt"):
        context.left["content controls"] += 1
    after, line_spacing = context.spacing.resolve(style_id, _spacing_of(ppr))
    reader = _ParagraphReader(after, line_spacing)
    for run in _iter_runs(paragraph):
        _read_run(run, reader, context)
    mark = ppr.find(_W + "rPr") if ppr is not None else None
    reader.finish(context.format_of(mark, count=False))
    return reader.paragraphs


def _page_value(
    element: ET.Element | None, name: str, default: int, left: Counter[str], *, low: int, high: int
) -> int:
    """Read a page value, or ``default`` (counted if it was given) when outside ``low..high``."""
    value = _int_attr(element, name)
    if value is None:
        return default
    if not low <= value <= high:
        left["page setup out of range"] += 1
        return default
    return value


def _read_page(sect: ET.Element | None, left: Counter[str]) -> PageSetup:
    """Read the page setup from the body's section properties (Word's defaults if absent).

    A value outside its range (a page size or column count below 1, a negative margin, distance
    or gap, or any above the maximum) is read as Word's default and counted in ``left``.
    """
    if sect is None:
        sect = ET.Element(_W + "sectPr")
    size, margin, cols = sect.find(_W + "pgSz"), sect.find(_W + "pgMar"), sect.find(_W + "cols")

    def twips(element: ET.Element | None, name: str, default: int, low: int = 0) -> int:
        return _page_value(element, name, default, left, low=low, high=_MAX_TWIPS)

    return PageSetup(
        page_width=twips(size, "w", 12240, 1),
        page_height=twips(size, "h", 15840, 1),
        margin_top=twips(margin, "top", 1440),
        margin_bottom=twips(margin, "bottom", 1440),
        margin_left=twips(margin, "left", 1440),
        margin_right=twips(margin, "right", 1440),
        columns=_page_value(cols, "num", 1, left, low=1, high=_MAX_COLUMNS),
        column_gap=twips(cols, "space", 720),
        header_distance=twips(margin, "header", 720),
        footer_distance=twips(margin, "footer", 720),
    )


def _iter_field_runs(
    parent: ET.Element, simple: ET.Element | None = None
) -> Iterator[tuple[ET.Element, ET.Element | None]]:
    """Yield every run under a paragraph with the ``w:fldSimple`` element it sits in, if any."""
    for child in parent:
        if child.tag == _W + "r":
            yield child, simple
        elif child.tag == _W + "fldSimple":
            yield from _iter_field_runs(child, child)
        elif child.tag != _W + "pPr":
            yield from _iter_field_runs(child, simple)


class _FooterScan:
    """Walks the runs of a footer paragraph, keeping the text and the page number's size.

    Text is kept by the number of tabs before it. A field (simple or complex) holds no text of
    its own to keep; one whose instruction starts with ``PAGE`` gives the page number's size,
    and any other field is counted.
    """

    def __init__(self, context: _Context) -> None:
        self._context = context
        self.pieces: dict[int, list[Run]] = {}
        self.tabs = 0
        self.page_size: float | None = None
        self._depth = 0
        self._simple: ET.Element | None = None
        self._instruction = ""
        self._field_size: float | None = None

    def feed(self, run: ET.Element, simple: ET.Element | None) -> None:
        """Take in one run, and the ``w:fldSimple`` around it, if any."""
        if simple is not self._simple:
            self.close_field()
            self._simple = simple
            self._instruction = "" if simple is None else simple.get(_W + "instr", "")
        fmt = self._context.format_of(run.find(_W + "rPr"), count=True)
        in_field = self._depth > 0 or simple is not None
        for child in run:
            if child.tag == _W + "fldChar":
                in_field = True
                kind = child.get(_W + "fldCharType")
                if kind == "begin" and self._depth == 0:
                    self.close_field()
                self._depth += 1 if kind == "begin" else -1 if kind == "end" else 0
            elif child.tag == _W + "instrText":
                in_field = True
                self._instruction += child.text or ""
            elif child.tag == _W + "tab":
                self.tabs += 1
            elif child.tag in _PICTURE_TAGS:
                self._context.left["pictures"] += 1
            elif child.tag == _W + "t" and child.text and not in_field:
                self.pieces.setdefault(self.tabs, []).append(fmt.run(child.text))
        if in_field and self._field_size is None:
            self._field_size = fmt.size
        if self._depth <= 0 and simple is None and self._field_size is not None:
            self._depth = 0
            self.close_field()

    def close_field(self) -> None:
        """End the field being read, if any: a PAGE field gives the size, another is counted."""
        if self._field_size is None:
            return
        words = self._instruction.split()
        if words and words[0].upper() == "PAGE":
            if self.page_size is None:
                self.page_size = self._field_size
        else:
            self._context.left["fields"] += 1
        self._instruction = ""
        self._field_size = None


def _first_footer_paragraph(parent: ET.Element) -> ET.Element | None:
    """Return the first ``w:p`` directly in ``parent`` or in a content control; skip tables."""
    for child in parent:
        if child.tag == _W + "p":
            return child
        content = child.find(_W + "sdtContent") if child.tag == _W + "sdt" else None
        found = _first_footer_paragraph(content) if content is not None else None
        if found is not None:
            return found
    return None


def _read_footer(footer: ET.Element, context: _Context) -> Footer | None:
    """Read a packet footer: text between the first and second tab, and a page number field.

    The first paragraph is read, looking into content controls (Word's page number gallery
    wraps the footer paragraph in one) but not tables. The control itself is not counted: the
    model footer has one.
    """
    paragraph = _first_footer_paragraph(footer)
    if paragraph is None:
        return None
    for _ in paragraph.iter(_W + "hyperlink"):
        context.left["links"] += 1
    scan = _FooterScan(context)
    for run, simple in _iter_field_runs(paragraph):
        scan.feed(run, simple)
    scan.close_field()
    center = tuple(scan.pieces.get(1 if scan.tabs else 0, []))
    return (
        Footer(center=center, page_number_size=scan.page_size)
        if center or scan.page_size is not None
        else None
    )


class _DoctypeFound(Exception):
    """Raised by the pre-scan parser the moment a DOCTYPE or entity declaration starts."""


def _refuse_doctype(data: bytes, part: str, name: str) -> None:
    """Raise a ``DocxError`` if an XML part declares a DOCTYPE or an entity.

    Word never writes either, and entity declarations are how XML bombs and external entities
    work. The part is scanned by expat itself, which stops at the declaration, so the check
    holds for any encoding and does not rely on the installed library's own limits.
    """

    def found(*_: object) -> None:
        raise _DoctypeFound

    scanner = expat.ParserCreate()
    scanner.StartDoctypeDeclHandler = found
    scanner.EntityDeclHandler = found
    try:
        scanner.Parse(data, True)
    except _DoctypeFound:
        raise DocxError(
            f"{name}: {part} holds a DOCTYPE or entity declaration, which a Word file never "
            "has, so it was not read"
        ) from None
    except (expat.ExpatError, LookupError, ValueError):
        pass  # not well-formed: ElementTree reports it next, in this module's wording


# What the zip and zlib libraries raise for a damaged or unsupported zip. RuntimeError is for an
# encrypted member and (as its subclass NotImplementedError) an unsupported compression method;
# it is also the base of RecursionError, which ``from_bytes`` handles apart. ValueError is a
# wrong offset in the end record. EOFError (a stream that ends early) and OverflowError (an
# oversized offset or length) are kept as a guard: no input that reaches them has been found,
# so no test pins them.
_ZIP_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    RuntimeError,
    EOFError,
    ValueError,
    OverflowError,
)


def _unreadable(name: str, cause: object) -> DocxError:
    """Make the error for a file that is not a readable Word file."""
    return DocxError(f"{name}: not a readable Word file ({cause})")


def _parse_part(archive: zipfile.ZipFile, part: str, name: str) -> ET.Element:
    """Read one XML part of the file, or raise a ``DocxError`` naming the file."""
    try:
        with archive.open(part) as stream:
            data = stream.read(MAX_PART_BYTES + 1)
    except KeyError:
        raise DocxError(f"{name}: the file has no {part}, so it is not a Word document") from None
    except _ZIP_ERRORS as error:
        raise _unreadable(name, error) from error
    if len(data) > MAX_PART_BYTES:
        raise DocxError(
            f"{name}: {part} is larger than {MAX_PART_BYTES} bytes when unpacked, "
            "so it was not read"
        )
    _refuse_doctype(data, part, name)
    try:
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise DocxError(f"{name}: {part} is damaged ({error})") from error
    except (LookupError, ValueError) as error:  # LookupError: an encoding Python does not know
        raise _unreadable(name, error) from error


def _footer_part(
    archive: zipfile.ZipFile, sect: ET.Element | None, name: str, context: _Context
) -> ET.Element | None:
    """Find the default footer of the section through the document's relationships.

    A footer the section names but the file does not hold (no relationship, an external or
    outside target, a missing part) is counted under ``footers`` and the chart is read without it.
    Every other footer reference (a first-page or even-page footer, or a second default one) is
    counted under ``footers`` too: the model has one footer, so those are left as they are.
    """
    if sect is None:
        return None
    every = sect.findall(_W + "footerReference")
    refs = [r for r in every if r.get(_W + "type", "default") == "default"]
    unused = len(every) - min(len(refs), 1)
    if unused:
        context.left["footers"] += unused
    if not refs:
        return None
    names = set(archive.namelist())
    part = None
    if "word/_rels/document.xml.rels" in names:
        rels = _parse_part(archive, "word/_rels/document.xml.rels", name)
        for rel in rels.findall(_PACKAGE_REL + "Relationship"):
            if rel.get("Id") == refs[0].get(_R + "id") and rel.get("TargetMode") != "External":
                target = rel.get("Target", "")
                joined = target.lstrip("/") if target.startswith("/") else f"word/{target}"
                part = posixpath.normpath(joined)
    if part not in names:
        context.left["footers"] += 1
        return None
    return _parse_part(archive, part, name)


def from_bytes(data: bytes, name: str = "document", *, tab_text: str = "") -> Document:
    """Read a Word document held in memory; ``name`` is what an error message calls it.

    A tab in run text is read as ``tab_text`` (dropped by default) and counted under
    ``tabs`` either way.

    Raises ``DocxError`` for anything that is not a readable Word file (not a zip, a damaged
    zip or XML part, no ``word/document.xml``, no body, an XML part that declares a DOCTYPE or
    an entity, which Word never writes, elements nested thousands deep, or an XML part that
    unpacks to more than ``MAX_PART_BYTES`` (8 MiB), which guards against a zip bomb). Not
    checked: that ``data`` is ``bytes`` (anything else fails inside ``zipfile``), the size of
    the file itself (``read_docx`` checks that), or that its parts follow the Word schema
    beyond the elements this module reads. A size or page value outside its sane range is
    read as not given and counted (see the module docstring), never raised.
    A bug in this module is not turned into a ``DocxError``: only the zip, zlib and XML
    libraries' own errors and a stack overflow are.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except _ZIP_ERRORS as error:
        raise _unreadable(name, error) from error
    with archive:
        try:
            return _read_archive(archive, name, tab_text=tab_text)
        except RecursionError as error:
            raise _unreadable(name, "its elements are nested too deeply") from error


def _read_blocks(
    blocks: Iterable[ET.Element], context: _Context, paragraphs: list[Paragraph]
) -> ET.Element | None:
    """Read body-level elements into ``paragraphs``; return the section properties, if any.

    A content control is counted and its content is read as if it were not there.
    """
    sect: ET.Element | None = None
    for child in blocks:
        if child.tag == _W + "p":
            paragraphs.extend(_read_paragraph(child, context))
        elif child.tag == _W + "tbl":
            context.left["tables"] += 1
        elif child.tag == _W + "sdt":
            context.left["content controls"] += 1
            content = child.find(_W + "sdtContent")
            if content is not None:
                _read_blocks(content, context, paragraphs)
        elif child.tag == _W + "sectPr":
            sect = child
    return sect


def _read_archive(archive: zipfile.ZipFile, name: str, *, tab_text: str = "") -> Document:
    """Read the parts of an opened .docx into a ``Document``."""
    names = archive.namelist()
    styles = _parse_part(archive, "word/styles.xml", name) if "word/styles.xml" in names else None
    table = _style_table(styles)
    left: Counter[str] = Counter()
    default_size, default_font = _style_defaults(styles, table, left)
    sized_styles, inherits_size, formatted_styles, default_formatted = _unresolved_styles(table)
    context = _Context(
        default_size=default_size,
        default_font=default_font,
        sized_styles=sized_styles,
        formatted_styles=formatted_styles,
        spacing=_spacing_styles(styles, table),
        left=left,
        tab_text=tab_text,
    )
    if inherits_size:
        context.left["styles"] += 1
    if default_formatted:
        context.left["style formatting"] += 1
    body = _parse_part(archive, "word/document.xml", name).find(_W + "body")
    if body is None:
        raise DocxError(f"{name}: word/document.xml has no body")
    paragraphs: list[Paragraph] = []
    sect = _read_blocks(body, context, paragraphs)
    headers = len(sect.findall(_W + "headerReference")) if sect is not None else 0
    if headers:
        context.left["headers"] += headers
    footer_root = _footer_part(archive, sect, name, context)
    return Document(
        paragraphs=tuple(paragraphs),
        page=_read_page(sect, context.left),
        footer=_read_footer(footer_root, context) if footer_root is not None else None,
        default_size=default_size,
        left_behind=dict(context.left),
    )


def read_docx(path: Path, *, tab_text: str = "") -> Document:
    """Read a .docx file; any letter case of the file type is accepted.

    A tab in run text is read as ``tab_text`` (dropped by default) and counted under
    ``tabs`` either way.

    Raises ``DocxError`` (naming the file) when the file type is not ``.docx``, the file
    cannot be read, is larger than ``MAX_FILE_BYTES`` (32 MiB, refused before it is read), or
    it is not a readable Word file (see ``from_bytes``, which also gives the 8 MiB cap on each
    unpacked part). Not checked: that
    ``path`` is a ``Path`` (a ``str`` has no ``suffix`` and fails with ``AttributeError``).
    """
    if path.suffix.lower() != ".docx":
        raise DocxError(f"{path}: not a .docx file")
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise DocxError(
                f"{path}: the file is larger than {MAX_FILE_BYTES} bytes, so it was not read"
            )
        data = path.read_bytes()
    except OSError as error:
        raise DocxError(f"{path}: cannot be read ({error})") from error
    return from_bytes(data, str(path), tab_text=tab_text)


# ---------- writing ----------

_NAMESPACES = f'xmlns:w="{_URI_W}" xmlns:r="{_URI_R}"'
_XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)  # a fixed date, so the same document gives the same bytes
_ZIP_SYSTEM = 3  # "Unix": zipfile would record 0 on Windows, so pin it
_ZIP_FILE_MODE = (0o100_644) << 16  # a regular file, rw-r--r--, as the zip stores it
_HOUSE_FONT = "Arial"
_WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"

_CONTENT_TYPES_HEAD = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{_WORD_TYPE}.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{_WORD_TYPE}.styles+xml"/>'
    f'<Override PartName="/word/settings.xml" ContentType="{_WORD_TYPE}.settings+xml"/>'
)
_CONTENT_TYPES_FOOTER = (
    f'<Override PartName="/word/footer1.xml" ContentType="{_WORD_TYPE}.footer+xml"/>'
)
_ROOT_RELS = (
    f'<Relationships xmlns="{_URI_PACKAGE_REL}">'
    f'<Relationship Id="rId1" Type="{_URI_R}/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
_SETTINGS = (
    f"<w:settings {_NAMESPACES}><w:compat>"
    '<w:compatSetting w:name="compatibilityMode" '
    'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
    "</w:compat></w:settings>"
)


def _half_points(size: float) -> int:
    """Convert points to Word's half-points, refusing a size that is not a whole half-point."""
    if not math.isfinite(size) or size < 0.5 or abs(round(size * 2) - size * 2) > 1e-9:
        raise DocxError(f"size {size} pt is not a positive number of half-points")
    return round(size * 2)


def _xml_cannot_hold(character: str) -> bool:
    """Whether XML 1.0 forbids a character: a control character, a surrogate, U+FFFE or U+FFFF."""
    code = ord(character)
    return code < 0x20 or 0xD800 <= code <= 0xDFFF or code in (0xFFFE, 0xFFFF)


def _check_xml_text(value: str, what: str) -> None:
    """Raise a ``DocxError`` if ``value`` holds a character that XML cannot hold."""
    if any(_xml_cannot_hold(character) for character in value):
        raise DocxError(
            f"{what} {value!r} holds a character that XML cannot hold "
            "(a control character, a surrogate, U+FFFE or U+FFFF)"
        )


def _rpr(
    size: float, *, bold: bool, italic: bool, superscript: bool = False, font: str = _HOUSE_FONT
) -> str:
    """Write run properties in the order Word expects them."""
    _check_xml_text(font, "font name")
    if not font:
        raise DocxError("a font name is empty")
    name = escape(font, {'"': "&quot;"})
    parts = [f'<w:rFonts w:ascii="{name}" w:hAnsi="{name}" w:cs="{name}"/>']
    if bold:
        parts.append("<w:b/>")
    if italic:
        parts.append("<w:i/>")
    parts.append(f'<w:sz w:val="{_half_points(size)}"/>')
    if superscript:
        parts.append('<w:vertAlign w:val="superscript"/>')
    return f"<w:rPr>{''.join(parts)}</w:rPr>"


def _run_xml(run: Run) -> str:
    """Write one run; its text keeps every space and is escaped."""
    _check_xml_text(run.text, "run text")
    if not run.text:
        return ""
    rpr = _rpr(
        run.size, bold=run.bold, italic=run.italic, superscript=run.superscript, font=run.font
    )
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(run.text)}</w:t></w:r>'


def _paragraph_xml(paragraph: Paragraph) -> str:
    """Write one paragraph: a column break if asked, each line's runs then its break."""
    if not paragraph.lines:
        raise DocxError("a paragraph needs at least one line")
    attributes = ""
    if paragraph.spacing_after is not None:
        attributes += f' w:after="{paragraph.spacing_after}"'
    if paragraph.line_spacing is not None:
        attributes += f' w:line="{paragraph.line_spacing}" w:lineRule="auto"'
    spacing = f"<w:spacing{attributes}/>" if attributes else ""
    *breaking, last = paragraph.lines
    mark = _rpr(last.break_size, bold=last.break_bold, italic=last.break_italic)
    pieces = ['<w:r><w:br w:type="column"/></w:r>'] if paragraph.column_break_before else []
    for line in breaking:  # pieces are joined once: a string grown line by line is quadratic
        pieces.extend(_run_xml(run) for run in line.runs)
        line_break = _rpr(line.break_size, bold=line.break_bold, italic=line.break_italic)
        pieces.append(f"<w:r>{line_break}<w:br/></w:r>")
    pieces.extend(_run_xml(run) for run in last.runs)
    return f"<w:p><w:pPr>{spacing}{mark}</w:pPr>{''.join(pieces)}</w:p>"


def _section_xml(page: PageSetup, *, footer: bool) -> str:
    """Write the section properties: page size, margins, columns and the footer reference."""
    reference = '<w:footerReference w:type="default" r:id="rId3"/>' if footer else ""
    return (
        f"<w:sectPr>{reference}"
        f'<w:pgSz w:w="{page.page_width}" w:h="{page.page_height}"/>'
        f'<w:pgMar w:top="{page.margin_top}" w:right="{page.margin_right}" '
        f'w:bottom="{page.margin_bottom}" w:left="{page.margin_left}" '
        f'w:header="{page.header_distance}" w:footer="{page.footer_distance}" w:gutter="0"/>'
        f'<w:cols w:num="{page.columns}" w:space="{page.column_gap}"/>'
        "</w:sectPr>"
    )


def _footer_xml(footer: Footer, page: PageSetup) -> str:
    """Write the footer: a center tab, the centered text, a right tab, then a PAGE field."""
    width = page.page_width - page.margin_left - page.margin_right
    tabs = (
        f'<w:tabs><w:tab w:val="center" w:pos="{width // 2}"/>'
        f'<w:tab w:val="right" w:pos="{width}"/></w:tabs>'
    )
    mark_size = footer.page_number_size or (footer.center[0].size if footer.center else 12.0)
    pieces = ["<w:r><w:tab/></w:r>", *(_run_xml(run) for run in footer.center)]
    if footer.page_number_size is not None:
        rpr = _rpr(footer.page_number_size, bold=False, italic=False)
        pieces += [
            "<w:r><w:tab/></w:r>",
            f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>',
            f'<w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>',
            f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>',
            f"<w:r>{rpr}<w:t>1</w:t></w:r>",
            f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>',
        ]
    body = "".join(pieces)
    mark = _rpr(mark_size, bold=False, italic=False)
    spacing = '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
    return (
        f"{_XML_HEADER}<w:ftr {_NAMESPACES}>"
        f"<w:p><w:pPr>{tabs}{spacing}{mark}</w:pPr>{body}</w:p></w:ftr>"
    )


def _styles_xml(default_size: float) -> str:
    """Write the one style part: the default size, and Normal with no spacing."""
    half = _half_points(default_size)
    return (
        f"{_XML_HEADER}<w:styles {_NAMESPACES}><w:docDefaults><w:rPrDefault><w:rPr>"
        f'<w:rFonts w:ascii="{_HOUSE_FONT}" w:hAnsi="{_HOUSE_FONT}" w:cs="{_HOUSE_FONT}"/>'
        f'<w:sz w:val="{half}"/><w:szCs w:val="{half}"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        "</w:pPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        "<w:qFormat/></w:style></w:styles>"
    )


def _document_rels(*, footer: bool) -> str:
    """Write the relationships from document.xml to its styles, settings and footer."""
    rels = (
        f'<Relationship Id="rId1" Type="{_URI_R}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rId2" Type="{_URI_R}/settings" Target="settings.xml"/>'
    )
    if footer:
        rels += f'<Relationship Id="rId3" Type="{_URI_R}/footer" Target="footer1.xml"/>'
    return f'{_XML_HEADER}<Relationships xmlns="{_URI_PACKAGE_REL}">{rels}</Relationships>'


def to_bytes(document: Document) -> bytes:
    """Write a complete minimal .docx that LibreOffice opens (Word has not been tried).

    The zip's dates, host system and file mode are fixed, so the same document gives the same
    bytes on every operating system for one zlib build. Another zlib build may compress
    differently, so compare documents (``from_bytes(to_bytes(document))``) across machines.
    ``left_behind`` is not written. A paragraph whose ``spacing_after`` or ``line_spacing`` is
    ``None`` (only possible for one built in code) is written with 0 pt after and single
    spacing. A footer
    with no text and no page number (``Footer(center=(), page_number_size=None)``) is written
    but reads back as ``footer=None``, so that document does not round-trip equal. Nothing
    here writes to a path; the caller saves the bytes.

    Raises ``DocxError`` for run text or a font name holding a character XML cannot hold, an
    empty font name, a size (run, break, page number or default) that is not a positive,
    finite, whole number of half-points, and a paragraph with no lines. Not checked: the
    page setup, spacing and column values (written as given, so a negative or absurd number
    gives a file Word may refuse), how large a size is, the size of a run with empty text
    (it is skipped whole), and that the fields have their declared types.
    """
    has_footer = document.footer is not None
    body = "".join(_paragraph_xml(paragraph) for paragraph in document.paragraphs)
    body += _section_xml(document.page, footer=has_footer)
    parts = [
        (
            "[Content_Types].xml",
            f"{_XML_HEADER}{_CONTENT_TYPES_HEAD}"
            f"{_CONTENT_TYPES_FOOTER if has_footer else ''}</Types>",
        ),
        ("_rels/.rels", f"{_XML_HEADER}{_ROOT_RELS}"),
        (
            "word/document.xml",
            f"{_XML_HEADER}<w:document {_NAMESPACES}><w:body>{body}</w:body></w:document>",
        ),
        ("word/_rels/document.xml.rels", _document_rels(footer=has_footer)),
        ("word/styles.xml", _styles_xml(document.default_size)),
        ("word/settings.xml", f"{_XML_HEADER}{_SETTINGS}"),
    ]
    if document.footer is not None:
        parts.append(("word/footer1.xml", _footer_xml(document.footer, document.page)))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = _ZIP_SYSTEM
            info.external_attr = _ZIP_FILE_MODE
            archive.writestr(info, text.encode("utf-8"))
    return buffer.getvalue()


# ---------- editing ----------


def split_paragraph(paragraph: Paragraph, line_index: int) -> tuple[Paragraph, Paragraph]:
    """Divide a paragraph before ``line_index`` so a column break can start the second part.

    The second paragraph begins with a column break; both keep the original spacing, and the
    first keeps the original's own column break, if it had one. The line before the division
    keeps its break's format, which becomes the first paragraph's mark.

    Raises ``ValueError`` unless ``1 <= line_index < len(paragraph.lines)``. Not checked: that
    ``line_index`` is an ``int`` (a float fails in the slice with ``TypeError``) or that the
    lines themselves are valid; ``to_bytes`` checks those when the parts are written.
    """
    if not 0 < line_index < len(paragraph.lines):
        raise ValueError(
            f"cannot divide a paragraph of {len(paragraph.lines)} lines before line {line_index}"
        )
    first = replace(paragraph, lines=paragraph.lines[:line_index])
    second = replace(paragraph, lines=paragraph.lines[line_index:], column_break_before=True)
    return first, second


def _is_blank(line: Line) -> bool:
    """Whether a line has no text beyond spaces."""
    return not "".join(run.text for run in line.runs).strip(" ")


def normalize_blank_lines(paragraph: Paragraph) -> Paragraph:
    """Remove padding blank lines: at the edges, and a run of three or more becomes one.

    One or two blank lines in a row are kept. A line is blank when its text is empty or only
    spaces. The last line of a paragraph is its paragraph mark, so a blank last line stays and
    is not counted among the blank lines before it. A paragraph with no lines comes back with
    none. Not checked: that the paragraph would be accepted by ``to_bytes``.
    """
    lines = paragraph.lines
    mark = lines[-1:] if lines and _is_blank(lines[-1]) else ()
    body = lines[: len(lines) - len(mark)]
    kept: list[Line] = []
    pending: list[Line] = []
    for line in body:
        if _is_blank(line):
            pending.append(line)
            continue
        if kept:
            kept.extend(pending[:1] if len(pending) >= 3 else pending)
        pending = []
        kept.append(line)
    return replace(paragraph, lines=(*kept, *mark))

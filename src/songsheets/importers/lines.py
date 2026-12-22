"""Lines of a file with the horizontal position of every character.

A Word file's positions are millipoints, measured with ``metrics`` in each run's own size and
face (superscript at 65%). A text file's positions are character columns. Either way a chord's
place is found by comparing positions on the chord line with positions on the lyric line below
it, in the same units (spec section 5, rule 8).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from songsheets.docx_io import Document
from songsheets.importers.result import SongImportError
from songsheets.metrics import Face, UnknownCharacterError, space_width, text_width
from songsheets.profile import ALLOWANCE

_BOM = chr(0xFEFF)
TAB_MARKER = chr(0xE000)
"""What ``import_file`` asks the Word reader to put where a run held a tab (``tab_text``).

:func:`word_lines` turns it into one space and flags the line, so no later stage sees it."""
_SYMBOL_FONT = "Segoe UI Symbol"
_FACES = {
    (False, False): Face.REGULAR,
    (True, False): Face.BOLD,
    (False, True): Face.ITALIC,
    (True, True): Face.BOLD_ITALIC,
}


@dataclass(frozen=True)
class Style:
    """The format of one character: bold, italic, superscript and size in points."""

    bold: bool = False
    italic: bool = False
    superscript: bool = False
    size: float = 12.0


PLAIN = Style()
"""The style of every character of a text file."""


@dataclass(frozen=True)
class SourceLine:
    """One line of a file.

    ``xs`` has one more item than ``text``: ``xs[i]`` is where character ``i`` starts and
    ``xs[len(text)]`` where the line ends. ``space`` is the width of one regular space at the
    line's size and ``allowance`` how far apart two positions may be and still be the same
    place (0.8 pt for Word, 0 columns for text). ``number`` counts lines in the file from 1.
    ``held_tab`` is set when a Word line held a tab (read as one space, never a text file's).
    """

    number: int
    text: str
    xs: tuple[int, ...]
    styles: tuple[Style, ...]
    space: int
    allowance: int
    column_break: bool = False
    held_tab: bool = False

    def visible(self) -> list[int]:
        """Return the index of every character that is not a space."""
        return [index for index, char in enumerate(self.text) if not char.isspace()]

    def first_style(self) -> Style | None:
        """Return the style of the first character that is not a space, or None for a blank."""
        shown = self.visible()
        return self.styles[shown[0]] if shown else None


def _measured(char: str, style: Style, number: int) -> int:
    """Return a character's width in millipoints, or raise naming the line."""
    face = _FACES[(style.bold, style.italic)]
    try:
        return text_width(char, style.size, face, superscript=style.superscript)
    except UnknownCharacterError as error:
        raise SongImportError(f"line {number}: {error}") from error


def word_lines(document: Document) -> tuple[SourceLine, ...]:
    """Return every line of every paragraph of a Word document, measured.

    A run in a font other than Arial is measured as Arial; :func:`other_fonts` names them so
    the import can say its positions are a guess. A :data:`TAB_MARKER` (a tab, when the document
    was read with ``tab_text=TAB_MARKER``) is measured and kept as one space, and its line has
    ``held_tab`` set.
    """
    lines: list[SourceLine] = []
    for paragraph in document.paragraphs:
        for line_index, line in enumerate(paragraph.lines):
            number = len(lines) + 1
            text: list[str] = []
            styles: list[Style] = []
            xs = [0]
            held_tab = False
            for run in line.runs:
                style = Style(run.bold, run.italic, run.superscript, run.size)
                held_tab = held_tab or TAB_MARKER in run.text
                for char in run.text.replace(TAB_MARKER, " "):
                    text.append(char)
                    styles.append(style)
                    xs.append(xs[-1] + _measured(char, style, number))
            plain = [style.size for style in styles if not style.superscript]
            size = plain[0] if plain else line.break_size
            lines.append(
                SourceLine(
                    number=number,
                    text="".join(text),
                    xs=tuple(xs),
                    styles=tuple(styles),
                    space=space_width(size),
                    allowance=ALLOWANCE,
                    column_break=paragraph.column_break_before and line_index == 0,
                    held_tab=held_tab,
                )
            )
    return tuple(lines)


def without_start(line: SourceLine, count: int) -> SourceLine:
    """Return ``line`` without its first ``count`` characters, every style made plain.

    The characters left keep their positions, so a chord line above still lines up with them.
    Bold and italic go, so a numbered verse line typed in either is not taken for a cue.
    """
    return replace(
        line,
        text=line.text[count:],
        xs=line.xs[count:],
        styles=tuple(replace(style, bold=False, italic=False) for style in line.styles[count:]),
    )


def line_numbers(numbers: Sequence[int]) -> str:
    """Return "line 4", "lines 2 and 9" or "lines 4, 7 and 12" for line numbers in order."""
    shown = [str(number) for number in numbers]
    if len(shown) == 1:
        return f"line {shown[0]}"
    return f"lines {', '.join(shown[:-1])} and {shown[-1]}"


def other_fonts(document: Document) -> tuple[str, ...]:
    """Return the fonts other than Arial (and the symbol font) that the document's text uses."""
    found = {
        run.font
        for paragraph in document.paragraphs
        for line in paragraph.lines
        for run in line.runs
        if run.text.replace(TAB_MARKER, "").strip() and run.font not in ("Arial", _SYMBOL_FONT)
    }
    return tuple(sorted(found))


def text_lines(text: str) -> tuple[SourceLine, ...]:
    """Return the lines of a text file, one column per character; tabs are 8 columns."""
    rows = text.removeprefix(_BOM).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: list[SourceLine] = []
    for number, row in enumerate(rows, start=1):
        expanded = row.expandtabs(8).rstrip()
        lines.append(
            SourceLine(
                number=number,
                text=expanded,
                xs=tuple(range(len(expanded) + 1)),
                styles=(PLAIN,) * len(expanded),
                space=1,
                allowance=0,
            )
        )
    return tuple(lines)

"""Small helpers that turn text into the runs and lines of a house sheet."""

import re
from collections.abc import Iterable
from dataclasses import replace

from songsheets.check import is_label
from songsheets.compose.model import ComposeError
from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import CHART_LARGE_PRINT, PACKET_LARGE_PRINT, SheetProfile

SYMBOL_FONT = "Segoe UI Symbol"
"""The font of the numbers chart's flat sign (rules document 1.3, item 1)."""

BRACKET = re.compile(r"\[([^\]]*)\]")
"""A bracket in a note, with what it holds in group 1: a chord, as a chart reads it."""

_ORDINAL = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b")
_FACES = {
    (False, False): Face.REGULAR,
    (True, False): Face.BOLD,
    (False, True): Face.ITALIC,
    (True, True): Face.BOLD_ITALIC,
}


def is_bar(text: str) -> bool:
    """Whether ``text`` is a bar: a chord-line token (not chord or cue) or a lyric character."""
    return text == "|"


def present(value: str | None) -> str | None:
    """Return a directive's ``value`` stripped, or None when it is missing or blank."""
    text = (value or "").strip()
    return text or None


def check_text(text: str, where: str) -> None:
    """Refuse text a Word file cannot hold, naming ``where`` and the character's code point.

    XML 1.0 forbids the control characters (a vertical tab, which Word's line break becomes
    when pasted, is one), the surrogates, U+FFFE and U+FFFF. The message never quotes the text
    (spec section 7.1).

    Raises:
        ComposeError: the first such character in ``text``.

    """
    for character in text:
        code = ord(character)
        if code < 0x20 or 0xD800 <= code <= 0xDFFF or code in (0xFFFE, 0xFFFF):
            raise ComposeError(f"{where}: U+{code:04X} cannot be written in a Word file")


def merge_runs(runs: Iterable[Run]) -> tuple[Run, ...]:
    """Join neighboring runs that share one format, and drop runs with no text."""
    merged: list[Run] = []
    for run in runs:
        if not run.text:
            continue
        if merged and _format(merged[-1]) == _format(run):
            merged[-1] = replace(merged[-1], text=merged[-1].text + run.text)
        else:
            merged.append(run)
    return tuple(merged)


def _format(run: Run) -> tuple[float, bool, bool, bool, str]:
    """Return everything about a run but its text."""
    return (run.size, run.bold, run.italic, run.superscript, run.font)


def line_of(
    runs: Iterable[Run], break_size: float, *, break_bold: bool = False, break_italic: bool = False
) -> Line:
    """Return a line of the merged ``runs`` ended by a break of the given format."""
    return Line(merge_runs(runs), break_size, break_bold, break_italic)


def spacer(sheet: SheetProfile) -> Line:
    """Return a spacer line: empty, its break regular at the sheet's spacer size (rules 1.4)."""
    return Line((), sheet.spacer_pt)


def is_blank(line: Line) -> bool:
    """Whether a line has no text, as a spacer has."""
    return not "".join(run.text for run in line.runs)


def is_large_print(sheet: SheetProfile) -> bool:
    """Whether ``sheet`` is one of the two large print profiles (chart or packet)."""
    return sheet is CHART_LARGE_PRINT or sheet is PACKET_LARGE_PRINT


def cue_runs(text: str, size: float, *, superscript_ordinals: bool = False) -> list[Run]:
    """Return a cue in bold italic at ``size`` (rules 2.5).

    An ordinal ending (the ``st`` of ``1st``) stays on the line, as a regular chart has it
    (the user's answer of 2026-12-08). Large print superscripts it: with
    ``superscript_ordinals=True``, ``1st`` gives ``1`` and a superscript ``st``.
    """
    if not superscript_ordinals:
        return [Run(text, size, bold=True, italic=True)] if text else []
    runs: list[Run] = []
    position = 0
    for found in _ORDINAL.finditer(text):
        runs.append(Run(text[position : found.start()], size, bold=True, italic=True))
        runs.append(Run(found.group(0), size, bold=True, italic=True, superscript=True))
        position = found.end()
    runs.append(Run(text[position:], size, bold=True, italic=True))
    return [run for run in runs if run.text]


DRAWN_MARGIN = 1_000
"""A measured line may be this many millipoints narrower than the same line drawn.

Every fit to a column (the date line, a reading heading, a large print line) keeps this much
free: a line measured here and drawn by Word or LibreOffice differs a little.
"""


def run_width(run: Run) -> int:
    """Return a run's width in millipoints, measured in its own face, size and position.

    A character Arial lacks (the flat sign) is measured from Segoe UI Symbol by ``metrics``.

    Raises:
        UnknownCharacterError: a character is in neither font.

    """
    face = _FACES[(run.bold, run.italic)]
    return text_width(run.text, run.size, face, superscript=run.superscript)


def runs_width(runs: Iterable[Run]) -> int:
    """Return the width of ``runs`` together, in millipoints."""
    return sum(run_width(run) for run in runs)


def first_words(text: str, count: int = 2) -> str:
    """Return the first ``count`` words of ``text``, with `` ...`` when it has more."""
    words = text.split()
    return " ".join(words[:count]) + (" ..." if len(words) > count else "")


def first_run(line: Line) -> Run | None:
    """Return the first run of a line that holds more than spaces."""
    return next((run for run in line.runs if run.text.strip()), None)


def label_of(line: Line) -> str | None:
    """Return a section label's text, its cue left out, or None for any other line."""
    text = "".join(run.text for run in line.runs if not run.italic).strip()
    first = first_run(line)
    return text if first is not None and first.bold and is_label(text) else None

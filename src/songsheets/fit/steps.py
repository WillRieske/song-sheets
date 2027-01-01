"""The changes a pass can make to one block of a combined file.

Every function is pure and returns a new :class:`OutlineBlock`, or ``None`` when it has
nothing to change. No message here quotes a word of a song or a reading.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace

from songsheets.check import is_ccli_line, is_chord_line
from songsheets.compose.model import BlockKind, OutlineBlock
from songsheets.compose.text import first_run, label_of, line_of, run_width
from songsheets.docx_io import Line, Paragraph, Run, split_paragraph
from songsheets.metrics import UnknownCharacterError

Spot = tuple[int, int]
"""A line of a block: its paragraph's index in the block, then its own index in the paragraph."""

_NUMBERED = {
    "Samuel": "Sam.",
    "Chronicles": "Chron.",
    "Corinthians": "Cor.",
    "Thessalonians": "Thess.",
    "Timothy": "Tim.",
    "Peter": "Pet.",
}
BOOKS: Mapping[str, str] = {
    "Genesis": "Gen.",
    "Exodus": "Ex.",
    "Leviticus": "Lev.",
    "Numbers": "Num.",
    "Deuteronomy": "Deut.",
    "Joshua": "Josh.",
    "Judges": "Judg.",
    **{f"{n} {name}": f"{n} {short}" for name, short in _NUMBERED.items() for n in (1, 2)},
    "Nehemiah": "Neh.",
    "Esther": "Esth.",
    "Psalms": "Ps.",
    "Psalm": "Ps.",
    "Proverbs": "Prov.",
    "Ecclesiastes": "Eccles.",
    "Song of Solomon": "Song of Sol.",
    "Isaiah": "Isa.",
    "Jeremiah": "Jer.",
    "Lamentations": "Lam.",
    "Ezekiel": "Ezek.",
    "Daniel": "Dan.",
    "Hosea": "Hos.",
    "Obadiah": "Obad.",
    "Micah": "Mic.",
    "Nahum": "Nah.",
    "Habakkuk": "Hab.",
    "Zephaniah": "Zeph.",
    "Haggai": "Hag.",
    "Zechariah": "Zech.",
    "Malachi": "Mal.",
    "Matthew": "Matt.",
    "Romans": "Rom.",
    "Galatians": "Gal.",
    "Ephesians": "Eph.",
    "Philippians": "Phil.",
    "Colossians": "Col.",
    "Philemon": "Philem.",
    "Hebrews": "Heb.",
    "James": "Jas.",
    "Revelation": "Rev.",
}
"""Each book name the fitting abbreviates, and its traditional abbreviation (spec 4)."""

_BOOK = re.compile(
    "(?:^ *|; )("
    + "|".join(re.escape(name) for name in sorted(BOOKS, key=len, reverse=True))
    + ")(?!\\w)"
)


def _text(line: Line) -> str:
    """Return the text of a line."""
    return "".join(run.text for run in line.runs)


def is_blank(line: Line) -> bool:
    """Whether a line has no text but spaces."""
    return not _text(line).strip(" ")


def is_cue_only(line: Line) -> bool:
    """Whether a line has words and every one of them is a cue's: bold and italic."""
    worded = [run for run in line.runs if run.text.strip()]
    return bool(worded) and all(run.bold and run.italic for run in worded)


def is_pair(line: Line, under: Line) -> bool:
    """Whether ``line`` holds chords or a cue for the words of the line directly ``under`` it.

    A chord line over an instrumental line, a cue, a label, a CCLI line or a blank line has no
    words, so the two are not a pair.
    """
    return (
        (is_chord_line(line) or is_cue_only(line))
        and not is_blank(under)
        and not is_chord_line(under)
        and not is_cue_only(under)
        and label_of(under) is None
        and not is_ccli_line(under)
    )


def _is_all_line(line: Line) -> bool:
    """Whether a line is the congregation's part: it starts with a bold ``All:``."""
    first = first_run(line)
    return first is not None and first.bold and _text(line).lstrip().startswith("All:")


def _first_with_text(block: OutlineBlock) -> Spot | None:
    """Return the first line of the block that has text."""
    for pi, paragraph in enumerate(block.paragraphs):
        for li, line in enumerate(paragraph.lines):
            if not is_blank(line):
                return (pi, li)
    return None


def division_points(block: OutlineBlock) -> tuple[Spot, ...]:
    """Return the lines a song may be divided before, in order (never its first line)."""
    if block.kind is not BlockKind.SONG:
        return ()
    first = _first_with_text(block)
    points: list[Spot] = []
    for pi, paragraph in enumerate(block.paragraphs):
        for li, line in enumerate(paragraph.lines):
            if (pi, li) == first:
                continue
            if pi > 0 and li > 0 and all(is_blank(above) for above in paragraph.lines[:li]):
                continue
            is_point = label_of(line) is not None
            if is_point:
                points.append((pi, li))
    return tuple(points)


def _with_first_paragraph(block: OutlineBlock, paragraph: Paragraph) -> OutlineBlock:
    """Return ``block`` with its first paragraph replaced."""
    return replace(block, paragraphs=(paragraph, *block.paragraphs[1:]))


def _joined(earlier: Line, later: Line) -> Line | None:
    """Return two lines as one, a space between, or None when ``later`` has no words."""
    first = first_run(later)
    if first is None:
        return None
    return line_of(
        [*earlier.runs, Run(" ", first.size), *later.runs],
        later.break_size,
        break_bold=later.break_bold,
        break_italic=later.break_italic,
    )


def close_heading(block: OutlineBlock) -> OutlineBlock | None:
    """Start a section's text on its heading's line (spec 3, fix a)."""
    if block.kind is not BlockKind.SECTION or not block.paragraphs:
        return None
    paragraph = block.paragraphs[0]
    if len(paragraph.lines) < 2 or _is_all_line(paragraph.lines[1]):
        return None
    line = _joined(paragraph.lines[0], paragraph.lines[1])
    if line is None:
        return None
    lines = (line, *paragraph.lines[2:])
    return _with_first_paragraph(block, replace(paragraph, lines=lines))


def _is_regular(line: Line) -> bool:
    """Whether a line starts with a run that is neither bold nor italic."""
    first = first_run(line)
    return first is not None and not first.bold and not first.italic


def _header_blank(block: OutlineBlock) -> int | None:
    """Return the index of a song's header blank line in its first paragraph, or None.

    It is the first blank line, and only when the lines above it are a header: no section
    label and no chord line, and not two or more regular lines (those are a stanza). A block
    of two paragraphs or more is lined up across its columns and keeps it.
    """
    if len(block.paragraphs) != 1:
        return None
    lines = block.paragraphs[0].lines
    index = next((i for i, line in enumerate(lines) if is_blank(line)), None)
    if index is None or all(is_blank(later) for later in lines[index + 1 :]):
        return None
    above = lines[:index]
    if any(label_of(line) is not None or is_chord_line(line) for line in above):
        return None
    if sum(_is_regular(line) for line in above) >= 2:
        return None
    return index


def without_edge_blanks(block: OutlineBlock) -> OutlineBlock | None:
    """Remove a song's header blank line and its CCLI blank line (spec 3, fix b)."""
    if block.kind is not BlockKind.SONG or not block.paragraphs:
        return None
    paragraphs = list(block.paragraphs)
    changed = False
    index = _header_blank(block)
    if index is not None:
        first = paragraphs[0]
        paragraphs[0] = replace(first, lines=first.lines[:index] + first.lines[index + 1 :])
        changed = True
    last = paragraphs[-1]
    texted = [i for i, line in enumerate(last.lines) if not is_blank(line)]
    if texted and is_ccli_line(last.lines[texted[-1]]):
        above = texted[-1] - 1
        if above >= 0 and is_blank(last.lines[above]):
            lines = last.lines[:above] + last.lines[above + 1 :]
            paragraphs[-1] = replace(last, lines=lines)
            changed = True
    return replace(block, paragraphs=tuple(paragraphs)) if changed else None


def divided(block: OutlineBlock, spot: Spot) -> OutlineBlock:
    """Divide a song before ``spot``: the part from there on starts a new column."""
    pi, li = spot
    paragraph = block.paragraphs[pi]
    if li == 0:
        parts: tuple[Paragraph, ...] = (replace(paragraph, column_break_before=True),)
    else:
        parts = split_paragraph(paragraph, li)
    paragraphs = (*block.paragraphs[:pi], *parts, *block.paragraphs[pi + 1 :])
    return replace(block, paragraphs=paragraphs)


def with_break(block: OutlineBlock) -> OutlineBlock:
    """Return ``block`` with a column break before its first paragraph (it may have none)."""
    if not block.paragraphs:
        return block
    return _with_first_paragraph(block, replace(block.paragraphs[0], column_break_before=True))


def without_break(block: OutlineBlock) -> OutlineBlock | None:
    """Return ``block`` without the column break before it, or None when it has none."""
    if not block.paragraphs or not block.paragraphs[0].column_break_before:
        return None
    return _with_first_paragraph(block, replace(block.paragraphs[0], column_break_before=False))


def run_together(block: OutlineBlock) -> OutlineBlock | None:
    """Join a reading's neighboring text lines into prose (spec 4, step 1)."""
    if block.kind is not BlockKind.SECTION or not block.paragraphs:
        return None
    paragraph = block.paragraphs[0]
    lines = list(paragraph.lines[:1])
    joined = False
    for line in paragraph.lines[1:]:
        earlier = lines[-1]
        merged = None
        if len(lines) > 1 and not _is_all_line(line) and not _is_all_line(earlier):
            merged = _joined(earlier, line)
        if merged is None:
            lines.append(line)
        else:
            lines[-1] = merged
            joined = True
    if not joined:
        return None
    return _with_first_paragraph(block, replace(paragraph, lines=tuple(lines)))


def _width(line: Line) -> int:
    """Return the width of a line, in millipoints."""
    return sum(run_width(run) for run in line.runs)


def abbreviated(block: OutlineBlock, column_width: int) -> OutlineBlock | None:
    """Abbreviate book names in a heading wider than the column (spec 4, step 2)."""
    if block.kind is not BlockKind.SECTION or not block.paragraphs:
        return None
    paragraph = block.paragraphs[0]
    heading = paragraph.lines[0]
    runs = heading.runs
    if len(runs) < 3 or not runs[0].bold or runs[2].size >= runs[1].size:
        return None
    reference = runs[1]
    changed = False
    try:
        while _width(replace(heading, runs=runs[:3])) > column_width:
            found = _BOOK.search(reference.text)
            if found is None:
                break
            text = (
                reference.text[: found.start(1)] + BOOKS[found[1]] + reference.text[found.end(1) :]
            )
            reference = replace(reference, text=text)
            runs = (runs[0], reference, *runs[2:])
            changed = True
    except UnknownCharacterError:
        return None
    if not changed:
        return None
    lines = (replace(heading, runs=runs), *paragraph.lines[1:])
    return _with_first_paragraph(block, replace(paragraph, lines=lines))


def blank_before(block: OutlineBlock, size: float) -> OutlineBlock:
    """Return ``block`` with a paragraph of one blank line of ``size`` before it."""
    blank = Paragraph((Line((), size),), spacing_after=0, line_spacing=240)
    return replace(block, paragraphs=(blank, *block.paragraphs))


def right_column(block: OutlineBlock, spot: Spot, spacer_pt: float) -> OutlineBlock:
    """Put the text from ``spot`` on into the column after the next (spec 5)."""
    pi, li = spot
    result = divided(block, spot)
    at = pi if li == 0 else pi + 1
    spacer = Paragraph((Line((), spacer_pt),), column_break_before=True)
    paragraphs = (*result.paragraphs[:at], spacer, *result.paragraphs[at:])
    return replace(result, paragraphs=paragraphs)

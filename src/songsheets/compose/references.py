"""A reading heading kept to one line by abbreviating its book names (rules 3A items 4 and 9c)."""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace

from songsheets.compose.model import CHECK_THE_LAYOUT
from songsheets.compose.text import merge_runs, run_width
from songsheets.docx_io import Line, Run
from songsheets.metrics import UnknownCharacterError
from songsheets.profile import PACKET

_SPARE = 1_000
"""The point kept free, in millipoints: a line measured here and drawn elsewhere differ a little."""

_TRANSLATION = re.compile(r"[A-Z][A-Z0-9]+")
"""A translation's code as a reading heading prints it: ``ESV``, ``NASB1995``."""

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
"""Each book name a reading heading abbreviates, and its traditional abbreviation (3A 9c)."""

_BOOK = re.compile(
    "(?:^ *|; )("
    + "|".join(re.escape(name) for name in sorted(BOOKS, key=len, reverse=True))
    + ")(?!\\w)"
)


def abbreviated_once(reference: str) -> str | None:
    """Return ``reference`` with its first book name abbreviated, or None when it has none."""
    found = _BOOK.search(reference)
    if found is None:
        return None
    return reference[: found.start(1)] + BOOKS[found[1]] + reference[found.end(1) :]


def _width(runs: Iterable[Run]) -> int:
    """Return the width of ``runs`` together, in millipoints."""
    return sum(run_width(run) for run in runs)


def _shorter(runs: tuple[Run, ...], reference: int) -> Iterator[tuple[Run, ...]]:
    """Yield ``runs`` with one more book name of the reference abbreviated each time."""
    while (text := abbreviated_once(runs[reference].text)) is not None:
        runs = (*runs[:reference], replace(runs[reference], text=text), *runs[reference + 1 :])
        yield runs


def fitted_heading(line: Line, reference: int, column_width: int) -> tuple[Line, tuple[str, ...]]:
    """Return a reading heading that fits its column where it can, and notes of what was done.

    ``reference`` is the index of the run that holds the reference; the run after it is the
    translation, and whatever follows (a note, text closed up onto the line) may wrap. Book
    names are abbreviated one at a time, from the left, until the whole line fits, or, when
    the heading without what follows it is itself too wide, until that much fits. Otherwise the
    line is returned as it is. So is one with a character that has no known width.
    """
    room = column_width - _SPARE
    head = reference + 2
    try:
        if _width(line.runs) <= room:
            return line, ()
        tried = list(_shorter(line.runs, reference))
        kept = next((runs for runs in tried if _width(runs) <= room), None)
        if kept is None and _width(line.runs[:head]) > room:
            kept = next((runs for runs in tried if _width(runs[:head]) <= room), None)
            if kept is None:
                kept = tried[-1] if tried else line.runs
        if kept is None:
            return line, ()
        name = kept[reference].text.strip()
        notes = []
        if kept != line.runs:
            notes.append(f"reading heading abbreviated to fit its column: {name}")
        if _width(kept[:head]) > room:
            notes.append(f"reading heading wider than its column: {name}; {CHECK_THE_LAYOUT}")
    except UnknownCharacterError:
        return line, ()
    return replace(line, runs=kept), tuple(notes)


def reference_run(line: Line) -> int | None:
    """Return the index of the reference in a finished file's reading heading, else None.

    The heading is told by its look (rules 3A item 4): a bold label that ends in a colon, the
    reference in regular type, then a translation's code at its own size. The index is into
    the line's runs with neighbors of one format joined.
    """
    runs = merge_runs(line.runs)
    if len(runs) < 3:
        return None
    label, reference, translation = runs[:3]
    is_heading = (
        label.bold
        and label.text.rstrip().endswith(":")
        and not (reference.bold or reference.italic)
        and not translation.bold
        and translation.size == PACKET.translation_pt
        and _TRANSLATION.fullmatch(translation.text.strip()) is not None
    )
    return 1 if is_heading else None

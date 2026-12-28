"""`sheets catalog --dry-run`: compare a variant's chords with the file read, and name arrangements.

Design: ``2026-12-26-catalog-dry-run-design.md`` (section 5). Chords are compared as numbers
in each section's key, so the same chords in another key compare equal. The comparison looks
only at the sections both songs name; a variant that lacks the bridge can still be the same.
"""

from __future__ import annotations

import difflib
import enum
import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from songsheets.chordpro import ChordMark, Line, LineKind, Song
from songsheets.chords import ChordError, format_chord, parse_letters, to_numbers
from songsheets.compose.sections import section_keys, sections
from songsheets.importers.names import ChartName

_REPEAT_COUNT = re.compile(r"\(?(?:x\d+|\d+x)\)?", re.IGNORECASE)


class Outcome(enum.Enum):
    """How a variant's chords compare with the file read (spec section 5)."""

    SAME = "same chords"
    DIFFERENT = "different chords"
    NO_COMMON = "no section in common"
    NO_CHORDS = "no chords"


@dataclass(frozen=True)
class Comparison:
    """The outcome; for DIFFERENT, how many chords differ and in which sections.

    ``sections`` holds, for each section that differs, its name as matched (``Chorus``,
    ``Chorus#2``) and its position among the file read's sections, counted from 1.
    """

    outcome: Outcome
    differing: int = 0
    sections: tuple[tuple[str, int], ...] = ()


def _line_texts(line: Line) -> list[str]:
    """Return the chord texts of one line, in order, without annotations, bars and counts."""
    if line.kind is LineKind.CHORDS_ONLY:
        return [
            token
            for token in line.tokens
            if token != "|" and not token.startswith("*") and _REPEAT_COUNT.fullmatch(token) is None
        ]
    if line.kind is LineKind.LYRIC:
        marks: list[ChordMark] = []
        if line.lead_in is not None and not line.lead_in.annotation:
            marks.append(line.lead_in)
        marks.extend(mark for mark in line.chords if not mark.annotation)
        return [mark.text for mark in marks]
    return []


def _number(text: str, key: str | None) -> str:
    """Return ``text`` as a number in ``key``, or as written when that cannot be done."""
    if key is None:
        return text
    try:
        return format_chord(to_numbers(parse_letters(text), key))
    except ChordError:
        return text


def section_chords(song: Song, key: str | None = None) -> dict[str, tuple[str, ...]]:
    """Return each section's chords as numbers, by the section's name.

    A label seen before gets ``#2``, ``#3``. With ``key`` given, it replaces the song's key
    for the sections before the first ``{key}`` change. A chord that cannot be turned into a
    number is kept as written.
    """
    keyed = song if key is None else replace(song, key=key)
    result: dict[str, tuple[str, ...]] = {}
    seen: dict[str, int] = {}
    for section, section_key in zip(sections(song), section_keys(keyed), strict=True):
        seen[section.label] = seen.get(section.label, 0) + 1
        count = seen[section.label]
        name = section.label if count == 1 else f"{section.label}#{count}"
        texts = [text for line in section.lines for text in _line_texts(line)]
        result[name] = tuple(_number(text, section_key) for text in texts)
    return result


def _differences(
    ours: dict[str, tuple[str, ...]], theirs: dict[str, tuple[str, ...]]
) -> Comparison:
    """Compare the chords of the sections both have (steps 3 to 5 of :func:`compare`)."""
    common = [name for name in ours if name in theirs]
    if not common:
        return Comparison(Outcome.NO_COMMON)
    total = 0
    found: list[tuple[str, int]] = []
    names = list(ours)
    for name in common:
        if ours[name] == theirs[name]:
            continue
        matcher = difflib.SequenceMatcher(None, ours[name], theirs[name], autojunk=False)
        count = sum(
            max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"
        )
        total += count
        found.append((name, names.index(name) + 1))
    if not found:
        return Comparison(Outcome.SAME)
    return Comparison(Outcome.DIFFERENT, total, tuple(found))


def compare(main: Song, variant: Song, *, other_keys: Sequence[str] = ()) -> Comparison:
    """Compare ``variant``'s chords with ``main``'s, section by section.

    When the chords differ, ``variant`` has no ``{key}`` change and ``other_keys`` is given,
    the variant is read again in each of those keys, and the first that matches wins.
    """
    ours = section_chords(main)
    theirs = section_chords(variant)
    if not any(theirs.values()):
        return Comparison(Outcome.NO_CHORDS)
    first = _differences(ours, theirs)
    if (
        first.outcome is not Outcome.DIFFERENT
        or not other_keys
        or any(section.key is not None for section in sections(variant))
    ):
        return first
    for key in other_keys:
        again = _differences(ours, section_chords(variant, key))
        if again.outcome is Outcome.SAME:
            return again
    return first


def arrangement_note(name: ChartName, variant_note: str | None) -> str:
    """Return the note that names a variant's arrangement.

    The variant's own note when it has one, else the chart name's note, else ``numbers`` for
    a numbers chart or the chart's keys joined with commas.
    """
    if variant_note is not None:
        return variant_note
    if name.note is not None:
        return name.note
    return "numbers" if name.numbers else ",".join(name.keys)


def folded(name: str) -> str:
    """Return ``name`` as ``service.songs`` compares arrangement names: NFC, case folded."""
    return unicodedata.normalize("NFC", name).casefold()


def unique_name(note: str, taken: Collection[str]) -> str:
    """Return ``note``, or ``note 2``, ``note 3`` and so on, the first not among ``taken``."""
    used = {folded(item) for item in taken}
    if folded(note) not in used:
        return note
    number = 2
    while folded(f"{note} {number}") in used:
        number += 1
    return f"{note} {number}"

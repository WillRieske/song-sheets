"""Join chords and words that come from two files (spec sections 4.1 and 4.3).

``merge_words`` is ``sheets import <text file> --words <lyrics sheet>``: a chords-over-words
text file typed in short fragments gives the chords, and a lyrics sheet gives the words and
the lines. Lines are matched letter by letter, so each chord lands on the letter it was typed
over even when the sheet's lines join several fragments (the prototype ``emmanuel_segments``).

``lines_divided_by`` compares a chart with the folder's lyrics sheet and lists each chart line
the sheet divides in two, so a person can decide whether to split it in the source.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise

from songsheets.chordpro import ChordMark, Line, LineKind, Section, Song
from songsheets.importers.result import SongImportError, checked_song, place_of


def _letters(text: str) -> list[int]:
    """Return the index of every letter or digit of ``text``."""
    return [index for index, char in enumerate(text) if char.isalnum()]


def _key(text: str) -> str:
    """Return the letters and digits of ``text`` in lower case, for matching."""
    return "".join(text[index] for index in _letters(text)).casefold()


def _lyric_lines(song: Song) -> Iterator[tuple[str, Line]]:
    """Yield (place, line) for every lyric line; the place never prints an unknown label."""
    sections = 0
    for item in song.body:
        if isinstance(item, Section):
            sections += 1
            number = 0
            for line in item.lines:
                if line.kind is LineKind.LYRIC:
                    number += 1
                    yield place_of(item.label, number, section=sections), line


def _marks_of(fragment: Line) -> list[ChordMark]:
    """Return a fragment's marks, its lead-in first, at their indexes in the fragment's lyric."""
    marks = list(fragment.chords)
    if fragment.lead_in is not None:
        marks.insert(0, ChordMark(0, fragment.lead_in.text, fragment.lead_in.annotation))
    return marks


def _placed(target: str, group: list[Line]) -> Line:
    """Return the line ``target`` with the chords of the fragments that spell it.

    A chord over a fragment goes to the same letter of ``target``. A chord typed past the end
    of a fragment goes to the next fragment's first letter, or, after the last fragment, after
    the last word, as far past it as it was in the fragment.
    """
    letters = _letters(target)
    marks: list[ChordMark] = []
    tail = group[-1].lyric[len(group[-1].lyric.rstrip(" |")) :]
    base = 0
    for number, fragment in enumerate(group):
        fragment_letters = _letters(fragment.lyric)
        words_end = len(fragment.lyric.rstrip(" |"))
        last = number == len(group) - 1
        for mark in _marks_of(fragment):
            after = [k for k, index in enumerate(fragment_letters) if index >= mark.index]
            if after and mark.index < words_end:
                at = letters[base + after[0]]
            elif not last:
                at = letters[base + len(fragment_letters)]
            else:
                at = max(len(target) + mark.index - words_end, letters[-1] + 1)
            marks.append(ChordMark(at, mark.text, mark.annotation))
        base += len(fragment_letters)
    return Line(kind=LineKind.LYRIC, lyric=target + tail, chords=tuple(marks))


def merge_words(chords: Song, words: Song) -> Song:
    """Return ``words`` with the chords and key of ``chords`` placed on its letters.

    Raises:
        SongImportError: the two files' words do not match; the message names the section and
            line number of the first line that differs, never its words.

    """
    fragments: list[Line] = []
    for place, line in _lyric_lines(chords):
        if _key(line.lyric):
            fragments.append(line)
        elif line.chords or line.lead_in is not None or "|" in line.lyric:
            raise SongImportError(f"{place}: the chords file has chords or bars with no words")
    queue = list(reversed(fragments))
    body: list[Section | Line] = []
    sections = 0
    for item in words.body:
        if not isinstance(item, Section):
            body.append(item)
            continue
        sections += 1
        lines: list[Line] = []
        number = 0
        for line in item.lines:
            if line.kind is not LineKind.LYRIC:
                lines.append(line)
                continue
            number += 1
            want, got = _key(line.lyric), ""
            group: list[Line] = []
            while got != want:
                if not queue or not want.startswith(got + _key(queue[-1].lyric)):
                    place = place_of(item.label, number, section=sections)
                    raise SongImportError(f"{place}: the words do not match the chords file")
                group.append(queue.pop())
                got += _key(group[-1].lyric)
            lines.append(_placed(line.lyric, group))
        body.append(replace(item, lines=tuple(lines)))
    if queue:
        raise SongImportError("the chords file has lines left over after the last line of words")
    return checked_song(replace(words, key=chords.key, body=tuple(body)))


def lines_divided_by(chart: Song, sheet: Song) -> tuple[str, ...]:
    """Return a note for each chart line that the lyrics sheet has as two lines.

    Each note names the chart's section and line number, never the words or an unknown label.
    """
    sheet_lines = [_key(line.lyric) for _, line in _lyric_lines(sheet)]
    whole = set(sheet_lines)
    pairs = {first + second for first, second in pairwise(sheet_lines)}
    return tuple(
        f"{place}: the lyrics sheet divides this line in two"
        for place, line in _lyric_lines(chart)
        if (key := _key(line.lyric)) and key not in whole and key in pairs
    )

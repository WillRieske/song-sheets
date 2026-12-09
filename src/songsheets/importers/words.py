"""Join chords and words that come from two files (spec sections 4.1 and 4.3).

``merge_words`` is ``sheets import <text file> --words <lyrics sheet>``: a chords-over-words
text file typed in short fragments gives the chords, and a lyrics sheet gives the words and
the lines. Lines are matched letter by letter, so each chord lands on the letter it was typed
over even when the sheet's lines join several fragments (the prototype ``emmanuel_segments``).
What the chords file holds besides lyric lines (chord-only lines, comments, cues, sections of
chords alone, and each section's key) is carried across, matched by section order, and noted.

``lines_divided_by`` compares a chart with the folder's lyrics sheet and lists each chart line
the sheet divides in two, so a person can decide whether to split it in the source.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import pairwise

from songsheets.chordpro import ChordMark, Line, LineKind, Section, Song
from songsheets.importers.result import (
    Imported,
    NoteList,
    SongImportError,
    SourceKind,
    checked_song,
    place_of,
)

_Waiting = list[tuple[int, Section | Line]]
"""Song-level lines and sections of chords alone, each with the chords file's section number."""


def _letters(text: str) -> list[int]:
    """Return the index of every letter or digit of ``text``."""
    return [index for index, char in enumerate(text) if char.isalnum()]


def _fold(char: str) -> str:
    """Return ``char`` in lower case, as one character (a letter that folds to two stays)."""
    folded = char.casefold()
    return folded if len(folded) == 1 else char


def _key(text: str) -> str:
    """Return the letters and digits of ``text`` in lower case, one character per letter."""
    return "".join(_fold(text[index]) for index in _letters(text))


def _lyric_lines(song: Song) -> Iterator[tuple[int, str, Line]]:
    """Yield (section number, place, line) for every lyric line.

    The place never prints an unknown label (see :func:`place_of`).
    """
    sections = 0
    for item in song.body:
        if isinstance(item, Section):
            sections += 1
            number = 0
            for line in item.lines:
                if line.kind is LineKind.LYRIC:
                    number += 1
                    yield sections, place_of(item.label, number, section=sections), line


@dataclass
class _Fragment:
    """One lyric line of the chords file, with the lines of the chords file around it."""

    line: Line
    key: str | None = None
    """The key change written before the section, on the section's first fragment."""
    waiting: _Waiting = field(default_factory=list)
    """What stands before this fragment's section, on the section's first fragment."""
    before: list[Line] = field(default_factory=list)
    """Lines with no words (chords, comments, cues) between the last fragment and this one."""
    after: list[Line] = field(default_factory=list)
    """Lines with no words after the section's last fragment."""


def _fragments(chords: Song, notes: NoteList) -> tuple[list[_Fragment], _Waiting]:
    """Return the chords file's fragments and what stands after the last of them.

    A lyric line with no letters, chords, lead-in or bars is left out and noted by its place.

    Raises:
        SongImportError: a lyric line holds chords or bars but no words; the message names the
            place, never the words.

    """
    fragments: list[_Fragment] = []
    waiting: _Waiting = []
    sections = 0
    for item in chords.body:
        if isinstance(item, Line):
            waiting.append((sections, item))
            continue
        sections += 1
        number = 0
        loose: list[Line] = []
        mine: list[_Fragment] = []
        for line in item.lines:
            if line.kind is not LineKind.LYRIC:
                loose.append(line)
                continue
            number += 1
            if _key(line.lyric):
                fragment = _Fragment(line, before=loose)
                loose = []
                if not mine:
                    fragment.key, fragment.waiting, waiting = item.key, waiting, []
                mine.append(fragment)
            elif line.chords or line.lead_in is not None or "|" in line.lyric:
                where = place_of(item.label, number, section=sections)
                raise SongImportError(f"{where}: the chords file has chords or bars with no words")
            else:
                where = place_of(item.label, number, section=sections)
                notes.left_out(
                    f"{where}: a line of the chords file with no words or chords was left out"
                )
        if mine:
            mine[-1].after = loose
            fragments.extend(mine)
        elif loose or item.key is not None:
            waiting.append((sections, replace(item, lines=tuple(loose))))
    return fragments, waiting


def _marks_of(fragment: Line) -> list[ChordMark]:
    """Return a fragment's marks; a lead-in that is an annotation comes first, at index 0."""
    marks = list(fragment.chords)
    if fragment.lead_in is not None and fragment.lead_in.annotation:
        marks.insert(0, fragment.lead_in)
    return marks


def _bar(index: int) -> ChordMark:
    """Return the annotation ``|`` that stands for a bar ending a fragment."""
    return ChordMark(index, "|", annotation=True)


def _placed(target: str, group: list[_Fragment], notes: NoteList, place: str) -> Line:
    """Return the line ``target`` with the chords of the fragments that spell it.

    A chord over a fragment goes to the same letter of ``target``; one over a space or a mark
    of punctuation that the sheet keeps stays at its exact offset. A chord typed past the end of
    a fragment goes to the next fragment's first letter, or, after the last fragment, after the
    last word, as far past it as it was in the fragment. The first fragment's lead-in stays a
    lead-in; a later one goes to its fragment's first letter. A bar ending a fragment other than
    the last becomes an annotation ``|`` on the next fragment's first letter.
    """
    letters = _letters(target)
    marks: list[ChordMark] = []
    lead_in: ChordMark | None = None
    last_text = group[-1].line.lyric
    tail = last_text[len(last_text.rstrip(" |")) :]
    base = 0
    for number, member in enumerate(group):
        fragment = member.line
        fragment_letters = _letters(fragment.lyric)
        words_end = len(fragment.lyric.rstrip(" |"))
        last = number == len(group) - 1
        if fragment.lead_in is not None and not fragment.lead_in.annotation:
            if number == 0:
                lead_in = fragment.lead_in
            else:
                marks.append(ChordMark(letters[base], fragment.lead_in.text))
                notes.guessed(
                    f"{place}: a lead-in in the middle of a line was placed on its first letter"
                )
        bar_at = fragment.lyric.find("|", words_end)
        has_bar = not last and bar_at >= 0
        bar_pending = has_bar
        for mark in _marks_of(fragment):
            if bar_pending and mark.index > bar_at:
                marks.append(_bar(letters[base + len(fragment_letters)]))
                bar_pending = False
            after = [k for k, index in enumerate(fragment_letters) if index >= mark.index]
            if after and mark.index < words_end:
                at = letters[base + after[0]]
                gap = [k for k, index in enumerate(fragment_letters) if index < mark.index]
                if gap and not fragment.lyric[mark.index].isalnum():
                    start, end = fragment_letters[gap[-1]], fragment_letters[after[0]]
                    kept = letters[base + gap[-1]]
                    if (
                        fragment.lyric[start:end].casefold()
                        == target[kept : kept + end - start].casefold()
                    ):
                        at = kept + mark.index - start
            elif not last:
                at = letters[base + len(fragment_letters)]
            else:
                at = max(len(target) + mark.index - words_end, letters[-1] + 1)
            marks.append(ChordMark(at, mark.text, mark.annotation))
        if bar_pending:
            marks.append(_bar(letters[base + len(fragment_letters)]))
        if has_bar:
            notes.guessed(
                f"{place}: a bar at the end of a fragment was kept as an annotation on the "
                "next fragment's first letter"
            )
        base += len(fragment_letters)
    return Line(kind=LineKind.LYRIC, lyric=target + tail, chords=tuple(marks), lead_in=lead_in)


def _consume(want: str, queue: list[_Fragment], place: str) -> list[_Fragment]:
    """Take from ``queue`` the fragments whose letters spell ``want``.

    Raises:
        SongImportError: the next fragments do not spell ``want``, or one runs past it.

    """
    got = ""
    group: list[_Fragment] = []
    while got != want:
        if not queue:
            raise SongImportError(f"{place}: the words do not match the chords file")
        joined = got + _key(queue[-1].line.lyric)
        if joined != want and joined.startswith(want):
            raise SongImportError(f"{place}: the lyrics sheet divides a line of the chords file")
        if not want.startswith(joined):
            raise SongImportError(f"{place}: the words do not match the chords file")
        group.append(queue.pop())
        got = joined
    return group


def _merge_section(
    item: Section, number: int, queue: list[_Fragment], notes: NoteList, head: _Waiting
) -> Section:
    """Return the words section ``item`` with the chords of its fragments.

    What the chords file has before the section goes to ``head``; the rest goes into the
    section, each piece noted.
    """
    lines: list[Line] = []
    key = item.key
    count = 0
    started = False
    for line in item.lines:
        if line.kind is not LineKind.LYRIC:
            lines.append(line)
            continue
        count += 1
        place = place_of(item.label, count, section=number)
        want = _key(line.lyric)
        if not want:
            lines.append(line)
            continue
        group = _consume(want, queue, place)
        carried = 0
        for member in group:
            at_start = not started and member is group[0]
            if member.key is not None and at_start:
                key = member.key
                notes.guessed(
                    f"section {number}: the key change to {member.key} was carried from "
                    "the chords file, matched by order"
                )
            elif member.key is not None:
                notes.left_out(
                    f"{place}: the chords file's key change to {member.key} falls inside a "
                    "section here and was not carried"
                )
            for chords_section, waiting in member.waiting:
                if at_start:
                    head.append((chords_section, waiting))
                elif isinstance(waiting, Line):
                    lines.append(waiting)
                    carried += 1
                else:
                    notes.left_out(
                        f"{place}: chords file section {chords_section} (chords alone) falls "
                        "inside a section here and was not carried"
                    )
            lines.extend(member.before)
            carried += len(member.before)
        started = True
        lines.append(_placed(line.lyric, group, notes, place))
        for member in group:
            lines.extend(member.after)
            carried += len(member.after)
        if carried:
            notes.guessed(
                f"{place}: carried {carried} line(s) of the chords file that hold no words"
            )
    return replace(item, key=key, lines=tuple(lines))


def merge_words(chords: Song, words: Song) -> Imported:
    """Return ``words`` with the chords and key of ``chords`` placed on its letters.

    The chords file's other content is carried across, matched by section order: lines with
    no words stay where they stood among the lyric lines, a section's key goes to the words
    section holding its first line, and sections of chords alone (an intro) stand before the
    next section that has words. Each is noted, and so is anything that could not be placed.
    The result is an :class:`Imported` text chart: the merged song and its notes.

    Raises:
        SongImportError: the two files' words do not match; the message names the section and
            line number of the first line that differs, never its words.

    """
    notes = NoteList()
    fragments, rest = _fragments(chords, notes)
    queue = list(reversed(fragments))
    body: list[Section | Line] = []
    number = 0
    for item in words.body:
        if not isinstance(item, Section):
            body.append(item)
            continue
        number += 1
        head: _Waiting = []
        merged = _merge_section(item, number, queue, notes, head)
        loose = sum(isinstance(waiting, Line) for _, waiting in head)
        if loose:
            notes.guessed(
                f"section {number}: carried {loose} line(s) of the chords file that stand before it"
            )
        for chords_section, waiting in head:
            body.append(waiting)
            if isinstance(waiting, Section):
                notes.guessed(
                    f"chords file section {chords_section}: carried whole, placed before "
                    f"section {number} here by section order"
                )
        body.append(merged)
    if queue:
        raise SongImportError("the chords file has lines left over after the last line of words")
    for chords_section, waiting in rest:
        body.append(waiting)
        if isinstance(waiting, Section):
            notes.guessed(
                f"chords file section {chords_section}: carried whole, "
                "placed after the last section here"
            )
        else:
            notes.guessed("a line of the chords file after its last section was carried to the end")
    return Imported(
        song=checked_song(replace(words, key=chords.key, body=tuple(body))),
        kind=SourceKind.TEXT_CHART,
        key_origin="the chords file",
        notes=notes.all(),
    )


def lines_divided_by(chart: Song, sheet: Song) -> tuple[str, ...]:
    """Return a note for each chart line that the lyrics sheet has as two lines.

    Two sheet lines make a chart line only inside one section. Each note names the chart's
    section and line number, never the words or an unknown label.
    """
    by_section: dict[int, list[str]] = {}
    for section, _, line in _lyric_lines(sheet):
        by_section.setdefault(section, []).append(_key(line.lyric))
    whole = {key for keys in by_section.values() for key in keys}
    pairs = {first + second for keys in by_section.values() for first, second in pairwise(keys)}
    return tuple(
        f"{place}: the lyrics sheet divides this line in two"
        for _, place, line in _lyric_lines(chart)
        if (key := _key(line.lyric)) and key not in whole and key in pairs
    )

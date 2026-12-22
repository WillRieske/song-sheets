"""Arrange a song for one build: one key throughout, or the chorus where the road map sings it.

Spec section 5, decisions S5 and S6. Both functions take a ``Song`` and give back the ``Song`` to
build, so the builders need no knowledge of either option.
"""

import re
from dataclasses import dataclass, replace

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.chords import ChordError, format_chord, parse_letters, transpose
from songsheets.compose.chart import source_keys, words_after, words_between
from songsheets.compose.header import missing_notes
from songsheets.compose.model import ComposeError
from songsheets.compose.roadmap import Resolver, doubled_note, kept_roadmap, parse_roadmap
from songsheets.compose.sections import (
    dropped_notes,
    groups,
    removed_groups,
    rest_of,
    section_names,
    sections,
    skipped_sections,
)

_BRACKET = re.compile(r"\[([^\]]*)\]")


@dataclass(frozen=True)
class Arranged:
    """A song arranged for one build, and the notes the arranging makes."""

    song: Song
    notes: tuple[str, ...]
    printed_names: tuple[str, ...] = ()
    """Each section of ``song``, in order, as the source names it (``Chorus#2`` for a copy)."""


def _moved(name: str, first: str, current: str, where: str) -> str:
    """Return the chord ``name``, written in ``current``, as it is in ``first``.

    Raises:
        ComposeError: the chord cannot be read or moved; the message starts with ``where``.

    """
    try:
        return format_chord(transpose(parse_letters(name), current, first))
    except ChordError as error:
        raise ComposeError(f"{where}: {error}") from error


def _move_line(line: Line, first: str, current: str, where: str) -> Line:
    """Return ``line`` with its chords moved from ``current`` to ``first``."""
    if line.kind is LineKind.COMMENT:
        text = _BRACKET.sub(
            lambda found: (
                found.group(0)
                if found.group(1).startswith("*")
                else f"[{_moved(found.group(1), first, current, where)}]"
            ),
            line.text,
        )
        return replace(line, text=text)
    if line.kind is LineKind.CHORDS_ONLY:
        tokens = tuple(
            token if token == "|" or token.startswith("*") else _moved(token, first, current, where)
            for token in line.tokens
        )
        return replace(line, tokens=tokens)
    if line.kind is not LineKind.LYRIC:
        return line
    marks = tuple(
        mark if mark.annotation else ChordMark(mark.index, _moved(mark.text, first, current, where))
        for mark in line.chords
    )
    lead_in = line.lead_in
    if lead_in is not None:
        lead_in = ChordMark(lead_in.index, _moved(lead_in.text, first, current, where))
    return replace(line, chords=marks, lead_in=lead_in)


def _join(
    song: Song, parents: tuple[int | None, ...], skipped: frozenset[int] = frozenset()
) -> tuple[Song, frozenset[int]]:
    """Return ``song`` with each section that is the rest of another moved into it.

    ``parents`` is :func:`~songsheets.compose.sections.rest_of` of the song as written. A part
    that is in ``skipped``, or whose first part is, is dropped. The second result is
    ``skipped`` as positions of the new song's sections.
    """
    body: list[Section | Line] = []
    moved: dict[int, int] = {}  # position as written -> index in ``body``, of each kept section
    position = -1
    for item in song.body:
        if not isinstance(item, Section):
            body.append(item)
            continue
        position += 1
        parent = parents[position]
        if parent is None:
            moved[position] = len(body)
            body.append(item)
        elif position not in skipped and parent not in skipped:
            first = body[moved[parent]]
            assert isinstance(first, Section)
            body[moved[parent]] = replace(first, lines=(*first.lines, *item.lines))
    order = {index: number for number, index in enumerate(sorted(moved))}
    return replace(song, body=tuple(body)), frozenset(
        order[index] for index in skipped if index in moved
    )


def joined_sections(song: Song) -> Song:
    """Return ``song`` with the rest of each verse moved into its first section (decision S8).

    A section that is the rest of another (:func:`~songsheets.compose.sections.rest_of`) loses
    its place: its lines follow the lines of its first part, words and chords in order. The
    first part keeps its label, its kind and its ``{key}``.
    """
    return _join(song, rest_of(song))[0]


def joined_for_lyrics(song: Song, skipped: frozenset[int]) -> tuple[Song, frozenset[int]]:
    """Return ``song`` joined as :func:`joined_sections` does, and ``skipped`` in the joined song.

    ``skipped`` holds positions of the song as written. A part named on its own (``Verse 3#2``)
    is left out of its first section; the positions that are returned are those of the sections
    left in the joined song.
    """
    return _join(song, rest_of(song), skipped)


def join_notes(
    song: Song, skipped: frozenset[int] = frozenset(), sheet: str = ""
) -> tuple[str, ...]:
    """Return one note for each verse of ``song`` that a join prints as one section.

    ``skipped`` holds positions of the song as written. A verse that is skipped, or whose rest
    is skipped in every part, is not joined, so it is not noted. Two sections given one label
    by mistake look the same as a verse that changes key, which is why each join is noted.
    ``sheet`` says where the join is when it is not the sheet the note is on (``" on the lyrics
    sheet"``, for a lyrics sheet beside a chart that keeps both keys).
    """
    found = sections(song)
    parents = rest_of(song)
    joined = dict.fromkeys(
        parent
        for index, parent in enumerate(parents)
        if parent is not None and index not in skipped and parent not in skipped
    )
    return tuple(
        f"{found[parent].label} is printed as one{sheet}: it changes key half way"
        for parent in joined
    )


def names_in_one_key(
    song: Song, skip: tuple[str, ...], option: str = "--no-key-change"
) -> tuple[str, ...]:
    """Return ``skip``, names as ``song`` is written, as the names of ``in_one_key(song)``.

    Joining two parts of a verse leaves one section, so ``Verse 3#2`` would name nothing, and
    a later ``Verse 3`` written again would be counted one place sooner. ``option`` is how the
    caller writes the option (``--no-key-change``, or ``no-key-change`` on a service line); a
    refusal starts with it and says what to write, in the caller's form.

    Raises:
        ComposeError: a name is not one of the song's sections, or names the second part of a
            verse alone, which the one section cannot do.

    """
    skipped = skipped_sections(song, skip)
    parents = rest_of(song)
    names = section_names(song)
    for index in sorted(skipped):
        parent = parents[index]
        if parent is not None and parent not in skipped:
            write = (
                f'--skip "{names[parent]}"' if option.startswith("--") else f"skip {names[parent]}"
            )
            raise ComposeError(
                f"{option}: {names[index]} is the rest of {names[parent]}, which {option} "
                f"prints as one section; to skip it, write {write}"
            )
    joined = section_names(joined_sections(song))
    kept = [index for index in range(len(names)) if parents[index] is None]
    return tuple(joined[number] for number, index in enumerate(kept) if index in skipped)


@dataclass(frozen=True)
class OneKey:
    """A song written in one key for a chart, the skip names that fit it, and the join notes."""

    song: Song
    skip: tuple[str, ...]
    notes: tuple[str, ...]


def one_key_for_chart(song: Song, skip: tuple[str, ...], option: str = "--no-key-change") -> OneKey:
    """Return ``song`` in one key (:func:`in_one_key`) with ``skip`` as names of that song.

    ``notes`` says which verses were joined. ``option`` is how the caller writes the option; it
    starts the message of an error that :func:`in_one_key` or :func:`names_in_one_key` raises
    for it.

    Raises:
        ComposeError: as :func:`in_one_key` (its message starts with ``option``) and
            :func:`names_in_one_key`.

    """
    try:
        joined = in_one_key(song)
    except ComposeError as error:
        raise ComposeError(f"{option}: {error}") from error
    names = names_in_one_key(song, skip, option)
    return OneKey(joined, names, join_notes(song, skipped_sections(song, skip)))


def in_one_key(song: Song) -> Song:
    """Return ``song`` with every chord written in its first key, and no later ``{key}``.

    A section, or a line outside the sections, after a later ``{key}`` is moved by its numbers
    (as :func:`songsheets.chords.transpose` does): chords over words, lead-ins, chord-only
    lines and chords in notes alike. Annotations and bar lines are left alone. A line outside
    the sections is in the key in force at its place in ``song.body``. The rest of a verse
    (:func:`~songsheets.compose.sections.rest_of`) is then joined to its first section, so the
    song has one section for it; use :func:`names_in_one_key` for the names ``skip`` takes.

    Raises:
        ComposeError: the source has no key change, a ``{key}`` is missing, bad or names the key
            already in force (from :func:`~songsheets.compose.chart.source_keys`), or a chord
            cannot be moved (the message names its section).

    """
    keys = source_keys(song)
    if len(keys) == 1:
        raise ComposeError("the song source has no key change")
    first = keys[0]
    number = 0
    body: list[Section | Line] = []
    loose = 0
    for item in song.body:
        if isinstance(item, Section):
            if item.key is not None:
                number += 1
            lines = tuple(_move_line(line, first, keys[number], item.label) for line in item.lines)
            body.append(replace(item, lines=lines, key=None))
        else:
            loose += 1
            where = f"item {loose} outside the sections"
            body.append(_move_line(item, first, keys[number], where))
    return _join(replace(song, body=tuple(body)), rest_of(song))[0]


def _walk(song: Song, skipped: frozenset[int]) -> tuple[list[int], list[str]]:
    """Return the sections the road map prints, in order, and the resolver's notes.

    The nth turn of a group takes its nth kept written copy. When the copies run out a chorus
    repeats its last copy and any other section is not printed again. A chorus is not printed
    when the section printed just before it is the same copy.
    """
    found_sections = sections(song)
    group_of = groups(song)
    removed = removed_groups(song, skipped)
    resolver = Resolver(song, skipped=skipped)
    printed: list[int] = []
    turns: dict[int, int] = {}
    for token in parse_roadmap(song.roadmap or ""):
        found = resolver.resolve(token)
        if found is None or found.group in removed:
            continue
        copies = [
            index
            for index, group in enumerate(group_of)
            if group == found.group and index not in skipped
        ]
        chorus = found_sections[found.section].kind is SectionKind.CHORUS
        for _ in range(token.count):
            turn = turns.get(found.group, 0)
            turns[found.group] = turn + 1
            if turn >= len(copies) and not chorus:
                continue
            index = copies[min(turn, len(copies) - 1)]
            if chorus and printed and found_sections[printed[-1]] == found_sections[index]:
                continue
            printed.append(index)
    return printed, resolver.notes


def with_repeated_chorus(
    song: Song, skip: tuple[str, ...] = (), option: str = "--repeat-chorus"
) -> Arranged:
    """Return ``song`` with its sections in road map order, a chorus at each turn it is sung.

    ``skip`` names sections of the source as written; they and their road map tokens are gone
    from the result, whose ``roadmap`` is the kept one. The nth turn of a group takes its nth
    written copy. Three kinds of item get no turn of their own: a written copy that gets no
    turn (unless it repeats a printed one), a section the road map never names, and a line
    between sections. Each stays after the first printing of the section written before it:
    the nearest earlier one that is printed, else the first. The notes are the dropped
    sections and the resolver's. ``option`` is how the caller writes the option
    (``--repeat-chorus``, or ``repeat-chorus`` on a service line); a refusal starts with it.

    Raises:
        ComposeError: the source has no road map or changes key, a ``skip`` name matches nothing
            or every section is skipped, or a road map token names no section.

    """
    if not parse_roadmap(song.roadmap or ""):
        raise ComposeError(f"{option}: the song source has no road map")
    if any(section.key is not None for section in sections(song)):
        raise ComposeError(
            f"{option}: the song source changes key; give no-key-change too, "
            "since the key a repeated chorus belongs in would be a guess"
        )
    skipped = skipped_sections(song, skip)
    printed, resolver_notes = _walk(song, skipped)
    found_sections = sections(song)
    group_of = groups(song)
    names = section_names(song)
    attached: dict[int | None, list[Section | Line]] = {}
    source_name: dict[int, str] = {}  # id of an attached Section object -> its source name
    home: dict[int, int | None] = {index: index for index in printed}
    last: int | None = None
    position = 0
    for item in song.body:
        if not isinstance(item, Section):
            attached.setdefault(None if last is None else home[last], []).append(item)
            continue
        index = position
        position += 1
        if index in printed:
            last = index
        elif index not in skipped and not any(
            group_of[other] == group_of[index] and found_sections[other] == item
            for other in printed
        ):
            key = None if last is None else home[last]
            attached.setdefault(key, []).append(item)
            source_name[id(item)] = names[index]
            home[index] = key
            last = index
    body: list[Section | Line] = list(attached.get(None, []))
    printed_names = [source_name[id(item)] for item in body if isinstance(item, Section)]
    placed: set[int] = set()
    for index in printed:
        body.append(found_sections[index])
        printed_names.append(names[index])
        if index not in placed:
            placed.add(index)
            extra = attached.get(index, [])
            body.extend(extra)
            printed_names.extend(source_name[id(x)] for x in extra if isinstance(x, Section))
    arranged = replace(song, body=tuple(body), roadmap=kept_roadmap(song, skipped))
    return Arranged(
        arranged, (*dropped_notes(song, skipped), *resolver_notes), tuple(printed_names)
    )


def repeated_for_chart(
    song: Song, skip: tuple[str, ...] = (), option: str = "--repeat-chorus"
) -> Arranged:
    """Return :func:`with_repeated_chorus`, plus the note that ``skip`` doubles a chorus.

    The arranged song is built with no skip, so a chart of it cannot make the note that a skip
    leaves a chorus twice running in the road map; it is made here, from ``song`` and ``skip``,
    and put after the other notes unless they hold it already.

    Raises:
        ComposeError: as :func:`with_repeated_chorus`, which ``option`` is passed to.

    """
    arranged = with_repeated_chorus(song, skip, option)
    doubled = doubled_note(song, skipped_sections(song, skip))
    if doubled is None or doubled in arranged.notes:
        return arranged
    return replace(arranged, notes=(*arranged.notes, doubled))


def _turned_back(note: str, pairs: tuple[tuple[str, str], ...]) -> str:
    """Return ``note`` with the section names it holds turned from ``pairs`` (built, source)."""
    for name, source in pairs:
        if note.startswith(f"{name}, "):
            return f"{source}, {note[len(name) + 2 :]}"
        if note == words_after(name):
            return words_after(source)
    for before, source_before in pairs:
        for after, source_after in pairs:
            if note == words_between(before, after):
                return words_between(source_before, source_after)
    return note


def in_source_names(arranged: Arranged, notes: tuple[str, ...]) -> tuple[str, ...]:
    """Return ``notes`` of a build of ``arranged.song`` with section names as the source has them.

    A note that starts ``<section>, ``, or says words come between two sections or after one,
    names the section as the arranged song counts it (``Chorus#2`` for the chorus printed a
    second time); it is turned back to the source's name, and a note that is then the same as
    one before it is dropped, so a chorus printed four times warns once. Notes that name no
    section are kept as they are.
    """
    try:
        built = section_names(arranged.song)
    except ComposeError:
        return notes
    pairs = tuple(zip(built, arranged.printed_names, strict=False))
    turned: list[str] = []
    for note in notes:
        note = _turned_back(note, pairs)
        if note not in turned:
            turned.append(note)
    return tuple(turned)


def chart_notes(arranged: Arranged, notes: tuple[str, ...]) -> tuple[str, ...]:
    """Return the notes of a chart of ``arranged.song``, in the order a chart without it has.

    ``notes`` are the chart's own, which :func:`in_source_names` turns to the source's names.
    A chart built from the source with a skip gives the missing-header notes (``no {composer}``)
    first, then the dropped sections and the road map's; the arrangement's notes
    (``arranged.notes``) go where those stand, after the missing-header notes.
    """
    turned = in_source_names(arranged, notes)
    lead = len(missing_notes(arranged.song))
    return (*turned[:lead], *arranged.notes, *turned[lead:])

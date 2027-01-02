"""Arrange a song for the charts of one build: one key throughout, or the chorus where it is sung.

Spec section 5, decisions S5 and S6. Each arrangement takes a ``Song`` and gives back the
``Song`` to chart, so the chart builders need no knowledge of either option. The functions
the commands call, one per option:

- ``--no-key-change``: :func:`one_key_for_chart` writes every chord in the first key, joins the
  parts of a verse (:mod:`songsheets.compose.join`) and turns the ``skip`` names to the joined
  song's.
- ``--repeat-chorus``: :func:`repeated_for_chart` puts the sections in road map order, a chorus
  at each turn it is sung.
- Both options: :func:`chart_notes` turns the notes of a chart of the arranged song back to the
  source's section names and line numbers, and puts the arrangement's own notes in their place.

The rest of the module is private to them. The lyrics sheets are not arranged here; they join
verses themselves.
"""

from dataclasses import dataclass, replace

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.chords import ChordError, format_chord, parse_letters, transpose
from songsheets.compose.chart import words_after, words_between
from songsheets.compose.header import missing_notes
from songsheets.compose.join import join_notes, joined_by, joined_sections
from songsheets.compose.model import ComposeError, outside_the_sections, renumbered
from songsheets.compose.roadmap import (
    Resolver,
    doubled_note,
    kept_roadmap,
    parse_roadmap,
    resolved_tokens,
)
from songsheets.compose.sections import (
    dropped_notes,
    groups,
    removed_groups,
    rest_of,
    section_names,
    sections,
    skipped_sections,
    source_keys,
)
from songsheets.compose.text import BRACKET, is_bar


@dataclass(frozen=True)
class Arranged:
    """A song arranged for one build, and the notes the arranging makes.

    ``printed_names`` must hold one name per section of ``song`` for ``chart_notes``, which raises
    ``ValueError`` otherwise (unless the sections cannot be named: then the notes stay as given).
    """

    song: Song
    notes: tuple[str, ...]
    printed_names: tuple[str, ...] = ()
    """Each section of ``song``, in order, as the source names it (``Chorus#2`` for a copy)."""
    loose: tuple[int, ...] = ()
    """Each line of ``song`` outside the sections, in order, as the source numbers it from 1."""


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
    """Return ``line`` with its chords moved from ``current`` to ``first``.

    Every bracket of a note is a chord, as a chart reads it: ``[*cresc.]`` in a note is refused
    here as it is by the chart.
    """
    if line.kind is LineKind.COMMENT:
        text = BRACKET.sub(
            lambda found: f"[{_moved(found.group(1), first, current, where)}]", line.text
        )
        return replace(line, text=text)
    if line.kind is LineKind.CHORDS_ONLY:
        tokens = tuple(
            token
            if is_bar(token) or token.startswith("*")
            else _moved(token, first, current, where)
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


def _names_in_one_key(
    song: Song, skip: tuple[str, ...], option: str = "--no-key-change"
) -> tuple[str, ...]:
    """Return ``skip``, names as ``song`` is written, as the names of ``_in_one_key(song)``.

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
    """Return ``song`` with every chord in its first key, and ``skip`` as names of that song.

    A section, or a line outside the sections, after a later ``{key}`` is moved by its numbers
    (as :func:`songsheets.chords.transpose` does): chords over words, lead-ins, chord-only
    lines and chords in notes alike. Annotations and bar lines are left alone. A line outside
    the sections is in the key in force at its place in ``song.body``. The result has no
    ``{key}`` after the first, and the rest of each verse
    (:func:`~songsheets.compose.sections.rest_of`) is joined to its first section
    (:func:`~songsheets.compose.join.joined_sections`), so the skip names are those of the
    joined song. ``notes`` says which verses were joined.

    ``option`` is how the caller writes the option (``--no-key-change``, or ``no-key-change`` on
    a service line); every refusal starts with it and says what to do, in the caller's form.

    Raises:
        ComposeError: the source has no key change, a ``{key}`` is missing, bad or names the key
            already in force, a chord cannot be moved (the message names its section), a
            ``skip`` name matches nothing, or it names the second part of a verse alone.

    """
    try:
        joined = _in_one_key(song, option)
    except ComposeError as error:
        raise ComposeError(f"{option}: {error}") from error
    names = _names_in_one_key(song, skip, option)
    return OneKey(joined, names, join_notes(song, skipped_sections(song, skip)))


def _in_one_key(song: Song, option: str = "--no-key-change") -> Song:
    """Return ``song`` with every chord written in its first key, and no later ``{key}``.

    Raises:
        ComposeError: the source has no key change, a ``{key}`` is missing, bad or names the key
            already in force (from :func:`~songsheets.compose.sections.source_keys`), or a chord
            cannot be moved. The message does not start with ``option``, which the caller adds.

    """
    keys = source_keys(song)
    if len(keys) == 1:
        raise ComposeError(
            f"the song source has no key change, so there is nothing to do; leave {option} out"
        )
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
            body.append(_move_line(item, first, keys[number], outside_the_sections(loose)))
    return joined_by(replace(song, body=tuple(body)), rest_of(song))


def _printing_order(song: Song, skipped: frozenset[int]) -> tuple[list[int], list[str]]:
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
    for token, found in resolved_tokens(resolver, song.roadmap or ""):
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


def _with_repeated_chorus(
    song: Song,
    skip: tuple[str, ...] = (),
    option: str = "--repeat-chorus",
    no_key_change: str = "--no-key-change",
) -> Arranged:
    """Return ``song`` with its sections in road map order, a chorus at each turn it is sung.

    ``skip`` names sections of the source as written; they and their road map tokens are gone
    from the result, whose ``roadmap`` is the kept one. The nth turn of a group takes its nth
    written copy. Three kinds of item get no turn of their own: a written copy that gets no
    turn (unless it repeats a printed one), a section the road map never names, and a line
    between sections. Each stays after the first printing of the section written before it:
    the nearest earlier one that is printed, else the first. The notes are the dropped
    sections and the resolver's. ``option`` and ``no_key_change`` are how the caller writes the
    two options; see :func:`repeated_for_chart`.

    Raises:
        ComposeError: as :func:`repeated_for_chart`.

    """
    if not parse_roadmap(song.roadmap or ""):
        fix = "write {x_roadmap: ...} in the song source"
        if not option.startswith("--"):
            fix = f"give roadmap ... on the service line, or {fix}"
        raise ComposeError(f"{option}: the song source has no road map; {fix}")
    if any(section.key is not None for section in sections(song)):
        raise ComposeError(
            f"{option}: the song source changes key; give {no_key_change} too, "
            "since the key a repeated chorus belongs in would be a guess"
        )
    skipped = skipped_sections(song, skip)
    printed, resolver_notes = _printing_order(song, skipped)
    found_sections = sections(song)
    group_of = groups(song)
    names = section_names(song)
    attached: dict[int | None, list[Section | Line]] = {}
    source_name: dict[int, str] = {}  # id of an attached Section object -> its source name
    source_number: dict[int, int] = {}  # id of a Line outside the sections -> its number
    home: dict[int, int | None] = {index: index for index in printed}
    last: int | None = None
    position = 0
    for item in song.body:
        if not isinstance(item, Section):
            source_number[id(item)] = len(source_number) + 1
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
    loose = tuple(source_number[id(item)] for item in body if isinstance(item, Line))
    return Arranged(
        arranged, (*dropped_notes(song, skipped), *resolver_notes), tuple(printed_names), loose
    )


def repeated_for_chart(
    song: Song,
    skip: tuple[str, ...] = (),
    option: str = "--repeat-chorus",
    no_key_change: str = "--no-key-change",
) -> Arranged:
    """Return ``song`` with its sections in road map order, and the notes the ordering makes.

    The nth turn of a group takes its nth written copy, and a chorus is at each turn it is
    sung. ``skip`` names sections of the source as written; they and their road map tokens are
    gone from the result, whose ``roadmap`` is the kept one. The result is built with no skip,
    so a chart of it cannot make the note that a skip leaves a chorus twice running in the road
    map; it is made here, from ``song`` and ``skip``, and put after the other notes.

    ``option`` and ``no_key_change`` are how the caller writes the two options
    (``--repeat-chorus`` and ``--no-key-change``, or ``repeat-chorus`` and ``no-key-change`` on
    a service line); a refusal starts with ``option`` and says what to do, in that form.

    Raises:
        ComposeError: the source has no road map or changes key, a ``skip`` name matches nothing
            or every section is skipped, or a road map token names no section.

    """
    arranged = _with_repeated_chorus(song, skip, option, no_key_change)
    doubled = doubled_note(song, skipped_sections(song, skip))
    if doubled is None:
        return arranged
    return replace(arranged, notes=(*arranged.notes, doubled))


def _turned_back(note: str, pairs: tuple[tuple[str, str], ...], loose: tuple[int, ...]) -> str:
    """Return ``note`` with the section names and line numbers it holds turned back.

    ``pairs`` holds each section's name as built and as the source has it; ``loose`` is
    :attr:`Arranged.loose`.
    """
    for name, source in pairs:
        if note.startswith(f"{name}, "):
            return f"{source}, {note[len(name) + 2 :]}"
        if note == words_after(name):
            return words_after(source)
    for before, source_before in pairs:
        for after, source_after in pairs:
            if note == words_between(before, after):
                return words_between(source_before, source_after)
    return renumbered(note, loose)


def _in_source_names(arranged: Arranged, notes: tuple[str, ...]) -> tuple[str, ...]:
    """Return ``notes`` of a build of ``arranged.song`` with section names as the source has them.

    A note that starts ``<section>, ``, or says words come between two sections or after one,
    names the section as the arranged song counts it (``Chorus#2`` for the chorus printed a
    second time); it is turned back to the source's name. A note that starts ``item N outside
    the sections`` names the line as the arranged song orders them; it is turned back to the
    source's number. A note that is then the same as one before it is dropped, so a chorus
    printed four times warns once. Notes that name no section or line are kept as they are.
    """
    try:
        built = section_names(arranged.song)
    except ComposeError:
        return notes
    # Every Arranged src builds has one printed name per section (see _with_repeated_chorus).
    # gremlin: pardon[equivalent] every Arranged src builds has one printed name per section
    pairs = tuple(zip(built, arranged.printed_names, strict=True))
    turned: list[str] = []
    for note in notes:
        note = _turned_back(note, pairs, arranged.loose)
        if note not in turned:
            turned.append(note)
    return tuple(turned)


def chart_notes(arranged: Arranged, notes: tuple[str, ...]) -> tuple[str, ...]:
    """Return the notes of a chart of ``arranged.song``, in the order a chart without it has.

    ``notes`` are the chart's own, turned to the source's section names and line numbers (see
    :func:`_in_source_names`). A chart built from the source with a skip gives the
    missing-header notes (``no {composer}``) first, then the dropped sections and the road
    map's; the arrangement's notes (``arranged.notes``) go where those stand, after the
    missing-header notes.
    """
    turned = _in_source_names(arranged, notes)
    header = set(missing_notes(arranged.song))
    return (
        *(note for note in turned if note in header),
        *arranged.notes,
        *(note for note in turned if note not in header),
    )

"""Join the parts of a verse that changes key half way into one section (spec decision S8).

A verse written in two parts, the second under a new ``{key}``, is two sections in the source
(:func:`~songsheets.compose.sections.rest_of` finds them). The lyrics sheets and the
one-key chart print it as one. This module does the join, and says in a note that it did:

- :func:`joined_sections` joins every verse; the service command uses it. :func:`joined_by`
  joins by a ``rest_of`` taken before the song was changed.
- :func:`joined_for_lyrics` joins with a skip list, for the two lyrics sheets, and gives
  the skip list back in the positions of the joined song.
- :func:`join_notes` makes the note for each verse joined; the lyrics sheets, the one-key chart
  and the service command use it.
"""

from dataclasses import replace

from songsheets.chordpro import Line, Section, Song
from songsheets.compose.sections import groups, rest_of, sections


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


def joined_by(song: Song, parents: tuple[int | None, ...]) -> Song:
    """Return ``song`` with each section that is the rest of another moved into it.

    ``parents`` is :func:`~songsheets.compose.sections.rest_of` of the song as it was written,
    for a caller that has changed the song since (moving its chords drops its ``{key}``
    lines, which ``rest_of`` reads).
    """
    return _join(song, parents)[0]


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
    song: Song,
    skipped: frozenset[int] = frozenset(),
    sheet: str = "",
    named: frozenset[int] | None = None,
) -> tuple[str, ...]:
    """Return one note for each verse of ``song`` that a join prints as one section.

    ``skipped`` holds positions of the song as written. A verse that is skipped, or whose rest
    is skipped in every part, is not joined, so it is not noted. Two sections given one label
    by mistake look the same as a verse that changes key, which is why each join is noted.
    ``sheet`` says where the join is when it is not the sheet the note is on (``" on the lyrics
    sheet"``, for a lyrics sheet beside a chart that keeps both keys). ``named`` is the groups
    (:func:`~songsheets.compose.sections.groups`) the road map names, when the sheet prints by
    the road map: a verse it does not name has no slide, which its own note says, so it gets no
    join note. None notes every join.
    """
    found = sections(song)
    group_of = groups(song)
    parents = rest_of(song)
    joined = dict.fromkeys(
        parent
        for index, parent in enumerate(parents)
        if parent is not None
        and index not in skipped
        and parent not in skipped
        and (named is None or group_of[parent] in named)
    )
    return tuple(
        f"{found[parent].label} is printed as one{sheet}: it changes key half way"
        for parent in joined
    )

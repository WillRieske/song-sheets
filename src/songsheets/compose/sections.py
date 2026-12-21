"""Sections of a song source: their names, keys and words, and which ones a build drops."""

import re

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.compose.model import ComposeError
from songsheets.compose.text import first_words

_PUNCTUATION = re.compile(r"[^\w\s]")


def sections(song: Song) -> tuple[Section, ...]:
    """Return the song's sections in the order written."""
    return tuple(item for item in song.body if isinstance(item, Section))


def section_names(song: Song) -> tuple[str, ...]:
    """Return each section's name for ``--skip`` (spec decision D27).

    A name is the label as written; a label that comes again is named with a count by
    position, so the second ``Chorus`` is ``Chorus#2``.

    Raises:
        ComposeError: two sections would get one name (a label written ``Chorus#2`` beside two
            plain ``Chorus`` sections).

    """
    seen: dict[str, int] = {}
    names: list[str] = []
    for section in sections(song):
        count = seen.get(section.label, 0) + 1
        seen[section.label] = count
        name = section.label if count == 1 else f"{section.label}#{count}"
        if name in names:
            raise ComposeError(
                f"two sections would both be named {name}: change the label that is written "
                f"{name}, so that --skip can tell them apart"
            )
        names.append(name)
    return tuple(names)


def skipped_sections(song: Song, skip: tuple[str, ...]) -> frozenset[int]:
    """Return the positions, in :func:`sections`, of the sections ``skip`` names.

    Names match in full, capital letters included (``bridge`` is not ``Bridge``).

    Raises:
        ComposeError: a name matches no section (the message lists the song's section
            names), a name is given twice, or every section is named.

    """
    names = section_names(song)
    positions = {name: index for index, name in enumerate(names)}
    chosen: set[int] = set()
    for name in skip:
        if name not in positions:
            known = f"its sections are {', '.join(names)}" if names else "the song has no sections"
            raise ComposeError(f"--skip {name}: the song has no section of that name; {known}")
        if positions[name] in chosen:
            raise ComposeError(f"--skip {name} is given twice")
        chosen.add(positions[name])
    if names and len(chosen) == len(names):
        raise ComposeError("--skip names every section: nothing left to build")
    return frozenset(chosen)


def dropped_notes(song: Song, skipped: frozenset[int]) -> list[str]:
    """Return one note per dropped section: its name and its first two words, if any (D27)."""
    names = section_names(song)
    found = sections(song)
    notes: list[str] = []
    for index in sorted(skipped):
        words = first_words(" ".join(word_lines(found[index])))
        notes.append(f"dropped {names[index]}: {words}" if words else f"dropped {names[index]}")
    return notes


def lyric_words(line: Line) -> str:
    """Return a lyric line's words with single spaces, without bar lines."""
    return " ".join(word for word in line.lyric.split() if word != "|")


def word_lines(section: Section) -> tuple[str, ...]:
    """Return the words of each lyric line of a section that has any."""
    found = (lyric_words(line) for line in section.lines if line.kind is LineKind.LYRIC)
    return tuple(words for words in found if words)


def words_key(section: Section) -> str:
    """Return a section's words with capitals and punctuation ignored, for comparing."""
    text = " ".join(word_lines(section))
    return " ".join(_PUNCTUATION.sub(" ", text).casefold().split())


def groups(song: Song) -> tuple[int, ...]:
    """Return, for each section, the position of the first section that is the same.

    Two sections are the same when they have the same label and the same words, chords,
    capitals and punctuation ignored (spec section 4.1: a chorus written out again in a new
    key is one section).
    """
    found = sections(song)
    keys = [words_key(section) for section in found]
    result: list[int] = []
    for index, section in enumerate(found):
        result.append(
            next(
                first
                for first in range(index + 1)
                if found[first].label == section.label and keys[first] == keys[index]
            )
        )
    return tuple(result)


def removed_groups(song: Song, skipped: frozenset[int]) -> frozenset[int]:
    """Return the groups every copy of which is skipped: only these leave the lyrics sheets."""
    group_of = groups(song)
    members: dict[int, set[int]] = {}
    for index, group in enumerate(group_of):
        members.setdefault(group, set()).add(index)
    return frozenset(group for group, indexes in members.items() if indexes <= skipped)


def check_repeated_labels(song: Song, skipped: frozenset[int]) -> None:
    """Refuse two kept sections with one label and different words (spec section 4.1).

    Readings are left out: each ``R`` takes the next ``Reading``, so they may differ.

    Raises:
        ComposeError: naming the label and saying to number the second one.

    """
    found = sections(song)
    first: dict[str, int] = {}
    for index, section in enumerate(found):
        if index in skipped or section.kind is SectionKind.READING:
            continue
        earlier = first.setdefault(section.label.casefold(), index)
        if earlier != index and words_key(found[earlier]) != words_key(section):
            raise ComposeError(
                f"two sections are labeled {section.label} and their words differ: label "
                f"the second one {section.label} 2 and name it so in the road map"
            )


def section_keys(song: Song) -> tuple[str | None, ...]:
    """Return the key each section is in: the song's key, changed by each ``{key}``."""
    key = song.key
    result: list[str | None] = []
    for section in sections(song):
        if section.key is not None:
            key = section.key
        result.append(key)
    return tuple(result)


def _lines_of(song: Song) -> list[Line]:
    """Return every line of the song's body, whether in a section or loose."""
    return [
        line
        for item in song.body
        for line in (item.lines if isinstance(item, Section) else (item,))
    ]


def has_chords(song: Song) -> bool:
    """Whether any line of the song carries a chord (annotations do not count)."""
    lines = _lines_of(song)
    return any(
        line.lead_in is not None
        or any(not mark.annotation for mark in line.chords)
        or any(token != "|" and not token.startswith("*") for token in line.tokens)
        for line in lines
    )


def has_words(song: Song) -> bool:
    """Whether any lyric line of the song holds words, in a section or loose in the body.

    A reading's text counts.
    """
    lines = _lines_of(song)
    return any(line.kind is LineKind.LYRIC and line.lyric.strip() for line in lines)

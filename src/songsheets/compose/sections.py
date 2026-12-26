"""Sections of a song source: their names, keys and words, and which ones a build drops."""

import re

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song, default_label
from songsheets.chords import ChordError, check_key, key_pitch
from songsheets.compose.model import ComposeError
from songsheets.compose.text import first_words

_PUNCTUATION = re.compile(r"[^\w\s]")
_REPEAT_COUNT = re.compile(r"\(?(?:x\d+|\d+x)\)?", re.IGNORECASE)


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
                f"two sections would both be named {name}: the label written {name} is the "
                f"name a second {name.rsplit('#', 1)[0]} gets; change the label that is "
                f"written {name}"
            )
        names.append(name)
    return tuple(names)


def skipped_sections(song: Song, skip: tuple[str, ...], option: str = "--skip") -> frozenset[int]:
    """Return the positions, in :func:`sections`, of the sections ``skip`` names.

    Names match in full, capital letters included (``bridge`` is not ``Bridge``). A section
    that is the rest of another (:func:`rest_of`) is skipped with it; its own name, such as
    ``Verse 3#2``, names it alone. ``option`` is how the caller writes the option (``--skip``,
    or ``skip`` on a service line); each refusal starts with it.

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
            raise ComposeError(f"{option} {name}: the song has no section of that name; {known}")
        if positions[name] in chosen:
            raise ComposeError(f"{option} {name} is given twice")
        chosen.add(positions[name])
    parents = rest_of(song)
    chosen |= {index for index, parent in enumerate(parents) if parent in chosen}
    if names and len(chosen) == len(names):
        raise ComposeError(f"{option} names every section: nothing left to build")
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
    """Return a lyric line's words with single spaces, without bar lines.

    A line with chords whose only words are a repeat count (``[C] | [G] x2``, ``(x2)``) holds
    no words: it is the chords' instruction, not a lyric.
    """
    words = [word for word in line.lyric.split() if word != "|"]
    has_chords = line.lead_in is not None or any(not mark.annotation for mark in line.chords)
    if has_chords and all(_REPEAT_COUNT.fullmatch(word) for word in words):
        return ""
    return " ".join(words)


def word_lines(section: Section) -> tuple[str, ...]:
    """Return the words of each lyric line of a section that has any."""
    found = (lyric_words(line) for line in section.lines if line.kind is LineKind.LYRIC)
    return tuple(words for words in found if words)


def _normal(text: str) -> str:
    """Return ``text`` with capitals and punctuation ignored, for comparing."""
    return " ".join(_PUNCTUATION.sub(" ", text).casefold().split())


def words_key(section: Section) -> str:
    """Return a section's words with capitals and punctuation ignored, for comparing."""
    return _normal(" ".join(word_lines(section)))


def _rest_of_before(found: Section, earlier: tuple[Section, ...], key: str | None) -> bool:
    """Whether ``found`` is the rest of the verse ``earlier`` holds, which ends in ``key``."""
    if found.key is None or key is None or found.label != earlier[0].label:
        # gremlin: pardon[equivalent] the one caller only asks yes or no, so None is False
        return False
    if found.kind is not earlier[0].kind or found.label == default_label(found.kind):
        # gremlin: pardon[equivalent] the one caller only asks yes or no, so None is False
        return False
    if not all(word_lines(part) for part in (*earlier, found)):
        # gremlin: pardon[equivalent] the one caller only asks yes or no, so None is False
        return False
    try:
        same_key = key_pitch(found.key) == key_pitch(key)
    except ChordError:
        same_key = True  # a key that cannot be read changes no key
    if same_key:
        # gremlin: pardon[equivalent] the one caller only asks yes or no, so None is False
        return False
    used = {words for part in earlier for words in _line_keys(part)}
    return used.isdisjoint(_line_keys(found))


def _line_keys(section: Section) -> set[str]:
    """Return each line of words of a section with capitals and punctuation ignored."""
    return {key for key in map(_normal, word_lines(section)) if key}


def rest_of(song: Song) -> tuple[int | None, ...]:
    """Return, for each section, the position of the section it is the rest of, else None.

    A section is the rest of the section before it (spec decision S8) when it follows it
    directly, with only a ``{key}`` between them, is of the same kind and has the same label
    (one written, not the label a bare ``{start_of_verse}`` gets), both hold words, that
    ``{key}`` changes the key in force, and no line of its words is a line of the earlier
    parts' (a chorus written again in a new key shares lines, so it is not one). A third part
    gives the first part's position.
    """
    found = sections(song)
    keys = section_keys(song)
    result: list[int | None] = [None] * len(found)
    index = -1
    follows = False  # whether the last item of the body was the section before this one
    for item in song.body:
        if not isinstance(item, Section):
            follows = False
            continue
        index += 1
        if follows:
            first = result[index - 1] if result[index - 1] is not None else index - 1
            assert first is not None
            earlier = tuple(
                found[other]
                for other in range(first, index)
                if other == first or result[other] == first
            )
            if _rest_of_before(item, earlier, keys[index - 1]):
                result[index] = first
        follows = True
    return tuple(result)


def groups(song: Song) -> tuple[int, ...]:
    """Return, for each section, the position of the first section that is the same.

    Two sections are the same when they have the same label and the same words, chords,
    capitals and punctuation ignored (spec section 4.1: a chorus written out again in a new
    key is one section). The rest of a verse (:func:`rest_of`) is in its first part's group.
    """
    found = sections(song)
    keys = [words_key(section) for section in found]
    parents = rest_of(song)
    result: list[int] = []
    for index, section in enumerate(found):
        parent = parents[index]
        if parent is not None:
            result.append(result[parent])
            continue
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


def source_keys(song: Song) -> tuple[str, ...]:
    """Return the song's key, then each later ``{key}``, every one checked.

    A later ``{key}`` must change the key: one naming the key already in force (the same
    pitch, however spelled) has no key-change cue to print, so it is an error (decision 6).

    Raises:
        ComposeError: no ``{key}``, a key that is not a major key, or a later ``{key}`` naming
            the key already in force.

    """
    keys: list[tuple[str | None, str | None]] = [(None, song.key)]
    keys += [(section.label, section.key) for section in sections(song) if section.key is not None]
    checked: list[str] = []
    for label, key in keys:
        if key is None:
            raise ComposeError("the song source has chords but no {key}")
        try:
            checked.append(check_key(key))
        except ChordError as error:
            raise ComposeError(f"{{key: {key}}}: {error}") from error
        if label is not None and key_pitch(checked[-1]) == key_pitch(checked[-2]):
            raise ComposeError(
                f"{label}: {{key: {key}}} names the key already in force, so there is no key change"
            )
    return tuple(checked)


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

    A reading's text counts; a chord line whose only words are a repeat count (``[C] | [G] x2``)
    does not (:func:`lyric_words`).
    """
    lines = _lines_of(song)
    return any(line.kind is LineKind.LYRIC and lyric_words(line) for line in lines)

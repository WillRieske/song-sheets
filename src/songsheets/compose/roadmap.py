"""The road map: which section each token names, and the order the lyrics sheets print.

Spec section 4.1, "Slide order comes from the road map". The token table is
``profile.ROADMAP_TOKENS``; a token not in it is looked up by the song's own labels.
"""

import itertools
import re
from collections.abc import Iterator
from dataclasses import dataclass

from songsheets.chordpro import Section, SectionKind, Song
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.compose.sections import (
    check_repeated_labels,
    groups,
    removed_groups,
    section_names,
    sections,
    skipped_sections,
    word_lines,
)
from songsheets.profile import ROADMAP_TOKENS

_ALSO = {"C": ("Refrain",), "P": ("Prechorus",), "I": ("Instrumental",)}
"""Other labels a table letter stands for, tried after the table's own (spec 4.1 token table)."""

_NEED_NO_SECTION = frozenset({"I", "E", "O"})
"""Letters that may name a passage written only as a note: with no section, no slide."""

_TABLE = re.compile(r"(?P<letter>[A-Z])(?P<number>\d*)(?P<star>\*?)")
_PIECE = re.compile(r"[A-Z]\*?")
_WORD_BREAK = re.compile(r"[\s-]+")


@dataclass(frozen=True)
class Token:
    """One road map token: ``text`` as written, the ``base`` it repeats, and ``count``.

    ``CC`` is ``Token("CC", "C", 2)``; ``V1`` is ``Token("V1", "V1", 1)``. A part of a mixed
    token such as ``CC*`` has the token as written in ``whole``.
    """

    text: str
    base: str
    count: int
    whole: str | None = None


@dataclass(frozen=True)
class Found:
    """The section a token names: its position in ``sections(song)`` and its group."""

    section: int
    group: int


@dataclass(frozen=True)
class Block:
    """Lines printed together: one slide, or one section of the congregation sheet."""

    lines: tuple[str, ...]
    bold: bool


@dataclass(frozen=True)
class Marker:
    """A repeat marker of the slide lyrics sheet, such as ``(Chorus x2)`` (rules 3.1, 5)."""

    text: str


def _mixed(part: str) -> list[str] | None:
    """Return the pieces of a token that mixes one letter plain and starred, else None.

    ``CC*`` gives the pieces ``C`` and ``C*``. ``C*C*`` is one piece repeated, and ``PC*``
    has two different letters, so neither is mixed.
    """
    if "*" not in part or not re.fullmatch(r"(?:[A-Z]\*?){2,}", part):
        return None
    pieces = _PIECE.findall(part)
    letters = {piece[0] for piece in pieces}
    return pieces if len(letters) == 1 and len(set(pieces)) > 1 else None


def parse_roadmap(text: str) -> tuple[Token, ...]:
    """Split a road map into tokens; a token made of one part repeated counts the repeats.

    A token that mixes one letter plain and starred (``CC*``) is split letter by letter.
    """
    tokens: list[Token] = []
    for part in (piece.strip() for piece in text.split("-")):
        if not part:
            continue
        mixed = _mixed(part)
        if mixed is not None:
            tokens.extend(Token(piece, piece, 1, part) for piece in mixed)
            continue
        size = next(
            size
            for size in range(1, len(part) + 1)
            if len(part) % size == 0 and part[:size] * (len(part) // size) == part
        )
        tokens.append(Token(part, part[:size], len(part) // size))
    return tuple(tokens)


def _abbreviates(token: str, label: str) -> bool:
    """Whether ``token`` is the initials of ``label`` (``PC``) or starts it (``Int``).

    A starred token (``PC*``) names a starred label only.
    """
    if token.endswith("*"):
        return (  # gremlin: pardon[equivalent] the callers only ask yes or no, so None is False
            label.endswith("*") and _abbreviates(token[:-1], label[:-1])
        )
    initials = "".join(word[0] for word in _WORD_BREAK.split(label) if word)
    return initials == token or label.startswith(token)


class Resolver:
    """Finds the section each road map token names, taking the tokens in road map order.

    ``notes`` collects what the build reports: tokens matched by a guess, and ``I``, ``E`` or
    ``O`` tokens with no section. A token picks among the sections ``skipped`` leaves in; only
    when every section it could name is skipped does it name a skipped one, which the caller
    then drops with its group.
    """

    def __init__(
        self,
        song: Song,
        folder_charts: tuple[FolderChart, ...] = (),
        skipped: frozenset[int] = frozenset(),
    ) -> None:
        """Prepare to resolve the tokens of ``song``'s road map."""
        self._skipped = skipped
        self._sections = sections(song)
        self._groups = groups(song)
        self._charts = folder_charts
        self._readings = [
            index
            for index, section in enumerate(self._sections)
            if section.kind is SectionKind.READING
        ]
        self.notes: list[str] = []

    def resolve(self, token: Token) -> Found | None:
        """Return the section ``token`` names, or None for ``I``, ``E`` or ``O`` with none.

        A table letter names the first kept section with its label: ``C`` names ``Chorus``,
        ``R2`` names ``Reading 2``, ``C*`` names ``Chorus*``; when there is no ``Chorus*``, ``C*``
        names the plain ``Chorus`` and the build notes the guess. Each plain ``R`` takes the next
        ``Reading`` section in the order written, leaving out any that an ``R<n>`` token has
        named.

        Raises:
            ComposeError: naming the token, when it names no section (and is not ``I``,
                ``E`` or ``O``), matches two different sections, repeats a reading, or finds
                its section only in one of ``folder_charts``.

        """
        match = _TABLE.fullmatch(token.base)
        if match is None or match["letter"] not in ROADMAP_TOKENS:
            return self._look_up(token)
        letter, number, star = match["letter"], match["number"], match["star"]
        if letter == "R":
            if token.count > 1:
                raise ComposeError(f"road map token {token.text}: a reading is not repeated")
            if not number and not star:
                return self._reading(token)
        index = self._table_section(letter, number, star)
        if index is None and star:
            index = self._table_section(letter, number, "")
            if index is not None:
                self._note(
                    f"road map token {token.text} is taken to mean {self._sections[index].label}"
                )
        if index is not None:
            if letter == "R" and index in self._readings:
                self._readings.remove(index)
            return Found(index, self._groups[index])
        if letter in _NEED_NO_SECTION:
            self._note(f"road map token {token.text} has no section, so it makes no slide")
            return None
        raise ComposeError(f"road map token {token.text} names no section of the song source")

    def _table_section(self, letter: str, number: str, star: str) -> int | None:
        """Return the first kept section a table letter, number and star name, else None."""
        for name in (ROADMAP_TOKENS[letter], *_ALSO.get(letter, ())):
            index = self._first_kept((f"{name} {number}" if number else name) + star)
            if index is not None:
                return index
        return None

    def _note(self, text: str) -> None:
        """Report ``text`` once, however many tokens give rise to it."""
        if text not in self.notes:
            self.notes.append(text)

    def _first_kept(self, label: str) -> int | None:
        """Return the first section labeled ``label`` that is kept, else the first at all."""
        matches = [index for index, section in enumerate(self._sections) if section.label == label]
        kept = [index for index in matches if index not in self._skipped]
        pool = kept or matches
        return pool[0] if pool else None

    def _reading(self, token: Token) -> Found:
        """Return the next ``Reading`` section for an ``R`` token."""
        if not self._readings:
            raise ComposeError(f"road map token {token.text}: no Reading section is left for it")
        kept = [index for index in self._readings if index not in self._skipped]
        index = (kept or self._readings)[0]
        self._readings.remove(index)
        return Found(index, self._groups[index])

    def _abbreviated(self, base: str) -> list[tuple[int, Section]]:
        """Return each section whose label ``base`` abbreviates, with its index."""
        return [
            (index, section)
            for index, section in enumerate(self._sections)
            if _abbreviates(base, section.label)
        ]

    def _look_up(self, token: Token) -> Found:
        """Match a token that is not in the table by the song's labels, then the charts'."""
        candidates = self._abbreviated(token.base)
        if not candidates and token.base.endswith("*"):
            candidates = self._abbreviated(token.base[:-1])
        kept = [item for item in candidates if item[0] not in self._skipped]
        first_of: dict[int, int] = {}
        for index, _ in kept or candidates:
            first_of.setdefault(self._groups[index], index)
        matches = sorted(first_of)
        if len(matches) == 1:
            index = first_of[matches[0]]
            if self._sections[index].label != token.base:
                self._note(
                    f"road map token {token.text} is taken to mean {self._sections[index].label}"
                )
            return Found(index, matches[0])
        if matches:
            labels = ", ".join(self._sections[first_of[group]].label for group in matches)
            raise ComposeError(
                f"road map token {token.text} matches more than one section: {labels}"
            )
        for chart in self._charts:
            for label in chart.labels:
                if _abbreviates(token.base, label):
                    raise ComposeError(
                        f"road map token {token.text}: the song source has no {label} section, "
                        f"but the chart {chart.name} has one; add the section to the song source"
                    )
        raise ComposeError(f"road map token {token.text} matches no section of the song source")


def resolved_tokens(
    resolver: Resolver, roadmap: str, *, lenient: bool = False
) -> Iterator[tuple[Token, Found | None]]:
    """Yield each token of ``roadmap`` with the section ``resolver`` finds for it.

    The section is None for an ``I``, ``E`` or ``O`` token with no section. A token that
    names no section raises ``ComposeError`` as :meth:`Resolver.resolve` does, unless
    ``lenient``: then its section is None too, for a caller that keeps such a token as
    written (spec 4.1).
    """
    for token in parse_roadmap(roadmap):
        try:
            found = resolver.resolve(token)
        except ComposeError:
            if not lenient:
                raise
            found = None
        yield token, found


def _printed(parts: list[tuple[Token, bool]]) -> str:
    """Return a mixed token as written when all its parts are kept, else its kept parts."""
    if all(stays for _, stays in parts):
        return parts[0][0].whole or ""
    return "".join(token.text for token, stays in parts if stays)


def kept_roadmap(song: Song, skipped: frozenset[int]) -> str | None:
    """Return the road map a chart prints: the tokens of fully skipped sections removed.

    A token whose section cannot be found is kept as written: charts still build (spec 4.1).
    None when the song has no road map or every token is removed.
    """
    if song.roadmap is None:
        return None
    removed = removed_groups(song, skipped)
    resolver = Resolver(song, skipped=skipped)
    kept: list[str] = []
    parts: list[tuple[Token, bool]] = []  # the parts of one mixed token, and whether each is kept
    for token, found in resolved_tokens(resolver, song.roadmap, lenient=True):
        stays = found is None or found.group not in removed
        if token.whole is None:
            if stays:
                kept.append(token.text)
            continue
        parts.append((token, stays))
        if len(parts) == len(_PIECE.findall(token.whole)):
            kept.append(_printed(parts))
            parts = []
    return "-".join(text for text in kept if text) or None


def doubled_note(song: Song, skipped: frozenset[int]) -> str | None:
    """Return a note when skipping leaves a chorus token twice running that the source does not.

    The road map is read by what is sung: ``CC`` is two ``C``, and ``CC*`` is ``C`` then
    ``C*``. A run of one chorus token in the kept road map is new when two of its neighbors
    were not neighbors in the source's. The note names the skipped sections before the first
    such run, how many times the token runs, how many places there are when more than one, and
    the kept road map as printed. None when the source has no road map or no such run appears.
    """
    if song.roadmap is None:
        return None
    removed = removed_groups(song, skipped)
    names = section_names(song)
    found_sections = sections(song)
    resolver = Resolver(song, skipped=skipped)
    kept: list[tuple[str, int, bool]] = []  # token, place among all tokens sung, is a chorus
    dropped: list[tuple[int, str]] = []  # place and section name of each token skipped
    place = 0
    for token, found in resolved_tokens(resolver, song.roadmap, lenient=True):
        for _ in range(token.count):
            if found is not None and found.group in removed:
                dropped.append((place, names[found.section]))
            else:
                chorus = found is not None and found_sections[found.section].kind is (
                    SectionKind.CHORUS
                )
                kept.append((token.base, place, chorus))
            place += 1
    runs: list[list[tuple[str, int, bool]]] = []
    for _, group in itertools.groupby(kept, key=lambda item: item[0]):
        run = list(group)
        if run[0][2] and any(
            after[1] != before[1] + 1 for before, after in itertools.pairwise(run)
        ):
            runs.append(run)
    if not runs:
        return None
    first = runs[0]
    # gremlin: pardon[equivalent] a dropped token and a kept one never share a place
    between = dict.fromkeys(name for where, name in dropped if first[0][1] < where < first[-1][1])
    times = "twice" if len(first) == 2 else f"{len(first)} times"
    where = f", in {len(runs)} places" if len(runs) > 1 else ""
    return (
        f"skipping {', '.join(between)} leaves {first[0][0]} {times} running in the road map"
        f"{where} ({kept_roadmap(song, skipped)}); to change it, give the whole road map "
        "(roadmap ... on the service line)"
    )


NOTHING_LEFT = "the road map and skip leave no section"
"""The error when a service line's road map and ``skip`` together drop every section."""


@dataclass(frozen=True)
class RoadmapDrop:
    """What a service line's road map leaves out of a song (service spec section 1)."""

    names: tuple[str, ...]
    """The sections no token names, as ``--skip`` names them (``Chorus#2``), in written order."""
    notes: tuple[str, ...]
    """The resolver's notes: tokens matched by a guess, ``I``/``E``/``O`` with no section."""


def unnamed_sections(
    song: Song, roadmap: str, skip: tuple[str, ...] = (), option: str = "--skip"
) -> RoadmapDrop:
    """Return the sections a service line's ``roadmap`` never names, and the notes it makes.

    A section counts as named when a token names any section of its group, so a chorus
    written out again after a key change stays when the road map names ``C``. ``skip`` (the
    service line's own) is applied first, so a token picks a section it leaves in. Unlike a
    source's own road map, a token that names no section is an error here. ``option`` is how
    the caller writes the skip option (``skip`` on a service line); a refusal about it
    starts with it.

    Raises:
        ComposeError: a token names no section or two (from :meth:`Resolver.resolve`), a
            ``skip`` name matches no section, ``skip`` and the road map leave no section, or
            two sections would get one name (from
            :func:`~songsheets.compose.sections.section_names`).

    """
    names = section_names(song)
    # Checked first so this message wins over skipped_sections' --skip one (this also hides
    # a skip name given twice).
    if names and set(skip) >= set(names):
        raise ComposeError(NOTHING_LEFT)
    resolver = Resolver(song, skipped=skipped_sections(song, skip, option))
    named: set[int] = set()
    for _, found in resolved_tokens(resolver, roadmap):
        if found is not None:
            named.add(found.group)
    found_groups = groups(song)
    dropped = tuple(name for index, name in enumerate(names) if found_groups[index] not in named)
    if names and set(skip) | set(dropped) >= set(names):
        raise ComposeError(NOTHING_LEFT)
    return RoadmapDrop(dropped, tuple(resolver.notes))


def words_drop(
    song: Song, words: str, skip: tuple[str, ...] = (), option: str = "--skip"
) -> RoadmapDrop:
    """Return the sections a service line's ``words`` never names, and the notes it makes.

    As :func:`unnamed_sections`, but a token whose section ``skip`` leaves out is an error: a
    section asked for by name must not go missing.

    Raises:
        ComposeError: such a token, or as :func:`unnamed_sections`.

    """
    skipped = skipped_sections(song, skip, option)
    names = section_names(song)
    for token, found in resolved_tokens(Resolver(song, skipped=skipped), words):
        if found is not None and found.section in skipped:
            raise ComposeError(f"{token.text} names {names[found.section]}, which skip leaves out")
    return unnamed_sections(song, words, skip, option)


def named_groups(song: Song, skipped: frozenset[int]) -> frozenset[int] | None:
    """Return the groups the road map names, or None when it has none or cannot be read.

    ``skipped`` is as for :class:`Resolver`. A road map that names no section is not an error
    here: the sheet that prints from it raises that error.
    """
    if not parse_roadmap(song.roadmap or ""):
        return None
    resolver = Resolver(song, skipped=skipped)
    try:
        return frozenset(
            found.group
            for _, found in resolved_tokens(resolver, song.roadmap or "")
            if found is not None
        )
    except ComposeError:
        return None


def _walk(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> list[tuple[Found, int]] | None:
    """Return each kept token's section and count in road map order; None with no road map."""
    tokens = parse_roadmap(song.roadmap or "")
    if not tokens:
        notes.append(
            "the song source has no road map: each section is printed once, in the order written"
        )
        return None
    removed = removed_groups(song, skipped)
    resolver = Resolver(song, folder_charts, skipped)
    walked: list[tuple[Found, int]] = []
    for token, found in resolved_tokens(resolver, song.roadmap or ""):
        if found is not None and found.group not in removed:
            walked.append((found, token.count))
    notes.extend(resolver.notes)
    return walked


def _written_order(song: Song, skipped: frozenset[int]) -> list[int]:
    """Return each kept group's first kept section, in the order written."""
    group_of = groups(song)
    first_kept: dict[int, int] = {}
    for index, group in enumerate(group_of):
        if index not in skipped:
            first_kept.setdefault(group, index)
    return sorted(first_kept.values())


def split_blocks(lines: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Cut a section into slides of four lines; one or two left over join the slide before.

    Five or six lines stay one block; seven are four and three; nine are four and five.
    """
    chunks = [lines[start : start + 4] for start in range(0, len(lines), 4)]
    if len(chunks) > 1 and len(chunks[-1]) <= 2:
        last = chunks.pop()
        chunks[-1] = chunks[-1] + last
    return tuple(chunks)


def slide_order(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> tuple[Block | Marker, ...]:
    """Return the slide lyrics sheet's blocks and repeat markers (rules 3.1; spec 4.1).

    The first time a section is sung its words are printed in slides; later a marker is.
    A section with no words makes nothing. A reading prints whole, on one slide, every time.

    Raises:
        ComposeError: two kept sections share a label and differ in words, a road map token
            cannot be resolved, or nothing is left to print.

    """
    check_repeated_labels(song, skipped)
    found_sections = sections(song)
    walked = _walk(song, skipped, folder_charts, notes)
    named = walked is not None
    if walked is None:
        walked = [(Found(index, groups(song)[index]), 1) for index in _written_order(song, skipped)]
    else:
        _note_unnamed(song, skipped, walked, notes)
    items: list[Block | Marker] = []
    seen: set[int] = set()
    for found, count in walked:
        section = found_sections[found.section]
        lines = word_lines(section)
        if not lines:
            continue
        if section.kind is SectionKind.READING:
            items.append(Block(lines, bold=False))
            continue
        if found.group in seen:
            times = "" if count == 1 else f" x{count}"
            items.append(Marker(f"({section.label}{times})"))
            continue
        seen.add(found.group)
        bold = section.kind is SectionKind.CHORUS
        items.extend(Block(chunk, bold) for chunk in split_blocks(lines))
        if count > 1:
            items.append(Marker(f"(x{count})"))
    if not any(isinstance(item, Block) for item in items):
        raise ComposeError(
            "no section the road map names has words to print"
            if named
            else "no section of the song source has words to print"
        )
    return tuple(items)


def _note_unnamed(
    song: Song, skipped: frozenset[int], walked: list[tuple[Found, int]], notes: list[str]
) -> None:
    """Add a note, by label, for each kept section with words the road map never names."""
    found_sections = sections(song)
    named = {found.group for found, _ in walked}
    for index in _written_order(song, skipped):
        section = found_sections[index]
        if groups(song)[index] not in named and word_lines(section):
            notes.append(f"{section.label} is not in the road map, so it has no slide")


def congregation_order(
    song: Song,
    skipped: frozenset[int],
    folder_charts: tuple[FolderChart, ...],
    notes: list[str],
) -> tuple[Block, ...]:
    """Return the congregation sheet's blocks: each section with words once (rules 3.2).

    In the order each is first sung in the road map; then each section the road map never
    names, in the order written. A reading the road map does not name stays in its written
    place, after the section written just before it. No block is bold: the congregation sheet
    sets a chorus like a verse (rules document 3.2 rule 2, changed 2026-12-10).

    Raises:
        ComposeError: as :func:`slide_order`.

    """
    check_repeated_labels(song, skipped)
    found_sections = sections(song)
    group_of = groups(song)
    walked = _walk(song, skipped, folder_charts, notes)
    order: list[int] = []
    printed: dict[int, int] = {}
    for found, _ in walked or ():
        if found.group not in printed:
            order.append(found.group)
            printed[found.group] = found.section
    for index in _written_order(song, skipped):
        group = group_of[index]
        if group in printed:
            continue
        before = [group_of[earlier] for earlier in range(index) if group_of[earlier] in printed]
        if found_sections[index].kind is SectionKind.READING:
            # After the section written just before it; with none before it, first.
            order.insert(order.index(before[-1]) + 1 if before else 0, group)
        else:
            order.append(group)
        printed[group] = index
    blocks = tuple(
        Block(word_lines(found_sections[printed[group]]), False)
        for group in order
        if word_lines(found_sections[printed[group]])
    )
    if not blocks:
        raise ComposeError("no section of the song source has words to print")
    return blocks

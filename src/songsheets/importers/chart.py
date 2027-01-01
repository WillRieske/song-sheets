"""Read a chart (house, loose Word, or chords-over-words text) into a song source.

The lines before the first blank line are the header: the title, the authors and the road
map line (rules document 2.1); a header line that is none of these is noted, never guessed
at. Then each label starts a section, which runs to the next blank line or label; a chord line
pairs with the lyric line under it; a note before a section or between sections stays a
comment of the song, and one inside a section a comment of that section. The CCLI line is
read last. See spec section 4.1 for each rule.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.chords import ChordError, parse_numbers
from songsheets.importers.ccli import CcliLine, credits_authors, read_ccli_line
from songsheets.importers.classify import Role, classify, verse_number
from songsheets.importers.header import (
    HeaderLine,
    authors_in,
    dropped_from_authors,
    leftover,
    read_header_line,
)
from songsheets.importers.key_cues import find_key_cue, key_moved
from songsheets.importers.labels import (
    is_house_label,
    looks_like_label,
    read_label,
    split_cue,
)
from songsheets.importers.lines import SourceLine, line_numbers, without_start
from songsheets.importers.marks import (
    Spelling,
    chord_only_line,
    chord_tokens,
    is_chord,
    is_chord_line_word,
    note_text,
    pair_line,
)
from songsheets.importers.names import (
    ChartName,
    capital_small_word,
    folder_spelling,
    house_title,
    major_key,
    read_chart_name,
    same_key,
    source_key,
)
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteList,
    SongImportError,
    SourceKind,
    checked_song,
    has_brackets,
    note_parenthesized,
    parenthesize_header,
    parenthesized,
    place_of,
    withhold_license,
)

_BY = re.compile(r"\s+by\s+")
_HEADING_MARKS = re.compile(r"^#+\s*")
_LOOKS_LIKE_CHORDS = (
    "looks like a chord line but was read as words; an item on it is not a chord this tool knows"
)


@dataclass
class _Section:
    """A section being read."""

    label: str
    kind: SectionKind
    key: str | None
    lines: list[Line] = field(default_factory=list)


def _ends_header(lines: Sequence[SourceLine], roles: Sequence[Role], index: int) -> bool:
    """Return whether the line at ``index`` is a blank, chord, label or CCLI line."""
    role = roles[index]
    return role in (Role.BLANK, Role.CHORDS, Role.CCLI) or (
        role is Role.LABEL and looks_like_label(lines[index].text)
    )


def _header_end(lines: Sequence[SourceLine], roles: Sequence[Role], start: int) -> int:
    """Return the index of the first line after the header that starts at ``start``."""
    end = start
    while end < len(lines) and not _ends_header(lines, roles, end):
        end += 1
    return end


def _remark_end(lines: Sequence[SourceLine], roles: Sequence[Role], first: int) -> int:
    """Return the index of the first line after the remark that opens a parenthesis at ``first``.

    The remark ends with the line that closes the parenthesis, and never runs past a blank,
    chord, label or CCLI line.
    """
    depth, end = 0, first
    while end < len(lines) and (end == first or not _ends_header(lines, roles, end)):
        depth += lines[end].text.count("(") - lines[end].text.count(")")
        end += 1
        if depth <= 0:
            break
    return end


def _kept_title(title: str, options: ImportOptions, notes: NoteList, *, spell: bool = True) -> str:
    """Return the title the source keeps, with the notes on how it was settled.

    It takes the song folder's spelling (``spell``) when the letters agree. A small word with a
    capital inside the title it keeps is noted once.
    """
    if spell and options.song_name is not None:
        spelled = house_title(title, options.song_name)
        if spelled != title:
            notes.changed("the title takes the song folder's spelling")
            title = spelled
    capital = capital_small_word(title)
    if capital is not None:
        notes.guessed(f'the title capitals "{capital}"; tidy {{title}} if that is not wanted')
    return title


@dataclass
class _Header:
    """What the header of a chart holds."""

    title: str | None = None
    composer: str | None = None
    line: HeaderLine | None = None


def _before_bold(line: SourceLine) -> tuple[str, str]:
    """Split a house line at its first bold character: (text before it, text left in the rest).

    Both have the road map, tempo and ``Key:`` taken out.
    """
    cut = next(
        (i for i, style in enumerate(line.styles) if style.bold and not line.text[i].isspace()),
        len(line.text),
    )
    return leftover(line.text[:cut]), leftover(line.text[cut:])


def _take_authors(
    found: HeaderLine, line: SourceLine, header: _Header, notes: NoteList, *, house: bool
) -> HeaderLine:
    """Read the text beside a tempo or ``Key:`` as the authors; return the line without it."""
    text = found.rest
    tail = ""
    if house:
        text, tail = _before_bold(line)
    written = authors_in(text)
    if written is None:
        return found
    header.composer = written
    if not house:
        notes.guessed(f"line {line.number}: read as the authors line")
    if tail.strip(" ,;~"):
        notes.left_out(f"line {line.number}: bold text after the authors was not kept")
    for thing in dropped_from_authors(text):
        plural = "were" if thing == "parentheses" else "was"
        notes.left_out(f"line {line.number}: the {thing} in the authors line {plural} not kept")
    return replace(found, unread=tuple(part for part in found.unread if part != "text"))


def _add_header_line(header: _Header, found: HeaderLine, number: int, notes: NoteList) -> None:
    """Keep each part of ``found`` that no earlier header line gave; note each that did."""
    held = header.line
    if held is None:
        header.line = found
        for part in found.unread:
            notes.left_out(f"line {number}: the {part} in the road map line was not read")
        return
    taken = {
        "road map": (held.roadmap, found.roadmap),
        "tempo": (held.tempo, found.tempo),
        "key": (held.key, found.key),
    }
    for name, (first, later) in taken.items():
        if first is not None and later is not None:
            notes.left_out(f"line {number}: the {name} was already read from an earlier line")
    header.line = replace(
        held,
        roadmap=held.roadmap or found.roadmap,
        tempo=held.tempo or found.tempo,
        key=held.key or found.key,
        has_key_field=held.has_key_field or found.has_key_field,
    )
    for part in found.unread:
        notes.left_out(f"line {number}: the {part} in the road map line was not read")


def _read_header(
    lines: Sequence[SourceLine],
    roles: Sequence[Role],
    *,
    house: bool,
    kind: SourceKind,
    options: ImportOptions,
    notes: NoteList,
) -> tuple[_Header, int]:
    """Read the header; return it and the index of the first body line.

    A text file whose first line opens a parenthesis starts with a remark, not a title, when the
    song folder's name is known: the remark is left out and the folder's name is the title.
    """
    header = _Header()
    shown = [index for index, role in enumerate(roles) if role is not Role.BLANK]
    if not shown:
        raise SongImportError("the file holds no text")
    first = shown[0]
    if roles[first] in (Role.CHORDS, Role.CCLI) or (
        roles[first] is Role.LABEL and looks_like_label(lines[first].text)
    ):
        what = {Role.CHORDS: "a chord line", Role.CCLI: "the CCLI line"}.get(
            roles[first], "a section label"
        )
        notes.guessed(f"line {lines[first].number}: the file starts with {what}, not a title")
        return header, first
    remark_end = first + 1
    if (
        kind is SourceKind.TEXT_CHART
        and options.song_name is not None
        and lines[first].text.lstrip().startswith("(")
    ):
        remark_end = _remark_end(lines, roles, first)
        left = line_numbers([line.number for line in lines[first:remark_end]])
        notes.left_out(f"{left}: a remark in parentheses was left out")
        header.title = _kept_title(folder_spelling(options.song_name), options, notes, spell=False)
    else:
        header.title = lines[first].text.strip()
        if kind is SourceKind.TEXT_CHART:
            header.title = _HEADING_MARKS.sub("", header.title) or header.title
        if not house:
            parts = _BY.split(header.title, maxsplit=1)
            if len(parts) == 2:
                header.title, header.composer = parts[0].strip(), parts[1].strip()
                notes.guessed(f"line {lines[first].number}: the title line was split at 'by'")
        header.title = _kept_title(header.title, options, notes)
    end = _header_end(lines, roles, remark_end)
    for line in lines[remark_end:end]:
        found = read_header_line(line.text)
        style = line.first_style()
        may_be_authors = style is not None and (
            (style.italic and not style.bold) if house else True
        )
        if (
            found is not None
            and found.roadmap is None
            and found.rest
            and "tempo" not in found.unread
            and header.composer is None
            and may_be_authors
        ):
            found = _take_authors(found, line, header, notes, house=house)
        if found is not None:
            _add_header_line(header, found, line.number, notes)
        elif (
            header.composer is None
            and header.line is None
            and style is not None
            and (style.italic or not house)
            and not (kind is SourceKind.TEXT_CHART and line.text.lstrip().startswith("("))
        ):
            header.composer = line.text.strip()
            if not house:
                notes.guessed(f"line {line.number}: read as the authors line")
        else:
            notes.left_out(f"line {line.number}: a header line that was not placed")
    return header, end


def _spelling_kind(lines: Sequence[SourceLine], roles: Sequence[Role]) -> bool:
    """Return whether the chart is written in numbers, from its first chord."""
    for line, role in zip(lines, roles, strict=True):
        if role is not Role.CHORDS:
            continue
        for token in chord_tokens(line):
            if token.kind != "chord" or token.text == "N.C.":
                continue
            try:
                parse_numbers(token.text)
            except ChordError:
                return False
            return True
    return False


def _reference_key(
    *,
    numbers: bool,
    header: HeaderLine | None,
    name: ChartName | None,
    options: ImportOptions,
    notes: NoteList,
) -> tuple[str, str]:
    """Return the song's reference key and where it came from (spec 4.5, decision D20)."""
    written_key = header.key if header is not None else None
    if numbers:
        if written_key is not None:
            notes.left_out(
                f"Key: {written_key} on a numbers chart is one Sunday's key; it was not used"
            )
        if options.numbers_key is None:
            notes.guessed("reference key C: no plain keyed chart was given (decision D20)")
            return "C", "C, no keyed chart given"
        written, origin = options.numbers_key, "the keyed chart given"
    elif written_key is not None:
        written, origin = written_key, "the Key: line"
        if name is not None and name.keys and not same_key(name.keys[0], written_key):
            notes.guessed(f"the Key: line says {written_key} and the file name {name.keys[0]}")
    elif name is not None and name.keys:
        written, origin = name.keys[0], "the file name"
        if name.capo is not None:
            notes.guessed(f"the key {written} is a guess: the file name gives a capo")
    else:
        raise SongImportError("no key: the chart has no Key: line and its file name gives none")
    try:
        key, changed = source_key(written)
    except ChordError as error:
        raise SongImportError(f"the key {written!r} from {origin}: {error}") from error
    if changed:
        notes.changed(f"reference key {key}, from {written}")
        return key, f"{key}, from {written} in {origin}"
    return key, f"{key}, from {origin}"


_CREDIT_START = re.compile(
    r"\s*(?:(?:words\s+and\s+music|words|music|written)\s+by\b|(?:text|tune)\s*:)",
    re.IGNORECASE,
)
"""How a line starts that names its authors, as in a hymnal's credit line."""


@dataclass
class _Credits:
    """What the credits at the end of a chart hold."""

    ccli: str | None = None
    copyright: str | None = None
    composer: str | None = None


def _authors_above(
    lines: Sequence[SourceLine], roles: Sequence[Role], start: int, stop: int
) -> SourceLine | None:
    """Return the one line of words standing alone between a blank line and the CCLI at ``stop``.

    It is a one-line block: the blank line above it, the CCLI line straight under it, no chords.
    A line that follows a section label, blank lines between allowed, is that section's lyric,
    unless it starts like a credit (:data:`_CREDIT_START`): then the last section has no words.
    """
    above = stop - 1
    if above - 1 < start or roles[above] is not Role.LYRIC or roles[above - 1] is not Role.BLANK:
        return None
    before = above - 1
    while before >= start and roles[before] is Role.BLANK:
        before -= 1
    if (
        before >= start
        and roles[before] is Role.LABEL
        and not _CREDIT_START.match(lines[above].text)
    ):
        return None
    return lines[above] if credits_authors(lines[above].text) is not None else None


def _note_second(parts: CcliLine, credits: _Credits, number: int, notes: NoteList) -> None:
    """Note a later credits line that holds a song number, copyright or authors not kept.

    A line that repeats what is kept, or holds a part where none is kept yet, prints nothing.
    """
    differ = [
        name
        for name, kept, found in (
            ("song number", credits.ccli, parts.ccli),
            ("copyright", credits.copyright, parts.copyright),
            ("authors", credits.composer, parts.composer),
        )
        if kept is not None and found is not None and found != kept
    ]
    if differ:
        notes.left_out(f"line {number}: a second {' and '.join(differ)} was not kept")


def _ccli(
    lines: Sequence[SourceLine],
    roles: Sequence[Role],
    *,
    start: int,
    kind: SourceKind,
    authors_read: bool,
    options: ImportOptions,
    notes: NoteList,
) -> tuple[_Credits, int]:
    """Read the credits; return them and the index where the body stops.

    The body stops at the first CCLI line with no chord line or label after it, and the credits
    run from there to the end: the first song number and copyright are kept, and when no authors
    were read (``authors_read``) the one line that could be the authors is, or none when two
    could. In a text file, a one-line block of words just above the CCLI line is the authors
    first, and is no verse. With no such CCLI line (it stands in the header) the last one is read
    alone and the body runs to the end of the file.
    """
    found = [index for index, role in enumerate(roles) if role is Role.CCLI]
    if not found:
        notes.left_out("CCLI line not read: the file has none")
        return _Credits(), len(lines)
    closing = [
        index
        for index in found
        if all(role not in (Role.CHORDS, Role.LABEL) for role in roles[index + 1 :])
    ]
    first = closing[0] if closing else found[-1]
    for earlier in (index for index in found if index < first):
        notes.left_out(f"line {lines[earlier].number}: an earlier CCLI line was not kept")
    end = len(lines) if closing else first + 1
    credits = _Credits()
    others: list[SourceLine] = []
    for line, role in zip(lines[first:end], roles[first:end], strict=True):
        if role is Role.BLANK:
            continue
        if role is not Role.CCLI:
            others.append(line)
            continue
        parts = read_ccli_line(line.text)
        if parts is None:
            notes.left_out(f"line {line.number}: CCLI line not read")
            continue
        _note_second(parts, credits, line.number, notes)
        credits.ccli = credits.ccli or parts.ccli
        credits.copyright = credits.copyright or parts.copyright
        credits.composer = credits.composer or parts.composer
        if parts.license is not None and options.ccli_license not in (None, parts.license):
            notes.left_out("the CCLI line names a different license number; it was not kept")
    stop = first if closing else len(lines)
    above = (
        _authors_above(lines, roles, start, first)
        if closing
        and kind is SourceKind.TEXT_CHART
        and not authors_read
        and credits.composer is None
        else None
    )
    if above is not None:
        credits.composer = above.text.strip()
        notes.guessed(
            f"line {above.number}: read as the authors line; the line was taken out of the words"
        )
        stop = first - 1
    usable = [line for line in others if credits_authors(line.text) is not None]
    take = usable[0] if len(usable) == 1 and not authors_read and credits.composer is None else None
    if take is not None:
        credits.composer = credits_authors(take.text)
        notes.guessed(f"line {take.number}: read as the authors line")
    for line in others:
        if line is not take:
            notes.left_out(f"line {line.number}: a line after the CCLI line that was not placed")
    return credits, stop


def _label_parts(line: SourceLine, *, house: bool) -> tuple[str, str]:
    """Split a label line into its label text and its cue.

    On a house chart the cue starts at the first italic character, except that a ``*`` straight
    after the label word belongs to the label even when set in italic. Otherwise the cue starts at
    the first run of two or more spaces.
    """
    text = line.text
    italic = [i for i, style in enumerate(line.styles) if style.italic and house]
    cut = italic[0] if italic else len(text)
    if italic and text[cut] == "*" and cut > 0 and not text[cut - 1].isspace():
        cut += 1
    written, cue = split_cue(text[:cut])
    if italic:
        cue = f"{cue} {text[cut:].strip()}".strip()
    return written, cue


class _Body:
    """Reads the body of a chart, line by line, into sections and song-level lines."""

    def __init__(
        self,
        spelling: Spelling,
        notes: NoteList,
        *,
        house: bool,
        name_keys: tuple[str, ...] = (),
        block_lines: Sequence[int] = (),
    ) -> None:
        """Start with no sections.

        ``name_keys`` holds the keys of the file name, none for a capo name (its second key is
        the capo's shape).
        """
        self.spelling = spelling
        self.key = spelling.key
        self.name_keys = name_keys
        self.notes = notes
        self.house = house
        self.items: list[_Section | Line] = []
        self.current: _Section | None = None
        self.pending_key: str | None = None
        self.key_changed = False
        self.cue_seen = False
        self.old_key_section: _Section | None = None
        self.old_key_noted = False
        self.floating: Line | None = None
        self.numbers_noted = False
        self.block_lines = tuple(block_lines)
        self.blocks_opened = 0

    def where(self, line: SourceLine) -> str:
        """Return a note's place: the open section's house label, if any, and the file line."""
        return place_of(self.current.label if self.current is not None else None, line.number)

    def distance_key(self, half_steps: int) -> tuple[str, str | None]:
        """Return the key a distance cue moves to, from the key in force (spec section 2).

        The second result is what the cue and the file name disagree on, when the file name's
        key was taken over the cue's (``the cue gives D and the file name Eb``); the caller
        notes it, once it knows whether the key is a change at all.
        """
        base = self.pending_key or self.key
        moved = key_moved(base, half_steps)
        if self.key_changed or self.spelling.numbers or len(self.name_keys) < 2:
            return moved, None
        named, _ = source_key(self.name_keys[1])
        if not same_key(named, moved):
            return named, f"the cue gives {moved} and the file name {named}"
        return named, None

    def take_key_change(self, text: str, line: SourceLine, *, inside: bool = False) -> str:
        """Act on a key-change cue in ``text``; return the text with an applied cue taken out.

        ``inside`` says the text is a note inside the open section, whose chords after it are
        still read in the old key.
        """
        cue = find_key_cue(text)
        if cue is None:
            return text
        self.cue_seen = True
        if cue.key is not None and self.spelling.numbers:
            self.notes.left_out(
                f"line {line.number}: the key change on a numbers chart is not carried into "
                "the source"
            )
            return text
        if cue.key is None and cue.half_steps is None:
            self.notes.left_out(
                f"line {line.number}: a key change that names no key or distance was not "
                "applied; add {key: ...} before the section that changes"
            )
            return text
        minor = False
        disagreement: str | None = None
        if cue.key is not None:
            try:
                written = cue.key.replace(chr(0x266D), "b").replace(chr(0x266F), "#")
                key, minor = major_key(written)
            except ChordError as error:
                raise SongImportError(f"line {line.number}: {error}") from error
        else:
            assert cue.half_steps is not None  # a cue with no key and no distance returned above
            key, disagreement = self.distance_key(cue.half_steps)
        if same_key(key, self.pending_key or self.key):
            if disagreement is None:
                self.notes.left_out(
                    f"line {line.number}: a key change to {key}, the key already in force, "
                    "was not applied"
                )
            else:
                self.notes.left_out(
                    f"line {line.number}: {disagreement}, the key already in force; "
                    "no key change was applied"
                )
            return text
        if disagreement is not None:
            self.notes.guessed(f"line {line.number}: {disagreement}; the file name's key was used")
        if cue.key is not None and minor:
            self.notes.changed(f"line {line.number}: key change to {key}, from {cue.key}")
        self.pending_key = key
        self.key_changed = True
        if inside and self.current is not None:
            self.old_key_section, self.old_key_noted = self.current, False
        before, after = text[: cue.start].strip(" ;,"), text[cue.end :].strip(" ;,")
        if before.endswith("(") and after.startswith(")"):
            before, after = before[:-1].rstrip(" ;,"), after[1:].lstrip(" ;,")
        return f"{before} {after}".strip()

    def start_section(self, label: str, kind: SectionKind) -> _Section:
        """Open a section, in the pending key when a cue named one, and read on in that key."""
        key = self.pending_key
        if key is not None:
            self.key = key
            if self.spelling.numbers:
                self.spelling = replace(self.spelling, key=key)
        self.pending_key = None
        self.current = _Section(label, kind, key)
        self.items.append(self.current)
        return self.current

    def label(self, line: SourceLine) -> None:
        """Start a section at a label line, with its cue as the section's first comment."""
        written, cue = _label_parts(line, house=self.house)
        if has_brackets(written) or has_brackets(cue):
            note_parenthesized(self.notes, f"line {line.number}")
            written, cue = parenthesized(written), parenthesized(cue)
        label = read_label(written)
        cue = self.take_key_change(cue, line)
        opened = self.start_section(label.text, label.kind)
        if label.changed and label.known:
            what = (
                f"label written as {label.text}"
                if is_house_label(label.text)
                else "label respelled"
            )
            self.notes.changed(f"line {line.number}: {what}")
        if not label.known:
            self.notes.guessed(f"the label on line {line.number} is unknown; kept as written")
        if cue:
            opened.lines.append(Line(kind=LineKind.COMMENT, text=cue))

    def note(self, line: SourceLine) -> None:
        """Keep a note line as a comment, after acting on any key change in it."""
        self.floating = None
        text = self.take_key_change(
            note_text(line, self.spelling, self.notes, self.where(line)), line, inside=True
        )
        if has_brackets(line.text):
            note_parenthesized(self.notes, self.where(line))
            text = text.replace("{", "(").replace("}", ")")
        if text:
            comment = Line(kind=LineKind.COMMENT, text=text)
            self.append(comment)
            if self.current is None:
                self.floating = comment

    def start_verse(self, number: int, line: SourceLine, *, note_above: bool) -> None:
        """Open ``Verse <number>`` at a numbered verse line; the note above it goes in first.

        The note above is kept only when it stands outside any section. The file is told once
        that numbers were left out of the words.
        """
        if (
            self.current is not None
            and self.current.label == f"Verse {number}"
            and all(item.kind is LineKind.COMMENT for item in self.current.lines)
        ):
            self.note_numbers(line)
            return
        moved = None
        if note_above and self.current is None and self.items and self.items[-1] is self.floating:
            moved = self.items.pop()
        opened = self.start_section(f"Verse {number}", SectionKind.VERSE)
        if isinstance(moved, Line):
            opened.lines.append(moved)
        self.note_numbers(line)

    def note_numbers(self, line: SourceLine) -> None:
        """Note, once, that the numbers of numbered lines were left out of the words."""
        if not self.numbers_noted:
            self.numbers_noted = True
            self.notes.changed(
                f"line {line.number}: a numbered line starts its verse; "
                "the numbers were left out of the words"
            )

    def open_for_words(self, line: SourceLine) -> None:
        """Open a section named ``Verse`` for words that come before any label, and note it."""
        if self.current is None:
            if not self.block_lines:
                self.notes.guessed(f"line {line.number}: words outside any section put in a Verse")
                self.start_section("Verse", SectionKind.VERSE)
                return
            self.blocks_opened += 1
            if self.blocks_opened == 1:
                self.notes.guessed(
                    f"{line_numbers(self.block_lines)}: words with no label were named "
                    f"Verse 1 to Verse {len(self.block_lines)} in file order; this is a guess"
                )
            self.start_section(f"Verse {self.blocks_opened}", SectionKind.VERSE)

    def looks_like_chords(self, line: SourceLine) -> None:
        """Note a line of words on a chart read by content that is half or more chord items."""
        words = line.text.split()
        if self.house or len(words) < 2 or read_header_line(line.text) is not None:
            return
        if not any(is_chord(word) for word in words):
            return
        if 2 * sum(is_chord_line_word(word) for word in words) >= len(words):
            self.notes.guessed(f"line {line.number}: {_LOOKS_LIKE_CHORDS}")

    def append(self, item: Line) -> None:
        """Add a line to the open section, or to the song when no section is open."""
        if self.current is not None:
            self.current.lines.append(item)
        else:
            self.items.append(item)

    def chords(self, line: SourceLine, below: SourceLine | None) -> None:
        """Read a chord line, with the lyric line ``below`` it when there is one."""
        if self.current is not None and self.current.kind is SectionKind.READING:
            raise SongImportError(f"line {line.number}: a Reading section carries no chords")
        if below is None:
            read = chord_only_line(line, self.spelling, self.notes, self.where(line))
            self.append(read)
            self.note_old_key(line)
            self.check_annotations(read, line)
            return
        self.open_for_words(below)
        self.looks_like_chords(below)
        self.note_old_key(line)
        read = pair_line(line, below, self.spelling, self.notes, self.where(below))
        self.append(read)
        self.check_annotations(read, below)

    def lyric(self, line: SourceLine) -> None:
        """Read a lyric line that has no chord line above it."""
        self.open_for_words(line)
        self.looks_like_chords(line)
        read = pair_line(None, line, self.spelling, self.notes, self.where(line))
        self.append(read)
        self.check_annotations(read, line)

    def note_old_key(self, line: SourceLine) -> None:
        """Note, once, that chords after a cue in their own section are read in the old key."""
        if (
            self.current is not None
            and self.old_key_section is self.current
            and not self.old_key_noted
        ):
            self.notes.guessed(
                f"line {line.number}: chords after a key change in the same section were "
                "read in the old key"
            )
            self.old_key_noted = True

    def check_annotations(self, read: Line, line: SourceLine) -> None:
        """Note a key-change cue inside a line of words or chords; it stays an annotation."""
        words = [mark.text for mark in read.chords if mark.annotation]
        words += [token for token in read.tokens if token.startswith("*")]
        if any(find_key_cue(word) is not None for word in words):
            self.cue_seen = True
            self.notes.left_out(
                f"{self.where(line)}: a key change inside a line of words or chords is not a "
                "place a key can change; it stays an annotation; to write it, end the section "
                "there, add {key: ...}, and give the rest the same label"
            )

    def body(self) -> tuple[Section | Line, ...]:
        """Return the sections and song-level lines read so far."""
        if self.pending_key is not None:
            self.notes.left_out(f"a key change to {self.pending_key} with no section after it")
        return tuple(
            Section(item.kind, item.label, tuple(item.lines), item.key)
            if isinstance(item, _Section)
            else item
            for item in self.items
        )


def _starts_verse(
    lines: Sequence[SourceLine], roles: Sequence[Role], index: int, *, house: bool
) -> tuple[int, int] | None:
    """Return the number and cut of the line at ``index`` when it starts a numbered verse.

    It does when it is a numbered verse line directly under a chord line, a blank line or a note
    that is not itself numbered (under a line of words it is words). A chord line over it is
    handled by the caller, which looks ahead.
    """
    found = verse_number(lines[index])
    if found is None or index == 0:
        return found
    above = roles[index - 1]
    if above in (Role.BLANK, Role.CHORDS):
        return found
    if above is Role.LABEL:
        written, _ = _label_parts(lines[index - 1], house=house)
        return found if read_label(written).text == f"Verse {found[0]}" else None
    if above is Role.NOTE and verse_number(lines[index - 1]) is None:
        return found
    return None


def _unlabeled_blocks(
    lines: Sequence[SourceLine], roles: Sequence[Role], *, house: bool
) -> tuple[int, ...]:
    """Return the line number each block of words starts at, when the chart has no label.

    A chart has none when no line is a label and none is a numbered line that starts a verse;
    the blocks are then named by their order. A chart with fewer than two blocks gives ``()``.
    """
    starts: list[int] = []
    open_block = False
    for index, (line, role) in enumerate(zip(lines, roles, strict=True)):
        below = index + 1 < len(lines)
        if role is Role.LABEL or _starts_verse(lines, roles, index, house=house) is not None:
            return ()
        if role is Role.BLANK:
            open_block = False
        elif role is Role.CHORDS and below and verse_number(lines[index + 1]) is not None:
            return ()
        elif role is Role.CHORDS and below and roles[index + 1] is Role.LYRIC:
            if not open_block:
                starts.append(lines[index + 1].number)
            open_block = True
        elif role is Role.LYRIC:
            if not open_block:
                starts.append(line.number)
            open_block = True
    return tuple(starts) if len(starts) >= 2 else ()


def read_chart(
    lines: Sequence[SourceLine],
    *,
    house: bool,
    kind: SourceKind,
    file_name: str,
    options: ImportOptions,
) -> Imported:
    """Read a chart's lines into a song source.

    ``house`` reads lines by their formatting (a house chart), otherwise by content.
    ``file_name`` gives the key when the chart has no ``Key:`` line.

    Raises:
        SongImportError: the chart cannot be read; the message names the line.

    """
    notes = NoteList()
    roles = [classify(line, house=house) for line in lines]
    header, start = _read_header(lines, roles, house=house, kind=kind, options=options, notes=notes)
    credits, stop = _ccli(
        lines,
        roles,
        start=start,
        kind=kind,
        authors_read=header.composer is not None,
        options=options,
        notes=notes,
    )
    body_lines, body_roles = lines[start:stop], roles[start:stop]
    numbers = _spelling_kind(body_lines, body_roles)
    name = read_chart_name(file_name)
    key, origin = _reference_key(
        numbers=numbers, header=header.line, name=name, options=options, notes=notes
    )
    reader = _Body(
        Spelling(numbers=numbers, key=key),
        notes,
        house=house,
        name_keys=name.keys if name is not None and name.capo is None else (),
        block_lines=_unlabeled_blocks(body_lines, body_roles, house=house),
    )
    index = 0
    while index < len(body_lines):
        line, role = body_lines[index], body_roles[index]
        below = body_lines[index + 1] if index + 1 < len(body_lines) else None
        below_role = body_roles[index + 1] if below is not None else None
        verse = verse_number(below) if role is Role.CHORDS and below is not None else None
        starts = _starts_verse(body_lines, body_roles, index, house=house)
        if verse is not None and below is not None:
            reader.start_verse(verse[0], below, note_above=False)
            reader.chords(line, without_start(below, verse[1]))
            index += 1
        elif starts is not None:
            above = body_roles[index - 1] if index else None
            reader.start_verse(starts[0], line, note_above=above is Role.NOTE)
            reader.lyric(without_start(line, starts[1]))
        elif role is Role.BLANK:
            reader.current = None
        elif role is Role.LABEL:
            reader.label(line)
        elif role is Role.NOTE:
            reader.note(line)
        elif role is Role.CHORDS:
            paired = below_role is Role.LYRIC
            reader.chords(line, below if paired else None)
            index += 1 if paired else 0
        elif role is Role.LYRIC:
            reader.lyric(line)
        index += 1
    two_keys = name is not None and name.capo is None and len(name.keys) > 1
    if two_keys and not reader.cue_seen and not numbers:
        notes.left_out("the file name gives two keys but no key change cue was found")
    song = Song(
        title=header.title,
        composer=header.composer or credits.composer,
        copyright=credits.copyright,
        ccli=credits.ccli,
        key=key,
        tempo=header.line.tempo if header.line is not None else None,
        roadmap=header.line.roadmap if header.line is not None else None,
        body=reader.body(),
    )
    song = withhold_license(parenthesize_header(song, notes), options, notes)
    return Imported(
        song=checked_song(song),
        kind=kind,
        numbers=numbers,
        key_origin=origin,
        notes=notes.all(),
    )

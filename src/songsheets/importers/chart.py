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
from dataclasses import dataclass, field

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.chords import ChordError, parse_numbers
from songsheets.importers.ccli import CcliLine, read_ccli_line
from songsheets.importers.classify import Role, classify
from songsheets.importers.header import HeaderLine, read_header_line
from songsheets.importers.labels import (
    is_house_label,
    looks_like_label,
    read_label,
    split_cue,
)
from songsheets.importers.lines import SourceLine
from songsheets.importers.marks import Spelling, chord_only_line, chord_tokens, note_text, pair_line
from songsheets.importers.names import ChartName, major_key, read_chart_name, same_key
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

# A sharp or flat major key the house list spells another way (``G#`` is ``Ab``); read as that
# key, and noted as changed like a minor key's relative major.
_RESPELLED = {"G#": "Ab", "D#": "Eb", "A#": "Bb", "Cb": "B", "E#": "F", "B#": "C", "Fb": "E"}
_MODULATE = re.compile(
    r"[;,]?\s*modulate\s+to\s+(?P<key>(?-i:[A-G][#b\u266d\u266f]?m?))(?![\w#\u266d\u266f])\s*[;,]?",
    re.IGNORECASE,
)
_BY = re.compile(r"\s+by\s+")


@dataclass
class _Section:
    """A section being read."""

    label: str
    kind: SectionKind
    key: str | None
    lines: list[Line] = field(default_factory=list)


def _header_end(lines: Sequence[SourceLine], roles: Sequence[Role], start: int) -> int:
    """Return the index of the first line after the header that starts at ``start``."""
    end = start
    while end < len(lines):
        role = roles[end]
        if role in (Role.BLANK, Role.CHORDS, Role.CCLI):
            return end
        if role is Role.LABEL and read_label(split_cue(lines[end].text)[0]).known:
            return end
        end += 1
    return end


@dataclass
class _Header:
    """What the header of a chart holds."""

    title: str | None = None
    composer: str | None = None
    line: HeaderLine | None = None


def _read_header(
    lines: Sequence[SourceLine], roles: Sequence[Role], *, house: bool, notes: NoteList
) -> tuple[_Header, int]:
    """Read the header; return it and the index of the first body line."""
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
    header.title = lines[first].text.strip()
    if not house:
        parts = _BY.split(header.title, maxsplit=1)
        if len(parts) == 2:
            header.title, header.composer = parts[0].strip(), parts[1].strip()
            notes.guessed(f"line {lines[first].number}: the title line was split at 'by'")
    end = _header_end(lines, roles, first + 1)
    for line in lines[first + 1 : end]:
        found = read_header_line(line.text)
        style = line.first_style()
        if found is not None and header.line is None:
            header.line = found
            for part in found.unread:
                notes.left_out(f"line {line.number}: the {part} in the road map line was not read")
        elif (
            header.composer is None
            and header.line is None
            and style is not None
            and (style.italic or not house)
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
        key, minor = major_key(written)
    except ChordError as error:
        if written not in _RESPELLED:
            raise SongImportError(f"the key {written!r} from {origin}: {error}") from error
        key, minor = _RESPELLED[written], True
    if minor:
        notes.changed(f"reference key {key}, from {written}")
        return key, f"{key}, from {written} in {origin}"
    return key, f"{key}, from {origin}"


def _ccli(
    lines: Sequence[SourceLine], roles: Sequence[Role], options: ImportOptions, notes: NoteList
) -> tuple[CcliLine | None, int]:
    """Read the last CCLI line; return its parts and the index where the body stops."""
    found = [index for index, role in enumerate(roles) if role is Role.CCLI]
    if not found:
        notes.left_out("CCLI line not read: the file has none")
        return None, len(lines)
    index = found[-1]
    for earlier in found[:-1]:
        notes.left_out(f"line {lines[earlier].number}: an earlier CCLI line was not kept")
    for line, role in zip(lines[index + 1 :], roles[index + 1 :], strict=True):
        if role is not Role.BLANK:
            notes.left_out(f"line {line.number}: a line after the CCLI line that was not placed")
    parts = read_ccli_line(lines[index].text)
    if parts is None:
        notes.left_out(f"line {lines[index].number}: CCLI line not read")
    elif parts.license is not None and options.ccli_license not in (None, parts.license):
        notes.left_out("the CCLI line names a different license number; it was not kept")
    return parts, index


class _Body:
    """Reads the body of a chart, line by line, into sections and song-level lines."""

    def __init__(self, spelling: Spelling, notes: NoteList, *, house: bool) -> None:
        """Start with no sections."""
        self.spelling = spelling
        self.notes = notes
        self.house = house
        self.items: list[_Section | Line] = []
        self.current: _Section | None = None
        self.pending_key: str | None = None
        self.key_changed = False

    def where(self, line: SourceLine) -> str:
        """Return a note's place: the open section's house label, if any, and the file line."""
        return place_of(self.current.label if self.current is not None else None, line.number)

    def take_key_change(self, text: str, line: SourceLine) -> str:
        """Act on a ``modulate to`` cue in ``text``; return the text with it taken out."""
        match = _MODULATE.search(text)
        if match is None:
            return text
        if self.spelling.numbers:
            self.notes.left_out(
                f"line {line.number}: the key change on a numbers chart is not carried into "
                "the source"
            )
            return text
        try:
            written = match["key"].replace(chr(0x266D), "b").replace(chr(0x266F), "#")
            key, minor = major_key(written)
        except ChordError as error:
            raise SongImportError(f"line {line.number}: {error}") from error
        if minor:
            self.notes.changed(f"line {line.number}: key change to {key}, from {match['key']}")
        self.pending_key = key
        self.key_changed = True
        return (text[: match.start()] + " " + text[match.end() :]).strip(" ;,")

    def label(self, line: SourceLine) -> None:
        """Start a section at a label line, with its cue as the section's first comment."""
        text = line.text
        italic = [i for i, style in enumerate(line.styles) if style.italic and self.house]
        bold_part = text[: italic[0]] if italic else text
        written, cue = split_cue(bold_part)
        if italic:
            cue = f"{cue} {text[italic[0] :].strip()}".strip()
        if has_brackets(written) or has_brackets(cue):
            note_parenthesized(self.notes, f"line {line.number}")
            written, cue = parenthesized(written), parenthesized(cue)
        label = read_label(written)
        cue = self.take_key_change(cue, line)
        self.current = _Section(label.text, label.kind, self.pending_key)
        self.pending_key = None
        self.items.append(self.current)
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
            self.current.lines.append(Line(kind=LineKind.COMMENT, text=cue))

    def note(self, line: SourceLine) -> None:
        """Keep a note line as a comment, after acting on any key change in it."""
        text = self.take_key_change(note_text(line, self.spelling), line)
        if has_brackets(line.text):
            note_parenthesized(self.notes, self.where(line))
            text = text.replace("{", "(").replace("}", ")")
        if text:
            self.append(Line(kind=LineKind.COMMENT, text=text))

    def open_for_words(self, line: SourceLine) -> None:
        """Open a section named ``Verse`` for words that come before any label, and note it."""
        if self.current is None:
            self.notes.guessed(f"line {line.number}: words outside any section put in a Verse")
            self.current = _Section("Verse", SectionKind.VERSE, self.pending_key)
            self.pending_key = None
            self.items.append(self.current)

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
            self.append(chord_only_line(line, self.spelling, self.notes, self.where(line)))
            return
        self.open_for_words(below)
        self.append(pair_line(line, below, self.spelling, self.notes, self.where(below)))

    def lyric(self, line: SourceLine) -> None:
        """Read a lyric line that has no chord line above it."""
        self.open_for_words(line)
        self.append(pair_line(None, line, self.spelling, self.notes, self.where(line)))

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
    header, start = _read_header(lines, roles, house=house, notes=notes)
    ccli, stop = _ccli(lines, roles, options, notes)
    body_lines, body_roles = lines[start:stop], roles[start:stop]
    numbers = _spelling_kind(body_lines, body_roles)
    name = read_chart_name(file_name)
    key, origin = _reference_key(
        numbers=numbers, header=header.line, name=name, options=options, notes=notes
    )
    reader = _Body(Spelling(numbers=numbers, key=key), notes, house=house)
    index = 0
    while index < len(body_lines):
        line, role = body_lines[index], body_roles[index]
        below = body_lines[index + 1] if index + 1 < len(body_lines) else None
        below_role = body_roles[index + 1] if below is not None else None
        if role is Role.BLANK:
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
    if two_keys and not reader.key_changed and not numbers:
        notes.left_out("the file name gives two keys but no 'modulate to' cue was found")
    composer = header.composer
    if composer is None and ccli is not None:
        composer = ccli.composer
    song = Song(
        title=header.title,
        composer=composer,
        copyright=ccli.copyright if ccli is not None else None,
        ccli=ccli.ccli if ccli is not None else None,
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

"""Read a lyrics sheet into a words-only song source (spec sections 4.1, 4.3 and 12.3).

A lyrics sheet has a title, authors, blocks of words separated by blank lines, and the CCLI
line. A bold block is the chorus. A congregation sheet with no bold block gets no chorus and a note
(``NO_CHORUS_NOTE``). A slide sheet (rules document 3.1) also has repeat markers,
``(Chorus)``, ``(Chorus x2)`` or ``(x2)``, which become the road map; a congregation sheet
(3.2) has none, so it gets no road map. On a slide sheet, plain blocks in a row are one verse
until a chorus, a repeat marker or a blank-slide note ends it; on a congregation sheet each
plain block is a verse of its own. Verses are numbered in order. The sheet does not say which
blocks are one section, so this is noted as a guess.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.importers.ccli import read_ccli_line
from songsheets.importers.classify import Role, classify
from songsheets.importers.labels import is_house_label, read_label
from songsheets.importers.lines import SourceLine
from songsheets.importers.lyric import clean_lyric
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
    withhold_license,
)
from songsheets.profile import ROADMAP_TOKENS

_PARENTHESES = re.compile(r"\((?P<inner>[^()]*)\)")
_REPEAT = re.compile(r"(?P<label>.*?)\s*(?:x\s*(?P<after>\d+)|(?P<before>\d+)\s*x)?", re.IGNORECASE)
_LONGEST_SLIDE = 6
_TOKEN_OF = {label: token for token, label in ROADMAP_TOKENS.items()}
NO_CHORUS_NOTE = (
    "no chorus found: a congregation sheet made since 2026-12-10 does not bold its chorus; "
    "label the chorus in the song source by hand"
)
"""Said when a congregation sheet has no bold block, so no block could be read as a chorus."""


@dataclass
class _Block:
    """Words between two blank lines, and the repeat markers under them."""

    number: int
    lines: list[SourceLine] = field(default_factory=list)
    markers: list[tuple[str, int, int]] = field(default_factory=list)
    """Each marker as (label, times, line number); the label is empty for a bare count."""
    ends_verse: bool = False
    """A blank-slide note (or another note line) follows: the verse it is part of ends."""

    @property
    def bold(self) -> bool:
        """Whether every line of words is bold: a chorus."""
        styles = [line.first_style() for line in self.lines]
        return bool(styles) and all(style is not None and style.bold for style in styles)


def _token(label: str) -> str | None:
    """Return the road map token of a section label, or None when it has none."""
    found = read_label(label)
    word = found.text.rstrip("*0123456789 ")
    if word == "Refrain":
        word = "Chorus"
    initial = _TOKEN_OF.get(word)
    if initial is None:
        return None
    number = found.text[len(word) :].strip(" *")
    return initial + number if number.isdigit() else initial


def _read_marker(text: str) -> tuple[str, int] | None:
    """Return (label, times) when ``text`` is a repeat marker, or ``None`` when it is words.

    A line wholly in parentheses is a marker only when its label resolves to a road map token
    (``Chorus``, ``Verse 1``) or it is just a count (``x2``, ``2x``); anything else is a lyric
    line, such as an echo.
    """
    found = _PARENTHESES.fullmatch(text)
    if found is None:
        return None
    parts = _REPEAT.fullmatch(found["inner"].strip())
    if parts is None:
        return None
    label = parts["label"].strip()
    times = parts["after"] or parts["before"]
    if (label and _token(label) is None) or (not label and times is None):
        return None
    return label, int(times or 1)


def _could_be_marker(text: str) -> bool:
    """Return whether a wholly parenthesized line holds a house label word (``Repeat Chorus``)."""
    found = _PARENTHESES.fullmatch(text.strip())
    if found is None:
        return False
    return any(is_house_label(word.strip(".,;:!?")) for word in found["inner"].split())


def _letters_of(text: str) -> str:
    """Return the letters and digits of ``text`` in lower case: what makes two lines the same."""
    return "".join(char for char in text.casefold() if char.isalnum())


def _repeated(token: str, times: int) -> list[str]:
    """Return road map tokens for a section sung ``times`` times: ``CC``, or ``V1``, ``V1``."""
    return [token * times] if token.isalpha() else [token] * times


def _blocks(lines: Sequence[SourceLine], notes: NoteList) -> list[_Block]:
    """Group the body's lines into blocks; markers go with the block above them."""
    blocks: list[_Block] = []
    current: _Block | None = None
    for line in lines:
        text = line.text.strip()
        style = line.first_style()
        if style is None:
            current = None
            continue
        marker = _read_marker(text)
        if marker is not None:
            label, times = marker
            if current is None and not label and blocks and blocks[-1].lines:
                current = blocks[-1]
            elif current is None:
                current = _Block(line.number)
                blocks.append(current)
            current.markers.append((label, times, line.number))
            continue
        if style.italic or text.startswith("["):
            notes.left_out(f"line {line.number}: a note on the lyrics sheet was not kept")
            if blocks:
                blocks[-1].ends_verse = True
            current = None
            continue
        if current is None or current.markers:
            current = _Block(line.number)
            blocks.append(current)
        current.lines.append(line)
    return blocks


_AS_CONGREGATION = (
    "read as a congregation lyrics sheet, as its name says; its blocks and repeat markers "
    "look like a slide sheet"
)
_AS_SLIDE = (
    "read as a slide lyrics sheet, as its name says; it has no repeat markers and a block "
    "longer than a slide"
)


def _kind(blocks: Sequence[_Block], options: ImportOptions, notes: NoteList) -> bool:
    """Return whether the sheet is read as a slide sheet: the kind given, else a guess.

    The guess: repeat markers, or no block longer than a slide, mean a slide sheet. With a
    kind given, the note that explains the guess is left out, and one note says when the
    kind given is not what the guess would have been.
    """
    marked = any(block.markers for block in blocks)
    short = all(len(block.lines) <= _LONGEST_SLIDE for block in blocks)
    guess = marked or short
    if options.sheet_kind is None:
        if short and not marked:
            notes.guessed("read as a slide lyrics sheet: no repeat markers and no long blocks")
        return guess
    slide = options.sheet_kind is SourceKind.SLIDE_SHEET
    if slide != guess:
        notes.guessed(_AS_SLIDE if slide else _AS_CONGREGATION)
    return slide


def read_lyrics_sheet(lines: Sequence[SourceLine], options: ImportOptions) -> Imported:
    """Read a lyrics sheet's lines into a words-only song source (no ``{key}``).

    Raises:
        SongImportError: the sheet holds no words.

    """
    notes = NoteList()
    roles = [classify(line, house=True) for line in lines]
    shown = [index for index, role in enumerate(roles) if role is not Role.BLANK]
    if not shown:
        raise SongImportError("the file holds no text")
    title = lines[shown[0]].text.strip()
    start = shown[0] + 1
    composer = None
    second = lines[shown[1]] if len(shown) > 1 else None
    second_style = second.first_style() if second is not None else None
    if second is not None and second_style is not None and second_style.italic:
        composer = second.text.strip()
        start = shown[1] + 1
    ccli_at = [index for index, role in enumerate(roles) if role is Role.CCLI]
    stop = ccli_at[-1] if ccli_at else len(lines)
    ccli = read_ccli_line(lines[stop].text) if ccli_at else None
    if not ccli_at:
        notes.left_out("CCLI line not read: the file has none")
    elif ccli is None:
        notes.left_out(f"line {lines[stop].number}: CCLI line not read")
    elif ccli.license is not None and options.ccli_license not in (None, ccli.license):
        notes.left_out("the CCLI line names a different license number; it was not kept")
    blocks = _blocks(lines[start:stop], notes)
    slide = _kind(blocks, options, notes)
    sections, roadmap = _sections(blocks, notes, join=slide)
    if not sections:
        raise SongImportError("the lyrics sheet holds no words")
    if any(section.kind is SectionKind.VERSE for section in sections):
        if slide:
            notes.guessed(
                "plain slides in a row were joined into one verse, up to each chorus, "
                "repeat marker or blank slide; check where the verses divide"
            )
        else:
            notes.guessed("each plain block became a verse of its own, numbered in order")
    song = Song(
        title=title,
        composer=composer,
        copyright=ccli.copyright if ccli is not None else None,
        ccli=ccli.ccli if ccli is not None else None,
        roadmap="-".join(roadmap) if slide and roadmap else None,
        body=tuple(sections),
    )
    if not slide:
        notes.left_out("no road map: a congregation sheet does not show repeats")
    kind = SourceKind.SLIDE_SHEET if slide else SourceKind.CONGREGATION_SHEET
    if not slide and not any(block.bold for block in blocks):
        notes.guessed(NO_CHORUS_NOTE)
    song = withhold_license(parenthesize_header(song, notes), options, notes)
    return Imported(song=checked_song(song), kind=kind, notes=notes.all())


def _slide_sizes(count: int) -> list[int]:
    """Return how a slide sheet cuts ``count`` lines: fours, one or two left over join the last.

    The ``compose`` plan's ``split_blocks`` rule (rules 3.1), restated here because
    ``importers`` may not import ``compose``.
    """
    sizes = [min(4, count - start) for start in range(0, count, 4)]
    if len(sizes) > 1 and sizes[-1] <= 2:
        sizes[-2:] = [sizes[-2] + sizes[-1]]
    return sizes


def _close_verse(
    sections: list[Section], open_verse: int | None, slides: list[int], notes: NoteList
) -> None:
    """Note a joined verse whose slide breaks the four-line rule would not rebuild."""
    if open_verse is None:
        return
    built = _slide_sizes(sum(slides))
    if slides != built:
        given = ", ".join(str(size) for size in slides)
        cut = ", ".join(str(size) for size in built)
        notes.left_out(
            f"{sections[open_verse].label}: its slide breaks ({given} lines) are not kept; a "
            f"slide sheet built from the source cuts it {cut}"
        )


def _sections(
    blocks: list[_Block], notes: NoteList, *, join: bool
) -> tuple[list[Section], list[str]]:
    """Return the sections the blocks of words make, and the road map they and the markers give.

    With ``join`` (a slide sheet), plain blocks in a row are one verse until a bold block, a
    repeat marker or a note ends it; without it, each plain block is a verse of its own.
    """
    sections: list[Section] = []
    roadmap: list[str] = []
    choruses: dict[str, str] = {}
    verses = 0
    open_verse: int | None = None
    slides: list[int] = []
    for block in blocks:
        token = ""
        if block.lines:
            lyric_lines: list[Line] = []
            for line in block.lines:
                if has_brackets(line.text):
                    note_parenthesized(notes, f"line {line.number}")
                if _could_be_marker(line.text):
                    notes.guessed(
                        f"line {line.number}: a line in parentheses was kept as words; it may "
                        "have been meant as a repeat marker"
                    )
                clean = clean_lyric(parenthesized(line.text))
                if clean.joined:
                    notes.changed(f"line {line.number}: joined {clean.joined} word(s)")
                lyric_lines.append(Line(kind=LineKind.LYRIC, lyric=clean.text))
            words = "\n".join(_letters_of(line.lyric) for line in lyric_lines)
            long_block = join and len(block.lines) > _LONGEST_SLIDE
            if block.bold:
                _close_verse(sections, open_verse, slides, notes)
                open_verse = None
                if words in choruses:
                    token = choruses[words]
                else:
                    count = len(choruses) + 1
                    label = "Chorus" if count == 1 else f"Chorus {count}"
                    token = "C" if count == 1 else f"C{count}"
                    choruses[words] = token
                    if count > 1:
                        notes.guessed(
                            f"line {block.number}: a bold block with other words read as {label}"
                        )
                    sections.append(Section(SectionKind.CHORUS, label, tuple(lyric_lines)))
                roadmap.append(token)
            elif open_verse is not None and not long_block:
                verse = sections[open_verse]
                sections[open_verse] = replace(verse, lines=verse.lines + tuple(lyric_lines))
                slides.append(len(lyric_lines))
                token = f"V{verses}"
            else:
                if long_block:
                    _close_verse(sections, open_verse, slides, notes)
                    open_verse = None
                    notes.guessed(
                        f"line {block.number}: a block longer than a slide was kept as a verse "
                        "of its own"
                    )
                verses += 1
                token = f"V{verses}"
                sections.append(Section(SectionKind.VERSE, f"Verse {verses}", tuple(lyric_lines)))
                roadmap.append(token)
                if join and not long_block:
                    open_verse = len(sections) - 1
                    slides = [len(lyric_lines)]
        if block.markers or block.ends_verse:
            _close_verse(sections, open_verse, slides, notes)
            open_verse = None
        for label, times, number in block.markers:
            marked = _token(label) if label else token
            if not marked:
                notes.left_out(f"line {number}: a repeat marker that was not read")
                continue
            if label and marked not in {f"V{n}" for n in range(1, verses + 1)} | set(
                choruses.values()
            ):
                notes.guessed(
                    f"line {number}: a repeat marker names a section the sheet does not have"
                )
            if label:
                roadmap.extend(_repeated(marked, times))
                token = marked
            else:
                roadmap[-1:] = _repeated(marked, times)
    _close_verse(sections, open_verse, slides, notes)
    return sections, roadmap

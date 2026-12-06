"""Read and write ChordPro song sources (design section 4.1).

A song source is a standard ChordPro file with a few house conventions: chords sit in square
brackets inside the words, an annotation is a bracket that starts with a star, and the sections
are ``start_of_verse`` / ``start_of_chorus`` / ``start_of_bridge`` blocks. Chord names stay plain
strings here; this module imports nothing else from the package.

``write`` then ``read`` gives the same ``Song`` back for a consistent song (``write`` raises
``ChordProError`` for one that ``read`` would change or refuse), and ``read`` then ``write`` gives
the same text back for any text that ``write`` produced. A file a person has edited by hand is
written back in the house form: see ``write``.
"""

import enum
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal


class ChordProError(ValueError):
    """A ChordPro text that cannot be read, or a song that cannot be written."""


class LineKind(enum.Enum):
    """What a ``Line`` holds."""

    LYRIC = "lyric"
    CHORDS_ONLY = "chords_only"
    COMMENT = "comment"
    DIRECTIVE = "directive"


class SectionKind(enum.Enum):
    """The kind of a section, which decides how a build prints it."""

    VERSE = "verse"
    CHORUS = "chorus"
    BRIDGE = "bridge"
    READING = "reading"


@dataclass(frozen=True)
class ChordMark:
    """A chord or annotation placed over a lyric.

    ``index`` is the character position in the lyric (with the marks removed) that the mark sits
    over. ``text`` is the chord name, or for an annotation the words without the leading star
    (``[*cresc.]`` is ``ChordMark(index, "cresc.", annotation=True)``).
    """

    index: int
    text: str
    annotation: bool = False


@dataclass(frozen=True)
class Line:
    """One line of a section or of the song body.

    A ``LYRIC`` line uses ``lyric`` and ``chords``. A lead-in chord (``[A7/C#] Lorem ipsum``: a
    chord at the very start followed by a space) is kept in ``lead_in`` and is not in ``chords``;
    ``lyric`` then holds only the words, and every index in ``chords`` counts from the first word.
    A ``CHORDS_ONLY`` line uses ``tokens``: chord names, annotations as ``"*words"``, and ``"|"``
    for a bar line, in the order written. A ``COMMENT`` line uses ``text`` (raw, including any
    bracketed chords) and ``style`` (``comment_italic`` or ``comment``). A ``DIRECTIVE`` line is a
    directive this module does not know, found inside a section: ``text`` holds it exactly as
    written, such as ``{new_page}``.
    """

    kind: LineKind
    lyric: str = ""
    chords: tuple[ChordMark, ...] = ()
    lead_in: ChordMark | None = None
    tokens: tuple[str, ...] = ()
    text: str = ""
    style: Literal["comment", "comment_italic"] = "comment_italic"


@dataclass(frozen=True)
class Section:
    """A verse, chorus, bridge or reading.

    ``key`` is the key named by a ``{key}`` directive written just before this section, other
    than the song's first ``{key}``. Sections after it are in that key until the next change.
    """

    kind: SectionKind
    label: str
    lines: tuple[Line, ...]
    key: str | None = None


@dataclass(frozen=True)
class Extra:
    """A directive this module does not know, kept as written.

    ``position`` is the number of body items before it: it is written just before
    ``body[position]``, or after the last item when it equals ``len(body)``.
    """

    text: str
    position: int


@dataclass(frozen=True)
class Song:
    """A song source: metadata, the body in file order, and the unknown directives."""

    title: str | None = None
    composer: str | None = None
    copyright: str | None = None
    ccli: str | None = None
    key: str | None = None
    tempo: str | None = None
    time: str | None = None
    roadmap: str | None = None
    arrangement: str | None = None
    body: tuple[Section | Line, ...] = ()
    extras: tuple[Extra, ...] = ()


_DIRECTIVE = re.compile(r"\{\s*([A-Za-z_][A-Za-z_0-9]*)\s*:?\s*(.*?)\s*\}", re.DOTALL)
_ALIASES = {
    "t": "title",
    "c": "comment",
    "ci": "comment_italic",
    "soc": "start_of_chorus",
    "eoc": "end_of_chorus",
    "sov": "start_of_verse",
    "eov": "end_of_verse",
    "sob": "start_of_bridge",
    "eob": "end_of_bridge",
}
_FIELDS = {
    "title": "title",
    "composer": "composer",
    "copyright": "copyright",
    "ccli": "ccli",
    "tempo": "tempo",
    "time": "time",
    "x_roadmap": "roadmap",
    "x_arrangement": "arrangement",
}


def _match_directive(number: int, stripped: str) -> re.Match[str]:
    """Match one ``{...}`` line, or raise an error naming the line."""
    match = _DIRECTIVE.fullmatch(stripped)
    if match is not None and not re.search(r"\}\s*\{", match.group(2)):
        return match
    if match is None and "}" not in stripped:
        raise ChordProError(f"line {number}: directive has no closing brace")
    raise ChordProError(f"line {number}: text after the closing brace")


_TOKEN = re.compile(r"\[[^\]]*\]|\|")


def _split_marks(number: int, raw: str) -> tuple[str, tuple[ChordMark, ...]]:
    """Split a line into its words and the chords and annotations placed over them."""
    lyric: list[str] = []
    marks: list[ChordMark] = []
    position = 0
    while position < len(raw):
        if raw[position] != "[":
            lyric.append(raw[position])
            position += 1
            continue
        end = raw.find("]", position + 1)
        if end == -1:
            raise ChordProError(f"line {number}: '[' has no closing ']'")
        inner = raw[position + 1 : end]
        if not inner or "[" in inner:
            raise ChordProError(f"line {number}: empty or nested brackets")
        if inner.startswith("*"):
            marks.append(ChordMark(len(lyric), inner[1:], annotation=True))
        else:
            marks.append(ChordMark(len(lyric), inner))
        position = end + 1
    return "".join(lyric), tuple(marks)


def _content_line(number: int, raw: str, *, reading: bool) -> Line:
    """Turn one line of words and chords into a ``Line``.

    A line of only chords, annotations and bars is a chord-only line. A chord at the very start
    followed by a space and words is a lead-in chord. A chord in a ``Reading`` section is an error.
    """
    lyric, marks = _split_marks(number, raw)
    if reading and any(not mark.annotation for mark in marks):
        raise ChordProError(f"line {number}: a Reading section carries no chords")
    if lyric.strip(" |") == "" and (marks or "|" in lyric):
        tokens = tuple(
            "|" if found.group(0) == "|" else found.group(0)[1:-1] for found in _TOKEN.finditer(raw)
        )
        return Line(kind=LineKind.CHORDS_ONLY, tokens=tokens)
    lead_in = None
    first = marks[0] if marks else None
    if (
        first is not None
        and not first.annotation
        and first.index == 0
        and lyric.startswith(" ")
        and all(mark.index >= 1 for mark in marks[1:])
    ):
        lead_in = first
        lyric = lyric[1:]
        marks = tuple(ChordMark(mark.index - 1, mark.text, mark.annotation) for mark in marks[1:])
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=marks, lead_in=lead_in)


_DIRECTIVE_WORDS = ("verse", "chorus", "bridge")
_DEFAULT_LABELS = {"verse": "Verse", "chorus": "Chorus", "bridge": "Bridge"}
_FIRST_WORD = re.compile(r"[A-Za-z]+")
_LABEL = re.compile(r'label\s*=\s*(?:"([^"]*)"|(\S.*))')


def _label_of(value: str) -> str:
    """Return the label in a section directive, whether written plainly or as ``label="..."``."""
    match = _LABEL.fullmatch(value)
    if match is None:
        return value
    return match.group(1) if match.group(1) is not None else match.group(2)


def _kind_of(word: str, label: str) -> SectionKind:
    """Return the section kind for a directive word and label.

    A verse whose label starts with the word ``Reading`` is a reading, and one whose label starts
    with ``Refrain`` is a chorus, ignoring case, digits, a trailing ``*`` and anything in
    parentheses (``Reading 2``, ``Refrain (Lorem 2)``). ``write`` calls this too, so the two agree.
    """
    found = _FIRST_WORD.match(label.strip())
    first = found.group(0).casefold() if found else ""
    if word == "verse" and first == "reading":
        return SectionKind.READING
    if word == "verse" and first == "refrain":
        return SectionKind.CHORUS
    return SectionKind(word)


@dataclass
class _Open:
    """A section whose closing directive has not been read yet."""

    word: str
    kind: SectionKind
    label: str
    key: str | None
    start: int
    lines: list[Line]


class _Parser:
    """Reads one ChordPro text line by line and builds the ``Song``."""

    def __init__(self) -> None:
        """Start with an empty song."""
        self.fields: dict[str, str] = {}
        self.body: list[Section | Line] = []
        self.extras: list[Extra] = []
        self.open: _Open | None = None
        self.pending_key: tuple[str, int] | None = None

    def feed(self, number: int, raw: str) -> None:
        """Read line ``number`` (counted from 1)."""
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            return
        if stripped.startswith("{"):
            self._directive(number, stripped)
        else:
            reading = self.open is not None and self.open.kind is SectionKind.READING
            self._add_line(_content_line(number, raw.rstrip(), reading=reading))

    def finish(self) -> Song:
        """Return the finished song, or raise if a section or a key change is left open."""
        if self.open is not None:
            raise ChordProError(
                f"line {self.open.start}: {{start_of_{self.open.word}}} is never closed"
            )
        if self.pending_key is not None:
            key, number = self.pending_key
            raise ChordProError(f"line {number}: {{key: {key}}} is not followed by a section")
        fields: dict[str, Any] = self.fields  # the keys are Song field names, each value a str
        return Song(**fields, body=tuple(self.body), extras=tuple(self.extras))

    def _add_line(self, line: Line) -> None:
        """Put a line in the open section, or in the body when none is open."""
        if self.open is not None:
            self.open.lines.append(line)
        else:
            self.body.append(line)

    def _directive(self, number: int, stripped: str) -> None:
        """Read one ``{...}`` line."""
        match = _match_directive(number, stripped)
        name = match.group(1).lower()
        name = _ALIASES.get(name, name)
        value = match.group(2)
        word = name.removeprefix("start_of_").removeprefix("end_of_")
        if name.startswith("start_of_") and word in _DIRECTIVE_WORDS:
            self._start(number, word, value)
        elif name.startswith("end_of_") and word in _DIRECTIVE_WORDS:
            self._end(number, word)
        elif name in ("comment", "comment_italic"):
            line = Line(
                kind=LineKind.COMMENT,
                text=value,
                style="comment" if name == "comment" else "comment_italic",
            )
            self._add_line(line)
        elif name == "key":
            self._key(number, value)
        else:
            self._metadata(number, name, value, stripped)

    def _start(self, number: int, word: str, value: str) -> None:
        """Open a section."""
        if self.open is not None:
            raise ChordProError(
                f"line {number}: {{start_of_{self.open.word}}} on line {self.open.start} "
                "is not closed"
            )
        label = _label_of(value) or _DEFAULT_LABELS[word]
        key = self.pending_key[0] if self.pending_key is not None else None
        self.pending_key = None
        self.open = _Open(word, _kind_of(word, label), label, key, number, [])

    def _end(self, number: int, word: str) -> None:
        """Close the open section."""
        if self.open is None:
            raise ChordProError(f"line {number}: {{end_of_{word}}} has no matching start")
        if self.open.word != word:
            raise ChordProError(
                f"line {number}: {{end_of_{word}}} does not close "
                f"{{start_of_{self.open.word}}} from line {self.open.start}"
            )
        section = Section(
            kind=self.open.kind,
            label=self.open.label,
            lines=tuple(self.open.lines),
            key=self.open.key,
        )
        self.body.append(section)
        self.open = None

    def _key(self, number: int, value: str) -> None:
        """Read a ``{key}``: the first is the song's key, later ones belong to a section."""
        if self.open is not None:
            raise ChordProError(f"line {number}: {{key}} is not allowed inside a section")
        if "key" not in self.fields:
            self.fields["key"] = value
        elif self.pending_key is not None:
            raise ChordProError(f"line {number}: another {{key}} before the same section")
        else:
            self.pending_key = (value, number)

    def _metadata(self, number: int, name: str, value: str, stripped: str) -> None:
        """Read a metadata directive, or keep an unknown one as an ``Extra`` or a line."""
        field = _FIELDS.get(name)
        if name == "meta":
            parts = value.split(None, 1)
            if parts and parts[0].lower() == "ccli":
                if len(parts) < 2:
                    raise ChordProError(f"line {number}: {{meta: ccli}} has no number")
                field, value = "ccli", parts[1]
        if field is None and self.open is not None:
            self.open.lines.append(Line(kind=LineKind.DIRECTIVE, text=stripped))
        elif self.open is not None:
            raise ChordProError(f"line {number}: {{{name}}} is not allowed inside a section")
        elif field is None:
            self.extras.append(Extra(text=stripped, position=len(self.body)))
        elif field in self.fields:
            raise ChordProError(f"line {number}: {{{name}}} appears twice")
        else:
            self.fields[field] = value


def read(text: str) -> Song:
    """Read ChordPro text into a ``Song``.

    A leading byte order mark and Windows line endings are tolerated. Raises ``ChordProError``,
    naming the line, for text that is not a song source.
    """
    parser = _Parser()
    lines = text.removeprefix(chr(0xFEFF)).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, raw in enumerate(lines, start=1):
        parser.feed(number, raw)
    return parser.finish()


_WRITE_WORDS = {
    SectionKind.VERSE: "verse",
    SectionKind.CHORUS: "chorus",
    SectionKind.BRIDGE: "bridge",
    SectionKind.READING: "verse",
}
_BARE_LABELS = {SectionKind.CHORUS: "Chorus", SectionKind.BRIDGE: "Bridge"}


def _directive_text(name: str, value: str) -> str:
    """Return ``{name: value}``, or ``{name}`` when the value is empty."""
    return f"{{{name}}}" if value == "" else f"{{{name}: {value}}}"


def _one_line(what: str, value: str) -> None:
    """Raise ``ChordProError`` when ``value`` holds a line break, which would split it in two."""
    if "\r" in value or "\n" in value:
        raise ChordProError(f"{what} {value!r} holds a line break")


def _mark_text(mark: ChordMark) -> str:
    """Return a chord or annotation as written in brackets."""
    return f"[*{mark.text}]" if mark.annotation else f"[{mark.text}]"


def _lyric_text(line: Line) -> str:
    """Return a lyric line as written: the lead-in chord, then the words with chords inside.

    Raises ``ChordProError`` for a line that ``read`` would read back differently.
    """
    if line.lyric.strip(" |") == "":
        raise ChordProError("a lyric line has no words")
    if any(char in line.lyric for char in "[\r\n"):
        raise ChordProError(f"the lyric {line.lyric!r} holds a bracket or a line break")
    chord_at_start = any(mark.index == 0 and not mark.annotation for mark in line.chords)
    if line.lead_in is None and line.lyric.startswith(" ") and chord_at_start:
        raise ChordProError(f"the lyric {line.lyric!r} starts with a space under a chord")
    parts = [f"{_mark_text(line.lead_in)} "] if line.lead_in is not None else []
    position = 0
    for mark in sorted(line.chords, key=lambda found: found.index):
        if not 0 <= mark.index <= len(line.lyric):
            raise ChordProError(f"chord {mark.text!r} is outside the lyric {line.lyric!r}")
        parts.append(line.lyric[position : mark.index])
        parts.append(_mark_text(mark))
        position = mark.index
    parts.append(line.lyric[position:])
    text = "".join(parts)
    if text != text.rstrip():
        raise ChordProError(f"the lyric {line.lyric!r} ends in a space")
    if text.lstrip().startswith(("{", "#")):
        raise ChordProError(f"the lyric {line.lyric!r} would be read as a directive or a comment")
    return text


def _line_text(line: Line) -> str:
    """Return one line as written."""
    if line.kind is LineKind.DIRECTIVE:
        _one_line("the directive", line.text)
        return line.text
    if line.kind is LineKind.COMMENT:
        _one_line("the comment", line.text)
        return _directive_text(line.style, line.text)
    if line.kind is LineKind.CHORDS_ONLY:
        for token in line.tokens:
            _one_line("the chord-only token", token)
        return " ".join("|" if token == "|" else f"[{token}]" for token in line.tokens)
    return _lyric_text(line)


def _check_section(section: Section) -> None:
    """Raise ``ChordProError`` unless ``read`` would give this section back unchanged."""
    label = section.label
    if not label or label != label.strip() or any(char in label for char in "{}\r\n"):
        raise ChordProError(f"section label {label!r} must be plain text on one line")
    if _kind_of(_WRITE_WORDS[section.kind], label) is not section.kind:
        raise ChordProError(f"section label {label!r} would be read as another kind of section")
    if section.kind is not SectionKind.READING:
        return
    for line in section.lines:
        chord_only = line.kind is LineKind.CHORDS_ONLY and any(
            token != "|" and not token.startswith("*") for token in line.tokens
        )
        if chord_only or line.lead_in is not None or any(not m.annotation for m in line.chords):
            raise ChordProError(f"a Reading section carries no chords ({label!r})")


def _section_lines(song: Song, section: Section) -> list[str]:
    """Return the lines of one section: its key change, start, lines and end."""
    _check_section(section)
    lines: list[str] = []
    if section.key is not None:
        if song.key is None:
            raise ChordProError("a section key needs the song's own key")
        _one_line("the section key", section.key)
        lines.append(_directive_text("key", section.key))
    word = _WRITE_WORDS[section.kind]
    label = "" if _BARE_LABELS.get(section.kind) == section.label else section.label
    lines.append(_directive_text(f"start_of_{word}", label))
    lines.extend(_line_text(line) for line in section.lines)
    lines.append(_directive_text(f"end_of_{word}", ""))
    return lines


def write(song: Song) -> str:
    """Write a ``Song`` as ChordPro text, always in the long directive forms.

    The header comes first in a fixed order, then the body in order with one blank line before
    each item. The text uses LF line endings, so the file writer must open the file in text mode
    with the newline argument set to LF. Raises ``ChordProError`` for a song that ``read`` would
    refuse or change: a line break in a header value, a section key, an unknown directive, a
    comment or a chord-only token; a section key with no song key; a negative ``Extra`` position;
    a section label that is not plain text or would be read as another kind of section; a chord in
    a ``READING`` section; and a lyric line that is empty, holds a bracket, starts with ``{`` or
    ``#``, ends in a space, or starts with a space under a chord.

    ``write`` is for songs the toolkit builds. Given a song read from a file a person has edited,
    it writes the house form: ``#`` lines and blank lines inside a section are lost, the header is
    put in its fixed order, the short directive names, ``label="..."`` and chord-line spacing are
    rewritten to the long forms, and an unknown directive moves to its place in the body.
    """
    pairs = (
        ("title", song.title),
        ("composer", song.composer),
        ("copyright", song.copyright),
        ("meta", None if song.ccli is None else f"ccli {song.ccli}".rstrip()),
        ("key", song.key),
        ("tempo", song.tempo),
        ("time", song.time),
        ("x_roadmap", song.roadmap),
        ("x_arrangement", song.arrangement),
    )
    for name, value in pairs:
        if value is not None:
            _one_line(f"the {name} value", value)
    out = [_directive_text(name, value) for name, value in pairs if value is not None]
    extras: dict[int, list[str]] = {}
    for extra in song.extras:
        if extra.position < 0:
            raise ChordProError(f"the directive {extra.text!r} has a negative position")
        _one_line("the directive", extra.text)
        extras.setdefault(min(extra.position, len(song.body)), []).append(extra.text)
    out.extend(extras.get(0, []))
    for index in range(len(song.body) + 1):
        if index > 0:
            for text in extras.get(index, []):
                out.extend(["", text] if out else [text])
        if index < len(song.body):
            item = song.body[index]
            block = _section_lines(song, item) if isinstance(item, Section) else [_line_text(item)]
            out.extend(["", *block] if out else block)
    return "\n".join(out) + "\n" if out else ""


def read_file(path: Path) -> Song:
    """Read a ChordPro file: UTF-8, with or without a byte order mark, any line endings.

    Raises ``ChordProError`` for text that is not UTF-8 or not a song source. A file that cannot
    be opened or read raises the ``OSError`` from the file system unchanged.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ChordProError(f"{path.name}: not UTF-8 text") from error
    return read(text)

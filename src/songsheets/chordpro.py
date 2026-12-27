"""Read and write ChordPro song sources (design section 4.1).

A song source is a standard ChordPro file with a few house conventions: chords sit in square
brackets inside the words, an annotation is a bracket that starts with a star, and the sections
are ``start_of_verse`` / ``start_of_chorus`` / ``start_of_bridge`` blocks. Chord names stay plain
strings here; this module imports nothing else from the package.

``write`` then ``read`` gives the same ``Song`` back for a consistent song (``write`` raises
``ChordProError`` for one that ``read`` would change or refuse; the few cases it leaves to the
caller are listed in its docstring), and ``read`` then ``write`` gives the same text back for any
text that ``write`` produced. A file a person has edited by hand is written back in the house
form: see ``write``.
"""

import dataclasses
import enum
import re
from collections.abc import Mapping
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
    mode: str | None = None
    key: str | None = None
    tempo: str | None = None
    time: str | None = None
    roadmap: str | None = None
    arrangement: str | None = None
    body: tuple[Section | Line, ...] = ()
    extras: tuple[Extra, ...] = ()

    @property
    def is_minor(self) -> bool:
        """Whether ``{meta: mode minor}`` marks the song minor (service spec section 2)."""
        return self.mode is not None and self.mode.lower() == "minor"


_DIRECTIVE_HEAD = re.compile(r"\{\s*([A-Za-z_][A-Za-z_0-9]*)(?:\s*:\s*|\s+|(?=\}))")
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
    "mode": "mode",
    "tempo": "tempo",
    "time": "time",
    "x_roadmap": "roadmap",
    "x_arrangement": "arrangement",
}
_MODES = ("minor", "major")
"""The values ``{meta: mode ...}`` takes, in any case."""


def _closing_brace(stripped: str, start: int) -> int:
    """Return the position of the brace that closes a directive, or -1 when there is none.

    A ``}`` inside ``[...]`` belongs to the value (``{comment: [*} last time]}``). When a ``[`` is
    never closed, the first ``}`` closes the directive.
    """
    in_bracket = False
    for position in range(start, len(stripped)):
        char = stripped[position]
        if char == "[":
            in_bracket = True
        elif char == "]":
            in_bracket = False
        elif char == "}" and not in_bracket:
            return position
    return stripped.find("}", start)


def _match_directive(number: int, stripped: str) -> tuple[str, str]:
    """Read one ``{name: value}`` line as (name, value), or raise an error naming the line."""
    head = _DIRECTIVE_HEAD.match(stripped)
    if head is None:
        if "}" not in stripped:
            raise ChordProError(f"line {number}: directive has no closing brace")
        raise ChordProError(f"line {number}: directive name must be followed by ':' or a space")
    close = _closing_brace(stripped, head.end())
    if close == -1:
        raise ChordProError(f"line {number}: directive has no closing brace")
    if stripped[close + 1 :] != "":
        raise ChordProError(f"line {number}: text after the closing brace")
    return head.group(1), stripped[head.end() : close].strip()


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
    followed by a space and words is a lead-in chord; other marks may follow it, but none may share
    its position (``[C][D] Lorem`` is an error, because no ``Line`` could hold it and ``write``
    would refuse it). A chord in a ``Reading`` section is an error.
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
    elif lyric.startswith(" ") and any(mark.index == 0 and not mark.annotation for mark in marks):
        raise ChordProError(
            f"line {number}: a chord at the start of the line followed by a space must be the "
            "only mark before the words (a lead-in chord)"
        )
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=marks, lead_in=lead_in)


_DIRECTIVE_WORDS = ("verse", "chorus", "bridge")
_DEFAULT_LABELS = {"verse": "Verse", "chorus": "Chorus", "bridge": "Bridge"}
_FIRST_WORD = re.compile(r"[A-Za-z]+")


def default_label(kind: SectionKind) -> str | None:
    """Return the label a bare ``{start_of_<kind>}`` gets, or None for a kind with none.

    A reading always has a written label.
    """
    return _DEFAULT_LABELS.get(kind.value)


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
        self.field_lines: dict[str, int] = {}
        self.extra_lines: list[int] = []
        self.first_body: int | None = None
        self.current = 0

    def feed(self, number: int, raw: str) -> None:
        """Read line ``number`` (counted from 1)."""
        self.current = number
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
        if self.first_body is None:
            self.first_body = self.current
        if self.open is not None:
            self.open.lines.append(line)
        else:
            self.body.append(line)

    def _directive(self, number: int, stripped: str) -> None:
        """Read one ``{...}`` line."""
        name, value = _match_directive(number, stripped)
        name = name.lower()
        name = _ALIASES.get(name, name)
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
        if self.first_body is None:
            self.first_body = number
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
            self.field_lines["key"] = number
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
            elif parts and parts[0].lower().rstrip(":") == "mode":
                field, value = "mode", parts[1].strip() if len(parts) > 1 else ""
        if field == "mode" and value.lower() not in _MODES:
            raise ChordProError(
                f"line {number}: {{meta: mode}} takes minor or major, not {value!r}"
            )
        shown = f"meta: {field}" if name == "meta" and field is not None else name
        if field is None and self.open is not None:
            self.open.lines.append(Line(kind=LineKind.DIRECTIVE, text=stripped))
        elif self.open is not None:
            raise ChordProError(f"line {number}: {{{shown}}} is not allowed inside a section")
        elif field is None:
            self.extras.append(Extra(text=stripped, position=len(self.body)))
            self.extra_lines.append(number)
        elif field in self.fields:
            raise ChordProError(f"line {number}: {{{shown}}} appears twice")
        else:
            self.fields[field] = value
            self.field_lines[field] = number


_BOM = chr(0xFEFF)


def _parse(text: str) -> _Parser:
    """Feed every line of ``text`` to a new parser and return it, finished reading.

    Lines are split on CRLF, CR and LF only, and a byte order mark at the start of a line is
    dropped, as ``read`` describes.
    """
    parser = _Parser()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, raw in enumerate(lines, start=1):
        parser.feed(number, raw.lstrip(_BOM))
    return parser


def read(text: str) -> Song:
    """Read ChordPro text into a ``Song``.

    Windows line endings are tolerated, and so are byte order marks (U+FEFF) at the start of any
    line, which are dropped (an editor that saves twice, or two files pasted together, leave
    them). Raises ``ChordProError``, naming the line, for text that is not a song source.
    """
    return _parse(text).finish()


def header_lines(text: str) -> dict[str, int]:
    """Return the line number, counted from 1, of each header field ``read`` takes from ``text``.

    The keys are ``Song`` field names (``title``, ``ccli``, ``key``...). The line is the one
    ``read`` sets the field from: for ``key``, the song's own first ``{key}``. A ``#`` line is
    never a field's line.

    Raises:
        ChordProError: The text is not a song source (``read``'s own message).

    """
    parser = _parse(text)
    parser.finish()  # called for its checks only: it raises when the text is not a song source
    return dict(parser.field_lines)


HEADER_FIELDS = ("composer", "copyright", "ccli")
"""The header fields :func:`set_header` sets, in house header order."""

_HOUSE_ORDER = (
    "title",
    "composer",
    "copyright",
    "ccli",
    "mode",
    "key",
    "tempo",
    "time",
    "roadmap",
    "arrangement",
)
"""``Song`` header fields in the order ``write`` puts their lines."""

_LINE_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class HeaderEdit:
    """What :func:`set_header` did: the new text and the fields it changed, added or left out.

    Each tuple holds field names in house header order. ``missing`` is the fields asked for that
    the text does not hold and that were not added (``add_missing`` false).
    """

    text: str
    changed: tuple[str, ...]
    added: tuple[str, ...]
    missing: tuple[str, ...]


def _split_lines(text: str) -> list[list[str]]:
    """Split ``text`` into ``[content, ending]`` pairs on CRLF, CR and LF only.

    Joining every content and ending gives ``text`` back. The last pair's ending is empty.
    """
    pairs: list[list[str]] = []
    start = 0
    for found in _LINE_BREAK.finditer(text):
        pairs.append([text[start : found.start()], found.group(0)])
        start = found.end()
    pairs.append([text[start:], ""])
    return pairs


def _header_directive(field: str, value: str) -> str:
    """Return a header field's long-form directive: ``{meta: ccli N}`` or ``{name: value}``."""
    if field == "ccli":
        return _directive_text("meta", f"ccli {value}")
    return _directive_text(field, value)


def _replace_directive(content: str, directive: str) -> str:
    """Return a line's content with its directive replaced, keeping what is before and after.

    The directive starts at the line's first ``{``; it ends where ``read`` ends it, before
    trailing white space.
    """
    start = content.index("{")
    rest = content[start:]
    old = rest.rstrip()
    return content[:start] + directive + rest[len(old) :]


def _put_line(pairs: list[list[str]], index: int, directive: str) -> str:
    """Return the text of ``pairs`` with a ``directive`` line inserted as line ``index + 1``.

    The new line takes the file's first line ending, or LF. When it goes first, byte order marks
    at the start of the file stay its first characters. ``pairs`` is changed.
    """
    ending = next((pair[1] for pair in pairs if pair[1]), "\n")
    new = [directive, ending]
    if index > 0:
        if pairs[index - 1][1] == "":
            pairs[index - 1][1] = ending
    else:
        first = pairs[0][0]
        marks = len(first) - len(first.lstrip(_BOM))
        pairs[0][0] = first[marks:]
        new[0] = _BOM * marks + new[0]
    pairs.insert(index, new)
    return "".join(content + end for content, end in pairs)


def _insert_line(text: str, field: str, value: str) -> str:
    """Return ``text`` with ``field``'s header line added where spec rule 5 puts it.

    After the line of the nearest earlier field in house order; failing that, before the line
    of the nearest later one; failing that, first in the file. Byte order marks at the start of
    the file stay its first characters.
    """
    lines = header_lines(text)
    place = _HOUSE_ORDER.index(field)
    earlier = [name for name in _HOUSE_ORDER[:place] if name in lines]
    # gremlin: pardon[equivalent] later is read only if no earlier name is in lines; -1 is the same
    later = [name for name in _HOUSE_ORDER[place + 1 :] if name in lines]
    pairs = _split_lines(text)
    index = lines[earlier[-1]] if earlier else (lines[later[0]] - 1 if later else 0)
    return _put_line(pairs, index, _header_directive(field, value))


def set_header(text: str, changes: Mapping[str, str], *, add_missing: bool) -> HeaderEdit:
    """Set copyright details in a song source's text, changing nothing else.

    ``changes`` maps a field of ``HEADER_FIELDS`` to its new value, already checked by the
    caller (non-empty, :func:`check_value`). A field's line is the one :func:`header_lines`
    gives. It is rewritten in the long form (``{meta: ccli N}``, ``{copyright: ...}``,
    ``{composer: ...}``), keeping what comes before its ``{``, any spaces after its ``}`` and
    its line ending; a line whose value ``read`` gives is already the new one is left as
    written. A field with no line is added when ``add_missing`` is true (placed by
    ``_insert_line``, one field at a time in house order, taking the file's first line ending
    or LF) and listed as missing otherwise. Every other character of ``text`` is kept.

    Raises:
        ValueError: A field in ``changes`` is not one of ``HEADER_FIELDS``.
        ChordProError: ``text`` is not a song source (``read``'s message), or the new text
            would not read as the same song with only these fields changed.

    """
    unknown = sorted(set(changes) - set(HEADER_FIELDS))
    if unknown:
        raise ValueError(
            f"set_header sets only {', '.join(HEADER_FIELDS)}, not {', '.join(unknown)}"
        )
    before = read(text)
    lines = header_lines(text)
    pairs = _split_lines(text)
    changed: list[str] = []
    to_add: list[str] = []
    missing: list[str] = []
    for field in (name for name in _HOUSE_ORDER if name in changes):
        value = changes[field]
        if field in lines:
            if getattr(before, field) != value:
                pair = pairs[lines[field] - 1]
                pair[0] = _replace_directive(pair[0], _header_directive(field, value))
                changed.append(field)
        elif add_missing:
            to_add.append(field)
        else:
            missing.append(field)
    new_text = "".join(content + end for content, end in pairs)
    for field in to_add:
        new_text = _insert_line(new_text, field, changes[field])
    # The keys are ``Song`` field names, each value a str; ``Any`` keeps mypy from reading
    # them as one value type for every field of ``Song``.
    set_fields: dict[str, Any] = {field: changes[field] for field in (*changed, *to_add)}
    if read(new_text) != dataclasses.replace(before, **set_fields):
        raise ChordProError("the header edit would change more than the fields named")
    return HeaderEdit(
        text=new_text, changed=tuple(changed), added=tuple(to_add), missing=tuple(missing)
    )


_HYMNAL_LINE = re.compile(r"^\{\s*meta\s*:\s*hymnal(?:\s+([^}]*?))?\s*\}$", re.IGNORECASE)


def parse_hymnal_line(text: str) -> tuple[str, str] | None:
    """Return ``(code, number)`` of a ``{meta: hymnal CODE number}`` line, or None for any other.

    The directive name is found in any letter case and the line's surrounding spaces are
    ignored. This is the one reader of such lines: ``set_hymnal`` and
    ``songsheets.service.hymnal.song_number`` both use it. The number is returned as written:
    the caller checks that it is a whole number.

    Raises:
        ChordProError: The line is a hymnal line but not ``hymnal <code> <number>``.

    """
    match = _HYMNAL_LINE.match(text.strip())
    if match is None:
        return None
    parts = (match.group(1) or "").split()
    if len(parts) != 2:
        raise ChordProError(f"{text.strip()}: write it as {{meta: hymnal CODE number}}")
    return parts[0], parts[1]


def _hymnal_lines(text: str) -> list[tuple[int, str, str]]:
    """Return ``(line number, code, number)`` of each ``{meta: hymnal ...}`` line, in file order.

    These are the lines ``read`` keeps as unknown directives outside a section, in any letter
    case, as ``songsheets.service.hymnal.song_number`` finds them. A ``#`` line is not one.

    Raises:
        ChordProError: A hymnal line is not ``hymnal <code> <number>``.

    """
    parser = _parse(text)
    parser.finish()  # called for its checks only
    found: list[tuple[int, str, str]] = []
    # gremlin: pardon[equivalent] the parser appends to extras and extra_lines together
    for extra, number in zip(parser.extras, parser.extra_lines, strict=True):
        try:
            entry = parse_hymnal_line(extra.text)
        except ChordProError as error:
            raise ChordProError(f"line {number}: {error}") from error
        if entry is not None:
            found.append((number, *entry))
    return found


def _without_hymnal(song: Song, code: str) -> Song:
    """Return ``song`` without the extras that are hymnal lines of ``code``."""
    kept = []
    for extra in song.extras:
        match = _HYMNAL_LINE.match(extra.text.strip())
        first = ((match.group(1) or "").split() or [""])[0] if match else None
        if first is None or first.upper() != code.upper():
            kept.append(extra)
    return dataclasses.replace(song, extras=tuple(kept))


def set_hymnal(text: str, code: str, number: str, *, add_missing: bool) -> HeaderEdit:
    """Set a song's number in one hymnal, changing nothing else.

    ``code`` (letters and digits, already checked) and ``number`` (digits) are written as
    ``{meta: hymnal CODE number}``. The line of that code, in any letter case, is rewritten,
    keeping what comes before its ``{``, any spaces after its ``}`` and its line ending; one that
    already holds ``number`` is left as written. Other hymnals' lines are kept. With no line for
    the code, one is added when ``add_missing`` is true, after the last header or hymnal line
    that stands before the first section (taking the file's first line ending, or LF; first in
    the file when there is none) and reported as missing otherwise. The field is named
    ``hymnal`` in the result.

    Raises:
        ChordProError: ``text`` is not a song source, a hymnal line is not ``hymnal <code>
            <number>``, two lines are for ``code``, the number on the line for ``code`` is not a
            whole number, or the new text would not read as the same song with only that line
            changed.

    """
    before = read(text)
    lines = _hymnal_lines(text)
    own = [(line, old) for line, name, old in lines if name.upper() == code.upper()]
    if len(own) > 1:
        raise ChordProError(f"a second {{meta: hymnal ...}} line for {code.upper()}")
    directive = _directive_text("meta", f"hymnal {code} {number}")
    pairs = _split_lines(text)
    changed = added = False
    if own:
        line, old = own[0]
        if not (old.isascii() and old.isdigit()):
            raise ChordProError(f"{{meta: hymnal {code} {old}}}: the number must be a whole number")
        if old != number:
            pairs[line - 1][0] = _replace_directive(pairs[line - 1][0], directive)
            changed = True
        new_text = "".join(content + end for content, end in pairs)
    elif add_missing:
        end = _parse(text).first_body or len(pairs) + 1
        stands = [*header_lines(text).values(), *(line for line, _, _ in lines)]
        # gremlin: pardon[equivalent] no header or hymnal line is the first body line, so < is <=
        last = max((line for line in stands if line < end), default=0)
        new_text = _put_line(pairs, last, directive)
        added = True
    else:
        return HeaderEdit(text=text, changed=(), added=(), missing=("hymnal",))
    after = read(new_text)
    ours = [(c, n) for _, c, n in _hymnal_lines(new_text) if c.upper() == code.upper()]
    if _without_hymnal(after, code) != _without_hymnal(before, code) or [n for _, n in ours] != [
        number
    ]:
        raise ChordProError("the hymnal edit would change more than the hymnal line")
    return HeaderEdit(
        text=new_text,
        changed=("hymnal",) if changed else (),
        added=("hymnal",) if added else (),
        missing=(),
    )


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


def check_value(what: str, name: str, value: str) -> None:
    """Raise ``ChordProError`` unless ``{name: value}`` reads back as the same name and value.

    That rules out a line break, leading or trailing spaces (``read`` trims them) and a ``}``
    outside square brackets (it would close the directive early). ``sheets meta`` calls it on
    each value it is given; it accepts an empty value, so a caller that needs one checks that
    itself.
    """
    _one_line(what, value)
    try:
        found = _match_directive(1, _directive_text(name, value))
    except ChordProError:
        found = None
    if found != (name, value):
        raise ChordProError(
            f"{what} {value!r} would not read back unchanged: it has leading or trailing "
            "spaces, or a closing brace outside square brackets"
        )


def _is_known_directive(name: str, value: str) -> bool:
    """Return whether ``read`` gives a directive a meaning, so it is not an unknown one."""
    name = _ALIASES.get(name.lower(), name.lower())
    word = name.removeprefix("start_of_").removeprefix("end_of_")
    if name.startswith(("start_of_", "end_of_")) and word in _DIRECTIVE_WORDS:
        return True
    parts = value.split(None, 1)
    head = parts[0].lower() if parts else ""
    is_meta = name == "meta" and (head == "ccli" or head.rstrip(":") == "mode")
    return name in _FIELDS or name in ("comment", "comment_italic", "key") or is_meta


def _check_unknown_directive(what: str, text: str) -> None:
    """Raise ``ChordProError`` unless ``text`` reads back as an unknown directive, as written."""
    _one_line(what, text)
    try:
        name, value = _match_directive(1, text)
    except ChordProError as error:
        raise ChordProError(f"{what} {text!r} is not a readable directive") from error
    if text != text.strip() or _is_known_directive(name, value):
        raise ChordProError(f"{what} {text!r} would not read back as an unknown directive")


def _check_mark_text(what: str, text: str, *, annotation: bool) -> None:
    """Raise ``ChordProError`` unless a mark with this text reads back as the same mark."""
    if any(char in text for char in "[]\r\n"):
        raise ChordProError(f"{what} {text!r} holds a bracket or a line break")
    if not annotation and (text == "" or text.startswith("*")):
        raise ChordProError(f"{what} {text!r} would be read as an annotation or as no chord")


def _check_mark(mark: ChordMark, *, lead_in: bool = False) -> None:
    """Raise ``ChordProError`` unless ``read`` would give this mark back unchanged."""
    if lead_in and mark.annotation:
        raise ChordProError(f"the lead-in {mark.text!r} is an annotation, but a lead-in is a chord")
    _check_mark_text("the mark", mark.text, annotation=mark.annotation)


def _mark_text(mark: ChordMark) -> str:
    """Return a chord or annotation as written in brackets."""
    return f"[*{mark.text}]" if mark.annotation else f"[{mark.text}]"


def _lyric_text(line: Line) -> str:
    """Return a lyric line as written: the lead-in chord, then the words with chords inside.

    Raises ``ChordProError`` for a line that ``read`` would read back differently, such as marks
    out of index order, a mark whose text holds a bracket or is empty, or a chord whose text starts
    with a star.
    """
    if line.lyric.strip(" |") == "":
        raise ChordProError("a lyric line has no words")
    if any(char in line.lyric for char in "[\r\n"):
        raise ChordProError(f"the lyric {line.lyric!r} holds a bracket or a line break")
    chord_at_start = any(mark.index == 0 and not mark.annotation for mark in line.chords)
    if line.lead_in is None and line.lyric.startswith(" ") and chord_at_start:
        raise ChordProError(f"the lyric {line.lyric!r} starts with a space under a chord")
    if line.lead_in is not None:
        _check_mark(line.lead_in, lead_in=True)
        if line.lead_in.index != 0:
            raise ChordProError(f"the lead-in {line.lead_in.text!r} must have index 0")
    parts = [f"{_mark_text(line.lead_in)} "] if line.lead_in is not None else []
    position = 0
    for mark in line.chords:
        _check_mark(mark)
        if not 0 <= mark.index <= len(line.lyric):
            raise ChordProError(f"chord {mark.text!r} is outside the lyric {line.lyric!r}")
        if mark.index < position:
            raise ChordProError(f"chord {mark.text!r} is out of order in the lyric {line.lyric!r}")
        parts.append(line.lyric[position : mark.index])
        parts.append(_mark_text(mark))
        position = mark.index
    parts.append(line.lyric[position:])
    text = "".join(parts)
    if text != text.rstrip():
        raise ChordProError(f"the lyric {line.lyric!r} ends in a space")
    if text.lstrip().startswith(("{", "#")):
        raise ChordProError(f"the lyric {line.lyric!r} would be read as a directive or a comment")
    if text.startswith(_BOM):
        raise ChordProError(f"the lyric {line.lyric!r} starts with a byte order mark")
    return text


_UNUSED_FIELDS = {
    LineKind.LYRIC: ("tokens", "text", "style"),
    LineKind.CHORDS_ONLY: ("lyric", "chords", "lead_in", "text", "style"),
    LineKind.COMMENT: ("lyric", "chords", "lead_in", "tokens"),
    LineKind.DIRECTIVE: ("lyric", "chords", "lead_in", "tokens", "style"),
}
_LINE_DEFAULTS = Line(kind=LineKind.LYRIC)


def _check_unused_fields(line: Line) -> None:
    """Raise ``ChordProError`` when a field the line's kind does not use is set.

    ``read`` never sets those fields, so the text would lose them.
    """
    for name in _UNUSED_FIELDS[line.kind]:
        if getattr(line, name) != getattr(_LINE_DEFAULTS, name):
            raise ChordProError(f"a {line.kind.value} line does not use its {name} field")


def _line_text(line: Line, *, in_section: bool) -> str:
    """Return one line as written."""
    _check_unused_fields(line)
    if line.kind is LineKind.DIRECTIVE:
        _one_line("the directive", line.text)
        if not in_section:
            raise ChordProError(f"the directive line {line.text!r} is outside a section")
        _check_unknown_directive("the directive", line.text)
        return line.text
    if line.kind is LineKind.COMMENT:
        if line.style not in ("comment", "comment_italic"):
            raise ChordProError(f"the comment style {line.style!r} is not a comment directive")
        check_value("the comment", line.style, line.text)
        return _directive_text(line.style, line.text)
    if line.kind is LineKind.CHORDS_ONLY:
        if not line.tokens:
            raise ChordProError("a chord-only line has no tokens")
        for token in line.tokens:
            _one_line("the chord-only token", token)
            if token != "|":
                _check_mark_text(
                    "the chord-only token", token.removeprefix("*"), annotation=token[:1] == "*"
                )
        return " ".join("|" if token == "|" else f"[{token}]" for token in line.tokens)
    return _lyric_text(line)


def _check_section(section: Section) -> None:
    """Raise ``ChordProError`` unless ``read`` would give this section back unchanged."""
    label = section.label
    if not label or label != label.strip() or any(char in label for char in "{}\r\n"):
        raise ChordProError(f"section label {label!r} must be plain text on one line")
    if _LABEL.fullmatch(label) is not None:
        raise ChordProError(f"section label {label!r} would be read as a label= setting")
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
        check_value("the section key", "key", section.key)
        lines.append(_directive_text("key", section.key))
    word = _WRITE_WORDS[section.kind]
    label = "" if _BARE_LABELS.get(section.kind) == section.label else section.label
    lines.append(_directive_text(f"start_of_{word}", label))
    lines.extend(_line_text(line, in_section=True) for line in section.lines)
    lines.append(_directive_text(f"end_of_{word}", ""))
    return lines


def write(song: Song) -> str:
    """Write a ``Song`` as ChordPro text, always in the long directive forms.

    The header comes first in a fixed order, then the body in order with one blank line before
    each item. The text uses LF line endings, so the file writer must open the file in text mode
    with the newline argument set to LF. Raises ``ChordProError`` for a song that ``read`` would
    refuse or change:

    - a header value, section key, comment or section label with a line break, leading or
      trailing spaces, or a ``}`` outside square brackets; an empty ``ccli``; a ``mode`` other
      than minor or major; a label that looks like ``label=...``, or that would be read as
      another kind of section; a section key with no song key;
    - an unknown directive that is not a readable ``{...}`` or that ``read`` knows, or a directive
      line outside a section; a negative ``Extra`` position;
    - a mark whose text is empty (a chord), holds a bracket or a line break, or is a chord whose
      text starts with ``*``; an annotation used as a lead-in; marks out of index order; a chord
      in a ``READING`` section; a chord-only line with no tokens;
    - a lyric line that is empty, holds a bracket, starts with ``{``, ``#`` or a byte order mark,
      ends in a space, or starts with a space under a chord;
    - a lead-in whose index is not 0; a comment style other than ``comment`` or
      ``comment_italic``; a field the line's kind does not use (``read`` never sets them), such as
      ``tokens`` on a lyric line or ``lyric`` on a chord-only line.

    Not checked, so the caller keeps them in order: an ``Extra`` whose position is past the end of
    the body is moved to the end, and the extras come back ordered by position.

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
        ("meta", None if song.mode is None else f"mode {song.mode}".rstrip()),
        ("key", song.key),
        ("tempo", song.tempo),
        ("time", song.time),
        ("x_roadmap", song.roadmap),
        ("x_arrangement", song.arrangement),
    )
    for name, value in pairs:
        if value is not None:
            check_value(f"the {name} value", name, value)
    if song.ccli is not None and (song.ccli == "" or song.ccli != song.ccli.strip()):
        raise ChordProError(f"the ccli value {song.ccli!r} is empty or has padding spaces")
    if song.mode is not None and song.mode.lower() not in _MODES:
        raise ChordProError(f"the mode value {song.mode!r} is not minor or major")
    out = [_directive_text(name, value) for name, value in pairs if value is not None]
    extras: dict[int, list[str]] = {}
    for extra in song.extras:
        if extra.position < 0:
            raise ChordProError(f"the directive {extra.text!r} has a negative position")
        _check_unknown_directive("the directive", extra.text)
        extras.setdefault(min(extra.position, len(song.body)), []).append(extra.text)
    out.extend(extras.get(0, []))
    for index in range(len(song.body) + 1):
        if index > 0:
            for text in extras.get(index, []):
                out.extend(["", text] if out else [text])
        if index < len(song.body):
            item = song.body[index]
            block = (
                _section_lines(song, item)
                if isinstance(item, Section)
                else [_line_text(item, in_section=False)]
            )
            out.extend(["", *block] if out else block)
    return "\n".join(out) + "\n" if out else ""


def read_file(path: Path) -> Song:
    """Read a ChordPro file: UTF-8, with or without a byte order mark, any line endings.

    Raises ``ChordProError``, starting with the file name, for text that is not UTF-8 or not a
    song source (``Lorem.cho: line 12: ...``). A file that cannot
    be opened or read raises the ``OSError`` from the file system unchanged.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ChordProError(f"{path.name}: not UTF-8 text") from error
    try:
        return read(text)
    except ChordProError as error:
        raise ChordProError(f"{path.name}: {error}") from error


def is_fast(tempo: int) -> bool:
    """Say whether a tempo is fast (trial code for the mutation check, never merged)."""
    return tempo > 200


def countdown(n: int) -> int:
    """Count down to zero (trial code for the mutation check, never merged)."""
    while n > 0:
        n = n - 1
    return n

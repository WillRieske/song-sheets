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
from typing import Literal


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


def _content_line(number: int, raw: str, *, reading: bool) -> Line:
    """Turn one line of words into a ``Line`` (chords are not read yet)."""
    return Line(kind=LineKind.LYRIC, lyric=raw)


class _Parser:
    """Reads one ChordPro text line by line and builds the ``Song``."""

    def __init__(self) -> None:
        """Start with an empty song."""
        self.fields: dict[str, str] = {}
        self.body: list[Section | Line] = []
        self.extras: list[Extra] = []

    def feed(self, number: int, raw: str) -> None:
        """Read line ``number`` (counted from 1)."""
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            return
        if stripped.startswith("{"):
            self._directive(number, stripped)
        else:
            self.body.append(_content_line(number, raw.rstrip(), reading=False))

    def finish(self) -> Song:
        """Return the song read so far."""
        return Song(
            title=self.fields.get("title"),
            composer=self.fields.get("composer"),
            copyright=self.fields.get("copyright"),
            ccli=self.fields.get("ccli"),
            key=self.fields.get("key"),
            tempo=self.fields.get("tempo"),
            time=self.fields.get("time"),
            roadmap=self.fields.get("roadmap"),
            arrangement=self.fields.get("arrangement"),
            body=tuple(self.body),
            extras=tuple(self.extras),
        )

    def _directive(self, number: int, stripped: str) -> None:
        """Read one ``{...}`` line."""
        match = _match_directive(number, stripped)
        name = match.group(1).lower()
        name = _ALIASES.get(name, name)
        value = match.group(2)
        if name in ("comment", "comment_italic"):
            line = Line(
                kind=LineKind.COMMENT,
                text=value,
                style="comment" if name == "comment" else "comment_italic",
            )
            self.body.append(line)
            return
        field = _FIELDS.get(name)
        if name == "meta":
            parts = value.split(None, 1)
            if parts and parts[0].lower() == "ccli":
                field, value = "ccli", (parts[1] if len(parts) > 1 else "")
        elif name == "key":
            field = "key"
        if field is None:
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

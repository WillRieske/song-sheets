"""A service's notes file: its paragraphs, numbered, and the short hash of a reading.

Spec section 4.4 and decision D18. A service description points at a reading by paragraph
numbers and a hash of their text, `paragraphs 4-6 @3f9a`, so a notes file edited after the line
was written is caught instead of printing the wrong passage. `sheets paragraphs` and the
`service` module both read a notes file with `read_notes`, so they always agree.

A notes file is a `.docx`, `.txt` or `.md` file. A **paragraph** is a paragraph of the file
that is not empty or only white space, numbered from 1 in the order they appear. In a `.docx`
it is a paragraph as `docx_io` reads it: its lines (ended by manual line breaks) are joined by
a line feed, a tab reads as a space, and a column break in the middle of a Word paragraph
divides it in two. Text in tables, text boxes, footnotes and comments is not read, so it is
never numbered. In a `.txt` or `.md` file (UTF-8) it is a run of lines that are not blank,
joined by a space; blank lines separate paragraphs. Markdown is read as plain text: its
markup is kept as typed.

The hash is the first four hexadecimal digits of the SHA-256 of the named paragraphs' text:
each paragraph trimmed, every run of white space turned into one space, the paragraphs joined
by a line feed, encoded as UTF-8. This module never prints text; it hands back at most the
first two words of a paragraph (spec rule 7.1).
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from songsheets.docx_io import Document, DocxError, Paragraph, read_docx

HASH_DIGITS = 4
"""How many hexadecimal digits of the SHA-256 a service description keeps."""

NOTES_SUFFIXES = (".docx", ".md", ".txt")
"""The kinds of notes file ``read_notes`` reads."""

_WORD_BREAK = re.compile(r"[\s\u2014\u2013]+")

_RANGE = re.compile(r"([0-9]{1,6})(?:-([0-9]{1,6}))?")


class NotesError(ValueError):
    """A notes file that cannot be read, or a paragraph range that is bad or does not fit it."""


@dataclass(frozen=True)
class ParagraphRow:
    """One line of `sheets paragraphs`: a paragraph's number, first two words and hash."""

    number: int
    first_words: str
    hash: str


@dataclass(frozen=True)
class ParagraphRange:
    """Paragraphs ``first`` to ``last``, both included, numbered from 1.

    Raises ``NotesError`` for a number below 1 or a range written backwards.
    """

    first: int
    last: int

    def __post_init__(self) -> None:
        """Refuse a number below 1 and a range written backwards."""
        if self.first < 1:
            raise NotesError(f"paragraph numbers start at 1, not {self.first}")
        if self.last < self.first:
            raise NotesError(
                f"paragraphs {self.first}-{self.last} runs backwards; write the lower number first"
            )

    def __str__(self) -> str:
        """Return the range as a service description writes it: ``4``, or ``4-6``."""
        if self.first == self.last:
            return str(self.first)
        return f"{self.first}-{self.last}"


@dataclass(frozen=True)
class NotesFile:
    """A notes file's numbered paragraphs (paragraph 1 at index 0), normalized.

    ``left_behind`` is what ``read_docx`` counted and did not read (tables, pictures, ...);
    it is always empty for a text file.
    """

    paragraphs: tuple[str, ...]
    left_behind: dict[str, int] = field(default_factory=dict)


def normalize(text: str) -> str:
    """Return ``text`` trimmed, with every run of white space turned into one space.

    White space is what ``str.split`` splits on: spaces, tabs, line feeds, no-break spaces.
    """
    return " ".join(text.split())


def paragraph_text(paragraph: Paragraph) -> str:
    """Return a paragraph's text, normalized: its lines joined, then white space collapsed."""
    return normalize("\n".join("".join(run.text for run in line.runs) for line in paragraph.lines))


def numbered_paragraphs(document: Document) -> tuple[str, ...]:
    """Return the normalized text of each paragraph that is not blank, in order.

    Paragraph 1 is at index 0. Blank paragraphs (empty or only white space) are left out, so
    they take no number.
    """
    texts = (paragraph_text(paragraph) for paragraph in document.paragraphs)
    return tuple(text for text in texts if text)


def text_paragraphs(text: str) -> tuple[str, ...]:
    """Return the paragraphs of plain text, normalized: runs of lines that are not blank.

    Blank lines (empty or only white space) separate paragraphs and take no number; the
    lines of one paragraph are joined by a space. Markup (Markdown's ``#`` or ``*``) is kept
    as typed, so a heading line with a blank line after it is a paragraph of its own.
    """
    paragraphs: list[str] = []
    lines: list[str] = []
    for line in [*text.split("\n"), ""]:
        if line.strip():
            lines.append(line)
        elif lines:
            paragraphs.append(normalize(" ".join(lines)))
            lines = []
    return tuple(paragraphs)


def read_notes(path: Path) -> NotesFile:
    """Read a notes file (``.docx``, ``.txt`` or ``.md``) into its numbered paragraphs.

    A ``.docx`` is read by ``read_docx`` with each tab read as a space, so a reading typed
    with a tab keeps the gap. A ``.txt`` or ``.md`` file is read as UTF-8 (a byte order mark
    is allowed) by ``text_paragraphs``. Raises ``NotesError`` naming the file for another
    kind of file, a file that cannot be read, and text that is not UTF-8.
    """
    suffix = path.suffix.lower()
    if suffix not in NOTES_SUFFIXES:
        raise NotesError(f"{path}: not a notes file; a notes file is .docx, .md or .txt")
    if suffix == ".docx":
        try:
            document = read_docx(path, tab_text=" ")
        except DocxError as error:
            raise NotesError(str(error)) from error
        return NotesFile(numbered_paragraphs(document), dict(document.left_behind))
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise NotesError(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise NotesError(f"{path}: not UTF-8 text (byte {error.start})") from error
    return NotesFile(text_paragraphs(text))


def first_words(text: str, count: int = 2) -> str:
    """Return the first ``count`` words of ``text``, one space apart (fewer if it has fewer).

    A word ends at white space, and also at an em dash or an en dash, so ``Lorem—ipsum dolor``
    gives ``Lorem ipsum`` (some Bible translations join words that way). A plain hyphen does
    not end a word. A paragraph of nothing but dashes has no such words, so its first
    white-space-separated words are used instead and the label shows the dashes.
    """
    words = [word for word in _WORD_BREAK.split(text) if word]
    if not words:
        words = text.split()
    return " ".join(words[:count])


def reading_hash(texts: Sequence[str]) -> str:
    """Return the short hash of these paragraphs together, as a service description keeps it.

    Each text is normalized first, so a text with extra white space hashes the same. Raises
    ``NotesError`` when ``texts`` is empty: there is nothing to point at.
    """
    if not texts:
        raise NotesError("no paragraphs to hash")
    joined = "\n".join(normalize(text) for text in texts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:HASH_DIGITS]


def rows(paragraphs: Sequence[str]) -> tuple[ParagraphRow, ...]:
    """Return one row per paragraph: its number, its first two words and its own hash."""
    return tuple(
        ParagraphRow(number, first_words(text), reading_hash([text]))
        for number, text in enumerate(paragraphs, start=1)
    )


def parse_range(text: str) -> ParagraphRange:
    """Read a paragraph number or range as a service description writes it: ``4`` or ``4-6``.

    Only the digits 0 to 9 (at most six in a number) and one hyphen are accepted, with no
    spaces. Raises ``NotesError`` for anything else, for a number below 1 and for a range
    written backwards (``3-2``).
    """
    found = _RANGE.fullmatch(text)
    if found is None:
        raise NotesError(f'"{text}" is not a paragraph number or range, such as 4 or 4-6')
    first = int(found.group(1))
    last = int(found.group(2)) if found.group(2) is not None else first
    return ParagraphRange(first, last)


def _paragraph_count(count: int) -> str:
    """Return how many paragraphs with text a file has, in words."""
    if count == 0:
        return "no paragraphs with text"
    return f"{count} paragraph{'' if count == 1 else 's'} with text"


def pick(paragraphs: Sequence[str], wanted: ParagraphRange) -> tuple[str, ...]:
    """Return the paragraphs ``wanted`` names, from the numbered ``paragraphs``.

    Raises ``NotesError`` when the range goes past the last paragraph; it never returns
    fewer paragraphs than were asked for.
    """
    if wanted.last > len(paragraphs):
        if wanted.first == wanted.last:
            subject = f"paragraph {wanted} is"
        else:
            subject = f"paragraphs {wanted} go"
        raise NotesError(
            f"{subject} past the end: the file has {_paragraph_count(len(paragraphs))}"
        )
    return tuple(paragraphs[wanted.first - 1 : wanted.last])


def service_option(paragraphs: Sequence[str], wanted: ParagraphRange) -> str:
    """Return the option a service description takes for these paragraphs: ``paragraphs 4-6 @3f9a``.

    Raises ``NotesError`` as ``pick`` does.
    """
    return f"paragraphs {wanted} @{reading_hash(pick(paragraphs, wanted))}"

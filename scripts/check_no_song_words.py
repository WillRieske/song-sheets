"""Pre-commit check: no tracked file or commit message holds a line from the user's songs.

Spec sections 7.1 and 12.4. The user's song and service folders are listed, one per line, in
the untracked file `.songwords-paths` in the repository root; a line starting with `!` there
is a file name pattern to skip (`!Lorem Ipsum Sample*`, for the Lorem Ipsum sample files that
tests/fixtures copies). Song files are read from those folders: `.docx`, `.txt`, `.cho` and
`.md` files, and `.svg`, `.url`, `.ini`, `.aup`, `.osp`, `.wlmp` and `.tsv` files read as text. A
`.docx` is read through every XML part of its archive (`word/`, `docProps/`, `customXml/`),
including deleted text, field codes and equations. A file of any other kind that is not a
known non-song kind (picture, sound, video, system file) is counted and stops the check until
a `!` line skips it by name, because its songs cannot be protected.

Two things are collected: every line of four or more words (a `.cho` line without its chords),
and every run of `WINDOW_WORDS` consecutive words of a song file, across line breaks. A checked
file fails when a collected line or run appears anywhere in its text as a run of words, inside
a longer line or wrapped over several lines, compared without regard to capital letters,
punctuation, accents, the kind of apostrophe, chords in brackets (`[G]`), markup tags, RTF
control words, numbers standing alone (list and line numbers), or an escape (a backslash
escape as Python, JSON, JavaScript and RTF write one, an HTML character reference, or `%20`).
Chord-only lines, road map header lines, key change cues and service directives
(`lyrics-file: skip last 2 songs`) are never collected, and they hold no words in the
checked file either. Limits: a song line of three words or fewer is not collected, and an
excerpt of fewer than `WINDOW_WORDS` words of a longer line is not found; a hyphen added inside
a word breaks the run. The check guards against accidental copies: a deliberately disguised
copy (look-alike letters, base64, a double-escaped entity) is not found.

The hook runs at commit and at push: a commit made elsewhere (a cherry-pick, a merge, another
clone) never ran the commit stage, and is still checked before it leaves the machine.

The check never prints a matching word. It prints the checked file's name and the line
number, and counts. It cannot run in CI, which has no copy of the user's files; CI checks the
fixtures against a fixed Lorem Ipsum word list instead (tests/fitness/test_fixtures_lorem_only.py).

Exit status: 0 clean; 1 a checked file holds a song line or could not be checked; 2 the setup
is wrong (the paths file or one of its folders is missing, a folder holds no song file, a folder
could not be listed or is a symbolic link, song files of a kind this check cannot read are not
skipped by a `!` line, or too many song files could not be read), so a check that could not
run never passes quietly.
"""

from __future__ import annotations

import argparse
import codecs
import hashlib
import html
import os
import re
import sys
import unicodedata
import zipfile
import zlib
from collections.abc import Iterable, Iterator, Sequence
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote
from xml.etree import ElementTree

__all__ = [
    "APOSTROPHE_TABLE",
    "BAR_OR_REPEAT",
    "BRACKET",
    "CHO_DIRECTIVE",
    "IGNORED_KINDS",
    "MAX_DOCX_BYTES",
    "MAX_PART_BYTES",
    "MAX_UNREADABLE",
    "MEDIA_KINDS",
    "MIN_WORDS",
    "PATHS_FILE_NAME",
    "READ_ERRORS",
    "ROAD_MAP_INITIALS",
    "SOURCE_SUFFIXES",
    "TEXT_KINDS",
    "UNREADABLE_KINDS",
    "WINDOW_WORDS",
    "PathsConfig",
    "SongIndex",
    "SongLines",
    "UncheckableFileError",
    "collect_song_lines",
    "docx_paragraphs",
    "find_matches",
    "index_song_lines",
    "is_chord_line",
    "is_chord_name",
    "is_key_change_cue",
    "is_road_map_line",
    "is_service_directive",
    "line_key",
    "main",
    "normalize_line",
    "read_lines",
    "read_paths_file",
    "read_text",
    "replace_brackets",
    "word_windows",
]

MIN_WORDS = 4
# A run of this many consecutive words of a song file is collected too, so an excerpt of a long
# line, or a song quoted as many short lines, is found. Run over every tracked file of the
# repository against a real song library: runs of 4 flagged 314 lines (ordinary English in
# docs and code), 5 flagged 58, 6 flagged 25, and 7 flagged 24, the same 24 lines of the spec
# the whole-line check already flagged (a longer run flagged no more). Seven is the shortest
# run that adds no false positive there.
WINDOW_WORDS = 7
# The most one XML part of a `.docx` may unpack to, and the most a whole `.docx` may (a guard
# against zip bombs; the same cap as songsheets.docx_io.MAX_PART_BYTES). Over it: unreadable.
MAX_PART_BYTES = 64 * 1024 * 1024
MAX_DOCX_BYTES = 256 * 1024 * 1024
# More song files than this that cannot be read stop the check: the known lines would be too
# incomplete to trust. Up to this many are reported on every run and the check goes on, so one
# damaged old chart does not stop every commit.
MAX_UNREADABLE = 5
PATHS_FILE_NAME = ".songwords-paths"
REPO_ROOT = Path(__file__).resolve().parents[1]

# The song files read from the user's folders and counted as song files.
SOURCE_SUFFIXES = frozenset({".docx", ".txt", ".cho", ".md"})
# Kinds that are plain text or XML and may hold words (a picture's text, a link file, a
# settings file, an audio or video project's labels). They are read as text, with the markup
# tags of an XML kind turned into line breaks, but they do not count as song files (a folder
# with only `desktop.ini` still holds no song).
TEXT_KINDS = frozenset({".svg", ".url", ".ini", ".aup", ".osp", ".wlmp", ".tsv"})
_MARKUP_KINDS = frozenset({".svg", ".aup", ".wlmp"})
# The song kinds known to be unreadable here. They are named in the setup message; any kind
# outside SOURCE_SUFFIXES, TEXT_KINDS and IGNORED_KINDS is counted the same way. Each one is a
# song this check cannot protect, so `main` stops (exit 2) until a `!` line in .songwords-paths
# skips it by name (`!*.doc`): the gap is then the user's decision, not an accident. Reading
# them (converting `.doc` with LibreOffice and reading PDF text with Ghostscript) is left to
# a later plan.
UNREADABLE_KINDS = frozenset({".doc", ".pdf", ".rtf", ".odt", ".pptx", ".mid", ".midi"})
# File kinds in a song folder that are known not to be songs: pictures, sound and video, and
# the files the operating system or Windows adds. Any other suffix, or none, is a file this
# check cannot vouch for, so it is counted until a `!` line skips it by name.
IGNORED_KINDS = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico",
        ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mp4", ".mov", ".au",
        ".lnk", ".db", ".tmp",
    }
)  # fmt: skip
# The part of IGNORED_KINDS that is a picture, sound or video: a checked file of one of these
# kinds is not read (it cannot carry readable text, and a commit of one would otherwise always
# fail). A checked file of any other binary kind (`.pdf`, `.doc`) still fails.
MEDIA_KINDS = IGNORED_KINDS - {".lnk", ".db", ".tmp"}
# The road map initials of the spec's road map table (verse, chorus, prechorus, bridge,
# ending, outro, intro, reading). Task 3 defines the same initials in
# songsheets.profile.ROADMAP_TOKENS; this script cannot import the package, so it holds a
# copy. Keep the two in step.
ROAD_MAP_INITIALS = "VCPBEOIR"


class UncheckableFileError(ValueError):
    """A file that is not text this check can read: it holds NUL bytes, or is a zip."""


# Everything reading one file can raise. A song file that raises one is counted as
# unreadable; a checked file that raises one fails the check.
READ_ERRORS: tuple[type[Exception], ...] = (
    OSError,
    EOFError,
    KeyError,
    RuntimeError,
    NotImplementedError,
    UnicodeDecodeError,
    UncheckableFileError,
    ElementTree.ParseError,
    zipfile.BadZipFile,
    zlib.error,
)

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# The tag names (in any namespace) of the elements that hold the text of a run: `w:t`, deleted
# text, field code text, deleted field code text, and the `m:t` and `a:t` of equations and
# drawings. Their text joins the paragraph that holds them.
_RUN_TEXT = frozenset({"t", "delText", "instrText", "delInstrText"})
# The attributes of a `.docx` element that hold text a reader may see or a program may show: a
# field code, a picture's description and title, a drop-down entry, a link's tooltip. The `val`
# of a form field's default, help and status text is read too.
_TEXT_ATTRIBUTES = frozenset({"instr", "descr", "title", "displayText", "tooltip"})
_TEXT_VALUE_ELEMENTS = frozenset({"default", "helpText", "statusText"})
# A docProps value that is a number, a date or a flag, or one of the stock names Word writes
# (`Application`, `Template`, the `Title` heading of `HeadingPairs`). It holds no song words
# and would only add noise.
_MACHINE_VALUE = re.compile(
    r"\d[\d.,:+\-]*(?:T[\d:.+\-]*Z?)?|true|false|Microsoft Office Word|Microsoft Word"
    r"|Normal(?:\.dotm?)?|Title|Headings",
    re.IGNORECASE,
)
# The folders of a `.docx` archive whose XML parts are read. Package plumbing is skipped; a
# member anywhere else makes the file unreadable, since it may hold words unseen.
_DOCX_READ_FOLDERS = ("word/", "docProps/", "customXml/")
_DOCX_PLUMBING = ("[Content_Types].xml", "_rels/")
# Embedded objects (a whole document inside the document) are not read.
_DOCX_EMBEDDED = "word/embeddings/"
# The start of files that are not text: zip, PDF, gzip, 7-Zip, RAR, xz and the old Word format.
_BINARY_MAGIC = (
    b"PK" + bytes((3, 4)),
    b"PK" + bytes((5, 6)),
    b"PK" + bytes((7, 8)),
    b"%PDF-",
    bytes((0x1F, 0x8B)),
    b"7z" + bytes((0xBC, 0xAF, 0x27, 0x1C)),
    b"Rar!" + bytes((0x1A, 7)),
    bytes((0xFD,)) + b"7zXZ" + bytes(1),
    bytes((0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1)),
)
_APOSTROPHES = "".join(
    chr(code) for code in (0x2019, 0x2018, 0x201B, 0x02BC, 0x02BB, 0x02B9, 0x2032, 0xFF07, 0xB4)
)
APOSTROPHE_TABLE = str.maketrans(dict.fromkeys(_APOSTROPHES + "`", "'"))
# A backslash escape as Python, JSON, TOML, JavaScript or RTF write it: a backslash, then `u` and
# four hex digits (or `u{` and up to eight, as ES6 writes it), `U` and eight, `x` and two, one
# to three octal digits, a quote, the RTF apostrophes `\'91` and `\'92`, `par`, `line` or `tab`
# (RTF paragraph, line and tab breaks), or one of `n`, `r`, `t` (a line break or tab, read as
# a space).
_ESCAPE = re.compile(
    r"[\\](?:u([0-9A-Fa-f]{4})|u\{([0-9A-Fa-f]{1,8})\}|U([0-9A-Fa-f]{8})|x([0-9A-Fa-f]{2})"
    r"|([0-7]{1,3})|'(?:9[12])?|\"|(?:par|line|tab)(?![A-Za-z])|[nrt])"
)
# An RTF control word: any word with a number (`\b0`, `\fs24`, `\ri0`, `\rtf1`) or one of the
# common ones without (`\pard`, `\ansi`, `\b`), with the space that ends it. It is removed
# before the escapes above are read (which would take `\ri0` for a carriage return), but an
# escape is left alone (`\x27`, `\u` and four hex digits), and so is any other word after a
# backslash (a path).
_CONTROL_WORD = re.compile(
    r"[\\](?!u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|x[0-9A-Fa-f]{2})(?:[A-Za-z]+-?\d+"
    r"|(?:pard|plain|ulnone|ul|b|i|ansi|mac|pca|pc|qc|ql|qr|qj|intbl|cell|row)(?![A-Za-z])) ?"
)
_ACCIDENTAL = "#b" + chr(0x266F) + chr(0x266D)
_CHORD_NAME = re.compile(
    rf"(?:[A-G][{_ACCIDENTAL}]?|[{_ACCIDENTAL}]?[1-7])"  # root: a letter, or a number
    # Quality and extensions, in any order and number (`E7sus4`, `Gm7add9`, `Cm(maj7)`, `C6/9`,
    # a degree sign). Each item starts with a character no other item starts with, and digits
    # are taken one at a time, so a run of them can be matched only one way (no catastrophic
    # backtracking).
    rf"(?:maj|min|m|M|dim|aug|sus|add|o(?=\d)|{chr(0xB0)}|{chr(0xF8)}|{chr(0x394)}|\+|-|\d"
    rf"|[{_ACCIDENTAL}]\d|\([{_ACCIDENTAL}]?(?:maj|M|add)?\d+(?:,[{_ACCIDENTAL}]?\d+)*\))*"
    rf"(?:/(?:[A-G][{_ACCIDENTAL}]?|[{_ACCIDENTAL}]?[1-9]))?"  # bass note
    r"|N\.?C\.?"  # no chord
)
# A bar line, a slash, or a repeat mark: `x2`, `2x`, `(2x)`, `(x2)` (a count of one or two digits).
BAR_OR_REPEAT = re.compile(r"\|\|?|/|\(?[xX]?\d{1,2}[xX]?\)?")
# One initial, or the same initial repeated (`CC` is the chorus twice), then an optional number.
_ROAD_MAP_TOKEN = "(?:" + "|".join(f"{letter}+" for letter in ROAD_MAP_INITIALS) + r")\d*"
_ROAD_MAP_START = re.compile(rf"\s*{_ROAD_MAP_TOKEN}(?:\s*-\s*{_ROAD_MAP_TOKEN})+(?=\s|$)")
# What may follow the road map on a header line: tempo, key, capo and time signature.
_HEADER_WORD = re.compile(r"\d+(?:/\d+)?|bpm|key|capo|time|tempo", re.IGNORECASE)
# A road map header's characters: anything else (quotes, brackets, commas) is punctuation
# around it. The dashes that may join its initials (en dash, em dash, minus sign) become `-`.
_NOT_HEADER_CHAR = re.compile(r"[^\w\s/#:-]")
_DASHES = {0x2013: "-", 0x2014: "-", 0x2212: "-"}
# The words of a key change cue, once normalized (section labels may come before it).
_CUE_WORDS = frozenset(
    [
        "modulate",
        "to",
        "up",
        "down",
        "a",
        "half",
        "whole",
        "step",
        "steps",
        "key",
        "new",
        "final",
        "last",
        "verse",
        "chorus",
        "prechorus",
        "pre",
        "bridge",
        "refrain",
        "tag",
        "turn",
        "interlude",
        "instrumental",
        "intro",
        "ending",
        "outro",
    ]
)
# A key name once normalized: `C#` and `F#m` lose the `#`, so `c`, `ab`, `bbm`, `f`.
_KEY_NAME = re.compile(r"[a-g]b?m?")
# A service description's lyrics-file directive once normalized (the hyphen and colon become
# spaces, the standing-alone number goes): `lyrics file none`, `lyrics file skip last songs`.
_SERVICE_DIRECTIVE = re.compile(r"lyrics file (?:none|skip last songs?)")
# `{name: value}`: group 1 is the name, group 2 the value (None for `{name}`).
CHO_DIRECTIVE = re.compile(r"\{\s*([\w-]+)\s*(?::\s*([^{}]*?))?\s*\}")
BRACKET = re.compile(r"\[([^\]]*)\]")
_MARKUP_TAG = re.compile(r"<[^<>]*>")


class SongIndex(NamedTuple):
    """The known song text, indexed for `find_matches`."""

    starts: dict[tuple[str, ...], list[tuple[str, ...]]]  # known lines, by their first words
    windows: frozenset[int]  # hashes of the `WINDOW_WORDS`-word runs of the song files


class PathsConfig(NamedTuple):
    """The contents of the `.songwords-paths` file."""

    folders: list[Path]
    skip_names: list[str]


class SongLines(NamedTuple):
    """What `collect_song_lines` found under the user's folders."""

    known: set[str]  # the normalized song lines
    windows: set[int]  # hashes of every `WINDOW_WORDS`-word run of each song file
    unreadable: int  # song files that could not be read
    unsupported: dict[str, int]  # files of a kind not read or ignored and not skipped, by suffix
    empty_folders: list[Path]  # listed folders that hold no song file at all
    bad_folders: list[Path]  # folders that could not be listed, and symbolic links to folders


def _unescape(text: str) -> str:
    """Return `text` with escapes and markup decoded.

    Decoded: backslash escapes, RTF control words, HTML character references and `%XX`
    sequences (a link). HTML and XML tags are replaced by a space.
    """

    def decode(match: re.Match[str]) -> str:
        octal = match.group(5)
        if octal is not None:
            return chr(int(octal, 8))
        digits = match.group(1) or match.group(2) or match.group(3) or match.group(4)
        if digits is not None:
            return chr(int(digits, 16)) if int(digits, 16) <= 0x10FFFF else " "
        # An escaped apostrophe (Python, RTF) is the apostrophe; anything else is a break.
        return "'" if match.group(0).startswith(chr(92) + "'") else " "

    text = _CONTROL_WORD.sub(" ", _MARKUP_TAG.sub(" ", text))
    return unquote(html.unescape(_ESCAPE.sub(decode, text)))


def normalize_line(text: str) -> str:
    """Return `text` lower-cased, with every apostrophe removed and other punctuation as a space.

    Two lines that differ only in capital letters, punctuation, the kind of apostrophe
    (straight, curly, a grave accent), an accent (added, missing, composed or decomposed), an
    invisible format character, a chord in brackets (`[G]`), a markup tag, an RTF control word,
    a list number (a word of digits only), or an escape (a backslash escape, `&rsquo;`,
    `%20`) normalize to the same string.
    """
    text = replace_brackets(_unescape(text), any_chord=True).translate(APOSTROPHE_TABLE)
    if not text.isascii():
        text = unicodedata.normalize("NFKD", text)
        text = "".join(char for char in text if unicodedata.category(char) not in ("Cf", "Mn"))
    folded = text.casefold().replace("'", "")
    words = re.sub(r"[\W_]+", " ", folded).split()
    return " ".join(word for word in words if not word.isdigit())


def is_chord_name(token: str) -> bool:
    """Return True when `token` is one chord name (`G`, `D/F#`, `Cmaj7(#11)`, `4sus`, `N.C.`)."""
    return _CHORD_NAME.fullmatch(token) is not None


def is_chord_line(text: str) -> bool:
    """Return True when every token of `text` is a chord name, a bar line or a repeat mark.

    Such a line (`G  D/F#  Em7 | C`, `1  5/7  6m  4`) says nothing about song words, and a
    chord-only line of four chords would otherwise match any other chart's.
    """
    tokens = text.split()
    return bool(tokens) and all(
        is_chord_name(token) or BAR_OR_REPEAT.fullmatch(token) for token in tokens
    )


def is_road_map_line(text: str) -> bool:
    """Return True when `text` is a road map header line (`V1-C-V2-C  72 bpm  Key: G`).

    The line starts with two or more road map initials (`ROAD_MAP_INITIALS`, each with an
    optional number) joined by hyphens, and the rest holds only numbers, `bpm`, `key`,
    `capo`, `time`, `tempo` and chord names. It names the order of the sections, not words,
    and the same header could stand in a fixture and in a real song. Punctuation around it
    is ignored (`"V1-C-V2-C",` in code, `V1-C-V2 - Key: Eb (F)` with an en dash in a song
    file), and an en dash, em dash or minus sign may join the initials.
    """
    bare = _NOT_HEADER_CHAR.sub(" ", text.translate(_DASHES))
    start = _ROAD_MAP_START.match(bare)
    if start is None:
        return False
    rest = [token for token in bare[start.end() :].replace(":", " ").split() if token.strip("-/")]
    return all(_HEADER_WORD.fullmatch(token) or is_chord_name(token) for token in rest)


def is_key_change_cue(text: str) -> bool:
    """Return True when `text` is a key change cue (`modulate up a whole step`) and nothing else.

    The line holds `modulate` and otherwise only the words such a cue uses (`to`, `up`,
    `down`, `a`, `half`, `whole`, `step`, `key`), key names and section labels
    (`Chorus  modulate to Ab`). Like a road map, it names structure, not words, and the same
    cue stands in the rules document, the plans and real charts.
    """
    words = normalize_line(text).split()
    return "modulate" in words and all(
        word in _CUE_WORDS or _KEY_NAME.fullmatch(word) for word in words
    )


def is_service_directive(text: str) -> bool:
    """Return True when `text` is a `lyrics-file:` directive and nothing else.

    The value is `none` or `skip last N song(s)` (`lyrics-file: skip last 2 songs`). It is
    the toolkit's own syntax in a service description, and the same line stands in the specs.
    A line with any other word is not a directive.
    """
    return _SERVICE_DIRECTIVE.fullmatch(normalize_line(text)) is not None


def line_key(text: str) -> str | None:
    """Return the normalized form of `text` when it counts as a song line, else None.

    A line counts when it has `MIN_WORDS` or more words and is neither a chord-only line, a
    road map header line, a key change cue nor a service directive.
    """
    if (
        is_chord_line(text)
        or is_road_map_line(text)
        or is_key_change_cue(text)
        or is_service_directive(text)
    ):
        return None
    normalized = normalize_line(text)
    if len(normalized.split()) < MIN_WORDS:
        return None
    return normalized


def _local_name(tag: str) -> str:
    """Return `tag` without its `{namespace}` prefix."""
    return tag.rpartition("}")[2]


def _part_lines(root: ElementTree.Element, *, metadata: bool) -> list[str]:
    """Return the text lines of one XML part: one per paragraph, line break and loose text.

    The text of a run element (`w:t`, `w:delText`, `w:instrText`, `m:t`, `a:t`) joins the
    paragraph (`p`, in any namespace) that holds it; a tab (or positional tab) becomes a
    space, a non-breaking hyphen a hyphen, a line break splits the paragraph. Any other
    element's text, text after an element, and the text attributes (`_TEXT_ATTRIBUTES`) are
    lines of their own, in document order; with `metadata` set, a value that is only a number,
    a date or a flag (or Word's own name) is dropped.
    """
    lines: list[str] = []
    paragraphs: list[list[str]] = []

    def loose(text: str | None) -> None:
        stripped = (text or "").strip()
        if stripped and not (metadata and _MACHINE_VALUE.fullmatch(stripped)):
            lines.append(stripped)

    def loose_value(text: str) -> None:
        # An attribute's value is dropped when it is a number or a flag, in any part.
        if not _MACHINE_VALUE.fullmatch(text.strip()):
            loose(text)

    # An explicit stack, not recursion: a deeply nested part must not exhaust the call stack.
    stack: list[tuple[ElementTree.Element, bool]] = [(root, False)]
    while stack:
        element, leaving = stack.pop()
        name = _local_name(element.tag)
        if leaving:
            if name == "p":
                lines.extend("".join(paragraphs.pop()).split("\n"))
            loose(element.tail)  # after the element's own content, in document order
            continue
        for key, value in element.attrib.items():
            attribute = _local_name(key)
            if attribute in _TEXT_ATTRIBUTES or (
                attribute == "val" and name in _TEXT_VALUE_ELEMENTS
            ):
                loose_value(value)
        if name == "p":
            paragraphs.append([])
        if name in _RUN_TEXT:
            if paragraphs:
                paragraphs[-1].append(element.text or "")
            else:
                loose(element.text)
        elif name in ("tab", "ptab") and paragraphs:
            paragraphs[-1].append(" ")
        elif name == "noBreakHyphen" and paragraphs:
            paragraphs[-1].append("-")
        elif name in ("br", "cr") and paragraphs:
            paragraphs[-1].append("\n")
        else:
            loose(element.text)
        stack.append((element, True))
        stack.extend((child, False) for child in reversed(element))
    return lines


def _docx_part_names(archive: zipfile.ZipFile) -> list[str]:
    """Return the XML parts of `archive` to read, `word/document.xml` first.

    Raises `KeyError` without `word/document.xml`, and `UncheckableFileError` for a member
    this check cannot read (an embedded object, or a member outside the known folders) or
    for a part or archive that unpacks to more than `MAX_PART_BYTES` or `MAX_DOCX_BYTES`.
    """
    main = archive.getinfo("word/document.xml").filename
    names: list[str] = []
    total = 0
    for info in archive.infolist():
        name = info.filename
        if name.endswith("/") or name == "[Content_Types].xml" or name.startswith("_rels/"):
            continue
        if name.startswith(_DOCX_EMBEDDED):
            raise UncheckableFileError(f"{name} is an embedded object, which is not read")
        if not name.startswith(_DOCX_READ_FOLDERS):
            raise UncheckableFileError(f"{name} is a member this check does not read")
        if not name.lower().endswith(".xml"):
            continue  # a picture, a font, a relationship file
        total += info.file_size
        if info.file_size > MAX_PART_BYTES or total > MAX_DOCX_BYTES:
            raise UncheckableFileError(f"{name} unpacks to too many bytes")
        if name != main:
            names.append(name)
    folders = {folder: index for index, folder in enumerate(_DOCX_READ_FOLDERS)}
    names.sort(key=lambda name: (folders[name.partition("/")[0] + "/"], name))
    return [main, *names]


def docx_paragraphs(path: Path) -> list[str]:
    """Return the text lines of a `.docx` file, one per paragraph, line break or loose value.

    Reads `word/document.xml`, then every other XML part under `word/`, `docProps/` and
    `customXml/` (headers, footers, notes, comments, building blocks, properties, custom
    properties), including deleted text, field codes and equations. Raises one of
    `READ_ERRORS` for a file that is not a readable Word document: `KeyError` without a
    `word/document.xml`, and `UncheckableFileError` when that part is not a transitional
    `w:document` (an ISO Strict file, say), when the archive holds an embedded object or a
    member outside the known folders, or when it unpacks to more than `MAX_PART_BYTES` per
    part or `MAX_DOCX_BYTES` in all.
    """
    with zipfile.ZipFile(path) as archive:
        names = _docx_part_names(archive)
        lines: list[str] = []
        for name in names:
            root = ElementTree.fromstring(archive.read(name))
            if name == "word/document.xml":
                if root.tag != f"{_W}document":
                    raise UncheckableFileError(f"{path.name} is not a transitional Word document")
                lines.extend(_part_lines(root, metadata=False))
            else:
                lines.extend(_part_lines(root, metadata=not name.startswith("word/")))
    return lines


def _decode_8bit(data: bytes) -> str:
    """Decode `data` as UTF-8, or as Windows-1252 where its bytes are not UTF-8.

    A file whose non-ASCII bytes mostly fail UTF-8 is Windows-1252 as a whole. A file that is
    mostly UTF-8 with a stray byte or two keeps its UTF-8 text, and only each stray byte is
    read as Windows-1252, so one bad byte cannot turn every accent and curly apostrophe
    into mojibake. Raises `UnicodeDecodeError` for a byte Windows-1252 does not define.
    """
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    text = data.decode("utf-8-sig", errors="surrogateescape")
    stray = len(_STRAY_BYTE.findall(text))
    non_ascii = sum(byte > 0x7F for byte in data)
    if stray * 2 > non_ascii:
        return data.decode("cp1252")
    return _STRAY_BYTE.sub(
        lambda match: bytes([ord(match.group()) - 0xDC00]).decode("cp1252"), text
    )


def read_text(path: Path) -> str:
    """Return the text of `path`: UTF-32 or UTF-16 with a byte order mark, UTF-8, or Windows-1252.

    Raises `UncheckableFileError` for a file holding NUL bytes (or decoding to text with
    them), or a zip, PDF or other known binary kind (not text), and `UnicodeDecodeError` for
    bytes that are none of the four.
    """
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        text = data.decode("utf-32")
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    elif bytes(1) in data or data.startswith(_BINARY_MAGIC):
        raise UncheckableFileError(f"{path.name} is not text")
    else:
        text = _decode_8bit(data)
    if "\x00" in text:
        raise UncheckableFileError(f"{path.name} is not text")
    return text


# A byte that is not UTF-8, as `errors="surrogateescape"` leaves it in decoded text.
_STRAY_BYTE = re.compile("[" + chr(0xDC80) + "-" + chr(0xDCFF) + "]")
# The longest bracket text with no space that `replace_brackets(any_chord=True)` drops.
_MAX_CHORD_LENGTH = 16


def replace_brackets(
    text: str, annotations: list[str] | None = None, *, any_chord: bool = False
) -> str:
    """Return `text` with each `[...]` of a ChordPro line replaced by the words it stands for.

    A chord (`[G]`) stands for nothing. Any other bracket keeps its text, with a leading `*`
    (an annotation such as `[*cresc.]`) removed. When `annotations` is given, the text of an
    annotation is appended to it and replaced by a space, so the caller can treat it apart.
    With `any_chord` set (reading song text for matching, where a chord the check does not
    recognize must not split a lyric), a short bracket without a space or a leading `*` is a
    chord too.
    """

    def is_chord(inside: str) -> bool:
        if is_chord_name(inside):
            return True
        return (
            any_chord
            and len(inside) <= _MAX_CHORD_LENGTH
            and not any(char.isspace() for char in inside)
        )

    def replace(match: re.Match[str]) -> str:
        inside = match.group(1)
        if inside.startswith("*"):
            if annotations is None:
                return f" {inside[1:]} "
            annotations.append(inside[1:])
            return " "
        return "" if is_chord(inside) else f" {inside} "

    return BRACKET.sub(replace, text)


def _cho_line(line: str) -> str:
    """Return the words of one ChordPro line: a directive's value, a comment, a lyric."""
    stripped = line.strip()
    if stripped.startswith("#"):
        return stripped[1:]
    directive = CHO_DIRECTIVE.fullmatch(stripped)
    if directive is not None:
        return replace_brackets(directive.group(2) or "", any_chord=True)
    return replace_brackets(line, any_chord=True)


def read_lines(path: Path) -> list[str]:
    """Return the text lines of `path`, a `.docx` or any text file.

    A `.cho` file keeps the value of each `{name: value}` line, the text of each `#` comment
    and the words of each lyric line, with its inline chords removed (a short bracket with no
    space and no leading `*` counts as a chord, so a chord name this check does not know
    cannot split a lyric); the text of an annotation (`[*cresc.]`) or of a longer bracket is
    kept. A `.tsv` file (a hymnal index) gives each cell as a line. Every other file keeps its
    lines as written (`normalize_line` drops the markup tags).
    Raises one of `READ_ERRORS` for a file that cannot be read.
    """
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return docx_paragraphs(path)
    lines = read_text(path).splitlines()
    if suffix == ".cho":
        return [_cho_line(line) for line in lines]
    if suffix == ".tsv":
        # A hymnal index row is number, first line and tune: each cell is its own line, so a
        # reported line number in a `.tsv` counts cells, not rows.
        return [cell for line in lines for cell in line.split("\t")]
    return lines


def _is_skipped(name: str, skip_names: Sequence[str]) -> bool:
    """Return True when `name` matches one of the `skip_names` patterns, ignoring case."""
    return any(fnmatchcase(name.lower(), pattern.lower()) for pattern in skip_names)


def _is_link(path: Path) -> bool:
    """Return True when `path` is a symbolic link or a Windows directory junction."""
    return path.is_symlink() or path.is_junction()


def _files_under(
    folder: Path, errors: list[OSError], links: list[Path], skip_names: Sequence[str] = ()
) -> Iterator[Path]:
    """Yield every file under `folder` in name order.

    Each folder that cannot be listed adds its error to `errors`. Each symbolic link or
    Windows directory junction to a folder is not entered (`os.walk` would enter a junction,
    and follow a junction loop to a path too long to open); it adds its path to `links`,
    unless its name matches a pattern in `skip_names`.
    """
    for parent, folders, files in os.walk(folder, onerror=errors.append):
        folders.sort()
        linked = [name for name in folders if _is_link(Path(parent) / name)]
        links.extend(Path(parent) / name for name in linked if not _is_skipped(name, skip_names))
        folders[:] = [name for name in folders if name not in linked]
        for name in sorted(files):
            yield Path(parent) / name


def _carries_words(line: str) -> bool:
    """Return False for a chord-only line, road map header, key change cue or service directive."""
    return not (
        is_chord_line(line)
        or is_road_map_line(line)
        or is_key_change_cue(line)
        or is_service_directive(line)
    )


def word_windows(lines: Iterable[str]) -> set[int]:
    """Return a hash of each run of `WINDOW_WORDS` consecutive words of the song `lines`.

    The lines are read as one stream of normalized words, across line breaks, without the
    chord-only and road map header lines.
    """
    words: list[str] = []
    for line in lines:
        if _carries_words(line):
            words.extend(normalize_line(line).split())
    return {_window_hash(words[start : start + WINDOW_WORDS]) for start in _window_starts(words)}


def _window_starts(words: Sequence[str]) -> range:
    """Return the start positions of the `WINDOW_WORDS`-word runs of `words`."""
    return range(len(words) - WINDOW_WORDS + 1)


def _window_hash(words: Sequence[str]) -> int:
    """Return a 64-bit hash of a run of words (small, so a whole library fits in memory)."""
    digest = hashlib.blake2b(" ".join(words).encode(), digest_size=8).digest()
    return int.from_bytes(digest)


def collect_song_lines(folders: Iterable[Path], skip_names: Sequence[str] = ()) -> SongLines:
    """Return the normalized song lines under `folders`, with what could not be read.

    Files whose name matches a pattern in `skip_names` (`Lorem Ipsum Sample*`) and Word's
    `~$` lock files are not read. A song file that cannot be read (a damaged `.docx`, a file
    another program has locked) is counted, not fatal; a folder that cannot be listed or a
    symbolic link to a folder is named; a file of any kind other than the song kinds,
    `TEXT_KINDS` and `IGNORED_KINDS` (an `UNREADABLE_KINDS` suffix, or one listed nowhere) is
    counted by suffix; a folder that holds no song file is named. `main` decides what each
    means.
    """
    known: set[str] = set()
    windows: set[int] = set()
    unreadable = 0
    unsupported: dict[str, int] = {}
    empty_folders: list[Path] = []
    bad_folders: list[Path] = []
    for folder in folders:
        errors: list[OSError] = []
        links: list[Path] = []
        song_files = 0
        for path in _files_under(folder, errors, links, skip_names):
            suffix = path.suffix.lower()
            if path.name.startswith("~$") or _is_skipped(path.name, skip_names):
                continue
            if suffix in IGNORED_KINDS:
                continue
            if suffix not in SOURCE_SUFFIXES and suffix not in TEXT_KINDS:
                kind = suffix or "(no extension)"
                unsupported[kind] = unsupported.get(kind, 0) + 1
                continue
            song_files += suffix in SOURCE_SUFFIXES
            try:
                lines = read_lines(path)
            except READ_ERRORS:
                unreadable += 1
                continue
            windows |= word_windows(lines)
            if suffix in _MARKUP_KINDS:
                # Each piece of text between two tags is a song line of its own.
                lines = [piece for line in lines for piece in _MARKUP_TAG.split(line)]
            known.update(key for key in map(line_key, lines) if key is not None)
        bad_folders.extend(Path(str(error.filename or folder)) for error in errors)
        bad_folders.extend(links)
        if song_files == 0:
            empty_folders.append(folder)
    return SongLines(known, windows, unreadable, unsupported, empty_folders, bad_folders)


def index_song_lines(known: Iterable[str], windows: Iterable[int] = ()) -> SongIndex:
    """Return the song lines `known` and the `windows` hashes indexed for `find_matches`."""
    starts: dict[tuple[str, ...], list[tuple[str, ...]]] = {}
    for key in known:
        words = tuple(key.split())
        if len(words) >= MIN_WORDS:
            starts.setdefault(words[:MIN_WORDS], []).append(words)
    return SongIndex(starts, frozenset(windows))


def find_matches(lines: Iterable[str], index: SongIndex) -> list[int]:
    """Return the 1-based numbers of the `lines` that hold a known song line, whole or in part.

    The lines are read as one stream of normalized words, so a song line is found inside a
    longer line (`x = "..."`, `1. ...`) and when it is wrapped over several lines; every
    line it touches is returned. So is every line a run of `WINDOW_WORDS` words of a song
    file touches. Chord-only and road map header lines hold no words, as in `word_windows`.
    """
    tokens: list[str] = []
    owner: list[int] = []
    for number, line in enumerate(lines, start=1):
        line_words = normalize_line(line).split() if _carries_words(line) else []
        tokens.extend(line_words)
        owner.extend([number] * len(line_words))
    hits: set[int] = set()
    for start in range(len(tokens) - MIN_WORDS + 1):
        for words in index.starts.get(tuple(tokens[start : start + MIN_WORDS]), ()):
            if tuple(tokens[start : start + len(words)]) == words:
                hits.update(owner[start : start + len(words)])
    if index.windows:
        for start in _window_starts(tokens):
            if _window_hash(tokens[start : start + WINDOW_WORDS]) in index.windows:
                hits.update(owner[start : start + WINDOW_WORDS])
    return sorted(hits)


def read_paths_file(paths_file: Path) -> PathsConfig:
    """Return the folders and the skipped file names listed in `paths_file`.

    One entry per line. A line starting with `#` is a comment; a line starting with `!` is a
    file name pattern to skip (`!Lorem Ipsum Sample*`); any other line is a folder, with one
    pair of surrounding double quotes removed (as Windows' "Copy as path" adds them). Raises
    `FileNotFoundError` when the file is missing or lists no folder, `NotADirectoryError`
    naming the first listed folder that does not exist, and `UnicodeDecodeError` or
    `UncheckableFileError` when the file is not text.
    """
    if not paths_file.is_file():
        raise FileNotFoundError(str(paths_file))
    folders: list[Path] = []
    skip_names: list[str] = []
    for raw in read_text(paths_file).splitlines():
        entry = raw.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("!"):
            skip_names.append(entry[1:].strip())
            continue
        if len(entry) >= 2 and entry[0] == entry[-1] == '"':
            entry = entry[1:-1]
        folder = Path(entry)
        if not folder.is_dir():
            raise NotADirectoryError(entry)
        folders.append(folder)
    if not folders:
        raise FileNotFoundError(f"{paths_file} lists no folders")
    return PathsConfig(folders, skip_names)


def _setup_problems(found: SongLines, paths_file: Path) -> list[str]:
    """Return a message for each reason the song lines `found` cannot be trusted."""
    problems = [
        f"The folder {folder} listed in {paths_file} holds no .docx, .txt, .md or .cho file."
        for folder in found.empty_folders
    ]
    problems.extend(
        f"The folder {folder} could not be listed or is a symbolic link or junction to a "
        f"folder, so the songs in it are not protected. Fix it, or skip it by name with a `!` "
        f"line in {paths_file} (a symbolic link or junction only)."
        for folder in found.bad_folders
    )
    if found.unsupported:
        counts = sorted(found.unsupported.items())
        kinds = ", ".join(
            f"{count} {suffix}" + ("" if suffix in UNREADABLE_KINDS else " (a kind not known here)")
            for suffix, count in counts
        )
        problems.append(
            f"The song folders hold files this check cannot read ({kinds}), so their songs are "
            f"not protected. To accept that, add a skip line for each kind to {paths_file} "
            "(for example `!*.doc`)."
        )
    if found.unreadable > MAX_UNREADABLE:
        problems.append(
            f"{found.unreadable} song files could not be read (more than "
            f"{MAX_UNREADABLE}); close them in Word or repair them."
        )
    if not found.known and not problems:
        problems.append(f"No song lines found under the folders in {paths_file}.")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    """Check the files named in `argv` (tracked files, or a commit message) against the songs.

    Returns 0 when no file holds a song line, 1 when one does or cannot be checked, and 2
    when the setup is wrong.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("files", nargs="*", type=Path, help="files to check")
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=REPO_ROOT / PATHS_FILE_NAME,
        help=f"file listing the user's song folders (default: {PATHS_FILE_NAME} in the repo root)",
    )
    args = parser.parse_args(argv)

    try:
        config = read_paths_file(args.paths_file)
    except FileNotFoundError as error:
        print(
            f"no-song-words: cannot run. {error} is missing or empty. Create {PATHS_FILE_NAME} "
            "in the repository root with one song or service folder per line.",
            file=sys.stderr,
        )
        return 2
    except NotADirectoryError as error:
        print(
            f"no-song-words: cannot run. The folder {error} listed in {args.paths_file} "
            "does not exist or is not a folder. Fix the line or remove it.",
            file=sys.stderr,
        )
        return 2
    except (UnicodeDecodeError, UncheckableFileError):
        print(
            f"no-song-words: cannot run. {args.paths_file} is not a text file; save it as "
            "UTF-8 text.",
            file=sys.stderr,
        )
        return 2
    if not args.files:
        return 0

    found = collect_song_lines(config.folders, config.skip_names)
    problems = _setup_problems(found, args.paths_file)
    if problems:
        for problem in problems:
            print(f"no-song-words: cannot run. {problem}", file=sys.stderr)
        return 2
    if found.unreadable:
        print(
            f"no-song-words: {found.unreadable} song file(s) could not be read and were skipped.",
            file=sys.stderr,
        )

    index = index_song_lines(found.known, found.windows)
    failed = False
    for path in args.files:
        if not path.is_file():
            print(f"{path}: is not a file, so it was not checked", file=sys.stderr)
            failed = True
            continue
        if path.suffix.lower() in MEDIA_KINDS:
            continue
        try:
            lines = read_lines(path)
        except READ_ERRORS:
            print(f"{path}: could not be read, so it was not checked", file=sys.stderr)
            failed = True
            continue
        for number in find_matches(lines, index):
            print(f"{path}:{number}: this line holds a line from your song files")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

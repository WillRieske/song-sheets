"""Pre-commit check: no tracked file or commit message holds a line from the user's songs.

Spec sections 7.1 and 12.4. The user's song and service folders are listed, one per line, in
the untracked file `.songwords-paths` in the repository root; a line starting with `!` there
is a file name pattern to skip (`!Lorem Ipsum Sample*`, for the Lorem Ipsum sample files that
tests/fixtures copies). Every line of four or more words in a `.docx`, `.txt` or `.cho` file
under those folders is collected (for a `.docx`: the body, headers, footers, notes, comments
and the title fields of `docProps/core.xml`). A checked file fails when such a line appears
anywhere in its text as a run of words, inside a longer line or wrapped over several lines,
compared without regard to capital letters, punctuation, the kind of apostrophe, or an
escape (a backslash escape as Python and JSON write one, or an HTML character reference).
Chord-only lines and road map header lines are never collected.

The check never prints a matching word. It prints the checked file's name and the line
number, and counts. It cannot run in CI, which has no copy of the user's files; CI checks the
fixtures against a fixed Lorem Ipsum word list instead (tests/fitness/test_fixtures_lorem_only.py).

Exit status: 0 clean; 1 a checked file holds a song line or could not be checked; 2 the setup
is wrong (the paths file or one of its folders is missing, a folder holds no song file, song
files of a kind this check cannot read are not skipped by a `!` line, or too many song files
could not be read), so a check that could not run never passes quietly.
"""

from __future__ import annotations

import argparse
import codecs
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
from xml.etree import ElementTree

__all__ = [
    "APOSTROPHE_TABLE",
    "BAR_OR_REPEAT",
    "BRACKET",
    "CHO_DIRECTIVE",
    "IGNORED_KINDS",
    "MAX_UNREADABLE",
    "MIN_WORDS",
    "PATHS_FILE_NAME",
    "READ_ERRORS",
    "ROAD_MAP_INITIALS",
    "SOURCE_SUFFIXES",
    "UNREADABLE_KINDS",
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
    "is_road_map_line",
    "line_key",
    "main",
    "normalize_line",
    "read_lines",
    "read_paths_file",
    "read_text",
    "replace_brackets",
]

MIN_WORDS = 4
# More song files than this that cannot be read stop the check: the known lines would be too
# incomplete to trust. Up to this many are reported on every run and the check goes on, so one
# damaged old chart does not stop every commit.
MAX_UNREADABLE = 5
PATHS_FILE_NAME = ".songwords-paths"
REPO_ROOT = Path(__file__).resolve().parents[1]

# The song files read from the user's folders.
SOURCE_SUFFIXES = frozenset({".docx", ".txt", ".cho", ".md"})
# Documentation only: the song kinds known to be unreadable here. No logic uses this set; any
# kind outside SOURCE_SUFFIXES and IGNORED_KINDS is counted the same way. Each one is a song
# this check cannot protect, so `main` stops (exit 2) until a `!` line in .songwords-paths
# skips it by name (`!*.doc`): the gap is then the user's decision, not an accident. Reading
# them (converting `.doc` with LibreOffice and reading PDF text with Ghostscript) is left to
# a later plan.
UNREADABLE_KINDS = frozenset({".doc", ".pdf", ".rtf", ".odt", ".pptx"})
# File kinds in a song folder that are known not to be songs: pictures, sound and video, and
# the files the operating system or Windows adds. Any other suffix, or none, is a file this
# check cannot vouch for, so it is counted like an UNREADABLE_KINDS file until a `!` line
# skips it by name.
IGNORED_KINDS = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg", ".ico",
        ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mid", ".midi", ".mp4", ".mov",
        ".au", ".aup", ".osp", ".wlmp",
        ".lnk", ".db", ".ini", ".tmp", ".url",
    }
)  # fmt: skip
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
_DC = "{http://purl.org/dc/elements/1.1/}"
_CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
# The parts of a `.docx` whose paragraphs are read, after word/document.xml.
_DOCX_PARTS = re.compile(r"^word/(?:header\d*|footer\d*|footnotes|endnotes|comments)\.xml$")
# The fields of docProps/core.xml that hold words.
_CORE_FIELDS = (
    f"{_DC}title",
    f"{_DC}subject",
    f"{_DC}creator",
    f"{_CP}keywords",
    f"{_CP}lastModifiedBy",
)
_ZIP_START = b"PK" + bytes((3, 4))
_APOSTROPHES = "".join(
    chr(code) for code in (0x2019, 0x2018, 0x201B, 0x02BC, 0x02BB, 0x02B9, 0x2032, 0xFF07, 0xB4)
)
APOSTROPHE_TABLE = str.maketrans(dict.fromkeys(_APOSTROPHES + "`", "'"))
# A backslash escape as Python, JSON or TOML write it: a backslash, then `u` and four hex
# digits, `U` and eight, or one of `n`, `r`, `t` (a line break or tab, read as a space).
_ESCAPE = re.compile(r"[\\](?:u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|[nrt])")
_CHORD_NAME = re.compile(
    r"(?:[A-G][#b]?|[#b]?[1-7])"  # root: a letter, or a number in a numbers chart
    # Quality and extensions. Each repeated part starts with its own character, so a run of
    # digits can be matched only one way (no catastrophic backtracking).
    r"(?:maj|min|m|M|dim|aug|sus|add|\+|-)*\d*(?:[#b]\d+|\([#b]?\d+\))*"
    r"(?:/(?:[A-G][#b]?|[#b]?[1-7]))?"  # bass note
    r"|N\.?C\.?"  # no chord
)
BAR_OR_REPEAT = re.compile(r"\|\|?|/|[xX]\d+")
# One initial, or the same initial repeated (`CC` is the chorus twice), then an optional number.
_ROAD_MAP_TOKEN = "(?:" + "|".join(f"{letter}+" for letter in ROAD_MAP_INITIALS) + r")\d*"
_ROAD_MAP_START = re.compile(rf"\s*{_ROAD_MAP_TOKEN}(?:\s*-\s*{_ROAD_MAP_TOKEN})+(?=\s|$)")
# What may follow the road map on a header line: tempo, key, capo and time signature.
_HEADER_WORD = re.compile(r"\d+(?:/\d+)?|bpm|key|capo|time|tempo", re.IGNORECASE)
# `{name: value}`: group 1 is the name, group 2 the value (None for `{name}`).
CHO_DIRECTIVE = re.compile(r"\{\s*([\w-]+)\s*(?::\s*([^{}]*?))?\s*\}")
BRACKET = re.compile(r"\[([^\]]*)\]")

# For each first MIN_WORDS words, the known lines (as word tuples) that start with them.
type SongIndex = dict[tuple[str, ...], list[tuple[str, ...]]]


class PathsConfig(NamedTuple):
    """The contents of the `.songwords-paths` file."""

    folders: list[Path]
    skip_names: list[str]


class SongLines(NamedTuple):
    """What `collect_song_lines` found under the user's folders."""

    known: set[str]  # the normalized song lines
    unreadable: int  # song files (or folders) that could not be read
    unsupported: dict[str, int]  # files of any unlisted kind not skipped, by suffix
    empty_folders: list[Path]  # listed folders that hold no song file at all


def _unescape(text: str) -> str:
    """Return `text` with backslash escapes and HTML character references decoded."""

    def decode(match: re.Match[str]) -> str:
        digits = match.group(1) or match.group(2)
        if digits is None or int(digits, 16) > 0x10FFFF:
            return " "
        return chr(int(digits, 16))

    return html.unescape(_ESCAPE.sub(decode, text))


def normalize_line(text: str) -> str:
    """Return `text` lower-cased, with every apostrophe removed and other punctuation as a space.

    Two lines that differ only in capital letters, punctuation, the kind of apostrophe
    (straight, curly, a grave accent), a composed or decomposed accent, an invisible format
    character, or an escape (a backslash escape, `&rsquo;`) normalize to the same string.
    """
    text = _unescape(text).translate(APOSTROPHE_TABLE)
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)
        text = "".join(char for char in text if unicodedata.category(char) not in ("Cf", "Mn"))
    folded = text.casefold().replace("'", "")
    return " ".join(re.sub(r"[\W_]+", " ", folded).split())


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
    and the same header could stand in a fixture and in a real song.
    """
    start = _ROAD_MAP_START.match(text)
    if start is None:
        return False
    rest = text[start.end() :].replace(":", " ").split()
    return all(_HEADER_WORD.fullmatch(token) or is_chord_name(token) for token in rest)


def line_key(text: str) -> str | None:
    """Return the normalized form of `text` when it counts as a song line, else None.

    A line counts when it has `MIN_WORDS` or more words and is neither a chord-only line nor
    a road map header line.
    """
    if is_chord_line(text) or is_road_map_line(text):
        return None
    normalized = normalize_line(text)
    if len(normalized.split()) < MIN_WORDS:
        return None
    return normalized


def _paragraph_lines(root: ElementTree.Element) -> list[str]:
    """Return the text lines of every paragraph under `root`, one per paragraph or line break."""
    lines: list[str] = []
    for paragraph in root.iter(f"{_W}p"):
        parts: list[str] = []
        for element in paragraph.iter():
            if element.tag == f"{_W}t":
                parts.append(element.text or "")
            elif element.tag == f"{_W}tab":
                parts.append(" ")
            elif element.tag == f"{_W}noBreakHyphen":
                parts.append("-")
            elif element.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        lines.extend("".join(parts).split("\n"))
    return lines


def docx_paragraphs(path: Path) -> list[str]:
    """Return the text lines of a `.docx` file, one per paragraph or line break.

    Reads `word/document.xml`, then every header, footer, footnote, endnote and comment part,
    then the title, subject, creator, keywords and last-modified-by fields of
    `docProps/core.xml`. A tab becomes a space, a non-breaking hyphen a hyphen, and a line
    break splits the paragraph. Raises one of `READ_ERRORS` for a file that is not a readable
    Word document (`KeyError` when it has no `word/document.xml`).
    """
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        parts = ["word/document.xml", *sorted(name for name in names if _DOCX_PARTS.match(name))]
        roots = [ElementTree.fromstring(archive.read(name)) for name in parts]
        core = (
            ElementTree.fromstring(archive.read("docProps/core.xml"))
            if "docProps/core.xml" in names
            else None
        )
    lines = [line for root in roots for line in _paragraph_lines(root)]
    if core is not None:
        for field in _CORE_FIELDS:
            lines.extend(element.text for element in core.iter(field) if element.text)
    return lines


def read_text(path: Path) -> str:
    """Return the text of `path`: UTF-16 with a byte order mark, UTF-8, or Windows-1252.

    Raises `UncheckableFileError` for a file holding NUL bytes or a zip (not text), and
    `UnicodeDecodeError` for bytes that are none of the three.
    """
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    if bytes(1) in data or data.startswith(_ZIP_START):
        raise UncheckableFileError(f"{path.name} is not text")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def replace_brackets(text: str, annotations: list[str] | None = None) -> str:
    """Return `text` with each `[...]` of a ChordPro line replaced by the words it stands for.

    A chord (`[G]`) stands for nothing. Any other bracket keeps its text, with a leading `*`
    (an annotation such as `[*cresc.]`) removed. When `annotations` is given, the text of an
    annotation is appended to it and replaced by a space, so the caller can treat it apart.
    """

    def replace(match: re.Match[str]) -> str:
        inside = match.group(1)
        if inside.startswith("*"):
            if annotations is None:
                return f" {inside[1:]} "
            annotations.append(inside[1:])
            return " "
        return "" if is_chord_name(inside) else f" {inside} "

    return BRACKET.sub(replace, text)


def _cho_line(line: str) -> str:
    """Return the words of one ChordPro line: a directive's value, a comment, a lyric."""
    stripped = line.strip()
    if stripped.startswith("#"):
        return stripped[1:]
    directive = CHO_DIRECTIVE.fullmatch(stripped)
    if directive is not None:
        return replace_brackets(directive.group(2) or "")
    return replace_brackets(line)


def read_lines(path: Path) -> list[str]:
    """Return the text lines of `path`, a `.docx` or any text file.

    A `.cho` file keeps the value of each `{name: value}` line, the text of each `#` comment
    and the words of each lyric line, with its inline chords (`[G]`) removed; the text of an
    annotation (`[*cresc.]`) or of any other bracket is kept. Raises one of `READ_ERRORS` for
    a file that cannot be read.
    """
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return docx_paragraphs(path)
    lines = read_text(path).splitlines()
    if suffix == ".cho":
        return [_cho_line(line) for line in lines]
    return lines


def _is_skipped(name: str, skip_names: Sequence[str]) -> bool:
    """Return True when `name` matches one of the `skip_names` patterns, ignoring case."""
    return any(fnmatchcase(name.lower(), pattern.lower()) for pattern in skip_names)


def _files_under(folder: Path, errors: list[OSError]) -> Iterator[Path]:
    """Yield every file under `folder` in name order; add each unlistable folder to `errors`."""
    for parent, folders, files in os.walk(folder, onerror=errors.append):
        folders.sort()
        for name in sorted(files):
            yield Path(parent) / name


def collect_song_lines(folders: Iterable[Path], skip_names: Sequence[str] = ()) -> SongLines:
    """Return the normalized song lines under `folders`, with what could not be read.

    Files whose name matches a pattern in `skip_names` (`Lorem Ipsum Sample*`) and Word's
    `~$` lock files are not read. A song file that cannot be read (a damaged `.docx`, a file
    another program has locked) and a folder that cannot be listed are counted, not fatal;
    a file of any kind other than the song kinds and `IGNORED_KINDS` (an `UNREADABLE_KINDS`
    suffix, or one listed nowhere) is counted by suffix; a folder that holds no song file is
    named. `main` decides what each means.
    """
    known: set[str] = set()
    unreadable = 0
    unsupported: dict[str, int] = {}
    empty_folders: list[Path] = []
    for folder in folders:
        errors: list[OSError] = []
        song_files = 0
        for path in _files_under(folder, errors):
            suffix = path.suffix.lower()
            if path.name.startswith("~$") or _is_skipped(path.name, skip_names):
                continue
            if suffix in IGNORED_KINDS:
                continue
            if suffix not in SOURCE_SUFFIXES:
                kind = suffix or "(no extension)"
                unsupported[kind] = unsupported.get(kind, 0) + 1
                continue
            song_files += 1
            try:
                lines = read_lines(path)
            except READ_ERRORS:
                unreadable += 1
                continue
            for line in lines:
                key = line_key(line)
                if key is not None:
                    known.add(key)
        unreadable += len(errors)
        if song_files == 0:
            empty_folders.append(folder)
    return SongLines(known, unreadable, unsupported, empty_folders)


def index_song_lines(known: Iterable[str]) -> SongIndex:
    """Return `known` indexed by each line's first `MIN_WORDS` words, for `find_matches`."""
    index: SongIndex = {}
    for key in known:
        words = tuple(key.split())
        if len(words) >= MIN_WORDS:
            index.setdefault(words[:MIN_WORDS], []).append(words)
    return index


def find_matches(lines: Iterable[str], index: SongIndex) -> list[int]:
    """Return the 1-based numbers of the `lines` that hold a known song line, whole or in part.

    The lines are read as one stream of normalized words, so a song line is found inside a
    longer line (`x = "..."`, `1. ...`) and when it is wrapped over several lines; every
    line it touches is returned.
    """
    tokens: list[str] = []
    owner: list[int] = []
    for number, line in enumerate(lines, start=1):
        line_words = normalize_line(line).split()
        tokens.extend(line_words)
        owner.extend([number] * len(line_words))
    hits: set[int] = set()
    for start in range(len(tokens) - MIN_WORDS + 1):
        for words in index.get(tuple(tokens[start : start + MIN_WORDS]), ()):
            if tuple(tokens[start : start + len(words)]) == words:
                hits.update(owner[start : start + len(words)])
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
    if found.unsupported:
        counts = sorted(found.unsupported.items())
        kinds = ", ".join(f"{count} {suffix}" for suffix, count in counts)
        problems.append(
            f"The song folders hold files this check cannot read ({kinds}), so their songs are "
            f"not protected. To accept that, add a skip line for each kind to {paths_file} "
            "(for example `!*.doc`)."
        )
    if found.unreadable > MAX_UNREADABLE:
        problems.append(
            f"{found.unreadable} song files or folders could not be read (more than "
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
            f"no-song-words: {found.unreadable} song file(s) or folder(s) could not be read "
            "and were skipped.",
            file=sys.stderr,
        )

    index = index_song_lines(found.known)
    failed = False
    for path in args.files:
        if not path.is_file():
            print(f"{path}: is not a file, so it was not checked", file=sys.stderr)
            failed = True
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

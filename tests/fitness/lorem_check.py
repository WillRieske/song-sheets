"""Finds words in `.cho` and `.docx` fixtures that are not Lorem Ipsum (spec section 12.4).

Every word a fixture holds must be a word from tests/fixtures/lorem_words.txt. Structure is
the one exception, and only where structure stands: in a `.cho` directive's value (a title,
a section label, a cue, the road map), an annotation (`[*cresc.]`) and a `#` comment, the
structural words of EXEMPT_WORDS, the road map initials and the key letters are allowed too.
A `.docx` has no markup that tells a label or a cue from a lyric, so there every paragraph
counts as structure. A `.cho` lyric line gets no exception: its words must be Lorem.

Chords are not words: chord brackets (`[G]`), chord-only lines, bar lines and repeat marks
(`x2`) are dropped. The value of a chord definition (`{define}`, `{chord}`) loses its chord
names, numbers and the definition keywords (`base-fret`, `frets`, `fingers`, ...); any other
word in it is checked like a lyric.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from check_no_song_words import (
    APOSTROPHE_TABLE,
    BAR_OR_REPEAT,
    CHO_DIRECTIVE,
    ROAD_MAP_INITIALS,
    docx_paragraphs,
    is_chord_line,
    is_chord_name,
    replace_brackets,
)

__all__ = [
    "EXEMPT_WORDS",
    "FIXTURES",
    "LOREM_WORDS_FILE",
    "UNCHECKED_KINDS",
    "fixture_files",
    "foreign_words",
    "load_lorem_words",
]

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
LOREM_WORDS_FILE = FIXTURES / "lorem_words.txt"

# File kinds under tests/fixtures that this check does not read, each with the reason. Any
# other kind (besides `.cho`, `.docx` and lorem_words.txt itself) fails
# test_every_fixture_file_is_of_a_checked_kind until it is read here or listed here.
UNCHECKED_KINDS: dict[str, str] = {}

# Structural words, lower case: section labels (`Verse 1`, `Pre-Chorus`), the cues of the rules
# document (`modulate to`, `capo`, `intro: last line of Chorus`), the labels of the header
# line (`bpm`, `Key`), the fixed wording of the CCLI line, and `music` / `publishing`, the
# two owner words of the spec's fixture copyright (`0000 Lorem Ipsum Publishing`). A word is
# added here only when the toolkit itself writes or reads it, never because a fixture happens
# to use it; a fixture's own words must be Lorem. These words are allowed in structure only,
# never in a `.cho` lyric line.
EXEMPT_WORDS = frozenset(
    {
        "verse",
        "chorus",
        "bridge",
        "pre",
        "intro",
        "ending",
        "outro",
        "tag",
        "interlude",
        "instrumental",
        "refrain",
        "reading",
        "modulate",
        "to",
        "capo",
        "last",
        "line",
        "of",
        "time",
        "times",
        "key",
        "bpm",
        "ccli",
        "song",
        "license",
        "admin",
        "by",
        "inc",
        "cresc",
        "x",
        "st",
        "music",
        "publishing",
    }
)

# Single capitals allowed in structure: the road map initials (`V1-P-C-B2`) and the key
# letters (`modulate to D`). No other capital word is exempt.
_STRUCTURE_LETTERS = frozenset(ROAD_MAP_INITIALS + "ABCDEFG")
# Directives whose value is a chord definition: a chord name, then keywords and numbers.
_DEFINITION_DIRECTIVES = frozenset({"define", "chord"})
# The words of a chord definition that are syntax, not text (ChordPro's `{define}`).
_DEFINITION_KEYWORDS = frozenset(
    {"base-fret", "frets", "fingers", "keys", "copy", "copyall", "display", "diagram", "format"}
)
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")


def load_lorem_words(path: Path = LOREM_WORDS_FILE) -> frozenset[str]:
    """Return the Lorem Ipsum words in `path`, one lower-case word per line."""
    return frozenset(
        line.strip().lower()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def fixture_files(root: Path = FIXTURES) -> list[Path]:
    """Return every `.cho` and `.docx` file under `root`, skipping Word's `~$` lock files."""
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".cho", ".docx"}
        and not path.name.startswith("~$")
    )


def _definition_words(value: str) -> str:
    """Return the words of a chord definition's `value` that are not syntax.

    A chord name, a number (a fret or a finger), `x` or `N` (a muted string), a dash and a
    keyword of the definition (`base-fret`, `frets`, `fingers`) are dropped.
    """
    return " ".join(
        token
        for token in value.split()
        if not (
            is_chord_name(token)
            or token.isdigit()
            or token in {"x", "X", "N", "-"}
            or token.lower() in _DEFINITION_KEYWORDS
        )
    )


def _cho_texts(path: Path) -> Iterator[tuple[int, str, bool]]:
    """Yield `(line number, text, is structure)` for each text of a ChordPro file."""
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            yield number, line[1:], True
            continue
        directive = CHO_DIRECTIVE.fullmatch(line)
        if directive is not None:
            name, value = directive.group(1), directive.group(2)
            if value and name.lower() in _DEFINITION_DIRECTIVES:
                yield number, _definition_words(value), False
            elif value:
                annotations: list[str] = []
                text = replace_brackets(value, annotations)
                yield number, " ".join([text, *annotations]), True
            continue
        if line.startswith("{"):
            # Not one well-formed directive (two on a line, say): every word in it is checked.
            yield number, line, True
            continue
        annotations = []
        lyric = replace_brackets(line, annotations)
        yield number, lyric, False
        for annotation in annotations:
            yield number, annotation, True


def _docx_texts(path: Path) -> Iterator[tuple[int, str, bool]]:
    """Yield `(paragraph number, text, is structure)` for each non-chord paragraph."""
    for number, line in enumerate(docx_paragraphs(path), start=1):
        if not is_chord_line(line):
            yield number, line, True


def _is_allowed(word: str, lorem: frozenset[str], structure: bool) -> bool:
    """Return True when `word` is Lorem, or is structure standing in structure."""
    if word.lower() in lorem:
        return True
    if not structure:
        return False
    if word.lower() in EXEMPT_WORDS or word in _STRUCTURE_LETTERS:
        return True
    # A road map initial repeated: `CC` is the chorus twice, `BBB` the bridge three times.
    return len(set(word)) == 1 and word[0] in ROAD_MAP_INITIALS


def foreign_words(path: Path, lorem: frozenset[str]) -> list[tuple[int, str]]:
    """Return `(line number, word)` for each word in `path` that is neither Lorem nor structure.

    Raises `ValueError` for a file that is neither `.cho` nor `.docx`.
    """
    suffix = path.suffix.lower()
    if suffix == ".cho":
        texts = _cho_texts(path)
    elif suffix == ".docx":
        texts = _docx_texts(path)
    else:
        raise ValueError(f"{path.name}: only .cho and .docx fixtures are checked")
    found: list[tuple[int, str]] = []
    for number, text, structure in texts:
        kept = " ".join(token for token in text.split() if not BAR_OR_REPEAT.fullmatch(token))
        for word in _WORD.findall(kept.translate(APOSTROPHE_TABLE)):
            if not _is_allowed(word, lorem, structure):
                found.append((number, word))
    return found

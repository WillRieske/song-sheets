"""What a chart's file name says: its keys, a capo, and any variant note (spec section 4.5).

A chart is named ``<Song> - <keys><note>``: ``Lorem - #.docx`` (numbers), ``Lorem - G.docx``,
``Lorem - D,E.docx`` (a key change), ``Lorem - Bb (C capo 3).docx`` or
``Lorem - G (large print).docx``. Only the text after the last `` - `` is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePath

from songsheets.chords import ChordError, check_key, relative_major

_KEY = r"[A-G][#b]?m?"
_GROUPS = re.compile(r"(?:\([^()]*\)\s*)+")
_SEPARATOR = re.compile(r" [" + chr(0x2013) + chr(0x2014) + "] ")
_TAIL = re.compile(rf"(?P<keys>#|{_KEY}(?:,\s*{_KEY})*)(?=$|[\s(])(?P<rest>.*)")
_CAPO = re.compile(
    rf"(?:(?<!\w)(?P<shape>(?-i:{_KEY}))\s+)?capo\s*(?P<fret>\d+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ChartName:
    """The parts of a chart's file name.

    ``keys`` holds each key as written (``("D", "E")``, ``("Bm",)``), and for a capo name the
    key the chords may be written in as well (``("Bb", "C")`` for ``Bb (C capo 3)``). ``note``
    is the text after the keys, without its outer parentheses, or ``None``.
    """

    keys: tuple[str, ...]
    numbers: bool
    capo: int | None
    note: str | None

    @property
    def plain(self) -> bool:
        """Whether the name is just ``- #``, ``- <key>`` or ``- <key>,<key>``, with no note."""
        return self.note is None


def read_chart_name(file_name: str) -> ChartName | None:
    """Return what ``file_name`` says about the chart, or ``None`` when it names no key or ``#``.

    The file type is ignored, in any letter case.
    """
    stem = _SEPARATOR.sub(" - ", PurePath(file_name).stem)
    head, separator, tail = stem.rpartition(" - ")
    if not separator or not head:
        return None
    match = _TAIL.fullmatch(tail.strip())
    if match is None:
        return None
    rest = match["rest"].strip()
    if _GROUPS.fullmatch(rest) is not None:
        note = "; ".join(group.strip() for group in re.findall(r"\(([^()]*)\)", rest))
    else:
        note = rest
    numbers = match["keys"] == "#"
    keys: tuple[str, ...] = () if numbers else tuple(re.split(r",\s*", match["keys"]))
    capo = _CAPO.search(rest)
    if capo is not None and capo["shape"] and capo["shape"] not in keys:
        keys = (*keys, capo["shape"])
    return ChartName(
        keys=keys,
        numbers=numbers,
        capo=int(capo["fret"]) if capo is not None else None,
        note=note or None,
    )


def major_key(written: str) -> tuple[str, bool]:
    """Return the major key a written key stands for, and whether it was a minor key.

    ``Bm`` gives ``("D", True)``: a song source names the relative major (spec section 4.1).

    Raises:
        ChordError: ``written`` is not a key the ``chords`` module accepts.

    """
    if written.endswith("m") and len(written) > 1:
        return relative_major(written), True
    return check_key(written), False


def same_key(first: str, second: str) -> bool:
    """Return whether two written keys stand for the same major key.

    ``Bm`` and ``D`` do (a minor key stands for its relative major) and so do ``F#`` and ``Gb``.
    A key ``major_key`` refuses is compared as written.
    """
    try:
        majors = [major_key(first)[0], major_key(second)[0]]
    except ChordError:
        return first == second
    return len({"F#" if major == "Gb" else major for major in majors}) == 1


# A sharp or flat major key the house list spells another way (``G#`` is ``Ab``).
_RESPELLED = {
    "G#": "Ab",
    "D#": "Eb",
    "A#": "Bb",
    "C#": "Db",
    "Cb": "B",
    "E#": "F",
    "B#": "C",
    "Fb": "E",
}
_LARGE_PRINT = "large print"
_PARTIAL = ("chorus only", "short", "no bridge", "compact", "no key change")
_BEFORE_KEY = re.compile(r"\(([^()]*)\)\s*$")


def source_key(written: str) -> tuple[str, bool]:
    """Return the key a song source holds for a written key, and whether it was changed.

    A minor key gives its relative major (``Bm`` gives ``("D", True)``); a major key the
    house list spells another way is respelled (``G#`` gives ``("Ab", True)``).

    Raises:
        ChordError: ``written`` is not a key.

    """
    try:
        return major_key(written)
    except ChordError:
        if written not in _RESPELLED:
            raise
        return _RESPELLED[written], True


def variant_note(file_name: str, folder_name: str) -> str | None:
    """Return the note in parentheses just before a chart name's `` - <key>`` part.

    ``Lorem (blues) - G.docx`` in the folder ``Lorem`` gives ``blues``. Parentheses that are
    part of the folder's own name are no note (``Forever (Johnson) - G.docx`` in
    ``Forever (Johnson)``); the folder's name is compared without regard to letter case.
    """
    stem = _SEPARATOR.sub(" - ", PurePath(file_name).stem)
    head, separator, _ = stem.rpartition(" - ")
    if not separator or head.strip().casefold() == folder_name.strip().casefold():
        return None
    found = _BEFORE_KEY.search(head)
    return (found[1].strip() or None) if found else None


def _notes_of(file_name: str, folder_name: str) -> str:
    """Return the note after the key and the variant note before it, joined, in lower case."""
    name = read_chart_name(file_name)
    return " ".join(
        note for note in (name.note if name else None, variant_note(file_name, folder_name)) if note
    ).casefold()


def is_large_print(file_name: str, folder_name: str) -> bool:
    """Return whether a chart's name says it is large print (spec section 4.5).

    The words are looked for in the note after the key and in the variant note before it, in
    any letter case.
    """
    return _LARGE_PRINT in _notes_of(file_name, folder_name)


def passed_over(file_name: str, folder_name: str) -> str | None:
    """Return why the catalog conversion passes a chart over, or None (spec section 4.5).

    A large print chart would put its cut lines into the source; a partial chart lacks
    sections. The words are looked for in the note after the key and in the variant note
    before it, in any letter case.
    """
    if is_large_print(file_name, folder_name):
        return "a large print chart: its line cuts go into the source"
    notes = _notes_of(file_name, folder_name)
    if any(re.search(rf"\b{re.escape(word)}\b", notes) for word in _PARTIAL):
        return "a partial chart: the source lacks the sections it leaves out"
    return None


_FOLDER_LACKS = re.compile(r'[?:"/\\|<>*]')
_CURLY_APOSTROPHE = chr(0x2019)
_SMALL_WORDS = frozenset(
    {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to"}
)


def _letters_and_digits(text: str) -> str:
    """Return the letters and digits of ``text`` in lower case, with nothing else."""
    return "".join(char.casefold() for char in text if char.isalnum())


_APOSTROPHES = "'" + chr(0x2019) + chr(0x2018) + chr(0x2BC) + "`"


def _marks(text: str) -> int:
    """Return how many punctuation marks ``text`` holds, apostrophes of any kind not counted."""
    return sum(
        1 for char in text if not char.isalnum() and not char.isspace() and char not in _APOSTROPHES
    )


def _capital_small_words(text: str) -> int:
    """Return how many small words inside ``text`` start with a capital."""
    return sum(1 for word in text.split()[1:] if _is_capital_small(word))


def folder_spelling(song_name: str) -> str:
    """Return the song folder's name as a title: its straight apostrophe written curly."""
    return song_name.replace("'", _CURLY_APOSTROPHE)


def house_title(title: str, song_name: str) -> str:
    """Return the spelling of a title to keep: the folder's, or ``title`` as it is.

    The folder's spelling is a candidate only when its letters and digits agree with the title's
    (ignoring case, spaces and punctuation) and the title holds no character a folder name cannot
    (``? : " / \\ | < > *``). Folder names drop commas and parentheses the charts have, so the
    spelling with more punctuation marks (apostrophes not counted) wins; with the same count the
    folder wins only when it has fewer capital small words inside it.
    """
    if _FOLDER_LACKS.search(title) or _letters_and_digits(title) != _letters_and_digits(song_name):
        return title
    folder_marks, title_marks = _marks(song_name), _marks(title)
    if folder_marks != title_marks:
        return folder_spelling(song_name) if folder_marks > title_marks else title
    if _capital_small_words(song_name) < _capital_small_words(title):
        return folder_spelling(song_name)
    return title


def _is_capital_small(word: str) -> bool:
    """Return whether ``word``, punctuation around it ignored, is a small word with a capital."""
    core = re.sub(r"^\W+|\W+$", "", word)
    return bool(core) and core.casefold() in _SMALL_WORDS and core[0].isupper()


def capital_small_word(title: str) -> str | None:
    """Return the first small word inside ``title`` that starts with a capital, else ``None``.

    The first word of a title is a capital whatever it is, so it is not looked at. A title with
    no lowercase letter gives ``None``, and punctuation around a word is ignored.
    """
    if not any(char.islower() for char in title):
        return None
    for word in title.split()[1:]:
        if _is_capital_small(word):
            return re.sub(r"^\W+|\W+$", "", word)
    return None

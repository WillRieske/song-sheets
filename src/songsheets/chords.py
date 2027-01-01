"""Chord names: read them, convert between letters and numbers, and write them back.

A chord is written either in letters (``A7/C#``) or in Nashville numbers counted from the 1 of
a major key (``6m7``, ``b7add9``). Conversion keeps the written spelling: the scale degree comes
from the letter name and the sharp or flat from the difference in pitch, never from a table of
preferred notes, so ``A7/C#`` in C is ``6`` with ``7`` over ``#1`` and goes back to ``A7/C#``.
A song source's key is a major key: a song in a minor mode names its relative major. Only a
service line names a minor key, read by :func:`parse_key`.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from typing import assert_never

from songsheets.profile import ChordStyle

LETTERS = "CDEFGAB"
"""The seven letter names in scale order from C."""

KEYS: tuple[str, ...] = ("C", "Db", "D", "Eb", "E", "F", "F#", "Gb", "G", "Ab", "A", "Bb", "B")
"""The accepted key names: the 12 major keys, with F# and Gb both accepted."""

MINOR_KEYS: tuple[str, ...] = (
    "Cm",
    "C#m",
    "Dm",
    "D#m",
    "Ebm",
    "Em",
    "Fm",
    "F#m",
    "Gm",
    "G#m",
    "Am",
    "Bbm",
    "Bm",
)
"""The minor key names a service line accepts, with D#m and Ebm both accepted."""

QUALITIES: tuple[str, ...] = (
    "",
    "m",
    "2",
    "6",
    "69",
    "6#4",
    "7",
    "9",
    "11",
    "13",
    "m2",
    "m6",
    "m7",
    "m9",
    "m11",
    "maj",
    "maj7",
    "maj9",
    "sus",
    "sus2",
    "sus4",
    "7sus",
    "7sus4",
    "add",
    "add9",
    "m7b5",
    "dim",
    "dim7",
    "aug",
    "5",
    "add2",
    "add4",
    "add11",
    "madd9",
    "m13",
    "maj13",
    "7b9",
    "7#9",
    "9sus4",
)
"""Every quality a chord may have, in the form a ChordPro file writes it."""

NO_CHORD_NAME = "N.C."
"""The name written for a bar with no chord."""

_FLAT_SIGN = chr(0x266D)
_SHARP_SIGN = chr(0x266F)
_DEGREE_SIGN = chr(0xB0)
_NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
_SHIFT = {"": 0, "#": 1, "b": -1}
_ACCIDENTAL = {-1: "b", 0: "", 1: "#"}
_ALIASES = {
    _DEGREE_SIGN: "dim",
    _DEGREE_SIGN + "7": "dim7",
    "o": "dim",
    "o7": "dim7",
    "+": "aug",
    "6-9": "69",
}
_LETTER_NOTE = re.compile(r"[A-G][#b]?")
_LOOSE_MINOR = re.compile(r"([A-Ga-g][#b]?)\s*(?:m|mi|min|minor)")
"""A minor key as a hand types it: ``em``, ``Emin``, ``E minor``."""
_NUMBER_NOTE = re.compile(r"[#b]?[1-7]")
_LETTER_NAME = re.compile(r"(?P<root>[A-G][#b]?)(?P<quality>[^/]*)(?:/(?P<bass>[A-G][#b]?))?")
_NUMBER_NAME = re.compile(r"(?P<root>[#b]?[1-7])(?P<quality>[^/]*)(?:/(?P<bass>[#b]?[1-7]))?")


class ChordError(ValueError):
    """A chord name or key that cannot be read or converted; the message names it."""


@dataclass(frozen=True)
class Chord:
    """One chord, written in letters (``A7/C#``) or in numbers (``6m7``).

    Attributes:
        root: A letter note (``A``, ``C#``, ``Bb``) or a scale degree (``6``, ``#4``, ``b7``),
            with the accidental it was written with; ``N.C.`` for no chord.
        quality: One of :data:`QUALITIES`; digits here are never transposed.
        bass: The note after the slash, of the same kind as ``root``, or ``None``.

    """

    root: str
    quality: str = ""
    bass: str | None = None

    def __post_init__(self) -> None:
        """Reject a root, quality or bass that no chord name could give."""
        if self.is_no_chord:
            if self.quality or self.bass is not None:
                raise ChordError(f"{NO_CHORD_NAME} takes no quality or bass")
            return
        note = _NUMBER_NOTE if self.is_numbers else _LETTER_NOTE
        if note.fullmatch(self.root) is None:
            raise ChordError(f"{self.root!r} is not a chord root")
        if self.quality not in QUALITIES:
            raise ChordError(f"{self.quality!r} is not a chord quality")
        if self.bass is not None and note.fullmatch(self.bass) is None:
            raise ChordError(f"{self.bass!r} is not a bass for the root {self.root!r}")

    @property
    def is_numbers(self) -> bool:
        """Whether the chord is written in numbers rather than letters."""
        return self.root[-1:].isdigit()

    @property
    def is_no_chord(self) -> bool:
        """Whether this is the no-chord value ``N.C.``."""
        return self.root == NO_CHORD_NAME


NO_CHORD = Chord(NO_CHORD_NAME)
"""The no-chord value, read from and written as ``N.C.``."""


def parse_letters(name: str) -> Chord:
    """Read a letter chord such as ``A7/C#``, ``Bbmaj7`` or ``N.C.``.

    The degree sign and ``o`` are read as ``dim`` and ``+`` as ``aug``. A capital ``M`` alone
    is rejected rather than read as minor. ``6-9`` is read as ``69``.

    Raises:
        ChordError: The name is not a supported chord; the message names it.

    """
    return _parse(name, _LETTER_NAME, "letter")


def parse_numbers(name: str) -> Chord:
    """Read a numbers chord such as ``6m7``, ``1/3``, ``2/#4`` or ``b7add9``.

    A flat is ``b`` or the flat sign; it is stored as ``b``. ``6-9`` is read as ``69``.

    Raises:
        ChordError: The name is not a supported chord; the message names it.

    """
    return _parse(name, _NUMBER_NAME, "numbers")


def read_chord(text: str) -> Chord | None:
    """Read ``text`` as a chord, as letters first, then as numbers; None when it is neither."""
    for parse in (parse_letters, parse_numbers):
        try:
            return parse(text)
        except ChordError:
            continue
    return None


def _parse(name: str, pattern: re.Pattern[str], kind: str) -> Chord:
    """Read ``name`` with ``pattern`` and check its quality; ``kind`` goes in error messages."""
    if name == NO_CHORD_NAME:
        return NO_CHORD
    text = name.replace(_FLAT_SIGN, "b").replace(_SHARP_SIGN, "#")
    match = pattern.fullmatch(text)
    if match is None:
        raise ChordError(f"cannot read {name!r} as a {kind} chord")
    quality = _ALIASES.get(match["quality"], match["quality"])
    if quality == "M":
        raise ChordError(
            f"{name!r}: a capital M is not read as minor; write m for minor or maj for major"
        )
    if quality[:1] == "M" and quality[1:].isdigit():
        raise ChordError(
            f"{name!r}: a capital M is not read as minor; "
            f"write maj{quality[1:]} for a major chord with that number"
        )
    if quality not in QUALITIES:
        raise ChordError(f"{name!r} has a quality that is not supported: {quality!r}")
    return Chord(match["root"], quality, match["bass"])


def format_chord(chord: Chord) -> str:
    """Write ``chord`` as one plain name, as a ChordPro file holds it (``A7/C#``, ``6m7``)."""
    bass = "" if chord.bass is None else "/" + chord.bass
    return chord.root + chord.quality + bass


def check_key(key: str) -> str:
    """Return ``key`` when it is one of :data:`KEYS`.

    Raises:
        ChordError: ``key`` is a minor key (the message names the relative major to write
            instead), a major key under another spelling (``C#``: the message names ``Db``), or
            is not a key at all.

    """
    if key in KEYS:
        return key
    if _LETTER_NOTE.fullmatch(key) is not None:
        spelled = next(name for name in KEYS if _pitch(name) == _pitch(key))
        raise ChordError(f"{key!r} is spelled {spelled} here; use one of {', '.join(KEYS)}")
    tonic = key[:-1]
    if key.endswith("m") and _LETTER_NOTE.fullmatch(tonic) is not None:
        raise ChordError(
            f"{key!r} is a minor key; write its relative major {_relative_major(tonic)} instead"
        )
    raise ChordError(f"{key!r} is not a major key; use one of {', '.join(KEYS)}")


@dataclass(frozen=True)
class Key:
    """A key as a service line writes it.

    ``name`` is as written (``Em``); ``major`` is the major key a chart is built in (``G``,
    the relative major of a minor key, else the key itself); ``minor`` says which it is.
    """

    name: str
    major: str
    minor: bool


def parse_key(text: str) -> Key:
    """Read a service line's key: one of :data:`KEYS` or one of :data:`MINOR_KEYS`.

    Raises:
        ChordError: another spelling of a key (``C#``, ``Dbm``: the message names the spelling
            to use), or a word that is not a key.

    """
    if text in KEYS:
        return Key(text, text, minor=False)
    if text in MINOR_KEYS:
        return Key(text, relative_major(text), minor=True)
    tonic = text[:-1]
    if text.endswith("m") and _LETTER_NOTE.fullmatch(tonic) is not None:
        spelled = next(name for name in MINOR_KEYS if _pitch(name[:-1]) == _pitch(tonic))
        raise ChordError(f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}")
    if _LETTER_NOTE.fullmatch(text) is not None:
        # Always raises here: a letter note outside KEYS; the message names the spelling to use.
        check_key(text)
    cased = text[:1].upper() + text[1:].replace("M", "m")
    if cased != text and (cased in KEYS or cased in MINOR_KEYS):
        raise ChordError(f"{text!r} is spelled {cased} here")
    loose = _LOOSE_MINOR.fullmatch(text)
    if loose is not None:
        tonic = loose[1][0].upper() + loose[1][1:]
        spelled = tonic + "m" if tonic + "m" in MINOR_KEYS else _minor_on(_pitch(tonic))
        raise ChordError(f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}")
    raise ChordError(
        f"{text!r} is not a key; use a major key ({', '.join(KEYS)}) "
        f"or a minor one ({', '.join(MINOR_KEYS)})"
    )


def key_pitch(key: str) -> int:
    """Return the half steps above C of ``key``, one of :data:`KEYS`: ``C`` is 0, ``Bb`` is 10.

    Raises:
        ChordError: ``key`` is not one of :data:`KEYS` (see :func:`check_key`).

    """
    return _pitch(check_key(key))


def relative_major(key: str) -> str:
    """Return the relative major of a minor key such as ``Bm``, as one of :data:`KEYS` (``D``).

    Raises:
        ChordError: ``key`` is not a letter note followed by ``m``.

    """
    tonic = key[:-1]
    if not key.endswith("m") or _LETTER_NOTE.fullmatch(tonic) is None:
        raise ChordError(f"{key!r} is not a minor key")
    return _relative_major(tonic)


def _relative_major(tonic: str) -> str:
    """Name the major key a minor third above the minor ``tonic``, as one of :data:`KEYS`."""
    letter = LETTERS[(LETTERS.index(tonic[0]) + 2) % 7]
    pitch = (_pitch(tonic) + 3) % 12
    offset = _offset(pitch, _NATURAL[letter])
    if offset in _ACCIDENTAL and (spelled := letter + _ACCIDENTAL[offset]) in KEYS:
        return spelled
    return next(name for name in KEYS if _pitch(name) == pitch)


def relative_minor(key: str) -> str:
    """Return the relative minor of a major key such as ``E``, as one of MINOR_KEYS (``C#m``).

    The tonic is a minor third below, spelled on the letter two below the key's letter where
    :data:`MINOR_KEYS` has that spelling: ``F#`` gives ``D#m`` and ``Gb`` gives ``Ebm``.

    Raises:
        ChordError: ``key`` is not one of :data:`KEYS`.

    """
    pitch = (key_pitch(key) - 3) % 12
    letter = LETTERS[(LETTERS.index(key[0]) - 2) % 7]
    # Every KEYS member has a MINOR_KEYS spelling on the letter two below (F# -> D#m,
    # Gb -> Ebm), so this always finds one; a gap in MINOR_KEYS fails loudly here.
    return next(name for name in MINOR_KEYS if name[0] == letter and _pitch(name[:-1]) == pitch)


def _minor_on(pitch: int) -> str:
    """Return the first of :data:`MINOR_KEYS` whose tonic is ``pitch`` half steps above C."""
    return next(name for name in MINOR_KEYS if _pitch(name[:-1]) == pitch)


def parallel_minor(key: str) -> str:
    """Return the minor key on the tonic of the major ``key``: ``E`` gives ``Em``, ``Db`` ``C#m``.

    Raises:
        ChordError: ``key`` is not one of :data:`KEYS`.

    """
    pitch = key_pitch(key)  # validates: raises ChordError for a key not in KEYS
    if key + "m" in MINOR_KEYS:
        return key + "m"
    return _minor_on(pitch)


def to_numbers(chord: Chord, key: str) -> Chord:
    """Convert a letter chord to numbers in a major key, keeping its written spelling.

    The degree comes from the letter name, the sharp or flat from the pitch difference:
    ``A#`` in D is ``#5`` and ``Bb`` in D is ``b6``. ``N.C.`` is returned unchanged.

    Raises:
        ChordError: The key is not accepted, the chord is already numbers, or a note would
            need a double sharp or flat.

    """
    check_key(key)
    if chord.is_no_chord:
        return chord
    if chord.is_numbers:
        raise ChordError(f"{format_chord(chord)!r} is already in numbers")
    bass = None if chord.bass is None else _degree(chord.bass, key)
    return Chord(_degree(chord.root, key), chord.quality, bass)


def to_letters(chord: Chord, key: str) -> Chord:
    """Write a numbers chord in letters in a major key.

    A degree with an accidental keeps that accidental's direction: ``#4`` in G is ``C#`` and
    ``b7`` in C is ``Bb``. ``N.C.`` is returned unchanged.

    Raises:
        ChordError: The key is not accepted, the chord is already letters, or a note would
            need a double sharp or flat.

    """
    check_key(key)
    if chord.is_no_chord:
        return chord
    if not chord.is_numbers:
        raise ChordError(f"{format_chord(chord)!r} is already in letters")
    bass = None if chord.bass is None else _note(chord.bass, key)
    return Chord(_note(chord.root, key), chord.quality, bass)


def transpose(chord: Chord, from_key: str, to_key: str) -> Chord:
    """Move a letter chord from one major key to another through its numbers.

    Raises:
        ChordError: Either key is not accepted or a note would need a double sharp or flat.

    """
    return to_letters(to_numbers(chord, from_key), to_key)


def _pitch(note: str) -> int:
    """Return the semitones above C of a letter note such as ``C#`` or ``Bb``."""
    return (_NATURAL[note[0]] + _SHIFT[note[1:]]) % 12


def _offset(pitch: int, reference: int) -> int:
    """Return the signed semitones from ``reference`` to ``pitch``, from -6 to 5."""
    gap = pitch - reference
    # gremlin: pardon[equivalent] + 6 and - 6 differ by 12, so the % 12 below gives the same
    shifted = gap + 6
    return shifted % 12 - 6


def _degree(note: str, key: str) -> str:
    """Return the degree of letter ``note`` in ``key``, with the accidental its spelling needs."""
    step = (LETTERS.index(note[0]) - LETTERS.index(key[0])) % 7
    offset = _offset(_pitch(note), _pitch(key) + _MAJOR_STEPS[step])
    if offset not in _ACCIDENTAL:
        raise ChordError(f"{note} in {key} would need a double sharp or flat")
    return _ACCIDENTAL[offset] + str(step + 1)


def _note(degree: str, key: str) -> str:
    """Return the letter note of a scale ``degree`` such as ``#4`` in ``key``."""
    step = int(degree[-1]) - 1
    letter = LETTERS[(LETTERS.index(key[0]) + step) % 7]
    pitch = _pitch(key) + _MAJOR_STEPS[step] + _SHIFT[degree[:-1]]
    offset = _offset(pitch, _NATURAL[letter])
    if offset not in _ACCIDENTAL:
        raise ChordError(f"{degree} in {key} would need a double sharp or flat")
    return letter + _ACCIDENTAL[offset]


class Role(enum.Enum):
    """What one part of a typeset chord is (rules document 2.4)."""

    ROOT = "root"
    """The root's letter or number: ``A`` in ``Abmaj7``."""
    ROOT_ACCIDENTAL = "root accidental"
    """The root's sharp or flat: ``b`` in ``Abmaj7``."""
    MINOR = "minor"
    """The minor ``m``."""
    ALTERATION_WORD = "alteration word"
    """``sus``, ``maj``, ``add``, ``dim`` or ``aug``."""
    ALTERATION_NUMBER = "alteration number"
    """An alteration's digits, and a sharp or flat among them: ``7``, ``69``, ``7b9``, ``6#4``.

    ``6#4`` is one piece, its sharp kept inside it.
    """
    SLASH = "slash"
    """The slash before a bass."""
    BASS = "bass"
    """The bass's letter or number: ``B`` in ``G/B``."""
    BASS_ACCIDENTAL = "bass accidental"
    """The bass's sharp or flat: ``#`` in ``D/F#``."""
    NO_CHORD = "no chord"
    """``N.C.``"""


@dataclass(frozen=True)
class Piece:
    """One part of a typeset chord: its text and what it is, with no size or look.

    Attributes:
        text: The characters of the part.
        role: What the part is.
        symbol_font: Whether the part is the flat sign, drawn from the symbol font.
        set_apart: Whether the part is a root's accidental that would be read with the
            alteration after it (see ``typeset``); False for every other part.

    """

    text: str
    role: Role
    symbol_font: bool = False
    set_apart: bool = False


_SMALL_WORDS = ("sus", "maj", "add", "dim", "aug")
_QUALITY_TOKEN = re.compile("|".join([*_SMALL_WORDS, "m", "6#4", "[#b]", r"\d+"]))


def typeset(chord: Chord) -> tuple[Piece, ...]:
    """Split ``chord`` into its parts, each named by its role (one piece per part).

    The pieces hold no size and no superscript setting: :func:`piece_look` gives those from a
    sheet's chord style. A numbers chord's flat is the flat sign in the symbol font, a letter
    chord's flat a lowercase ``b`` (rules 2.4, item 0a). ``sus``, ``maj``, ``add``, ``dim`` and
    ``aug`` are alteration words; the digits after them, and any sharp or flat among the
    digits, are alteration numbers. A letter root's accidental is ``set_apart`` when it would
    be read together with the alteration after it (:func:`_is_set_apart`).
    """
    if chord.is_no_chord:
        return (Piece(chord.root, Role.NO_CHORD),)
    numbers = chord.is_numbers
    quality: list[Piece] = []
    for token in _QUALITY_TOKEN.findall(chord.quality):
        if token in _SMALL_WORDS:
            quality.append(Piece(token, Role.ALTERATION_WORD))
        elif token == "m":
            quality.append(Piece(token, Role.MINOR))
        elif token == "b" and numbers:
            quality.append(Piece(_FLAT_SIGN, Role.ALTERATION_NUMBER, symbol_font=True))
        else:
            quality.append(Piece(token, Role.ALTERATION_NUMBER))
    following = quality[0] if quality else None
    pieces = _note_pieces(chord.root, numbers, Role.ROOT, Role.ROOT_ACCIDENTAL, following)
    pieces.extend(quality)
    if chord.bass is not None:
        pieces.append(Piece("/", Role.SLASH))
        pieces.extend(_note_pieces(chord.bass, numbers, Role.BASS, Role.BASS_ACCIDENTAL, None))
    return tuple(pieces)


def _note_pieces(
    note: str, numbers: bool, base: Role, sign: Role, following: Piece | None
) -> list[Piece]:
    """Return a root's or bass's pieces: the accidental before a number, after a letter.

    ``following`` is the piece after a root (None for a bass, which is never set apart).
    """
    if numbers:
        accidental, digit = note[:-1], note[-1]
        before: list[Piece] = []
        if accidental:
            flat = accidental == "b"
            before = [Piece(_FLAT_SIGN if flat else accidental, sign, symbol_font=flat)]
        return [*before, Piece(digit, base)]
    accidental = note[1:]
    after: list[Piece] = []
    if accidental:
        after = [Piece(accidental, sign, set_apart=_is_set_apart(accidental, following))]
    return [Piece(note[0], base), *after]


def _is_set_apart(accidental: str, following: Piece | None) -> bool:
    """Whether a letter root's accidental would be read with the alteration after it (2.4).

    A flat is set apart before an alteration word or number (``Abmaj7``, ``Ab7``), not before
    the minor ``m`` or nothing. A sharp is set apart before a number that starts with ``4`` or
    ``9`` (``F#9`` reads as F with a sharp 9 without it), not before ``7``, ``11``, ``13`` or a
    word.
    """
    if following is None:
        return False
    if accidental == "b":
        return following.role in (Role.ALTERATION_WORD, Role.ALTERATION_NUMBER)
    return following.role is Role.ALTERATION_NUMBER and following.text[:1] in ("4", "9")


def piece_look(piece: Piece, style: ChordStyle) -> tuple[float, bool]:
    """Return the size in points of ``piece`` in ``style``, and whether it is superscript.

    The flat sign of a numbers chord before a root or bass number (``symbol_font``) stays on
    the line at the root or bass size, because it is too small to read as a superscript (rules
    2.4, item 0a); among an alteration's numbers it is superscript with them.
    """
    role = piece.role
    if role in (Role.ROOT, Role.SLASH, Role.NO_CHORD):
        return style.root_pt, False
    if role is Role.MINOR:
        return style.minor_pt, False
    if role is Role.BASS:
        return style.bass_pt, False
    if role is Role.ALTERATION_WORD:
        return style.word_pt, style.word_superscript
    if role is Role.ALTERATION_NUMBER:
        return style.number_pt, True
    if role is Role.ROOT_ACCIDENTAL:
        if piece.symbol_font:
            return style.root_pt, False
        return (style.set_apart_pt if piece.set_apart else style.root_accidental_pt), True
    if role is Role.BASS_ACCIDENTAL:
        if piece.symbol_font:
            return style.bass_pt, False
        return style.bass_accidental_pt, True
    assert_never(role)

"""Say where a chord may stand inside a word: only where a syllable can start (spec section 1).

There is no rule that a chord lands at the start of a word. A chord inside a word stays when
both pieces it makes can be sung; it is corrected only when one of them cannot be a syllable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_VOWELS = frozenset("aeiou")
_DIGRAPHS = frozenset({"ch", "gh", "ph", "qu", "sh", "th", "wh"})
_SUNG = re.compile(r"n't|sm|thm|v'n")
"""Last pieces with no vowel that are sung as a syllable (``couldn't``, ``prism``, ``heav'n``)."""


@dataclass(frozen=True)
class Fix:
    """Where a chord that stands on no syllable start may go.

    ``last`` is the index of the syllable start inside the word. ``next_word`` says the start
    of the next word (or the place past the line's last word) is a candidate too; the caller
    takes the nearer by measured width.
    """

    last: int
    next_word: bool


def _plain(char: str) -> str:
    """Return a character's lowercase base letter, a straight apostrophe for a curly one."""
    if char in "\u2019\u02bc":
        return "'"
    return unicodedata.normalize("NFD", char)[0].casefold()


def word_bounds(text: str, index: int) -> tuple[int, int]:
    """Return the start and end of the word at ``index``; a word ends at a space or a hyphen."""
    start, end = index, index
    while start > 0 and not text[start - 1].isspace() and text[start - 1] != "-":
        start -= 1
    while end < len(text) and not text[end].isspace() and text[end] != "-":
        end += 1
    return start, end


def _is_vowel(word: str, index: int) -> bool:
    """Return whether the letter at ``index`` of a plain word is a vowel (a digit is one)."""
    char = word[index]
    if char != "y":
        return char in _VOWELS or char.isdigit()
    letters = [i for i, letter in enumerate(word) if letter.isalpha()]
    return not (index == letters[0] and len(letters) > 1 and word[letters[1]] in _VOWELS)


def _runs(word: str) -> list[tuple[int, int]]:
    """Return the start and end of each run of vowels."""
    runs: list[tuple[int, int]] = []
    for index in range(len(word)):
        if not _is_vowel(word, index):
            continue
        if runs and runs[-1][1] == index:
            runs[-1] = (runs[-1][0], index + 1)
        else:
            runs.append((index, index + 1))
    return runs


def _strip_marks(piece: str) -> str:
    """Return ``piece`` without punctuation at either end, keeping a sung ``n't`` or ``v'n``."""
    marks = "".join({char for char in piece if not char.isalnum() and char != "'"})
    piece = piece.strip(marks)
    return piece if _SUNG.fullmatch(piece) else piece.strip("'")


def _ends_word(word: str, cut: int) -> bool:
    """Return whether the piece from ``cut`` on can be sung as a syllable."""
    piece = _strip_marks(word[cut:])
    if not any(char.isalnum() for char in piece):
        return False
    if _SUNG.fullmatch(piece):
        return True
    if piece == "e" or (piece == "y" and word[word.index("y", cut) - 1] in _VOWELS):
        return False
    return any(_is_vowel(word, index) for index in range(cut, len(word)))


def _first_letter(word: str) -> int:
    """Return the index of the first letter or digit, or 0 for a word with none."""
    return next((index for index, char in enumerate(word) if char.isalnum()), 0)


def _last_syllable(word: str) -> int:
    """Return the index where the word's last syllable starts."""
    runs = _runs(word)
    letters = len(word.rstrip("".join({char for char in word if not char.isalnum()})))
    if len(runs) > 1 and runs[-1] == (letters - 1, letters) and word[letters - 1] == "e":
        runs.pop()
    if len(runs) < 2:
        return _first_letter(word)
    start = runs[-1][0]
    if not word[start - 1].isalpha():
        return start
    return start - 2 if word[start - 2 : start] in _DIGRAPHS else start - 1


def corrected(text: str, index: int) -> Fix | None:
    """Return where a chord at ``index`` of a typed lyric may go, or None when it stays.

    ``index`` is a character that is not a space.
    """
    if text[index] == "-":
        after = index + 1
        while after < len(text) and (text[after].isspace() or text[after] == "-"):
            after += 1
        return Fix(after, False) if after < len(text) else None
    start, end = word_bounds(text, index)
    word = "".join(_plain(char) for char in text[start:end])
    cut = index - start
    first = _first_letter(word)
    if cut <= first:
        return None
    if not any(_is_vowel(word, place) for place in range(cut)):
        return Fix(start + first, False)
    if _ends_word(word, cut):
        return None
    return Fix(start + _last_syllable(word), True)

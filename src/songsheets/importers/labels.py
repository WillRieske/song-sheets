"""Section labels: which kind of section a label names, and its house spelling (spec 4.1).

The kind comes from the label's first word, ignoring case, digits, a trailing ``*`` and
anything in parentheses: ``Chorus...`` and ``Refrain...`` are a chorus, ``Bridge...`` a
bridge, ``Reading`` a reading, and everything else a verse-kind section. A known first word is
written in the rules document's spelling (``verse 1`` is ``Verse 1``, ``Prechorus`` is
``Pre-Chorus``, ``End:`` is ``Ending``); the number, ``*`` and note after it are kept.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from songsheets.chordpro import SectionKind
from songsheets.profile import LABELS


# The rules document's spellings, keyed by the first word with case and hyphens ignored.
def _squashed(word: str) -> str:
    """Return a word's lowercase letters only: the key of the spellings table."""
    return re.sub(r"[^a-z]", "", word.casefold())


_SPELLINGS: dict[str, str] = {_squashed(label): label.rstrip(" 0123456789") for label in LABELS}
_SPELLINGS["end"] = "Ending"
_KINDS = {
    "Chorus": SectionKind.CHORUS,
    "Refrain": SectionKind.CHORUS,
    "Bridge": SectionKind.BRIDGE,
    "Reading": SectionKind.READING,
}
_FIRST_WORD = re.compile(r"(?P<word>pre[- ]?chorus|[a-z]+)(?P<rest>.*)", re.IGNORECASE | re.DOTALL)
_LOOSE_LABEL = re.compile(
    r"(?P<word>pre[- ]?chorus|[a-z]+)\s*\d*\*?(?:\s*\([^)]*\))?:?", re.IGNORECASE
)


@dataclass(frozen=True)
class Label:
    """A section label as the song source writes it.

    ``known`` says the first word is one of the rules document's labels. ``changed`` says the
    label is spelled differently from the chart.
    """

    text: str
    kind: SectionKind
    known: bool
    changed: bool


def _spelling(word: str) -> str | None:
    """Return the house spelling of a label's first word, or ``None`` for an unknown word."""
    return _SPELLINGS.get(_squashed(word))


def read_label(written: str) -> Label:
    """Return the label a chart's label text stands for.

    ``written`` is the label alone, with any cue already split off. A trailing colon is
    dropped (``End:``). A number written straight after a known word gets a space
    (``Verse1`` is ``Verse 1``).
    """
    text = written.strip().removesuffix(":").rstrip()
    match = _FIRST_WORD.match(text)
    spelled = _spelling(match["word"]) if match is not None else None
    if match is None or spelled is None:
        return Label(
            text=text, kind=SectionKind.VERSE, known=False, changed=text != written.strip()
        )
    rest = match["rest"]
    if rest[:1].isdigit():
        rest = " " + rest
    label = spelled + rest
    return Label(
        text=label,
        kind=_KINDS.get(spelled, SectionKind.VERSE),
        known=True,
        changed=label != written.strip(),
    )


_HOUSE_LABEL = re.compile(r"(?P<word>pre[- ]?chorus|[a-z]+)\s?\d*\*?", re.IGNORECASE)


def is_house_label(text: str) -> bool:
    """Return whether ``text`` is a house label alone: a known word, a number and a ``*`` at most.

    A label with more words after a known first word is not one, so a line of the song's words
    that starts with a label word is not mistaken for a label.
    """
    match = _HOUSE_LABEL.fullmatch(text.strip())
    return match is not None and _spelling(match["word"]) is not None


def looks_like_label(text: str) -> bool:
    """Return whether a line of a loosely formatted chart is a label line.

    It is when it starts with a known label word, optionally numbered, starred, with a note in
    parentheses or a colon, and anything after that is set off by two or more spaces (a cue).
    """
    label, _ = split_cue(text)
    match = _LOOSE_LABEL.fullmatch(label)
    return match is not None and _spelling(match["word"]) is not None


def split_cue(text: str) -> tuple[str, str]:
    """Split a label line at its first run of two or more spaces: (label, cue)."""
    parts = re.split(r"\s{2,}", text.strip(), maxsplit=1)
    return parts[0], parts[1].strip() if len(parts) > 1 else ""

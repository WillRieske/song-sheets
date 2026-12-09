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

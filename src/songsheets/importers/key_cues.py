"""Find a key-change cue in a label's cue or a note, as a key or as a distance (spec section 2).

A cue starts with ``modulate`` (or ``mod.``, ``mod``) and goes on with ``to <key>`` or with a
distance: an optional ``up`` or ``down`` (up when missing), then ``a``, ``one`` or a number, an
optional ``half`` or ``whole``, and ``step`` or ``steps``. A step with neither word is a whole
step. ``modulate`` alone and ``key change`` are cues that name neither.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from songsheets.chords import KEYS, key_pitch

_KEY = r"(?P<key>(?-i:[A-G][#b\u266d\u266f]?m?))(?![\w#\u266d\u266f])"
_DISTANCE = (
    r"(?:(?P<way>up|down)\s+)?(?P<count>an?|one|\d+)\s+(?:(?P<size>half|whole)[\s-]+)?steps?\b"
)
_CUE = re.compile(
    rf"[;,]?\s*(?:\bmodulate\b|\bmod\b\.?)\s+(?:to\s+{_KEY}|{_DISTANCE})\s*[;,]?", re.IGNORECASE
)
_BARE = re.compile(r"\bmodulate\b|\bkey\s+change\b", re.IGNORECASE)
_WORD_COUNTS = {"a": 1, "an": 1, "one": 1}


@dataclass(frozen=True)
class KeyCue:
    """A key-change cue found in a text.

    ``start`` and ``end`` span the cue and the ``;`` or ``,`` around it. ``key`` is the key a
    ``to <key>`` cue names, as written; ``half_steps`` is the signed distance of a distance
    cue. A cue that names neither has both ``None``.
    """

    start: int
    end: int
    key: str | None
    half_steps: int | None


def find_key_cue(text: str) -> KeyCue | None:
    """Return the first key-change cue in ``text``, or ``None`` when it holds none."""
    found = _CUE.search(text)
    if found is None:
        bare = _BARE.search(text)
        return None if bare is None else KeyCue(bare.start(), bare.end(), None, None)
    if found["key"] is not None:
        return KeyCue(found.start(), found.end(), found["key"], None)
    count = _WORD_COUNTS.get(found["count"].lower()) or int(found["count"])
    whole = (found["size"] or "whole").lower() == "whole"
    half_steps = count * (2 if whole else 1)
    if (found["way"] or "up").lower() == "down":
        half_steps = -half_steps
    return KeyCue(found.start(), found.end(), None, half_steps)


def key_moved(key: str, half_steps: int) -> str:
    """Return the key ``half_steps`` above ``key`` (below when negative), spelled as in KEYS.

    Raises:
        ChordError: ``key`` is not one of :data:`songsheets.chords.KEYS`.

    """
    pitch = (key_pitch(key) + half_steps) % 12
    return next(name for name in KEYS if key_pitch(name) == pitch)

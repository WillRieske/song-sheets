"""A song's chart as it prints inside a combined chords file (rules document 3A items 6-6b).

The chart is built from a song source (``packet_chart``) or taken from an existing chart
(``pasted_chart``).
"""

from __future__ import annotations

import re
from dataclasses import replace

from songsheets.check import is_public_domain_line
from songsheets.chordpro import Song
from songsheets.compose.chart import _chart
from songsheets.compose.model import Built, ComposeError, PacketOptions
from songsheets.docx_io import Document, Line, Run
from songsheets.profile import PACKET, SheetProfile

_LICENSE = re.compile(r"[;,|\-\u2013\u2014]?\s*CCLI License\b.*$", re.IGNORECASE)
"""The license number of a CCLI line, with the one separator (``;``, ``,``, ``|`` or a dash)
that may stand in front of it. A period is not one: it may end an abbreviation."""


def packet_chart(
    song: Song,
    keys: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
    minor: tuple[bool, ...] = (),
    sheet: SheetProfile = PACKET,
) -> Built:
    """Build the keyed chart of ``song`` for a combined chords file.

    It is the keyed chart at the packet's sizes, with the hymnal number after the title (the
    number may have the hymnal's acronym in front: ``hymnal="GS 517"``),
    ``cues`` (a capo cue, a note) on the road map line, and a CCLI line that stops before
    the license number, which a combined file prints in its footer. A song that changes key
    is built as one paragraph, with no column break between the keys: where a song starts
    is the combined file's business.

    ``minor`` (one flag per key, or none) prints a key-change cue in minor form:
    ``modulate to F#m``.

    Raises:
        ComposeError: as :func:`songsheets.compose.keyed_chart`, a hymnal number that is
            not a whole number, or ``minor`` flags that are not one per key.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"key {','.join(keys)}: give one key, or two for a song that changes key"
        )
    if minor and len(minor) != len(keys):
        raise ComposeError(f"key {','.join(keys)}: give one minor flag per key")
    return _chart(song, keys, skip, False, sheet, PacketOptions(hymnal, cues, minor), "key")


def _without_license(line: Line) -> Line | None:
    """Return ``line`` cut before its license number, or None when it has none."""
    text = "".join(run.text for run in line.runs)
    found = _LICENSE.search(text)
    if found is None:
        return None
    keep = len(text[: found.start()].rstrip())
    runs: list[Run] = []
    for run in line.runs:
        if keep <= 0:
            break
        runs.append(replace(run, text=run.text[:keep]))
        keep -= len(run.text)
    return replace(line, runs=tuple(runs))


def pasted_chart(document: Document, name: str) -> Built:
    """Return an existing chart ready for a combined chords file: its license number removed.

    The last line with text is the chart's CCLI line. It is cut before ``CCLI License``,
    with any ``;``, ``,``, ``|`` or dash just before it removed too, because a combined file
    prints the license in its footer. Every other line is kept as it is, and so are the
    paragraphs' attributes, the page setup and the footer: the caller owns the first
    paragraph's column break and the page setup. A last line that held only the license is
    dropped. A last line with no license number is noted, unless it is a public domain song's,
    which has none (rules 1.5 item 5). ``name`` is the chart's file name, for the note and the
    error.

    Raises:
        ComposeError: The chart has no line with text.

    """
    places = [
        (p, n)
        for p, paragraph in enumerate(document.paragraphs)
        for n, line in enumerate(paragraph.lines)
        if any(run.text.strip() for run in line.runs)
    ]
    if not places:
        raise ComposeError(f"{name} has no text, so there is no chart to paste")
    p, n = places[-1]
    cut = _without_license(document.paragraphs[p].lines[n])
    if cut is None:
        text = "".join(run.text for run in document.paragraphs[p].lines[n].runs)
        if is_public_domain_line(text):
            return Built(document, ())
        note = f"{name}: no license number on its last line; pasted as it is"
        return Built(document, (note,))
    lines = list(document.paragraphs[p].lines)
    if cut.runs:
        lines[n] = cut
    else:
        del lines[n]
    paragraphs = list(document.paragraphs)
    paragraphs[p] = replace(paragraphs[p], lines=tuple(lines))
    return Built(replace(document, paragraphs=tuple(paragraphs)), ())

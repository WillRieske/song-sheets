"""A song's chart as it prints inside a combined chords file (rules document 3A items 6-6b)."""

from __future__ import annotations

import re
from dataclasses import replace

from songsheets.chordpro import Song
from songsheets.compose.chart import _chart
from songsheets.compose.model import Built, ComposeError, PacketOptions
from songsheets.docx_io import Document, Line, Run
from songsheets.profile import PACKET, SheetProfile


def packet_chart(
    song: Song,
    keys: tuple[str, ...],
    *,
    skip: tuple[str, ...] = (),
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
    sheet: SheetProfile = PACKET,
) -> Built:
    """Build the keyed chart of ``song`` for a combined chords file.

    It is the keyed chart at the packet's sizes, with the hymnal number after the title,
    ``cues`` (a capo cue, a note) on the road map line, and a CCLI line that stops before
    the license number, which a combined file prints in its footer. A song that changes key
    is built as one paragraph, with no column break between the keys: where a song starts
    is the combined file's business.

    Raises:
        ComposeError: as :func:`songsheets.compose.keyed_chart`, or a hymnal number that is
            not a whole number.

    """
    if len(keys) not in (1, 2):
        raise ComposeError(
            f"key {','.join(keys)}: give one key, or two for a song that changes key"
        )
    return _chart(song, keys, skip, False, sheet, PacketOptions(hymnal, cues))


_LICENSE = re.compile(r"[;,]?\s*CCLI License\b.*$", re.IGNORECASE)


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
    with any ``;`` or ``,`` left in front, because a combined file prints the license in its
    footer. Every other line is kept as it is, and so are the paragraphs' attributes, the page
    setup and the footer: the caller owns the first paragraph's column break and the page
    setup. A last line that held only the license is dropped. ``name`` is the chart's file
    name, for the note and the error.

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

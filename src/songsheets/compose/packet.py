"""A song's chart as it prints inside a combined chords file (rules document 3A items 6-6b)."""

from __future__ import annotations

from songsheets.chordpro import Song
from songsheets.compose.chart import _chart
from songsheets.compose.model import Built, ComposeError, PacketOptions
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

"""Build house-format Word sheets from a song source (spec section 4.2, ``compose``).

Every builder takes a ``chordpro.Song`` and returns a :class:`Built`: a ``docx_io.Document``
and the notes the build reports. Nothing here reads or writes a file; the caller saves
``docx_io.to_bytes(built.document)`` safely. Built here: the numbers chart, the keyed chart
(a key change included), the slide lyrics sheet, the congregation lyrics sheet, a song's chart
for a combined chords file (``packet_chart``, or ``pasted_chart`` for an existing chart), and
the combined chords file (``combined_chords``) and combined lyrics file (``combined_lyrics``).
It also says what a source can build: ``has_chords``, ``has_words``, ``source_keys`` and
``chart_keys`` (the keys a keyed chart is named after). ``in_one_key`` and
``with_repeated_chorus`` arrange a song before a chart is built.
Not here yet: large print and cutting lines wider than the column.
"""

from songsheets.compose.arrange import (
    Arranged,
    OneKey,
    chart_notes,
    in_one_key,
    in_source_names,
    join_notes,
    names_in_one_key,
    one_key_for_chart,
    repeated_for_chart,
    with_repeated_chorus,
)
from songsheets.compose.chart import chart_keys, keyed_chart, numbers_chart, source_keys
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    combined_chords,
    combined_lyrics,
    license_footer,
    long_date,
    lyrics_block,
)
from songsheets.compose.header import ccli_line
from songsheets.compose.lyrics import congregation_lyrics, slide_lyrics
from songsheets.compose.model import (
    Built,
    ComposeError,
    FolderChart,
    PacketOptions,
    is_layout_note,
)
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.compose.sections import has_chords, has_words, section_names

__all__ = [
    "Arranged",
    "Built",
    "ComposeError",
    "FolderChart",
    "OneKey",
    "PacketOptions",
    "SectionPart",
    "SongPart",
    "ccli_line",
    "chart_keys",
    "chart_notes",
    "combined_chords",
    "combined_lyrics",
    "congregation_lyrics",
    "has_chords",
    "has_words",
    "in_one_key",
    "in_source_names",
    "is_layout_note",
    "join_notes",
    "keyed_chart",
    "license_footer",
    "long_date",
    "lyrics_block",
    "names_in_one_key",
    "numbers_chart",
    "one_key_for_chart",
    "packet_chart",
    "pasted_chart",
    "repeated_for_chart",
    "section_names",
    "slide_lyrics",
    "source_keys",
    "with_repeated_chorus",
]

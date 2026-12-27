"""Build house-format Word sheets from a song source (spec section 4.2, ``compose``).

Every builder takes a ``chordpro.Song`` and returns a :class:`Built`: a ``docx_io.Document``
and the notes the build reports. Nothing here reads or writes a file; the caller saves
``docx_io.to_bytes(built.document)`` safely. Built here: the numbers chart, the keyed chart
(a key change included), the slide lyrics sheet, the congregation lyrics sheet, a song's chart
for a combined chords file (``packet_chart``, or ``pasted_chart`` for an existing chart), and
the combined chords file (``combined_chords``) and combined lyrics file (``combined_lyrics``).
It also says what a source can build: ``has_chords``, ``has_words``, ``source_keys`` and
``chart_keys`` (the keys a keyed chart is named after). A song is arranged before a chart is
built: ``one_key_for_chart`` (``--no-key-change``) and ``repeated_for_chart``
(``--repeat-chorus``) each give back the song to chart, and ``chart_notes`` puts the notes of
that chart back in the source's names. ``large_print_copy`` makes the large print copy of a finished
combined chords file, cutting the lines that are too wide. ``join_notes`` and
``joined_sections`` are the join of a verse that changes key half way, which the lyrics sheets
make too.
``keyed_chart`` and ``numbers_chart`` take ``large_print=True`` to lay the chart out at the large
print sizes.
"""

from songsheets.compose.arrange import (
    Arranged,
    OneKey,
    chart_notes,
    one_key_for_chart,
    repeated_for_chart,
)
from songsheets.compose.chart import chart_keys, keyed_chart, numbers_chart
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    chords_outline,
    combined_chords,
    combined_lyrics,
    license_footer,
    long_date,
    lyrics_block,
    lyrics_outline,
)
from songsheets.compose.header import ccli_line
from songsheets.compose.join import join_notes, joined_sections
from songsheets.compose.large_print import (
    ColumnBreak,
    Layout,
    LayoutError,
    Spot,
    large_print_copy,
    large_print_outline,
)
from songsheets.compose.lyrics import congregation_lyrics, slide_lyrics
from songsheets.compose.model import (
    BlockKind,
    Built,
    ComposeError,
    FolderChart,
    Outline,
    OutlineBlock,
    PacketOptions,
    is_layout_note,
)
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.compose.sections import has_chords, has_words, section_names, source_keys
from songsheets.compose.text import is_large_print, label_of

__all__ = [
    "Arranged",
    "BlockKind",
    "Built",
    "ColumnBreak",
    "ComposeError",
    "FolderChart",
    "Layout",
    "LayoutError",
    "OneKey",
    "Outline",
    "OutlineBlock",
    "PacketOptions",
    "SectionPart",
    "SongPart",
    "Spot",
    "ccli_line",
    "chart_keys",
    "chart_notes",
    "chords_outline",
    "combined_chords",
    "combined_lyrics",
    "congregation_lyrics",
    "has_chords",
    "has_words",
    "is_large_print",
    "is_layout_note",
    "join_notes",
    "joined_sections",
    "keyed_chart",
    "label_of",
    "large_print_copy",
    "large_print_outline",
    "license_footer",
    "long_date",
    "lyrics_block",
    "lyrics_outline",
    "numbers_chart",
    "one_key_for_chart",
    "packet_chart",
    "pasted_chart",
    "repeated_for_chart",
    "section_names",
    "slide_lyrics",
    "source_keys",
]

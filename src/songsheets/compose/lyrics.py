"""The slide lyrics sheet and the congregation lyrics sheet (rules document section 3)."""

from songsheets.chordpro import LineKind, Song
from songsheets.compose.header import closing_lines, missing_notes, page_setup, title_lines
from songsheets.compose.join import join_notes, joined_for_lyrics
from songsheets.compose.model import Built, ComposeError, FolderChart
from songsheets.compose.roadmap import (
    Block,
    Marker,
    congregation_order,
    doubled_note,
    named_groups,
    slide_order,
)
from songsheets.compose.sections import (
    dropped_notes,
    lyric_words,
    section_names,
    sections,
    skipped_sections,
)
from songsheets.compose.text import check_text, is_blank, line_of, spacer
from songsheets.docx_io import Document, Line, Paragraph, Run
from songsheets.profile import CONGREGATION_LYRICS, SLIDE_LYRICS, SheetProfile

_SLIDE_DEFAULT_SIZE = 12.0
"""The slide sheet's default text size, as in the Template sample."""

_CONGREGATION_DEFAULT_SIZE = 11.0
"""The congregation sheet's default text size: Word's Normal, as in the Template sample."""

_CONGREGATION_SPACING = (160, 259)
"""Word's default Normal spacing, 8 pt after and 1.08 lines, which the congregation sheet keeps
(rules 3.2), as twentieths of a point and 240ths of a line."""


def slide_lyrics(
    song: Song,
    *,
    skip: tuple[str, ...] = (),
    folder_charts: tuple[FolderChart, ...] = (),
    with_license: bool = True,
) -> Built:
    """Build the slide lyrics sheet: words in road map order, cut into slides (rules 3.1).

    Choruses are bold; a section sung again is a repeat marker. ``skip`` drops a section only
    when every copy of it is named. ``folder_charts`` lists the folder's chord charts, most
    recently saved first, for the message when a road map token's section is only there.
    A combined file passes ``with_license=False``: its license number is in the page footer
    (rules 1.5 item 4).

    A verse written in two parts, the second under a new ``{key}``, is printed as one, with a
    note (:func:`~songsheets.compose.join.join_notes`); a verse the road map never names has
    no slide, and only that is noted. A skip that leaves a chorus twice running in the road
    map is noted too (:func:`~songsheets.compose.roadmap.doubled_note`).

    Raises:
        ComposeError: no title, a ``skip`` name that matches nothing, two sections with one
            label and different words, a road map token that names no section, no words, or a
            character a Word file cannot hold.

    """
    sheet = SLIDE_LYRICS
    skipped = skipped_sections(song, skip)
    _check_words(song, skipped)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    notes.extend(join_notes(song, skipped, named=named_groups(song, skipped)))
    song, skipped = joined_for_lyrics(song, skipped)
    doubled = doubled_note(song, skipped)
    if doubled is not None:
        notes.append(doubled)
    items = slide_order(song, skipped, folder_charts, notes)
    lines = title_lines(song, sheet, authors_break_italic=True)
    lines.append(spacer(sheet))
    for item in items:
        if isinstance(item, Marker):
            _add_marker(lines, item, sheet)
        else:
            _add_block(lines, item, sheet)
    return _built(
        lines, song, sheet, notes, (0, 240), _SLIDE_DEFAULT_SIZE, with_license=with_license
    )


def congregation_lyrics(
    song: Song,
    *,
    skip: tuple[str, ...] = (),
    folder_charts: tuple[FolderChart, ...] = (),
) -> Built:
    """Build the congregation lyrics sheet: each section with words once (rules 3.2).

    In the order each is first sung, with no bold (the chorus is set like a verse, rules 3.2
    rule 2), no slides and no repeat markers. A verse written in two parts is printed as one,
    with a note (:func:`~songsheets.compose.join.join_notes`).

    Raises:
        ComposeError: as :func:`slide_lyrics`.

    """
    sheet = CONGREGATION_LYRICS
    skipped = skipped_sections(song, skip)
    _check_words(song, skipped)
    notes = missing_notes(song)
    notes.extend(dropped_notes(song, skipped))
    notes.extend(join_notes(song, skipped))
    song, skipped = joined_for_lyrics(song, skipped)
    blocks = congregation_order(song, skipped, folder_charts, notes)
    lines = title_lines(song, sheet, authors_break_italic=False)
    lines.append(spacer(sheet))
    for block in blocks:
        _add_block(lines, block, sheet)
    return _built(lines, song, sheet, notes, _CONGREGATION_SPACING, _CONGREGATION_DEFAULT_SIZE)


def _check_words(song: Song, skipped: frozenset[int]) -> None:
    """Refuse a kept section whose words hold a character a Word file cannot hold.

    Raises:
        ComposeError: naming the section and the line (``Verse 1, line 3``), never its words.

    """
    names = section_names(song)
    for index, section in enumerate(sections(song)):
        if index in skipped:
            continue
        for number, line in enumerate(section.lines, start=1):
            if line.kind is LineKind.LYRIC:
                check_text(lyric_words(line), f"{names[index]}, line {number}")


def _add_block(lines: list[Line], block: Block, sheet: SheetProfile) -> None:
    """Add a block's lines at the body size, bold for a chorus, then a spacer."""
    body = sheet.body_pt
    for text in block.lines:
        lines.append(line_of([Run(text, body, bold=block.bold)], body, break_bold=block.bold))
    lines.append(spacer(sheet))


def _add_marker(lines: list[Line], marker: Marker, sheet: SheetProfile) -> None:
    """Add a repeat marker directly under the slide before it, then a spacer (rules 3.1, 5)."""
    if sheet.repeat_marker_pt is None or sheet.repeat_marker_break_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no repeat marker sizes")
    # The title lines, each block and each marker are followed by a spacer, so `lines` always
    # ends in a blank line here and `or` would do the same as `and`.
    # gremlin: pardon[equivalent] lines is never empty: the title and every block end in a spacer
    if lines and is_blank(lines[-1]):
        lines.pop()
    lines.append(
        line_of([Run(marker.text, sheet.repeat_marker_pt, bold=True)], sheet.repeat_marker_break_pt)
    )
    lines.append(spacer(sheet))


def _built(
    lines: list[Line],
    song: Song,
    sheet: SheetProfile,
    notes: list[str],
    spacing: tuple[int, int],
    default_size: float,
    *,
    with_license: bool = True,
) -> Built:
    """Close the sheet with its CCLI line and wrap it as one paragraph."""
    paragraph = Paragraph(
        tuple(closing_lines(lines, song, sheet, with_license=with_license)),
        spacing_after=spacing[0],
        line_spacing=spacing[1],
    )
    document = Document((paragraph,), page_setup(sheet), default_size=default_size)
    return Built(document, tuple(notes))

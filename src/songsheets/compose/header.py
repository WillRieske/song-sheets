"""The lines every sheet shares: title, authors, road map line, CCLI line (rules 1.5, 2.1, 2.2)."""

import re

from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError
from songsheets.compose.text import check_text, is_blank, line_of, present, spacer
from songsheets.docx_io import Line, PageSetup, Run
from songsheets.profile import SheetProfile, ccli_license

_TEMPO_GAP = "    "
"""Four spaces before the tempo (rules 2.2, item 2)."""

_KEY_GAP = "       "
"""Seven spaces before ``Key:`` on a numbers chart (rules 2.2, item 3)."""

_COPYRIGHT_SIGN = chr(0xA9)
"""The copyright sign, written as a code point so the source file stays plain ASCII."""

_BPM = re.compile(r"\bbpm\b", re.IGNORECASE)
"""The word ``bpm`` in a tempo, in any capitals."""


def page_setup(sheet: SheetProfile) -> PageSetup:
    """Return the page size, margins and columns of ``sheet`` (rules 1.1)."""
    return PageSetup(
        page_width=sheet.page_width,
        page_height=sheet.page_height,
        margin_top=sheet.margin_top,
        margin_bottom=sheet.margin_bottom,
        margin_left=sheet.margin_left,
        margin_right=sheet.margin_right,
        columns=sheet.columns,
        column_gap=sheet.column_gap,
    )


def ccli_line(song: Song, *, with_license: bool = True) -> str | None:
    """Return the CCLI line, or None when the source has neither CCLI number nor copyright.

    ``CCLI Song # <ccli> © <copyright> CCLI License # <license>``, with only the parts the
    source has (spec section 4.1). ``with_license=False`` stops before ``CCLI License #``, as a
    combined file prints it (rules 1.5, item 4).

    Raises:
        ComposeError: the license number is wanted and not set (see ``profile.ccli_license``), or
            a part holds a character a Word file cannot hold.

    """
    parts: list[str] = []
    if (ccli := present(song.ccli)) is not None:
        check_text(ccli, "{meta: ccli}")
        parts.append(f"CCLI Song # {ccli}")
    if (copyright_text := present(song.copyright)) is not None:
        check_text(copyright_text, "{copyright}")
        parts.append(f"{_COPYRIGHT_SIGN} {copyright_text}")
    if not parts:
        return None
    if with_license:
        try:
            parts.append(f"CCLI License # {ccli_license()}")
        except ValueError as error:
            raise ComposeError(str(error)) from error
    return " ".join(parts)


def missing_notes(song: Song) -> list[str]:
    """Return a note for each part of the header and CCLI line the source lacks (D10)."""
    notes: list[str] = []
    ccli, copyright_text = present(song.ccli), present(song.copyright)
    if present(song.composer) is None:
        notes.append("no {composer}: the authors line is left out")
    if ccli is None and copyright_text is None:
        notes.append("no {meta: ccli} and no {copyright}: the CCLI line is left out")
    elif ccli is None:
        notes.append("no {meta: ccli}: the CCLI line has no song number")
    elif copyright_text is None:
        notes.append("no {copyright}: the CCLI line has no copyright")
    return notes


def title_lines(song: Song, sheet: SheetProfile, *, authors_break_italic: bool) -> list[Line]:
    """Return the title line and, when the source has a composer, the authors line.

    Raises:
        ComposeError: the source has no ``{title}``, or the title or composer holds a character a
            Word file cannot hold.

    """
    title, composer = present(song.title), present(song.composer)
    if title is None:
        raise ComposeError("the song source has no {title}")
    check_text(title, "{title}")
    if composer is not None:
        check_text(composer, "{composer}")
    lines = [
        line_of([Run(title, sheet.title_pt, bold=True)], sheet.title_break_pt, break_bold=True)
    ]
    if composer is not None:
        lines.append(
            line_of(
                [Run(composer, sheet.authors_pt, italic=True)],
                sheet.authors_break_pt,
                break_italic=authors_break_italic,
            )
        )
    return lines


def roadmap_line(
    roadmap: str | None, tempo: str | None, sheet: SheetProfile, *, numbers: bool
) -> Line | None:
    """Return a chart's road map line, or None when it would be empty (rules 2.2).

    The road map bold, four spaces and the tempo, and on a numbers chart seven spaces and an
    empty bold ``Key:``. A part the source lacks is left out with the spaces before it.
    """
    size = sheet.body_pt
    runs: list[Run] = []
    if roadmap and roadmap.strip():
        check_text(roadmap, "{x_roadmap}")
        runs.append(Run(roadmap, size, bold=True))
    if (text := present(tempo)) is not None:
        check_text(text, "{tempo}")
        if _BPM.search(text) is None:
            text += " bpm"
        runs.append(Run((_TEMPO_GAP if runs else "") + text, size))
    if numbers:
        if runs:
            runs.append(Run(_KEY_GAP, size))
        runs.append(Run("Key: ", size, bold=True))
    return line_of(runs, sheet.spacer_pt) if runs else None


def closing_lines(lines: list[Line], song: Song, sheet: SheetProfile) -> list[Line]:
    """Return ``lines`` ended as every sheet ends (rules 1.5, 2.1).

    One spacer, the CCLI line in regular type with a break of its own size, then the
    paragraph mark as an empty spacer-size line. With no CCLI line the spacer is the mark.
    """
    ended = list(lines)
    if not ended or not is_blank(ended[-1]):
        ended.append(spacer(sheet))
    text = ccli_line(song)
    if text is not None:
        ended.append(line_of([Run(text, sheet.ccli_pt)], sheet.ccli_pt))
        ended.append(spacer(sheet))
    return ended

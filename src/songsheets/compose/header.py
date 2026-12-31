"""The lines every sheet shares: title, authors, road map line, CCLI line (rules 1.5, 2.1, 2.2)."""

import re

from songsheets.check import is_public_domain
from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError
from songsheets.compose.text import check_text, cue_runs, is_blank, line_of, present, spacer
from songsheets.docx_io import Line, PageSetup, Run
from songsheets.metrics import Face, text_width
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


_PASTED_LINE = re.compile(
    r"^CCLI\s+Song\s*(?:#|No\.?)\s*(?P<number>\d+)\s*(?P<rest>.*)$", re.I | re.S
)
"""A copyright that is a whole pasted CCLI line: ``CCLI Song # N``, then the rest."""
_LICENSE_TAIL = re.compile(r"\s*CCLI\s+License\b.*$", re.IGNORECASE | re.DOTALL)
_SIGN = re.compile(rf"^(?:{_COPYRIGHT_SIGN}|\(c\))\s*", re.IGNORECASE)
"""A copyright sign written ahead of the copyright text: the build adds its own."""
_YEAR = re.compile(r"^\{\s*year\s*(?::\s*|\s+)(?P<year>\d{4})\s*\}$", re.IGNORECASE)


def _ccli_parts(song: Song) -> tuple[str | None, str | None]:
    """Return the CCLI song number and the copyright text to print, from the song source.

    The text is the source's ``{copyright}`` with a copyright sign ahead of it taken off,
    since the line adds one. A copyright that is a whole pasted CCLI line (``CCLI Song # N
    (c) ... CCLI License # N``) is read apart: its number is used when the source has no
    ``{meta: ccli}``, and its license number is dropped, because the license is the footer's.
    A ``{year: YYYY}`` directive is put before the copyright text when the text lacks it.
    """
    ccli, text = present(song.ccli), present(song.copyright)
    if text is None:
        return ccli, None
    pasted = _PASTED_LINE.match(text)
    if pasted is not None:
        ccli = ccli or pasted["number"]
        text = _LICENSE_TAIL.sub("", pasted["rest"]).strip()
    text = _SIGN.sub("", text, count=1).strip()
    if not text:
        return ccli, None
    for extra in song.extras:
        found = _YEAR.match(extra.text.strip())
        if found is not None and found["year"] not in text:
            text = f"{found['year']} {text}"
            break
    return ccli, text


def ccli_line(song: Song, *, with_license: bool = True) -> str | None:
    """Return the CCLI line, or None when the source has neither CCLI number nor copyright.

    ``CCLI Song # <ccli> © <copyright> CCLI License # <license>``, with only the parts the
    source has (spec section 4.1). ``with_license=False`` stops before ``CCLI License #``, as a
    combined file prints it (rules 1.5, item 4), and so does a public domain song with no CCLI
    number, which needs no license (rules 1.5, item 5). A copyright that already holds a whole CCLI
    line, or a sign, or has its year in a ``{year}`` directive, is printed once and in order
    (see :func:`_ccli_parts`).

    Raises:
        ComposeError: the license number is wanted and not set (see ``profile.ccli_license``), or
            a part holds a character a Word file cannot hold.

    """
    ccli, copyright_text = _ccli_parts(song)
    parts: list[str] = []
    if ccli is not None:
        check_text(ccli, "{meta: ccli}")
        parts.append(f"CCLI Song # {ccli}")
    if copyright_text is not None:
        check_text(copyright_text, "{copyright}")
        parts.append(f"{_COPYRIGHT_SIGN} {copyright_text}")
    if not parts:
        return None
    needs_license = ccli is not None or not is_public_domain(copyright_text or "")
    if with_license and needs_license:
        try:
            parts.append(f"CCLI License # {ccli_license()}")
        except ValueError as error:
            raise ComposeError(str(error)) from error
    return " ".join(parts)


def missing_notes(song: Song) -> list[str]:
    """Return a note for each part of the header and CCLI line the source lacks (D10)."""
    notes: list[str] = []
    ccli, copyright_text = _ccli_parts(song)
    if present(song.composer) is None:
        notes.append("no {composer}: the authors line is left out")
    if ccli is None:
        if copyright_text is None:
            notes.append("no {meta: ccli} and no {copyright}: the CCLI line is left out")
        elif not is_public_domain(copyright_text):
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


def closing_lines(
    lines: list[Line], song: Song, sheet: SheetProfile, *, with_license: bool = True
) -> list[Line]:
    """Return ``lines`` ended as every sheet ends (rules 1.5, 2.1).

    One spacer, the CCLI line in regular type with a break of its own size, then the
    paragraph mark as an empty spacer-size line. With no CCLI line the spacer is the mark.
    A combined file passes ``with_license=False``: its license number is in the page footer
    (rules 1.5 item 4).
    """
    ended = list(lines)
    if not ended or not is_blank(ended[-1]):
        ended.append(spacer(sheet))
    text = ccli_line(song, with_license=with_license)
    if text is not None:
        ended.append(line_of([Run(text, sheet.ccli_pt)], sheet.ccli_pt))
        ended.append(spacer(sheet))
    return ended


_HYMNAL_LABEL = re.compile(r"(?:[A-Z][A-Z0-9]{0,11} )?[0-9]+")
"""What goes in the parentheses after a title: a number, or an acronym and a number."""

_HYMNAL_GAP = "  "
_CUE_GAP = "  "
_SMALL_TITLE_PT = 14.0
"""The size of a title too wide for its column even without the hymnal number (3A item 6b)."""


def with_hymnal(header: list[Line], hymnal: str, sheet: SheetProfile) -> list[Line]:
    """Return a chart's title and authors lines with the hymnal number added (3A items 6a, 6b).

    The number may have the hymnal's acronym in front of it (``GS 517``); it is printed in
    parentheses as given. The number follows the title two spaces on, in regular body type. A
    title is meant to stay on one line: when title and number are wider than the column, the
    number starts the authors line instead (or a line of its own when the song has no
    composer), and when the title alone is wider than the column it is set at 14 pt; a title
    wider even then is left to wrap. ``header`` is what :func:`title_lines` returns: its
    title is one run.

    Raises:
        ComposeError: ``hymnal`` is not a whole number (with an optional acronym), or the
            title holds a character that neither font has a width for.

    """
    if _HYMNAL_LABEL.fullmatch(hymnal) is None:
        raise ComposeError(f"hymnal {hymnal}: the hymnal number must be a whole number")
    title = header[0]
    text = title.runs[0].text  # title_lines builds the title as exactly one run
    number = f"({hymnal})"
    room = sheet.column_width  # a property, in millipoints
    try:
        title_width = text_width(text, sheet.title_pt, Face.BOLD)
        number_width = text_width(_HYMNAL_GAP + number, sheet.body_pt)
    except ValueError as error:
        raise ComposeError(f"the title: {error}") from error
    if title_width + number_width <= room:
        runs = [*title.runs, Run(_HYMNAL_GAP + number, sheet.body_pt)]
        return [line_of(runs, title.break_size, break_bold=title.break_bold), *header[1:]]
    if title_width > room:
        title = line_of(
            [Run(text, _SMALL_TITLE_PT, bold=True)], title.break_size, break_bold=title.break_bold
        )
    if len(header) > 1:
        authors = header[1]
        moved = line_of(
            [Run(number + " ", sheet.body_pt), *authors.runs],
            authors.break_size,
            break_bold=authors.break_bold,
            break_italic=authors.break_italic,
        )
        return [title, moved, *header[2:]]
    return [title, line_of([Run(number, sheet.body_pt)], sheet.authors_break_pt)]


def with_cues(roadmap: Line | None, cues: tuple[str, ...], sheet: SheetProfile) -> Line:
    """Return a road map line with cues after it, two spaces on, in bold italic (rules 2.5).

    The cues are joined with ``; ``. A chart with no road map line gets a line of cues alone.
    """
    text = "; ".join(cues)
    check_text(text, "a cue")
    size = sheet.body_pt
    runs = list(roadmap.runs) if roadmap is not None else []
    if runs:
        runs.append(Run(_CUE_GAP, size, bold=True))
    runs.extend(cue_runs(text, sheet.cue_pt or size))
    return line_of(runs, sheet.spacer_pt)

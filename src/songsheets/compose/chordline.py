"""A chart's chord and lyric lines: chords spelled for the sheet, measured, then placed.

Spec section 5 rules 1 to 3, 9 to 11, and the source forms of section 4.1. ``placement`` does
the arithmetic on widths; this module measures with ``metrics`` and builds the runs.
"""

import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import NamedTuple

from songsheets import chordpro
from songsheets.chords import Piece, parse_letters, piece_look, to_numbers, transpose, typeset
from songsheets.compose.cut import capital_at, cut_rank, ends_punctuated
from songsheets.compose.model import TOO_WIDE, ComposeError
from songsheets.compose.text import (
    BRACKET,
    SYMBOL_FONT,
    check_text,
    cue_runs,
    is_bar,
    is_large_print,
    line_of,
    runs_width,
)
from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.placement import ChordSpot, LineSpec, Widths, layout_chord_only, layout_line
from songsheets.profile import (
    CHART,
    FINE_SPACE_SIZES_PT,
    MIN_CHORD_GAP_SPACES,
    SPACED_HYPHEN,
    ChordStyle,
    SheetProfile,
)

_CLOSE_UPS = ("spaced bars", "fewest")
"""How chords after the last word are closed up, in the order tried: two spaces before each bar,
then the fewest spaces."""


@dataclass(frozen=True)
class Spelling:
    """How one stretch of a chart writes the source's letter chords.

    ``source_key`` is the key the chords are written in there; ``target_key`` is the key to
    write them in, or None to write them in numbers.
    """

    source_key: str
    target_key: str | None

    def pieces(self, name: str) -> tuple[Piece, ...]:
        """Return chord ``name`` spelled for the sheet and split into typeset pieces.

        Raises:
            ChordError: the name is not a supported chord, or cannot be spelled in the key.

        """
        chord = parse_letters(name)
        if self.target_key is None:
            return typeset(to_numbers(chord, self.source_key))
        return typeset(transpose(chord, self.source_key, self.target_key))


def styled_runs(pieces: Sequence[Piece], style: ChordStyle) -> tuple[Run, ...]:
    """Return a chord's pieces as bold runs in ``style``, neighbors of one look joined."""
    runs: list[Run] = []
    for piece in pieces:
        size, superscript = piece_look(piece, style)
        font = SYMBOL_FONT if piece.symbol_font else "Arial"
        last = runs[-1] if runs else None
        if last is not None and (last.size, last.superscript, last.font) == (
            size,
            superscript,
            font,
        ):
            runs[-1] = replace(last, text=last.text + piece.text)
        else:
            runs.append(Run(piece.text, size, bold=True, superscript=superscript, font=font))
    return tuple(runs)


def chord_runs(name: str, spelling: Spelling, sheet: SheetProfile) -> tuple[Run, ...]:
    """Return a chord as runs in the sheet's chord style (rules 2.4).

    Raises:
        ComposeError: The sheet has no chord style.

    """
    if sheet.chord_style is None:
        raise ComposeError(f"the {sheet.name} sheet has no chord style")
    return styled_runs(spelling.pieces(name), sheet.chord_style)


def sheet_widths(sheet: SheetProfile) -> Widths:
    """Return the spacing widths of a chart: chord-line spaces, fine spaces, spaced hyphen."""
    return Widths(
        space=text_width(" ", sheet.body_pt, Face.BOLD),
        fine=tuple((size, text_width(" ", size, Face.BOLD)) for size in FINE_SPACE_SIZES_PT),
        hyphen=text_width(SPACED_HYPHEN, sheet.body_pt),
    )


def _cue_size(sheet: SheetProfile) -> float:
    """Return the sheet's cue size, which a chart always has."""
    if sheet.cue_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no cue size")
    return sheet.cue_pt


@dataclass(frozen=True)
class _Item:
    """Something on the chord line: a chord, a bar or a cue, before lyric character ``index``."""

    index: int
    runs: tuple[Run, ...]


def _settle(words: str, index: int) -> int:
    """Move a mark that sits on a space to the start of the next word (or past the words)."""
    while index < len(words) and words[index] == " ":
        index += 1
    return index


def _word_starts(words: str) -> tuple[int, ...]:
    """Return the index of each word's first letter."""
    return tuple(
        index
        for index, letter in enumerate(words)
        if letter != " " and (index == 0 or words[index - 1] == " ")
    )


@contextmanager
def _named(where: str) -> Iterator[None]:
    """Name ``where`` in any error raised inside: a ``ComposeError`` keeps its message."""
    try:
        yield
    except ComposeError:
        raise
    except ValueError as error:
        raise ComposeError(f"{where}: {error}") from error


_REPORT_QUOTE = re.compile(r'^(Chord \d+) on ".*" (sits .*)$', re.DOTALL)
"""``placement``'s off-syllable report: it quotes the lyric, which a note never does."""


def holds_brackets(text: str) -> bool:
    """Whether a comment's ``text`` holds a square bracket (a note, not a label cue).

    Every bracket is read as a chord, ``[*cresc.]`` included: :func:`note_line` refuses what
    is no chord.
    """
    return BRACKET.search(text) is not None


def _without_quote(report: str) -> str:
    """Return a ``placement`` report with the quoted words taken out."""
    found = _REPORT_QUOTE.match(report)
    return f"{found[1]} {found[2]}" if found else report


def _report_if_wide(width: int, sheet: SheetProfile, where: str, notes: list[str]) -> None:
    """Note a printed lyric line, in millipoints, that is wider than the column."""
    if width > sheet.column_width:
        notes.append(f"{where}: the line is {TOO_WIDE}")


def lyric_lines(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...]:
    """Return a lyric line's chord line (when it has chords) and its lyric line.

    Chords over words sit over their syllables (rules 1 to 3, 9, 10); a chord or bar after the
    last word is placed as many spaces past the words as the source has characters past them
    (rule 8's distance): the first at least two spaces after the chord before it, a lead-in
    chord included (2.3 item 5), each later one at least one space after the one before it
    (D28). An
    annotation inside the words is a cue placed like a chord, except ``[*|]``, a bar over the
    words, which prints as a bold body-size bar; one after the words is a cue at
    the end of the lyric line, after the spaces typed before it, at least two. A lead-in chord
    indents the lyric (rule 11). A line with no chord line item prints its lyric line alone.

    ``where`` names the line in notes and errors (``Verse 1, line 3``), never by its words. A
    finished lyric line (cues included) or chord line wider than the column is noted and left
    whole; an off-syllable report passes on without the quoted words. On a large print sheet a
    line too wide first has its trailing run moved under it, then is cut in two; only a line
    that cannot be cut is left whole.

    Raises:
        ComposeError: a chord cannot be spelled, a character has no width or cannot be written
            in a Word file, or no lead-in indent works; the message starts with ``where``.

    """
    with _named(where):
        check_text(line.lyric, where)
        for mark in line.chords:
            check_text(mark.text, where)
        return _lyric_lines(line, spelling, sheet, where, notes)


def _lyric_lines(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...]:
    """Do the work of :func:`lyric_lines`; errors are named by the caller.

    On a large print sheet a line too wide for the column first moves its trailing run under
    it, then is cut in two; a regular sheet lays the line out as it is.
    """
    if not is_large_print(sheet):
        return _laid_out(line, spelling, sheet, where, notes)[0]
    trial: list[str] = []
    printed, width = _laid_out(line, spelling, sheet, where, trial, report_width=False)
    if width <= sheet.column_width:
        notes.extend(trial)
        return printed
    closed = _closed_up(line, spelling, sheet, where, notes)
    if closed is not None:
        return closed
    moved = _run_under(line, spelling, sheet, where, notes)
    if moved is not None:
        return moved
    cut = _cut(line, spelling, sheet, where, notes)
    if cut is not None:
        return cut
    notes.extend(trial)
    notes.append(f"{where}: the line is {TOO_WIDE}")
    return printed


def _end_cues(line: chordpro.Line) -> list[tuple[int, str]]:
    """Return a line's end-of-line cues: each cue's text and the spaces typed before it."""
    lyric = line.lyric
    words = _words_of(line)
    bars = [index for index in range(len(words), len(lyric)) if is_bar(lyric[index])]
    cues: list[tuple[int, str]] = []
    for mark in line.chords:
        if mark.annotation and is_bar(mark.text):
            continue
        if mark.annotation and mark.index >= len(words):
            marks_before = [other.index for other in line.chords if other.index < mark.index]
            bars_before = [bar + 1 for bar in bars if bar < mark.index]
            start = max([len(words), *marks_before, *bars_before])
            cues.append((mark.index - start, mark.text))
    return cues


def _laid_out(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
    *,
    report_width: bool = True,
    has_room: bool | None = None,
    cues: list[tuple[int, str]] | None = None,
    close_up: str | None = None,
    first_at: int | None = None,
) -> tuple[tuple[Line, ...], int]:
    """Lay one source line out; return the printed lines and the width they need.

    The width is the wider of the chord line and the lyric line (end-of-line cues included).
    ``report_width`` False leaves the "wider than the column" note out; ``has_room`` goes to
    ``layout_line``; ``cues`` replaces the end-of-line cues the line itself gives. ``close_up``
    lays the chords and bars after the last word out again with the fewest spaces: the first
    starts where ``layout_line`` puts a chord past the words that is wanted at the end of the
    words, and each later one is one space after the one before it, a bar with two spaces
    before it when ``close_up`` is ``"spaced bars"``. ``first_at`` moves the place the first is
    wanted at: the end of the words unless it is given.
    """
    body = sheet.body_pt
    large = is_large_print(sheet)
    lyric = line.lyric
    words = _words_of(line)
    items: list[_Item] = []
    bars = [index for index in range(len(words), len(lyric)) if is_bar(lyric[index])]
    for mark in line.chords:
        if mark.annotation and is_bar(mark.text):
            # [*|], a bar over the words (the importers plan writes it): printed as a bar,
            # bold at the body size like a bar after the words, never as a cue (decision 1).
            items.append(_Item(_settle(words, mark.index), (Run("|", body, bold=True),)))
            continue
        if mark.annotation and mark.index >= len(words):
            continue
        if mark.annotation:
            mark_runs = tuple(cue_runs(mark.text, _cue_size(sheet), superscript_ordinals=large))
        else:
            mark_runs = chord_runs(mark.text, spelling, sheet)
        items.append(_Item(_settle(words, mark.index), mark_runs))
    end_cues = _end_cues(line) if cues is None else cues
    items.extend(_Item(index, (Run("|", body, bold=True),)) for index in bars)
    items.sort(key=lambda item: item.index)
    lead = None if line.lead_in is None else chord_runs(line.lead_in.text, spelling, sheet)
    if not items and lead is None:
        lyric_runs = _lyric_runs(words, end_cues, sheet)
        width = runs_width(lyric_runs)
        if report_width:
            _report_if_wide(width, sheet, where, notes)
        return (line_of(lyric_runs, body),), width
    starts = _word_starts(words)
    space = text_width(" ", body)
    words_width = text_width(words, body)
    spots: list[ChordSpot] = []
    for item in items:
        width = runs_width(item.runs)
        if item.index < len(words):
            word = bisect_right(starts, item.index) - 1
            break_at = item.index if item.index > starts[word] else None
            offset = text_width(words[: item.index], body)
            spots.append(ChordSpot(width, offset, word, break_at))
        else:
            past = words_width + (item.index - len(words)) * space
            if close_up is not None:
                wanted = words_width if first_at is None else first_at
                past = 0 if any(spot.word is None for spot in spots) else wanted
            spots.append(ChordSpot(width, past, None))
    spec = LineSpec(
        lyric=words,
        chords=tuple(spots),
        word_starts=starts,
        lyric_width=words_width,
        space_lyric=space,
        column=sheet.column_width,
        lead_in=None if lead is None else runs_width(lead),
    )
    layout = layout_line(spec, sheet_widths(sheet), has_room=has_room)
    notes.extend(f"{where}: {_without_quote(report)}" for report in layout.reports)
    lyric_runs = _lyric_runs(layout.lyric, end_cues, sheet)
    lyric_width = runs_width(lyric_runs)
    wide = max(layout.width, lyric_width)
    if report_width:
        _report_if_wide(wide, sheet, where, notes)
    runs: list[Run] = list(lead or ())
    # layout_line returns one Placed per spot, and there is one spot per item (placement.py).
    # gremlin: pardon[equivalent] layout.chords has one entry per item, so strict never trips
    for item, spot, placed in zip(items, spots, layout.chords, strict=True):
        spaces = placed.gap.spaces
        if close_up == "spaced bars" and spot.word is None and is_bar(item.runs[0].text):
            spaces = max(spaces, MIN_CHORD_GAP_SPACES)
        runs.append(Run(" " * spaces, body, bold=True))
        if placed.gap.fine_pt is not None:
            runs.append(Run(" ", placed.gap.fine_pt, bold=True))
        runs.extend(item.runs)
    chord_line = line_of(runs, body, break_bold=True)
    if close_up is not None:
        wide = max(runs_width(chord_line.runs), lyric_width)
    return (chord_line, line_of(lyric_runs, body)), wide


_AS_MARK = 0
"""A bar of the trailing run written as a mark (``[*|]``)."""
_IN_LYRIC = 1
"""A bar of the trailing run typed in the lyric (``|``); it sorts after a mark at its place."""


class _RunItem(NamedTuple):
    """One chord or bar of the trailing run: where it sits, its order there, its token."""

    at: int
    order: int
    token: str


def _words_of(line: chordpro.Line) -> str:
    """Return a line's words: its lyric without the spaces and bars at the end."""
    return line.lyric.rstrip(" |")


def _has_tail_chord(line: chordpro.Line) -> bool:
    """Whether a line has a chord (not a bar or a cue) after its last word."""
    words = _words_of(line)
    return any(mark.index >= len(words) and not mark.annotation for mark in line.chords)


def _trailing_run(line: chordpro.Line) -> list[_RunItem]:
    """Return the chords and bars after the last word (spec 2.1), in the order they print."""
    lyric = line.lyric
    words = _words_of(line)
    run = [
        _RunItem(mark.index, _AS_MARK, "|" if mark.annotation else mark.text)
        for mark in line.chords
        if mark.index >= len(words) and (not mark.annotation or is_bar(mark.text))
    ]
    run.extend(
        _RunItem(index, _IN_LYRIC, "|")
        for index in range(len(words), len(lyric))
        if is_bar(lyric[index])
    )
    run.sort(key=lambda found: (found.at, found.order))
    return run


def _closed_up(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...] | None:
    """Return the line with its chords after the last word closed up, or None if still too wide.

    Only a line that has a chord after the last word is closed up (the chords and bars after
    the words are laid out again with the fewest spaces, see ``_laid_out``); the chords over
    the words keep their syllables. Two spaces before each bar is tried first, as a person
    closing up a line leaves them, then the fewest spaces the rules allow. A tail that starts
    with a bar is wanted at the end of the words but slides left one space at a time, only as
    far as the chord line needs to fit the column; a tail that starts with a chord never
    starts before the end of the words.
    """
    if not _has_tail_chord(line):
        return None
    slides = is_bar(_trailing_run(line)[0].token)
    body = sheet.body_pt
    words_width = text_width(_words_of(line), body)
    space = text_width(" ", body)
    starts = [*range(words_width, 0, -space), 0] if slides else [words_width]
    for close_up in _CLOSE_UPS:
        for at in starts:
            scratch: list[str] = []
            printed, width = _laid_out(
                line,
                spelling,
                sheet,
                where,
                scratch,
                # gremlin: pardon[equivalent] the note is only added to a line wider than the column
                report_width=False,
                close_up=close_up,
                first_at=at,
            )
            if width <= sheet.column_width:
                notes.extend(scratch)
                notes.append(f"{where}: chords after the last word closed up")
                return printed
    return None


def _without_run(line: chordpro.Line, kept: Sequence[_RunItem]) -> chordpro.Line:
    """Return ``line`` without its trailing run, except the bars ``kept``."""
    lyric = line.lyric
    words = _words_of(line)
    typed = {item.at for item in kept if item.order == _IN_LYRIC}
    # Two bar marks at one index are counted, so one can stay on top while the other goes under.
    marked = Counter(item.at for item in kept if item.order == _AS_MARK)
    tail = "".join("|" if index in typed else " " for index in range(len(words), len(lyric)))
    chords: list[chordpro.ChordMark] = []
    for mark in line.chords:
        if mark.index < len(words):
            chords.append(mark)
        elif mark.annotation and marked[mark.index] > 0:
            marked[mark.index] -= 1
            chords.append(mark)
    return replace(line, lyric=words + tail, chords=tuple(chords))


def _run_under(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...] | None:
    """Return the line with its trailing run moved under it, or None when that does not fit.

    The trailing run is the chords and bars after the last word (spec 2.1). The result is the
    line without the run, then a chord-only line of the run; the end-of-line cues keep the
    spaces the full line gave them. When the run starts with bars and a chord follows them,
    the bars stay on the chord line while they fit there (the most of them that fit, in
    order), so the chord-only line starts with a chord; the bars that do not fit go under with
    the rest, so none is lost.
    """
    run = _trailing_run(line)
    if not run:
        return None
    leading = 0
    if any(not is_bar(item.token) for item in run):
        while is_bar(run[leading].token):
            leading += 1
    for bars in range(leading, -1, -1):
        scratch: list[str] = []
        printed, width = _laid_out(
            _without_run(line, run[:bars]),
            spelling,
            sheet,
            where,
            scratch,
            # gremlin: pardon[equivalent] the note is only added to a line wider than the column
            report_width=False,
            cues=_end_cues(line),
        )
        if width <= sheet.column_width:
            under = chords_only_line(
                chordpro.Line(
                    kind=chordpro.LineKind.CHORDS_ONLY,
                    tokens=tuple(found.token for found in run[bars:]),
                ),
                spelling,
                sheet,
                where,
                notes,
            )
            notes.extend(scratch)
            notes.append(f"{where}: chords after the last word moved under the line")
            return (*printed, under)
    return None


@dataclass(frozen=True)
class _Cut:
    """One way to cut a line: its rank, the lines of both halves and their notes."""

    rank: tuple[bool, int]
    lines: tuple[Line, ...]
    notes: tuple[str, ...]


def _cut(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> tuple[Line, ...] | None:
    """Return the line cut in two at the best gap between words, or None when none fits (2.2)."""
    lyric = line.lyric
    words = _words_of(line)
    _, whole = _laid_out(line, spelling, sheet, where, [], report_width=False, has_room=True)
    best: _Cut | None = None
    for gap in re.finditer(r" +", words):
        start, end = gap.span()
        if start == 0:
            continue
        rest = lyric[end:]
        at = capital_at(rest)
        if at is not None:
            rest = rest[:at] + rest[at].upper() + rest[at + 1 :]
        first = replace(
            line,
            lyric=words[:start],
            chords=tuple(mark for mark in line.chords if mark.index < start),
        )
        second = replace(
            line,
            lyric=rest,
            chords=tuple(
                replace(mark, index=max(mark.index - end, 0))
                for mark in line.chords
                if mark.index >= start
            ),
            lead_in=None,
        )
        notes_first: list[str] = []
        notes_second: list[str] = []
        lines_first, left = _laid_out(
            first, spelling, sheet, f"{where} (first half)", notes_first, report_width=False
        )
        lines_second, right = _laid_out(
            second, spelling, sheet, f"{where} (second half)", notes_second, report_width=False
        )
        if max(left, right) > sheet.column_width:
            continue
        rank = cut_rank(left, right, whole, ends_punctuated(words[:start]))
        if best is None or rank < best.rank:
            best = _Cut(rank, (*lines_first, *lines_second), (*notes_first, *notes_second))
    if best is None:
        return None
    notes.extend(best.notes)
    notes.append(f"{where}: cut in two for the column")
    return best.lines


def _lyric_runs(text: str, cues: list[tuple[int, str]], sheet: SheetProfile) -> list[Run]:
    """Return the lyric in regular type, then each end-of-line cue after its spaces."""
    runs = [Run(text, sheet.body_pt)]
    for typed, cue in cues:
        runs.append(Run(" " * max(MIN_CHORD_GAP_SPACES, typed), sheet.body_pt))
        runs.extend(cue_runs(cue, _cue_size(sheet), superscript_ordinals=is_large_print(sheet)))
    return runs


def chords_only_line(
    line: chordpro.Line,
    spelling: Spelling,
    sheet: SheetProfile,
    where: str,
    notes: list[str],
) -> Line:
    """Return a chord-only line: chords and bars one space apart, bold (rules 2.4, item 3).

    An annotation token (``*cresc.``) is a cue two spaces after what comes before it.

    Raises:
        ComposeError: a chord cannot be spelled or measured, or a cue holds a character a Word
            file cannot hold; the message starts with ``where``.

    """
    body = sheet.body_pt
    large = is_large_print(sheet)
    with _named(where):
        for token in line.tokens:
            check_text(token, where)
        items: list[tuple[bool, tuple[Run, ...]]] = []
        for token in line.tokens:
            if is_bar(token):
                items.append((False, (Run("|", body, bold=True),)))
            elif token.startswith("*"):
                items.append(
                    (
                        True,
                        tuple(cue_runs(token[1:], _cue_size(sheet), superscript_ordinals=large)),
                    )
                )
            else:
                items.append((False, chord_runs(token, spelling, sheet)))
        widths = tuple(runs_width(runs) for _, runs in items)
        gaps = layout_chord_only(widths)
    runs: list[Run] = []
    # layout_chord_only returns one Gap per width, and there is one width per item.
    # gremlin: pardon[equivalent] gaps has one entry per item, so strict never trips
    for (is_cue, item_runs), gap in zip(items, gaps, strict=True):
        spaces = MIN_CHORD_GAP_SPACES if is_cue and runs else gap.spaces
        runs.append(Run(" " * spaces, body, bold=True))
        runs.extend(item_runs)
    if runs_width(runs) > sheet.column_width:
        notes.append(f"{where}: the chord line is {TOO_WIDE}")
    return line_of(runs, body, break_bold=True)


def note_line(
    text: str,
    spelling: Spelling,
    sheet: SheetProfile,
    labels: tuple[str, ...],
    where: str,
    notes: list[str] | None = None,
) -> Line:
    """Return an intro, instrumental or outro note at the body size (rules 2.7).

    The label up to the first colon is bold italic; the rest italic, with any section label of
    the song bold italic; each bracketed chord is bold, not italic, spelled for the sheet.

    On a large print sheet a note wider than the column is built again at the regular chart's
    sizes (12 pt) and ``notes`` says so; one still too wide is left whole and reported.
    ``notes`` is optional; None throws the notes away.

    Raises:
        ComposeError: a chord cannot be spelled or measured, or the text holds a character a Word
            file cannot hold; the message starts with ``where``.

    """
    kept: list[str] = [] if notes is None else notes
    check_text(text, where)
    line = _note_built(text, spelling, sheet, labels, where)
    if not is_large_print(sheet):
        return line
    with _named(where):
        if _line_width(line) > sheet.column_width:
            line = _note_built(text, spelling, CHART, labels, where)
            kept.append(f"{where}: note set at 12 pt to stay on one line")
            if _line_width(line) > sheet.column_width:
                kept.append(f"{where}: the note is {TOO_WIDE}")
    return line


def _line_width(line: Line) -> int:
    """Return the width of a line's runs in millipoints."""
    return runs_width(line.runs)


def _note_built(
    text: str, spelling: Spelling, sheet: SheetProfile, labels: tuple[str, ...], where: str
) -> Line:
    """Build a note's line at ``sheet``'s sizes."""
    size = sheet.body_pt
    runs: list[Run] = []
    head, colon, rest = text.partition(":")
    if colon and "[" not in head:
        runs.append(Run(head + colon, size, bold=True, italic=True))
        text = rest
    position = 0
    with _named(where):
        for found in BRACKET.finditer(text):
            runs.extend(_note_words(text[position : found.start()], size, labels))
            runs.extend(chord_runs(found.group(1), spelling, sheet))
            position = found.end()
    runs.extend(_note_words(text[position:], size, labels))
    return line_of(runs, size)


def _note_words(text: str, size: float, labels: tuple[str, ...]) -> list[Run]:
    """Return a note's words in italic, each section label in bold italic."""
    if not labels:
        return [Run(text, size, italic=True)]
    names = "|".join(re.escape(label) for label in sorted(set(labels), key=len, reverse=True))
    pattern = re.compile(rf"(?<!\w)(?:{names})(?!\w)")
    runs: list[Run] = []
    position = 0
    for found in pattern.finditer(text):
        runs.append(Run(text[position : found.start()], size, italic=True))
        runs.append(Run(found.group(0), size, bold=True, italic=True))
        position = found.end()
    runs.append(Run(text[position:], size, italic=True))
    return runs


def cue_line(text: str, sheet: SheetProfile) -> Line:
    """Return a cue on a line of its own: bold italic at the cue size (rules 2.5)."""
    runs = cue_runs(text, _cue_size(sheet), superscript_ordinals=is_large_print(sheet))
    return line_of(runs, sheet.body_pt)

"""The large print copy of a combined chords file (rules document 2.6 and 3A item 10).

It works from the finished regular file, not from the song sources, so what that file holds
(a pasted chart, an edit made by hand) carries over. Each chord keeps its place over the words:
its distance from the start of the line grows with the type, and the spaces before it are
worked out again. A line too wide at the larger size is cut in two. Column breaks and closed-up
gaps are a person's choice for one Sunday, so the caller hands them in as a :class:`Layout`.

``placement.layout_line`` is not used: it adds spreads and spaced hyphens to plain words, and
the lines of a finished file already have theirs.
"""

import re
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from songsheets.check import is_ccli_line, is_chord_line, is_label
from songsheets.chords import read_chord, typeset
from songsheets.compose.chordline import sheet_widths, styled_runs
from songsheets.compose.combined import date_line
from songsheets.compose.cut import capital_at, cut_rank, ends_punctuated
from songsheets.compose.model import (
    TOO_WIDE,
    BlockKind,
    Built,
    ComposeError,
    Outline,
    OutlineBlock,
)
from songsheets.compose.references import REFERENCE_RUN, fitted_heading, is_reading_heading
from songsheets.compose.text import (
    DRAWN_MARGIN,
    cue_runs,
    first_run,
    first_words,
    is_bar,
    label_of,
    line_of,
    merge_runs,
    run_width,
    runs_width,
)
from songsheets.docx_io import (
    Document,
    Line,
    Paragraph,
    Run,
    normalize_blank_lines,
    split_paragraph,
)
from songsheets.placement import fill_gap
from songsheets.profile import (
    LARGE_PRINT_CHORDS,
    MIN_CHORD_GAP_SPACES,
    PACKET,
    PACKET_LARGE_PRINT,
    REGULAR_CHORDS,
    TIGHT_CHORD_GAP_SPACES,
)

_BODY = PACKET_LARGE_PRINT.body_pt
_WIDEST = PACKET_LARGE_PRINT.column_width - DRAWN_MARGIN
"""The widest a line may be, in millipoints. The point kept free covers the difference between
a measured line and one drawn by a word processor."""

_SAME_PLACE = 2_000
"""A chord this many millipoints or less before a cut belongs to the word after it."""

_SIZES = {
    PACKET.title_pt: PACKET_LARGE_PRINT.title_pt,
    PACKET.title_break_pt: 16.0,  # also a title set at 14 pt because it was too wide at 16
    PACKET.body_pt: PACKET_LARGE_PRINT.body_pt,
    PACKET.cue_pt: PACKET_LARGE_PRINT.cue_pt,
    PACKET.spacer_pt: PACKET_LARGE_PRINT.spacer_pt,
    PACKET.ccli_pt: PACKET_LARGE_PRINT.ccli_pt,
}
_REGULAR, _LARGE = REGULAR_CHORDS, LARGE_PRINT_CHORDS
_HYMNAL_NUMBER = re.compile(r"\s*\(((?:[A-Z][A-Z0-9]{0,11} )?[0-9]+)\)\s*$")
"""A title's hymnal number, with the hymnal's acronym when the service uses two hymnals."""
_DATE_LINE = re.compile(
    r"(?P<month>January|February|March|April|May|June|July|August|September|October"
    r"|November|December) (?P<day>\d{1,2}), (?P<year>\d{4})(?: +(?P<name>\S.*))?"
)


class LayoutError(ComposeError):
    """A mark of a :class:`Layout` that has no place in the file; the message names each one."""


@dataclass(frozen=True)
class Spot:
    """A line of the file: the first one that starts with ``line`` in ``song``.

    ``song`` is the title without its hymnal number, in any letter case. With no ``line`` it is
    the title line itself. A line of words or of chords is never meant: a break there could
    divide a chord line from its lyric (rules 3A item 9d).
    """

    song: str
    line: str | None = None

    def __str__(self) -> str:
        """Name the spot by its line, or as the title, quoting two words at most (rule 7.1)."""
        what = "the title" if self.line is None else first_words(self.line)
        return f"{what} of {first_words(self.song)}"


@dataclass(frozen=True)
class ColumnBreak:
    """Start a new column at ``spot``, or, with ``right_column``, one column further on.

    Skipping a column puts a lone last column on the right of its page (rules 3A item 9e).
    """

    spot: Spot
    right_column: bool = False


@dataclass(frozen=True)
class Layout:
    """How a person fitted one Sunday's large print file to its pages (rules 3A item 9).

    ``small_spacer_above`` sets the blank line above a line at the regular 7 pt, and
    ``no_spacer_above`` removes it. ``no_gap_after`` closes the gap after the paragraph that
    holds the line.
    """

    column_breaks: tuple[ColumnBreak, ...] = ()
    small_spacer_above: tuple[Spot, ...] = ()
    no_spacer_above: tuple[Spot, ...] = ()
    no_gap_after: tuple[Spot, ...] = ()


def large_print_copy(packet: Document, layout: Layout) -> Built:
    """Return the large print copy of ``packet``, a regular combined chords file.

    Every size becomes the one of rules document 2.6; the page and the footer stay. The breaks
    that fitted the regular file are dropped, and ``layout`` puts in the new ones. The notes say
    which lines were cut, moved or set smaller, and which are still too wide.

    Raises:
        LayoutError: a mark in ``layout`` names a line that is not in the file, is words or
            chords, or has no blank line above it to change.
        ComposeError: the date line holds a church name that cannot be written or measured.
        UnknownCharacterError: a character has no width in the house fonts.

    """
    outline, notes = large_print_outline(packet, layout)
    return Built(outline.document(), notes)


def large_print_outline(packet: Document, layout: Layout) -> tuple[Outline, tuple[str, ...]]:
    """Return the large print copy of ``packet`` as blocks, and the build's notes.

    Raises:
        LayoutError: a mark in ``layout`` names a line that is not in the file, is words or
            chords, or has no blank line above it to change.
        ComposeError: the date line holds a church name that cannot be written or measured.
        UnknownCharacterError: a character has no width in the house fonts.

    """
    notes: list[str] = []
    placer = _Placer(layout)
    blocks: list[OutlineBlock] = []
    for paragraph in _rejoined(packet.paragraphs):
        regular = _without_padding(paragraph)
        lines, titles = _enlarged(regular, notes)
        if not lines:
            continue
        if not blocks:
            _rebuild_date_line(regular, lines, notes)
        large = replace(paragraph, lines=tuple(lines), column_break_before=False)
        placed = placer.divided(large, titles)
        if not placed:
            continue
        if titles:
            kind = BlockKind.SONG
            name = _HYMNAL_NUMBER.sub("", _text(large.lines[min(titles)])).strip()
        elif not blocks:
            kind, name = BlockKind.DATE, "the date"
        else:
            kind, name = BlockKind.SECTION, first_words(_text(large.lines[0]))
        blocks.append(OutlineBlock(kind, name, tuple(placed)))
    placer.refuse_unplaced()
    outline = Outline(
        tuple(blocks), packet.page, packet.footer, packet.default_size, PACKET_LARGE_PRINT
    )
    return outline, tuple(notes)


def _rebuild_date_line(regular: Sequence[Line], large: list[Line], notes: list[str]) -> None:
    """Put the date line built again in place of the enlarged first line.

    ``regular`` has no blank line at its top (``_without_padding`` drops them), so the date
    line, if there is one, is its first line. A date line is enlarged to exactly one line, so
    that line's place in ``large`` is the same.
    """
    again = _date_line_again(regular[0])
    if again is not None:
        large[0] = again[0]
        notes.extend(again[1])


def _date_line_again(line: Line) -> tuple[Line, tuple[str, ...]] | None:
    """Return a regular file's date line built again at large print size, or None."""
    found = _DATE_LINE.fullmatch(_text(line))
    if found is None:
        return None
    try:
        day = datetime.strptime(
            f"{found['month']} {found['day']} {found['year']}", "%B %d %Y"
        ).date()
    except ValueError:
        return None
    return date_line(day, found["name"], PACKET_LARGE_PRINT)


# ---------- reading the regular file ----------


def _text(line: Line) -> str:
    """Return a line's text with the spaces at its ends removed."""
    return "".join(run.text for run in line.runs).strip()


def _is_title(line: Line) -> bool:
    """Whether a line of the regular file is a song's title: bold, not italic, 14 pt or more."""
    first = first_run(line)
    return (
        first is not None
        and first.bold
        and not first.italic
        and first.size >= PACKET.title_break_pt
    )


def _is_authors(line: Line) -> bool:
    """Whether a line of the regular file is a song's authors line: italic, not bold, 10 pt."""
    first = first_run(line)
    return first is not None and first.italic and not first.bold and first.size == PACKET.authors_pt


def _is_lyric(line: Line) -> bool:
    """Whether a line starts in regular type at the regular file's body size."""
    first = first_run(line)
    return (
        first is not None and not first.bold and not first.italic and first.size == PACKET.body_pt
    )


def _is_passage_note(line: Line) -> bool:
    """Whether a line is a one-line note such as ``Interlude: G | D`` (rules 2.7).

    ``Reading:`` starts a reading's heading, which may wrap.
    """
    head, colon, _ = _text(line).partition(":")
    return bool(colon) and is_label(head) and head.lower() != "reading"


def _is_cue_only(line: Line) -> bool:
    """Whether every worded run of a line is a cue: bold, italic and cue size."""
    worded = [run for run in line.runs if run.text.strip()]
    return bool(worded) and all(
        run.bold and run.italic and run.size == PACKET.cue_pt for run in worded
    )


def _is_repeat_cue(line: Line) -> bool:
    """Whether a line is only a cue that says where to repeat to."""
    return _is_cue_only(line) and _text(line).startswith("repeat to ")


def _rejoined(paragraphs: Iterable[Paragraph]) -> list[Paragraph]:
    """Put a part that only a column break divided from its song back onto the song.

    One spacer goes before a section; chords that go on in the middle of a section get none.
    The blank paragraph that leaves a column empty between the two parts (rules 3A item 9e)
    is dropped.
    """
    joined: list[Paragraph] = []
    for paragraph in paragraphs:
        lines = [*paragraph.lines]
        while lines and not _text(lines[0]):
            lines.pop(0)
        is_section = bool(lines) and label_of(lines[0]) is not None
        goes_on = is_section or (bool(lines) and is_chord_line(lines[0]))
        if joined and paragraph.column_break_before and goes_on:
            gap = [Line((), PACKET.spacer_pt)] if is_section else []
            if len(joined) > 1 and not _without_blank_end(joined[-1].lines):
                joined.pop()
            before = _without_blank_end(joined[-1].lines)
            joined[-1] = replace(joined[-1], lines=(*before, *gap, *lines))
        else:
            joined.append(paragraph)
    return joined


def _without_padding(paragraph: Paragraph) -> list[Line]:
    """Return the lines without the blank ones that fitted the regular file to its page."""
    return _without_blank_end(normalize_blank_lines(paragraph).lines)


def _without_blank_end(lines: Sequence[Line]) -> list[Line]:
    """Return ``lines`` without the blank ones at the end."""
    kept = list(lines)
    while kept and not _text(kept[-1]):
        kept.pop()
    return kept


# ---------- sizes ----------


def _large_size(size: float) -> float:
    """Return the large print size for a size of the regular file (rules 2.6).

    A 10 pt run (the authors line, a translation) keeps its size. A size the rules do not name
    grows with the body.
    """
    if size == PACKET.authors_pt:
        return size
    return _SIZES.get(size) or round(2 * size * _BODY / PACKET.body_pt) / 2


def _large_runs(runs: Iterable[Run]) -> list[Run]:
    """Return ``runs`` at their large print sizes, a cue's ordinal endings superscript (2.5)."""
    large: list[Run] = []
    for run in runs:
        size = _large_size(run.size)
        if run.bold and run.italic and run.size == PACKET.cue_pt:
            large.extend(cue_runs(run.text, size, superscript_ordinals=True))
        else:
            large.append(replace(run, size=size))
    return large


def _fallback_runs(runs: Iterable[Run]) -> list[Run]:
    """Return the runs of a mark that reads as no chord at large print sizes (design 4.2).

    The plain mapping of :func:`_large_runs`, with one change, so that no run comes out in a
    format the checker refuses: a bold 10 pt run (a small word) becomes 15 pt superscript, and a
    bold 12 pt superscript run becomes 15 pt superscript.
    """
    large: list[Run] = []
    for run in runs:
        if run.bold and not run.italic and run.size == _REGULAR.word_pt:
            large.append(replace(run, size=_LARGE.word_pt, superscript=_LARGE.word_superscript))
        elif run.bold and not run.italic and run.superscript and run.size == _REGULAR.number_pt:
            large.append(replace(run, size=_LARGE.number_pt))
        else:
            large.extend(_large_runs([run]))
    return large


def _with_runs(line: Line, runs: Iterable[Run]) -> Line:
    """Return ``line`` holding ``runs``, its break at its large print size."""
    return replace(line, runs=merge_runs(runs), break_size=_large_size(line.break_size))


# ---------- chord lines ----------


@dataclass(frozen=True)
class _Mark:
    """A chord, a bar or a cue on a chord line, at large print size.

    ``at`` is its distance from the start of the line, in millipoints, and ``spaces`` the
    number of body-size spaces typed before it.
    """

    runs: tuple[Run, ...]
    at: int
    is_cue: bool
    spaces: int


_NOT_A_CHORD = re.compile(r"\||[xX][0-9]+")
"""Marks a chord line may hold that are no chord: a bar and a repeat count."""


def _mark_runs(runs: Sequence[Run]) -> tuple[list[Run], bool]:
    """Return one mark of a chord line at large print size, and whether it was read.

    A chord comes back in the chord style. A mark that is no chord, a bar and a repeat count
    aside, keeps the fallback mapping and comes back with False: the caller adds the note.
    """
    text = "".join(run.text for run in runs)
    chord = read_chord(text)
    if chord is not None:
        return list(styled_runs(typeset(chord), _LARGE)), True
    return _fallback_runs(runs), bool(_NOT_A_CHORD.fullmatch(text))


def _unreadable_note(where: str) -> str:
    """Return the note for a chord line that holds a mark that is no chord."""
    return f"{where}: a chord could not be read and kept its old sizes"


def _marks(line: Line, notes: list[str]) -> list[_Mark]:
    """Return what a regular chord line holds, each mark where it belongs at large print size.

    A mark that is not a chord is named in ``notes`` by the line's first words, once for the
    line.
    """
    where = first_words(_text(line))
    found: list[tuple[int, bool, int, list[Run]]] = []
    x = 0
    spaces = 0
    open_mark = False
    for run in line.runs:
        for text in re.findall(r" +|[^ ]+", run.text):
            piece = replace(run, text=text)
            if text.startswith(" "):
                if open_mark and run.italic and found[-1][1]:
                    found[-1][3].append(piece)  # a space between two words of a cue
                else:
                    open_mark = False
                    spaces += len(text) if run.size == PACKET.body_pt else 0
            elif open_mark and found[-1][1] == run.italic:
                found[-1][3].append(piece)
            else:
                found.append((x, run.italic, spaces, [piece]))
                open_mark = True
                spaces = 0
            x += run_width(piece)
    marks: list[_Mark] = []
    unreadable = False
    for at, is_cue, spaces, runs in found:
        if is_cue:
            large = _large_runs(_trimmed(runs))
        else:
            large, readable = _mark_runs(_trimmed(runs))
            unreadable = unreadable or not readable
        marks.append(_Mark(merge_runs(large), round(at * _BODY / PACKET.body_pt), is_cue, spaces))
    if unreadable:
        notes.append(_unreadable_note(where))
    return marks


def _trimmed(runs: list[Run]) -> list[Run]:
    """Return ``runs`` without those at the end that hold only spaces."""
    while runs and not runs[-1].text.strip():
        runs = runs[:-1]
    return runs


def _checked_chord_line(marks: Sequence[_Mark], notes: list[str], start: int = 0) -> Line:
    """Return :func:`_chord_line`, with a note when it is wider than the column."""
    line = _chord_line(marks, start)
    _note_if_wide(line, "chord line", notes)
    return line


def _note_if_wide(line: Line, what: str, notes: list[str]) -> None:
    """Add a note that ``line``, a ``what``, is wider than the column, when it is."""
    if runs_width(line.runs) > _WIDEST:
        notes.append(f"{first_words(_text(line))}: the {what} is {TOO_WIDE}")


def _least_spaces(mark: _Mark) -> int:
    """Return the fewest spaces before a mark that follows another (rules 2.3 and 2.5)."""
    return MIN_CHORD_GAP_SPACES if mark.is_cue else TIGHT_CHORD_GAP_SPACES


def _chord_run(marks: Sequence[_Mark], notes: list[str]) -> Line:
    """Return a chord line with no words under it: the typed spaces, no fitting (rules 2.4)."""
    runs: list[Run] = []
    for number, mark in enumerate(marks):
        if number:
            runs.append(Run(" " * max(mark.spaces, _least_spaces(mark)), _BODY, bold=True))
        runs.extend(mark.runs)
    line = line_of(runs, _BODY, break_bold=True)
    _note_if_wide(line, "chord line", notes)
    return line


def _chord_line(marks: Sequence[_Mark], start: int = 0) -> Line:
    """Lay out ``marks`` as a chord line that begins ``start`` millipoints into their line."""
    widths = sheet_widths(PACKET_LARGE_PRINT)
    runs: list[Run] = []
    x = 0
    for number, mark in enumerate(marks):
        least = _least_spaces(mark) if number else 0
        gap = fill_gap(max(0, mark.at - start - x), widths, min_spaces=least)
        runs.append(Run(" " * gap.spaces, _BODY, bold=True))
        if gap.fine_pt is not None:
            runs.append(Run(" ", gap.fine_pt, bold=True))
        runs.extend(mark.runs)
        x += gap.width(widths) + runs_width(mark.runs)
    return line_of(runs, _BODY, break_bold=True)


# ---------- lines that are too wide ----------


def _slice(runs: Iterable[Run], start: int, end: int | None = None) -> list[Run]:
    """Return the runs that hold characters ``start`` to ``end``, formats kept."""
    kept: list[Run] = []
    position = 0
    for run in runs:
        low = max(start - position, 0)
        high = len(run.text) if end is None else min(end - position, len(run.text))
        if low < high:
            kept.append(replace(run, text=run.text[low:high]))
        position += len(run.text)
    return kept


def _capitalized(runs: Sequence[Run]) -> list[Run]:
    """Return ``runs`` with the first letter a capital, past a quotation mark before it."""
    at = capital_at("".join(run.text for run in runs))
    if at is None:
        return list(runs)
    letter = _slice(runs, at, at + 1)[0]
    capital = replace(letter, text=letter.text.upper())
    return [*_slice(runs, 0, at), capital, *_slice(runs, at + 1)]


def _words_end(runs: Sequence[Run]) -> int:
    """Return the index, in the text of ``runs``, where the words end (a cue is not words)."""
    text = "".join(run.text for run in runs)
    end = 0
    position = 0
    for run in runs:
        position += len(run.text)
        if run.text.strip() and not (run.bold and run.italic):
            end = position
    return len(text[:end].rstrip(" "))


def _cut_place(runs: Sequence[Run]) -> tuple[int, int] | None:
    """Return where a lyric line is best cut: the ends of the space between its two halves.

    After punctuation when both halves are long enough, otherwise where they are most nearly
    equal (rules 2.9 item 7). Never at a spaced hyphen, nor before or inside a cue at the end of
    the line. None when no cut leaves two halves that fit.
    """
    text = "".join(run.text for run in runs)
    words_end = _words_end(runs)
    whole = runs_width(runs)
    best: tuple[bool, int, tuple[int, int]] | None = None
    for space in re.finditer(r" +", text[:words_end]):
        if space.start() == 0 or "-" in (text[space.start() - 1], text[space.end()]):
            continue
        left = runs_width(_slice(runs, 0, space.start()))
        right = runs_width(_capitalized(_slice(runs, space.end())))
        if max(left, right) > _WIDEST:
            continue
        rank = cut_rank(left, right, whole, ends_punctuated(text[: space.start()]))
        candidate = (*rank, space.span())
        best = candidate if best is None else min(best, candidate)
    return None if best is None else best[2]


def _is_chord(mark: _Mark) -> bool:
    """Whether a mark is a chord: not a cue and not a bar."""
    return not mark.is_cue and not is_bar(mark.runs[0].text)


def _split_tail(
    marks: Sequence[_Mark], runs: Sequence[Run], edge: int
) -> tuple[list[_Mark], list[_Mark]]:
    """Divide a chord line into the marks over the words and its tail.

    The chord that belongs to the last word is the first chord that starts at or after the
    start of that word (less ``_SAME_PLACE``) and no further past the words than ``edge``. When
    the mark right after it is a bar, the tail is every mark from that bar on: a bar after the
    last word's chord closes the measure, even where it starts before the end of the words.
    Otherwise (no such chord, or a chord or a cue follows it) the tail is the marks that start
    past ``edge``, so a second chord over the last word stays over it.

    Known limit: a bar written inside the last word, followed by another chord over that word,
    reads here as the start of the tail. The source path knows the syllables and does not.
    """
    text = "".join(run.text for run in runs)[: _words_end(runs)]
    last_start = runs_width(_slice(runs, 0, text.rfind(" ") + 1))
    for number, mark in enumerate(marks):
        if _is_chord(mark) and last_start - _SAME_PLACE <= mark.at <= edge:
            after = marks[number + 1 :]
            if after and is_bar(after[0].runs[0].text):
                return list(marks[: number + 1]), list(after)
            break
    return _split_at(marks, edge)


def _split_at(marks: Sequence[_Mark], edge: int) -> tuple[list[_Mark], list[_Mark]]:
    """Divide a chord line into the marks that start up to ``edge`` and those that start past it."""
    return [mark for mark in marks if mark.at <= edge], [mark for mark in marks if mark.at > edge]


def _tail_line(over: Sequence[_Mark], tail: Sequence[_Mark], start: int, bar_spaces: int) -> Line:
    """Return the chord line of ``over`` and ``tail``, the tail's first mark wanted at ``start``.

    The first mark of the tail keeps at least two spaces after the mark before it (rules 2.3
    item 5); a bar keeps only ``bar_spaces``, or the least spaces. Each later mark is the
    fewest spaces after the one before it, a bar with ``bar_spaces``.
    """
    widths = sheet_widths(PACKET_LARGE_PRINT)
    runs: list[Run] = list(_chord_line(over).runs)
    first = tail[0]
    is_first_bar = is_bar(first.runs[0].text)
    least = max(bar_spaces, _least_spaces(first)) if is_first_bar else MIN_CHORD_GAP_SPACES
    gap = fill_gap(max(0, start - runs_width(runs)), widths, min_spaces=least)
    runs.append(Run(" " * gap.spaces, _BODY, bold=True))
    if gap.fine_pt is not None:
        runs.append(Run(" ", gap.fine_pt, bold=True))
    runs.extend(first.runs)
    for mark in tail[1:]:
        spaces = max(_least_spaces(mark), bar_spaces if is_bar(mark.runs[0].text) else 0)
        runs.append(Run(" " * spaces, _BODY, bold=True))
        runs.extend(mark.runs)
    return line_of(runs, _BODY, break_bold=True)


def _closed_up(over: Sequence[_Mark], tail: Sequence[_Mark], words_width: int) -> Line | None:
    """Return the chord line with its tail closed up, or None when it is still too wide.

    The marks over the words keep their places. The tail is laid out again with the fewest
    spaces: first with two spaces before each bar and one after it (the way a person closes
    up a line), then with the fewest the rules allow (``_least_spaces``). Its first mark keeps
    two spaces after the mark before it. A tail that starts with a chord never starts before the
    end of the words. A tail that starts with a bar is wanted at the end of the words, or at its
    own place when that is earlier, but slides left, one space at a time, only as far as the line
    needs to end within the column limit.
    """
    slides = is_bar(tail[0].runs[0].text)
    wanted = min(words_width, tail[0].at) if slides else words_width
    # gremlin: pardon[equivalent] a space is as wide in Arial Bold as in Arial
    space = run_width(Run(" ", _BODY, bold=True))
    starts = [*range(wanted, 0, -space), 0] if slides else [wanted]
    for bar_spaces in (MIN_CHORD_GAP_SPACES, 0):
        for start in starts:
            line = _tail_line(over, tail, start, bar_spaces)
            if runs_width(line.runs) <= _WIDEST:
                return line
    return None


def _fitted_pair(marks: Sequence[_Mark], lyric: Line, notes: list[str]) -> list[Line]:
    """Return a lyric line under its chords (or with none), in one pair, or two when too wide."""
    runs = _large_runs(lyric.runs)
    words = _with_runs(lyric, runs)
    whole = [_chord_line(marks), words] if marks else [words]
    if max(runs_width(line.runs) for line in whole) <= _WIDEST:
        return whole
    name = first_words(_text(lyric))
    if runs_width(runs) <= _WIDEST:
        # gremlin: pardon[equivalent] a space is as wide in Arial Bold as in Arial
        space = run_width(Run(" ", _BODY, bold=True))
        edge = runs_width(runs) + space
        over, past = _split_tail(marks, runs, edge)
        if over and any(_is_chord(mark) for mark in past):
            words_width = runs_width(_slice(runs, 0, _words_end(runs)))
            closed = _closed_up(over, past, words_width)
            if closed is not None:
                notes.append(f"{name}: chords after the last word closed up")
                return [closed, words]
        else:
            over, past = _split_at(marks, edge)
        # The bars that start the tail stay with the chords they close, while they fit.
        while past and is_bar(past[0].runs[0].text):
            if runs_width(_chord_line([*over, past[0]]).runs) > _WIDEST:
                break
            over.append(past.pop(0))
        if over and any(not mark.is_cue for mark in past):
            notes.append(f"chords moved under the line: {name}")
            return [_checked_chord_line(over, notes), words, _chord_run(past, notes)]
    place = _cut_place(runs)
    if place is None:
        notes.append(f"{name}: the line is {TOO_WIDE}")
        return whole
    first, rest = _slice(runs, 0, place[0]), _slice(runs, place[1])
    second = _capitalized(rest)
    start = runs_width(_slice(runs, 0, place[1]))
    grown = runs_width(second) - runs_width(rest)  # a capital is wider, so what follows it moves
    left = [mark for mark in marks if mark.at < start - _SAME_PLACE]
    right = [
        replace(mark, at=mark.at + grown) if mark.at > start + _SAME_PLACE else mark
        for mark in marks
        if mark.at >= start - _SAME_PLACE
    ]
    texts = [first_words("".join(run.text for run in half)) for half in (first, second)]
    notes.append(f"line cut in two: {' / '.join(texts)}")
    # A half with no chords and no cue gets no chord line, not a blank one (rules 2.3).
    return [
        *([_checked_chord_line(left, notes)] if left else []),
        _with_runs(lyric, first),
        *([_checked_chord_line(right, notes, start)] if right else []),
        _with_runs(lyric, second),
    ]


# ---------- header lines ----------


def _fitted_title(title: Line, authors: Line | None, notes: list[str]) -> list[Line]:
    """Return a title, and its authors line when it has one, changed until the title fits.

    First its hymnal number moves to the start of the authors line, or to a line of its own
    when there is none; then the title is set one point smaller at a time, down to the body size
    (rules 3A item 6b).
    """
    runs = _large_runs(title.runs)
    below = [] if authors is None else [_with_runs(authors, _large_runs(authors.runs))]
    name = first_words(_text(title))
    number = _HYMNAL_NUMBER.search("".join(run.text for run in runs))
    if runs_width(runs) > _WIDEST and number:
        runs = _slice(runs, 0, number.start())
        moved = Run(f"({number[1]})", _BODY)
        if below:
            moved = replace(moved, text=moved.text + " ")
            below = [replace(below[0], runs=merge_runs((moved, *below[0].runs)))]
        else:
            below = [Line((moved,), _BODY)]
        notes.append(f"hymnal number moved under the title: {name}")
    size = max(run.size for run in runs)
    full_size = size
    while runs_width(runs) > _WIDEST and size > _BODY:
        size -= 1
        runs = [replace(run, size=size) if run.bold else run for run in runs]
    line = _with_runs(title, runs)
    if size != full_size:
        notes.append(f"title set at {size:g} pt: {name}")
    _note_if_wide(line, "title", notes)
    return [line, *below]


def _chord_groups(runs: Sequence[Run]) -> list[list[Run]]:
    """Divide a stretch of bold runs that is no one chord into the chords that touch in it.

    Each group is the longest text, from where the last one ended, that reads as a chord; it
    may end only before a capital letter or a digit in a root size run that is not superscript
    (where a new chord can start). Text that no such cut makes read is left as one group.
    """
    text = "".join(run.text for run in runs)
    cuts: list[int] = []
    position = 0
    for run in runs:
        if run.size == PACKET.body_pt and not run.superscript:
            cuts += [
                position + at
                for at, letter in enumerate(run.text)
                if letter.isdigit() or letter.isupper()
            ]
        position += len(run.text)
    groups: list[list[Run]] = []
    start = 0
    while text[start:]:
        ends = [*cuts[bisect_right(cuts, start) :], len(text)]
        end = next((e for e in reversed(ends) if read_chord(text[start:e])), None)
        if end is None:
            end = ends[0]
        groups.append(_slice(runs, start, end))
        start = end
    return groups


def _chords_of_note(note: Line, where: str, notes: list[str]) -> list[Run]:
    """Return a passage note's runs at 14 pt, each chord restyled whole (spec 4.2).

    A mark that is no chord adds one note for the passage note.
    """
    large: list[Run] = []
    stretch: list[Run] = []
    unreadable = False

    def close() -> None:
        """Style the stretch of bold, not italic runs that ended, and start a new one."""
        nonlocal unreadable
        if not stretch:
            return
        text = "".join(run.text for run in stretch)
        if read_chord(text) is not None or _NOT_A_CHORD.fullmatch(text):
            groups = [stretch]
        else:
            groups = _chord_groups(stretch)
        for group in groups:
            styled, readable = _mark_runs(group)
            large.extend(styled)
            unreadable = unreadable or not readable
        stretch.clear()

    for run in note.runs:
        if run.bold and not run.italic:
            stretch.append(run)
        else:
            close()
            large.extend(_large_runs([run]))
    close()
    if unreadable:
        notes.append(_unreadable_note(where))
    return large


def _fitted_note(note: Line, notes: list[str]) -> Line:
    """Return a passage note at 14 pt, or at the regular size when that is too wide (2.7)."""
    where = first_words(_text(note))
    scratch: list[str] = []
    large = _with_runs(note, _chords_of_note(note, where, scratch))
    if runs_width(large.runs) <= _WIDEST:
        notes.extend(scratch)
        return large
    regular = _with_runs(note, note.runs)
    notes.append(f"note set at {PACKET.body_pt:g} pt: {where}")
    _note_if_wide(regular, "note", notes)
    return regular


def _joined_repeat(cue: Line, below: Sequence[Line], notes: list[str]) -> Line | None:
    """Return a repeat cue and the chord-only line under it as one line, or None.

    ``below`` is the lines after the cue. None when ``cue`` is not such a cue, no chord line is
    under it, that chord line has a lyric of its own to sit over, or the joined line is too wide.

    A cue shares a line wherever it can (rules 2.5 item 6). A ``then`` at the end of the cue,
    which only led to the next line, is dropped when that makes the line fit.
    """
    if not (below and _is_repeat_cue(cue) and is_chord_line(below[0])):
        return None
    if len(below) > 1 and _is_lyric(below[1]):
        return None
    chords = below[0]
    scratch: list[str] = []
    marks = _marks(chords, scratch)
    text = _text(cue)
    size = PACKET_LARGE_PRINT.cue_pt or _BODY
    for words in dict.fromkeys((text, text.removesuffix(" then"))):
        head = [
            *cue_runs(words, size, superscript_ordinals=True),
            Run(" " * MIN_CHORD_GAP_SPACES, size, bold=True, italic=True),
        ]
        runs = [*head, *_chord_run(marks, []).runs]
        if runs_width(runs) <= _WIDEST:
            notes.extend(scratch)
            if words != text:
                notes.append(f"'then' dropped to fit one line: {first_words(text)}")
            return _with_runs(chords, runs)
    return None


# ---------- the whole paragraph ----------


def _enlarged(lines: Sequence[Line], notes: list[str]) -> tuple[list[Line], frozenset[int]]:
    """Return a paragraph's lines at large print size, and which of them are titles.

    A song's wide lines are set to fit or named in ``notes``, from its title to its CCLI line,
    and its lyric lines are cut from its first label or chords on. A reading wraps: the lines
    before and after a song, and a ``Reading`` section inside one (rules 2.3 label line item 4).
    """
    large: list[Line] = []
    titles: set[int] = set()
    in_song = in_section = in_reading = False
    index = 0
    while index < len(lines):
        line = lines[index]
        below = lines[index + 1] if index + 1 < len(lines) else None
        used = 1
        label = label_of(line)
        if label is not None:
            in_song = in_section = True
            in_reading = label.startswith("Reading")
        if _is_title(line):
            in_song = True
            in_section = in_reading = False
            authors = below if below is not None and _is_authors(below) else None
            titles.add(len(large))
            large += _fitted_title(line, authors, notes)
            used = 1 if authors is None else 2
        elif is_reading_heading(line):
            heading = _with_runs(line, _large_runs(line.runs))
            fitted, said = fitted_heading(heading, REFERENCE_RUN, PACKET_LARGE_PRINT.column_width)
            large.append(fitted)
            notes.extend(said)
        elif _is_passage_note(line):
            large.append(_fitted_note(line, notes))
        elif joined := _joined_repeat(line, lines[index + 1 :], notes):
            large.append(joined)
            used = 2
        elif is_chord_line(line) or (_is_cue_only(line) and not _is_repeat_cue(line)):
            in_song = in_section = True
            if below is not None and _is_lyric(below):
                large += _fitted_pair(_marks(line, notes), below, notes)
                used = 2
            else:
                large.append(_chord_run(_marks(line, notes), notes))
        elif in_section and not in_reading and _is_lyric(line) and not is_ccli_line(line):
            large += _fitted_pair((), line, notes)
        else:
            large.append(_with_runs(line, _large_runs(line.runs)))
            if is_ccli_line(line):
                in_song = in_section = False
            if in_song and not in_reading:
                _note_if_wide(large[-1], "line", notes)
        index += used
    return large, frozenset(titles)


# ---------- column breaks and spacing ----------


def _song_name(title: str) -> str:
    """Return a title as :class:`Spot` compares it: no hymnal number, no letter case."""
    return _HYMNAL_NUMBER.sub("", title).strip().casefold()


class _Placer:
    """Puts a :class:`Layout`'s marks at their lines, each once, in the order of the file."""

    def __init__(self, layout: Layout) -> None:
        """Hold every mark of ``layout`` as still to be placed."""
        self._breaks = list(layout.column_breaks)
        self._small = list(layout.small_spacer_above)
        self._none = list(layout.no_spacer_above)
        self._close = list(layout.no_gap_after)
        self._song = ""
        self._refused: list[str] = []

    def refuse_unplaced(self) -> None:
        """Refuse the layout when a mark found no place; call it after the last paragraph.

        Raises:
            LayoutError: a mark names a line that is not there, or a blank line that is not.

        """
        left = self._refused + [f"column break at {mark.spot}" for mark in self._breaks]
        left += [f"smaller blank line above {spot}" for spot in self._small]
        left += [f"removed blank line above {spot}" for spot in self._none]
        left += [f"closed gap after {spot}" for spot in self._close]
        if left:
            raise LayoutError("; ".join(f"no place for the {what}" for what in left))

    def _is_at(self, spot: Spot, line: Line, *, is_title: bool) -> bool:
        """Whether ``line``, in the song now being read, is the one ``spot`` names."""
        if _song_name(spot.song) != self._song:
            # gremlin: pardon[equivalent] both callers only ask yes or no, so None is False
            return False
        if spot.line is None:
            return is_title
        first = first_run(line)
        if is_chord_line(line) or (first is not None and not first.bold and first.size == _BODY):
            # Chords or words.
            # gremlin: pardon[equivalent] both callers only ask yes or no, so None is False
            return False
        text = _text(line)
        return text.startswith(spot.line) and not text[len(spot.line) :][:1].isalnum()

    def _take(self, spots: list[Spot], line: Line, *, is_title: bool) -> bool:
        """Remove the first of ``spots`` that names ``line``; return whether there was one."""
        found = next((spot for spot in spots if self._is_at(spot, line, is_title=is_title)), None)
        if found is not None:
            spots.remove(found)
        return found is not None

    def divided(self, paragraph: Paragraph, titles: frozenset[int]) -> list[Paragraph]:
        """Return the next paragraph with its marks placed, divided before each column break.

        ``titles`` holds the index of each of its lines that is a song's title.
        """
        lines: list[Line] = []
        breaks: list[tuple[int, ColumnBreak]] = []
        closed: list[int] = []
        for index, line in enumerate(paragraph.lines):
            is_title = index in titles
            if is_title:
                self._song = _song_name(_text(line))
            has_spacer = bool(lines) and not _text(lines[-1])
            if self._take(self._small, line, is_title=is_title):
                if has_spacer:
                    lines[-1] = replace(lines[-1], break_size=PACKET.spacer_pt)
                else:
                    self._refused.append(f"smaller blank line above {first_words(_text(line))}")
            if self._take(self._none, line, is_title=is_title):
                if has_spacer:
                    lines.pop()
                else:
                    self._refused.append(f"removed blank line above {first_words(_text(line))}")
            for mark in self._breaks:
                if self._is_at(mark.spot, line, is_title=is_title):
                    self._breaks.remove(mark)
                    breaks.append((len(lines), mark))
                    break
            if self._take(self._close, line, is_title=is_title):
                closed.append(len(lines))
            lines.append(line)
        return _split(replace(paragraph, lines=tuple(lines)), breaks, closed)


def _split(
    paragraph: Paragraph, breaks: Sequence[tuple[int, ColumnBreak]], closed: Sequence[int]
) -> list[Paragraph]:
    """Divide ``paragraph`` before each line in ``breaks``; close the gap after ``closed`` lines."""
    parts: list[Paragraph] = []
    rest, offset = paragraph, 0

    def keep(part: Paragraph, start: int) -> None:
        """Add ``part``, which begins at line ``start``, without the blank lines at its end."""
        end = start + len(part.lines)
        after = 0 if any(start <= line < end for line in closed) else part.spacing_after
        lines = tuple(_without_blank_end(part.lines))
        if lines:
            parts.append(replace(part, lines=lines, spacing_after=after))

    for index, mark in breaks:
        if index > offset:
            before, rest = split_paragraph(rest, index - offset)
            keep(before, offset)
        else:
            rest = replace(rest, column_break_before=True)
        if mark.right_column:
            spacer = Line((), PACKET_LARGE_PRINT.spacer_pt)
            parts.append(Paragraph((spacer,), column_break_before=True))
        offset = index
    keep(rest, offset)
    return parts

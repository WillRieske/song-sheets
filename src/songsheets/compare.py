"""Compare two Word sheets: which chords moved and which lines changed (spec section 6).

A chart is compared as it is drawn. The caller renders each file in LibreOffice and passes
the characters Ghostscript read from the PDF; this module joins them to the file's own lines
(``docx_io``), so it knows which line is a chord line and which words sit under it. A chord's
place is how far it starts from a letter of the lyric under it, so a line whose words are
spread differently in the two files still compares chord for chord. A lyrics sheet has no
chords and is compared by its lines alone, with no rendering.

Nothing here renders or writes a file; ``compare_files`` reads the two files it is given. No
message quotes more than the first two words of a line (spec section 7.1).

``_text_of``, ``_plain_runs_bold``, ``_is_chord``, ``_REPEAT_COUNT``, ``_chords_only`` and
``_HOUSE_FONT`` deliberately repeat small private helpers of ``songsheets.check`` (its
``_text_of``, ``_is_bold_line`` and ``_is_regular_line``, ``_is_chord``, the repeat-count rule
of ``is_chord_only``, and its own ``_HOUSE_FONT``), because ``check`` keeps them private; they
must judge a line the same way.
"""

from __future__ import annotations

import difflib
import enum
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets import chords, docx_io, profile
from songsheets.check import Format, is_label, line_place, looks_like_label, numbered_lines
from songsheets.docx_io import Document, DocxError, Line, PageSetup, from_bytes
from songsheets.render.positions import Page


class CompareError(ValueError):
    """Two sheets that cannot be compared; the message names the file and says why."""


class RowKind(enum.Enum):
    """What one row of a sheet is, for comparing it with a row of another sheet."""

    TEXT = "text"
    WORDS = "words"
    CHORDS = "chords"


@dataclass(frozen=True)
class Mark:
    """One word on a chord line: a chord, a bar, a cue word, a repeat count or another word.

    ``left`` is where it starts, in millipoints from the left edge of the column it is in.
    ``chord`` is True for a chord (in letters or numbers) and for a bar line that is not part
    of an italic cue, and False for a cue word, a repeat count (``x2``) and any other word
    (named ``word <n>``).
    """

    name: str
    left: int
    chord: bool = True


@dataclass(frozen=True)
class Row:
    """One row of a sheet: a line of text, a lyric line with its chords, or a chord-only line.

    ``place`` names the row as a rule finding names a line (``line 12 (Lorem ipsum)``).
    ``key`` is what makes two rows the same row: a text line's words, a lyric line's letters
    (spaces and spaced hyphens left out), and nothing for a chord-only line. ``letters`` holds
    where each of those letters starts, in millipoints from its column's left edge. A WORDS
    row has one entry in ``letters`` for each character of ``key``.
    """

    kind: RowKind
    place: str
    key: str
    marks: tuple[Mark, ...] = ()
    letters: tuple[int, ...] = ()


def _text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def text_rows(document: Document) -> tuple[Row, ...]:
    """Return every line of ``document`` that holds text, each as a text row.

    This is how a lyrics sheet is read: it has no chords, so nothing is rendered. Runs of
    white space count as one space, so only a change of words makes two rows differ.
    """
    return tuple(
        Row(RowKind.TEXT, line_place(numbered), " ".join(_text_of(numbered.line).split()))
        for numbered in numbered_lines(document)
        if _text_of(numbered.line).strip()
    )


@dataclass(frozen=True)
class _Columns:
    """Where the columns of a page start, so a drawn position can be made relative to one.

    Columns are equal in width. ``first`` is the left edge of the first column and ``pitch``
    the distance from one column's left edge to the next, both in millipoints. A character
    counts as in a column from ``half_gap`` before the column's edge, since a letter can start
    a little left of the edge it is set against.
    """

    first: int
    pitch: int
    count: int
    half_gap: int

    @classmethod
    def of(cls, page: PageSetup) -> _Columns:
        """Work out the columns of ``page``."""
        scale = profile.TWIPS_TO_MILLIPOINTS
        count = max(page.columns, 1)
        inside = page.page_width - page.margin_left - page.margin_right
        width = (inside - (count - 1) * page.column_gap) // count
        return cls(
            first=page.margin_left * scale,
            pitch=(width + page.column_gap) * scale,
            count=count,
            half_gap=page.column_gap * scale // 2,
        )

    def left_edge(self, left: int) -> int:
        """Return the left edge, in millipoints, of the column a character at ``left`` is in."""
        if self.count == 1:
            return self.first
        index = (left - self.first + self.half_gap) // self.pitch
        return self.first + min(max(index, 0), self.count - 1) * self.pitch


def refuse_footer(document: Document, name: str) -> None:
    """Refuse a file with a page footer, which is a combined file and cannot be compared yet.

    Raises:
        CompareError: The document has a footer; the message names ``name``.

    """
    if document.footer is not None:
        raise CompareError(f"{name}: a file with a page footer cannot be compared yet")


def _line_lefts(document: Document, pages: Sequence[Page], name: str) -> list[list[int]]:
    """Return, for each line of ``document``, where each of its characters was drawn.

    White space is left out on both sides. The characters Ghostscript read from the PDF come
    in the order of the file's own text (measured 2026-12-10 on five Lorem sheets), so the
    two are walked together; each position is in millipoints from its column's left edge.

    Raises:
        CompareError: The drawn characters are not the file's characters, in number or in
            order; the message names the file and the line, never the text.

    """
    columns = _Columns.of(document.page)
    drawn = [char for page in pages for char in page.chars if not char.text.isspace()]
    lefts: list[list[int]] = []
    at = 0
    for numbered in numbered_lines(document):
        found: list[int] = []
        for character in _text_of(numbered.line):
            if character.isspace():
                continue
            if at >= len(drawn) or drawn[at].text != character:
                raise CompareError(
                    f"{name}: line {numbered.number} was not drawn as the file has it, so "
                    "chord positions cannot be read"
                )
            found.append(drawn[at].left - columns.left_edge(drawn[at].left))
            at += 1
        lefts.append(found)
    if at != len(drawn):
        extra = len(drawn) - at
        what = "1 character was" if extra == 1 else f"{extra} characters were"
        verb = "is" if extra == 1 else "are"
        raise CompareError(
            f"{name}: {what} drawn that {verb} not in the file's lines, so chord positions "
            "cannot be read"
        )
    return lefts


def _plain_runs_bold(line: Line) -> bool | None:
    """Say whether a line's worded runs that are not italic are all bold, or none of them is.

    ``True`` is a bold line (a chord line, a label, a title), ``False`` a regular one (a lyric
    line), and ``None`` a line that is mixed or has no such run (a road map line, a note).
    """
    plain = [run.bold for run in line.runs if run.text.strip() and not run.italic]
    if plain and all(plain):
        return True
    if plain and not any(plain):
        return False
    return None


def _is_chord(token: str) -> bool:
    """Whether a word is a chord in letters or in numbers, or a bar line."""
    if token == "|":
        return True
    for parse in (chords.parse_letters, chords.parse_numbers):
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


_REPEAT_COUNT = re.compile(r"[xX][0-9]+")


def _chords_only(words: Sequence[str]) -> bool:
    """Whether every word is a chord or a bar, with a repeat count allowed only at the end.

    As ``check.is_chord_only`` has it: at least one word must be a chord, not a bar, and a
    repeat count (``x2``) counts only as the last word, after at least one chord.
    """
    if len(words) > 1 and _REPEAT_COUNT.fullmatch(words[-1]):
        words = words[:-1]
    return any(word != "|" for word in words) and all(_is_chord(word) for word in words)


def _marks(line: Line, lefts: Sequence[int], *, exact_spelling: bool) -> tuple[Mark, ...]:
    """Return each word of a chord line with where its first character was drawn.

    A word that is not a chord, a bar, a repeat count or part of an italic run (a cue) is
    not named by its text, which may be a song word: its mark is ``word <n>``, ``n`` being its
    place among the line's words, counting from 1. A word counts as italic only when every
    character of it is. A repeat count is a chord's companion and never a song word, so it
    keeps its text. A chord printed ``6-9`` is named ``69``, unless ``exact_spelling`` keeps it.
    """
    text = _text_of(line)
    italic = [run.italic for run in line.runs for _ in run.text]
    marks: list[Mark] = []
    drawn = 0
    for number, found in enumerate(re.finditer(r"\S+", text), start=1):
        word = found.group()
        cue = all(italic[found.start() : found.end()])
        printable = cue or _is_chord(word) or _REPEAT_COUNT.fullmatch(word)
        chord = _is_chord(word) and not cue
        name = word.replace("6-9", "69") if chord and not exact_spelling else word
        marks.append(Mark(name if printable else f"word {number}", lefts[drawn], chord))
        drawn += len(word)
    return tuple(marks)


def _letters(line: Line, lefts: Sequence[int]) -> tuple[str, tuple[int, ...]]:
    """Return a lyric line's letters and where each was drawn.

    A letter is any character of a regular run (not bold, not italic) other than white space
    and a spaced hyphen (a hyphen with white space or the line's edge on each side), so a cue
    after the words, a spread and ``Lo - rem`` for ``Lorem`` change nothing.
    """
    text = _text_of(line)
    regular = [not (run.bold or run.italic) for run in line.runs for _ in run.text]
    kept: list[str] = []
    places: list[int] = []
    drawn = 0
    for index, character in enumerate(text):
        if character.isspace():
            continue
        alone = (index == 0 or text[index - 1].isspace()) and (
            index + 1 == len(text) or text[index + 1].isspace()
        )
        if regular[index] and not (character == "-" and alone):
            kept.append(character)
            places.append(lefts[drawn])
        drawn += 1
    return "".join(kept), tuple(places)


def chart_rows(
    document: Document, pages: Sequence[Page], name: str, *, exact_spelling: bool = False
) -> tuple[Row, ...]:
    """Return a chart's rows: text lines, lyric lines with their chords, chord-only lines.

    ``pages`` are the characters of ``document`` as LibreOffice drew it, and ``name`` is the
    file's name for an error message. A bold line that is not a label, directly over a
    regular line, is a chord line: the two make one row. A bold line of nothing but chords
    and bars with no lyric under it is a chord-only row. Every other line that holds text is
    a text row; empty lines are left out.

    The marks of a chord line are named by their words, except that a word which is not a
    chord, a bar, a repeat count or italic is named ``word <n>`` (see ``_marks``), so a bold
    phrase over a lyric never prints song words. ``6-9`` and ``69`` are one chord in two
    spellings, and both are named ``69``. With ``exact_spelling`` each is named as it is
    printed: ``sheets build`` asks whether the page already prints what the build would print.

    A chord line at the bottom of one column and its lyric at the top of the next are one
    row: lines are paired by their order in the file, and each position is measured from its
    own column. A line LibreOffice wraps is not handled: the characters after the wrap are
    measured from the column's edge again.

    Raises:
        CompareError: The file has a footer (a combined file, which cannot be compared yet),
            or ``pages`` are not this document's characters.

    """
    refuse_footer(document, name)
    lines = numbered_lines(document)
    lefts = _line_lefts(document, pages, name)
    rows: list[Row] = []
    index = 0
    while index < len(lines):
        current = index
        numbered = lines[current]
        text = _text_of(numbered.line)
        if not text.strip():
            index += 1
            continue
        plain = "".join(run.text for run in numbered.line.runs if not run.italic)
        chord_line = _plain_runs_bold(numbered.line) is True and not (
            is_label(plain) or looks_like_label(plain)
        )
        below = lines[current + 1] if current + 1 < len(lines) else None
        joined = (
            below
            if chord_line and below is not None and _plain_runs_bold(below.line) is False
            else None
        )
        index += 2 if joined is not None else 1
        if joined is not None:
            key, letters = _letters(joined.line, lefts[current + 1])
            marks = _marks(numbered.line, lefts[current], exact_spelling=exact_spelling)
            rows.append(Row(RowKind.WORDS, line_place(joined), key, marks, letters))
        elif chord_line and _chords_only(plain.split()):
            marks = _marks(numbered.line, lefts[current], exact_spelling=exact_spelling)
            rows.append(Row(RowKind.CHORDS, line_place(numbered), "", marks))
        else:
            rows.append(Row(RowKind.TEXT, line_place(numbered), " ".join(text.split())))
    return tuple(rows)


@dataclass(frozen=True)
class Moved:
    """A mark that is in both sheets but not in the same place.

    ``millipoints`` is how far right of its place in the reference sheet it starts (negative:
    left), measured from the same letter of the lyric in both. ``chord`` is the mark's own
    (see ``Mark``): False for a cue word, a repeat count or another word on a chord line.
    """

    place: str
    name: str
    millipoints: int
    chord: bool = True


@dataclass(frozen=True)
class Noted:
    """A chord or a line that only one of the two sheets has, or a line that changed."""

    place: str
    name: str = ""


@dataclass(frozen=True)
class Comparison:
    """How a sheet differs from a reference sheet.

    ``moved`` holds every mark (a chord, or a cue word, repeat count or other word on a chord
    line) that is not exactly where the reference has it, however little. Chords are counted
    and measured apart from the other marks: ``largest`` and the ``largest move`` line are of
    chords only, and ``summary`` counts cue words separately, but a cue word that moved past
    the allowance still makes two charts differ. ``added`` and ``lines_added`` are in the
    sheet only, ``removed`` and ``lines_removed`` in the reference only; ``lines_changed`` are
    lines that differ, whose chords are then not compared. Every place is the sheet's line
    number except in ``removed`` and ``lines_removed``, which are the reference's.
    """

    moved: tuple[Moved, ...] = ()
    added: tuple[Noted, ...] = ()
    removed: tuple[Noted, ...] = ()
    lines_changed: tuple[Noted, ...] = ()
    lines_added: tuple[Noted, ...] = ()
    lines_removed: tuple[Noted, ...] = ()

    def over(self, allowance: int = profile.ALLOWANCE) -> tuple[Moved, ...]:
        """Return the marks (chords or not) that moved more than ``allowance`` millipoints."""
        return tuple(move for move in self.moved if abs(move.millipoints) > allowance)

    @property
    def largest(self) -> int:
        """The largest move of a chord in millipoints, without its direction; 0 when none moved.

        A cue word, a repeat count or another word that moved is not counted.
        """
        return max((abs(move.millipoints) for move in self.moved if move.chord), default=0)

    @property
    def same(self) -> bool:
        """Whether nothing differs: no mark moved past the allowance, and nothing else at all.

        A cue word that moved past the allowance counts as much as a chord.
        """
        return not (
            self.over()
            or self.added
            or self.removed
            or self.lines_changed
            or self.lines_added
            or self.lines_removed
        )

    def summary(self) -> str:
        """Say what differs in one line: ``3 chords moved, 2 cue words moved, 1 line changed``.

        Chords that moved and other marks that moved (cue words, repeat counts) are counted
        apart. Only the moves past the allowance are counted; the smaller ones are not. A
        comparison with nothing different is ``the same``.
        """
        over = self.over()
        counts = (
            (sum(1 for move in over if move.chord), "chord", "moved"),
            (sum(1 for move in over if not move.chord), "cue word", "moved"),
            (len(self.added), "chord", "added"),
            (len(self.removed), "chord", "removed"),
            (len(self.lines_changed), "line", "changed"),
            (len(self.lines_added), "line", "added"),
            (len(self.lines_removed), "line", "removed"),
        )
        parts = [f"{n} {what}{'s' if n > 1 else ''} {verb}" for n, what, verb in counts if n]
        return ", ".join(parts) or "the same"

    def lines(self, *, show_all: bool = False) -> list[str]:
        """Return the comparison as printed lines: :meth:`notes`, then the summary."""
        return [*self.notes(show_all=show_all), self.summary()]

    def notes(
        self,
        *,
        show_all: bool = False,
        changed: str = "the line changed; any chords on it were not compared",
    ) -> list[str]:
        """Return the lines that say what differs, without the summary.

        Each mark that moved more than the allowance (a chord prints as ``C moved 3.34 pt
        right``, a cue word or repeat count as ``cue word 2nd moved ...``, and another word on
        a chord line as ``word 3 moved ...``), then the largest move of a chord, printed when
        any chord moved at all, then the count of every smaller move, then the chords only one
        sheet has (removed ones before added ones), then the lines that changed or only one
        sheet has. ``show_all`` lists the smaller moves too, which the summary does not count.
        ``changed`` is what is said of a line whose text changed.
        """
        over = self.over()
        listed = self.moved if show_all else over
        printed = [
            f"  {move.place}: {_mark_name(move)} moved {_points(abs(move.millipoints))} "
            f"{'right' if move.millipoints > 0 else 'left'}"
            for move in listed
        ]
        if any(move.chord for move in self.moved):
            printed.append(f"  largest move: {_points(self.largest)}")
        smaller = len(self.moved) - len(over)
        if smaller and not show_all:
            printed.append(
                f"  {smaller} smaller move{'s' if smaller > 1 else ''} "
                f"({_points(profile.ALLOWANCE)} or less) not listed; --all lists them"
            )
        printed.extend(f"  {note.place}: {note.name} removed" for note in self.removed)
        printed.extend(f"  {note.place}: {note.name} added" for note in self.added)
        printed.extend(f"  {note.place}: {changed}" for note in self.lines_changed)
        printed.extend(f"  {note.place}: line added" for note in self.lines_added)
        printed.extend(f"  {note.place}: line removed" for note in self.lines_removed)
        return printed


def _mark_name(move: Moved) -> str:
    """Name a moved mark: a chord by itself, a ``word <n>`` mark as it is, else ``cue word``."""
    if move.chord or re.fullmatch(r"word \d+", move.name):
        return move.name
    return f"cue word {move.name}"


def _points(millipoints: int) -> str:
    """Write a distance in points to two places, rounded up: 801 millipoints is ``0.81 pt``.

    Rounding up means a move past the allowance never prints as the allowance itself.
    """
    hundredths = -(-millipoints // 10)
    return f"{hundredths // 100}.{hundredths % 100:02d} pt"


def _anchor(left: int, letters: Sequence[int]) -> int:
    """Return the index of the letter that starts nearest ``left``; a tie goes to the earlier."""
    return min(range(len(letters)), key=lambda index: (abs(letters[index] - left), index))


def _compare_marks(
    reference: Row, sheet: Row, moved: list[Moved], added: list[Noted], removed: list[Noted]
) -> None:
    """Compare the chords of two rows that are the same row, adding what differs to the lists.

    Chords are paired by name, in order, so two chords of the same name side by side are
    paired in order: a removed first ``G`` of ``G G C`` reads as the second one removed. A
    paired chord's place is measured from the letter nearest it in the reference, and from
    that same letter in the sheet. It is measured from the column's left edge instead on a row
    with no letters (a chord-only line) and when the two rows do not have the same number of
    letters.
    """
    matcher = difflib.SequenceMatcher(
        None, [m.name for m in reference.marks], [m.name for m in sheet.marks], autojunk=False
    )
    from_letter = bool(reference.letters) and len(reference.letters) == len(sheet.letters)
    for tag, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if tag != "equal":
            removed.extend(Noted(reference.place, m.name) for m in reference.marks[old_from:old_to])
            added.extend(Noted(sheet.place, m.name) for m in sheet.marks[new_from:new_to])
            continue
        for old, new in zip(
            reference.marks[old_from:old_to], sheet.marks[new_from:new_to], strict=True
        ):
            before, after = old.left, new.left
            if from_letter:
                letter = _anchor(old.left, reference.letters)
                before -= reference.letters[letter]
                after -= sheet.letters[letter]
            if after != before:
                moved.append(Moved(sheet.place, new.name, after - before, new.chord))


def compare_rows(reference: Sequence[Row], sheet: Sequence[Row]) -> Comparison:
    """Return how the rows of ``sheet`` differ from the rows of ``reference``.

    Rows are paired by kind and key, in order. Two rows with the same key have their chords
    compared. Where a run of rows differs, the rows are paired in order as changed lines and
    any left over are added or removed lines.
    """
    moved: list[Moved] = []
    added: list[Noted] = []
    removed: list[Noted] = []
    changed: list[Noted] = []
    lines_added: list[Noted] = []
    lines_removed: list[Noted] = []
    matcher = difflib.SequenceMatcher(
        None,
        [(row.kind, row.key) for row in reference],
        [(row.kind, row.key) for row in sheet],
        autojunk=False,
    )
    for tag, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if tag == "equal":
            for old, new in zip(reference[old_from:old_to], sheet[new_from:new_to], strict=True):
                _compare_marks(old, new, moved, added, removed)
            continue
        paired = min(old_to - old_from, new_to - new_from)
        changed.extend(Noted(row.place) for row in sheet[new_from : new_from + paired])
        lines_added.extend(Noted(row.place) for row in sheet[new_from + paired : new_to])
        lines_removed.extend(Noted(row.place) for row in reference[old_from + paired : old_to])
    return Comparison(
        moved=tuple(moved),
        added=tuple(added),
        removed=tuple(removed),
        lines_changed=tuple(changed),
        lines_added=tuple(lines_added),
        lines_removed=tuple(lines_removed),
    )


@dataclass(frozen=True)
class Difference:
    """Whether an existing file is the document about to be written, and how it differs.

    ``lines`` holds only differing lines, never a summary such as ``the same``, and is empty
    only when ``same`` is true.
    """

    same: bool
    lines: tuple[str, ...] = ()


_FORMAT_ONLY = "the words are the same; the formatting or the page setup differs"
_FOOTER = "the page footer differs"


def document_difference(existing: Document, built: Document) -> Difference:
    """Say whether ``existing`` is ``built``, from the files' content and with no rendering.

    This is how a combined file, which has a page footer, is judged "there and the same"
    (spec section 4.3). The two are the same when their paragraphs, page setup and footer
    are equal. Otherwise the lines whose words changed are listed; a difference in
    formatting or page setup alone is said in words, and a differing footer is named.
    A file an editor has opened and saved may read as different though it looks the same:
    that errs toward keeping the user's file.

    Line numbers: ``N`` in ``line N`` counts the lines of the existing file for a changed or
    added line, and the lines of the new build for a removed line. A line the existing file
    has and the build does not is ``added``; a line only the build has is ``removed``.

    ``Document.left_behind`` is left out of equality, so a file with something the model
    drops (a picture added by hand) reads as the same.
    """
    if existing == built:
        return Difference(True)
    comparison = compare_rows(text_rows(built), text_rows(existing))
    # A combined chords file holds its chords as text, so a changed line is the chord edit too.
    lines = [] if comparison.same else comparison.notes(show_all=True, changed="the line changed")
    if existing.footer != built.footer:
        lines.append(_FOOTER)
    if not lines:
        lines.append(_FORMAT_ONLY)
    return Difference(False, tuple(lines))


_HOUSE_FONT = "Arial"  # the font Run defaults to; repeats the private one in check
_LineFormat = tuple[tuple[tuple[float, bool, bool, bool, str], ...], float, bool, bool]


def _line_format(line: Line) -> _LineFormat:
    """Return how a line is set: its worded runs' formats (equal neighbours merged), its break.

    A run of spaces only is left out: spaces only position text (spec of 2026-12-20,
    section 4), and a chart's positions are judged by the drawn comparison.
    """
    formats: list[tuple[float, bool, bool, bool, str]] = []
    for run in line.runs:
        if not run.text.strip(" "):
            continue
        found = (run.size, run.bold, run.italic, run.superscript, run.font)
        if not formats or formats[-1] != found:
            formats.append(found)
    return tuple(formats), line.break_size, line.break_bold, line.break_italic


def _describe_line(found: _LineFormat) -> str:
    """Name a line's format: ``bold 12 pt, break regular 12 pt`` or ``blank line (7 pt)``.

    A blank line is described by its break alone, with ``bold`` or ``italic`` in front when
    the break has them (``blank line (bold 7 pt)``), so two blank lines that differ only
    there are not described alike.
    """
    formats, size, bold, italic = found
    if not formats:
        look = Format(size, bold, italic).describe().removeprefix("regular ")
        return f"blank line ({look})"
    named = [
        Format(run_size, run_bold, run_italic, superscript).describe()
        + ("" if font == _HOUSE_FONT else f" in {font}")
        for run_size, run_bold, run_italic, superscript, font in formats
    ]
    return f"{', '.join(named)}, break {Format(size, bold, italic).describe()}"


def format_difference(existing: Document, built: Document) -> tuple[str, ...]:
    """Return each way ``existing`` is set differently from ``built``; empty when none is.

    Called once the words (and a chart's chords) are found the same (spec of 2026-12-20,
    section 4). Lines are paired by number when both have as many, blank lines included;
    paragraphs likewise; then the page setup and the footer. ``N`` in ``line N`` counts the
    existing file's lines, and ``paragraph N`` its paragraphs, both from 1.
    """
    found: list[str] = []
    old_lines, new_lines = numbered_lines(existing), numbered_lines(built)
    if len(old_lines) != len(new_lines):
        found.append(
            f"the lines are split differently ({len(old_lines)} lines in your file, "
            f"{len(new_lines)} in this build)"
        )
    else:
        for old, new in zip(old_lines, new_lines, strict=True):
            mine, theirs = _line_format(old.line), _line_format(new.line)
            if mine != theirs:
                found.append(
                    f"line {old.number}: {_describe_line(mine)} in your file, "
                    f"{_describe_line(theirs)} in this build"
                )
    if len(existing.paragraphs) != len(built.paragraphs):
        found.append("the paragraphs are split differently")
    else:
        pairs = zip(existing.paragraphs, built.paragraphs, strict=True)
        for number, (old_paragraph, new_paragraph) in enumerate(pairs, start=1):
            if (old_paragraph.line_spacing, old_paragraph.spacing_after) != (
                new_paragraph.line_spacing,
                new_paragraph.spacing_after,
            ):
                found.append(f"paragraph {number}: the spacing differs")
            if old_paragraph.column_break_before != new_paragraph.column_break_before:
                found.append(f"paragraph {number}: a column break differs")
    if existing.page != built.page:
        found.append("the page setup differs")
    if existing.footer != built.footer:
        found.append(_FOOTER)
    return tuple(found)


def _read(path: Path) -> tuple[bytes, Document]:
    """Read one file and return its bytes and the Word document they hold.

    A tab in the text is read as a space. A file larger than ``docx_io.MAX_FILE_BYTES`` is
    refused before it is read.

    Raises:
        CompareError: The file is too large, cannot be read, or is not a Word file; the
            message names the path.

    """
    label = str(path)
    try:
        if path.stat().st_size > docx_io.MAX_FILE_BYTES:
            raise CompareError(
                f"{label}: the file is larger than {docx_io.MAX_FILE_BYTES} bytes, "
                "so it was not read"
            )
        data = path.read_bytes()
    except OSError as error:
        raise CompareError(
            f"{label}: could not read the file: {error.strerror or error}"
        ) from error
    try:
        return data, from_bytes(data, label, tab_text=" ")
    except DocxError as error:
        raise CompareError(str(error)) from error


def compare_files(
    reference: Path,
    sheet: Path,
    *,
    chart: bool,
    draw: Callable[[Path], Sequence[Page]],
) -> Comparison:
    """Read two ``.docx`` files and return how ``sheet`` differs from ``reference``.

    Both files are read and parsed first, so a file that is not a Word file is refused even
    when the two are byte for byte equal. Two files with the same bytes are then the same,
    and nothing is drawn. Otherwise a ``chart`` is compared as it is drawn: ``draw`` is called
    once for each file, reference first, and returns its pages of characters (the caller
    renders, and picks the folder and the LibreOffice profile). A chart with a footer is
    refused before anything is drawn. A lyrics sheet (``chart`` false) is compared by its
    lines, and ``draw`` is not called. Whatever ``draw`` raises comes out unchanged.

    Raises:
        CompareError: A file cannot be read as a Word file, or cannot be compared (see
            :func:`chart_rows`). The message names the file by its path.

    """
    old_bytes, old = _read(reference)
    new_bytes, new = _read(sheet)
    if old_bytes == new_bytes:
        return Comparison()
    if not chart:
        return compare_rows(text_rows(old), text_rows(new))
    refuse_footer(old, str(reference))
    refuse_footer(new, str(sheet))
    return compare_rows(
        chart_rows(old, draw(reference), str(reference)),
        chart_rows(new, draw(sheet), str(sheet)),
    )

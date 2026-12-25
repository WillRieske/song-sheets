"""Check a Word song sheet against the house format (rules document section 6).

The kind of sheet is taken from the file name (spec section 4.3, ``sheets check``), or for a
plain ``- lyrics`` beside a ``- PPT lyrics`` sheet from its folder, and the rule set depends on
it. A single chart or lyrics sheet is one paragraph with no column break.
A chart may have one column break: before a section whose cue starts ``modulate to`` (a
keyed chart) or ``modulate up`` / ``modulate down`` (a numbers chart) when it changes key
(rules document 2.4, item 1b), or directly before a section label to keep that section
together (rules document 2.8, item 3). A combined file has many paragraphs and may have
column breaks (rules document 3A, items 2 and 9). Findings name the rule and the line,
and quote no more than the first two words of a line (spec rule 7.1).
"""

from __future__ import annotations

import enum
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePath

from songsheets import chords, profile
from songsheets.docx_io import Document, DocxError, Line, PageSetup, Run, read_docx
from songsheets.files import WORD_LOCK_PREFIX
from songsheets.profile import SheetProfile


class CheckError(ValueError):
    """A file that cannot be checked; the message names the file and the reason."""


class Sheet(enum.Enum):
    """The kinds of sheet the checker knows, each named as the output names it."""

    NUMBERS_CHART = "numbers chart"
    KEYED_CHART = "keyed chart"
    SLIDE_LYRICS = "slide lyrics sheet"
    CONGREGATION_LYRICS = "congregation lyrics sheet"
    COMBINED_CHORDS = "combined chords file"
    COMBINED_LYRICS = "combined lyrics file"


_CHARTS = (Sheet.NUMBERS_CHART, Sheet.KEYED_CHART)
_COMBINED = (Sheet.COMBINED_CHORDS, Sheet.COMBINED_LYRICS)


@dataclass(frozen=True)
class Kind:
    """What a file is taken to be: the sheet, large print or not, and a keyed chart's keys."""

    sheet: Sheet
    large_print: bool = False
    keys: tuple[str, ...] = ()

    @property
    def is_chart(self) -> bool:
        """Whether the file is a single numbers or keyed chart."""
        return self.sheet in _CHARTS

    @property
    def is_combined(self) -> bool:
        """Whether the file is a combined chords or combined lyrics file."""
        return self.sheet in _COMBINED

    @property
    def profile(self) -> SheetProfile:
        """The profile whose sizes and page setup the file is checked against."""
        if self.is_chart:
            return profile.CHART_LARGE_PRINT if self.large_print else profile.CHART
        if self.sheet is Sheet.SLIDE_LYRICS:
            return profile.SLIDE_LYRICS
        if self.sheet is Sheet.CONGREGATION_LYRICS:
            return profile.CONGREGATION_LYRICS
        if self.sheet is Sheet.COMBINED_LYRICS:
            return profile.PACKET_LYRICS
        return profile.PACKET_LARGE_PRINT if self.large_print else profile.PACKET

    def describe(self) -> str:
        """Name the kind as the output prints it: ``keyed chart in G,A (large print)``."""
        text = self.sheet.value
        if self.keys:
            text += " in " + ",".join(self.keys)
        return text + (" (large print)" if self.large_print else "")


_TRAILING_NOTE = re.compile(r"\s*\(([^()]*)\)\s*$")
_COMBINED_STEM = re.compile(r"\d{1,2}-\d{1,2}-\d{2} (chords|lyrics)", re.IGNORECASE)
_NOTE_WORDS = r"(?i:capo \d+|short)"
_KEY_PART = re.compile(rf"([A-G][#b]?m?)(?: {_NOTE_WORDS})*")
_NOTE_PART = re.compile(rf"{_NOTE_WORDS}(?: {_NOTE_WORDS})*")


def _check_lyrics_notes(name: str, notes: Sequence[str]) -> None:
    """Refuse a lyrics name that says large print, which is for charts only.

    Any other note is accepted, as on a chart's name: an arrangement, ``no <section>``,
    ``new`` (spec of 2026-12-20, decision B10).

    Raises:
        CheckError: A note is ``large print``. The message starts with ``name``.

    """
    if "large print" in notes:
        raise CheckError(f"{name}: large print is for charts only, not for a lyrics sheet")


def _keys_of(tail: str) -> tuple[str, ...]:
    """Return the keys a name's tail gives, or ``()`` when the whole tail is not a key tail.

    A key tail is comma-separated parts: the first a key, each other part a key or only note
    words; a key may be followed by note words (``capo 2``, ``short``). Anything else makes the
    tail part of the song's title.
    """
    keys: list[str] = []
    for position, part in enumerate(tail.split(",")):
        part = part.strip()
        match = _KEY_PART.fullmatch(part)
        if match is not None:
            keys.append(match.group(1))
        elif position == 0 or _NOTE_PART.fullmatch(part) is None:
            return ()
    return tuple(keys)


def strip_notes(stem: str) -> tuple[str, list[str]]:
    """Split the notes in parentheses off the end of a file name's stem.

    Returns the stem without them and the notes, lower case with spaces collapsed; each
    comma-separated part of a parenthesis is one note, and the last parenthesis comes first:
    ``Lorem - G (Blues, no  bridge)`` gives ``("Lorem - G", ["blues", "no bridge"])``.
    """
    notes: list[str] = []
    while (match := _TRAILING_NOTE.search(stem)) is not None:
        notes.extend(" ".join(part.lower().split()) for part in match.group(1).split(","))
        stem = stem[: match.start()]
    return stem, notes


def kind_from_name(name: str) -> Kind:
    """Return the kind of sheet a file name says it is (rules document section 5).

    The part after the last `` - `` counts only when all of it is a kind's tail; anything else is
    part of the song's title. ``<Song> - #`` is a numbers chart; ``<Song> - G`` or ``- D,E`` (or
    ``- D, E``) a keyed chart, a key optionally followed by ``capo N`` or ``short`` (``- G capo
    3``, ``- G,A capo 2``); ``<Song> - lyrics`` and the older ``- PPT lyrics`` a slide lyrics
    sheet; ``- lyrics (congregation sheet)`` a congregation lyrics sheet (a lyrics name takes any
    note but ``large print``); ``<m-d-yy> chords`` and ``<m-d-yy> lyrics`` combined files. Notes
    in parentheses at the end (``(large print)``, ``(blues, no bridge)``) are read for ``large
    print`` and ``congregation sheet`` only; large print applies to charts and the combined
    chords file. Letter case is ignored except in a key. ``name`` may be a whole path; only its
    last part is read.

    Raises:
        CheckError: The name does not end in ``.docx``, or is none of the shapes above. The
            message starts with ``name``.

    """
    path = PurePath(name)
    if path.suffix.lower() != ".docx":
        raise CheckError(f"{name}: not a .docx file")
    stem, notes = strip_notes(path.stem)
    large_print = "large print" in notes
    combined = _COMBINED_STEM.fullmatch(stem.strip())
    if combined is not None:
        if combined.group(1).lower() == "chords":
            return Kind(Sheet.COMBINED_CHORDS, large_print=large_print)
        _check_lyrics_notes(name, notes)
        return Kind(Sheet.COMBINED_LYRICS)
    _, dash, tail = stem.rpartition(" - ")
    tail = " ".join(tail.split())
    if dash and tail:
        lowered = tail.lower()
        if lowered in ("lyrics", "ppt lyrics"):
            _check_lyrics_notes(name, notes)
            if "congregation sheet" in notes:
                return Kind(Sheet.CONGREGATION_LYRICS)
            return Kind(Sheet.SLIDE_LYRICS)
        if tail == "#":
            return Kind(Sheet.NUMBERS_CHART, large_print=large_print)
        keys = _keys_of(tail)
        if keys:
            return Kind(Sheet.KEYED_CHART, large_print=large_print, keys=keys)
    raise CheckError(
        f"{name}: the kind of sheet is not known from the name; check reads "
        "'<Song> - #', '<Song> - <key>', '<Song> - lyrics', "
        "'<Song> - lyrics (congregation sheet)', '<m-d-yy> chords' and '<m-d-yy> lyrics'"
    )


def is_ppt_lyrics_name(name: str) -> bool:
    """Return whether ``name`` ends in ``- PPT lyrics``, notes in parentheses aside.

    Letter case and repeated spaces are ignored, as ``kind_from_name`` ignores them (spec of
    2026-12-20, decision B13). This is the one definition of the test; ``sheets build`` uses it too.
    """
    path = PurePath(name)
    if path.suffix.lower() != ".docx":
        return False
    stem, _ = strip_notes(path.stem)
    _, dash, tail = stem.rpartition(" - ")
    return bool(dash) and " ".join(tail.lower().split()) == "ppt lyrics"


def has_ppt_lyrics_sheet(folder: Path) -> bool:
    """Return whether ``folder`` holds a slide lyrics sheet named ``- PPT lyrics``.

    Only regular files count; Word's ``~$`` owner files and names ``kind_from_name`` refuses
    are passed over (spec of 2026-12-20, decision B13).

    Raises:
        OSError: the folder cannot be listed.

    """
    for entry in folder.iterdir():
        if (
            entry.name.startswith(WORD_LOCK_PREFIX)
            or not is_ppt_lyrics_name(entry.name)
            or not entry.is_file()
        ):
            continue
        try:
            kind = kind_from_name(entry.name)
        except CheckError:
            continue
        if kind.sheet is Sheet.SLIDE_LYRICS:
            return True
    return False


def kind_from_path(path: Path) -> tuple[Kind, bool]:
    """Return the kind of sheet ``path`` is, and whether its folder decided it.

    The name gives the kind (``kind_from_name``), except that a slide lyrics sheet with the
    plain ``lyrics`` tail beside a ``- PPT lyrics`` sheet is a congregation lyrics sheet: in an
    older folder ``- lyrics`` is the congregation sheet (spec of 2026-12-20, decision B13). The
    flag is True only in that case.

    Raises:
        CheckError: The name gives no kind, or the folder cannot be listed. The message names
            the file or the folder.

    """
    kind = kind_from_name(str(path))
    if kind.sheet is not Sheet.SLIDE_LYRICS or is_ppt_lyrics_name(path.name):
        return kind, False
    try:
        beside = has_ppt_lyrics_sheet(path.parent)
    except OSError as error:
        reason = error.strerror or str(error)
        raise CheckError(f"{path.parent}: the folder cannot be listed: {reason}") from error
    if beside:
        return Kind(Sheet.CONGREGATION_LYRICS), True
    return kind, False


@dataclass(frozen=True)
class Finding:
    """One rule break: the rules document item, where it is, and what is wrong."""

    rule: str
    where: str
    message: str

    def __str__(self) -> str:
        """Print the finding as one line: ``line 12: ... (rules 6.3)``."""
        return f"{self.where}: {self.message} (rules {self.rule})"


@dataclass(frozen=True)
class Format:
    """The parts of a run's format the house format sets: size in points and three toggles."""

    size: float
    bold: bool = False
    italic: bool = False
    superscript: bool = False

    @classmethod
    def of(cls, run: Run) -> Format:
        """Return the format of ``run``."""
        return cls(run.size, run.bold, run.italic, run.superscript)

    def describe(self) -> str:
        """Name the format in words: ``bold italic superscript 11 pt`` or ``regular 12 pt``."""
        words = [
            word
            for word, on in (
                ("bold", self.bold),
                ("italic", self.italic),
                ("superscript", self.superscript),
            )
            if on
        ]
        return f"{' '.join(words) or 'regular'} {self.size:g} pt"


def allowed_formats(kind: Kind) -> frozenset[Format]:
    """Return every run format a sheet of this kind may use (rules document sections 2-4).

    Built from the kind's profile, so a large print chart allows its own sizes. A chart allows
    the title, authors, road map, tempo, labels, chords and lyrics (bold or regular body size,
    bold superscript), the small words (``sus``, ``maj``, ``add``), the instrumental note
    (bold italic and italic body size, 2.7), the cue and the CCLI line; a large print chart
    also the cue's superscript ordinal ending (2.5 item 3: on the line in a regular chart,
    superscript in large print, the user's answer of 2026-12-08). A slide lyrics sheet allows
    the title, authors, verse and chorus, repeat marker, blank-slide note and CCLI line; a
    congregation sheet the same without the marker and note. Fine spaces are judged apart
    (``check_runs``).

    Raises:
        ValueError: The kind is a combined file, whose run formats are not checked yet, or
            a chart's profile has no small word or cue size.

    """
    if kind.is_combined:
        raise ValueError(f"run formats of a {kind.sheet.value} are not checked yet")
    sheet = kind.profile
    formats = {
        Format(sheet.title_pt, bold=True),
        Format(sheet.authors_pt, italic=True),
        Format(sheet.body_pt),
        Format(sheet.body_pt, bold=True),
        Format(sheet.ccli_pt),
    }
    if kind.is_chart:
        small_word_pt, cue_pt = sheet.small_word_pt, sheet.cue_pt
        if small_word_pt is None or cue_pt is None:
            raise ValueError(f"the {sheet.name} profile has no small word or cue size")
        formats |= {
            Format(sheet.body_pt, bold=True, superscript=True),
            Format(small_word_pt, bold=True),
            Format(sheet.body_pt, bold=True, italic=True),
            Format(sheet.body_pt, italic=True),
            Format(cue_pt, bold=True, italic=True),
        }
        if kind.large_print:
            formats.add(Format(cue_pt, bold=True, italic=True, superscript=True))
    if sheet.repeat_marker_pt is not None:
        formats.add(Format(sheet.repeat_marker_pt, bold=True))
    if sheet.blank_slide_note_pt is not None:
        formats.add(Format(sheet.blank_slide_note_pt, italic=True))
    return frozenset(formats)


# ---------- the file as a whole ----------

_LEFT_BEHIND_RULES: dict[str, str] = {
    "tabs": "6.4",
    "tables": "6.4",
    "page breaks": "6.4",
    "section breaks": "6.1",
    "sizes out of range": "6.3",
    "page setup out of range": "6.2",
    "underlined text": "1.3 item 2",
    "colored text": "1.3 item 2",
    "highlights": "1.3 item 2",
    "capitals": "1.3 item 2",
    "strikethrough": "1.3 item 2",
    "subscript": "1.3 item 2",
    "hidden text": "1.3 item 2",
    "alignment": "1.2 item 2",
    "indents": "1.2 item 2",
    "space before": "1.2 item 2",
    "fixed line heights": "1.2 item 2",
}
"""The rules item each ``Document.left_behind`` key breaks; any other key breaks 1.2 item 3."""


def _inches(twips: int) -> str:
    """Write a length in twentieths of a point as inches, ``0.2 in (288)``."""
    return f"{twips / 1440:g} in ({twips})"


def check_page(page: PageSetup, kind: Kind) -> list[Finding]:
    """Compare the page size, margins and columns with the kind's profile (rules 6, item 2).

    A combined chords file has the packet's page (rules 3A item 1) and a combined lyrics file
    its own (3A item 11).
    """
    wanted = kind.profile
    lengths = (
        ("page width", page.page_width, wanted.page_width),
        ("page height", page.page_height, wanted.page_height),
        ("top margin", page.margin_top, wanted.margin_top),
        ("bottom margin", page.margin_bottom, wanted.margin_bottom),
        ("left margin", page.margin_left, wanted.margin_left),
        ("right margin", page.margin_right, wanted.margin_right),
    )
    findings: list[Finding] = []
    for words, found, expected in lengths:
        if found != expected:
            message = f"{words} is {_inches(found)}; the rules say {_inches(expected)}"
            findings.append(Finding("6.2", "page setup", message))
    if page.columns != wanted.columns:
        plural = "" if page.columns == 1 else "s"
        message = f"{page.columns} column{plural}; the rules say {wanted.columns}"
        findings.append(Finding("6.2", "page setup", message))
    if page.column_gap != wanted.column_gap:
        message = (
            f"column gap is {_inches(page.column_gap)}; the rules say {_inches(wanted.column_gap)}"
        )
        findings.append(Finding("6.2", "page setup", message))
    return findings


def check_footer(document: Document, kind: Kind) -> list[Finding]:
    """Check the footer: none on a single sheet (1.1), the license line on a combined file (1.5).

    The license text is Arial and not bold (rules document 6, item 3). The license number
    itself is never printed.
    """
    footer = document.footer
    if not kind.is_combined:
        if footer is None:
            return []
        return [Finding("1.1", "footer", "a single sheet has no footer")]
    if footer is None:
        return [Finding("1.5 item 4", "footer", "a combined file needs the license footer")]
    findings: list[Finding] = []
    wanted = kind.profile
    text = "".join(run.text for run in footer.center).strip()
    if not text.startswith("CCLI License #"):
        findings.append(
            Finding("1.5 item 4", "footer", "the footer does not start 'CCLI License #'")
        )
    sizes = {run.size for run in footer.center}
    if sizes and sizes != {wanted.footer_license_pt}:
        found = ", ".join(f"{size:g}" for size in sorted(sizes))
        findings.append(
            Finding(
                "1.5 item 4",
                "footer",
                f"the license text is {found} pt; the rules say {wanted.footer_license_pt:g} pt",
            )
        )
    fonts = sorted({run.font for run in footer.center if run.font != _HOUSE_FONT})
    if fonts:
        findings.append(
            Finding("6.3", "footer", f"the license text is in {', '.join(fonts)}, not Arial")
        )
    if any(run.bold for run in footer.center):
        findings.append(Finding("1.5 item 4", "footer", "the license text is bold"))
    if footer.page_number_size is None:
        findings.append(Finding("1.5 item 4", "footer", "the footer has no page number"))
    elif footer.page_number_size != wanted.footer_page_number_pt:
        findings.append(
            Finding(
                "1.5 item 4",
                "footer",
                f"the page number is {footer.page_number_size:g} pt; "
                f"the rules say {wanted.footer_page_number_pt:g} pt",
            )
        )
    return findings


def check_left_behind(document: Document) -> list[Finding]:
    """Report everything ``docx_io`` counted that the house format never uses, one per key."""
    return [
        Finding(_LEFT_BEHIND_RULES.get(key, "1.2 item 3"), "file", f"{key}: {count} in the file")
        for key, count in sorted(document.left_behind.items())
        if count
    ]


# ---------- lines ----------


@dataclass(frozen=True)
class NumberedLine:
    """A line with its number in the whole file (from 1) and its paragraph's index (from 0)."""

    number: int
    paragraph: int
    line: Line


def numbered_lines(document: Document) -> list[NumberedLine]:
    """Return every line of the file in order, numbered from 1 across paragraphs."""
    found: list[NumberedLine] = []
    for index, paragraph in enumerate(document.paragraphs):
        for line in paragraph.lines:
            found.append(NumberedLine(len(found) + 1, index, line))
    return found


def _text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def _is_empty(line: Line) -> bool:
    """Whether a line holds no text other than spaces (any kind, non-breaking too)."""
    return not _text_of(line).strip()


_DASH_BREAK = re.compile(r"[\s" + chr(0x2014) + chr(0x2013) + "]+")
"""White space, an em dash or an en dash: each ends a word that a finding quotes."""


def _first_words(line: Line, count: int = 2) -> str:
    """Return the first ``count`` words of a line, the most any output quotes (rule 7.1).

    A word ends at white space or at an em or en dash, so ``Lorem<dash>ipsum`` is two words;
    a hyphen does not end one. A line of only dashes is split at white space instead.
    """
    text = _text_of(line)
    words = [word for word in _DASH_BREAK.split(text) if word] or text.split()
    return " ".join(words[:count])


def _where(line: NumberedLine) -> str:
    """Name a line for a finding: its number and its first two words."""
    words = _first_words(line.line)
    return f"line {line.number}" + (f" ({words})" if words else "")


def line_place(line: NumberedLine) -> str:
    """Name a line as a finding names it: ``line 12 (Lorem ipsum)``, or ``line 12`` when empty.

    Other modules use this, so every message names a line the same way and quotes no more
    than its first two words (spec section 7.1).
    """
    return _where(line)


def is_chord_line(line: Line) -> bool:
    """Whether a line is bold and, its cue aside, holds only chords and bars, in either spelling.

    One repeat count (``x2``) may come last, after at least one chord or bar.
    """
    return _is_bold_line(line) and all(
        _is_chord(token) for token in _without_repeat_count(_plain_text(line).split())
    )


def _starts_a_section(line: Line) -> bool:
    """Whether a line is bold and is a label or holds only chords and bars: the body's start."""
    return is_chord_line(line) or (_is_bold_line(line) and is_label(_plain_text(line)))


def _header_numbers(lines: Sequence[NumberedLine]) -> set[int]:
    """Return the numbers of a sheet's header lines: those before the body starts.

    On a chart they are the title, authors and road map lines, with no spacer between them
    (rules 2.1). The header ends at the first empty line, or, when no spacer follows it, at
    the first label or chord line after the title. With neither, only the first line is the
    header.
    """
    header: set[int] = set()
    for numbered in lines:
        if _is_empty(numbered.line) or (header and _starts_a_section(numbered.line)):
            return header
        header.add(numbered.number)
    return {lines[0].number} if lines else set()


def _plain_text(line: Line) -> str:
    """Return the text of a line's runs that are not italic: its chords or label, cue left out."""
    return "".join(run.text for run in line.runs if not run.italic)


def _cue_text(line: Line) -> str:
    """Return the text of a line's italic runs: its cue or note, stripped."""
    return "".join(run.text for run in line.runs if run.italic).strip()


def _worded(runs: Iterable[Run]) -> list[Run]:
    """Return the runs that hold text other than spaces (any kind, non-breaking too)."""
    return [run for run in runs if run.text.strip()]


def _is_bold_line(line: Line) -> bool:
    """Whether every worded, not italic run of a line is bold, and there is at least one."""
    plain = [run for run in _worded(line.runs) if not run.italic]
    return bool(plain) and all(run.bold for run in plain)


def _is_regular_line(line: Line) -> bool:
    """Whether a line has worded, not italic runs and none of them is bold: a lyric line."""
    plain = [run for run in _worded(line.runs) if not run.italic]
    return bool(plain) and not any(run.bold for run in plain)


def _is_note(line: Line) -> bool:
    """Whether a line starts with italic text: an instrumental or intro note (rules 2.7)."""
    worded = _worded(line.runs)
    return bool(worded) and worded[0].italic


_LABEL_BASES = frozenset(re.sub(r" \d+$", "", label) for label in profile.LABELS)
_LABEL_WORDS = {base.lower(): base for base in _LABEL_BASES}
_NUMBER = re.compile(r"[0-9]+")
_WORD_SHAPE = re.compile(r"[A-Z][A-Za-z]*(?:-[A-Za-z]+)*")
_CASE_BREAK = "a label whose letter case differs from the house spelling"
_COLON_BREAK = "a label with a colon after it"


def _label_tokens(text: str) -> tuple[list[str], bool] | None:
    """Split bold text that is shaped like a label: one word, then only numbers.

    Returns the tokens (colon taken off the end) and whether a colon was there, or ``None``
    when a token after the first is not a number or there is no token.
    """
    body = text.strip()
    colon = body.endswith(":")
    if colon:
        body = body[:-1].rstrip()
    tokens = body.split()
    if not tokens or not all(_NUMBER.fullmatch(token) for token in tokens[1:]):
        return None
    return tokens, colon


def is_label(text: str) -> bool:
    """Whether ``text`` is a label of the rules document (2.3): its word, then only numbers.

    The word may be in any letter case and the text may end in a colon; ``label_breaks`` says
    how such a label's spelling differs from the house spelling. ``Turn G`` and ``Chorus G``
    are not labels: a later token that is not a number makes the line an ordinary one.
    """
    found = _label_tokens(text)
    return found is not None and found[0][0].lower() in _LABEL_WORDS


def label_breaks(text: str) -> list[str]:
    """Return how a label's spelling differs from the house spelling (2.3 label line item 1).

    A word in another letter case (``chorus``, ``VERSE 1``) and a colon at the end
    (``Bridge 2:``) each give one message. Text that is not a label gives none.
    """
    found = _label_tokens(text)
    if found is None:
        return []
    tokens, colon = found
    house = _LABEL_WORDS.get(tokens[0].lower())
    if house is None:
        return []
    breaks = [_CASE_BREAK] if tokens[0] != house else []
    return breaks + ([_COLON_BREAK] if colon else [])


def _is_chord(token: str, sheet: Sheet | None = None) -> bool:
    """Whether a token reads as a chord, or is a bar line.

    With a chart's ``sheet`` the chord must be in that chart's spelling (letters on a keyed
    chart, numbers on a numbers chart); without one, either spelling counts.
    """
    if token == "|":
        return True
    parsers: tuple[Callable[[str], chords.Chord], ...]
    if sheet is Sheet.KEYED_CHART:
        parsers = (chords.parse_letters,)
    elif sheet is Sheet.NUMBERS_CHART:
        parsers = (chords.parse_numbers,)
    else:
        parsers = (chords.parse_letters, chords.parse_numbers)
    for parse in parsers:
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


def looks_like_label(text: str) -> bool:
    """Whether bold text is shaped like a label that is not the rules document's (``Turn``).

    One capitalized word that is not a chord, then only numbers, with an optional colon
    (``Turn``, ``Prechorus:``, ``Turn 2``). The rules document's own labels are not included.
    """
    found = _label_tokens(text)
    if found is None:
        return False
    first = found[0][0]
    return (
        _WORD_SHAPE.fullmatch(first) is not None
        and len(first) > 1
        and not _is_chord(first)
        and first.lower() not in _LABEL_WORDS
    )


_REPEAT_COUNT = re.compile(r"[xX][0-9]+")


def _without_repeat_count(tokens: list[str]) -> list[str]:
    """Return a chord line's tokens without a repeat count (``x2``) after them.

    A repeat count alone is returned as it is: it has no chords to repeat.
    """
    if len(tokens) > 1 and _REPEAT_COUNT.fullmatch(tokens[-1]):
        return tokens[:-1]
    return tokens


def _holds_a_chord(text: str, sheet: Sheet) -> bool:
    """Whether some token of ``text`` is a chord (not a bar) in the ``sheet`` chart's spelling.

    A bold line with none (``Pre Chorus``, ``Chorus x2``) is not a chord line.
    """
    return any(token != "|" and _is_chord(token, sheet) for token in text.split())


def is_chord_only(text: str, sheet: Sheet) -> bool:
    """Whether a chord line's text is a chord-only line (rules 2.4 item 3) on a ``sheet`` chart.

    It has one space between tokens and every token is a chord or a bar in the chart's
    spelling. A chord line over a lyric is spaced to its syllables, so it has a run of spaces
    somewhere or starts with spaces. One chord alone counts: a turnaround or a hold. One
    repeat count (``x2``) may be the last token, after at least one chord.
    """
    if not text.strip() or text.startswith(" ") or "  " in text.strip():
        return False
    tokens = _without_repeat_count(text.split())
    return any(token != "|" for token in tokens) and all(
        _is_chord(token, sheet) for token in tokens
    )


# ---------- run formats (rules 6, item 3) ----------

_FLAT_SIGN = chr(0x266D)
_SYMBOL_FONT = "Segoe UI Symbol"
_HOUSE_FONT = "Arial"


@dataclass
class _Tally:
    """Counts one kind of break across lines, so it is reported once with its first line."""

    rule: str
    message: str
    first: NumberedLine
    numbers: set[int] = field(default_factory=set)

    def finding(self) -> Finding:
        """Return the finding, naming the first line and how many more there are."""
        where = _where(self.first)
        more = len(self.numbers) - 1
        if more > 0:
            where += f" and {more} more"
        return Finding(self.rule, where, self.message)


class _Tallies:
    """Collects breaks by message, keeping the order each was first seen."""

    def __init__(self) -> None:
        self._by_message: dict[str, _Tally] = {}

    def add(self, rule: str, message: str, line: NumberedLine) -> None:
        """Count one break on ``line``; a line counts once however many runs break."""
        tally = self._by_message.get(message)
        if tally is None:
            tally = self._by_message[message] = _Tally(rule, message, line)
        tally.numbers.add(line.number)

    def findings(self) -> list[Finding]:
        """Return one finding per message."""
        return [tally.finding() for tally in self._by_message.values()]


# A public-domain credit: an optional label such as ``Words/Music:``, then ``Public Domain``
# (rules 1.5 item 5), with a ``;``, ``,`` or ``.`` after it. A text may hold several.
_PUBLIC_DOMAIN_CREDIT = (
    r"(?>(?:[^\W\d]+(?:(?:\s*[/&]\s*|\s+)[^\W\d]+)*:\s*)?public domain\b\s*[;,.]?\s*)"
)
_PUBLIC_DOMAIN_TEXT = re.compile(rf"(?:{_PUBLIC_DOMAIN_CREDIT})+", re.IGNORECASE)
_PUBLIC_DOMAIN_LINE = re.compile(
    rf"\N{{COPYRIGHT SIGN}}\s*(?:{_PUBLIC_DOMAIN_CREDIT})+"
    r"(?:(?:[|\-\u2013\u2014]\s*)?CCLI\s+License\b.*)?",
    re.IGNORECASE,
)


def is_public_domain(copyright: str) -> bool:
    """Whether a copyright text, without its copyright sign, is wholly in the public domain.

    It is one or more credits and nothing else: an optional label such as ``Words/Music:``,
    then ``Public Domain`` (rules 1.5 item 5). A song with only its words or only its music
    in the public domain is not: it still needs the license.
    """
    return _PUBLIC_DOMAIN_TEXT.fullmatch(copyright.strip()) is not None


def is_public_domain_line(text: str) -> bool:
    """Whether a line is the last line of a public-domain song with no CCLI song number.

    It is the copyright sign, then a copyright :func:`is_public_domain` accepts. A chart made
    before 2026-12-22 also has the license number after it (spec D29).
    """
    return _PUBLIC_DOMAIN_LINE.fullmatch(text.strip()) is not None


_NOT_THE_CCLI_LINE = "the last line with text is neither a CCLI line nor a public-domain credit"


def is_ccli_line(line: Line) -> bool:
    """Whether a line is the CCLI line, or a public-domain song's credit line in its place.

    A public-domain song with no CCLI song number ends with its credit instead (rules 1.5
    item 5; :func:`is_public_domain_line`).
    """
    text = _text_of(line).lstrip()
    return text.startswith("CCLI") or is_public_domain_line(text)


_ORDINAL_ON_THE_LINE = re.compile(r"[0-9](?:st|nd|rd|th)\b")


def _ordinal_on_the_line(line: Line, sheet: SheetProfile) -> bool:
    """Whether a cue on ``line`` (bold italic at the cue size) has ``1st`` all on the line.

    Runs in any other format count as a gap, so a superscript ``st`` after a cue's ``1`` is
    not on the line.
    """
    cue = Format(sheet.cue_pt or sheet.body_pt, bold=True, italic=True)
    text = "".join(run.text if Format.of(run) == cue else "\0" * len(run.text) for run in line.runs)
    return _ORDINAL_ON_THE_LINE.search(text) is not None


def check_runs(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check every run's font and format (rules 6 item 3; 2.3 chord line item 1).

    Every run is Arial, except a run of flat signs in Segoe UI Symbol on a numbers chart
    (rules 2.4 item 0a). Every run's format is one of ``allowed_formats(kind)``; a large print
    chart's CCLI line may also be smaller than its size (rules 2.6). On a chart, every run of
    a chord line that is not a cue is bold: a run of spaces at a fine-space size that is not
    bold is reported as a fine space that is not bold (spec 12.2), and any other one as a
    chord line that is not bold throughout. A cue's ordinal ending (the ``st`` of ``1st``) is
    on the line in a regular chart, where a superscript one is a format break, and
    superscript in a large print chart, where one on the line is reported under 2.5 item 3
    (the user's answer of 2026-12-08). Each kind of break is one finding, naming its first
    line and how many more there are. A combined file's fonts are checked; its formats are
    not, yet.
    """
    tallies = _Tallies()
    allowed = None if kind.is_combined else allowed_formats(kind)
    sheet = kind.profile
    fine_sizes = set(profile.FINE_SPACE_SIZES_PT)
    header = _header_numbers(lines)
    for numbered in lines:
        line = numbered.line
        chord_line = (
            kind.is_chart
            and numbered.number not in header
            and _is_bold_line(line)
            and not _is_note(line)
            and not is_label(_plain_text(line))
            and not looks_like_label(_plain_text(line))
            and _holds_a_chord(_plain_text(line), kind.sheet)
        )
        for run in line.runs:
            fmt = Format.of(run)
            flat = run.font == _SYMBOL_FONT and run.text.strip(_FLAT_SIGN) == ""
            if run.font != _HOUSE_FONT and not (flat and kind.sheet is Sheet.NUMBERS_CHART):
                tallies.add("6.3", f"text in {run.font}, not Arial", numbered)
            # A not bold, not italic run on a chord line is reported here. A bold fine space
            # skips this branch and is accepted by the format checks below.
            if chord_line and not run.bold and not run.italic:
                if run.text.strip(" ") == "" and run.size in fine_sizes:
                    tallies.add("2.3 chord line item 4a", "a fine space that is not bold", numbered)
                else:
                    tallies.add(
                        "2.3 chord line item 1", "a chord line not bold throughout", numbered
                    )
                continue
            if allowed is None or fmt in allowed:
                continue
            if numbered.number == 1 and run.text.strip():
                continue  # the title's format is judged by check_ends (6.6)
            if chord_line and run.text.strip(" ") == "" and run.size in fine_sizes:
                continue
            if (
                kind.large_print
                and is_ccli_line(line)
                and fmt == Format(run.size)
                and run.size <= sheet.ccli_pt
            ):
                continue
            tallies.add(
                "6.3", f"{fmt.describe()} text, which a {kind.sheet.value} does not use", numbered
            )
        if kind.is_chart and kind.large_print and _ordinal_on_the_line(line, sheet):
            tallies.add(
                "2.5 item 3",
                "an ordinal ending in a cue on the line; large print puts it superscript",
                numbered,
            )
    return tallies.findings()


# ---------- paragraphs and column breaks (rules 6, items 1 and 4) ----------


_KEY_CHANGE_CUES = ("modulate to ", "modulate up ", "modulate down ")
"""How a key change cue starts on a keyed chart and on a numbers chart."""


def _modulates(lines: Sequence[NumberedLine]) -> bool:
    """Whether the first label line among ``lines`` carries a key change cue.

    A keyed chart's cue names the new key (``modulate to A``); a numbers chart's names the
    distance (``modulate up a whole step``, ``modulate down 5 half steps``), as the compose
    plan's decision 6 builds it (the user's answer of 2026-12-08).
    """
    for numbered in lines:
        if _is_label_line(numbered.line):
            return _has_key_change_cue(numbered.line)
    return False


def _keeps_a_section_together(lines: Sequence[NumberedLine]) -> bool:
    """Whether the first of ``lines``, the top of a new column, is a section's label line.

    The spacer before that label stays at the bottom of the column before (rules 2.8
    item 3), so an empty line above the label does not count.
    """
    return bool(lines) and _is_label_line(lines[0].line)


def _is_label_line(line: Line) -> bool:
    """Whether a line is a bold label line."""
    return _is_bold_line(line) and is_label(_plain_text(line))


def _has_key_change_cue(line: Line) -> bool:
    """Whether a line's cue starts ``modulate to``, ``modulate up`` or ``modulate down``."""
    return _cue_text(line).lower().startswith(_KEY_CHANGE_CUES)


def _unbroken_key_changes(document: Document, lines: Sequence[NumberedLine]) -> list[NumberedLine]:
    """Return the label lines with a key change cue that do not start a new column.

    A section starts a new column when it is the first label after a column break.
    """
    starts = {i for i, p in enumerate(document.paragraphs) if p.column_break_before}
    found: list[NumberedLine] = []
    seen: set[int] = set()
    for numbered in lines:
        if not _is_label_line(numbered.line):
            continue
        first = numbered.paragraph not in seen
        seen.add(numbered.paragraph)
        if _has_key_change_cue(numbered.line) and not (first and numbered.paragraph in starts):
            found.append(numbered)
    return found


def check_paragraphs(
    document: Document, lines: Sequence[NumberedLine], kind: Kind
) -> list[Finding]:
    """Check that a single sheet is one paragraph with no column break (rules 6, items 1, 4).

    ``docx_io`` reads a column break as the start of a new paragraph, so a paragraph that
    starts with one is counted as a column break, not as a paragraph. A chart may have one
    column break, in one of two places. One is before a key change: the first label after
    the break carries a key change cue, ``modulate to`` on a keyed chart, ``modulate up`` or
    ``modulate down`` on a numbers chart (rules 2.4 item 1b). The other keeps a section
    together: the break comes directly before a section's label line (rules 2.8 item 3).
    That second kind is allowed only while the chart still fits one page, which
    ``check_page_count`` checks. A cue of the key change kind on a section that does not
    start a new column is a break of rules 2.4 item 1b. A combined file is not checked here.
    """
    if kind.is_combined:
        return []
    findings: list[Finding] = []
    plain = [p for i, p in enumerate(document.paragraphs) if i == 0 or not p.column_break_before]
    if len(plain) > 1:
        findings.append(
            Finding("6.1", "file", f"{len(plain)} paragraphs; a single sheet is one paragraph")
        )
    breaks = [i for i, p in enumerate(document.paragraphs) if p.column_break_before]
    for index in breaks:
        after = [numbered for numbered in lines if numbered.paragraph == index]
        where = _where(after[0]) if after else "end of file"
        if not kind.is_chart:
            message = "a column break"
        elif len(breaks) > 1:
            message = f"one of {len(breaks)} column breaks; a chart has at most one"
        elif _modulates(after) or _keeps_a_section_together(after):
            continue
        elif _keeps_a_section_together([n for n in after if not _is_empty(n.line)]):
            message = (
                "a column break with an empty line above the section after it;"
                " the spacer before a section stays at the bottom of column one"
            )
        else:
            cue = "modulate up/down" if kind.sheet is Sheet.NUMBERS_CHART else "modulate to"
            message = (
                "a column break that is not directly before a section label"
                f" and has no '{cue}' cue on the section after it"
            )
        findings.append(Finding("6.4", where, message))
    if kind.is_chart:
        findings.extend(
            Finding(
                "2.4 item 1b",
                _where(numbered),
                "a key change cue on a section that does not start a new column",
            )
            for numbered in _unbroken_key_changes(document, lines)
        )
    return findings


_SPACE_AFTER = 160
"""A combined file's space after each paragraph, 8 pt (rules 3A item 2), in twips."""
_SINGLE_SPACING = 240


def check_paragraph_spacing(
    document: Document, lines: Sequence[NumberedLine], kind: Kind
) -> list[Finding]:
    """Check a combined file's paragraphs are single spaced with 8 pt after (rules 3A item 2).

    Less than 8 pt after, down to 0 pt, passes too: rules 3A item 9 lets the space between
    paragraphs be closed up to fit a column (the user's answer of 2026-12-08). A single chart
    or lyrics sheet is not checked: its one paragraph's space after has no visible effect,
    and the house samples carry Word's default 8 pt. Each kind of break is one finding,
    naming the first line of its first paragraph.
    """
    if not kind.is_combined:
        return []
    firsts: dict[int, NumberedLine] = {}
    for numbered in lines:
        firsts.setdefault(numbered.paragraph, numbered)
    tallies = _Tallies()
    for index, paragraph in enumerate(document.paragraphs):
        first = firsts.get(index)
        if first is None:
            continue
        after = paragraph.spacing_after or 0
        spacing = paragraph.line_spacing or _SINGLE_SPACING
        if after > _SPACE_AFTER:
            tallies.add("3A item 2", f"{after / 20:g} pt after a paragraph, more than 8 pt", first)
        if spacing != _SINGLE_SPACING:
            ratio = spacing / _SINGLE_SPACING
            tallies.add("3A item 2", f"line spacing {ratio:.3f}, not single", first)
    return tallies.findings()


# ---------- line structure (rules 6, items 5 to 7) ----------


def _aligning_lines(document: Document, lines: Sequence[NumberedLine]) -> set[int]:
    """Return the numbers of the lines exempt from the spacer rules on a key-change chart.

    They are the line a key change's column break ends, and the empty lines at the top of
    the new column before its first label, which line it up with the first column (rules 2.4
    item 1c). A column break that keeps a section together exempts nothing: its spacer stays
    at the bottom of the first column (rules 2.8 item 3).
    """
    exempt: set[int] = set()
    starts = {
        i
        for i, p in enumerate(document.paragraphs)
        if p.column_break_before and _modulates([n for n in lines if n.paragraph == i])
    }
    for position, numbered in enumerate(lines):
        following = lines[position + 1] if position + 1 < len(lines) else None
        if following is not None and following.paragraph in starts - {numbered.paragraph}:
            exempt.add(numbered.number)
    for index in starts:
        for numbered in (n for n in lines if n.paragraph == index):
            if not _is_empty(numbered.line):
                break
            exempt.add(numbered.number)
    return exempt


def check_spacers(document: Document, lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check empty lines: each one's break is the spacer size (rules 6 item 5), never two in a row.

    Two empty lines in a row break rules 1.4 item 1. Lines that line up a key-change chart's
    second column are exempt; the spacer above a section kept together by a column break is
    not. A combined file is not checked: its column fitting uses small blank lines (rules 3A
    item 9).
    """
    if kind.is_combined:
        return []
    spacer = kind.profile.spacer_pt
    exempt = _aligning_lines(document, lines)
    tallies = _Tallies()
    previous_empty = False
    for numbered in lines:
        line = numbered.line
        if numbered.number in exempt or not _is_empty(line):
            previous_empty = False
            continue
        if line.break_size != spacer:
            tallies.add(
                "6.5",
                f"an empty line whose break is {line.break_size:g} pt, not {spacer:g} pt",
                numbered,
            )
        if previous_empty:
            tallies.add("1.4 item 1", "two empty lines in a row", numbered)
        previous_empty = True
    return tallies.findings()


def check_ends(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check the first line is a bold title and the last line with text the CCLI line (6.6).

    The CCLI line may be a public-domain song's credit line in its place (rules 1.5 item 5).
    The title is every worded run bold and at the sheet's title size. ``check_runs`` leaves
    the worded runs of the first line to this check, so a wrong title is reported once, even
    at the size of another format the sheet uses. A combined file is not checked: it starts
    with the date (rules 3A item 3).
    """
    if kind.is_combined:
        return []
    findings: list[Finding] = []
    title = Format(kind.profile.title_pt, bold=True)
    first = lines[0] if lines else None
    worded = _worded(first.line.runs) if first is not None else []
    if first is None or not worded or not all(run.bold for run in worded):
        where = _where(first) if first is not None else "file"
        findings.append(Finding("6.6", where, "the first line is not a bold title"))
    elif first is not None and any(Format.of(run) != title for run in worded):
        findings.append(Finding("6.6", _where(first), f"the title is not {title.describe()}"))
    last = next((n for n in reversed(lines) if not _is_empty(n.line)), None)
    if last is None or not is_ccli_line(last.line):
        where = _where(last) if last is not None else "file"
        findings.append(Finding("6.6", where, _NOT_THE_CCLI_LINE))
    return findings


def check_chart_lines(lines: Sequence[NumberedLine], kind: Kind) -> list[Finding]:
    """Check a chart's labels (rules 2.3 label line item 1) and chord lines (rules 6 item 7).

    A bold line shaped like a label must be one of the rules document's labels, with or
    without a number. A bold line with no chord in the chart's spelling (``Pre Chorus``,
    ``Chorus x2``) is neither a label nor a chord line and is reported under 2.3; it counts as
    a section's start. Every other bold line, apart from the header and a note (rules 2.7), is
    a chord line; it must be followed by a regular line (a lyric line), unless it is spaced as
    a chord-only line (one space between chords and bars, all in the chart's spelling, rules
    2.4 item 3), which may stand alone or sit under a lyric line. A lyric line before the
    first label is reported once: every section of a chart is labeled (the user's answer of
    2026-12-08). Sizes are not judged here; ``check_runs`` does that.
    """
    if not kind.is_chart:
        return []
    findings: list[Finding] = []
    spelling = _Tallies()
    header = _header_numbers(lines)
    labeled = False
    words_before: NumberedLine | None = None
    for position, numbered in enumerate(lines):
        line = numbered.line
        if numbered.number in header:
            continue
        unlabeled_words = not labeled and _is_regular_line(line) and not is_ccli_line(line)
        if unlabeled_words and words_before is None:
            words_before = numbered
        if not _is_bold_line(line) or _is_note(line):
            continue
        text = _plain_text(line)
        if is_label(text):
            labeled = True
            for message in label_breaks(text):
                spelling.add("2.3 label line item 1", message, numbered)
            continue
        if looks_like_label(text):
            labeled = True
            findings.append(
                Finding(
                    "2.3 label line item 1",
                    _where(numbered),
                    "a label that is not one of the rules document's labels",
                )
            )
            continue
        if not _holds_a_chord(text, kind.sheet):
            labeled = True
            findings.append(
                Finding(
                    "2.3",
                    _where(numbered),
                    "a bold line that is neither a house label nor chords",
                )
            )
            continue
        if is_chord_only(text, kind.sheet):
            continue
        following = lines[position + 1].line if position + 1 < len(lines) else None
        if following is None or is_ccli_line(following) or not _is_regular_line(following):
            findings.append(
                Finding("6.7", _where(numbered), "a chord line with no lyric line under it")
            )
    findings.extend(spelling.findings())
    if words_before is not None:
        findings.append(
            Finding("2.3", _where(words_before), "words before the first section label")
        )
    return findings


# ---------- putting it together ----------


def check_document(document: Document, kind: Kind) -> list[Finding]:
    """Return every rule break in ``document``, checked as a sheet of ``kind``.

    In this order: the page (6.2), the footer (1.1, 1.5), what the file holds that the house
    format never uses (6.1, 6.4, 1.2, 1.3), paragraphs and column breaks (6.1, 6.4), a
    combined file's paragraph spacing (3A item 2), run fonts and formats (6.3, and a cue's
    ordinal ending, 2.5 item 3), empty lines (6.5, 1.4), the first and last lines (6.6), and a
    chart's labels, words before the first label and chord lines (2.3, 6.7). An empty list
    means the sheet passes.
    """
    lines = numbered_lines(document)
    return [
        *check_page(document.page, kind),
        *check_footer(document, kind),
        *check_left_behind(document),
        *check_paragraphs(document, lines, kind),
        *check_paragraph_spacing(document, lines, kind),
        *check_runs(lines, kind),
        *check_spacers(document, lines, kind),
        *check_ends(lines, kind),
        *check_chart_lines(lines, kind),
    ]


def check_page_count(pages: int, kind: Kind) -> list[Finding]:
    """Check the rendered page count: a single chart is one page (rules 2.8 item 1).

    Raises:
        ValueError: ``pages`` is less than 1.

    """
    if pages < 1:
        raise ValueError(f"a rendered file has at least one page, not {pages}")
    if kind.is_chart and pages > 1:
        return [Finding("2.8 item 1", "file", f"{pages} pages; a chart is one page")]
    return []


@dataclass(frozen=True)
class Report:
    """What ``check_file`` found: the kind assumed, the page count (if counted), the breaks.

    ``from_folder`` is True when the folder's ``PPT lyrics`` sheet, not only the file name,
    decided the kind (see ``kind_from_path``).
    """

    kind: Kind
    pages: int | None
    findings: tuple[Finding, ...]
    from_folder: bool = False

    def lines(self, name: str) -> list[str]:
        """Return the report as printed lines, starting with the kind assumed for ``name``."""
        reason = (
            "from the file name and the PPT lyrics sheet beside it"
            if self.from_folder
            else "from the file name"
        )
        printed = [f"{name}: checked as a {self.kind.describe()}, {reason}"]
        if self.pages is not None:
            printed.append(f"pages: {self.pages}")
        printed.extend(f"  {finding}" for finding in self.findings)
        count = len(self.findings)
        printed.append(
            "no rule breaks" if not count else f"{count} rule break{'s' if count > 1 else ''}"
        )
        return printed


def check_file(path: Path, *, count_pages: Callable[[Path], int | None] | None = None) -> Report:
    """Read ``path`` and check it against the rules for the kind its name gives.

    A plain ``- lyrics`` sheet beside a ``- PPT lyrics`` sheet is checked as a congregation
    lyrics sheet (``kind_from_path``).

    ``count_pages`` renders the file and returns its page count, or ``None`` when it could
    not count; no ``count_pages`` leaves the page count out. The file is read only, never written.

    Raises:
        CheckError: The path is not a file, its kind is not known from its name, or it is not
            a readable Word file. The message names the file.

    """
    if not path.is_file():
        reason = "not a file" if path.exists() else "no such file"
        raise CheckError(f"{path}: {reason}")
    kind, from_folder = kind_from_path(path)
    try:
        document = read_docx(path)
    except DocxError as error:
        raise CheckError(str(error)) from error
    findings = check_document(document, kind)
    pages = count_pages(path) if count_pages is not None else None
    if pages is not None:
        findings += check_page_count(pages, kind)
    return Report(kind, pages, tuple(findings), from_folder)

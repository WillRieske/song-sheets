"""Check a Word song sheet against the house format (rules document section 6).

The kind of sheet is taken from the file name (spec section 4.3, ``sheets check``), and the
rule set depends on it. A single chart or lyrics sheet is one paragraph with no column break.
A chart that changes key may have one column break, before a section whose cue starts
``modulate to`` (rules document 2.4, item 1b). A combined file has many paragraphs and may
have column breaks (rules document 3A, items 2 and 9). Findings name the rule and the line,
and quote no more than the first two words of a line (spec rule 7.1).
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePath

from songsheets import profile
from songsheets.docx_io import Document, PageSetup, Run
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
_KEY = re.compile(r"[A-G][#b]?m?")


def kind_from_name(name: str) -> Kind:
    """Return the kind of sheet a file name says it is (rules document section 5).

    ``<Song> - #`` is a numbers chart; ``<Song> - G`` or ``- D,E`` (or ``- D, E``) a keyed
    chart, with any words after the key (``- G capo 3``) taken as a variant note;
    ``<Song> - lyrics`` and the older ``- PPT lyrics`` a slide lyrics sheet;
    ``- lyrics (congregation sheet)`` a congregation lyrics sheet; ``<m-d-yy> chords`` and
    ``<m-d-yy> lyrics`` combined files. Notes in parentheses at the end (``(large print)``,
    ``(blues, no bridge)``) are read for ``large print`` and ``congregation sheet`` only;
    large print applies to charts and the combined chords file. Letter case is ignored
    except in a key. ``name`` may be a whole path; only its last part is read.

    Raises:
        CheckError: The name does not end in ``.docx``, or is none of the shapes above. The
            message starts with ``name``.

    """
    path = PurePath(name)
    if path.suffix.lower() != ".docx":
        raise CheckError(f"{name}: not a .docx file")
    stem = path.stem
    notes: list[str] = []
    while (match := _TRAILING_NOTE.search(stem)) is not None:
        notes.extend(part.strip().lower() for part in match.group(1).split(","))
        stem = stem[: match.start()]
    large_print = "large print" in notes
    combined = _COMBINED_STEM.fullmatch(stem.strip())
    if combined is not None:
        if combined.group(1).lower() == "chords":
            return Kind(Sheet.COMBINED_CHORDS, large_print=large_print)
        return Kind(Sheet.COMBINED_LYRICS)
    _, dash, tail = stem.rpartition(" - ")
    parts = [part.strip() for part in tail.split(",")]
    words = parts[0].split()
    if dash and words:
        lowered = [word.lower() for word in words]
        if lowered[0] == "lyrics" or lowered[:2] == ["ppt", "lyrics"]:
            if "congregation sheet" in notes:
                return Kind(Sheet.CONGREGATION_LYRICS)
            return Kind(Sheet.SLIDE_LYRICS)
        if words[0] == "#":
            return Kind(Sheet.NUMBERS_CHART, large_print=large_print)
        if _KEY.fullmatch(words[0]) is not None:
            more = [part for part in parts[1:] if _KEY.fullmatch(part) is not None]
            return Kind(Sheet.KEYED_CHART, large_print=large_print, keys=(words[0], *more))
    raise CheckError(
        f"{name}: the kind of sheet is not known from the name; check reads "
        "'<Song> - #', '<Song> - <key>', '<Song> - lyrics', "
        "'<Song> - lyrics (congregation sheet)', '<m-d-yy> chords' and '<m-d-yy> lyrics'"
    )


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
        ValueError: The kind is a combined file, whose run formats are not checked yet.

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
        assert sheet.small_word_pt is not None and sheet.cue_pt is not None
        formats |= {
            Format(sheet.body_pt, bold=True, superscript=True),
            Format(sheet.small_word_pt, bold=True),
            Format(sheet.body_pt, bold=True, italic=True),
            Format(sheet.body_pt, italic=True),
            Format(sheet.cue_pt, bold=True, italic=True),
        }
        if kind.large_print:
            formats.add(Format(sheet.cue_pt, bold=True, italic=True, superscript=True))
    if sheet.repeat_marker_pt is not None:
        formats.add(Format(sheet.repeat_marker_pt, bold=True))
    if sheet.blank_slide_note_pt is not None:
        formats.add(Format(sheet.blank_slide_note_pt, italic=True))
    return frozenset(formats)


# ---------- the file as a whole ----------

_PAGE_FIELDS = (
    ("page_width", "page width"),
    ("page_height", "page height"),
    ("margin_top", "top margin"),
    ("margin_bottom", "bottom margin"),
    ("margin_left", "left margin"),
    ("margin_right", "right margin"),
    ("columns", "column count"),
    ("column_gap", "column gap"),
)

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
    findings: list[Finding] = []
    for field, words in _PAGE_FIELDS:
        found, expected = getattr(page, field), getattr(wanted, field)
        if found == expected:
            continue
        if field == "columns":
            message = f"{found} columns; the rules say {expected}"
        else:
            message = f"{words} is {_inches(found)}; the rules say {_inches(expected)}"
        findings.append(Finding("6.2", "page setup", message))
    return findings


def check_footer(document: Document, kind: Kind) -> list[Finding]:
    """Check the footer: none on a single sheet (1.1), the license line on a combined file (1.5).

    The license number itself is never printed.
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
        Finding(_LEFT_BEHIND_RULES.get(key, "1.2 item 3"), "file", f"the file holds {count} {key}")
        for key, count in sorted(document.left_behind.items())
        if count
    ]

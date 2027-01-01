"""Unit tests for :mod:`songsheets.check`: the house-format rule checker.

Every document here is Lorem Ipsum, built in code or read from the fixture samples.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    NumberedLine,
    Report,
    Sheet,
    allowed_formats,
    check_chart_lines,
    check_document,
    check_ends,
    check_file,
    check_footer,
    check_left_behind,
    check_page,
    check_page_count,
    check_paragraph_spacing,
    check_paragraphs,
    check_runs,
    check_spacers,
    has_ppt_lyrics_sheet,
    is_chord_line,
    is_chord_only,
    is_label,
    is_ppt_lyrics_name,
    is_public_domain,
    is_public_domain_line,
    kind_from_name,
    kind_from_path,
    label_breaks,
    line_place,
    looks_like_label,
    numbered_lines,
    strip_notes,
)
from songsheets.compose.chordline import Spelling, chord_runs
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run, read_docx
from tests import chart_helpers as house
from tests.docx_helpers import FIXTURES, copy_sample

NUMBERS = Kind(Sheet.NUMBERS_CHART)
KEYED = Kind(Sheet.KEYED_CHART, keys=("G",))
KEY_CHANGE = Kind(Sheet.KEYED_CHART, keys=("G", "A"))
LARGE_KEYED = Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",))
SLIDE = Kind(Sheet.SLIDE_LYRICS)
CONGREGATION = Kind(Sheet.CONGREGATION_LYRICS)
COMBINED = Kind(Sheet.COMBINED_CHORDS)
COMBINED_LYRICS = Kind(Sheet.COMBINED_LYRICS)
FLAT = chr(0x266D)
EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)


def run(
    text: str,
    size: float = 12.0,
    *,
    bold: bool = False,
    italic: bool = False,
    superscript: bool = False,
    font: str = "Arial",
) -> Run:
    """Return a run; the defaults are a regular 12 pt Arial lyric."""
    return Run(text, size, bold=bold, italic=italic, superscript=superscript, font=font)


def line(*runs: Run, break_size: float = 12.0, break_bold: bool = False) -> Line:
    """Return a line of ``runs`` ended by a break of ``break_size``."""
    return Line(runs=runs, break_size=break_size, break_bold=break_bold)


TITLE = line(run("Lorem Ipsum", 16, bold=True), break_size=14, break_bold=True)
AUTHORS = line(run("Dolor Sit", 10, italic=True))
ROAD_MAP = line(run("V1-C", bold=True), run("    64 bpm"), break_size=7)
SPACER = line(break_size=7)
VERSE = line(run("Verse 1", bold=True), break_bold=True)
CHORDS = line(run("G          C", bold=True), break_bold=True)
LYRIC = line(run("Lorem ipsum dolor"))
CCLI = line(run("CCLI Song # 0000000", 6), break_size=6)
PD_CREDIT = line(
    run("\N{COPYRIGHT SIGN} Lorem ipsum: Public Domain CCLI License # 00000", 6), break_size=6
)
MARK = line(break_size=7)
PACKET_FOOTER = Footer(center=(run("CCLI License # 00000", 6),), page_number_size=12.0)


def chart_lines(*body: Line, last: Line = CCLI) -> tuple[Line, ...]:
    """Return a whole chart's lines: header, spacer, ``body``, spacer, ``last``, mark."""
    return (TITLE, AUTHORS, ROAD_MAP, SPACER, *body, SPACER, last, MARK)


def document(
    *paragraphs: tuple[Line, ...],
    breaks: tuple[bool, ...] = (),
    page: PageSetup | None = None,
    footer: Footer | None = None,
    left_behind: dict[str, int] | None = None,
) -> Document:
    """Return a document of ``paragraphs``; ``breaks[i]`` puts a column break before one."""
    return Document(
        paragraphs=tuple(
            Paragraph(lines=lines, column_break_before=i < len(breaks) and breaks[i])
            for i, lines in enumerate(paragraphs)
        ),
        page=page or PageSetup(),
        footer=footer,
        left_behind=left_behind or {},
    )


def broken_chart(column_one: tuple[Line, ...], column_two: tuple[Line, ...]) -> Document:
    """Return a chart with one column break: header and ``column_one``, then ``column_two``.

    The second paragraph starts with the break and ends with a spacer, the CCLI line and
    the mark.
    """
    return document(
        (TITLE, AUTHORS, ROAD_MAP, SPACER, *column_one),
        (*column_two, SPACER, CCLI, MARK),
        breaks=(False, True),
    )


def split_before(doc: Document, label: str, *, above: int = 0) -> Document:
    """Return ``doc`` split in two, column two starting ``above`` lines before ``label``."""
    lines = doc.paragraphs[0].lines
    at = next(
        i for i, each in enumerate(lines) if each.runs and each.runs[0].text.startswith(label)
    )
    return replace(
        doc,
        paragraphs=(
            replace(doc.paragraphs[0], lines=lines[: at - above]),
            replace(doc.paragraphs[0], lines=lines[at - above :], column_break_before=True),
        ),
    )


def chart(*body: Line, last: Line = CCLI) -> Document:
    """Return a one-paragraph chart holding ``body`` between its header and ``last`` line."""
    return document(chart_lines(*body, last=last))


def rules(findings: list[Finding]) -> set[str]:
    """Return the rules items the findings name."""
    return {finding.rule for finding in findings}


BOLD_WORDS = line(run("Dolor Sit", bold=True), break_bold=True)
MODULATE = line(
    run("Chorus  ", bold=True), run("modulate to A", 11, bold=True, italic=True), break_bold=True
)


def spaced(doc: Document, after: int | None, line_spacing: int | None = 240) -> Document:
    """Return ``doc`` with every paragraph's space after and line spacing set (twips)."""
    return replace(
        doc,
        paragraphs=tuple(
            replace(paragraph, spacing_after=after, line_spacing=line_spacing)
            for paragraph in doc.paragraphs
        ),
    )


def _is_empty_line(item: Line) -> bool:
    """Whether a line holds no text other than spaces."""
    return not "".join(r.text for r in item.runs).strip(" ")


def fixture(name: str) -> Document:
    """Read one of the Lorem Ipsum fixture samples."""
    return read_docx(FIXTURES / f"lorem-sample-{name}.docx")


def _with_lines(doc: Document, lines: tuple[Line, ...]) -> Document:
    """Return ``doc`` with its one paragraph's lines replaced."""
    return replace(doc, paragraphs=(replace(doc.paragraphs[0], lines=lines),))


def _resized(item: Line, old: float, new: float) -> Line:
    """Return ``item`` with every run and break of size ``old`` set to ``new``."""
    return replace(
        item,
        runs=tuple(replace(r, size=new) if r.size == old else r for r in item.runs),
        break_size=new if item.break_size == old else item.break_size,
    )


class TestKindFromName:
    """Tests of :func:`songsheets.check.kind_from_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - #.docx", NUMBERS),
            ("Lorem Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G,A.docx", KEY_CHANGE),
            ("Lorem Ipsum - G, A.docx", KEY_CHANGE),
            ("Lorem Ipsum - Bb.docx", Kind(Sheet.KEYED_CHART, keys=("Bb",))),
            ("Lorem Ipsum - G capo 3.docx", KEYED),
            ("Lorem Ipsum - G,A capo 2.docx", KEY_CHANGE),
            ("Lorem Ipsum - G capo 2, A capo 3.docx", KEY_CHANGE),
            ("Lorem Ipsum - F#m.docx", Kind(Sheet.KEYED_CHART, keys=("F#m",))),
            ("Lorem Ipsum - Am capo 2.docx", Kind(Sheet.KEYED_CHART, keys=("Am",))),
            ("Lorem Ipsum - G, short.docx", KEYED),
            ("Lorem - Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G (large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - G (blues, no bridge, large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - # (large print).docx", Kind(Sheet.NUMBERS_CHART, large_print=True)),
            ("Lorem Ipsum - lyrics.docx", SLIDE),
            ("Lorem Ipsum - PPT Lyrics.docx", SLIDE),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (congregation sheet, no bridge).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (congregation  sheet).docx", CONGREGATION),
            ("Lorem Ipsum - G (large  print).docx", LARGE_KEYED),
            ("11-22-26 chords.docx", COMBINED),
            ("11-22-26 chords (large print).docx", Kind(Sheet.COMBINED_CHORDS, large_print=True)),
            ("1-5-27 lyrics.docx", COMBINED_LYRICS),
            ("Lorem Ipsum - G.DOCX", KEYED),
            ("Lorem Ipsum - G (capo 2).docx", KEYED),
            ("Lorem Ipsum - Eb (large print).docx", Kind(Sheet.KEYED_CHART, True, ("Eb",))),
            ("Lorem Ipsum - G Capo 2 (blues).docx", KEYED),
            ("Lorem Ipsum - G,  A.docx", KEY_CHANGE),
            ("Lorem Ipsum - G, capo 2.docx", KEYED),
            ("Lorem Ipsum - # (altered).docx", NUMBERS),
            ("Lorem Ipsum - lyrics (no bridge).docx", SLIDE),
            ("Lorem - lyrics (blues, no chorus 2).docx", SLIDE),
            ("Lorem - lyrics (new 2).docx", SLIDE),
            ("Lorem - lyrics (congregation).docx", SLIDE),
            ("Lorem - lyrics (dolor sit, congregation sheet).docx", CONGREGATION),
            ("Lorem - lyrics (congregation sheet, blues, no bridge).docx", CONGREGATION),
            ("Lorem - lyrics (congregation sheet) (new).docx", CONGREGATION),
            ("1-5-27 lyrics (dolor).docx", COMBINED_LYRICS),
        ],
    )
    def test_names(self, name: str, expected: Kind) -> None:
        """When a house file name is read, kind_from_name should give its kind of sheet.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act
        kind = kind_from_name(name)

        # Assert
        assert kind == expected

    @pytest.mark.parametrize(
        "name",
        [
            "Lorem Ipsum.docx",
            "Lorem Ipsum - Copy.docx",
            "Lorem Ipsum - G.doc",
            "Lorem - .docx",
            "11-22-2026 chords.docx",
            "Lorem - A new day.docx",
            "Lorem - Am I dolor.docx",
            "Lorem - Em dolor.docx",
            "Lorem - G dolor.docx",
            "Lorem - G, dolor.docx",
            "Lorem - G capo.docx",
            "Lorem - capo 2, G.docx",
            "Lorem - # dolor.docx",
            "Lorem - #, G.docx",
            "Lorem - lyrics dolor.docx",
            "Lorem - lyrics, G.docx",
            "Lorem - PPT lyrics dolor.docx",
        ],
    )
    def test_unknown_names(self, name: str) -> None:
        """When a name is none of the house shapes, kind_from_name should raise naming it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act & Assert
        with pytest.raises(CheckError, match="^" + name.replace(".", r"\.")):
            kind_from_name(name)

    @pytest.mark.parametrize(
        "name",
        [
            "Lorem Ipsum - lyrics (large print).docx",
            "Lorem Ipsum - lyrics (congregation sheet, large print).docx",
            "Lorem Ipsum - PPT lyrics (large  print).docx",
            "1-5-27 lyrics (large print).docx",
        ],
    )
    def test_large_print_lyrics_names(self, name: str) -> None:
        """When a lyrics name says large print, kind_from_name should refuse it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act & Assert
        with pytest.raises(CheckError, match="large print is for charts only"):
            kind_from_name(name)


class TestIsPptLyricsName:
    """Tests of :func:`songsheets.check.is_ppt_lyrics_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            pytest.param("Lorem - PPT lyrics.docx", True, id="plain"),
            pytest.param("Lorem - PPT Lyrics (no v2).docx", True, id="case and notes"),
            pytest.param("Lorem -  PPT  lyrics.docx", True, id="repeated spaces"),
            pytest.param("Lorem - lyrics.docx", False, id="plain lyrics"),
            pytest.param("Lorem - PPT lyrics notes.docx", False, id="words after the tail"),
            pytest.param("Lorem - PPT lyrics.txt", False, id="not a Word file"),
        ],
    )
    def test_the_name_ends_in_ppt_lyrics(self, name: str, expected: bool) -> None:
        """When a name is read, is_ppt_lyrics_name should be True only for a PPT lyrics tail.

        Function under test: :func:`songsheets.check.is_ppt_lyrics_name`
        """
        # Act
        result = is_ppt_lyrics_name(name)

        # Assert
        assert result is expected


class TestHasPptLyricsSheet:
    """Tests of :func:`songsheets.check.has_ppt_lyrics_sheet`."""

    def test_a_ppt_lyrics_sheet_counts(self, tmp_path: Path) -> None:
        """When a folder holds a PPT lyrics sheet, has_ppt_lyrics_sheet should be True.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        (tmp_path / "Lorem - PPT Lyrics (blues).docx").write_bytes(b"")

        # Act & Assert
        assert has_ppt_lyrics_sheet(tmp_path)

    def test_a_plain_lyrics_sheet_does_not(self, tmp_path: Path) -> None:
        """When a folder holds only a plain lyrics sheet, has_ppt_lyrics_sheet should be False.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        (tmp_path / "Lorem - lyrics.docx").write_bytes(b"")

        # Act & Assert
        assert not has_ppt_lyrics_sheet(tmp_path)

    def test_a_lock_file_does_not(self, tmp_path: Path) -> None:
        """When only a Word lock file is named PPT lyrics, has_ppt_lyrics_sheet should be False.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        (tmp_path / "~$Lorem - PPT lyrics.docx").write_bytes(b"")

        # Act & Assert
        assert not has_ppt_lyrics_sheet(tmp_path)

    def test_a_folder_entry_does_not(self, tmp_path: Path) -> None:
        """When the PPT lyrics name is a folder, has_ppt_lyrics_sheet should be False.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").mkdir()

        # Act & Assert
        assert not has_ppt_lyrics_sheet(tmp_path)

    def test_a_congregation_note_does_not(self, tmp_path: Path) -> None:
        """When the PPT lyrics name is a congregation sheet, has_ppt_lyrics_sheet should be False.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics (congregation sheet).docx").write_bytes(b"")

        # Act & Assert
        assert not has_ppt_lyrics_sheet(tmp_path)

    def test_a_refused_name_is_passed_over(self, tmp_path: Path) -> None:
        """When kind_from_name refuses a PPT lyrics name, has_ppt_lyrics_sheet should skip it.

        A lyrics name may not carry ``large print``, so ``kind_from_name`` raises for it; the
        folder test passes over it rather than failing, and finds the valid sheet beside it.

        Function under test: :func:`songsheets.check.has_ppt_lyrics_sheet`
        """
        # Arrange
        refused = tmp_path / "Lorem - PPT lyrics (large print).docx"
        refused.write_bytes(b"")
        alone = has_ppt_lyrics_sheet(tmp_path)
        (tmp_path / "Ipsum - PPT lyrics.docx").write_bytes(b"")

        # Act
        beside = has_ppt_lyrics_sheet(tmp_path)

        # Assert
        assert (alone, beside) == (False, True)


class TestKindFromPath:
    """Tests of :func:`songsheets.check.kind_from_path`."""

    def test_plain_lyrics_beside_ppt_lyrics_is_congregation(self, tmp_path: Path) -> None:
        """When a plain - lyrics sheet has a PPT lyrics sheet beside it, it should be congregation.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").write_bytes(b"")
        path = tmp_path / "Lorem - lyrics.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (CONGREGATION, True)

    def test_plain_lyrics_alone_is_slide(self, tmp_path: Path) -> None:
        """When a plain - lyrics sheet has no PPT lyrics sheet beside it, it should be slide.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - G.docx").write_bytes(b"")
        path = tmp_path / "Lorem - lyrics.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (SLIDE, False)

    def test_ppt_lyrics_itself_is_slide(self, tmp_path: Path) -> None:
        """When the file is the PPT lyrics sheet, kind_from_path should read it as slide.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - lyrics.docx").write_bytes(b"")
        path = tmp_path / "Lorem - PPT lyrics.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (SLIDE, False)

    def test_congregation_name_is_congregation_by_name(self, tmp_path: Path) -> None:
        """When the name says congregation sheet, the folder should not be what decides it.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").write_bytes(b"")
        path = tmp_path / "Lorem - lyrics (congregation sheet).docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (CONGREGATION, False)

    def test_a_lock_file_alone_leaves_it_slide(self, tmp_path: Path) -> None:
        """When only a Word lock file is named PPT lyrics, a plain - lyrics sheet is slide.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "~$Lorem - PPT lyrics.docx").write_bytes(b"")
        path = tmp_path / "Lorem - lyrics.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (SLIDE, False)

    def test_a_folder_entry_leaves_it_slide(self, tmp_path: Path) -> None:
        """When the PPT lyrics name is a folder, a plain - lyrics sheet is slide.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").mkdir()
        path = tmp_path / "Lorem - lyrics.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (SLIDE, False)

    def test_a_chart_is_not_looked_up(self, tmp_path: Path) -> None:
        """When the file is a chart, kind_from_path should leave it a chart.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").write_bytes(b"")
        path = tmp_path / "Lorem - G.docx"

        # Act
        result = kind_from_path(path)

        # Assert
        assert result == (KEYED, False)

    def test_an_unlistable_folder(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the folder cannot be listed, kind_from_path should raise naming the folder.

        Function under test: :func:`songsheets.check.kind_from_path`
        """
        # Arrange
        path = tmp_path / "Lorem - lyrics.docx"

        def refuse(self: Path) -> None:
            raise PermissionError(13, "Access is denied")

        monkeypatch.setattr(Path, "iterdir", refuse)

        # Act & Assert
        with pytest.raises(CheckError) as caught:
            kind_from_path(path)
        assert str(caught.value) == f"{tmp_path}: the folder cannot be listed: Access is denied"


class TestStripNotes:
    """Tests of :func:`songsheets.check.strip_notes`."""

    @pytest.mark.parametrize(
        ("stem", "bare", "notes"),
        [
            ("Lorem - G", "Lorem - G", []),
            ("Lorem - G (Blues, no  bridge)", "Lorem - G", ["blues", "no bridge"]),
            (
                "Lorem - lyrics (congregation sheet) (new)",
                "Lorem - lyrics",
                ["new", "congregation sheet"],
            ),
            ("Lorem (Live) - G", "Lorem (Live) - G", []),
        ],
        ids=["none", "one pair", "stacked", "title in parentheses"],
    )
    def test_notes_are_split_off_the_end(self, stem: str, bare: str, notes: list[str]) -> None:
        """When a stem ends in parenthesized notes, strip_notes should split them off.

        Function under test: :func:`songsheets.check.strip_notes`
        """
        # Act
        split = strip_notes(stem)

        # Assert
        assert split == (bare, notes)


class TestKind:
    """Tests of :class:`songsheets.check.Kind`."""

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, profile.CHART),
            (KEYED, profile.CHART),
            (LARGE_KEYED, profile.CHART_LARGE_PRINT),
            (SLIDE, profile.SLIDE_LYRICS),
            (CONGREGATION, profile.CONGREGATION_LYRICS),
            (COMBINED, profile.PACKET),
            (Kind(Sheet.COMBINED_CHORDS, large_print=True), profile.PACKET_LARGE_PRINT),
            (COMBINED_LYRICS, profile.PACKET_LYRICS),
        ],
    )
    def test_profile(self, kind: Kind, expected: profile.SheetProfile) -> None:
        """When a kind is asked for its profile, it should give the matching sheet profile.

        Function under test: :attr:`songsheets.check.Kind.profile`
        """
        # Act
        found = kind.profile

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, "numbers chart"),
            (KEY_CHANGE, "keyed chart in G,A"),
            (LARGE_KEYED, "keyed chart in G (large print)"),
            (COMBINED_LYRICS, "combined lyrics file"),
        ],
    )
    def test_describe(self, kind: Kind, expected: str) -> None:
        """When a kind is described, describe should name the sheet, keys and large print.

        Function under test: :meth:`songsheets.check.Kind.describe`
        """
        # Act
        text = kind.describe()

        # Assert
        assert text == expected

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [(KEYED, True), (NUMBERS, True), (SLIDE, False), (COMBINED_LYRICS, False)],
    )
    def test_is_chart(self, kind: Kind, expected: bool) -> None:
        """When a kind is asked, is_chart should say whether it is a single chart.

        Function under test: :attr:`songsheets.check.Kind.is_chart`
        """
        # Act
        found = kind.is_chart

        # Assert
        assert found is expected

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [(KEYED, False), (SLIDE, False), (COMBINED, True), (COMBINED_LYRICS, True)],
    )
    def test_is_combined(self, kind: Kind, expected: bool) -> None:
        """When a kind is asked, is_combined should say whether it is a combined file.

        Function under test: :attr:`songsheets.check.Kind.is_combined`
        """
        # Act
        found = kind.is_combined

        # Assert
        assert found is expected


class TestFinding:
    """Tests of :class:`songsheets.check.Finding`."""

    def test_str(self) -> None:
        """When a finding is printed, it should give where, what, and the rule in one line.

        Function under test: :meth:`songsheets.check.Finding.__str__`
        """
        # Arrange
        finding = Finding("6.5", "line 4", "an empty line whose break is 12 pt, not 7 pt")

        # Act
        text = str(finding)

        # Assert
        assert text == "line 4: an empty line whose break is 12 pt, not 7 pt (rules 6.5)"


class TestFormat:
    """Tests of :class:`songsheets.check.Format`."""

    @pytest.mark.parametrize(
        ("fmt", "expected"),
        [
            (Format(12.0), "regular 12 pt"),
            (Format(10.5, bold=True), "bold 10.5 pt"),
            (
                Format(11.0, bold=True, italic=True, superscript=True),
                "bold italic superscript 11 pt",
            ),
        ],
    )
    def test_describe(self, fmt: Format, expected: str) -> None:
        """When a format is described, describe should name its toggles and size.

        Function under test: :meth:`songsheets.check.Format.describe`
        """
        # Act
        text = fmt.describe()

        # Assert
        assert text == expected

    def test_of(self) -> None:
        """When a run is given, of should keep its size, bold, italic and superscript.

        Function under test: :meth:`songsheets.check.Format.of`
        """
        # Arrange
        source = Run("st", 11.0, bold=True, italic=True, superscript=True, font="Calibri")

        # Act
        fmt = Format.of(source)

        # Assert
        assert fmt == Format(11.0, bold=True, italic=True, superscript=True)


class TestAllowedFormats:
    """Tests of :func:`songsheets.check.allowed_formats`."""

    def test_chart(self) -> None:
        """When a regular chart is asked for, allowed_formats should list its ten formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(KEYED)

        # Assert
        assert found == {
            Format(16, bold=True),
            Format(10, italic=True),
            Format(12),
            Format(12, bold=True),
            Format(12, bold=True, superscript=True),
            Format(10, bold=True),
            Format(12, bold=True, italic=True),
            Format(12, italic=True),
            Format(11, bold=True, italic=True),
            Format(6),
        }

    def test_large_print_chart(self) -> None:
        """When a large print chart is asked for, allowed_formats should use the 2.6 sizes.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(LARGE_KEYED)

        # Assert
        assert {Format(18, bold=True), Format(14), Format(7)} <= found
        assert Format(12, bold=True, italic=True, superscript=True) in found
        assert Format(12) not in found

    @pytest.mark.parametrize("kind", [KEYED, LARGE_KEYED], ids=["regular", "large-print"])
    def test_a_6_sharp_4_chord_is_printed_in_allowed_formats(self, kind: Kind) -> None:
        """When F6#4 is printed on a chart, every run of it should be in allowed_formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Arrange
        profile = kind.profile
        runs = chord_runs("F6#4", Spelling("G", "G"), profile)

        # Act
        allowed = allowed_formats(kind)

        # Assert
        assert [run.text for run in runs] == ["F", "6#4"]
        assert {Format.of(run) for run in runs} <= allowed

    def test_large_print_chart_allows_each_chord_format(self) -> None:
        """When a large print chart is asked for, allowed_formats should give the chord style's.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(LARGE_KEYED)

        # Assert
        assert {
            Format(13, bold=True),
            Format(14, bold=True, superscript=True),
            Format(15, bold=True, superscript=True),
            Format(16, bold=True, superscript=True),
        } <= found
        assert Format(11, bold=True) not in found

    def test_regular_chart_allows_the_regular_chord_formats(self) -> None:
        """When a regular chart is asked for, allowed_formats should keep its chord formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(KEYED)

        # Assert
        assert {Format(10, bold=True), Format(12, bold=True, superscript=True)} <= found

    def test_slide_lyrics(self) -> None:
        """When a slide lyrics sheet is asked for, allowed_formats should list its six formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(SLIDE)

        # Assert
        assert found == {
            Format(14, bold=True),
            Format(10, italic=True),
            Format(14),
            Format(12, bold=True),
            Format(12, italic=True),
            Format(6),
        }

    def test_congregation_lyrics(self) -> None:
        """When a congregation sheet is asked for, there should be no marker or note format.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(CONGREGATION)

        # Assert
        assert found == {Format(14, bold=True), Format(10, italic=True), Format(14), Format(6)}

    @pytest.mark.parametrize("kind", [COMBINED, COMBINED_LYRICS])
    def test_combined_files_are_not_listed(self, kind: Kind) -> None:
        """When a combined file is asked for, allowed_formats should raise: not checked yet.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act & Assert
        with pytest.raises(ValueError, match="not checked yet"):
            allowed_formats(kind)


class TestCheckPage:
    """Tests of :func:`songsheets.check.check_page`."""

    def test_house_page(self) -> None:
        """When the page is the house page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Act
        findings = check_page(PageSetup(), KEYED)

        # Assert
        assert findings == []

    def test_old_bottom_margin(self) -> None:
        """When the bottom margin is the older 0.3 in, check_page should report it in inches.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=432)

        # Act
        findings = check_page(page, KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.2", "page setup", "bottom margin is 0.3 in (432); the rules say 0.2 in (288)"
            )
        ]

    @pytest.mark.parametrize(
        ("field", "words"),
        [
            ("page_width", "page width"),
            ("page_height", "page height"),
            ("margin_top", "top margin"),
            ("margin_bottom", "bottom margin"),
            ("margin_left", "left margin"),
            ("margin_right", "right margin"),
            ("column_gap", "column gap"),
        ],
    )
    def test_each_length_is_compared(self, field: str, words: str) -> None:
        """When one page length is a twip off, check_page should report exactly that length.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = replace(PageSetup(), **{field: getattr(PageSetup(), field) + 1})

        # Act
        findings = check_page(page, KEYED)

        # Assert
        assert len(findings) == 1
        assert findings[0].rule == "6.2"
        assert findings[0].message.startswith(words)

    def test_one_column(self) -> None:
        """When the page has one column, check_page should report the column count.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Act
        findings = check_page(PageSetup(columns=1), SLIDE)

        # Assert
        assert findings == [Finding("6.2", "page setup", "1 column; the rules say 2")]

    def test_combined_chords_file(self) -> None:
        """When a combined chords file has the packet page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=720, margin_left=432, margin_right=720)

        # Act
        findings = check_page(page, COMBINED)

        # Assert
        assert findings == []

    def test_combined_lyrics_file(self) -> None:
        """When a combined lyrics file has its own page, check_page should report nothing.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=432)

        # Act
        findings = check_page(page, COMBINED_LYRICS)

        # Assert
        assert findings == []

    def test_combined_lyrics_file_on_the_chords_page(self) -> None:
        """When a combined lyrics file has the chords packet's page, each margin is reported.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Arrange
        page = PageSetup(margin_bottom=720, margin_left=432, margin_right=720)

        # Act
        findings = check_page(page, COMBINED_LYRICS)

        # Assert
        assert [finding.message for finding in findings] == [
            "bottom margin is 0.5 in (720); the rules say 0.3 in (432)",
            "left margin is 0.3 in (432); the rules say 0.2 in (288)",
            "right margin is 0.5 in (720); the rules say 0.2 in (288)",
        ]


class TestCheckFooter:
    """Tests of :func:`songsheets.check.check_footer`."""

    @pytest.mark.parametrize(
        ("kind", "footer", "expected"),
        [
            (KEYED, None, []),
            (KEYED, PACKET_FOOTER, [Finding("1.1", "footer", "a single sheet has no footer")]),
            (COMBINED, PACKET_FOOTER, []),
            (COMBINED_LYRICS, PACKET_FOOTER, []),
            (
                COMBINED,
                None,
                [Finding("1.5 item 4", "footer", "a combined file needs the license footer")],
            ),
        ],
    )
    def test_footer_present_or_not(
        self, kind: Kind, footer: Footer | None, expected: list[Finding]
    ) -> None:
        """When a file has or lacks a footer, check_footer should want one only on combined files.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        doc = document(chart_lines(), footer=footer)

        # Act
        findings = check_footer(doc, kind)

        # Assert
        assert findings == expected

    def test_wrong_footer(self) -> None:
        """When the footer's text, size and page number are wrong, check_footer should say each.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("Lorem 00000", 8),), page_number_size=10.0)
        doc = document(chart_lines(), footer=footer)

        # Act
        findings = check_footer(doc, COMBINED)

        # Assert
        assert [finding.message for finding in findings] == [
            "the footer does not start 'CCLI License #'",
            "the license text is 8 pt; the rules say 6 pt",
            "the page number is 10 pt; the rules say 12 pt",
        ]

    def test_license_text_font_and_bold(self) -> None:
        """When the license text is bold and in Calibri, check_footer should say each.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(
            center=(run("CCLI License # 00000", 6, bold=True, font="Calibri"),),
            page_number_size=12.0,
        )

        # Act
        findings = check_footer(document(chart_lines(), footer=footer), COMBINED)

        # Assert
        assert findings == [
            Finding("6.3", "footer", "the license text is in Calibri, not Arial"),
            Finding("1.5 item 4", "footer", "the license text is bold"),
        ]

    def test_no_page_number(self) -> None:
        """When a combined file's footer has no page number, check_footer should say so.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("CCLI License # 00000", 6),), page_number_size=None)

        # Act
        findings = check_footer(document(chart_lines(), footer=footer), COMBINED)

        # Assert
        assert findings == [Finding("1.5 item 4", "footer", "the footer has no page number")]

    def test_license_number_is_not_printed(self) -> None:
        """When the license text is the wrong size, check_footer should not print the number.

        Function under test: :func:`songsheets.check.check_footer`
        """
        # Arrange
        footer = Footer(center=(run("CCLI License # 13579", 8),), page_number_size=12.0)

        # Act
        findings = check_footer(document(chart_lines(), footer=footer), COMBINED)

        # Assert
        assert findings
        assert all("13579" not in str(finding) for finding in findings)


class TestCheckLeftBehind:
    """Tests of :func:`songsheets.check.check_left_behind`."""

    def test_nothing_left_behind(self) -> None:
        """When docx_io counted nothing, check_left_behind should report nothing.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Act
        findings = check_left_behind(chart())

        # Assert
        assert findings == []

    @pytest.mark.parametrize("key", ["headers", "footers"])
    def test_a_page_header_or_extra_footer_is_a_finding_under_the_catch_all_item(
        self, key: str
    ) -> None:
        """When docx_io counted a header or an extra footer, check_left_behind reports it.

        Neither is a house-format item of its own, so both fall to 1.2 item 3, as ``footers``
        always did. A chart with a page header is no longer clean.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(chart_lines(), left_behind={key: 2})

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert findings == [Finding("1.2 item 3", "file", f"{key}: 2 in the file")]

    def test_each_key_once_with_its_rule(self) -> None:
        """When docx_io counted several things, each should be reported once with its rule.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(
            chart_lines(),
            left_behind={"tabs": 2, "colored text": 1, "styles": 3, "comments": 0},
        )

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert findings == [
            Finding("1.3 item 2", "file", "colored text: 1 in the file"),
            Finding("1.2 item 3", "file", "styles: 3 in the file"),
            Finding("6.4", "file", "tabs: 2 in the file"),
        ]

    @pytest.mark.parametrize(
        ("key", "rule"),
        [
            ("tabs", "6.4"),
            ("tables", "6.4"),
            ("page breaks", "6.4"),
            ("section breaks", "6.1"),
            ("sizes out of range", "6.3"),
            ("page setup out of range", "6.2"),
            ("underlined text", "1.3 item 2"),
            ("colored text", "1.3 item 2"),
            ("highlights", "1.3 item 2"),
            ("capitals", "1.3 item 2"),
            ("strikethrough", "1.3 item 2"),
            ("subscript", "1.3 item 2"),
            ("hidden text", "1.3 item 2"),
            ("alignment", "1.2 item 2"),
            ("indents", "1.2 item 2"),
            ("space before", "1.2 item 2"),
            ("fixed line heights", "1.2 item 2"),
            ("styles", "1.2 item 3"),
        ],
    )
    def test_rule_of_each_key(self, key: str, rule: str) -> None:
        """When docx_io counted a key, check_left_behind should report it under its rules item.

        Every key of the checker's table is listed, and ``styles`` stands for any other key.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(chart_lines(), left_behind={key: 1})

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert rules(findings) == {rule}


class TestNumberedLines:
    """Tests of :func:`songsheets.check.numbered_lines`."""

    def test_numbers_run_across_paragraphs(self) -> None:
        """When a file has two paragraphs, numbered_lines should number lines across both.

        Function under test: :func:`songsheets.check.numbered_lines`
        """
        # Arrange
        doc = document((TITLE, AUTHORS), (VERSE,), breaks=(False, True))

        # Act
        found = numbered_lines(doc)

        # Assert
        assert [(n.number, n.paragraph, n.line) for n in found] == [
            (1, 0, TITLE),
            (2, 0, AUTHORS),
            (3, 1, VERSE),
        ]


class TestIsLabel:
    """Tests of :func:`songsheets.check.is_label`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Verse 1", True),
            ("Verse 12", True),
            ("Chorus", True),
            ("Chorus 2", True),
            ("Pre-Chorus 2", True),
            ("Refrain", True),
            ("Reading", True),
            ("Tag ", True),
            ("Turn", False),
            ("Prechorus", False),
            ("chorus", True),
            ("VERSE 1", True),
            ("pre-chorus 2", True),
            ("Bridge 2:", True),
            ("Turn G", False),
            ("Chorus G", False),
            ("Chorus 2 G", False),
            ("Verse one", False),
            ("End:", False),
        ],
    )
    def test_labels(self, text: str, expected: bool) -> None:
        """When bold text is read, is_label should accept a label word and numbers only.

        The letter case of the label word does not matter here; ``label_breaks`` judges it.

        Function under test: :func:`songsheets.check.is_label`
        """
        # Act & Assert
        assert is_label(text) is expected


class TestIsPublicDomain:
    """Tests of :func:`songsheets.check.is_public_domain`."""

    @pytest.mark.parametrize(
        ("credit", "expected"),
        [
            ("Public Domain", True),
            ("public domain", True),
            ("Lorem/Ipsum: Public Domain", True),
            ("Lorem & Ipsum: Public Domain", True),
            ("  Public Domain", True),
            ("Lorem: Public Domain; Ipsum: Public Domain", True),
            ("Lorem: Public Domain Ipsum: Public Domain", True),
            ("Lorem/Ipsum: Public Domain;", True),
            ("Lorem: Public Domain Ipsum: 0000 Dolor Publishing", False),
            ("Lorem: Public Domain; Ipsum: Dolor Publishing", False),
            ("Public Domain; arr. Lorem Ipsum", False),
            ("0000 Lorem Ipsum Publishing", False),
            ("Public Domainlorem", False),
            ("Lorem: Dolor: Public Domain", False),
            ("", False),
        ],
    )
    def test_credits(self, credit: str, expected: bool) -> None:
        """When a copyright text is read, is_public_domain should accept a public domain credit.

        Function under test: :func:`songsheets.check.is_public_domain`
        """
        # Act & Assert
        assert is_public_domain(credit) is expected


class TestIsPublicDomainLine:
    """Tests of :func:`songsheets.check.is_public_domain_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("\N{COPYRIGHT SIGN} Lorem: Public Domain", True, id="the credit alone"),
            pytest.param(
                "\N{COPYRIGHT SIGN} Lorem: Public Domain CCLI License # 00000",
                True,
                id="with a license number",
            ),
            pytest.param("Lorem: Public Domain", False, id="no copyright sign"),
            pytest.param(
                "\N{COPYRIGHT SIGN} Lorem: Public Domain Ipsum: 2001 Dolor",
                False,
                id="half in the public domain",
            ),
            pytest.param(
                "CCLI Song # 0000000 \N{COPYRIGHT SIGN} Lorem: Public Domain",
                False,
                id="with a song number",
            ),
        ],
    )
    def test_lines(self, text: str, expected: bool) -> None:
        """When a line is read, is_public_domain_line should accept only a whole credit line.

        Function under test: :func:`songsheets.check.is_public_domain_line`
        """
        # Act & Assert
        assert is_public_domain_line(text) is expected


class TestLabelBreaks:
    """Tests of :func:`songsheets.check.label_breaks`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Verse 1", []),
            ("Pre-Chorus 2", []),
            ("chorus", ["a label whose letter case differs from the house spelling"]),
            ("VERSE 1", ["a label whose letter case differs from the house spelling"]),
            ("Bridge 2:", ["a label with a colon after it"]),
            (
                "bridge:",
                [
                    "a label whose letter case differs from the house spelling",
                    "a label with a colon after it",
                ],
            ),
            ("Turn", []),
            ("Turn G", []),
        ],
    )
    def test_breaks(self, text: str, expected: list[str]) -> None:
        """When a label is read, label_breaks should name how its spelling differs.

        Function under test: :func:`songsheets.check.label_breaks`
        """
        # Act & Assert
        assert label_breaks(text) == expected


class TestLooksLikeLabel:
    """Tests of :func:`songsheets.check.looks_like_label`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Turn", True),
            ("Prechorus", True),
            ("End:", True),
            ("Lorem 2", True),
            ("Lorem Ipsum 2", False),
            ("Turn G", False),
            ("Turn 2 3", True),
            ("Chorus", False),
            ("X", False),
            ("G", False),
            ("Am", False),
            ("Dsus", False),
            ("G          C", False),
            ("1          4", False),
            ("V1-C-V2", False),
            ("N.C.", False),
        ],
    )
    def test_shapes(self, text: str, expected: bool) -> None:
        """When bold text is read, looks_like_label should spot words that are not chords.

        Function under test: :func:`songsheets.check.looks_like_label`
        """
        # Act & Assert
        assert looks_like_label(text) is expected


class TestIsChordOnly:
    """Tests of :func:`songsheets.check.is_chord_only`."""

    @pytest.mark.parametrize(
        ("text", "sheet", "expected"),
        [
            ("A E | D", Sheet.KEYED_CHART, True),
            ("G", Sheet.KEYED_CHART, True),
            ("N.C. | G", Sheet.KEYED_CHART, True),
            ("1 4 | 5", Sheet.NUMBERS_CHART, True),
            ("1", Sheet.NUMBERS_CHART, True),
            ("A E | D", Sheet.NUMBERS_CHART, False),
            ("1 4 | 5", Sheet.KEYED_CHART, False),
            ("Lorem, ipsum dolor", Sheet.KEYED_CHART, False),
            ("G dolor", Sheet.KEYED_CHART, False),
            ("G          C", Sheet.KEYED_CHART, False),
            ("   G", Sheet.KEYED_CHART, False),
            ("4  | 1", Sheet.NUMBERS_CHART, False),
            ("", Sheet.KEYED_CHART, False),
            ("G C | D x2", Sheet.KEYED_CHART, True),
            ("G C | D X3", Sheet.KEYED_CHART, True),
            ("G x1", Sheet.KEYED_CHART, True),
            ("6m 1 | 4 x2", Sheet.NUMBERS_CHART, True),
            ("x2 G C", Sheet.KEYED_CHART, False),
            ("G x2 C", Sheet.KEYED_CHART, False),
            ("x2", Sheet.KEYED_CHART, False),
            ("| x2", Sheet.KEYED_CHART, False),
            ("G C x2 x2", Sheet.KEYED_CHART, False),
            ("G C 2x", Sheet.KEYED_CHART, False),
            ("G C (x2)", Sheet.KEYED_CHART, False),
            ("G C x", Sheet.KEYED_CHART, False),
            ("G - C - D", Sheet.KEYED_CHART, False),
        ],
    )
    def test_spacing_and_spelling(self, text: str, sheet: Sheet, expected: bool) -> None:
        """When a chord line is read, is_chord_only should want single spaces and chords only.

        Function under test: :func:`songsheets.check.is_chord_only`
        """
        # Act & Assert
        assert is_chord_only(text, sheet) is expected


class TestCheckRuns:
    """Tests of :func:`songsheets.check.check_runs`."""

    def test_clean_chart(self) -> None:
        """When every run has a house format, check_runs should report nothing.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        cue = line(run("Verse 1  ", bold=True), run("lorem", 11, bold=True, italic=True))
        doc = chart(cue, CHORDS, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_repeat_count_ends_a_chord_line(self) -> None:
        """When a bold chord line ends with a repeat count, check_runs should report nothing.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G C | D x2", bold=True), break_bold=True)
        doc = chart(VERSE, chords, VERSE, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_one_finding_per_kind_of_break(self) -> None:
        """When two lyric lines are 11 pt, check_runs should report once, naming the first.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        small = line(run("Lorem ipsum dolor", 11))
        doc = chart(VERSE, CHORDS, small, CHORDS, small)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.3",
                "line 7 (Lorem ipsum) and 1 more",
                "regular 11 pt text, which a keyed chart does not use",
            )
        ]

    def test_two_runs_on_one_line_count_once(self) -> None:
        """When one line has two 11 pt runs, check_runs should not report more lines.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        split = line(run("Lorem ", 11), run("ipsum", 11))
        doc = chart(VERSE, CHORDS, split)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.where for finding in findings] == ["line 7 (Lorem ipsum)"]

    def test_fine_space_not_bold(self) -> None:
        """When a fine space on a chord line is not bold, check_runs should say so.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G   ", bold=True), run(" ", 6), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("2.3 chord line item 4a", "line 6 (G C)", "a fine space that is not bold")
        ]

    def test_bold_fine_space(self) -> None:
        """When a fine space on a chord line is bold, check_runs should report nothing.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G   ", bold=True), run(" ", 6, bold=True), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_regular_space_on_chord_line(self) -> None:
        """When a chord line holds a regular 12 pt space, check_runs should report the line.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run("G", bold=True), run("      "), run("C", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert rules(findings) == {"2.3 chord line item 1"}

    @pytest.mark.parametrize(("kind", "expected"), [(NUMBERS, []), (KEYED, ["6.3"])])
    def test_flat_sign_font(self, kind: Kind, expected: list[str]) -> None:
        """When a flat sign is in Segoe UI Symbol, check_runs should accept it on numbers charts.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        chords = line(run(FLAT, bold=True, font="Segoe UI Symbol"), run("7", bold=True))
        doc = chart(VERSE, chords, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), kind)

        # Assert
        assert [finding.rule for finding in findings] == expected

    def test_other_font(self) -> None:
        """When a lyric is in another font, check_runs should name the font.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, line(run("Lorem ipsum", font="Calibri")))

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.message for finding in findings] == ["text in Calibri, not Arial"]

    @pytest.mark.parametrize("last", [CCLI, PD_CREDIT], ids=["ccli", "public domain"])
    def test_large_print_ccli_may_be_smaller(self, last: Line) -> None:
        """When a large print chart's CCLI line is under 7 pt, check_runs should accept it.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        big = (
            line(run("Lorem Ipsum", 18, bold=True)),
            line(run("Dolor Sit", 10, italic=True)),
            SPACER,
            line(run("Verse 1", 14, bold=True)),
            line(run("Lorem ipsum", 14)),
            last,
        )

        # Act
        findings = check_runs(numbered_lines(document(big)), LARGE_KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("kind", "superscript", "expected"),
        [
            pytest.param(KEYED, False, set(), id="regular, on the line"),
            pytest.param(KEYED, True, {"6.3"}, id="regular, superscript"),
            pytest.param(LARGE_KEYED, True, set(), id="large print, superscript"),
            pytest.param(LARGE_KEYED, False, {"2.5 item 3"}, id="large print, on the line"),
        ],
    )
    def test_ordinal_ending_in_a_cue(
        self, kind: Kind, superscript: bool, expected: set[str]
    ) -> None:
        """When a cue holds 1st, check_runs should want st on the line, superscript in large print.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        body, cue, title = (14.0, 12.0, 18.0) if kind.large_print else (12.0, 11.0, 16.0)
        label = line(
            run("Verse 1  ", body, bold=True),
            run("intro: 1", cue, bold=True, italic=True),
            run("st", cue, bold=True, italic=True, superscript=superscript),
            run(" linea", cue, bold=True, italic=True),
        )
        lines = (
            line(run("Lorem Ipsum", title, bold=True)),
            line(run("Dolor Sit", 10, italic=True)),
            SPACER,
            label,
            line(run("Lorem ipsum", body)),
            line(run("CCLI Song # 0000000", 6), break_size=6),
        )

        # Act
        findings = check_runs(numbered_lines(document(lines)), kind)

        # Assert
        assert rules(findings) == expected

    @staticmethod
    def _large_print(lyric: Line, ccli: Line) -> Document:
        """Return a large print chart with ``lyric`` under its label and ``ccli`` at the end."""
        return document(
            (
                line(run("Lorem Ipsum", 18, bold=True)),
                line(run("Dolor Sit", 10, italic=True)),
                SPACER,
                line(run("Verse 1", 14, bold=True)),
                lyric,
                ccli,
            )
        )

    def test_large_print_small_lyric_line(self) -> None:
        """When a large print chart has a regular 6 pt lyric line, check_runs should report 6.3.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = self._large_print(
            line(run("Lorem ipsum", 6)), line(run("CCLI Song # 0000000", 6), break_size=6)
        )

        # Act
        findings = check_runs(numbered_lines(doc), LARGE_KEYED)

        # Assert
        assert [finding.rule for finding in findings] == ["6.3"]
        assert "regular 6 pt" in findings[0].message

    def test_large_print_ccli_line_over_its_size(self) -> None:
        """When a large print chart's CCLI line is 9 pt, check_runs should report 6.3.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = self._large_print(
            line(run("Lorem ipsum", 14)), line(run("CCLI Song # 0000000", 9), break_size=6)
        )

        # Act
        findings = check_runs(numbered_lines(doc), LARGE_KEYED)

        # Assert
        assert [finding.rule for finding in findings] == ["6.3"]
        assert "regular 9 pt" in findings[0].message

    def test_header_is_not_a_chord_line(self) -> None:
        """When a bold road map has a regular run of spaces, check_runs should not judge it.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        road_map = line(run("V1-C", bold=True), run("    "), run("V2", bold=True), break_size=7)
        lines = (TITLE, AUTHORS, road_map, SPACER, VERSE, CHORDS, LYRIC, SPACER, CCLI, MARK)

        # Act
        findings = check_runs(numbered_lines(document(lines)), KEYED)

        # Assert
        assert findings == []

    def test_note_is_not_a_chord_line(self) -> None:
        """When a note has bold chords and regular spaces, check_runs should not judge it.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        note = line(
            run("outro:", italic=True),
            run("  "),
            run("G", bold=True),
            run("   "),
            run("C", bold=True),
        )
        doc = chart(VERSE, note, CHORDS, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize("ordinal", ["2nd", "3rd", "4th"])
    def test_large_print_ordinal_endings(self, ordinal: str) -> None:
        """When a large print cue holds any ordinal on the line, check_runs should report 2.5.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        label = line(
            run("Verse 1  ", 14, bold=True), run(f"intro: {ordinal}", 12, bold=True, italic=True)
        )
        lines = (
            line(run("Lorem Ipsum", 18, bold=True)),
            line(run("Dolor Sit", 10, italic=True)),
            SPACER,
            label,
            line(run("Lorem ipsum", 14)),
            line(run("CCLI Song # 0000000", 6), break_size=6),
        )

        # Act
        findings = check_runs(numbered_lines(document(lines)), LARGE_KEYED)

        # Assert
        assert rules(findings) == {"2.5 item 3"}

    def test_combined_file_fonts_only(self) -> None:
        """When a combined file has odd sizes, check_runs should check only its fonts.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        doc = document((line(run("Lorem ipsum", 9)), line(run("Dolor", font="Calibri"))))

        # Act
        findings = check_runs(numbered_lines(doc), COMBINED)

        # Assert
        assert [finding.message for finding in findings] == ["text in Calibri, not Arial"]


class TestCheckParagraphs:
    """Tests of :func:`songsheets.check.check_paragraphs`."""

    def test_one_paragraph(self) -> None:
        """When a single sheet is one paragraph, check_paragraphs should report nothing.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_two_paragraphs(self) -> None:
        """When a single chart has two paragraphs, check_paragraphs should report rule 6.1.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, AUTHORS, ROAD_MAP, SPACER), (VERSE, CHORDS, LYRIC, CCLI, MARK))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [Finding("6.1", "file", "2 paragraphs; a single sheet is one paragraph")]

    def test_key_change_column_break(self) -> None:
        """When a chart's one column break comes before a modulate cue, it should pass.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (SPACER, MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == []

    @pytest.mark.parametrize("sheet", [KEYED, NUMBERS, KEY_CHANGE])
    def test_column_break_keeping_a_section_together(self, sheet: Kind) -> None:
        """When a chart's one column break comes directly before a section label, it should pass.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = broken_chart((VERSE, CHORDS, LYRIC, SPACER), (VERSE, CHORDS, LYRIC))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), sheet)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("sheet", "cue"), [(KEYED, "modulate to"), (NUMBERS, "modulate up/down")]
    )
    @pytest.mark.parametrize(
        ("column_one", "column_two"),
        [((VERSE, CHORDS), (LYRIC,)), ((VERSE,), (CHORDS, LYRIC))],
        ids=["before a lyric line", "before a chord line"],
    )
    def test_column_break_inside_a_section(
        self,
        sheet: Kind,
        cue: str,
        column_one: tuple[Line, ...],
        column_two: tuple[Line, ...],
    ) -> None:
        """When a chart's column break falls inside a section, it should be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = broken_chart(column_one, column_two)
        first = next(each for each in numbered_lines(doc) if each.paragraph == 1)

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), sheet)

        # Assert
        assert findings == [
            Finding(
                "6.4",
                line_place(first),
                "a column break that is not directly before a section label"
                f" and has no '{cue}' cue on the section after it",
            )
        ]

    def test_column_break_before_a_spacer_and_a_label_without_cue(self) -> None:
        """When a break puts a spacer above a label with no cue, it should be reported.

        The spacer of a kept-together section stays at the bottom of column one (rules 2.8
        item 3); only a key change lines column two up with empty lines (rules 2.4 item 1c).

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = broken_chart((VERSE, CHORDS, LYRIC), (SPACER, VERSE, CHORDS, LYRIC))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "6.4",
                "line 8",
                "a column break with an empty line above the section after it;"
                " the spacer before a section stays at the bottom of column one",
            )
        ]

    def test_keeping_a_section_together_does_not_excuse_an_unbroken_key_change(self) -> None:
        """When a kept-together break sits beside a modulate cue in column one, the cue is reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = broken_chart(
            (VERSE, CHORDS, LYRIC, SPACER, MODULATE, CHORDS, LYRIC, SPACER), (VERSE, CHORDS, LYRIC)
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == [
            Finding(
                "2.4 item 1b",
                "line 9 (Chorus modulate)",
                "a key change cue on a section that does not start a new column",
            )
        ]

    def test_column_break_ending_a_chart(self) -> None:
        """When a chart's one column break has no lines after it, it should be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(chart_lines(VERSE, CHORDS, LYRIC), (), breaks=(False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert [(f.rule, f.where) for f in findings] == [("6.4", "end of file")]

    @pytest.mark.parametrize("cue", ["modulate up a whole step", "modulate down 5 half steps"])
    def test_numbers_chart_key_change_column_break(self, cue: str) -> None:
        """When a numbers chart's column break has a modulate up or down cue, it should pass.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        label = line(run("Chorus  ", bold=True), run(cue, 11, bold=True, italic=True))
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (SPACER, label, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), NUMBERS)

        # Assert
        assert findings == []

    def test_key_change_cue_without_a_column_break(self) -> None:
        """When a modulate cue is on a section in the first column, it should be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, MODULATE, CHORDS, LYRIC)

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == [
            Finding(
                "2.4 item 1b",
                "line 9 (Chorus modulate)",
                "a key change cue on a section that does not start a new column",
            )
        ]

    def test_key_change_cue_late_in_the_second_column(self) -> None:
        """When a modulate cue is not on the first section after the break, it is reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (SPACER, VERSE, CHORDS, LYRIC, SPACER, MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert [(f.rule, f.where) for f in findings] == [
            ("6.4", "line 8"),
            ("2.4 item 1b", "line 13 (Chorus modulate)"),
        ]

    def test_numbers_chart_cue_without_a_column_break(self) -> None:
        """When a numbers chart's modulate up cue has no column break, it should be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        label = line(run("Chorus  ", bold=True), run("modulate up 2", 11, bold=True, italic=True))
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, label, CHORDS, LYRIC)

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), NUMBERS)

        # Assert
        assert rules(findings) == {"2.4 item 1b"}

    def test_a_column_break_on_a_one_key_chart_is_not_added(self) -> None:
        """When a column break has a cue but the name has one key, nothing more is reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (SPACER, MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_column_break_with_no_lines_after_it(self) -> None:
        """When a column break ends the file, check_paragraphs should report it at the end.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, LYRIC, CCLI), (), breaks=(False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), SLIDE)

        # Assert
        assert findings == [Finding("6.4", "end of file", "a column break")]

    def test_two_column_breaks_on_a_chart(self) -> None:
        """When a chart has two column breaks, check_paragraphs should report both.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC),
            (MODULATE, CHORDS, LYRIC),
            (MODULATE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert [finding.rule for finding in findings] == ["6.4", "6.4"]

    def test_two_column_breaks_before_labels(self) -> None:
        """When a chart has two breaks, each before a label, check_paragraphs should report both.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC, SPACER),
            (VERSE, CHORDS, LYRIC, SPACER),
            (VERSE, CHORDS, LYRIC, SPACER, CCLI, MARK),
            breaks=(False, True, True),
        )

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.4", "line 9 (Verse 1)", "one of 2 column breaks; a chart has at most one"),
            Finding("6.4", "line 13 (Verse 1)", "one of 2 column breaks; a chart has at most one"),
        ]

    def test_column_break_before_a_label_on_a_lyrics_sheet(self) -> None:
        """When a lyrics sheet has a column break before a label, it should still be reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, LYRIC, SPACER), (VERSE, LYRIC, CCLI), breaks=(False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), SLIDE)

        # Assert
        assert findings == [Finding("6.4", "line 4 (Verse 1)", "a column break")]

    def test_column_break_on_a_lyrics_sheet(self) -> None:
        """When a lyrics sheet has a column break, check_paragraphs should report it.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((TITLE, LYRIC), (LYRIC, CCLI), breaks=(False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), SLIDE)

        # Assert
        assert findings == [Finding("6.4", "line 3 (Lorem ipsum)", "a column break")]

    def test_combined_file(self) -> None:
        """When a combined file has many paragraphs and column breaks, nothing is reported.

        Function under test: :func:`songsheets.check.check_paragraphs`
        """
        # Arrange
        doc = document((LYRIC,), (VERSE,), (LYRIC,), breaks=(False, False, True))

        # Act
        findings = check_paragraphs(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []


class TestCheckParagraphSpacing:
    """Tests of :func:`songsheets.check.check_paragraph_spacing`."""

    @pytest.mark.parametrize(
        ("kind", "after", "line_spacing", "expected"),
        [
            pytest.param(COMBINED, None, None, [], id="nothing set: 0 pt, single"),
            pytest.param(COMBINED, 160, 240, [], id="chords file, house spacing"),
            pytest.param(COMBINED_LYRICS, 160, 240, [], id="lyrics file, house spacing"),
            pytest.param(COMBINED, 0, 240, [], id="a gap closed up to fit a column"),
            pytest.param(COMBINED, 80, 240, [], id="a gap closed up part way"),
            pytest.param(
                COMBINED, 240, 240, ["12 pt after a paragraph, more than 8 pt"], id="12 pt after"
            ),
            pytest.param(
                COMBINED, 170, 240, ["8.5 pt after a paragraph, more than 8 pt"], id="8.5 pt"
            ),
            pytest.param(
                COMBINED_LYRICS, 160, 259, ["line spacing 1.079, not single"], id="1.079 lines"
            ),
            pytest.param(COMBINED, 160, 241, ["line spacing 1.004, not single"], id="near single"),
        ],
    )
    def test_combined_files(
        self, kind: Kind, after: int | None, line_spacing: int | None, expected: list[str]
    ) -> None:
        """When a combined file's paragraphs are spaced, only 3A item 2 breaks are reported.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(document((LYRIC,), (VERSE, LYRIC)), after, line_spacing)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), kind)

        # Assert
        assert [finding.message for finding in findings] == expected
        assert rules(findings) <= {"3A item 2"}

    def test_one_finding_names_the_first_paragraph(self) -> None:
        """When two paragraphs break the rule alike, it should be reported once, naming the first.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(document((LYRIC,), (VERSE, LYRIC)), 240)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == [
            Finding(
                "3A item 2",
                "line 1 (Lorem ipsum) and 1 more",
                "12 pt after a paragraph, more than 8 pt",
            )
        ]

    @pytest.mark.parametrize("kind", [NUMBERS, KEYED, LARGE_KEYED, SLIDE, CONGREGATION])
    def test_single_sheets_are_not_checked(self, kind: Kind) -> None:
        """When a single sheet has Word's 8 pt after and 1.08 lines, nothing should be reported.

        Function under test: :func:`songsheets.check.check_paragraph_spacing`
        """
        # Arrange
        doc = spaced(chart(VERSE, CHORDS, LYRIC), 160, 259)

        # Act
        findings = check_paragraph_spacing(doc, numbered_lines(doc), kind)

        # Assert
        assert findings == []


class TestCheckSpacers:
    """Tests of :func:`songsheets.check.check_spacers`."""

    def test_clean_chart(self) -> None:
        """When every empty line is a 7 pt spacer, check_spacers should report nothing.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_non_breaking_spaces_make_an_empty_line(self) -> None:
        """When a line holds only non-breaking spaces, check_spacers should judge it as empty.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        blank = line(run(chr(0xA0) * 2), break_size=12)
        doc = chart(VERSE, CHORDS, LYRIC, blank, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert rules(findings) == {"6.5"}

    def test_full_size_blank_line(self) -> None:
        """When an empty line's break is 12 pt, check_spacers should report rule 6.5.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, line(), VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.5", "line 8", "an empty line whose break is 12 pt, not 7 pt")
        ]

    def test_two_spacers_in_a_row(self) -> None:
        """When two spacers are in a row, check_spacers should report rule 1.4 item 1.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [Finding("1.4 item 1", "line 9", "two empty lines in a row")]

    def test_large_print_spacer(self) -> None:
        """When a large print chart's spacer is 7 pt, check_spacers should want 8 pt.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_spacers(doc, numbered_lines(doc), LARGE_KEYED)

        # Assert
        assert {finding.message for finding in findings} == {
            "an empty line whose break is 7 pt, not 8 pt"
        }

    def test_key_change_lining_up_lines(self) -> None:
        """When column two starts with lining-up empty lines, check_spacers should allow them.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        column_two = (
            line(break_size=16),
            line(break_size=10),
            line(),
            SPACER,
            MODULATE,
            CHORDS,
            LYRIC,
            SPACER,
            CCLI,
            MARK,
        )
        doc = document(
            (TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, CHORDS, LYRIC, line()),
            column_two,
            breaks=(False, True),
        )

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEY_CHANGE)

        # Assert
        assert findings == []

    def test_spacer_ending_column_one_above_a_kept_together_section(self) -> None:
        """When a kept-together section's spacer is the wrong size, check_spacers should report it.

        The spacer stays at the bottom of column one (rules 2.8 item 3), so it is not one of
        the lines that line up a key change's second column (rules 2.4 item 1c).

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = broken_chart((VERSE, CHORDS, LYRIC, line()), (VERSE, CHORDS, LYRIC))

        # Act
        findings = check_spacers(doc, numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.5", "line 8", "an empty line whose break is 12 pt, not 7 pt")
        ]

    def test_combined_file(self) -> None:
        """When a combined file has small blank lines, check_spacers should report nothing.

        Function under test: :func:`songsheets.check.check_spacers`
        """
        # Arrange
        doc = document((LYRIC, line(break_size=3), line(break_size=3), LYRIC))

        # Act
        findings = check_spacers(doc, numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []


class TestCheckEnds:
    """Tests of :func:`songsheets.check.check_ends`."""

    def test_title_and_ccli(self) -> None:
        """When a chart has its title and CCLI line, check_ends should report nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC)

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        "credit",
        [
            "\N{COPYRIGHT SIGN} Lorem ipsum: Public Domain CCLI License # 00000",
            "\N{COPYRIGHT SIGN} Lorem/Ipsum: public domain",
            "\N{COPYRIGHT SIGN} Lorem & Ipsum: Public Domain",
            "\N{COPYRIGHT SIGN} Public Domain",
            "\N{COPYRIGHT SIGN} Lorem: Public Domain, CCLI License: 00000",
            "\N{COPYRIGHT SIGN} Public Domain | CCLI License # 00000",
            "\N{COPYRIGHT SIGN} Public Domain - CCLI License # 00000",
        ],
    )
    def test_public_domain_credit_ends_the_sheet(self, credit: str) -> None:
        """When a public-domain song ends with its credit line, check_ends should report nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = chart(VERSE, LYRIC, last=line(run(credit, 6), break_size=6))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        "copyright_text",
        [
            "\N{COPYRIGHT SIGN} 2001 Lorem Music",
            "\N{COPYRIGHT SIGN} 2001 Lorem Music, arr. of a public domain hymn",
            "\N{COPYRIGHT SIGN} Lorem: Public Domain Ipsum: 2001 Dolor CCLI License # 00000",
        ],
        ids=["copyright", "arrangement of a public-domain song", "half in the public domain"],
    )
    def test_copyright_line_is_not_the_ccli_line(self, copyright_text: str) -> None:
        """When a copyrighted song's sheet ends with a copyright line, check_ends should say so.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = chart(VERSE, LYRIC, last=line(run(copyright_text, 6), break_size=6))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.message for finding in findings] == [
            "the last line with text is neither a CCLI line nor a public-domain credit"
        ]

    def test_no_title_no_ccli(self) -> None:
        """When the first line is a lyric and the last a lyric, check_ends should say both.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = document((LYRIC, VERSE, LYRIC, SPACER, MARK))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.6", "line 1 (Lorem ipsum)", "the first line is not a bold title"),
            Finding(
                "6.6",
                "line 3 (Lorem ipsum)",
                "the last line with text is neither a CCLI line nor a public-domain credit",
            ),
        ]

    @pytest.mark.parametrize(
        ("kind", "size"),
        [
            pytest.param(KEYED, 12.0, id="the body size on a chart"),
            pytest.param(KEYED, 13.0, id="a size no format uses"),
            pytest.param(LARGE_KEYED, 14.0, id="a large print chart's body size"),
            pytest.param(LARGE_KEYED, 11.0, id="a large print chart's cue size"),
            pytest.param(SLIDE, 16.0, id="a chart's title size on a lyrics sheet"),
        ],
    )
    def test_title_at_the_wrong_size_is_one_finding(self, kind: Kind, size: float) -> None:
        """When a bold title is at the wrong size, the checks should report it once, under 6.6.

        check_runs leaves the title line's formats to check_ends.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        title = line(run("Lorem Ipsum", size, bold=True), break_size=14, break_bold=True)
        doc = document((title, LYRIC, CCLI))

        # Act
        ends = check_ends(numbered_lines(doc), kind)
        runs = check_runs(numbered_lines(doc), kind)

        # Assert
        assert [finding.rule for finding in ends] == ["6.6"]
        assert ends[0].where == "line 1 (Lorem Ipsum)"
        assert "title" in ends[0].message
        assert not any(finding.where.startswith("line 1 ") for finding in runs)

    def test_title_at_its_size(self) -> None:
        """When a bold title is at the sheet's title size, check_ends should report nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        title = line(run("Lorem Ipsum", 18, bold=True), break_size=14, break_bold=True)
        doc = document((title, LYRIC, CCLI))

        # Act
        findings = check_ends(numbered_lines(doc), LARGE_KEYED)

        # Assert
        assert findings == []

    def test_half_bold_title(self) -> None:
        """When only part of the title is bold, check_ends should report the first line.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        title = line(run("Lorem ", 16, bold=True), run("Ipsum", 16), break_size=14)
        doc = document((title, LYRIC, CCLI))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.6", "line 1 (Lorem Ipsum)", "the first line is not a bold title")
        ]

    def test_a_space_run_after_the_title_is_not_worded(self) -> None:
        """When a regular run after a bold title holds only a non-breaking space, 6.6 is silent.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        title = line(run("Lorem Ipsum", 16, bold=True), run(chr(0xA0)), break_size=14)
        doc = document((title, LYRIC, CCLI))

        # Act
        findings = check_ends(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_empty_document(self) -> None:
        """When a file has no lines, check_ends should report both ends against the file.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Act
        findings = check_ends([], KEYED)

        # Assert
        assert [finding.where for finding in findings] == ["file", "file"]

    def test_combined_file(self) -> None:
        """When a combined file starts with its date, check_ends should report nothing.

        Function under test: :func:`songsheets.check.check_ends`
        """
        # Arrange
        doc = document((LYRIC, LYRIC))

        # Act
        findings = check_ends(numbered_lines(doc), COMBINED)

        # Assert
        assert findings == []


class TestCheckChartLines:
    """Tests of :func:`songsheets.check.check_chart_lines`."""

    def test_clean_chart(self) -> None:
        """When every chord line has a lyric under it, check_chart_lines should report nothing.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_two_different_breaks_give_two_findings(self) -> None:
        """When a chart has an unlisted label and a chord line with no lyric, both are reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run("Turn", bold=True)), VERSE, CHORDS)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.rule for finding in findings] == ["2.3 label line item 1", "6.7"]

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            pytest.param((TITLE, BOLD_WORDS, SPACER), [], id="header ends at the empty line"),
            pytest.param(
                (TITLE, BOLD_WORDS),
                ["line 2 (Dolor Sit)"],
                id="no empty line: only the first line is the header",
            ),
            pytest.param(
                (SPACER, BOLD_WORDS, SPACER),
                ["line 2 (Dolor Sit)"],
                id="an empty first line leaves no header",
            ),
        ],
    )
    def test_header_lines_are_not_judged_as_labels(
        self, lines: tuple[Line, ...], expected: list[str]
    ) -> None:
        """When a bold line is read, check_chart_lines should skip it only inside the header.

        The header is the lines before the first empty line (``_header_numbers``).

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = document(lines)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.where for finding in findings] == expected

    def test_chord_line_without_lyric(self) -> None:
        """When a spaced chord line is followed by a spacer, check_chart_lines should report 6.7.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, CHORDS, LYRIC, CHORDS)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("6.7", "line 8 (G C)", "a chord line with no lyric line under it")
        ]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param((VERSE, line(run("A E | D", bold=True))), id="alone"),
            pytest.param(
                (VERSE, CHORDS, LYRIC, line(run("A E | D", bold=True))), id="under a lyric"
            ),
        ],
    )
    def test_chord_only_line(self, body: tuple[Line, ...]) -> None:
        """When a chord-only line stands alone or under a lyric, nothing should be reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(*body)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("kind", "text"),
        [
            pytest.param(KEYED, "G C | D x2", id="keyed"),
            pytest.param(NUMBERS, "6m 1 | 4 x2", id="numbers"),
        ],
    )
    def test_chord_only_line_with_a_repeat_count(self, kind: Kind, text: str) -> None:
        """When a chord-only line ends with a repeat count, nothing should be reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, line(run(text, bold=True)), VERSE, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), kind)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("text", "rule"),
        [
            pytest.param("x2 G C", "6.7", id="count first"),
            pytest.param("G x2 C", "6.7", id="count in the middle"),
            pytest.param("x2", "2.3", id="count alone"),
            pytest.param("G C x2 x2", "6.7", id="two counts"),
            pytest.param("G - C - D", "6.7", id="dashes"),
        ],
    )
    def test_chord_line_with_a_misplaced_repeat_count(self, text: str, rule: str) -> None:
        """When a repeat count is not the last token, check_chart_lines should judge as before.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, line(run(text, bold=True)), VERSE, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.rule for finding in findings] == [rule]

    @pytest.mark.parametrize(("label", "expected"), [("Turn", 1), ("Refrain", 0), ("Reading", 0)])
    def test_labels(self, label: str, expected: int) -> None:
        """When a bold label is read, check_chart_lines should report it only if it is unlisted.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run(label, bold=True), break_bold=True), LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert len(findings) == expected
        assert all(finding.rule == "2.3 label line item 1" for finding in findings)

    def test_wrong_case_labels_are_reported_once(self) -> None:
        """When labels differ from the house letter case, one finding names the first line.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        lower = line(run("chorus", bold=True), break_bold=True)
        upper = line(run("VERSE 2", bold=True), break_bold=True)
        doc = chart(VERSE, LYRIC, lower, LYRIC, upper, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "2.3 label line item 1",
                "line 7 (chorus) and 1 more",
                "a label whose letter case differs from the house spelling",
            )
        ]

    def test_label_with_a_colon(self) -> None:
        """When a label ends in a colon, check_chart_lines should report a spelling break.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run("Bridge 2:", bold=True), break_bold=True), LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("2.3 label line item 1", "line 5 (Bridge 2:)", "a label with a colon after it")
        ]

    def test_label_with_a_wrong_case_and_a_colon(self) -> None:
        """When a label has both a wrong letter case and a colon, both breaks are reported.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run("bridge:", bold=True), break_bold=True), LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "2.3 label line item 1",
                "line 5 (bridge:)",
                "a label whose letter case differs from the house spelling",
            ),
            Finding("2.3 label line item 1", "line 5 (bridge:)", "a label with a colon after it"),
        ]

    @pytest.mark.parametrize("words", ["Pre Chorus", "Chorus x2", "Final Chorus"])
    @pytest.mark.parametrize(
        "body",
        [
            pytest.param((CHORDS, LYRIC), id="before a chord line"),
            pytest.param((LYRIC,), id="before a lyric line"),
            pytest.param((), id="alone"),
        ],
    )
    def test_bold_words_that_are_no_label_and_no_chords(
        self, words: str, body: tuple[Line, ...]
    ) -> None:
        """When a bold line holds words and no chord, it should be reported once under 2.3.

        It is neither a chord line (6.7) nor a reason for words before the first label.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(line(run(words, bold=True), break_bold=True), *body)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding(
                "2.3",
                f"line 5 ({' '.join(words.split()[:2])})",
                "a bold line that is neither a house label nor chords",
            )
        ]

    def test_bold_words_hold_no_chord_line_to_judge_in_check_runs(self) -> None:
        """When a bold line of words has a regular run, check_runs should not call it a chord line.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        words = line(run("Pre Chorus", bold=True), run("   "), break_bold=True)
        doc = chart(VERSE, words, LYRIC)

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize("words", ["Turn G", "Chorus G"])
    def test_label_word_with_a_chord_is_a_chord_line(self, words: str) -> None:
        """When a label word is followed by a chord, it should be judged as a chord line.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        mixed = line(run(words, bold=True), break_bold=True)

        # Act
        under_lyric = check_chart_lines(numbered_lines(chart(VERSE, mixed, LYRIC)), KEYED)
        alone = check_chart_lines(numbered_lines(chart(VERSE, mixed)), KEYED)

        # Assert
        assert under_lyric == []
        assert [finding.rule for finding in alone] == ["6.7"]

    def test_words_before_the_first_label(self) -> None:
        """When lyric lines come before the first section label, it should be reported once.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(CHORDS, LYRIC, LYRIC, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == [
            Finding("2.3", "line 6 (Lorem ipsum)", "words before the first section label")
        ]

    @pytest.mark.parametrize("last", [CCLI, PD_CREDIT], ids=["ccli", "public domain"])
    def test_chord_line_above_the_ccli_line(self, last: Line) -> None:
        """When a chord line sits directly above the CCLI line, it has no lyric line under it.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = document((TITLE, AUTHORS, ROAD_MAP, SPACER, VERSE, LYRIC, CHORDS, last, MARK))

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.rule for finding in findings] == ["6.7"]

    @pytest.mark.parametrize("last", [CCLI, PD_CREDIT], ids=["ccli", "public domain"])
    def test_ccli_line_is_not_words_before_the_first_label(self, last: Line) -> None:
        """When a chart has no label and only a CCLI line, no words come before a label.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(last=last)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_header_ends_at_the_first_label_when_no_spacer_follows(self) -> None:
        """When no empty line follows the header, check_runs should still judge the first section.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        loose = line(run("G", bold=True), run("      "), run("C", bold=True))
        doc = document((TITLE, AUTHORS, ROAD_MAP, VERSE, loose, LYRIC, SPACER, CCLI, MARK))

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert rules(findings) == {"2.3 chord line item 1"}

    def test_header_ends_at_the_first_chord_line_when_no_spacer_follows(self) -> None:
        """When no empty line or label follows the header, a chord line starts the body.

        Function under test: :func:`songsheets.check.check_runs`
        """
        # Arrange
        loose = line(run("G", bold=True), run("      "), run("C", bold=True))
        doc = document((TITLE, AUTHORS, ROAD_MAP, loose, LYRIC, SPACER, CCLI, MARK))

        # Act
        findings = check_runs(numbered_lines(doc), KEYED)

        # Assert
        assert rules(findings) == {"2.3 chord line item 1"}

    def test_a_note_and_chords_before_the_first_label(self) -> None:
        """When only an intro note and a chord-only line come before the label, nothing is wrong.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        intro = line(run("intro:", 11, bold=True, italic=True), run("  A E | D", bold=True))
        doc = chart(intro, line(run("A E | D", bold=True)), SPACER, VERSE, CHORDS, LYRIC)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_single_chord_alone_is_allowed(self) -> None:
        """When one chord stands alone on a bold line, it should not need a lyric under it.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, line(run("G", bold=True)))

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("kind", "text", "expected"),
        [
            pytest.param(KEYED, "Lorem, ipsum dolor", ["2.3"], id="words"),
            pytest.param(KEYED, "G dolor", ["6.7"], id="a chord and a word"),
            pytest.param(KEYED, "1 4 | 5", ["2.3"], id="numbers on a keyed chart"),
            pytest.param(NUMBERS, "1 4 | 5", [], id="numbers on a numbers chart"),
            pytest.param(NUMBERS, "A E | D", ["2.3"], id="letters on a numbers chart"),
        ],
    )
    def test_single_spaced_bold_line_is_judged(
        self, kind: Kind, text: str, expected: list[str]
    ) -> None:
        """When a single spaced bold line is not all chords, it should be judged as a chord line.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, line(run(text, bold=True)))

        # Act
        findings = check_chart_lines(numbered_lines(doc), kind)

        # Assert
        assert [finding.rule for finding in findings] == expected

    def test_note_with_chords(self) -> None:
        """When an outro note carries its chords, check_chart_lines should not want a lyric.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        note = line(run("outro:", bold=True, italic=True), run("  A E | D", bold=True))
        doc = chart(VERSE, CHORDS, LYRIC, SPACER, note)

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert findings == []

    def test_lyrics_sheet_is_not_checked(self) -> None:
        """When a lyrics sheet has bold chorus lines, check_chart_lines should report nothing.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = document((TITLE, SPACER, line(run("Lorem ipsum", 14, bold=True)), SPACER, CCLI))

        # Act
        findings = check_chart_lines(numbered_lines(doc), SLIDE)

        # Assert
        assert findings == []


class TestCheckDocument:
    """Tests of :func:`songsheets.check.check_document` (spec section 12.4)."""

    @pytest.mark.parametrize(
        ("sample", "name"),
        [
            ("numbers", "Lorem Ipsum Sample - #.docx"),
            ("keyed", "Lorem Ipsum Sample - G.docx"),
            ("lyrics", "Lorem Ipsum Sample - lyrics.docx"),
            ("congregation", "Lorem Ipsum Sample - lyrics (congregation sheet).docx"),
        ],
    )
    def test_clean_samples(self, sample: str, name: str) -> None:
        """When a Lorem Ipsum sample is checked as its own kind, nothing should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture(sample)

        # Act
        findings = check_document(doc, kind_from_name(name))

        # Assert
        assert findings == []

    def test_eleven_point_body(self) -> None:
        """When a chart's body text is 11 pt, only rule 6.3 should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = tuple(_resized(item, 12.0, 11.0) for item in doc.paragraphs[0].lines)

        # Act
        findings = check_document(_with_lines(doc, lines), KEYED)

        # Assert
        assert rules(findings) == {"6.3"}

    def test_two_paragraphs(self) -> None:
        """When a chart is split into two paragraphs, only rule 6.1 should be reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        first, second = doc.paragraphs[0].lines[:31], doc.paragraphs[0].lines[31:]
        two = replace(
            doc,
            paragraphs=(
                replace(doc.paragraphs[0], lines=first),
                replace(doc.paragraphs[0], lines=second),
            ),
        )

        # Act
        findings = check_document(two, KEYED)

        # Assert
        assert rules(findings) == {"6.1"}

    @pytest.mark.parametrize(
        ("cue", "expected"),
        [
            ("lorem", {"6.4"}),
            ("modulate to A", set()),
            ("modulate up a whole step", set()),
            ("modulate down 5 half steps", set()),
            ("modulate", {"6.4"}),
        ],
    )
    def test_column_break(self, cue: str, expected: set[str]) -> None:
        """When a break leaves a spacer above a label, check_document should report it with no cue.

        A key-change cue on the label passes it.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = doc.paragraphs[0].lines
        label = lines[32]
        cued = replace(label, runs=(label.runs[0], replace(label.runs[1], text=cue)))
        cued_doc = replace(
            doc, paragraphs=(replace(doc.paragraphs[0], lines=(*lines[:32], cued, *lines[33:])),)
        )
        split = split_before(cued_doc, label.runs[0].text, above=1)

        # Act
        findings = check_document(split, KEY_CHANGE)

        # Assert
        assert rules(findings) == expected

    def test_column_break_keeping_a_section_together(self) -> None:
        """When a chart's one column break sits directly before a label, nothing is reported.

        The spacer before the label stays at the bottom of column one (rules 2.8 item 3).

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        split = split_before(fixture("keyed"), "Verse 2")

        # Act
        findings = check_document(split, KEYED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("label", "expected"), [("Turn", {"2.3 label line item 1"}), ("Refrain", set())]
    )
    def test_label(self, label: str, expected: set[str]) -> None:
        """When a section is labeled Turn it should be reported; Refrain should not.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = doc.paragraphs[0].lines
        old = lines[32]
        new = replace(old, runs=(replace(old.runs[0], text=f"{label}  "), *old.runs[1:]))

        # Act
        findings = check_document(_with_lines(doc, (*lines[:32], new, *lines[33:])), KEYED)

        # Assert
        assert rules(findings) == expected

    def test_combined_file(self) -> None:
        """When a combined file has many paragraphs and a column break, neither is reported.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        chart_part = fixture("keyed").paragraphs[0].lines
        doc = document(
            (line(run("Lorem 22, 2026")),),
            chart_part,
            chart_part,
            breaks=(False, False, True),
            page=PageSetup(margin_bottom=720, margin_left=432, margin_right=720),
            footer=PACKET_FOOTER,
        )

        # Act
        findings = check_document(doc, COMBINED)

        # Assert
        assert findings == []

    @pytest.mark.parametrize(
        ("rule", "expected"),
        [
            ("page", {"6.2"}),
            ("footer", {"1.1"}),
            ("left behind", {"1.3 item 2"}),
            ("paragraphs", {"6.1"}),
            ("paragraph spacing", {"3A item 2"}),
            ("runs", {"6.3"}),
            ("spacers", {"1.4 item 1"}),
            ("ends", {"6.6"}),
            ("chart lines", {"2.3 label line item 1"}),
        ],
    )
    def test_runs_every_rule(self, rule: str, expected: set[str]) -> None:
        """When a sheet breaks one rule, check_document should report exactly that rule.

        One break for each of the nine checks it runs, so dropping any one of them is caught.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        doc = fixture("keyed")
        lines = doc.paragraphs[0].lines
        kind = KEYED
        last = max(i for i, item in enumerate(lines) if not _is_empty_line(item))
        broken: Document
        if rule == "page":
            broken = replace(doc, page=PageSetup(margin_top=500))
        elif rule == "footer":
            broken = replace(doc, footer=PACKET_FOOTER)
        elif rule == "left behind":
            broken = replace(doc, left_behind={"underlined text": 1})
        elif rule == "paragraphs":
            first = replace(doc.paragraphs[0], lines=lines[:31])
            broken = replace(doc, paragraphs=(first, replace(first, lines=lines[31:])))
        elif rule == "paragraph spacing":
            chart_part = fixture("keyed").paragraphs[0].lines
            broken = spaced(
                document(
                    (line(run("Lorem 22, 2026")),),
                    chart_part,
                    page=PageSetup(margin_bottom=720, margin_left=432, margin_right=720),
                    footer=PACKET_FOOTER,
                ),
                400,
            )
            kind = COMBINED
        elif rule == "runs":
            broken = _with_lines(doc, tuple(_resized(item, 12.0, 11.0) for item in lines))
        elif rule == "spacers":
            broken = _with_lines(doc, (*lines[:3], lines[3], *lines[3:]))
        elif rule == "ends":
            ccli = lines[last]
            text = replace(ccli.runs[0], text="Lorem ipsum")
            broken = _with_lines(
                doc, (*lines[:last], replace(ccli, runs=(text,)), *lines[last + 1 :])
            )
        else:
            old = lines[32]
            new = replace(old, runs=(replace(old.runs[0], text="Turn  "), *old.runs[1:]))
            broken = _with_lines(doc, (*lines[:32], new, *lines[33:]))

        # Act
        findings = check_document(broken, kind)

        # Assert
        assert rules(findings) == expected

    def test_quotes_at_most_two_words(self) -> None:
        """When many breaks are reported, no output should hold three words of a line in a row.

        A dash joins words the way a space does: ``Lorem<em dash>ipsum dolor sit`` has four.

        Function under test: :func:`songsheets.check.check_document` (spec rule 7.1)
        """
        # Arrange
        doc = fixture("keyed")
        dashed = line(run(f"Lorem{EM_DASH}ipsum{EN_DASH}dolor sit amet", 11, bold=True))
        lines = (dashed, *(_resized(item, 12.0, 11.0) for item in doc.paragraphs[0].lines))
        broken = _with_lines(doc, lines)
        texts = [
            re.split(rf"[\s{EM_DASH}{EN_DASH}]+", "".join(r.text for r in i.runs)) for i in lines
        ]
        triples = {" ".join(words[i : i + 3]) for words in texts for i in range(len(words) - 2)}

        # Act
        printed = "\n".join(str(finding) for finding in check_document(broken, KEYED))

        # Assert
        assert "line 1 (Lorem ipsum)" in printed
        assert [triple for triple in triples if triple in printed] == []

    @pytest.mark.parametrize(
        ("text", "quoted"),
        [
            (f"Lorem{EM_DASH}ipsum dolor sit", "Lorem ipsum"),
            (f"Lorem{EN_DASH}ipsum dolor sit", "Lorem ipsum"),
            (f"Lorem {EM_DASH} ipsum dolor", "Lorem ipsum"),
            ("Lorem-ipsum dolor sit", "Lorem-ipsum dolor"),
            (f"{EM_DASH}{EM_DASH} Lorem ipsum dolor", "Lorem ipsum"),
            (f"{EM_DASH}{EN_DASH}", f"{EM_DASH}{EN_DASH}"),
        ],
    )
    def test_dashes_end_a_quoted_word(self, text: str, quoted: str) -> None:
        """When a line has an em or en dash, a finding should quote the words either side of it.

        Function under test: :func:`songsheets.check.check_chart_lines`
        """
        # Arrange
        doc = chart(VERSE, line(run(text, bold=True)))

        # Act
        findings = check_chart_lines(numbered_lines(doc), KEYED)

        # Assert
        assert [finding.where for finding in findings] == [f"line 6 ({quoted})"]


class TestCheckPageCount:
    """Tests of :func:`songsheets.check.check_page_count`."""

    @pytest.mark.parametrize(
        ("pages", "kind", "expected"),
        [
            (1, KEYED, []),
            (2, KEYED, [Finding("2.8 item 1", "file", "2 pages; a chart is one page")]),
            (2, SLIDE, []),
            (3, COMBINED, []),
        ],
    )
    def test_pages(self, pages: int, kind: Kind, expected: list[Finding]) -> None:
        """When a rendered page count is given, only a chart over one page should be reported.

        Function under test: :func:`songsheets.check.check_page_count`
        """
        # Act
        findings = check_page_count(pages, kind)

        # Assert
        assert findings == expected

    def test_no_pages(self) -> None:
        """When the page count is 0, check_page_count should raise.

        Function under test: :func:`songsheets.check.check_page_count`
        """
        # Act & Assert
        with pytest.raises(ValueError, match="at least one page"):
            check_page_count(0, KEYED)


class TestReportLines:
    """Tests of :meth:`songsheets.check.Report.lines`."""

    def test_clean(self) -> None:
        """When nothing was found, lines should name the kind and say there are no breaks.

        Function under test: :meth:`songsheets.check.Report.lines`
        """
        # Arrange
        report = Report(KEYED, None, ())

        # Act
        printed = report.lines("Lorem - G.docx")

        # Assert
        assert printed == [
            "Lorem - G.docx: checked as a keyed chart in G, from the file name",
            "no rule breaks",
        ]

    def test_pages_and_breaks(self) -> None:
        """When pages were counted and breaks found, lines should list them and a count.

        Function under test: :meth:`songsheets.check.Report.lines`
        """
        # Arrange
        finding = Finding("6.5", "line 4", "an empty line whose break is 12 pt, not 7 pt")
        report = Report(KEYED, 1, (finding, finding))

        # Act
        printed = report.lines("Lorem - G.docx")

        # Assert
        assert printed == [
            "Lorem - G.docx: checked as a keyed chart in G, from the file name",
            "pages: 1",
            f"  {finding}",
            f"  {finding}",
            "2 rule breaks",
        ]


class TestReportLinesFromFolder:
    """Tests of :meth:`songsheets.check.Report.lines` when the folder decided the kind."""

    def test_names_the_ppt_lyrics_sheet(self) -> None:
        """When the folder decided the kind, lines should say so in the first line.

        Function under test: :meth:`songsheets.check.Report.lines`
        """
        # Arrange
        report = Report(CONGREGATION, None, (), True)

        # Act
        printed = report.lines("Lorem - lyrics.docx")

        # Assert
        assert printed == [
            "Lorem - lyrics.docx: checked as a congregation lyrics sheet, "
            "from the file name and the PPT lyrics sheet beside it",
            "no rule breaks",
        ]


class TestCheckFileFromFolder:
    """Tests of :func:`songsheets.check.check_file` for a sheet its folder gives a kind."""

    def test_plain_lyrics_beside_ppt_lyrics(self, tmp_path: Path) -> None:
        """When a plain - lyrics sheet sits beside a PPT lyrics one, it is checked as congregation.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        (tmp_path / "Lorem - PPT lyrics.docx").write_bytes(b"")
        path = copy_sample(tmp_path, "Lorem - lyrics.docx", "congregation")

        # Act
        report = check_file(path)

        # Assert
        assert (report.kind, report.from_folder) == (CONGREGATION, True)

    def test_plain_lyrics_alone(self, tmp_path: Path) -> None:
        """When a plain - lyrics sheet has no PPT lyrics sheet beside it, it is checked as slide.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem - lyrics.docx", "lyrics")

        # Act
        report = check_file(path)

        # Assert
        assert (report.kind, report.from_folder) == (SLIDE, False)


class TestCheckFile:
    """Tests of :func:`songsheets.check.check_file`."""

    def test_clean_sample(self, tmp_path: Path) -> None:
        """When the keyed sample is checked under a house name, nothing should be found.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - G.docx")

        # Act
        report = check_file(path)

        # Assert
        assert report == Report(KEYED, None, ())

    def test_counts_pages_and_reads_only(self, tmp_path: Path) -> None:
        """When a page counter is given, check_file should use it and leave the file unchanged.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = copy_sample(tmp_path, "Lorem Ipsum - G.docx")
        original = path.read_bytes()
        counted: list[Path] = []

        def two_pages(file: Path) -> int:
            counted.append(file)
            return 2

        # Act
        report = check_file(path, count_pages=two_pages)

        # Assert
        assert counted == [path]
        assert report.pages == 2
        assert [finding.rule for finding in report.findings] == ["2.8 item 1"]
        assert path.read_bytes() == original
        assert sorted(tmp_path.iterdir()) == [path]

    def test_missing_file(self, tmp_path: Path) -> None:
        """When the file is not there, check_file should raise naming it.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"

        # Act & Assert
        with pytest.raises(CheckError, match="no such file") as caught:
            check_file(path)
        assert str(path) in str(caught.value)

    def test_directory(self, tmp_path: Path) -> None:
        """When the path is a folder, check_file should raise saying it is not a file.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"
        path.mkdir()

        # Act & Assert
        with pytest.raises(CheckError, match="not a file") as caught:
            check_file(path)
        assert str(caught.value).startswith(str(path))

    def test_unreadable_file(self, tmp_path: Path) -> None:
        """When the file is not a Word file, check_file should raise a CheckError naming it.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum - G.docx"
        path.write_bytes(b"lorem ipsum")

        # Act & Assert
        with pytest.raises(CheckError) as caught:
            check_file(path)
        assert str(path) in str(caught.value)

    def test_unknown_name(self, tmp_path: Path) -> None:
        """When the name gives no kind, check_file should raise naming the whole path.

        Function under test: :func:`songsheets.check.check_file`
        """
        # Arrange
        path = tmp_path / "Lorem Ipsum.docx"
        path.write_bytes(b"lorem ipsum")

        # Act & Assert
        with pytest.raises(CheckError, match="not known from the name") as caught:
            check_file(path)
        assert str(caught.value).startswith(str(path))


class TestLinePlace:
    """Tests of :func:`songsheets.check.line_place`."""

    def test_a_line_is_named_by_its_number_and_first_two_words(self) -> None:
        """When a line holds words, line_place should give its number and its first two words.

        Function under test: :func:`songsheets.check.line_place`
        """
        # Arrange
        line = Line(runs=(Run("Lorem ipsum dolor sit", 12.0),), break_size=12.0)

        # Act
        place = line_place(NumberedLine(12, 0, line))

        # Assert
        assert place == "line 12 (Lorem ipsum)"

    def test_an_empty_line_is_named_by_its_number_alone(self) -> None:
        """When a line is empty, line_place should give its number and nothing else.

        Function under test: :func:`songsheets.check.line_place`
        """
        # Arrange
        line = Line(runs=(), break_size=7.0)

        # Act
        place = line_place(NumberedLine(4, 0, line))

        # Assert
        assert place == "line 4"


class TestIsChordLine:
    """is_chord_line: a bold line that holds only chords."""

    @pytest.mark.parametrize(
        ("text", "bold", "expected"),
        [
            ("G  D/F#", True, True),
            ("1  5/7 | 6m", True, True),
            ("C | G x2", True, True),
            ("C6-9  G", True, True),
            ("C69  G", True, True),
            ("F6#4  D6#4", True, True),
            ("16-9  5", True, True),
            ("G  D", False, False),
            ("Verse 1", True, False),
            ("x2", True, False),
        ],
    )
    def test_text(self, text: str, bold: bool, expected: bool) -> None:
        """When a line is read, is_chord_line should be true only for bold chords and bars.

        Function under test: :func:`songsheets.check.is_chord_line`
        """
        # Arrange
        line = Line((Run(text, 12, bold=bold),), 12)

        # Act
        found = is_chord_line(line)

        # Assert
        assert found is expected

    def test_a_repeat_count_starts_the_body(self) -> None:
        """When chords with a repeat count follow the header, check_document should end it there.

        Function under test: :func:`songsheets.check.check_document`
        """
        # Arrange
        header = (house.title("Lorem Ipsum"), house.authors("Dolor"))
        body = (house.chord_line("C | G x2"), house.lyric("Lorem"), house.spacer(), house.ccli())

        # Act
        findings = check_document(house.chart(*header, *body), KEYED)

        # Assert
        assert "words before the first section label" in [finding.message for finding in findings]

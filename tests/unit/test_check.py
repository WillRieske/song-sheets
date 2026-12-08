"""Unit tests for :mod:`songsheets.check`: the house-format rule checker.

Every document here is Lorem Ipsum, built in code or read from the four fixture samples.
"""

from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    check_footer,
    check_left_behind,
    check_page,
    kind_from_name,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run

NUMBERS = Kind(Sheet.NUMBERS_CHART)
KEYED = Kind(Sheet.KEYED_CHART, keys=("G",))
KEY_CHANGE = Kind(Sheet.KEYED_CHART, keys=("G", "A"))
LARGE_KEYED = Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",))
SLIDE = Kind(Sheet.SLIDE_LYRICS)
CONGREGATION = Kind(Sheet.CONGREGATION_LYRICS)
COMBINED = Kind(Sheet.COMBINED_CHORDS)
COMBINED_LYRICS = Kind(Sheet.COMBINED_LYRICS)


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
MARK = line(break_size=7)
PACKET_FOOTER = Footer(center=(run("CCLI License # 00000", 6),), page_number_size=12.0)


def chart_lines(*body: Line) -> tuple[Line, ...]:
    """Return a whole chart's lines: header, spacer, ``body``, spacer, CCLI line, mark."""
    return (TITLE, AUTHORS, ROAD_MAP, SPACER, *body, SPACER, CCLI, MARK)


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


def chart(*body: Line) -> Document:
    """Return a one-paragraph chart holding ``body`` between its header and CCLI line."""
    return document(chart_lines(*body))


def rules(findings: list[Finding]) -> set[str]:
    """Return the rules items the findings name."""
    return {finding.rule for finding in findings}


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
            ("Lorem Ipsum - G, short.docx", KEYED),
            ("Lorem - Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G (large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - G (blues, no bridge, large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - # (large print).docx", Kind(Sheet.NUMBERS_CHART, large_print=True)),
            ("Lorem Ipsum - lyrics.docx", SLIDE),
            ("Lorem Ipsum - PPT Lyrics.docx", SLIDE),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (congregation sheet, no bridge).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (large print).docx", SLIDE),
            ("11-22-26 chords.docx", COMBINED),
            ("11-22-26 chords (large print).docx", Kind(Sheet.COMBINED_CHORDS, large_print=True)),
            ("1-5-27 lyrics.docx", COMBINED_LYRICS),
            ("Lorem Ipsum - G.DOCX", KEYED),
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
        ["Lorem Ipsum.docx", "Lorem Ipsum - Copy.docx", "Lorem Ipsum - G.doc", "Lorem - .docx"],
    )
    def test_unknown_names(self, name: str) -> None:
        """When a name is none of the house shapes, kind_from_name should raise naming it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act & Assert
        with pytest.raises(CheckError, match="^" + name.replace(".", r"\.")):
            kind_from_name(name)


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
        ("kind", "chart", "combined"),
        [(KEYED, True, False), (SLIDE, False, False), (COMBINED_LYRICS, False, True)],
    )
    def test_is_chart_and_is_combined(self, kind: Kind, chart: bool, combined: bool) -> None:
        """When a kind is asked, is_chart and is_combined should say which group it is in.

        Function under test: :attr:`songsheets.check.Kind.is_chart`
        """
        # Act
        found = (kind.is_chart, kind.is_combined)

        # Assert
        assert found == (chart, combined)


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
        assert {Format(18, bold=True), Format(14), Format(11, bold=True), Format(7)} <= found
        assert Format(12, bold=True, italic=True, superscript=True) in found
        assert Format(12) not in found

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

    def test_one_column(self) -> None:
        """When the page has one column, check_page should report the column count.

        Function under test: :func:`songsheets.check.check_page`
        """
        # Act
        findings = check_page(PageSetup(columns=1), SLIDE)

        # Assert
        assert findings == [Finding("6.2", "page setup", "1 columns; the rules say 2")]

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
            Finding("1.3 item 2", "file", "the file holds 1 colored text"),
            Finding("1.2 item 3", "file", "the file holds 3 styles"),
            Finding("6.4", "file", "the file holds 2 tabs"),
        ]

    @pytest.mark.parametrize(
        ("key", "rule"),
        [
            ("section breaks", "6.1"),
            ("tables", "6.4"),
            ("page breaks", "6.4"),
            ("indents", "1.2 item 2"),
        ],
    )
    def test_rules_of_the_section_six_keys(self, key: str, rule: str) -> None:
        """When docx_io counted a break section 6 names, it should be reported under that item.

        Function under test: :func:`songsheets.check.check_left_behind`
        """
        # Arrange
        doc = document(chart_lines(), left_behind={key: 1})

        # Act
        findings = check_left_behind(doc)

        # Assert
        assert rules(findings) == {rule}

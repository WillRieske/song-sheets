"""Tests that songsheets.profile equals the house rules document, read from the file itself."""

from __future__ import annotations

import re

import pytest

from songsheets import profile
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    CONGREGATION_LYRICS,
    LARGE_PRINT_CHORDS,
    PACKET,
    PACKET_LARGE_PRINT,
    PACKET_LYRICS,
    REGULAR_CHORDS,
    SLIDE_LYRICS,
    ChordStyle,
    SheetProfile,
)
from tests.rules_document import section, table_rows

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3}


def _flat(number: str) -> str:
    """Return the section's text on one line, with every run of whitespace made one space."""
    return re.sub(r"\s+", " ", "\n".join(section(number)))


def _cell(number: str, row_name: str, column: int, name_column: int) -> str:
    """Return one cell of the table row in a section whose name cell is ``row_name``.

    The section's table rows are searched in order (``table_rows`` drops the header row and
    the ``|---|`` separator and removes bold and code marks from every cell). The name must
    match the whole cell. A name ending in ``*`` is a deliberate prefix and must match exactly
    one row. When a whole-cell name matches several rows (the spacer rows of a table), they
    must all give the same cell. Fails the test when nothing matches or the rows disagree.
    """
    prefix = row_name.endswith("*")
    wanted = row_name.removesuffix("*")
    found: list[str] = []
    for cells in table_rows(number):
        if len(cells) <= max(column, name_column):
            pytest.fail(f"section {number} row {cells!r} has too few cells for {row_name!r}")
        name = cells[name_column]
        if name.startswith(wanted) if prefix else name == wanted:
            found.append(cells[column])
    if not found:
        pytest.fail(f"section {number} has no row named {row_name!r}")
    if prefix and len(found) > 1:
        pytest.fail(f"section {number} has {len(found)} rows starting with {wanted!r}")
    if len(set(found)) > 1:
        pytest.fail(f"section {number} has rows named {wanted!r} that disagree: {found}")
    return found[0]


def _pt(cell: str) -> float:
    """Return a size in points: a leading bare number (alone or before a comma), else ``N pt``.

    A bare number is allowed because the tables with a "Size" column write only the number;
    any other cell must give the unit, so a reworded cell cannot pass on the wrong number.
    """
    bare = re.match(r"(\d+(?:\.\d+)?)\s*(?:,|$)", cell)
    if bare:
        return float(bare.group(1))
    match = re.search(r"(\d+(?:\.\d+)?) pt", cell)
    if not match:
        pytest.fail(f"no size in points in cell {cell!r}")
    return float(match.group(1))


def _search(pattern: str, text: str) -> re.Match[str]:
    """Return the match of ``pattern`` in ``text``, failing the test when the document lacks it."""
    match = re.search(pattern, text)
    if not match:
        pytest.fail(f"the rules document no longer matches {pattern!r}")
    return match


def _between(text: str, first: str, last: str) -> str:
    """Return the part of ``text`` from ``first`` up to ``last``, failing when either is gone."""
    start = text.find(first)
    if start < 0:
        pytest.fail(f"the rules document no longer says {first!r}")
    end = text.find(last, start)
    if end < 0:
        pytest.fail(f"the rules document no longer says {last!r} after {first!r}")
    return text[start:end]


def _number_word(text: str, pattern: str) -> int:
    """Return the number a word such as ``two`` stands for in ``pattern``'s match in ``text``."""
    match = re.search(pattern, text)
    if not match:
        pytest.fail(f"the rules document no longer matches {pattern!r}")
    if match.group(1) not in NUMBER_WORDS:
        pytest.fail(f"{match.group(1)!r} is not a number word this test knows")
    return NUMBER_WORDS[match.group(1)]


def _numbers(cell: str, pattern: str) -> list[int]:
    """Return the integers captured by ``pattern`` in a cell, failing the test when it is absent."""
    match = re.search(pattern, cell)
    if not match:
        pytest.fail(f"cell {cell!r} does not match {pattern!r}")
    return [int(group) for group in match.groups()]


class TestSizeTables:
    """The size tables of the rules document against the profiles."""

    @pytest.mark.parametrize(
        ("section", "sheet", "row", "text_field", "break_field"),
        [
            ("2.1", CHART, "Song title", "title_pt", "title_break_pt"),
            ("2.1", CHART, "Authors*", "authors_pt", "authors_break_pt"),
            ("2.1", CHART, "Spacer", None, "spacer_pt"),
            ("2.1", CHART, "CCLI line", "ccli_pt", "ccli_pt"),
            ("3.1", SLIDE_LYRICS, "Song title", "title_pt", "title_break_pt"),
            ("3.1", SLIDE_LYRICS, "Authors*", "authors_pt", "authors_break_pt"),
            ("3.1", SLIDE_LYRICS, "Spacer", None, "spacer_pt"),
            ("3.1", SLIDE_LYRICS, "Verse or bridge slide*", "body_pt", "body_pt"),
            ("3.1", SLIDE_LYRICS, "Repeat marker*", "repeat_marker_pt", "repeat_marker_break_pt"),
            ("3.1", SLIDE_LYRICS, "CCLI line", "ccli_pt", "ccli_pt"),
            ("3.2", CONGREGATION_LYRICS, "Song title", "title_pt", "title_break_pt"),
            ("3.2", CONGREGATION_LYRICS, "Authors*", "authors_pt", "authors_break_pt"),
            ("3.2", CONGREGATION_LYRICS, "Spacer", None, "spacer_pt"),
            ("3.2", CONGREGATION_LYRICS, "Verse lines", "body_pt", "body_pt"),
            ("3.2", CONGREGATION_LYRICS, "CCLI line", "ccli_pt", "ccli_pt"),
        ],
    )
    def test_line_order_tables(
        self,
        section: str,
        sheet: SheetProfile,
        row: str,
        text_field: str | None,
        break_field: str,
    ) -> None:
        """When rules document 2.1, 3.1 or 3.2 is read, the profile should hold each size in it.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        text_size = _pt(_cell(section, row, 2, 1)) if text_field else None
        break_size = _pt(_cell(section, row, 3, 1))

        # Act
        found_text = getattr(sheet, text_field) if text_field else None
        found_break = getattr(sheet, break_field)

        # Assert
        assert (found_text, found_break) == (text_size, break_size)

    @pytest.mark.parametrize(
        ("row", "field"),
        [
            ("Title", "title_pt"),
            ("Authors", "authors_pt"),
            ("Road map, labels, chords, lyrics", "body_pt"),
            ("Cue", "cue_pt"),
            ("Spacer line break", "spacer_pt"),
            ("CCLI line", "ccli_pt"),
        ],
    )
    def test_large_print_table(self, row: str, field: str) -> None:
        """When rules document 2.6 is read, CHART and CHART_LARGE_PRINT should match its columns.

        Function under test: :data:`songsheets.profile.CHART_LARGE_PRINT`
        """
        # Arrange
        regular = _pt(_cell("2.6", row, 1, 0))
        large = _pt(_cell("2.6", row, 2, 0))

        # Act
        found = (getattr(CHART, field), getattr(CHART_LARGE_PRINT, field))

        # Assert
        assert found == (regular, large)

    @pytest.mark.parametrize(
        ("row", "field"),
        [
            ("Road map, labels, chords, lyrics", "root_pt"),
            ("Root accidental (b of Ab), superscript", "root_accidental_pt"),
            ("Root accidental set apart (2.4 item 0b), superscript", "set_apart_pt"),
            ("Minor m", "minor_pt"),
            ("sus / maj / add / dim / aug", "word_pt"),
            ("Extension number, superscript", "number_pt"),
            ("Bass note", "bass_pt"),
            ("Bass accidental, superscript", "bass_accidental_pt"),
        ],
    )
    def test_large_print_chord_rows(self, row: str, field: str) -> None:
        """When rules document 2.6 is read, the two chord styles should match its chord rows.

        Function under test: :data:`songsheets.profile.LARGE_PRINT_CHORDS`
        """
        # Arrange
        regular = _pt(_cell("2.6", row, 1, 0))
        large = _pt(_cell("2.6", row, 2, 0))

        # Act
        found = (getattr(REGULAR_CHORDS, field), getattr(LARGE_PRINT_CHORDS, field))

        # Assert
        assert found == (regular, large)

    def test_church_row(self) -> None:
        """When rules document 2.6 is read, the packet profiles should match its church row.

        Function under test: :data:`songsheets.profile.PACKET_LARGE_PRINT`
        """
        # Arrange
        row = "Church name after the date (3A item 3)"
        regular = _pt(_cell("2.6", row, 1, 0))
        large = _pt(_cell("2.6", row, 2, 0))

        # Act
        found = (PACKET.church_pt, PACKET_LARGE_PRINT.church_pt)

        # Assert
        assert found == (regular, large)

    def test_the_words_are_on_the_line_in_regular_and_superscript_in_large_print(self) -> None:
        """When rules document 2.6 is read, the style should raise the words only in large print.

        Function under test: :data:`songsheets.profile.LARGE_PRINT_CHORDS`
        """
        # Arrange
        row = "sus / maj / add / dim / aug"
        regular = "superscript" in _cell("2.6", row, 1, 0)
        large = "superscript" in _cell("2.6", row, 2, 0)

        # Act
        found = (REGULAR_CHORDS.word_superscript, LARGE_PRINT_CHORDS.word_superscript)

        # Assert
        assert found == (regular, large)

    @pytest.mark.parametrize(
        ("element", "sheet", "field"),
        [
            ("Title, chord chart", CHART, "title_pt"),
            ("Title, either lyrics sheet", SLIDE_LYRICS, "title_pt"),
            ("Title, either lyrics sheet", CONGREGATION_LYRICS, "title_pt"),
            ("Authors", CHART, "authors_pt"),
            ("Road map", CHART, "body_pt"),
            ("Tempo", CHART, "body_pt"),
            ("Section label", CHART, "body_pt"),
            ("Chord", CHART, "body_pt"),
            ("Lyric, chord chart", CHART, "body_pt"),
            ("Lyric, lyrics sheet verse", SLIDE_LYRICS, "body_pt"),
            ("Lyric, lyrics sheet chorus", SLIDE_LYRICS, "body_pt"),
            ("Repeat marker, slide lyrics sheet", SLIDE_LYRICS, "repeat_marker_pt"),
            ("Blank-slide note, slide lyrics sheet", SLIDE_LYRICS, "blank_slide_note_pt"),
            ("Cue", CHART, "cue_pt"),
            ("Spacer line break", CHART, "spacer_pt"),
            ("CCLI line", CHART, "ccli_pt"),
            ("CCLI license number, combined file footer*", PACKET, "footer_license_pt"),
            ("Page number, combined file footer*", PACKET, "footer_page_number_pt"),
            ("Church name after the date, combined file*", PACKET, "church_pt"),
            ("Church name after the date, combined file*", PACKET_LYRICS, "church_pt"),
        ],
    )
    def test_quick_reference_table(self, element: str, sheet: SheetProfile, field: str) -> None:
        """When rules document section 4 is read, each profile should hold the size it lists.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        listed = _pt(_cell("4", element, 3, 0))

        # Act
        found = getattr(sheet, field)

        # Assert
        assert found == listed

    @pytest.mark.parametrize(
        ("element", "style", "field"),
        [
            ("sus / maj / add", REGULAR_CHORDS, "word_pt"),
            ("Chord's minor m and bass, large print only", LARGE_PRINT_CHORDS, "minor_pt"),
            ("Chord's minor m and bass, large print only", LARGE_PRINT_CHORDS, "bass_pt"),
            ("Superscript on a chord, large print only", LARGE_PRINT_CHORDS, "number_pt"),
            ("Superscript on a chord, large print only", LARGE_PRINT_CHORDS, "root_accidental_pt"),
            ("Root accidental set apart, large print only", LARGE_PRINT_CHORDS, "set_apart_pt"),
            ("Bass accidental, large print only", LARGE_PRINT_CHORDS, "bass_accidental_pt"),
            ("sus / maj / add in large print, large print only", LARGE_PRINT_CHORDS, "word_pt"),
        ],
    )
    def test_quick_reference_chord_rows(self, element: str, style: ChordStyle, field: str) -> None:
        """When rules document section 4 is read, each chord style should hold the size it lists.

        Function under test: :class:`songsheets.profile.ChordStyle`
        """
        # Arrange
        listed = _pt(_cell("4", element, 3, 0))

        # Act
        found = getattr(style, field)

        # Assert
        assert found == listed


class TestPageValues:
    """The page setup of the rules document against the profiles."""

    @pytest.mark.parametrize("sheet", [CHART, CHART_LARGE_PRINT, SLIDE_LYRICS, CONGREGATION_LYRICS])
    def test_chart_page_table(self, sheet: SheetProfile) -> None:
        """When rules document 1.1 is read, the chart and lyrics profiles should hold its page.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        paper = _numbers(_cell("1.1", "Paper", 1, 0), r"\((\d+) x (\d+)\)")
        columns_cell = _cell("1.1", "Columns", 1, 0)
        columns = int(columns_cell.split(",")[0])
        (gap,) = _numbers(columns_cell, r"\((\d+)\)")
        (top,) = _numbers(_cell("1.1", "Top margin", 1, 0), r"\((\d+)\)")
        (bottom,) = _numbers(_cell("1.1", "Bottom margin", 1, 0), r"\((\d+)\)")
        (sides,) = _numbers(_cell("1.1", "Left and right margins", 1, 0), r"\((\d+)\)")

        # Act
        found = (
            (sheet.page_width, sheet.page_height),
            (sheet.margin_top, sheet.margin_bottom),
            (sheet.margin_left, sheet.margin_right),
            sheet.columns,
            sheet.column_gap,
        )

        # Assert
        assert found == (tuple(paper), (top, bottom), (sides, sides), columns, gap)

    def test_packet_page_item(self) -> None:
        """When rules document 3A item 1 is read, the PACKET profile should hold its margins.

        Function under test: :data:`songsheets.profile.PACKET`
        """
        # Arrange
        text = _flat("3A")
        margins = _search(
            r"margins top ([\d.]+) in, left ([\d.]+) in, right ([\d.]+) in, bottom ([\d.]+) in",
            text,
        )
        gap = _search(r"two columns with a ([\d.]+) in gap", text)
        top, left, right, bottom = (round(float(v) * 1440) for v in margins.groups())

        # Act
        found = (
            (PACKET.margin_top, PACKET.margin_left, PACKET.margin_right, PACKET.margin_bottom),
            PACKET.column_gap,
            PACKET.columns,
        )

        # Assert
        assert found == ((top, left, right, bottom), round(float(gap.group(1)) * 1440), 2)

    def test_packet_lyrics_page_item(self) -> None:
        """When rules document 3A item 11 is read, PACKET_LYRICS should hold its page.

        Function under test: :data:`songsheets.profile.PACKET_LYRICS`
        """
        # Arrange
        text = _flat("3A")
        item = text[text.index("Combined lyrics file") :]
        margins = _search(
            r"margins top ([\d.]+) in, left ([\d.]+) in, right ([\d.]+) in, bottom ([\d.]+) in",
            item,
        )
        gap = _search(r"two columns with a ([\d.]+) in gap", item)
        top, left, right, bottom = (round(float(v) * 1440) for v in margins.groups())
        paper = _numbers(_cell("1.1", "Paper", 1, 0), r"\((\d+) x (\d+)\)")
        sheet = PACKET_LYRICS

        # Act
        found = (
            (sheet.page_width, sheet.page_height),
            (sheet.margin_top, sheet.margin_left, sheet.margin_right, sheet.margin_bottom),
            sheet.column_gap,
            sheet.columns,
        )

        # Assert
        assert "US Letter" in item
        assert found == (
            tuple(paper),
            (top, left, right, bottom),
            round(float(gap.group(1)) * 1440),
            2,
        )


class TestPlacementConstants:
    """The placement constants of the rules document against profile."""

    def test_allowance(self) -> None:
        """When rules document 2.3 item 4a is read, ALLOWANCE should be its 0.8 pt in millipoints.

        Function under test: :data:`songsheets.profile.ALLOWANCE`
        """
        # Arrange
        found = _search(r"quarter of a space, ([\d.]+) pt", _flat("2.3"))

        # Act
        ours = profile.ALLOWANCE

        # Assert
        assert ours == round(float(found.group(1)) * 1000)

    def test_chord_gap_in_spaces(self) -> None:
        """When rules document 2.3 item 5 is read, the two gap constants should be its numbers.

        Function under test: :data:`songsheets.profile.MIN_CHORD_GAP_SPACES`
        """
        # Arrange
        text = _flat("2.3")
        normal = _number_word(text, r"normally at least (\w+) spaces apart")
        tight = _number_word(text, r"never closer than (\w+) whole space")

        # Act
        ours = (profile.MIN_CHORD_GAP_SPACES, profile.TIGHT_CHORD_GAP_SPACES)

        # Assert
        assert ours == (normal, tight)

    def test_fine_space_sizes(self) -> None:
        """When rules document 2.3 item 4a is read, FINE_SPACE_SIZES_PT should be its sizes.

        Function under test: :data:`songsheets.profile.FINE_SPACE_SIZES_PT`
        """
        # Arrange
        found = _search(r"bold space at ([\d, or]+) pt", _flat("2.3"))

        # Act
        ours = profile.FINE_SPACE_SIZES_PT

        # Assert
        assert ours == tuple(float(n) for n in re.findall(r"\d+", found.group(1)))


class TestLabelsAndRoadMap:
    """The label list and road map initials of the rules document against profile."""

    def test_labels(self) -> None:
        """When rules document 2.3 item 1 is read, LABELS should be its list in its order.

        Function under test: :data:`songsheets.profile.LABELS`
        """
        # Arrange
        text = _between(_flat("2.3"), "The label, bold 12 pt:", "Capitalize the first letter")
        listed = tuple(re.findall(r"`([^`]+)`", text))

        # Act
        ours = profile.LABELS

        # Assert
        assert ours == listed

    def test_road_map_tokens(self) -> None:
        """When rules document 2.2 item 1 is read, ROADMAP_TOKENS should map its initials.

        Function under test: :data:`songsheets.profile.ROADMAP_TOKENS`
        """
        # Arrange
        text = _between(_flat("2.2"), "Initials:", "A repeated letter")
        mentions = re.findall(r"(?:Initials: |, )`([A-Z])` ((?:a )?[A-Za-z-]+)", text)
        listed: dict[str, str] = {}
        for initial, word in mentions:
            kind = "-".join(part.capitalize() for part in word.removeprefix("a ").split("-"))
            if listed.setdefault(initial, kind) != kind:
                pytest.fail(f"the rules document gives {initial!r} two meanings: {kind!r}")

        # Act
        ours = dict(profile.ROADMAP_TOKENS)

        # Assert
        assert ours == listed

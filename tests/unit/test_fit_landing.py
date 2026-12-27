"""Tests of reading where the lines of a drawn file landed."""

from __future__ import annotations

from dataclasses import replace

import pytest

from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.fit.landing import FitError, Row, measured, text_area
from songsheets.render.positions import Page
from tests.fit_helpers import outline_of, simulate, song_block

_TWO_COLUMNS = PageSetup()


def _plain(*texts: str, footer: Footer | None = None) -> Document:
    """Return a document of one paragraph with a line for each of ``texts``."""
    lines = tuple(Line((Run(text, 12.0),) if text else (), 12.0) for text in texts)
    return Document((Paragraph(lines),), _TWO_COLUMNS, footer=footer)


class TestMeasured:
    """Tests of measured."""

    def test_a_line_past_the_column_lands_in_the_next_one(self) -> None:
        """When a file is one line longer than a column, measured should land it in column 1.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        outline = outline_of([song_block("Lorem One", [("Verse 1", 2)], column_break=False)])
        document = outline.document()
        lines = len(document.paragraphs[0].lines)

        # Act
        found = measured(document, simulate(document, rows=lines - 1))

        # Assert
        last = found.landings[(0, lines - 1)]
        assert (last.first.page, last.first.column) == (1, 1)
        assert found.page_count == 1

    def test_a_blank_line_has_no_landing(self) -> None:
        """When a line has no text, measured should give it no landing.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem", "", "ipsum")

        # Act
        found = measured(document, simulate(document, rows=10))

        # Assert
        assert (0, 1) not in found.landings
        assert set(found.landings) == {(0, 0), (0, 2)}

    def test_a_wrapped_line_has_two_rows(self) -> None:
        """When a line is drawn over two rows, measured should give its landing two rows.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("x" * 61)

        # Act
        found = measured(document, simulate(document, rows=10, width=60))

        # Assert
        assert len(found.landings[(0, 0)].rows) == 2
        assert found.landings[(0, 0)].first != found.landings[(0, 0)].last

    def test_a_line_that_wraps_across_a_columns_end_has_rows_in_two_columns(self) -> None:
        """When a wrapped line starts a column's last row, its rows should be in two columns.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem", "x" * 61)

        # Act
        found = measured(document, simulate(document, rows=2, width=60))

        # Assert
        landing = found.landings[(0, 1)]
        assert (landing.first.column, landing.last.column) == (0, 1)

    def test_three_columns_of_text_make_two_pages(self) -> None:
        """When a file holds three columns of lines, measured should count two pages.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain(*["lorem"] * 5)

        # Act
        found = measured(document, simulate(document, rows=2))

        # Assert
        assert found.page_count == 2
        assert found.landings[(0, 4)].first.page == 2

    @pytest.mark.parametrize("footer_first", [False, True], ids=["after the body", "before"])
    def test_the_footer_is_set_aside(self, footer_first: bool) -> None:
        """When the footer's characters are drawn, measured should skip them wherever they are.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        footer = Footer((Run("Lorem", 6.0),), 6.0)
        document = _plain("lorem", "ipsum", footer=footer)

        # Act
        found = measured(document, simulate(document, rows=10, footer_first=footer_first))

        # Assert
        assert set(found.landings) == {(0, 0), (0, 1)}

    def test_a_document_with_no_footer_is_measured(self) -> None:
        """When a document has no footer, measured should still read every line.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem", "ipsum")

        # Act
        found = measured(document, simulate(document, rows=10))

        # Assert
        assert set(found.landings) == {(0, 0), (0, 1)}

    def test_a_changed_character_is_refused_without_naming_words(self) -> None:
        """When a drawn character differs, measured should raise FitError without the words.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem")
        page = simulate(document, rows=10)[0]
        changed = (replace(page.chars[0], text="Z"), *page.chars[1:])

        # Act & Assert
        with pytest.raises(FitError, match="paragraph 1, line 1") as caught:
            measured(document, (Page(1, changed),))
        assert "lorem" not in str(caught.value)

    def test_a_missing_character_at_the_end_is_refused(self) -> None:
        """When the last drawn character is missing, measured should raise FitError.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem")
        page = simulate(document, rows=10)[0]

        # Act & Assert
        with pytest.raises(FitError, match="paragraph 1, line 1"):
            measured(document, (Page(1, page.chars[:-1]),))

    def test_an_extra_drawn_character_is_refused(self) -> None:
        """When more text is drawn than the file holds, measured should raise FitError.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem")
        page = simulate(document, rows=10)[0]
        extra = (*page.chars, replace(page.chars[-1], text="Z"))

        # Act & Assert
        with pytest.raises(FitError, match="more text was drawn"):
            measured(document, (Page(1, extra),))

    @pytest.mark.parametrize(
        ("shift", "rows"), [(-4000, 1), (6000, 2)], ids=["superscript joins", "below starts a row"]
    )
    def test_a_character_off_its_baseline_joins_or_starts_a_row(
        self, shift: int, rows: int
    ) -> None:
        """When a character sits off its line, measured should join it to the row or split it.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem")
        page = simulate(document, rows=10)[0]
        moved = (
            *page.chars[:-1],
            replace(page.chars[-1], baseline=page.chars[-1].baseline + shift),
        )

        # Act
        found = measured(document, (Page(1, moved),))

        # Assert
        assert len(found.landings[(0, 0)].rows) == rows

    @pytest.mark.parametrize(
        ("index", "shift", "rows"),
        [(0, -4000, 1), (-1, 5500, 1), (-1, 5501, 2)],
        ids=["first character raised 4000", "last lowered 5500", "last lowered 5501"],
    )
    def test_the_row_threshold_is_5500_below_the_row(
        self, index: int, shift: int, rows: int
    ) -> None:
        """When one character of a line is shifted, measured should split rows only past 5500.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("lorem")
        page = simulate(document, rows=10)[0]
        chars = list(page.chars)
        chars[index] = replace(chars[index], baseline=chars[index].baseline + shift)

        # Act
        found = measured(document, (Page(1, tuple(chars)),))

        # Assert
        assert len(found.landings[(0, 0)].rows) == rows

    def test_a_one_column_page_puts_every_row_in_column_zero(self) -> None:
        """When the page has one column, measured should give every row column 0.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = replace(_plain("x" * 130, "lorem"), page=PageSetup(columns=1))

        # Act
        found = measured(document, simulate(document, rows=10, width=60))

        # Assert
        rows = [row for landing in found.landings.values() for row in landing.rows]
        assert len(rows) == 4
        assert {row.column for row in rows} == {0}
        assert found.columns == 1

    @pytest.mark.parametrize(
        ("back", "column"), [(3000, 1), (4000, 0)], ids=["inside the half gap", "past the midpoint"]
    )
    def test_a_character_left_of_a_column_edge_is_in_the_nearer_column(
        self, back: int, column: int
    ) -> None:
        """When a character starts left of column 1's edge, measured should use the half gap.

        Function under test: :func:`songsheets.fit.landing.measured`
        """
        # Arrange
        document = _plain("l")
        page = simulate(document, rows=10)[0]
        setup = document.page
        inside = setup.page_width - setup.margin_left - setup.margin_right
        width = (inside - setup.column_gap) // 2
        edge = (setup.margin_left + width + setup.column_gap) * 50
        moved = replace(page.chars[0], left=edge - back, right=edge - back + 1000)

        # Act
        found = measured(document, (Page(1, (moved,)),))

        # Assert
        assert found.landings[(0, 0)].first.column == column


class TestSlot:
    """Tests of Measured.slot."""

    def test_page_two_column_one_with_two_columns_is_slot_three(self) -> None:
        """When a row is on page 2, column 1 of two columns, slot should be 3.

        Function under test: :meth:`songsheets.fit.landing.Measured.slot`
        """
        # Arrange
        document = _plain("lorem")
        found = measured(document, simulate(document, rows=10))

        # Act
        slot = found.slot(Row(page=2, column=1, baseline=0))

        # Assert
        assert slot == 3


class TestTextArea:
    """Tests of text_area."""

    def test_with_no_footer_the_area_runs_to_the_bottom_margin(self) -> None:
        """When there is no footer, text_area should end at the bottom margin and give no band.

        Function under test: :func:`songsheets.fit.landing.text_area`
        """
        # Arrange
        page = PageSetup()

        # Act
        top, height, band = text_area(page, None)

        # Assert
        assert top == page.margin_top * 50
        assert height == (page.page_height - page.margin_bottom) * 50 - top
        assert band is None

    def test_a_footer_shortens_the_area_and_gives_a_band(self) -> None:
        """When there is a footer, text_area should end above it and give its band.

        Function under test: :func:`songsheets.fit.landing.text_area`
        """
        # Arrange
        page = PageSetup()
        footer = Footer((Run("Lorem", 6.0),), 12.0)

        # Act
        top, height, band = text_area(page, footer)

        # Assert
        expected_band = (page.page_height - page.footer_distance) * 50 - 12 * 1000
        assert band == expected_band
        assert top + height == expected_band - 12 * 150

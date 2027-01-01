"""Tests of the simulated renderer the fit tests use."""

from __future__ import annotations

from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.fit.landing import FitError, measured
from tests.fit_helpers import SimMeasure, simulate


def _document(counts: list[int], *, breaks: tuple[int, ...] = ()) -> Document:
    """Return a document of one-line paragraphs, each ``counts`` characters wide."""
    paragraphs = tuple(
        Paragraph(
            (Line((Run("x" * count, 12.0),), 12.0),),
            column_break_before=number in breaks,
        )
        for number, count in enumerate(counts)
    )
    return Document(paragraphs, PageSetup())


class TestSimulate:
    """Tests of simulate."""

    def test_the_line_after_a_full_column_is_in_the_next_one(self) -> None:
        """When a document has one more line than a column holds, simulate should wrap it.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([5, 5, 5, 5])

        # Act
        found = measured(document, simulate(document, rows=3))

        # Assert
        assert found.landings[(3, 0)].first.column == 1
        assert found.landings[(2, 0)].first.column == 0

    def test_a_column_break_starts_the_next_column(self) -> None:
        """When a paragraph has a column break, simulate should put it in the next column.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([5, 5], breaks=(1,))

        # Act
        found = measured(document, simulate(document, rows=10))

        # Assert
        assert found.landings[(1, 0)].first.column == 1

    def test_a_line_wider_than_a_row_takes_two_rows(self) -> None:
        """When a line is longer than ``width``, simulate should draw it over two rows.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([61])

        # Act
        found = measured(document, simulate(document, rows=10, width=60))

        # Assert
        assert len(found.landings[(0, 0)].rows) == 2

    def test_the_third_column_of_lines_is_on_page_two(self) -> None:
        """When a document fills two columns, simulate should put the next line on page 2.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([5] * 5)

        # Act
        pages = simulate(document, rows=2)

        # Assert
        found = measured(document, pages)
        assert len(pages) == 2
        assert found.landings[(4, 0)].first.page == 2

    def test_footer_characters_come_first_when_asked(self) -> None:
        """When ``footer_first`` is set, simulate should list the footer's characters first.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([5])
        footer = Footer((Run("Lorem", 6.0),), 6.0)
        document = Document(document.paragraphs, document.page, footer=footer)

        # Act
        first = simulate(document, rows=5, footer_first=True)[0].chars
        last = simulate(document, rows=5)[0].chars

        # Assert
        assert "".join(c.text for c in first)[:5] == "Lorem"
        assert "".join(c.text for c in last)[:5] == "xxxxx"


class TestSimMeasure:
    """Tests of SimMeasure."""

    def test_it_counts_its_calls_and_fails_on_the_named_one(self) -> None:
        """When ``fail_at`` is 2, SimMeasure should raise FitError on the second call only.

        Function under test: :class:`tests.fit_helpers.SimMeasure`
        """
        # Arrange
        measure = SimMeasure(rows=5, fail_at=2)
        document = _document([5])

        # Act
        measure(document)
        try:
            measure(document)
            failed = False
        except FitError:
            failed = True

        # Assert
        assert failed
        assert measure.calls == 2


def _tall_document() -> Document:
    """Return a document of a 12 pt line with 8 pt after it, a 24 pt line and a blank line."""
    big = Line((Run("x", 24.0),), 24.0)
    small = Line((Run("x", 12.0),), 12.0)
    blank = Line((), 7.0)
    return Document(
        (
            Paragraph((small,), spacing_after=160),
            Paragraph((big, blank, small)),
        ),
        PageSetup(),
    )


class TestSimulateByHeight:
    """Tests of simulate with ``points``."""

    def test_a_column_takes_lines_by_their_height_and_the_space_after(self) -> None:
        """When a column is 35.5 pt tall, simulate should count 8 pt after the first paragraph.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        small = Line((Run("x", 12.0),), 12.0)
        document = Document(
            (Paragraph((small,), spacing_after=160), Paragraph((small,))), PageSetup()
        )

        # Act
        tight = measured(document, simulate(document, points=35.5))
        roomy = measured(document, simulate(document, points=35.6))

        # Assert
        assert tight.landings[(1, 0)].first.column == 1
        assert roomy.landings[(1, 0)].first.column == 0

    def test_a_line_is_1_149_times_its_largest_text(self) -> None:
        """When a 24 pt line is first, simulate should give it 27.576 pt, and a 12 pt one 13.788.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        big = Line((Run("x", 24.0),), 24.0)
        small = Line((Run("x", 12.0),), 12.0)
        document = Document((Paragraph((big, small)),), PageSetup())

        # Act
        short = measured(document, simulate(document, points=41.3))
        wide = measured(document, simulate(document, points=41.4))

        # Assert
        assert short.landings[(0, 1)].first.column == 1
        assert wide.landings[(0, 1)].first.column == 0

    def test_a_blank_line_is_as_tall_as_its_break(self) -> None:
        """When a blank line has a 7 pt break, simulate should give it 8.043 pt.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _tall_document()
        # 12 pt line and 8 pt after, 24 pt line, then the blank line, then a 12 pt line.
        before = 13.788 + 8.0 + 27.576

        # Act
        fits = measured(document, simulate(document, points=before + 8.043 + 13.788 + 0.01))
        short = measured(document, simulate(document, points=before + 8.043 + 13.788 - 0.01))

        # Assert
        assert fits.landings[(1, 2)].first.column == 0
        assert short.landings[(1, 2)].first.column == 1

    def test_exactly_one_of_rows_and_points_is_given(self) -> None:
        """When both or neither of rows and points are given, simulate should refuse.

        Function under test: :func:`tests.fit_helpers.simulate`
        """
        # Arrange
        document = _document([5])

        # Act
        outcomes = []
        for arguments in ({}, {"rows": 3, "points": 30.0}):
            try:
                simulate(document, **arguments)  # type: ignore[arg-type]
                outcomes.append("ran")
            except AssertionError:
                outcomes.append("refused")

        # Assert
        assert outcomes == ["refused", "refused"]


class TestSimMeasureByHeight:
    """Tests of SimMeasure with ``points``."""

    def test_it_reports_the_column_height_in_millipoints(self) -> None:
        """When ``points`` is 150, SimMeasure should report a column 150000 millipoints tall.

        Function under test: :class:`tests.fit_helpers.SimMeasure`
        """
        # Arrange
        measure = SimMeasure(points=150.0)

        # Act
        found = measure(_document([5]))

        # Assert
        assert found.column_height == 150_000

"""Tests of :mod:`songsheets.compare`: rows read from a sheet, and two sheets compared.

No test renders: ``tests.compare_helpers.drawn`` stands in for LibreOffice and Ghostscript.
"""

from __future__ import annotations

import pytest

from songsheets.compare import Row, RowKind, text_rows
from songsheets.docx_io import Line, Run
from tests.chart_helpers import chart, lyric, spacer, title


class TestTextRows:
    """Tests of :func:`songsheets.compare.text_rows`."""

    def test_each_line_with_text_is_a_row(self) -> None:
        """When a sheet has empty lines, text_rows should give a row for each other line.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        document = chart(title("Lorem Ipsum"), spacer(), lyric("Lorem   ipsum dolor"))

        # Act
        rows = text_rows(document)

        # Assert
        assert rows == (
            Row(RowKind.TEXT, "line 1 (Lorem Ipsum)", "Lorem Ipsum"),
            Row(RowKind.TEXT, "line 3 (Lorem ipsum)", "Lorem ipsum dolor"),
        )

    @pytest.mark.parametrize(
        ("text", "row"),
        [
            ("   ", None),
            (chr(0xA0), None),
            ("Lorem\tipsum", Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum")),
            (
                f"Lorem{chr(0xA0)}ipsum",
                Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum"),
            ),
        ],
        ids=["spaces", "non-breaking space", "tab", "non-breaking space between words"],
    )
    def test_white_space_other_than_a_space_is_handled(self, text: str, row: Row | None) -> None:
        """When a line holds only spaces, or a tab or non-breaking space, text_rows reads it.

        A line of only white space is left out; a tab or a non-breaking space between two
        words reads as one space.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        line = Line(runs=(Run(text, 12.0),), break_size=12.0)
        document = chart(title("Lorem"), line)

        # Act
        rows = text_rows(document)

        # Assert
        assert rows == (Row(RowKind.TEXT, "line 1 (Lorem)", "Lorem"), *([row] if row else []))

    def test_a_line_after_a_column_break_keeps_the_line_number_of_the_whole_file(self) -> None:
        """When a column break comes before a line, its place should carry the file's number.

        Function under test: :func:`songsheets.compare.text_rows`
        """
        # Arrange
        document = chart(title("Lorem"), lyric("ipsum"), lyric("dolor sit"), column_break_at=2)

        # Act
        rows = text_rows(document)

        # Assert
        assert [row.place for row in rows] == [
            "line 1 (Lorem)",
            "line 2 (ipsum)",
            "line 3 (dolor sit)",
        ]

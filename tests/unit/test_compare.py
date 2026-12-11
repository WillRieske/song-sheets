"""Tests of :mod:`songsheets.compare`: rows read from a sheet, and two sheets compared.

No test renders: ``tests.compare_helpers.drawn`` stands in for LibreOffice and Ghostscript.
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from songsheets.compare import CompareError, Mark, Row, RowKind, chart_rows, text_rows
from songsheets.docx_io import Document, Footer, Line, PageSetup, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import TWIPS_TO_MILLIPOINTS
from songsheets.render.positions import Page
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    label,
    lyric,
    roadmap,
    spacer,
    title,
)
from tests.compare_helpers import COLUMN_PITCH, LINE_HEIGHT, SPACE, drawn

WORDS = "Lorem ipsum dolor sit amet"

PLACE = "line 7 (Lorem ipsum)"
"""Where ``lorem``'s first lyric line is: after four header lines, a label and a chord line."""


def lorem(*body: Line) -> Document:
    """Return a small Lorem chart: a header, ``body``, then the CCLI line."""
    return chart(
        title("Lorem Ipsum"),
        authors("Dolor Sit"),
        roadmap("V1-C", "60"),
        spacer(),
        *body,
        spacer(),
        ccli(),
    )


def verse(chords_text: str = "G      C     D", words: str = WORDS) -> Document:
    """Return a Lorem chart of one verse: a label, a typed chord line and a lyric line."""
    return lorem(label("Verse 1"), chord_line(chords_text), lyric(words))


def rows_of(
    document: Document, *, second_column_from: int | None = None, pitch: int = COLUMN_PITCH
) -> tuple[Row, ...]:
    """Return a chart's rows, drawn by the helper instead of a renderer."""
    pages = drawn(document, second_column_from=second_column_from, pitch=pitch)
    return chart_rows(document, pages, "Lorem - G.docx")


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


class TestChartRows:
    """Tests of :func:`songsheets.compare.chart_rows`."""

    def test_a_chord_line_and_its_lyric_are_one_row(self) -> None:
        """When a chord line sits over a lyric line, chart_rows should join them in one row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse("G      C")

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert len(words) == 1
        assert (words[0].place, words[0].key) == (PLACE, "Loremipsumdolorsitamet")
        assert words[0].marks == (
            Mark("G", 0),
            Mark("C", text_width("G", 12.0, Face.BOLD) + 6 * SPACE),
        )
        assert words[0].letters[:2] == (0, text_width("L", 12.0))

    def test_the_other_lines_are_text_rows(self) -> None:
        """When a chart has a header, a label and a CCLI line, each should be a text row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()

        # Act
        rows = rows_of(document)

        # Assert
        assert [(row.kind, row.place) for row in rows if row.kind is RowKind.TEXT] == [
            (RowKind.TEXT, "line 1 (Lorem Ipsum)"),
            (RowKind.TEXT, "line 2 (Dolor Sit)"),
            (RowKind.TEXT, "line 3 (V1-C 60)"),
            (RowKind.TEXT, "line 5 (Verse 1)"),
            (RowKind.TEXT, "line 9 (CCLI Song)"),
        ]

    def test_a_label_over_words_is_not_a_chord_line(self) -> None:
        """When a label sits directly over a lyric line, both should be text rows.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert all(row.kind is RowKind.TEXT for row in rows)

    def test_a_bold_word_shaped_like_a_label_is_not_a_chord_line(self) -> None:
        """When a bold ``Turn`` sits over a lyric line, it and the lyric should be text rows.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(chord_line("Turn"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert all(row.kind is RowKind.TEXT for row in rows)

    @pytest.mark.parametrize("text", ["G C | D", "1 4 | 5 x2", "Am7"])
    def test_a_line_of_chords_with_no_lyric_is_a_chords_row(self, text: str) -> None:
        """When a bold line of chords has no lyric under it, it should be a chord-only row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Intro"), chord_line(text), label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        chord_rows = [row for row in rows if row.kind is RowKind.CHORDS]
        assert [(row.place.split(" ")[1], row.key) for row in chord_rows] == [("6", "")]
        assert [mark.name for mark in chord_rows[0].marks] == text.split()

    @pytest.mark.parametrize("text", ["x2 G", "x2", "| |"])
    def test_a_repeat_count_is_a_chord_only_as_the_last_word_after_a_chord(self, text: str) -> None:
        """When a bold line has a repeat count first or alone, or only bars, it is a text row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Intro"), chord_line(text), label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert RowKind.CHORDS not in {row.kind for row in rows}

    def test_a_chord_line_as_the_last_line_is_a_chords_row(self) -> None:
        """When the last line of the file is a chord line, it should be a chord-only row.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = chart(label("Intro"), chord_line("G C"))

        # Act
        rows = rows_of(document)

        # Assert
        assert [(row.kind, row.place) for row in rows] == [
            (RowKind.TEXT, "line 1 (Intro)"),
            (RowKind.CHORDS, "line 2 (G C)"),
        ]

    def test_a_spacer_between_a_chord_line_and_a_lyric_keeps_them_apart(self) -> None:
        """When a spacer sits between a chord line and a lyric, they should not be joined.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), spacer(), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.kind for row in rows] == [
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.TEXT,
            RowKind.CHORDS,
            RowKind.TEXT,
            RowKind.TEXT,
        ]

    def test_a_chord_line_over_a_chord_line_over_a_lyric(self) -> None:
        """When two chord lines come in a row over a lyric, the second should join the lyric.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G C"), chord_line("D"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.kind for row in rows][4:6] == [RowKind.CHORDS, RowKind.WORDS]

    def test_a_chord_only_line_with_an_italic_cue_is_still_a_chords_row(self) -> None:
        """When an italic cue follows chords on a chord-only line, its marks should include it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        line = Line(
            runs=(
                Run("G C", 12.0, bold=True),
                Run("  ", 12.0, bold=True),
                Run("cresc.", 11.0, bold=True, italic=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Intro"), line, label("Verse 1"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        chord_rows = [row for row in rows if row.kind is RowKind.CHORDS]
        assert [mark.name for mark in chord_rows[0].marks] == ["G", "C", "cresc."]

    def test_a_chord_with_a_superscript_and_a_flat_sign_is_one_mark(self) -> None:
        """When a chord has a flat sign and a superscript, it should be one mark at its start.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        line = Line(
            runs=(
                Run("      ", 12.0, bold=True),
                Run("B", 12.0, bold=True),
                Run(chr(0x266D), 12.0, bold=True, font="Segoe UI Symbol"),
                Run("7", 12.0, bold=True, superscript=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Verse 1"), line, lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert words[0].marks == (Mark(f"B{chr(0x266D)}7", 6 * SPACE),)

    @pytest.mark.parametrize(
        "words",
        ["Lorem   ipsum     dolor sit amet", "Lo - rem ipsum dolor sit amet"],
    )
    def test_spreads_and_spaced_hyphens_are_not_letters(self, words: str) -> None:
        """When a lyric is spread or holds a spaced hyphen, its key should be the plain words.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words=words)

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Loremipsumdolorsitamet"]

    def test_a_hyphen_inside_a_word_is_a_letter(self) -> None:
        """When a word holds a hyphen with no spaces, the hyphen should stay in the key.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words="Lorem-ipsum dolor")

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Lorem-ipsumdolor"]

    def test_a_lyric_of_only_a_spaced_hyphen_has_no_letters(self) -> None:
        """When a lyric is only a spaced hyphen, its row should have an empty key and no letters.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), lyric("-"))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [(row.key, row.letters, row.marks) for row in words] == [("", (), (Mark("G", 0),))]

    def test_a_non_breaking_space_in_a_lyric_is_not_a_letter(self) -> None:
        """When a lyric holds a non-breaking space, the space should not be in the key.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse(words=f"Lorem{chr(0xA0)}ipsum")

        # Act
        rows = rows_of(document)

        # Assert
        assert [row.key for row in rows if row.kind is RowKind.WORDS] == ["Loremipsum"]

    def test_a_cue_after_the_words_is_not_letters(self) -> None:
        """When a lyric line ends with a cue, the cue should be left out of its letters.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G"), lyric("Lorem ipsum", "cresc."))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert (words[0].key, len(words[0].letters)) == ("Loremipsum", 10)

    def test_a_words_row_has_a_letter_for_each_character_of_its_key(self) -> None:
        """When a lyric has spaces, hyphens and a cue, each key character should have a letter.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(
            label("Verse 1"), chord_line("G"), lyric(f"Lo - rem{chr(0xA0)}ipsum  dolor", "cresc.")
        )

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [len(row.letters) == len(row.key) for row in words] == [True]

    @pytest.mark.parametrize(
        "second_column_from",
        [0, 6],
        ids=["all in column two", "chord line in column one, lyric in column two"],
    )
    def test_places_are_measured_from_the_column_the_line_is_in(
        self, second_column_from: int
    ) -> None:
        """When the lines are drawn in column two, their places should be as in column one.

        Index 6 puts the chord line (index 5) in column one and its lyric in column two.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()

        # Act
        first = rows_of(document)
        second = rows_of(document, second_column_from=second_column_from)

        # Assert
        assert first == second

    @pytest.mark.parametrize(
        ("page", "pitch"),
        [
            (PageSetup(columns=3), 196_800),
            (PageSetup(columns=1), COLUMN_PITCH),
            (PageSetup(margin_left=720, margin_right=720), 273_600),
        ],
        ids=["three columns", "one column", "wide margins"],
    )
    def test_places_are_measured_from_the_columns_of_the_page(
        self, page: PageSetup, pitch: int
    ) -> None:
        """When the page has other columns or margins, the rows should be those of the house page.

        The lyric is drawn in the second column where the page has one.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = replace(verse(), page=page)
        second = None if page.columns == 1 else 6

        # Act
        rows = rows_of(document, second_column_from=second, pitch=pitch)

        # Assert
        assert rows == rows_of(verse())

    def test_a_wrapped_line_is_measured_from_the_column_edge_again(self) -> None:
        """When a lyric's last characters are drawn at the column edge, no error should follow.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        page = drawn(document)[0]
        edge = document.page.margin_left * TWIPS_TO_MILLIPOINTS
        lyric_at = [i for i, char in enumerate(page.chars) if char.baseline == 7 * LINE_HEIGHT]
        chars = list(page.chars)
        for step, index in enumerate(lyric_at[-3:]):
            chars[index] = replace(chars[index], left=edge + step * 1000)

        # Act
        rows = chart_rows(document, (Page(1, tuple(chars)),), "Lorem - G.docx")

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert (len(words[0].letters), words[0].letters[-3:]) == (22, (0, 1000, 2000))

    @pytest.mark.parametrize("case", ["altered text", "fewer characters"])
    def test_text_drawn_differently_is_refused_without_quoting_it(self, case: str) -> None:
        """When the drawn page is not the file's, chart_rows should name the line, not quote it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        if case == "altered text":
            pages = drawn(verse(words="Lorem ipsum dolor sit elit"))
        else:
            pages = (Page(1, drawn(document)[0].chars[:-5]),)

        # Act
        with pytest.raises(CompareError) as error:
            chart_rows(document, pages, "Sheet.docx")

        # Assert
        message = str(error.value)
        assert re.fullmatch(
            r"Sheet\.docx: line [79] was not drawn as the file has it, so chord positions "
            r"cannot be read",
            message,
        )
        assert not set(WORDS.split()) & set(re.findall(r"\w+", message))

    @pytest.mark.parametrize(
        ("extra", "message"),
        [
            (
                1,
                "1 character was drawn that is not in the file's lines, so chord positions "
                "cannot be read",
            ),
            (
                2,
                "2 characters were drawn that are not in the file's lines, so chord positions "
                "cannot be read",
            ),
        ],
    )
    def test_characters_left_over_are_refused(self, extra: int, message: str) -> None:
        """When more characters were drawn than the file holds, chart_rows should count them.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        page = drawn(document)[0]
        longer = (Page(1, (*page.chars, *([replace(page.chars[0], text="1")] * extra))),)

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(f"Sheet.docx: {message}")):
            chart_rows(document, longer, "Sheet.docx")

    def test_a_file_with_a_footer_is_refused(self) -> None:
        """When the file has a page footer, chart_rows should say it cannot be compared yet.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = replace(verse(), footer=Footer(center=(Run("CCLI", 6.0),), page_number_size=12))

        # Act & Assert
        with pytest.raises(CompareError, match="page footer cannot be compared yet"):
            chart_rows(document, drawn(document), "Lorem - G.docx")

"""Tests of :mod:`songsheets.compare`: rows read from a sheet, and two sheets compared.

No test renders: ``tests.compare_helpers.drawn`` stands in for LibreOffice and Ghostscript.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import docx_io, render
from songsheets.compare import (
    CompareError,
    Comparison,
    Mark,
    Moved,
    Noted,
    Row,
    RowKind,
    chart_rows,
    compare_files,
    compare_rows,
    text_rows,
)
from songsheets.docx_io import Document, Footer, Line, PageSetup, Run, read_docx, to_bytes
from songsheets.metrics import Face, text_width
from songsheets.profile import ALLOWANCE, TWIPS_TO_MILLIPOINTS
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

SMALL_MOVE = Moved(PLACE, "G", 560)
"""A move of 0.56 pt, inside the allowance."""

LARGE_MOVE = Moved(PLACE, "C", -3340)
"""A move of 3.34 pt to the left, past the allowance."""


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
    document: Document,
    *,
    second_column_from: int | None = None,
    pitch: int = COLUMN_PITCH,
    exact_spelling: bool = False,
) -> tuple[Row, ...]:
    """Return a chart's rows, drawn by the helper instead of a renderer."""
    pages = drawn(document, second_column_from=second_column_from, pitch=pitch)
    return chart_rows(document, pages, "Lorem - G.docx", exact_spelling=exact_spelling)


def intro_line(chords_text: str) -> Line:
    """Return a note line as a chart prints one: italic words and spaces, bold chords."""
    runs = [Run("Intro:", 11.0, italic=True)]
    for name in chords_text.split():
        runs += [Run(" ", 11.0, italic=True), Run(name, 12.0, bold=True)]
    return Line(runs=tuple(runs), break_size=12.0, break_bold=True)


def words_row(
    place: str, key: str, chords: tuple[tuple[str, int], ...], letters: tuple[int, ...]
) -> Row:
    """Return a hand-made lyric row: ``chords`` are (name, left) pairs, in millipoints."""
    return Row(RowKind.WORDS, place, key, tuple(Mark(name, left) for name, left in chords), letters)


def cue_line(gap: int, *, lead: int = 0, cue: str = "2nd time: lorem") -> Line:
    """Return a bold chord line: ``lead`` spaces, ``G``, ``gap`` spaces, then an italic cue."""
    return Line(
        runs=(
            Run(" " * lead + "G" + " " * gap, 12.0, bold=True),
            Run(cue, 11.0, bold=True, italic=True),
        ),
        break_size=12.0,
        break_bold=True,
    )


def cue_verse(gap: int, *, lead: int = 0, cue: str = "2nd time: lorem") -> Document:
    """Return a Lorem chart of one verse whose chord line is ``G`` and an italic cue."""
    return lorem(label("Verse 1"), cue_line(gap, lead=lead, cue=cue), lyric(WORDS))


def _write_docx(folder: Path, name: str, document: Document) -> Path:
    """Write ``document`` as ``folder / name`` and return the path."""
    path = folder / name
    path.write_bytes(to_bytes(document))
    return path


def _never_drawn(path: Path) -> tuple[Page, ...]:
    """Stand in for a renderer that must not be called."""
    raise AssertionError(f"{path.name} was drawn")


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
        ("text", "extra_rows"),
        [
            ("   ", ()),
            (chr(0xA0), ()),
            ("Lorem\tipsum", (Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum"),)),
            (
                f"Lorem{chr(0xA0)}ipsum",
                (Row(RowKind.TEXT, "line 2 (Lorem ipsum)", "Lorem ipsum"),),
            ),
        ],
        ids=["spaces", "non-breaking space", "tab", "non-breaking space between words"],
    )
    def test_white_space_other_than_a_space_is_handled(
        self, text: str, extra_rows: tuple[Row, ...]
    ) -> None:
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
        assert rows == (Row(RowKind.TEXT, "line 1 (Lorem)", "Lorem"), *extra_rows)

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

    def test_a_bold_phrase_over_a_lyric_is_marked_by_position_not_by_word(self) -> None:
        """When a bold line that is not chords sits over a lyric, its marks should be numbered.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("Consectetur adipiscing"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.name for mark in words[0].marks] == ["word 1", "word 2"]

    def test_only_the_word_that_is_not_a_chord_is_numbered(self) -> None:
        """When one word of a chord line is not a chord, chart_rows should number only that word.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line("G   Consectetur   C x2"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.name for mark in words[0].marks] == ["G", "word 2", "C", "x2"]

    @pytest.mark.parametrize("name", ["C6-9", "C69"])
    def test_a_6_9_chord_is_a_chord_mark(self, name: str) -> None:
        """When a chord line prints C6-9 or C69, chart_rows should flag it as a chord.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line(f"{name}  G"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.chord for mark in words[0].marks] == [True, True]

    def test_c6_9_and_c69_are_named_alike_and_compare_equal(self) -> None:
        """When one chart prints C6-9 and the other C69, chart_rows should name them the same.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        hyphen = lorem(label("Verse 1"), chord_line("C6-9  G"), lyric(WORDS))
        plain = lorem(label("Verse 1"), chord_line("C69   G"), lyric(WORDS))

        # Act
        before = rows_of(hyphen)
        after = rows_of(plain)

        # Assert
        names = [[mark.name for mark in row.marks] for row in (*before, *after)]
        assert ["C69", "G"] in names
        result = compare_rows(before, after)
        assert (result.added, result.removed) == ((), ())
        assert (result.lines_added, result.lines_removed, result.lines_changed) == ((), (), ())

    @pytest.mark.parametrize(
        ("printed", "expected"),
        [("C6-9/E  G", ["C69/E", "G"]), ("16-9  5", ["169", "5"])],
    )
    def test_a_6_9_chord_of_any_form_is_named_with_69(
        self, printed: str, expected: list[str]
    ) -> None:
        """When a chord line prints a slash or numbers 6-9 chord, chart_rows should name it 69.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line(printed), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.name for mark in words[0].marks] == expected

    @pytest.mark.parametrize(
        ("printed", "expected"),
        [
            ("C6-9  G", ["C6-9", "G"]),
            ("C69  G", ["C69", "G"]),
            ("C6-9/E  G", ["C6-9/E", "G"]),
            ("16-9  5", ["16-9", "5"]),
        ],
    )
    def test_exact_spelling_names_a_6_9_chord_as_printed(
        self, printed: str, expected: list[str]
    ) -> None:
        """When exact_spelling is asked for, chart_rows should name a 6-9 chord as it is printed.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), chord_line(printed), lyric(WORDS))

        # Act
        rows = rows_of(document, exact_spelling=True)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [(mark.name, mark.chord) for mark in words[0].marks] == [
            (name, True) for name in expected
        ]

    def test_exact_spelling_makes_c6_9_and_c69_one_chord_added_and_one_removed(self) -> None:
        """When exact_spelling is asked for, C6-9 over C69 should compare as two different chords.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        build = lorem(label("Verse 1"), chord_line("C69   G"), lyric(WORDS))
        existing = lorem(label("Verse 1"), chord_line("C6-9  G"), lyric(WORDS))

        # Act
        result = compare_rows(
            rows_of(build, exact_spelling=True), rows_of(existing, exact_spelling=True)
        )

        # Assert
        assert [note.name for note in result.added] == ["C6-9"]
        assert [note.name for note in result.removed] == ["C69"]
        assert result.over() == ()

    @pytest.mark.parametrize(
        ("chords_text", "exact_spelling", "expected"),
        [
            ("C6-9", True, "1 chord added, 1 chord removed"),
            ("C6-9", False, "the same"),
            ("C6-9 G", True, "1 line changed"),
            ("C6-9 G", False, "1 line changed"),
        ],
    )
    def test_a_note_line_with_a_6_9_chord(
        self, chords_text: str, exact_spelling: bool, expected: str
    ) -> None:
        """When a note holds one chord it should compare as a chord, and with more as text.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        under = (label("Verse 1"), chord_line("G"), lyric(WORDS))
        build = lorem(intro_line(chords_text.replace("6-9", "69")), *under)
        existing = lorem(intro_line(chords_text), *under)

        # Act
        result = compare_rows(
            rows_of(build, exact_spelling=exact_spelling),
            rows_of(existing, exact_spelling=exact_spelling),
        )

        # Assert
        assert result.summary() == expected

    def test_only_a_chord_and_a_bar_outside_a_cue_are_chord_marks(self) -> None:
        """When a chord line has every kind of word, chart_rows should flag only chords as chords.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        line = Line(
            runs=(
                Run("G | Consectetur x2  ", 12.0, bold=True),
                Run("2nd time:", 11.0, bold=True, italic=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Verse 1"), line, lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [(mark.name, mark.chord) for mark in words[0].marks] == [
            ("G", True),
            ("|", True),
            ("word 3", False),
            ("x2", False),
            ("2nd", False),
            ("time:", False),
        ]

    def test_a_6_9_chord_inside_a_cue_is_left_as_written(self) -> None:
        """When an italic cue holds C6-9, chart_rows should keep it as a cue word, not a chord.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = lorem(label("Verse 1"), cue_line(2, cue="play C6-9"), lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [(mark.name, mark.chord) for mark in words[0].marks] == [
            ("G", True),
            ("play", False),
            ("C6-9", False),
        ]

    def test_an_italic_cue_over_a_lyric_keeps_its_text(self) -> None:
        """When a chord line over a lyric ends in an italic cue, the cue's mark keeps its text.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        chords_and_cue = Line(
            runs=(
                Run("G C", 12.0, bold=True),
                Run("  ", 12.0, bold=True),
                Run("cresc.", 11.0, bold=True, italic=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Verse 1"), chords_and_cue, lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.name for mark in words[0].marks] == ["G", "C", "cresc."]

    def test_a_word_that_is_only_partly_italic_is_numbered(self) -> None:
        """When only the start of a word is italic, chart_rows should number it, not print it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        partly_italic = Line(
            runs=(
                Run("G ", 12.0, bold=True),
                Run("Con", 12.0, bold=True, italic=True),
                Run("sectetur", 12.0, bold=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = lorem(label("Verse 1"), partly_italic, lyric(WORDS))

        # Act
        rows = rows_of(document)

        # Assert
        words = [row for row in rows if row.kind is RowKind.WORDS]
        assert [mark.name for mark in words[0].marks] == ["G", "word 2"]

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
        ("page", "pitch", "second_column_from"),
        [
            (PageSetup(columns=3), 196_800, 6),
            (PageSetup(columns=1), COLUMN_PITCH, None),
            (PageSetup(margin_left=720, margin_right=720), 273_600, 6),
        ],
        ids=["three columns", "one column", "wide margins"],
    )
    def test_places_are_measured_from_the_columns_of_the_page(
        self, page: PageSetup, pitch: int, second_column_from: int | None
    ) -> None:
        """When the page has other columns or margins, the rows should be those of the house page.

        The lyric is drawn in the second column where the page has one.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = replace(verse(), page=page)

        # Act
        rows = rows_of(document, second_column_from=second_column_from, pitch=pitch)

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

    def test_text_drawn_differently_is_refused_without_quoting_it(self) -> None:
        """When the drawn text is not the file's, chart_rows should name the line, not quote it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        pages = drawn(verse(words="Lorem ipsum dolor sit elit"))

        # Act
        with pytest.raises(CompareError) as error:
            chart_rows(document, pages, "Sheet.docx")

        # Assert
        message = str(error.value)
        assert re.fullmatch(
            r"Sheet\.docx: line 7 was not drawn as the file has it, so chord positions "
            r"cannot be read",
            message,
        )
        assert not set(WORDS.split()) & set(re.findall(r"\w+", message))

    def test_fewer_characters_drawn_are_refused_without_quoting_them(self) -> None:
        """When fewer characters were drawn than the file holds, chart_rows should name the line.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        document = verse()
        pages = (Page(1, drawn(document)[0].chars[:-5]),)

        # Act
        with pytest.raises(CompareError) as error:
            chart_rows(document, pages, "Sheet.docx")

        # Assert
        message = str(error.value)
        assert re.fullmatch(
            r"Sheet\.docx: line 9 was not drawn as the file has it, so chord positions "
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


class TestCompareRows:
    """Tests of :func:`songsheets.compare.compare_rows`."""

    def test_the_same_rows_are_the_same(self) -> None:
        """When a chart is compared with itself, compare_rows should find nothing.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        rows = rows_of(verse())

        # Act
        result = compare_rows(rows, rows)

        # Assert
        assert result == Comparison()
        assert result.same

    @pytest.mark.parametrize(
        ("reference", "sheet", "expected"),
        [
            ([], [], Comparison()),
            (
                [Row(RowKind.TEXT, "line 3 (Lorem)", "Lorem")],
                [],
                Comparison(lines_removed=(Noted("line 3 (Lorem)"),)),
            ),
            (
                [],
                [Row(RowKind.TEXT, "line 3 (Lorem)", "Lorem")],
                Comparison(lines_added=(Noted("line 3 (Lorem)"),)),
            ),
        ],
        ids=["both empty", "sheet empty", "reference empty"],
    )
    def test_an_empty_list_on_either_side(
        self, reference: list[Row], sheet: list[Row], expected: Comparison
    ) -> None:
        """When one list of rows is empty, every row of the other should be added or removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange & Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == expected

    def test_a_block_of_two_against_two_rows_is_two_changed_lines(self) -> None:
        """When two rows are replaced by two others, both should be changed lines.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 1 (Lorem)", "Lorem"), Row(RowKind.TEXT, "line 2", "A")]
        sheet = [Row(RowKind.TEXT, "line 1 (Ipsum)", "Ipsum"), Row(RowKind.TEXT, "line 2", "B")]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 1 (Ipsum)"), Noted("line 2")))

    @pytest.mark.parametrize(
        ("old_count", "new_count", "expected"),
        [
            (2, 1, Comparison(lines_changed=(Noted("line 1"),), lines_removed=(Noted("line 2"),))),
            (1, 2, Comparison(lines_changed=(Noted("line 1"),), lines_added=(Noted("line 2"),))),
        ],
        ids=["two against one", "one against two"],
    )
    def test_an_unequal_block_is_changed_lines_and_one_added_or_removed(
        self, old_count: int, new_count: int, expected: Comparison
    ) -> None:
        """When two rows are replaced by one or one by two, the extra row should be noted.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, f"line {n + 1}", f"old {n}") for n in range(old_count)]
        sheet = [Row(RowKind.TEXT, f"line {n + 1}", f"new {n}") for n in range(new_count)]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == expected

    def test_a_row_whose_kind_changes_is_a_changed_line(self) -> None:
        """When a text row becomes a lyric row with the same words, the line should be changed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 4 (Lorem)", "Lorem")]
        sheet = [words_row("line 4 (Lorem)", "Lorem", (("G", 0),), (0, 1000, 2000, 3000, 4000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 4 (Lorem)"),))

    def test_a_changed_text_row_is_a_changed_line(self) -> None:
        """When the words of a text row change, the line should be a changed line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.TEXT, "line 2 (Lorem)", "Lorem")]
        sheet = [Row(RowKind.TEXT, "line 2 (Ipsum)", "Ipsum")]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 2 (Ipsum)"),))

    def test_a_lyric_that_loses_its_chord_line_is_a_changed_line(self) -> None:
        """When a lyric loses the chord line over it, the lyric's line should be changed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse())
        sheet = rows_of(lorem(label("Verse 1"), lyric(WORDS)))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 6 (Lorem ipsum)"),))

    def test_chord_only_rows_with_different_chord_counts(self) -> None:
        """When a chord-only line has one chord fewer, that chord should be removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [Row(RowKind.CHORDS, "line 6 (G C)", "", (Mark("G", 0), Mark("C", 5000)))]
        sheet = [Row(RowKind.CHORDS, "line 6 (G)", "", (Mark("G", 0),))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted("line 6 (G C)", "C"),))

    def test_two_chords_of_one_name_are_paired_in_order(self) -> None:
        """When ``G G C`` becomes ``G C``, the first G should be the one reported removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "Lor", (("G", 0), ("G", 3000), ("C", 6000)), (0, 3000, 6000))]
        sheet = [words_row(PLACE, "Lor", (("G", 3000), ("C", 6000)), (0, 3000, 6000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted(PLACE, "G"),))

    def test_a_move_inside_the_allowance_is_listed_in_moved_and_is_the_same(self) -> None:
        """When a chord moved 0.56 pt, compare_rows should record it and call the sheets same.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 0),), (0, 1000))]
        sheet = [words_row(PLACE, "ab", (("G", 560),), (0, 1000))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 560),)
        assert result.same

    def test_a_chord_between_two_letters_is_measured_from_the_earlier_one(self) -> None:
        """When a chord is as near the next letter as the last, the earlier letter should be used.

        The sheet's second letter moves too, so measuring from it would give -200 instead.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 3000),), (0, 6000))]
        sheet = [words_row(PLACE, "ab", (("G", 3300),), (100, 6500))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 200),)

    def test_a_chord_that_moves_with_a_spread_has_not_moved(self) -> None:
        """When a letter and the chord on it both move 400, the chord should show no move.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "abc", (("G", 200),), (0, 100, 200))]
        sheet = [words_row(PLACE, "abc", (("G", 600),), (0, 100, 600))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_rows_with_unequal_letter_counts_are_measured_from_the_column_edge(self) -> None:
        """When two rows with one key differ in letter count, chords use the column edge.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row(PLACE, "ab", (("G", 0),), (0, 1000))]
        sheet = [words_row(PLACE, "ab", (("G", 500),), (0,))]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "G", 500),)

    def test_two_lyric_rows_with_empty_keys_are_paired(self) -> None:
        """When two lyric rows both have an empty key, their chords should be compared.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = [words_row("line 6 (-)", "", (("G", 0),), ())]
        sheet = [words_row("line 7 (-)", "", (("G", 700),), ())]

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved("line 7 (-)", "G", 700),)

    def test_one_moved_chord_is_the_only_one_reported(self) -> None:
        """When one chord sits a space further right, only that chord should be reported.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C     D"))
        sheet = rows_of(verse("G       C    D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(moved=(Moved(PLACE, "C", SPACE),))
        assert not result.same

    def test_a_chord_moved_left_is_negative(self) -> None:
        """When a chord sits a space further left, its move should be negative.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G       C    D"))
        sheet = rows_of(verse("G      C     D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.moved == (Moved(PLACE, "C", -SPACE),)

    def test_a_spread_lyric_moves_no_chord(self) -> None:
        """When the words and a chord are both pushed right by a spread, nothing should move.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        bold = Line(
            runs=(Run("G", 12.0, bold=True), Run("   ", 12.0), Run("      C", 12.0, bold=True)),
            break_size=12.0,
            break_bold=True,
        )
        reference = rows_of(lorem(label("Verse 1"), chord_line("G      C"), lyric("Lo rem ipsum")))
        sheet = rows_of(lorem(label("Verse 1"), bold, lyric("Lo    rem ipsum")))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_a_chord_and_its_lyric_in_different_columns_show_no_move(self) -> None:
        """When a chord line ends column one and its lyric starts column two, nothing moved.

        This is the one end-to-end check of the column rule; the rows are read by
        ``chart_rows`` from drawn pages and then compared.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        document = verse()
        reference = rows_of(document)
        sheet = rows_of(document, second_column_from=6)

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison()

    def test_an_added_chord_is_added_not_moved(self) -> None:
        """When the sheet has one more chord, it should be reported as added and nothing moved.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C"))
        sheet = rows_of(verse("G      C     D"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(added=(Noted(PLACE, "D"),))

    def test_a_removed_chord_is_removed_not_moved(self) -> None:
        """When the sheet has one chord fewer, it should be reported as removed.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C     D"))
        sheet = rows_of(verse("G      C"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(removed=(Noted(PLACE, "D"),))

    def test_a_renamed_chord_is_removed_and_added(self) -> None:
        """When a chord has another name in the sheet, one should be removed and one added.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse("G      C"))
        sheet = rows_of(verse("G      Am"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(added=(Noted(PLACE, "Am"),), removed=(Noted(PLACE, "C"),))

    def test_a_changed_word_is_a_changed_line_with_no_chord_moved(self) -> None:
        """When one word of a lyric differs, the line should be changed and no chord moved.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(verse())
        sheet = rows_of(verse(words="Lorem amet dolor sit amet"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 7 (Lorem amet)"),))

    def test_a_line_only_the_sheet_has_is_added(self) -> None:
        """When the sheet has one more line, it should be reported as an added line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric(WORDS))
        reference = rows_of(lorem(*body))
        sheet = rows_of(lorem(*body, lyric("Sed do eiusmod")))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_added=(Noted("line 8 (Sed do)"),))

    def test_a_line_only_the_reference_has_is_removed(self) -> None:
        """When the sheet lacks a line, it should be reported as removed, by its old place.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        body = (label("Verse 1"), chord_line("G"), lyric(WORDS))
        reference = rows_of(lorem(*body, lyric("Sed do eiusmod")))
        sheet = rows_of(lorem(*body))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(lines_removed=(Noted("line 8 (Sed do)"),))

    def test_a_chord_only_line_is_measured_from_the_column_edge(self) -> None:
        """When a chord on a chord-only line sits a space further right, it should be reported.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        after = (label("Verse 1"), lyric(WORDS))
        reference = rows_of(lorem(label("Intro"), chord_line("G C"), *after))
        sheet = rows_of(lorem(label("Intro"), chord_line("G  C"), *after))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result == Comparison(moved=(Moved("line 6 (G C)", "C", SPACE),))


class TestCueWordsAreNotChords:
    """Tests of how a cue's words that moved are counted, listed and measured."""

    def test_a_cue_that_moved_alone_counts_as_cue_words_and_no_chord(self) -> None:
        """When only an italic cue moved, the comparison should count cue words, not chords.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(cue_verse(6))
        sheet = rows_of(cue_verse(9))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.summary() == "3 cue words moved"
        assert result.largest == 0
        assert not result.same
        notes = result.notes()
        assert not any("largest move" in note for note in notes)
        assert [note.split(" moved")[0] for note in notes] == [
            f"  {PLACE}: cue word 2nd",
            f"  {PLACE}: cue word time:",
            f"  {PLACE}: cue word lorem",
        ]

    def test_a_chord_and_a_cue_word_that_moved_are_counted_apart(self) -> None:
        """When a chord and a cue both moved, largest and its line should be the chord's move.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        reference = rows_of(cue_verse(6))
        sheet = rows_of(cue_verse(9, lead=2))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        chord_move = next(move for move in result.moved if move.name == "G")
        cue_move = next(move for move in result.moved if move.name == "2nd")
        assert abs(cue_move.millipoints) > abs(chord_move.millipoints) > ALLOWANCE
        assert result.summary() == "1 chord moved, 3 cue words moved"
        assert result.largest == abs(chord_move.millipoints)
        notes = result.notes()
        chord_note = next(note for note in notes if ": G moved " in note)
        amount = re.search(r"moved (\d+\.\d\d pt)", chord_note)
        assert amount is not None
        assert f"  largest move: {amount.group(1)}" in notes

    def test_one_cue_word_moved_is_singular(self) -> None:
        """When one cue word moved, summary should say ``1 cue word moved``.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Arrange
        result = Comparison(moved=(Moved(PLACE, "2nd", 7940, chord=False),))

        # Act & Assert
        assert result.summary() == "1 cue word moved"
        assert result.notes() == [f"  {PLACE}: cue word 2nd moved 7.94 pt right"]

    def test_a_repeat_count_that_moved_is_listed_as_a_cue_word(self) -> None:
        """When a repeat count moved, notes should list it with the cue word prefix.

        Function under test: :meth:`songsheets.compare.Comparison.notes`
        """
        # Arrange
        reference = rows_of(verse("G   x2"))
        sheet = rows_of(verse("G       x2"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.notes()[0].startswith(f"  {PLACE}: cue word x2 moved")
        assert result.summary() == "1 cue word moved"

    def test_another_word_that_moved_is_listed_without_the_prefix(self) -> None:
        """When a ``word <n>`` mark moved, notes should print it as it is named.

        Function under test: :meth:`songsheets.compare.Comparison.notes`
        """
        # Arrange
        reference = rows_of(verse("G   Consectetur"))
        sheet = rows_of(verse("G       Consectetur"))

        # Act
        result = compare_rows(reference, sheet)

        # Assert
        assert result.notes()[0].startswith(f"  {PLACE}: word 2 moved")
        assert not any("cue word" in note for note in result.notes())
        assert result.largest == 0

    def test_smaller_moves_of_every_mark_are_still_counted(self) -> None:
        """When a cue word and a chord moved within the allowance, both count as smaller moves.

        Function under test: :meth:`songsheets.compare.Comparison.notes`
        """
        # Arrange
        result = Comparison(
            moved=(SMALL_MOVE, Moved(PLACE, "2nd", 300, chord=False)),
        )

        # Act
        notes = result.notes()

        # Assert
        assert notes == [
            "  largest move: 0.56 pt",
            "  2 smaller moves (0.80 pt or less) not listed; --all lists them",
        ]


class TestComparisonOver:
    """Tests of :meth:`songsheets.compare.Comparison.over`."""

    def test_a_move_of_the_allowance_is_not_over(self) -> None:
        """When a chord moved exactly 0.8 pt, over should leave it out.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, Moved(PLACE, "D", ALLOWANCE)))

        # Act & Assert
        assert result.over() == ()

    def test_a_move_one_millipoint_past_the_allowance_is_over(self) -> None:
        """When a chord moved a millipoint past 0.8 pt, over should list it.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        past = Moved(PLACE, "D", ALLOWANCE + 1)

        # Act & Assert
        assert Comparison(moved=(SMALL_MOVE, past)).over() == (past,)

    def test_another_allowance_can_be_given(self) -> None:
        """When over is given 2500, it should list only the chords that moved more than that.

        Function under test: :meth:`songsheets.compare.Comparison.over`
        """
        # Arrange
        result = Comparison(moved=(Moved(PLACE, "D", 2500), LARGE_MOVE))

        # Act & Assert
        assert result.over(2500) == (LARGE_MOVE,)


class TestComparisonLargest:
    """Tests of :meth:`songsheets.compare.Comparison.largest`."""

    def test_the_largest_move_ignores_direction(self) -> None:
        """When a chord moved left, largest should give the distance without its sign.

        Function under test: :meth:`songsheets.compare.Comparison.largest`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, LARGE_MOVE))

        # Act & Assert
        assert result.largest == 3340

    def test_nothing_moved_is_zero(self) -> None:
        """When no chord moved, largest should be 0.

        Function under test: :meth:`songsheets.compare.Comparison.largest`
        """
        # Act & Assert
        assert Comparison().largest == 0


class TestComparisonSame:
    """Tests of :meth:`songsheets.compare.Comparison.same`."""

    def test_a_move_inside_the_allowance_is_still_the_same(self) -> None:
        """When every move is 0.8 pt or less, the sheets should count as the same.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, Moved(PLACE, "D", ALLOWANCE)))

        # Act & Assert
        assert result.same
        assert result.summary() == "the same"

    def test_a_move_past_the_allowance_is_not_the_same(self) -> None:
        """When a chord moved a millipoint past 0.8 pt, the sheets should differ.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Act & Assert
        assert not Comparison(moved=(Moved(PLACE, "D", ALLOWANCE + 1),)).same

    @pytest.mark.parametrize(
        "result",
        [
            Comparison(added=(Noted(PLACE, "G"),)),
            Comparison(removed=(Noted(PLACE, "G"),)),
            Comparison(lines_changed=(Noted(PLACE),)),
            Comparison(lines_added=(Noted(PLACE),)),
            Comparison(lines_removed=(Noted(PLACE),)),
        ],
        ids=["added", "removed", "lines_changed", "lines_added", "lines_removed"],
    )
    def test_anything_else_that_differs_is_not_the_same(self, result: Comparison) -> None:
        """When a chord or a line is added, removed or changed, the sheets should differ.

        Function under test: :meth:`songsheets.compare.Comparison.same`
        """
        # Act & Assert
        assert not result.same


class TestComparisonSummary:
    """Tests of :meth:`songsheets.compare.Comparison.summary`."""

    def test_the_summary_counts_each_kind_of_difference(self) -> None:
        """When several things differ, summary should count each, with plurals.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Arrange
        result = Comparison(
            moved=(LARGE_MOVE, replace(LARGE_MOVE, name="D"), SMALL_MOVE),
            added=(Noted(PLACE, "Am"),),
            removed=(Noted(PLACE, "Em"),),
            lines_changed=(Noted("line 9 (Sed do)"),),
            lines_added=(Noted("line 11 (Ut labore)"), Noted("line 12 (Et dolore)")),
            lines_removed=(Noted("line 14 (Magna aliqua)"),),
        )

        # Act
        summary = result.summary()

        # Assert
        assert summary == (
            "2 chords moved, 1 chord added, 1 chord removed, 1 line changed, "
            "2 lines added, 1 line removed"
        )

    def test_nothing_different_is_the_same(self) -> None:
        """When nothing differs, summary should say so.

        Function under test: :meth:`songsheets.compare.Comparison.summary`
        """
        # Act & Assert
        assert Comparison().summary() == "the same"


class TestComparisonLines:
    """Tests of :meth:`songsheets.compare.Comparison.lines`."""

    def test_the_printed_lines_leave_out_the_smaller_moves(self) -> None:
        """When a move is inside the allowance, lines should count it and not list it.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(
            moved=(SMALL_MOVE, LARGE_MOVE),
            added=(Noted(PLACE, "Am"),),
            lines_changed=(Noted("line 9 (Sed do)"),),
        )

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            f"  {PLACE}: Am added",
            "  line 9 (Sed do): the line changed; any chords on it were not compared",
            "1 chord moved, 1 chord added, 1 line changed",
        ]

    def test_show_all_lists_the_smaller_moves_too(self) -> None:
        """When show_all is set, lines should list every move and no count of smaller ones.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(moved=(SMALL_MOVE, LARGE_MOVE))

        # Act
        printed = result.lines(show_all=True)

        # Assert
        assert printed == [
            f"  {PLACE}: G moved 0.56 pt right",
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "1 chord moved",
        ]

    def test_a_move_a_millipoint_past_the_allowance_never_prints_as_the_allowance(self) -> None:
        """When a chord moved 801 millipoints, lines should print 0.81 pt, not 0.80 pt.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(moved=(Moved(PLACE, "G", ALLOWANCE + 1),))

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: G moved 0.81 pt right",
            "  largest move: 0.81 pt",
            "1 chord moved",
        ]

    def test_chords_and_lines_only_one_sheet_has_are_listed_in_order(self) -> None:
        """When everything differs, lines should list removed chords before added ones.

        The order is: moves, the largest move, the count of smaller moves, removed chords,
        added chords, changed lines, added lines, removed lines, then the summary.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        result = Comparison(
            moved=(SMALL_MOVE, LARGE_MOVE),
            added=(Noted("line 8 (Sed do)", "Am"),),
            removed=(Noted("line 7 (Lorem ipsum)", "Em"),),
            lines_changed=(Noted("line 9 (Ut labore)"),),
            lines_added=(Noted("line 10 (Et dolore)"),),
            lines_removed=(Noted("line 11 (Magna aliqua)"),),
        )

        # Act
        printed = result.lines()

        # Assert
        assert printed == [
            f"  {PLACE}: C moved 3.34 pt left",
            "  largest move: 3.34 pt",
            "  1 smaller move (0.80 pt or less) not listed; --all lists them",
            "  line 7 (Lorem ipsum): Em removed",
            "  line 8 (Sed do): Am added",
            "  line 9 (Ut labore): the line changed; any chords on it were not compared",
            "  line 10 (Et dolore): line added",
            "  line 11 (Magna aliqua): line removed",
            "1 chord moved, 1 chord added, 1 chord removed, 1 line changed, "
            "1 line added, 1 line removed",
        ]

    def test_a_changed_bold_phrase_over_a_lyric_prints_none_of_its_words(self) -> None:
        """When a bold phrase over a lyric changes, lines should print no word of the phrase.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Arrange
        reference = rows_of(verse("Consectetur adipiscing"))
        sheet = rows_of(verse("Consectetur adipiscing elit"))

        # Act
        printed = compare_rows(reference, sheet).lines()

        # Assert
        assert printed == [
            "  line 7 (Lorem ipsum): word 3 added",
            "1 chord added",
        ]
        assert not {"Consectetur", "adipiscing", "elit"} & set(
            re.findall(r"\w+", " ".join(printed))
        )

    def test_nothing_different_prints_one_line(self) -> None:
        """When nothing differs, lines should be the summary alone.

        Function under test: :meth:`songsheets.compare.Comparison.lines`
        """
        # Act & Assert
        assert Comparison().lines() == ["the same"]


class TestComparisonNotes:
    """Tests of :meth:`songsheets.compare.Comparison.notes`."""

    def test_the_notes_are_the_lines_without_the_summary(self) -> None:
        """When a comparison has differences, notes should be lines() less its summary.

        Function under test: :meth:`songsheets.compare.Comparison.notes`
        """
        # Arrange
        result = Comparison(
            moved=(LARGE_MOVE,),
            added=(Noted(PLACE, "Am"),),
            lines_changed=(Noted("line 9 (Sed do)"),),
        )

        # Act
        notes = result.notes()

        # Assert
        assert [*notes, result.summary()] == result.lines()
        assert result.summary() not in notes

    def test_the_wording_of_a_changed_line_can_be_given(self) -> None:
        """When ``changed`` is given, notes should say it of every line whose text changed.

        Function under test: :meth:`songsheets.compare.Comparison.notes`
        """
        # Arrange
        result = Comparison(lines_changed=(Noted("line 9 (Sed do)"),))

        # Act
        notes = result.notes(changed="the line changed")

        # Assert
        assert notes == ["  line 9 (Sed do): the line changed"]


class TestCompareFiles:
    """Tests of :func:`songsheets.compare.compare_files`."""

    def test_equal_bytes_are_the_same_and_nothing_is_drawn(self, tmp_path: Path) -> None:
        """When the two files hold the same bytes, nothing should be drawn or reported.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse())

        # Act
        result = compare_files(reference, sheet, chart=True, draw=_never_drawn)

        # Assert
        assert result == Comparison()

    def test_a_chart_is_drawn_once_for_each_file(self, tmp_path: Path) -> None:
        """When two charts differ, each should be drawn once and their chords compared.

        The pages come from the bytes read back, as the renderer would draw them.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        documents = {"old.docx": verse("G      C     D"), "new.docx": verse("G       C    D")}
        paths = [_write_docx(tmp_path, name, document) for name, document in documents.items()]
        asked: list[str] = []

        def draw(path: Path) -> tuple[Page, ...]:
            asked.append(path.name)
            return drawn(read_docx(path))

        # Act
        result = compare_files(paths[0], paths[1], chart=True, draw=draw)

        # Assert
        assert asked == ["old.docx", "new.docx"]
        assert result == Comparison(moved=(Moved(PLACE, "C", SPACE),))

    def test_a_lyrics_sheet_is_compared_by_its_lines_and_never_drawn(self, tmp_path: Path) -> None:
        """When the files are lyrics sheets, a changed word should be found without drawing.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", chart(title("Lorem"), lyric(WORDS)))
        sheet = _write_docx(tmp_path, "new.docx", chart(title("Lorem"), lyric("Lorem amet")))

        # Act
        result = compare_files(reference, sheet, chart=False, draw=_never_drawn)

        # Assert
        assert result == Comparison(lines_changed=(Noted("line 2 (Lorem amet)"),))

    def test_a_render_failure_comes_out_unchanged_after_one_try(self, tmp_path: Path) -> None:
        """When the renderer fails on the reference, the error should come out and stop there.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse("G       C    D"))
        asked: list[str] = []

        def draw(path: Path) -> tuple[Page, ...]:
            asked.append(path.name)
            raise render.RenderError("no soffice")

        # Act
        with pytest.raises(render.RenderError, match="no soffice") as error:
            compare_files(reference, sheet, chart=True, draw=draw)

        # Assert
        assert type(error.value) is render.RenderError
        assert asked == ["old.docx"]

    @pytest.mark.parametrize("bad", ["reference", "sheet"])
    def test_a_file_that_is_not_a_word_file_is_refused_by_its_path(
        self, tmp_path: Path, bad: str
    ) -> None:
        """When a file is not a .docx inside, compare_files should name it by its full path.

        The two files have one name, in folders ``a`` and ``b``.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        paths = {"reference": tmp_path / "a" / "x.docx", "sheet": tmp_path / "b" / "x.docx"}
        for path in paths.values():
            path.parent.mkdir()
        good = "sheet" if bad == "reference" else "reference"
        paths[good].write_bytes(to_bytes(verse()))
        paths[bad].write_bytes(b"not a zip")

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(str(paths[bad]))):
            compare_files(paths["reference"], paths["sheet"], chart=True, draw=_never_drawn)

    @pytest.mark.parametrize("missing", ["reference", "sheet"])
    def test_a_missing_file_is_refused_by_its_path(self, tmp_path: Path, missing: str) -> None:
        """When a file is not there, compare_files should say it could not be read.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        here = _write_docx(tmp_path, "here.docx", verse())
        gone = tmp_path / "gone.docx"
        reference, sheet = (gone, here) if missing == "reference" else (here, gone)

        # Act & Assert
        with pytest.raises(CompareError, match=re.escape(f"{gone}: could not read the file")):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)

    def test_two_equal_files_that_are_not_word_files_are_refused(self, tmp_path: Path) -> None:
        """When both files are the same bytes but not a Word file, compare_files should refuse.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        paths = [tmp_path / "old.docx", tmp_path / "new.docx"]
        for path in paths:
            path.write_bytes(b"not a zip")

        # Act & Assert
        with pytest.raises(CompareError, match=r"old\.docx"):
            compare_files(paths[0], paths[1], chart=True, draw=_never_drawn)

    def test_equal_files_with_a_footer_are_the_same(self, tmp_path: Path) -> None:
        """When two files with a footer are byte for byte equal, nothing should be refused.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        footer = Footer(center=(Run("CCLI", 6.0),), page_number_size=12)
        reference = _write_docx(tmp_path, "old.docx", replace(verse(), footer=footer))
        sheet = _write_docx(tmp_path, "new.docx", replace(verse(), footer=footer))

        # Act
        result = compare_files(reference, sheet, chart=True, draw=_never_drawn)

        # Assert
        assert result == Comparison()

    @pytest.mark.parametrize("footed", ["reference", "sheet"])
    def test_a_chart_with_a_footer_is_refused_before_anything_is_drawn(
        self, tmp_path: Path, footed: str
    ) -> None:
        """When one chart has a footer and the other differs, nothing should be drawn.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        footer = Footer(center=(Run("CCLI", 6.0),), page_number_size=12)
        with_footer = replace(verse(), footer=footer)
        documents = {"reference": verse("G       C    D"), "sheet": verse()}
        documents[footed] = with_footer
        reference = _write_docx(tmp_path, "old.docx", documents["reference"])
        sheet = _write_docx(tmp_path, "new.docx", documents["sheet"])

        # Act & Assert
        with pytest.raises(CompareError, match="page footer cannot be compared yet"):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)

    def test_a_file_that_is_too_large_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a file is larger than the most docx_io reads, compare_files should refuse it.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        reference = _write_docx(tmp_path, "old.docx", verse())
        sheet = _write_docx(tmp_path, "new.docx", verse())
        monkeypatch.setattr(docx_io, "MAX_FILE_BYTES", 10)

        # Act & Assert
        with pytest.raises(
            CompareError, match=re.escape(f"{reference}: the file is larger than 10")
        ):
            compare_files(reference, sheet, chart=True, draw=_never_drawn)

    def test_c6_9_and_c69_are_the_same_chord(self, tmp_path: Path) -> None:
        """When one chart prints C6-9 and the other C69, compare_files should call them the same.

        Function under test: :func:`songsheets.compare.compare_files`
        """
        # Arrange
        old = _write_docx(tmp_path, "Lorem - old.docx", verse("C6-9  G"))
        new = _write_docx(tmp_path, "Lorem - new.docx", verse("C69   G"))

        # Act
        result = compare_files(new, old, chart=True, draw=lambda path: drawn(read_docx(path)))

        # Assert
        assert result.same

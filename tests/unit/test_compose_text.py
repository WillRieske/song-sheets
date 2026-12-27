"""Unit tests for :mod:`songsheets.compose.text`."""

import pytest

from songsheets.compose.model import ComposeError
from songsheets.compose.text import (
    SYMBOL_FONT,
    check_text,
    cue_runs,
    first_run,
    first_words,
    is_blank,
    line_of,
    merge_runs,
    present,
    run_width,
    spacer,
)
from songsheets.docx_io import Line, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import CHART

FLAT_SIGN = chr(0x266D)


class TestMergeRuns:
    """Tests of :func:`songsheets.compose.text.merge_runs`."""

    def test_neighbors_of_one_format_are_joined(self) -> None:
        """When two neighboring runs share a format, merge_runs should join them.

        Function under test: :func:`songsheets.compose.text.merge_runs`
        """
        # Arrange
        runs = [Run("G", 12, bold=True), Run("   ", 12, bold=True), Run("C", 12, bold=True)]

        # Act
        merged = merge_runs(runs)

        # Assert
        assert merged == (Run("G   C", 12, bold=True),)

    def test_a_change_of_format_starts_a_new_run_and_empty_runs_go(self) -> None:
        """When formats differ or a run is empty, merge_runs should keep them apart or drop it.

        Function under test: :func:`songsheets.compose.text.merge_runs`
        """
        # Arrange
        runs = [
            Run("Am", 12, bold=True),
            Run("", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run(" ", 6, bold=True),
        ]

        # Act
        merged = merge_runs(runs)

        # Assert
        assert merged == (
            Run("Am", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run(" ", 6, bold=True),
        )

    def test_runs_that_differ_only_in_font_stay_apart(self) -> None:
        """When two runs differ only in font, merge_runs should keep them apart.

        Function under test: :func:`songsheets.compose.text.merge_runs`
        """
        # Arrange
        runs = [Run("b", 12, bold=True), Run("c", 12, bold=True, font=SYMBOL_FONT)]

        # Act
        merged = merge_runs(runs)

        # Assert
        assert merged == tuple(runs)


class TestPresent:
    """Tests of :func:`songsheets.compose.text.present`."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param(None, None, id="none"),
            pytest.param("", None, id="empty"),
            pytest.param("  \t ", None, id="spaces only"),
            pytest.param(" Lorem ipsum ", "Lorem ipsum", id="stripped"),
        ],
    )
    def test_blank_is_none(self, value: str | None, expected: str | None) -> None:
        """When a directive's value is blank or missing, present should give None.

        Function under test: :func:`songsheets.compose.text.present`
        """
        assert present(value) == expected


class TestCheckText:
    """Tests of :func:`songsheets.compose.text.check_text`."""

    @pytest.mark.parametrize(
        ("character", "code"),
        [
            pytest.param(chr(0x0B), "U+000B", id="vertical tab"),
            pytest.param(chr(0x00), "U+0000", id="null"),
            pytest.param(chr(0x09), "U+0009", id="tab"),
            pytest.param(chr(0x1F), "U+001F", id="last control character"),
            pytest.param(chr(0xD800), "U+D800", id="first surrogate"),
            pytest.param(chr(0xDFFF), "U+DFFF", id="last surrogate"),
            pytest.param(chr(0xFFFE), "U+FFFE", id="not a character"),
            pytest.param(chr(0xFFFF), "U+FFFF", id="not a character too"),
        ],
    )
    def test_a_character_xml_cannot_hold_is_named_by_code_point(
        self, character: str, code: str
    ) -> None:
        """When text holds a forbidden character, check_text should name the place and the code.

        Function under test: :func:`songsheets.compose.text.check_text`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError) as caught:
            check_text(f"Lorem{character}ipsum", "Verse 1, line 3")
        assert str(caught.value).startswith(f"Verse 1, line 3: {code} ")
        assert "Lorem" not in str(caught.value)

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "Lorem ipsum",
            "Lorem é ♭",
            f"Lorem{chr(0x20)}ipsum",
            f"Lorem{chr(0xD7FF)}ipsum",
            f"Lorem{chr(0xE000)}ipsum",
        ],
        ids=["empty", "ordinary", "accents", "space", "below the surrogates", "above them"],
    )
    def test_ordinary_text_passes(self, text: str) -> None:
        """When text holds only characters a Word file can hold, check_text should accept it.

        Function under test: :func:`songsheets.compose.text.check_text`
        """
        check_text(text, "Verse 1, line 3")


class TestLineOf:
    """Tests of :func:`songsheets.compose.text.line_of`."""

    def test_runs_are_merged_and_the_break_is_kept(self) -> None:
        """When a line is made, line_of should merge its runs and keep the break's format.

        Function under test: :func:`songsheets.compose.text.line_of`
        """
        # Arrange & Act
        line = line_of([Run("Lo", 12), Run("rem", 12)], 12, break_bold=True)

        # Assert
        assert line == Line((Run("Lorem", 12),), 12, True, False)


class TestSpacer:
    """Tests of :func:`songsheets.compose.text.spacer`."""

    def test_a_spacer_is_empty_with_a_regular_seven_point_break(self) -> None:
        """When a chart's spacer is made, spacer should give an empty line with a 7 pt break.

        Function under test: :func:`songsheets.compose.text.spacer`
        """
        # Arrange & Act
        line = spacer(CHART)

        # Assert
        assert line == Line((), 7)
        assert is_blank(line)


class TestCueRuns:
    """Tests of :func:`songsheets.compose.text.cue_runs`."""

    def test_an_ordinal_ending_is_on_the_line(self) -> None:
        """When a cue holds 1st, cue_runs should keep st on the line, as a regular chart has it.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("intro: 1st linea x2", 11)

        # Assert
        assert runs == [Run("intro: 1st linea x2", 11, bold=True, italic=True)]

    def test_large_print_makes_an_ordinal_ending_superscript(self) -> None:
        """When asked for superscript ordinals, cue_runs should make st superscript bold italic.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("intro: 1st linea x2", 11, superscript_ordinals=True)

        # Assert
        assert runs == [
            Run("intro: 1", 11, bold=True, italic=True),
            Run("st", 11, bold=True, italic=True, superscript=True),
            Run(" linea x2", 11, bold=True, italic=True),
        ]

    def test_a_cue_with_no_ordinal_is_one_run(self) -> None:
        """When a cue has no ordinal, cue_runs should give one bold italic run.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act
        runs = cue_runs("cresc.", 11)

        # Assert
        assert runs == [Run("cresc.", 11, bold=True, italic=True)]

    def test_an_empty_cue_has_no_runs(self) -> None:
        """When a cue is empty, cue_runs should give no run, with or without ordinals.

        Function under test: :func:`songsheets.compose.text.cue_runs`
        """
        # Arrange & Act & Assert
        assert cue_runs("", 11) == []
        assert cue_runs("", 11, superscript_ordinals=True) == []


class TestRunWidth:
    """Tests of :func:`songsheets.compose.text.run_width`."""

    @pytest.mark.parametrize(
        ("run", "expected"),
        [
            pytest.param(Run(" ", 12, bold=True), 3336, id="bold space at 12 pt"),
            pytest.param(Run("7", 12, bold=True, superscript=True), 4337, id="superscript 7"),
            pytest.param(Run(" ", 6, bold=True), 1668, id="fine space at 6 pt"),
        ],
    )
    def test_width(self, run: Run, expected: int) -> None:
        """When a run is measured, run_width should use its face, size and position.

        Function under test: :func:`songsheets.compose.text.run_width`
        """
        # Arrange & Act
        width = run_width(run)

        # Assert
        assert width == expected

    def test_the_flat_sign_is_measured_from_the_symbol_font(self) -> None:
        """When a run holds the flat sign, run_width should measure it, not fail.

        Function under test: :func:`songsheets.compose.text.run_width`
        """
        # Arrange
        run = Run(FLAT_SIGN, 12, bold=True, font=SYMBOL_FONT)

        # Act
        width = run_width(run)

        # Assert
        assert width == 5412

    @pytest.mark.parametrize(
        ("bold", "italic", "face"),
        [
            (False, False, Face.REGULAR),
            (True, False, Face.BOLD),
            (False, True, Face.ITALIC),
            (True, True, Face.BOLD_ITALIC),
        ],
    )
    def test_each_format_is_measured_in_its_face(
        self, bold: bool, italic: bool, face: Face
    ) -> None:
        """When a run is bold or italic, run_width should measure it in that face.

        Function under test: :func:`songsheets.compose.text.run_width`
        """
        # Arrange
        run = Run("Lorem", 12, bold=bold, italic=italic)

        # Act & Assert
        assert run_width(run) == text_width("Lorem", 12, face)


class TestFirstWords:
    """Tests of :func:`songsheets.compose.text.first_words`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lorem ipsum dolor sit", "Lorem ipsum ..."),
            ("Lorem ipsum", "Lorem ipsum"),
            ("", ""),
        ],
    )
    def test_first_two_words(self, text: str, expected: str) -> None:
        """When text is quoted in a note, first_words should keep two words at most.

        Function under test: :func:`songsheets.compose.text.first_words`
        """
        # Arrange & Act
        quoted = first_words(text)

        # Assert
        assert quoted == expected


class TestFirstRun:
    """Tests of :func:`songsheets.compose.text.first_run`."""

    def test_skips_runs_of_spaces(self) -> None:
        """When a line starts with spaces, first_run should give the first run with words.

        Function under test: :func:`songsheets.compose.text.first_run`
        """
        # Arrange
        words = Run("Lorem", 12.0, bold=True)
        line = Line((Run("   ", 12.0), words), 12.0)

        # Act
        found = first_run(line)

        # Assert
        assert found == words

    def test_a_blank_line_has_none(self) -> None:
        """When a line holds only spaces, first_run should give None.

        Function under test: :func:`songsheets.compose.text.first_run`
        """
        # Arrange
        line = Line((Run("  ", 12.0),), 12.0)

        # Act
        found = first_run(line)

        # Assert
        assert found is None

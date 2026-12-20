"""Unit tests for the header editing in songsheets.chordpro (`sheets meta` spec section 4)."""

from __future__ import annotations

import pytest

from songsheets.chordpro import ChordProError, check_value, header_lines


class TestCheckValue:
    """Tests of :func:`songsheets.chordpro.check_value`."""

    @pytest.mark.parametrize("value", ["Lorem\nIpsum", " Lorem", "Lorem ", "Lorem } Ipsum"])
    def test_a_value_that_would_not_read_back_is_refused(self, value: str) -> None:
        """When a value has a line break, padding or a bare brace, check_value should raise.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        what = "the copyright"

        # Act / Assert
        with pytest.raises(ChordProError, match="the copyright"):
            check_value(what, "copyright", value)

    def test_a_brace_inside_square_brackets_is_accepted(self) -> None:
        """When a ``}`` sits inside square brackets, check_value should accept the value.

        Function under test: :func:`songsheets.chordpro.check_value`
        """
        # Arrange
        value = "Lorem [*}] Ipsum"

        # Act
        check_value("the copyright", "copyright", value)

        # Assert: no error was raised


class TestHeaderLines:
    """Tests of :func:`songsheets.chordpro.header_lines`."""

    def test_each_header_field_is_given_its_line(self) -> None:
        """When a source has header lines, header_lines should give each field's line number.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = (
            "{title: Lorem}\n"
            "# a note\n"
            "{ccli: 1234}\n"
            "{key: G}\n"
            "\n"
            "{start_of_verse}\n"
            "Lorem ipsum\n"
            "{end_of_verse}\n"
            "\n"
            "{key: A}\n"
            "{start_of_chorus}\n"
            "Dolor sit\n"
            "{end_of_chorus}\n"
        )

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "key": 4}

    def test_a_meta_ccli_line_and_mixed_line_endings_count_as_read_counts(self) -> None:
        """When lines end in CR, CRLF and LF, header_lines should number them as read does.

        A commented ``#{copyright}`` line is not the copyright's line.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\r#{copyright: Ipsum}\r\n  {meta: ccli 99}\n{composer: Dolor}"

        # Act
        lines = header_lines(text)

        # Assert
        assert lines == {"title": 1, "ccli": 3, "composer": 4}

    def test_a_text_that_does_not_read_is_refused(self) -> None:
        """When the text is not a song source, header_lines should raise the reader's error.

        Function under test: :func:`songsheets.chordpro.header_lines`
        """
        # Arrange
        text = "{title: Lorem}\n{start_of_verse}\nLorem\n"

        # Act / Assert
        with pytest.raises(ChordProError, match="line 2"):
            header_lines(text)

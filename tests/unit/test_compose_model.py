"""Unit tests for :mod:`songsheets.compose.model` (the names of lines outside the sections)."""

import pytest

from songsheets.compose.model import TOO_WIDE, is_layout_note, outside_the_sections, renumbered


class TestOutsideTheSections:
    """Tests of :func:`songsheets.compose.model.outside_the_sections`."""

    def test_the_line_is_named_by_its_number(self) -> None:
        """When a line is the second outside the sections, it should be named item 2.

        Function under test: :func:`songsheets.compose.model.outside_the_sections`
        """
        # Arrange & Act & Assert
        assert outside_the_sections(2) == "item 2 outside the sections"


class TestRenumbered:
    """Tests of :func:`songsheets.compose.model.renumbered`."""

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            pytest.param(
                "item 1 outside the sections: lorem",
                "item 5 outside the sections: lorem",
                id="first",
            ),
            pytest.param(
                "item 2 outside the sections: lorem",
                "item 3 outside the sections: lorem",
                id="second",
            ),
            pytest.param(
                "item 3 outside the sections: lorem",
                "item 3 outside the sections: lorem",
                id="no number for it",
            ),
            pytest.param(
                "Verse 1, line 1: item 1 outside the sections",
                "Verse 1, line 1: item 1 outside the sections",
                id="not leading",
            ),
            pytest.param(
                "no {tempo}: the tempo is left out",
                "no {tempo}: the tempo is left out",
                id="no line named",
            ),
        ],
    )
    def test_a_leading_line_number_is_replaced_from_the_numbers(
        self, note: str, expected: str
    ) -> None:
        """When a note leads with a line outside the sections, renumbered should give its number.

        Function under test: :func:`songsheets.compose.model.renumbered`
        """
        # Arrange & Act
        turned = renumbered(note, (5, 3))

        # Assert
        assert turned == expected

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            pytest.param(
                "item 0 outside the sections: lorem",
                "item 0 outside the sections: lorem",
                id="zero is no line",
            ),
            pytest.param(
                "item 1 outside the sections: lorem",
                "item 7 outside the sections: lorem",
                id="first line",
            ),
            pytest.param(
                "item 3 outside the sections: lorem",
                "item 9 outside the sections: lorem",
                id="last line",
            ),
            pytest.param(
                "item 4 outside the sections: lorem",
                "item 4 outside the sections: lorem",
                id="one past the last line",
            ),
        ],
    )
    def test_only_the_lines_the_numbers_hold_are_replaced(self, note: str, expected: str) -> None:
        """When a note names the edge of the numbers, renumbered should change only held lines.

        Function under test: :func:`songsheets.compose.model.renumbered`
        """
        # Arrange & Act
        turned = renumbered(note, (7, 8, 9))

        # Assert
        assert turned == expected


class TestIsLayoutNote:
    """Tests of :func:`songsheets.compose.model.is_layout_note`."""

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            pytest.param("the line is " + TOO_WIDE, True, id="too wide"),
            pytest.param(
                "Lorem One runs on into the next column; check the layout", True, id="fit"
            ),
            pytest.param("item 1 outside the sections: lorem", False, id="a source note"),
        ],
    )
    def test_a_note_ending_in_a_layout_phrase_is_a_layout_note(
        self, note: str, expected: bool
    ) -> None:
        """When a note ends in a layout phrase, is_layout_note should say so.

        Function under test: :func:`songsheets.compose.model.is_layout_note`
        """
        # Arrange & Act
        result = is_layout_note(note)

        # Assert
        assert result is expected

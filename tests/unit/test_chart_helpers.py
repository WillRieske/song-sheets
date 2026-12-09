"""Unit tests for :mod:`tests.chart_helpers` (the Lorem Ipsum chart builders)."""

import pytest

from tests.chart_helpers import chords


class TestChords:
    """Tests of :func:`tests.chart_helpers.chords`."""

    def test_a_mark_that_cannot_land_on_its_letter_is_an_error(self) -> None:
        """When two marks are too crowded to land on their letters, chords should raise.

        Function under test: :func:`tests.chart_helpers.chords`
        """
        # Act & Assert
        with pytest.raises(ValueError, match=r"mark 'C' would start .* from letter 2"):
            chords("Lorem ipsum", {0: "Gmaj7sus4", 2: "C"})

    def test_marks_with_room_give_a_line(self) -> None:
        """When the marks have room, chords should return the chord line.

        Function under test: :func:`tests.chart_helpers.chords`
        """
        # Act
        line = chords("Lorem ipsum", {0: "G", 6: "C"})

        # Assert
        assert "".join(run.text for run in line.runs).split() == ["G", "C"]

"""Unit tests for :mod:`songsheets.placement` (spec section 5, test table 12.2).

All widths are in millipoints. The 12 pt widths are Arial's: a space is 3336, a bold fine space
at s pt is 278 x s, and a spaced hyphen ` - ` is 10668. The lines are Lorem Ipsum.
"""

import pytest

from songsheets.placement import Gap, Widths, fill_gap

_FINE = ((2, 556), (4, 1112), (6, 1668), (8, 2224), (10, 2780))
"""Bold fine spaces at 2 to 10 pt, the same at every body size."""

_SPACE_AND_HYPHEN = {12: (3336, 10668), 14: (3892, 12446)}
"""Arial's space and spaced hyphen ` - ` at 12 pt and at 14 pt (large print)."""


def widths_at(size_pt: int) -> Widths:
    """Return the spacing widths of a ``size_pt`` sheet: 12 regular, 14 large print."""
    space, hyphen = _SPACE_AND_HYPHEN[size_pt]
    return Widths(space=space, fine=_FINE, hyphen=hyphen)


class TestGapWidth:
    """Tests of :meth:`songsheets.placement.Gap.width`."""

    @pytest.mark.parametrize(
        ("gap", "expected"),
        [
            (Gap(0, None), 0),
            (Gap(3, None), 10008),
            (Gap(1, 6), 5004),
            (Gap(2, 4), 7784),
        ],
    )
    def test_width(self, gap: Gap, expected: int) -> None:
        """When a gap is measured at 12 pt, width should add its spaces and its fine space.

        Function under test: :meth:`songsheets.placement.Gap.width`
        """
        # Arrange
        widths = widths_at(12)

        # Act
        actual = gap.width(widths)

        # Assert
        assert actual == expected

    def test_unknown_fine_size(self) -> None:
        """When a gap names a fine size that is not offered, width should say which sizes are.

        Function under test: :meth:`songsheets.placement.Gap.width`
        """
        # Arrange
        gap = Gap(1, 3)
        widths = widths_at(12)

        # Act
        with pytest.raises(ValueError, match="fine") as caught:
            gap.width(widths)

        # Assert
        assert str(caught.value) == "no fine space of 3 pt; available sizes: [2, 4, 6, 8, 10]"


class TestWidths:
    """Tests of :class:`songsheets.placement.Widths`."""

    @pytest.mark.parametrize(
        ("space", "fine", "hyphen", "message"),
        [
            pytest.param(0, _FINE, 10668, "space must be positive, got 0", id="zero space"),
            pytest.param(-1, _FINE, 10668, "space must be positive, got -1", id="negative space"),
            pytest.param(3336, _FINE, 0, "hyphen must be positive, got 0", id="zero hyphen"),
            pytest.param(
                3336, ((4, 0),), 10668, "fine width at 4 pt must be positive, got 0", id="zero fine"
            ),
            pytest.param(
                3336, ((0, 556),), 10668, "fine size 0 must be positive, got 0", id="zero size"
            ),
        ],
    )
    def test_rejects_non_positive(
        self, space: int, fine: tuple[tuple[float, int], ...], hyphen: int, message: str
    ) -> None:
        """When a width or fine size is not positive, Widths should refuse it by name.

        Function under test: :class:`songsheets.placement.Widths`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError, match="positive") as caught:
            Widths(space=space, fine=fine, hyphen=hyphen)

        # Assert
        assert str(caught.value) == message


class TestFillGap:
    """Tests of :func:`songsheets.placement.fill_gap`."""

    def test_tie_prefers_smaller_width(self) -> None:
        """When two gaps miss equally, fill_gap should pick the one with the smaller width.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        # Space 4000, one fine space of 2000, 3000 wanted. One space is 4000 (1000 over) and
        # is more than ALLOWANCE off, so fine is tried: 0 + fine is 2000 (1000 under), a tie
        # with one space on the miss; the smaller width, 2000, must win.
        widths = Widths(space=4000, fine=((2, 2000),), hyphen=10000)

        # Act
        actual = fill_gap(3000, widths)

        # Assert
        assert actual == Gap(0, 2)

    @pytest.mark.parametrize(
        ("wanted", "expected"),
        [
            pytest.param(0, Gap(0, None), id="position 0: no spaces"),
            pytest.param(10000, Gap(3, None), id="10.0 pt: 3 spaces, 10.01 pt"),
            pytest.param(5000, Gap(1, 6), id="5.0 pt: 1 space + 6 pt, 5.00 pt"),
            pytest.param(4000, Gap(1, None), id="4.0 pt: 1 space, 0.66 pt off"),
            pytest.param(5500, Gap(1, 8), id="5.5 pt: 1 space + 8 pt, not 2 spaces"),
            pytest.param(4136, Gap(1, None), id="4.136 pt: exactly 0.8 pt off, no fine"),
            pytest.param(4140, Gap(1, 2), id="4.14 pt: 0.804 pt off, 1 space + 2 pt"),
            pytest.param(5004, Gap(1, 6), id="5.004 pt: midway, the fine step decides"),
        ],
    )
    def test_first_chord(self, wanted: int, expected: Gap) -> None:
        """When a first chord's gap is filled at 12 pt, fill_gap should land closest.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        widths = widths_at(12)

        # Act
        actual = fill_gap(wanted, widths)

        # Assert
        assert actual == expected

    def test_midway_twice(self) -> None:
        """When the midway gap is filled twice, fill_gap should give the same gap both times.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        widths = widths_at(12)

        # Act
        first = fill_gap(5004, widths)
        second = fill_gap(5004, widths)

        # Assert
        assert first == second == Gap(1, 6)

    @pytest.mark.parametrize(
        ("wanted", "min_spaces", "expected"),
        [
            pytest.param(-5000, 1, Gap(1, None), id="past the syllable: the minimum"),
            pytest.param(1000, 2, Gap(2, None), id="short gap: the minimum, no fine space"),
            pytest.param(5000, 2, Gap(2, None), id="5.0 pt with two: the minimum"),
            pytest.param(5000, 1, Gap(1, 6), id="5.0 pt with one: 1 space + 6 pt"),
            pytest.param(8000, 2, Gap(2, 4), id="8.0 pt with two: 2 spaces + 4 pt"),
        ],
    )
    def test_min_spaces(self, wanted: int, min_spaces: int, expected: Gap) -> None:
        """When a minimum is given, fill_gap should never use fewer whole spaces.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        widths = widths_at(12)

        # Act
        actual = fill_gap(wanted, widths, min_spaces=min_spaces)

        # Assert
        assert actual == expected

    @pytest.mark.parametrize(
        ("size_pt", "wanted", "expected"),
        [
            pytest.param(12, 5500, Gap(1, 8), id="12 pt: 1 space + 8 pt"),
            pytest.param(14, 6417, Gap(1, 10), id="14 pt: 1 space + 10 pt"),
        ],
    )
    def test_large_print(self, size_pt: int, wanted: int, expected: Gap) -> None:
        """When the same gap is filled at 12 and 14 pt, fill_gap may pick another fine space.

        Function under test: :func:`songsheets.placement.fill_gap`
        """
        # Arrange
        widths = widths_at(size_pt)

        # Act
        actual = fill_gap(wanted, widths)

        # Assert
        assert actual == expected

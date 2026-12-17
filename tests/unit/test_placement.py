"""Unit tests for :mod:`songsheets.placement` (spec section 5, test table 12.2).

All widths are in millipoints. The 12 pt widths are Arial's: a space is 3336, a bold fine space
at s pt is 278 x s, and a spaced hyphen ` - ` is 10668. The lines are Lorem Ipsum.
"""

import re
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.placement import (
    ChordSpot,
    Gap,
    LineSpec,
    Widths,
    fill_gap,
    layout_chord_only,
    layout_line,
)
from songsheets.profile import ALLOWANCE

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

    @pytest.mark.parametrize(
        ("space", "fine", "hyphen", "message"),
        [
            pytest.param(
                3336,
                ((float("nan"), 1668),),
                10668,
                "fine size nan must be positive, got nan",
                id="nan size",
            ),
            pytest.param(
                3336.5,
                _FINE,
                10668,
                "space must be a whole number of millipoints, got 3336.5",
                id="float space",
            ),
            pytest.param(
                3336,
                _FINE,
                10668.0,
                "hyphen must be a whole number of millipoints, got 10668.0",
                id="float hyphen",
            ),
            pytest.param(
                3336,
                ((4, 1112.5),),
                10668,
                "fine width at 4 pt must be a whole number of millipoints, got 1112.5",
                id="float fine width",
            ),
            pytest.param(
                True,
                _FINE,
                10668,
                "space must be a whole number of millipoints, got True",
                id="bool space",
            ),
        ],
    )
    def test_rejects_bad_kinds(self, space: Any, fine: Any, hyphen: Any, message: str) -> None:
        """When a width is not a whole number or a fine size is NaN, Widths should refuse it.

        Function under test: :class:`songsheets.placement.Widths`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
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
            pytest.param(2000, Gap(0, 8), id="2.0 pt: no whole space, a fine space of 8 pt"),
            pytest.param(1000, Gap(0, 4), id="1.0 pt: no whole space, a fine space of 4 pt"),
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


ROOMY = 1_000_000
"""A column wide enough for any test line."""

FULL = 65_340
"""A column exactly as wide as `lorem ipsum` at 12 pt."""


def _at(size_pt: int, at_12pt: int) -> int:
    """Return a 12 pt width scaled to ``size_pt``, in whole millipoints."""
    return at_12pt * size_pt // 12


def _next_word(gap_wanted: int, *, column: int = ROOMY, size_pt: int = 12) -> LineSpec:
    """Return `lorem ipsum`, its second chord wanted ``gap_wanted`` after the first ends.

    At 12 pt `lorem` is 30000 wide, a space 3336 and `ipsum` 32004; `ipsum` starts at 33336.
    The first chord is on `lorem`, the second (9336 wide) on `ipsum`.
    """
    return LineSpec(
        lyric="lorem ipsum",
        chords=(
            ChordSpot(width=_at(size_pt, 33336 - gap_wanted), offset=0, word=0),
            ChordSpot(width=_at(size_pt, 9336), offset=_at(size_pt, 33336), word=1),
        ),
        word_starts=(0, 6),
        lyric_width=_at(size_pt, 65340),
        space_lyric=_at(size_pt, 3336),
        column=column,
    )


def _same_word(gap_wanted: int, *, column: int = ROOMY, size_pt: int = 12) -> LineSpec:
    """Return `lo[..]rem ipsum`, its second chord wanted ``gap_wanted`` after the first ends.

    Both chords are over `lorem`: the first on `lo`, the second (9336 wide) on `rem`, which
    starts at character 2 and, at 12 pt, 9336 from the line start.
    """
    return LineSpec(
        lyric="lorem ipsum",
        chords=(
            ChordSpot(width=_at(size_pt, 9336 - gap_wanted), offset=0, word=0),
            ChordSpot(width=_at(size_pt, 9336), offset=_at(size_pt, 9336), word=0, break_at=2),
        ),
        word_starts=(0, 6),
        lyric_width=_at(size_pt, 65340),
        space_lyric=_at(size_pt, 3336),
        column=column,
    )


def _two_words(chords: tuple[ChordSpot, ...], **overrides: Any) -> LineSpec:
    """Return `lorem ipsum` at 12 pt carrying ``chords``; ``overrides`` replace any other field."""
    fields: dict[str, Any] = {
        "lyric": "lorem ipsum",
        "chords": chords,
        "word_starts": (0, 6),
        "lyric_width": 65340,
        "space_lyric": 3336,
        "column": ROOMY,
    }
    return LineSpec(**{**fields, **overrides})


class TestLineSpec:
    """Tests of :class:`songsheets.placement.LineSpec`."""

    @pytest.mark.parametrize(
        ("space_lyric", "chords", "message"),
        [
            pytest.param(0, (), "space_lyric must be positive, got 0", id="zero space"),
            pytest.param(-3336, (), "space_lyric must be positive, got -3336", id="negative space"),
            pytest.param(
                3336,
                (ChordSpot(width=9336, offset=0, word=2),),
                "chord 1 word 2 is out of range for 2 words",
                id="word past the last",
            ),
            pytest.param(
                3336,
                (ChordSpot(width=9336, offset=0, word=0), ChordSpot(width=9336, offset=0, word=-1)),
                "chord 2 word -1 is out of range for 2 words",
                id="negative word",
            ),
            pytest.param(
                3336,
                (ChordSpot(width=9336, offset=0, word=0, break_at=12),),
                "chord 1 break_at 12 is outside the lyric of 11 characters",
                id="break past the lyric",
            ),
            pytest.param(
                3336,
                (ChordSpot(width=9336, offset=0, word=0, break_at=-1),),
                "chord 1 break_at -1 is outside the lyric of 11 characters",
                id="negative break",
            ),
            pytest.param(
                3336,
                (ChordSpot(width=9336, offset=33336, word=1, break_at=6),),
                "chord 1 break_at 6 is not inside word 1, which has its letters at 6 to 10",
                id="break at the word start",
            ),
            pytest.param(
                3336,
                (
                    ChordSpot(width=9336, offset=0, word=0, break_at=1),
                    ChordSpot(width=9336, offset=0, word=0, break_at=5),
                ),
                "chord 2 break_at 5 is not inside word 0, which has its letters at 0 to 4",
                id="break past the word end",
            ),
            pytest.param(
                3336,
                (
                    ChordSpot(width=9336, offset=0, word=0, break_at=3),
                    ChordSpot(width=9336, offset=0, word=0, break_at=2),
                ),
                "chord 2 sits over an earlier part of the lyric than chord 1",
                id="chords out of order",
            ),
            pytest.param(
                3336,
                (
                    ChordSpot(width=9336, offset=33336, word=1),
                    ChordSpot(width=9336, offset=0, word=0),
                ),
                "chord 2 sits over an earlier part of the lyric than chord 1",
                id="words out of order",
            ),
            pytest.param(
                3336,
                (
                    ChordSpot(width=9336, offset=0, word=None),
                    ChordSpot(width=9336, offset=0, word=0),
                ),
                "chord 2 sits over an earlier part of the lyric than chord 1",
                id="word after a chord past the words",
            ),
        ],
    )
    def test_rejects_bad_input(
        self, space_lyric: int, chords: tuple[ChordSpot, ...], message: str
    ) -> None:
        """When the space width or a chord's word or break is bad, LineSpec should refuse it.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        fields = {
            "lyric": "lorem ipsum",
            "chords": chords,
            "word_starts": (0, 6),
            "lyric_width": 65340,
            "space_lyric": space_lyric,
            "column": ROOMY,
        }

        # Act
        with pytest.raises(ValueError) as caught:
            LineSpec(**fields)  # type: ignore[arg-type]

        # Assert
        assert str(caught.value) == message

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            pytest.param("lead_in", 0, "lead_in must be positive, got 0", id="zero lead-in"),
            pytest.param("lead_in", -5, "lead_in must be positive, got -5", id="negative lead-in"),
            pytest.param(
                "trailing_run",
                (8004, 0),
                "trailing_run item 2 must be positive, got 0",
                id="zero run item",
            ),
            pytest.param(
                "trailing_run",
                (-8004,),
                "trailing_run item 1 must be positive, got -8004",
                id="negative run item",
            ),
        ],
    )
    def test_rejects_bad_lead_in_or_run(self, field: str, value: object, message: str) -> None:
        """When the lead-in or a trailing-run width is not positive, LineSpec should refuse it.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        fields: dict[str, object] = {
            "lyric": "lorem ipsum",
            "chords": (ChordSpot(width=9336, offset=0, word=0),),
            "word_starts": (0, 6),
            "lyric_width": 65340,
            "space_lyric": 3336,
            "column": ROOMY,
            field: value,
        }

        # Act
        with pytest.raises(ValueError) as caught:
            LineSpec(**fields)  # type: ignore[arg-type]

        # Assert
        assert str(caught.value) == message

    @pytest.mark.parametrize(
        ("word_starts", "message"),
        [
            pytest.param(
                (6, 0),
                "word_starts must ascend and start inside the lyric of 11 characters, got (6, 0)",
                id="descending",
            ),
            pytest.param(
                (0, 11),
                "word_starts must ascend and start inside the lyric of 11 characters, got (0, 11)",
                id="past the lyric",
            ),
            pytest.param(
                (0, 0),
                "word_starts must ascend and start inside the lyric of 11 characters, got (0, 0)",
                id="repeated",
            ),
        ],
    )
    def test_rejects_bad_word_starts(self, word_starts: tuple[int, ...], message: str) -> None:
        """When word_starts does not ascend inside the lyric, LineSpec should refuse it.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
            _two_words((), word_starts=word_starts)

        # Assert
        assert str(caught.value) == message

    def test_accepts_chord_after_the_words(self) -> None:
        """When a chord has no word and no break, LineSpec should accept it.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        chords = (ChordSpot(width=9336, offset=68676, word=None),)

        # Act
        spec = _two_words(chords)

        # Assert
        assert spec.chords == chords

    def test_rejects_break_on_a_chord_after_the_words(self) -> None:
        """When a chord past the words carries break_at, LineSpec should refuse it.

        Spec section 5 rule 3 step 3 puts a break only inside a word, so a chord with no word
        has no syllable break to give.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        chords = (
            ChordSpot(width=9336, offset=0, word=0),
            ChordSpot(width=9336, offset=12000, word=None, break_at=2),
            ChordSpot(width=9336, offset=18000, word=0, break_at=3),
        )

        # Act
        with pytest.raises(ValueError) as caught:
            _two_words(chords)

        # Assert
        assert str(caught.value) == "chord 2 has no word, so it cannot carry break_at 2"

    @pytest.mark.parametrize(
        ("lyric", "word_starts", "expected"),
        [
            pytest.param("lorem ipsum", (0,), (0, 6), id="word left out"),
            pytest.param("lorem ipsum", (0, 3), (0, 6), id="start inside a word"),
            pytest.param("lorem ipsum", (0, 5), (0, 6), id="start on the space"),
            pytest.param("lorem ipsum dolor", (0, 6), (0, 6, 12), id="last word left out"),
            pytest.param("lorem ipsum", (6,), (0, 6), id="first word left out"),
        ],
    )
    def test_rejects_starts_that_miss_a_word(
        self, lyric: str, word_starts: tuple[int, ...], expected: tuple[int, ...]
    ) -> None:
        """When word_starts are not the starts of the lyric's words, LineSpec should refuse.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
            _two_words((), lyric=lyric, word_starts=word_starts)

        # Assert
        assert str(caught.value) == (
            f"word_starts must be the start of each word of the lyric, {expected},"
            f" got {word_starts}"
        )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            pytest.param("space_lyric", 3336.5, id="float space"),
            pytest.param("lyric_width", 65340.0, id="float lyric width"),
            pytest.param("column", 78000.5, id="float column"),
            pytest.param("lead_in", 31673.5, id="float lead-in"),
            pytest.param("trailing_run", (8004, 8004.5), id="float run item"),
        ],
    )
    def test_rejects_non_integer_widths(self, field: str, value: object) -> None:
        """When a width is not a whole number of millipoints, LineSpec should refuse it.

        Function under test: :class:`songsheets.placement.LineSpec`
        """
        # Arrange
        chords = (ChordSpot(width=9336, offset=0, word=0),)

        # Act
        with pytest.raises(ValueError) as caught:
            _two_words(chords, **{field: value})

        # Assert
        assert "must be a whole number of millipoints" in str(caught.value)


class TestChordSpot:
    """Tests of :class:`songsheets.placement.ChordSpot`."""

    @pytest.mark.parametrize(
        ("width", "offset", "message"),
        [
            pytest.param(0, 0, "width must be positive, got 0", id="zero width"),
            pytest.param(-5, 0, "width must be positive, got -5", id="negative width"),
            pytest.param(9336, -1, "offset must not be negative, got -1", id="negative offset"),
        ],
    )
    def test_rejects_bad_input(self, width: int, offset: int, message: str) -> None:
        """When a chord's width is not positive or its offset is negative, ChordSpot should refuse.

        Function under test: :class:`songsheets.placement.ChordSpot`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
            ChordSpot(width=width, offset=offset, word=0)

        # Assert
        assert str(caught.value) == message

    @pytest.mark.parametrize(
        ("width", "offset", "message"),
        [
            pytest.param(
                1.5, 0, "width must be a whole number of millipoints, got 1.5", id="float width"
            ),
            pytest.param(
                9336,
                0.25,
                "offset must be a whole number of millipoints, got 0.25",
                id="float offset",
            ),
        ],
    )
    def test_rejects_non_integer_input(self, width: Any, offset: Any, message: str) -> None:
        """When a chord's width or offset is not a whole number, ChordSpot should refuse it.

        Function under test: :class:`songsheets.placement.ChordSpot`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
            ChordSpot(width=width, offset=offset, word=0)

        # Assert
        assert str(caught.value) == message

    def test_accepts_offset_zero(self) -> None:
        """When a chord sits over the very start of the line, ChordSpot should accept offset 0.

        Function under test: :class:`songsheets.placement.ChordSpot`
        """
        # Arrange
        # (nothing to set up)

        # Act
        spot = ChordSpot(width=1, offset=0, word=0)

        # Assert
        assert spot.offset == 0


class TestLayoutLine:
    """Tests of :func:`songsheets.placement.layout_line`."""

    def test_first_chord_at_start(self) -> None:
        """When the only chord is on the first letter, layout_line should put no space before it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words((ChordSpot(width=9336, offset=0, word=0),))

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.chords[0].gap == Gap(0, None)
        assert layout.chords[0].position == 0

    @pytest.mark.parametrize(
        ("gap_wanted", "column", "lyric", "gap", "miss"),
        [
            pytest.param(5000, ROOMY, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt, room"),
            pytest.param(5000, FULL, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt, full line"),
            pytest.param(500, ROOMY, "lorem  ipsum", Gap(1, None), -500, id="0.5 pt: spread 1"),
            pytest.param(1000, ROOMY, "lorem  ipsum", Gap(1, 4), 112, id="1.0 pt: spread + 4 pt"),
            pytest.param(-5000, ROOMY, "lorem    ipsum", Gap(1, 6), -4, id="-5.0 pt: spread 3"),
            pytest.param(8000, ROOMY, "lorem ipsum", Gap(2, 4), -216, id="8.0 pt: uncrowded"),
        ],
    )
    def test_next_word(self, gap_wanted: int, column: int, lyric: str, gap: Gap, miss: int) -> None:
        """When the second chord is on the next word, layout_line should spread only if needed.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(gap_wanted, column=column)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[1].gap == gap
        assert layout.chords[1].miss == miss
        assert layout.reports == ()

    def test_next_word_full_line(self) -> None:
        """When a spread would not fit the column, layout_line should tighten and report.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=FULL)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert layout.chords[1].gap == Gap(1, None)
        assert layout.chords[1].miss == 2836
        assert layout.reports == ('Chord 2 on "lorem ipsum" sits 2.84 pt past its syllable',)

    @given(gap_wanted=st.integers(min_value=-20_000, max_value=2_500))
    def test_after_any_spread(self, gap_wanted: int) -> None:
        """When a gap from -20 to 2.5 pt is spread, layout_line should add the fewest spaces.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # (the drawn gap_wanted is the Arrange)
        spec = _next_word(gap_wanted)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        # The first chord ends at 33336 - gap_wanted; `ipsum` starts at 33336 plus the spread.
        added = layout.lyric.count(" ") - 1
        second = layout.chords[1]
        assert second.gap.spaces == 1
        assert abs(second.miss) <= ALLOWANCE
        assert 33336 - gap_wanted + 3336 - (33336 + added * 3336) <= ALLOWANCE
        assert added == 0 or 33336 - gap_wanted + 3336 - (33336 + (added - 1) * 3336) > ALLOWANCE

    @pytest.mark.parametrize(
        ("gap_wanted", "lyric", "gap", "miss"),
        [
            pytest.param(5000, "lorem ipsum", Gap(1, 6), 4, id="5.0 pt: tighten, 5.00 pt"),
            pytest.param(3500, "lorem ipsum", Gap(1, None), -164, id="3.5 pt: 1 space"),
            pytest.param(4000, "lorem ipsum", Gap(1, None), -664, id="4.0 pt: 1 space"),
            pytest.param(2000, "lo - rem ipsum", Gap(4, None), 676, id="2.0 pt: hyphen"),
            pytest.param(
                2536, "lorem ipsum", Gap(1, None), 800, id="2.536 pt: 0.8 pt past, no hyphen"
            ),
            pytest.param(-9000, "lo -  rem ipsum", Gap(1, 6), 0, id="-9.0 pt: padded hyphen"),
            pytest.param(-12000, "lo  -  rem ipsum", Gap(1, 8), 220, id="-12.0 pt: padded both"),
        ],
    )
    def test_same_word(self, gap_wanted: int, lyric: str, gap: Gap, miss: int) -> None:
        """When both chords are inside one word, layout_line should hyphenate only as last resort.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _same_word(gap_wanted)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[0].miss == 0
        assert layout.chords[1].gap == gap
        assert layout.chords[1].miss == miss
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("gap_wanted", "past"),
        [
            pytest.param(2000, "1.34", id="2.0 pt"),
            pytest.param(-9000, "12.34", id="-9.0 pt"),
            pytest.param(2001, "1.34", id="2.001 pt: 1.335 pt past rounds up"),
        ],
    )
    def test_same_word_full_line(self, gap_wanted: int, past: str) -> None:
        """When a hyphen would not fit the column, layout_line should use one space and report.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _same_word(gap_wanted, column=FULL)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert layout.chords[1].gap == Gap(1, None)
        assert layout.reports == (f'Chord 2 on "lorem ipsum" sits {past} pt past its syllable',)

    def test_letter_and_number_chords(self) -> None:
        """When the same word has wide or narrow chords, layout_line should decide hyphens apart.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        letter_chart = _same_word(2000)
        numbers_chart = _same_word(4000)

        # Act
        letters = layout_line(letter_chart, widths_at(12))
        numbers = layout_line(numbers_chart, widths_at(12))

        # Assert
        assert letters.lyric == "lo - rem ipsum"
        assert numbers.lyric == "lorem ipsum"

    def test_packed_chart_line(self) -> None:
        """When `Fmaj7` is too wide to end before the next word, layout_line should spread.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=32345, offset=9336, word=0, break_at=2),
                ChordSpot(width=13673, offset=36672, word=1),
            ),
            lyric="lorem, ipsum",
            word_starts=(0, 7),
            lyric_width=68676,
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem,    ipsum"
        assert layout.chords[1].gap == Gap(1, 4)
        assert layout.chords[1].miss == 121
        assert layout.reports == ()
        assert layout.width == 78684

    def test_room_with_every_spread(self) -> None:
        """When each spread fits alone but not both, layout_line should use neither.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=32836, offset=0, word=0),
                ChordSpot(width=35340, offset=33336, word=1),
                ChordSpot(width=9336, offset=68676, word=2),
            ),
            lyric="lorem ipsum dolor",
            word_starts=(0, 6, 12),
            lyric_width=95352,
            column=100_000,
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem ipsum dolor"
        assert layout.reports == (
            'Chord 2 on "lorem ipsum ..." sits 2.84 pt past its syllable',
            'Chord 3 on "lorem ipsum ..." sits 6.17 pt past its syllable',
        )

    @pytest.mark.parametrize(
        ("spec", "lyric", "positions"),
        [
            pytest.param(
                LineSpec(
                    lyric="lorem ipsum dolor",
                    chords=(
                        ChordSpot(width=32836, offset=0, word=0),
                        ChordSpot(width=35340, offset=33336, word=1),
                        ChordSpot(width=9336, offset=68676, word=2),
                    ),
                    word_starts=(0, 6, 12),
                    lyric_width=95352,
                    space_lyric=3336,
                    column=ROOMY,
                ),
                "lorem  ipsum  dolor",
                (0, 36172, 74848),
                id="two spreads",
            ),
            pytest.param(
                LineSpec(
                    lyric="lorem ipsum",
                    chords=(
                        ChordSpot(width=9000, offset=0, word=0),
                        ChordSpot(width=12000, offset=9336, word=0, break_at=2),
                        ChordSpot(width=9336, offset=20000, word=0, break_at=4),
                    ),
                    word_starts=(0, 6),
                    lyric_width=65340,
                    space_lyric=3336,
                    column=ROOMY,
                ),
                "lo - re - m ipsum",
                (0, 20120, 42128),
                id="two hyphens",
            ),
        ],
    )
    def test_two_fixes(self, spec: LineSpec, lyric: str, positions: tuple[int, ...]) -> None:
        """When two chords on one line are crowded, layout_line should keep both fixes.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == lyric
        assert tuple(placed.position for placed in layout.chords) == positions
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("column", "has_room", "lyric"),
        [
            pytest.param(FULL, True, "lorem  ipsum", id="forced room on a full line"),
            pytest.param(ROOMY, False, "lorem ipsum", id="forced no room on a roomy line"),
        ],
    )
    def test_has_room(self, column: int, has_room: bool, lyric: str) -> None:
        """When the caller decides the room, layout_line should follow it, not the column.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=column)

        # Act
        layout = layout_line(spec, widths_at(12), has_room=has_room)

        # Assert
        assert layout.lyric == lyric

    @given(
        steps=st.lists(
            st.tuples(st.integers(0, 50_000), st.integers(1_000, 40_000)), min_size=1, max_size=8
        )
    )
    def test_any_uncrowded_layout(self, steps: list[tuple[int, int]]) -> None:
        """When no chord is crowded, layout_line should place each one two spaces or more apart.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # The drawn steps are the Arrange: each chord starts room for two spaces after the last.
        chords: list[ChordSpot] = []
        offset = 0
        for index, (extra, width) in enumerate(steps):
            if index == 0:
                offset = extra
            else:
                offset += chords[-1].width + ALLOWANCE + 2 * 3336 + extra
            chords.append(ChordSpot(width=width, offset=offset, word=index))
        spec = LineSpec(
            lyric=" ".join(["lorem"] * len(steps)),
            chords=tuple(chords),
            word_starts=tuple(6 * index for index in range(len(steps))),
            lyric_width=offset + 30000,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        positions = [placed.position for placed in layout.chords]
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert positions == sorted(set(positions))
        assert all(placed.gap.spaces >= 2 for placed in layout.chords[1:])
        assert layout.lyric == spec.lyric
        assert layout.reports == ()

    @given(
        spots=st.lists(
            st.tuples(st.integers(0, 3), st.integers(0, 4), st.integers(1_000, 40_000)),
            min_size=1,
            max_size=8,
            unique_by=lambda spot: spot[:2],
        )
    )
    def test_any_line(self, spots: list[tuple[int, int, int]]) -> None:
        """When any line has room, layout_line should keep chords a space apart and words whole.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # The drawn spots are the Arrange: four words of five letters, each letter 6000 wide,
        # with chords on any letters.
        chords = tuple(
            ChordSpot(
                width=width,
                offset=word * 33336 + letter * 6000,
                word=word,
                break_at=word * 6 + letter if letter else None,
            )
            for word, letter, width in sorted(spots)
        )
        spec = LineSpec(
            lyric="lorem lorem lorem lorem",
            chords=chords,
            word_starts=(0, 6, 12, 18),
            lyric_width=130008,
            space_lyric=3336,
            column=ROOMY,
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        ends = [
            placed.position + chord.width
            for chord, placed in zip(chords, layout.chords, strict=True)
        ]
        starts = [placed.position for placed in layout.chords[1:]]
        assert all(start >= end + 3336 for end, start in zip(ends, starts, strict=False))
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert layout.reports == ()
        assert " ".join(re.sub(r" *- *", "", layout.lyric).split()) == spec.lyric

    def test_short_of_the_syllable(self) -> None:
        """When the closest gap lands more than 0.8 pt short, layout_line should say short of.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # Space 4000, one fine space of 2000: 3000 wanted ties at 1000 over and 1000 under, and
        # the smaller width wins, so the chord lands 1000 short.
        widths = Widths(space=4000, fine=((2, 2000),), hyphen=10000)
        spec = _two_words((ChordSpot(width=9336, offset=3000, word=0),))

        # Act
        layout = layout_line(spec, widths)

        # Assert
        assert layout.chords[0].miss == -1000
        assert layout.reports == ('Chord 1 on "lorem ipsum" sits 1.00 pt short of its syllable',)

    def test_past_the_words(self) -> None:
        """When a chord is 3 spaces past the words, layout_line should keep that distance.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=9336, offset=33336, word=1),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert abs(layout.chords[1].position - (65340 + 3 * 3336)) <= ALLOWANCE
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("line", "gap_wanted"),
        [
            *[pytest.param(_next_word, g, id=f"next word {g}") for g in (5000, 500, 1000, -5000)],
            *[pytest.param(_same_word, g, id=f"same word {g}") for g in (5000, 3500, 2000, -9000)],
        ],
    )
    def test_large_print(self, line: Callable[..., LineSpec], gap_wanted: int) -> None:
        """When a 12 pt row's line is laid out at 14 pt, layout_line should keep every chord close.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = line(gap_wanted, size_pt=14)

        # Act
        layout = layout_line(spec, widths_at(14))

        # Assert
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords)
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("size_pt", "lyric", "reported"),
        [
            pytest.param(12, "lorem  ipsum", False, id="12 pt keeps its spread"),
            pytest.param(14, "lorem ipsum", True, id="14 pt is tightened"),
        ],
    )
    def test_spread_that_fits_only_at_12pt(self, size_pt: int, lyric: str, reported: bool) -> None:
        """When a spread fits the column at 12 pt but not 14 pt, layout_line should tighten at 14.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=78_000, size_pt=size_pt)

        # Act
        layout = layout_line(spec, widths_at(size_pt))

        # Assert
        assert layout.lyric == lyric
        assert layout.chords[1].gap.spaces == 1
        assert bool(layout.reports) is reported
        assert layout.width <= 78_000

    @pytest.mark.parametrize(
        ("lead_in", "first_chord", "indent", "gap"),
        [
            pytest.param(
                31673,
                ChordSpot(width=8664, offset=37344, word=1),
                2,
                Gap(3, 8),
                id="no chord on Lorem",
            ),
            pytest.param(
                31673, ChordSpot(width=8664, offset=0, word=0), 12, Gap(2, 6), id="D on Lorem"
            ),
            pytest.param(
                40000,
                ChordSpot(width=8664, offset=37344, word=1),
                2,
                Gap(1, None),
                id="wide lead-in, chord on ipsum",
            ),
        ],
    )
    def test_lead_in(self, lead_in: int, first_chord: ChordSpot, indent: int, gap: Gap) -> None:
        """When a line has a lead-in chord, layout_line should indent the lyric to clear it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words((first_chord,), lyric="Lorem ipsum", lyric_width=69348, lead_in=lead_in)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.indent == indent
        assert layout.lyric == " " * indent + "Lorem ipsum"
        assert layout.chords[0].gap == gap
        assert abs(layout.chords[0].miss) <= ALLOWANCE
        assert layout.reports == ()

    def test_miss_is_measured_after_a_later_insert(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When a later fix moves an earlier chord's syllable, layout_line should still report it.

        LineSpec refuses chords out of lyric order, so the validation is switched off to reach
        the final measuring pass: the third chord, over the first word after a chord over the
        second, gets a spread that moves the first chord's syllable. Chord 2's made-up offset
        is short of its syllable too, so it is reported as well.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        monkeypatch.setattr(LineSpec, "__post_init__", lambda self: None)
        spec = _two_words(
            (
                ChordSpot(width=9336, offset=0, word=0),
                ChordSpot(width=9336, offset=12000, word=1, break_at=8),
                ChordSpot(width=9336, offset=18000, word=0, break_at=3),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "  lorem ipsum"
        assert layout.chords[0].miss == -6672
        assert layout.reports == (
            'Chord 1 on "lorem ipsum" sits 6.67 pt short of its syllable',
            'Chord 2 on "lorem ipsum" sits 6.00 pt short of its syllable',
        )

    def test_lead_in_with_a_wider_lyric_space(self) -> None:
        """When the lyric space differs from the chord space, layout_line should search a period.

        The indent that fits is found only past the point where the clamps stop binding, in the
        extra period of ``widths.space`` indents.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (ChordSpot(width=8664, offset=0, word=0),), space_lyric=3599, lead_in=22934
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.indent == 9
        assert abs(layout.chords[0].miss) <= ALLOWANCE
        assert layout.reports == ()

    def test_lead_in_without_a_fitting_indent(self) -> None:
        """When no indent lets the first chord follow the lead-in, layout_line should refuse.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # Space 4000 and no fine spaces: the gap wanted is 3000 mod 4000 for every indent, so
        # the closest gap is always 1000 away, outside the allowance of 800.
        widths = Widths(space=4000, fine=(), hyphen=10000)
        spec = _two_words(
            (ChordSpot(width=9336, offset=0, word=0),), space_lyric=4000, lead_in=1000
        )
        expected = (
            f"no lyric indent lets chord 1 sit within {ALLOWANCE} of its syllable after the"
            " lead-in chord"
        )

        # Act
        with pytest.raises(ValueError) as caught:
            layout_line(spec, widths)

        # Assert
        assert str(caught.value) == expected

    def test_after_a_chord_past_the_last_letter(self) -> None:
        """When the chord on the last word runs past it, layout_line should follow by two spaces.

        Rules document 2.3, chord line item 5: a chord after the last word goes two spaces
        after the chord before it, even when that chord ends past the last letter.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=25000, offset=42672, word=1, break_at=8),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        first, second = layout.chords
        assert second.gap == Gap(2, None)
        assert second.position == first.position + 25000 + 2 * 3336
        assert layout.reports == ()

    def test_after_a_chord_ending_at_the_last_letter(self) -> None:
        """When the last word's chord ends at its last letter, layout_line should use rule 2.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # The first chord sits 13 spaces in (43368) and is 21972 wide, so it ends at 65340.
        spec = _two_words(
            (
                ChordSpot(width=21972, offset=42672, word=1, break_at=8),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        first, second = layout.chords
        assert first.position + 21972 == 65340
        assert second.gap == Gap(3, None)
        assert layout.reports == ()

    def test_after_a_chord_over_an_earlier_word_running_past_the_words(self) -> None:
        """When an earlier word's chord runs past the words, layout_line should keep two spaces.

        The first chord after the last word goes two spaces after the chord before it, whichever
        word that chord is over (rules document 2.3, chord line item 5).

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=70000, offset=0, word=0),
                ChordSpot(width=9336, offset=65340 + 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        second = layout.chords[1]
        assert second.gap == Gap(2, None)
        assert second.position == 70000 + 2 * 3336
        assert layout.reports == ()

    def test_after_a_lead_in_chord(self) -> None:
        """When a chord past the words follows a lead-in chord, layout_line should keep two spaces.

        The lead-in chord is the chord before it, so the rule of 2.3 chord line item 5 holds.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words((ChordSpot(width=9336, offset=65340 + 3336, word=None),), lead_in=80000)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        only = layout.chords[0]
        assert only.gap == Gap(2, None)
        assert only.position == 80000 + 2 * 3336

    def test_a_run_after_the_words_is_one_space_apart(self) -> None:
        """When crowded chords follow the words, layout_line should space them two, then one.

        The first goes two spaces after the chord over the last word (rules document 2.3, chord
        line item 5); the next is in a run, one space after it (2.4, item 3).

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=25000, offset=42672, word=1, break_at=8),
                ChordSpot(width=9336, offset=65340 + 3336, word=None),
                ChordSpot(width=9336, offset=65340 + 2 * 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        first, second, third = layout.chords
        assert (second.gap, third.gap) == (Gap(2, None), Gap(1, None))
        assert second.position == first.position + 25000 + 2 * 3336
        assert third.position == second.position + 9336 + 3336
        assert layout.reports == ()

    @pytest.mark.parametrize(
        ("second_width", "gap", "position"),
        [
            pytest.param(9336, Gap(10, None), 78868, id="keeps its distance"),
            pytest.param(35000, Gap(2, 4), 78956, id="two spaces and a fine space after"),
            pytest.param(40000, Gap(2, None), 82844, id="two spaces after"),
            pytest.param(31000, Gap(3, 6), 78848, id="ends before the last letter"),
        ],
    )
    def test_past_the_words_after_a_spread(
        self, second_width: int, gap: Gap, position: int
    ) -> None:
        """When a spread comes before a chord past the words, layout_line should move that chord.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=32836, offset=0, word=0),
                ChordSpot(width=second_width, offset=33336, word=1),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem  ipsum"
        assert layout.chords[2].gap == gap
        assert layout.chords[2].position == position

    def test_trailing_run(self) -> None:
        """When chords follow the words one space apart, layout_line should keep them so.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=8664, offset=0, word=0),
                ChordSpot(width=8664, offset=65340 + 3336, word=None),
            ),
            trailing_run=(8004, 3360, 8664),
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.run_gaps == (Gap(1, None), Gap(1, None), Gap(1, None))
        assert layout.width == layout.chords[1].position + 8664 + 3 * 3336 + 8004 + 3360 + 8664

    def test_trailing_run_without_chords(self) -> None:
        """When a line has a trailing run but no chord to head it, layout_line should refuse it.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words((), trailing_run=(8004,))
        expected = "a trailing run follows the line's last chord, and this line has none"

        # Act
        with pytest.raises(ValueError) as caught:
            layout_line(spec, widths_at(12))

        # Assert
        assert str(caught.value) == expected

    def test_two_chords_on_one_syllable(self) -> None:
        """When two chords sit on one syllable, layout_line should hyphenate nothing and report.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # `lo[A][E]rem`: the second chord cannot sit on the syllable the first one is on, and a
        # spaced hyphen there would move the first chord off it, so only a report can be honest.
        spec = _two_words(
            (
                ChordSpot(width=9336, offset=9336, word=0, break_at=2),
                ChordSpot(width=9336, offset=9336, word=0, break_at=2),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert abs(layout.chords[0].miss) <= ALLOWANCE
        assert layout.chords[1].miss == 13344
        assert layout.reports == ('Chord 2 on "lorem ipsum" sits 13.34 pt past its syllable',)

    def test_two_chords_on_one_word_start(self) -> None:
        """When two chords sit on a word's first letter, layout_line should leave the word whole.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=9336, offset=0, word=0),
                ChordSpot(width=9336, offset=0, word=0),
            )
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "lorem ipsum"
        assert len(layout.reports) == 1
        assert layout.reports[0].startswith("Chord 2 ")

    @pytest.mark.parametrize(
        ("column", "lyric", "reported"),
        [
            pytest.param(68676, "lorem  ipsum", False, id="column exactly the spread width"),
            pytest.param(68675, "lorem ipsum", True, id="column one under the spread width"),
        ],
    )
    def test_room_boundary(self, column: int, lyric: str, reported: bool) -> None:
        """When the column is at or just under the spread line's width, layout_line should cut.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _next_word(500, column=column)

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == lyric
        assert bool(layout.reports) is reported

    @pytest.mark.parametrize(
        ("column", "lyric"),
        [
            pytest.param(88_844, "lorem  ipsum", id="column exactly as wide as the spread line"),
            pytest.param(88_843, "lorem ipsum", id="column one under it"),
        ],
    )
    def test_room_boundary_counts_the_trailing_run(self, column: int, lyric: str) -> None:
        """When a trailing run makes the line wider, layout_line should count it against the column.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        base = _next_word(500)
        spec = LineSpec(
            lyric=base.lyric,
            chords=base.chords,
            word_starts=base.word_starts,
            lyric_width=base.lyric_width,
            space_lyric=base.space_lyric,
            column=column,
            trailing_run=(40000,),
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == lyric

    def test_lead_in_with_later_chords(self) -> None:
        """When a lead-in line has later chords, layout_line should place each one.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (
                ChordSpot(width=8664, offset=33336, word=1),
                ChordSpot(width=9336, offset=65340 + 3 * 3336, word=None),
            ),
            lyric="Lorem ipsum",
            lyric_width=69348,
            lead_in=50000,
        )

        # Act
        layout = layout_line(spec, widths_at(12))

        # Assert
        assert layout.lyric == "  Lorem     ipsum"
        assert layout.chords[0].position == 50000 + layout.chords[0].gap.width(widths_at(12))
        assert layout.chords[1].position > layout.chords[0].position + 8664
        assert all(abs(placed.miss) <= ALLOWANCE for placed in layout.chords[:1])
        assert layout.reports == ()

    def test_lead_in_without_room(self) -> None:
        """When a lead-in line may not spread, layout_line should indent but not spread.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        spec = _two_words(
            (ChordSpot(width=8664, offset=33336, word=1),),
            lyric="Lorem ipsum",
            lyric_width=69348,
            lead_in=50000,
        )

        # Act
        layout = layout_line(spec, widths_at(12), has_room=False)

        # Assert
        assert layout.lyric == "  Lorem ipsum"
        assert layout.chords[0].position == 50000 + layout.chords[0].gap.width(widths_at(12))
        assert len(layout.reports) == 1
        assert layout.reports[0].startswith("Chord 1 ")

    def test_report_numbers_ignore_the_lead_in_chord(self) -> None:
        """When a lead-in line reports a chord, layout_line should count from the first chord.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # The lead-in chord is not one of `spec.chords`, so the reported number is the position
        # among `spec.chords`.
        spec = _two_words(
            (ChordSpot(width=8664, offset=33336, word=1),),
            lyric="Lorem ipsum",
            lyric_width=69348,
            lead_in=50000,
        )

        # Act
        layout = layout_line(spec, widths_at(12), has_room=False)

        # Assert
        assert layout.reports[0].startswith("Chord 1 on ")

    @given(
        spots=st.lists(
            st.tuples(st.integers(0, 3), st.integers(0, 4), st.integers(1_000, 40_000)),
            min_size=1,
            max_size=8,
        ),
        column=st.integers(20_000, 200_000),
        has_room=st.sampled_from([None, True, False]),
    )
    def test_every_chord_is_close_or_reported(
        self, spots: list[tuple[int, int, int]], column: int, has_room: bool | None
    ) -> None:
        """When any line is laid out in any column, layout_line should place or report each chord.

        Function under test: :func:`songsheets.placement.layout_line`
        """
        # Arrange
        # Four words of five letters, a letter 6000 wide, a space 3336, a hyphen 3996, so the
        # spaced hyphen is 10668. The drawn spots, repeats included, put chords on any letters.
        letter_width = {" ": 3336, "-": 3996}
        chords = tuple(
            ChordSpot(
                width=width,
                offset=word * 33336 + letter * 6000,
                word=word,
                break_at=word * 6 + letter if letter else None,
            )
            for word, letter, width in sorted(spots, key=lambda spot: spot[:2])
        )
        spec = LineSpec(
            lyric="lorem lorem lorem lorem",
            chords=chords,
            word_starts=(0, 6, 12, 18),
            lyric_width=130008,
            space_lyric=3336,
            column=column,
        )

        # Act
        layout = layout_line(spec, widths_at(12), has_room=has_room)

        # Assert
        printed = layout.lyric
        letter_places = [index for index, char in enumerate(printed) if char not in " -"]
        original_letters = [index for index, char in enumerate(spec.lyric) if char != " "]
        reported = {int(re.match(r"Chord (\d+) ", text).group(1)) for text in layout.reports}  # type: ignore[union-attr]
        for number, (chord, placed) in enumerate(zip(chords, layout.chords, strict=True), start=1):
            syllable_letter = original_letters.index(
                chord.break_at if chord.break_at is not None else spec.word_starts[chord.word or 0]
            )
            before = printed[: letter_places[syllable_letter]]
            syllable = sum(letter_width.get(char, 6000) for char in before)
            assert placed.position - syllable == placed.miss
            assert (abs(placed.miss) > ALLOWANCE) == (number in reported)


class TestLayoutChordOnly:
    """Tests of :func:`songsheets.placement.layout_chord_only`."""

    def test_one_space_apart(self) -> None:
        """When `A E | D` is laid out, layout_chord_only should put one body space between each.

        Function under test: :func:`songsheets.placement.layout_chord_only`
        """
        # Arrange
        widths = widths_at(12)

        # Act
        gaps = layout_chord_only((8664, 8004, 3360, 8664))

        # Assert
        assert gaps == (Gap(0, None), Gap(1, None), Gap(1, None), Gap(1, None))
        assert [gap.width(widths) for gap in gaps[1:]] == [3336, 3336, 3336]

    def test_no_chords(self) -> None:
        """When a line has no chords, layout_chord_only should return no gaps.

        Function under test: :func:`songsheets.placement.layout_chord_only`
        """
        # Arrange
        # (nothing to set up)

        # Act
        gaps = layout_chord_only(())

        # Assert
        assert gaps == ()

    @pytest.mark.parametrize(
        ("chord_widths", "message"),
        [
            pytest.param((0,), "chord_widths item 1 must be positive, got 0", id="zero"),
            pytest.param(
                (8664, -3360), "chord_widths item 2 must be positive, got -3360", id="negative"
            ),
        ],
    )
    def test_rejects_non_positive_width(self, chord_widths: tuple[int, ...], message: str) -> None:
        """When a chord width is not positive, layout_chord_only should refuse it.

        Function under test: :func:`songsheets.placement.layout_chord_only`
        """
        # Arrange
        # (the parameters are the Arrange)

        # Act
        with pytest.raises(ValueError) as caught:
            layout_chord_only(chord_widths)

        # Assert
        assert str(caught.value) == message

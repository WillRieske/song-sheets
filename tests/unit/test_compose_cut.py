"""Unit tests for :mod:`songsheets.compose.cut`."""

import pytest

from songsheets.compose.cut import capital_at, cut_rank, ends_punctuated

EN_DASH = chr(0x2013)
EM_DASH = chr(0x2014)
CLOSE_SINGLE = chr(0x2019)
CLOSE_DOUBLE = chr(0x201D)
OPEN_DOUBLE = chr(0x201C)


class TestEndsPunctuated:
    """Tests of :func:`songsheets.compose.cut.ends_punctuated`."""

    @pytest.mark.parametrize("mark", [",", ";", ":", ".", "!", "?", EN_DASH, EM_DASH])
    def test_each_mark_counts(self, mark: str) -> None:
        """When text ends in a cut mark, ends_punctuated should return True.

        Function under test: ends_punctuated
        """
        # Arrange
        text = f"lorem ipsum{mark}"

        # Act
        result = ends_punctuated(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize("quotes", ['"', "'", CLOSE_SINGLE, CLOSE_DOUBLE, '"' + CLOSE_DOUBLE])
    def test_closing_quotes_are_looked_past(self, quotes: str) -> None:
        """When closing quotes follow the mark, ends_punctuated should return True.

        Function under test: ends_punctuated
        """
        # Arrange
        text = f"lorem ipsum,{quotes}"

        # Act
        result = ends_punctuated(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize("text", ["lorem ipsum", ""])
    def test_a_word_or_nothing_does_not_count(self, text: str) -> None:
        """When text ends in a word or is empty, ends_punctuated should return False.

        Function under test: ends_punctuated
        """
        # Arrange / Act
        result = ends_punctuated(text)

        # Assert
        assert result is False


class TestCutRank:
    """Tests of :func:`songsheets.compose.cut.cut_rank`."""

    def test_punctuated_long_enough_beats_even(self) -> None:
        """When a cut follows punctuation with long halves, cut_rank should rank it first.

        Function under test: cut_rank
        """
        # Arrange / Act
        punctuated = cut_rank(40, 60, 100, True)
        even = cut_rank(50, 50, 100, False)

        # Assert
        assert punctuated < even

    def test_punctuated_but_short_loses_to_even(self) -> None:
        """When a punctuated cut leaves a short half, cut_rank should rank by evenness.

        Function under test: cut_rank
        """
        # Arrange / Act
        short = cut_rank(30, 70, 100, True)
        even = cut_rank(45, 55, 100, False)

        # Assert
        assert even < short

    def test_exactly_the_shortest_share_is_long_enough(self) -> None:
        """When the shorter half is exactly 35 percent, cut_rank should count it long enough.

        Function under test: cut_rank
        """
        # Arrange / Act
        rank = cut_rank(35, 65, 100, True)

        # Assert
        assert rank == (False, 30)

    def test_the_more_even_unpunctuated_cut_ranks_first(self) -> None:
        """When two cuts are unpunctuated, cut_rank should rank the more even first.

        Function under test: cut_rank
        """
        # Arrange / Act
        even = cut_rank(48, 52, 100, False)
        uneven = cut_rank(40, 60, 100, False)

        # Assert
        assert even < uneven


class TestCapitalAt:
    """Tests of :func:`songsheets.compose.cut.capital_at`."""

    def test_a_plain_word_starts_at_zero(self) -> None:
        """When text starts with a letter, capital_at should return 0.

        Function under test: capital_at
        """
        # Arrange / Act
        result = capital_at("lorem")

        # Assert
        assert result == 0

    def test_an_opening_quote_is_skipped(self) -> None:
        """When text starts with an opening quote, capital_at should return 1.

        Function under test: capital_at
        """
        # Arrange / Act
        result = capital_at(OPEN_DOUBLE + "lorem")

        # Assert
        assert result == 1

    def test_no_letter_gives_none(self) -> None:
        """When text has no letter or digit, capital_at should return None.

        Function under test: capital_at
        """
        # Arrange / Act
        result = capital_at("...")

        # Assert
        assert result is None

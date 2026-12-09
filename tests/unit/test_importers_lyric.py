"""Unit tests for :mod:`songsheets.importers.lyric` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.lyric import CURLY_APOSTROPHE, clean_lyric

NBSP = chr(0xA0)
ZWSP = chr(0x200B)


class TestCleanLyric:
    """Tests of :func:`songsheets.importers.lyric.clean_lyric`."""

    @pytest.mark.parametrize(
        ("raw", "text", "joined"),
        [
            pytest.param("lo - rem ip - sum", "lorem ipsum", 2, id="two words joined"),
            pytest.param("Lo - re - mi ipsum", "Loremi ipsum", 1, id="one word, two hyphens"),
            pytest.param("lorem    ipsum  dolor", "lorem ipsum dolor", 0, id="spread collapsed"),
            pytest.param("  lorem ipsum  ", "lorem ipsum", 0, id="ends trimmed"),
            pytest.param("lorem-ipsum dolor", "lorem-ipsum dolor", 0, id="hyphen kept"),
            pytest.param("lorem ip -", "lorem ip -", 0, id="end hyphen left"),
            pytest.param("lorem - 2", "lorem - 2", 0, id="not between word parts"),
            pytest.param("lorem\tipsum", "lorem ipsum", 0, id="tab becomes a space"),
            pytest.param(f"lorem{NBSP} ipsum", "lorem ipsum", 0, id="no-break space collapsed"),
            pytest.param(f"lor{ZWSP}em ipsum", "lorem ipsum", 0, id="zero-width space dropped"),
        ],
    )
    def test_cleans_the_words(self, raw: str, text: str, joined: int) -> None:
        """When a lyric is cleaned, clean_lyric should join, collapse and trim as the spec says.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric(raw)

        # Assert
        assert (clean.text, clean.joined) == (text, joined)

    @pytest.mark.parametrize("apostrophe", ["'", chr(0x2BC)])
    def test_apostrophes_become_curly(self, apostrophe: str) -> None:
        """When a lyric holds a straight or modifier-letter apostrophe, it should become curly.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric(f"lorem{apostrophe}s ipsum")

        # Assert
        assert clean.text == f"lorem{CURLY_APOSTROPHE}s ipsum"

    def test_index_never_passes_the_end_of_the_clean_text(self) -> None:
        """When trailing spaces are trimmed, no index should point past the clean text.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric("lorem   ")

        # Assert
        assert clean.index == (0, 1, 2, 3, 4, 5, 5, 5, 5)

    def test_an_end_hyphen_is_reported(self) -> None:
        """When a lyric ends in a hyphen, clean_lyric should say so and join nothing.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange & Act
        clean = clean_lyric("lorem ip -")

        # Assert
        assert clean.end_hyphen
        assert clean.joined == 0

    def test_index_follows_each_character(self) -> None:
        """When characters are dropped, index should send each to its place in the clean text.

        Function under test: :func:`songsheets.importers.lyric.clean_lyric`
        """
        # Arrange
        raw = "  lo - rem   ip"

        # Act
        clean = clean_lyric(raw)

        # Assert
        assert clean.text == "lorem ip"
        assert [clean.text[clean.index[i]] for i in (2, 3, 7, 8, 9, 13, 14)] == list("loremip")
        assert clean.index[0] == 0
        assert clean.index[len(raw)] == len(clean.text)

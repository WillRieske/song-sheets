"""Unit tests for :func:`songsheets.chords.relative_major` (spec section 4.1, minor keys)."""

import pytest

from songsheets.chords import ChordError, relative_major


class TestRelativeMajor:
    """Tests of :func:`songsheets.chords.relative_major`."""

    @pytest.mark.parametrize(
        ("minor", "expected"),
        [("Bm", "D"), ("F#m", "A"), ("Bbm", "Db"), ("Em", "G"), ("G#m", "B"), ("Am", "C")],
    )
    def test_names_the_relative_major(self, minor: str, expected: str) -> None:
        """When given a minor key, relative_major should name the major key a third above.

        Function under test: :func:`songsheets.chords.relative_major`
        """
        # Arrange & Act
        found = relative_major(minor)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("key", ["G", "Hm", "m", "Bmaj", "Bb", "Ab"])
    def test_rejects_a_key_that_is_not_minor(self, key: str) -> None:
        """When given a key that is not a minor key, relative_major should raise.

        Function under test: :func:`songsheets.chords.relative_major`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="not a minor key"):
            relative_major(key)

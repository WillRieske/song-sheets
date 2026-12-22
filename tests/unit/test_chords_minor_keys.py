"""Unit tests for minor keys in :mod:`songsheets.chords` (service line minor keys)."""

import dataclasses

import pytest

from songsheets.chords import (
    KEYS,
    MINOR_KEYS,
    ChordError,
    Key,
    _pitch,
    key_pitch,
    parallel_minor,
    parse_key,
    relative_minor,
)

NOT_A_KEY = (
    f"is not a key; use a major key ({', '.join(KEYS)}) or a minor one ({', '.join(MINOR_KEYS)})"
)


class TestKey:
    """Tests for :class:`songsheets.chords.Key`."""

    def test_key_is_immutable(self) -> None:
        """When a field of a key is assigned, Key should raise.

        Function under test: :class:`songsheets.chords.Key`
        """
        # Arrange
        key = Key("Em", "G", minor=True)

        # Act
        with pytest.raises(dataclasses.FrozenInstanceError) as raised:
            key.major = "C"  # type: ignore[misc]

        # Assert
        assert raised.value.args


class TestParseKey:
    """Tests of :func:`songsheets.chords.parse_key`."""

    @pytest.mark.parametrize(
        ("text", "major"),
        [
            ("Em", "G"),
            ("C#m", "E"),
            ("G#m", "B"),
            ("D#m", "F#"),
            ("Ebm", "Gb"),
            ("Bbm", "Db"),
            ("Am", "C"),
        ],
    )
    def test_a_minor_key_names_its_relative_major(self, text: str, major: str) -> None:
        """When given a minor key, parse_key should keep its name and give its relative major.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        key = parse_key(text)

        # Assert
        assert key == Key(name=text, major=major, minor=True)

    @pytest.mark.parametrize("text", ["C", "Db", "F#", "Gb", "Bb"])
    def test_a_major_key_is_its_own_major(self, text: str) -> None:
        """When given a major key, parse_key should give it as both its name and its major.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        key = parse_key(text)

        # Assert
        assert key == Key(name=text, major=text, minor=False)

    @pytest.mark.parametrize(
        ("text", "spelled"),
        [("em", "Em"), ("EM", "Em"), ("e", "E"), ("bb", "Bb")],
    )
    def test_a_key_in_the_wrong_case_is_refused(self, text: str, spelled: str) -> None:
        """When a key is written in the wrong case, parse_key should name the spelling to use.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == f"{text!r} is spelled {spelled} here"

    @pytest.mark.parametrize(
        ("text", "spelled"),
        [
            ("Emin", "Em"),
            ("E minor", "Em"),
            ("Dbmin", "C#m"),
            ("ebmi", "Ebm"),
            ("d#min", "D#m"),
            ("F# minor", "F#m"),
        ],
    )
    def test_a_minor_key_written_out_is_refused(self, text: str, spelled: str) -> None:
        """When a minor key is written out (Emin, E minor), parse_key should name the spelling.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == (
            f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}"
        )

    @pytest.mark.parametrize(
        ("text", "spelled"),
        [
            ("Dbm", "C#m"),
            ("Gbm", "F#m"),
            ("Abm", "G#m"),
            ("A#m", "Bbm"),
            ("B#m", "Cm"),
            ("Cbm", "Bm"),
        ],
    )
    def test_another_spelling_of_a_minor_key_is_refused(self, text: str, spelled: str) -> None:
        """When a minor key is spelled another way, parse_key should name the spelling to use.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == (
            f"{text!r} is spelled {spelled} here; use one of {', '.join(MINOR_KEYS)}"
        )

    def test_another_spelling_of_a_major_key_is_refused(self) -> None:
        """When a major key is spelled another way, parse_key should name the spelling to use.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match="'C#' is spelled Db here"):
            parse_key("C#")

    @pytest.mark.parametrize("text", ["H", "Hm", "m", "Bmaj", ""])
    def test_a_word_that_is_no_key_is_refused(self, text: str) -> None:
        """When given no key at all, parse_key should list the major and minor keys.

        Function under test: :func:`songsheets.chords.parse_key`
        """
        # Arrange & Act
        with pytest.raises(ChordError) as caught:
            parse_key(text)

        # Assert
        assert str(caught.value) == f"{text!r} {NOT_A_KEY}"


class TestRelativeMinor:
    """Tests of :func:`songsheets.chords.relative_minor`."""

    @pytest.mark.parametrize(
        ("major", "minor"),
        [
            ("C", "Am"),
            ("Db", "Bbm"),
            ("E", "C#m"),
            ("F#", "D#m"),
            ("Gb", "Ebm"),
            ("G", "Em"),
            ("Ab", "Fm"),
            ("B", "G#m"),
        ],
    )
    def test_names_the_minor_key_a_third_below(self, major: str, minor: str) -> None:
        """When given a major key, relative_minor should name its relative minor key.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act
        found = relative_minor(major)

        # Assert
        assert found == minor

    @pytest.mark.parametrize(
        ("key", "message"),
        [
            ("Em", "is a minor key"),
            ("C#", "'C#' is spelled Db here"),
            ("Cb", "'Cb' is spelled B here"),
        ],
    )
    def test_a_key_that_is_not_major_is_refused(self, key: str, message: str) -> None:
        """When given a key not in KEYS, relative_minor should raise naming the fix.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match=message):
            relative_minor(key)

    @pytest.mark.parametrize("major", KEYS)
    def test_is_undone_by_the_relative_major_of_the_minor_key(self, major: str) -> None:
        """When given any major key, relative_minor should give a minor key that names it back.

        Function under test: :func:`songsheets.chords.relative_minor`
        """
        # Arrange & Act
        minor = relative_minor(major)

        # Assert
        assert minor in MINOR_KEYS
        assert parse_key(minor).major == major


class TestParallelMinor:
    """Tests of :func:`songsheets.chords.parallel_minor`."""

    @pytest.mark.parametrize(
        ("major", "minor"),
        [
            ("C", "Cm"),
            ("E", "Em"),
            ("Db", "C#m"),
            ("Gb", "F#m"),
            ("Ab", "G#m"),
            ("Eb", "Ebm"),
            ("Bb", "Bbm"),
            ("F#", "F#m"),
        ],
    )
    def test_names_the_minor_key_on_the_same_tonic(self, major: str, minor: str) -> None:
        """When given a major key, parallel_minor should name the minor key on its tonic.

        Function under test: :func:`songsheets.chords.parallel_minor`
        """
        # Arrange & Act
        found = parallel_minor(major)

        # Assert
        assert found == minor

    @pytest.mark.parametrize("major", KEYS)
    def test_is_on_the_same_tonic_for_every_major_key(self, major: str) -> None:
        """When given any major key, parallel_minor should give a minor key on its tonic.

        Function under test: :func:`songsheets.chords.parallel_minor`
        """
        # Arrange & Act
        minor = parallel_minor(major)

        # Assert
        assert minor in MINOR_KEYS
        assert _pitch(minor[:-1]) == key_pitch(major)

    @pytest.mark.parametrize(
        ("key", "message"),
        [
            ("Em", "is a minor key"),
            ("C#", "'C#' is spelled Db here"),
            ("Cb", "'Cb' is spelled B here"),
        ],
    )
    def test_a_key_that_is_not_major_is_refused(self, key: str, message: str) -> None:
        """When given a key not in KEYS, parallel_minor should raise naming the fix.

        Function under test: :func:`songsheets.chords.parallel_minor`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError, match=message):
            parallel_minor(key)

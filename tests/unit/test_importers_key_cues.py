"""Unit tests for :mod:`songsheets.importers.key_cues` (spec section 2: key changes)."""

import pytest

from songsheets.importers.key_cues import KeyCue, find_key_cue, key_moved

FLAT_SIGN = chr(0x266D)


class TestFindKeyCue:
    """Tests for :func:`songsheets.importers.key_cues.find_key_cue`."""

    @pytest.mark.parametrize(
        ("text", "half_steps"),
        [
            ("modulate up a step", 2),
            ("modulate a step", 2),
            ("mod. up one step", 2),
            ("Modulate up a half step", 1),
            ("modulate down a whole step", -2),
            ("modulate up 3 half steps", 3),
            ("mod up 2 steps", 4),
            ("MODULATE UP A STEP", 2),
        ],
    )
    def test_a_distance_gives_its_half_steps(self, text: str, half_steps: int) -> None:
        """When a cue is written as a distance, find_key_cue should give its half steps.

        Function under test: :func:`songsheets.importers.key_cues.find_key_cue`
        """
        # Act
        cue = find_key_cue(text)

        # Assert
        assert cue is not None
        assert (cue.key, cue.half_steps) == (None, half_steps)

    @pytest.mark.parametrize(
        ("text", "key"), [("modulate to A", "A"), (f"modulate to B{FLAT_SIGN}", f"B{FLAT_SIGN}")]
    )
    def test_a_named_key_gives_the_key(self, text: str, key: str) -> None:
        """When a cue names a key, find_key_cue should give the key as written.

        Function under test: :func:`songsheets.importers.key_cues.find_key_cue`
        """
        # Act
        cue = find_key_cue(text)

        # Assert
        assert cue is not None
        assert (cue.key, cue.half_steps) == (key, None)

    @pytest.mark.parametrize(
        "text", ["modulate & repeat", "key change", "modulate to a higher key"]
    )
    def test_a_cue_that_names_neither_gives_neither(self, text: str) -> None:
        """When a cue names no key and no distance, find_key_cue should find a bare cue.

        Function under test: :func:`songsheets.importers.key_cues.find_key_cue`
        """
        # Act
        cue = find_key_cue(text)

        # Assert
        assert cue is not None
        assert (cue.key, cue.half_steps) == (None, None)

    @pytest.mark.parametrize("text", ["moderate", "model", "Lorem ipsum dolor", ""])
    def test_other_words_give_no_cue(self, text: str) -> None:
        """When the text holds no cue, find_key_cue should find none.

        Function under test: :func:`songsheets.importers.key_cues.find_key_cue`
        """
        # Act / Assert
        assert find_key_cue(text) is None

    def test_the_span_takes_the_separators_around_the_cue(self) -> None:
        """When a cue has a separator on each side, find_key_cue should span both.

        Function under test: :func:`songsheets.importers.key_cues.find_key_cue`
        """
        # Arrange
        text = "lorem; modulate up a step; ipsum"

        # Act
        cue = find_key_cue(text)

        # Assert
        assert cue == KeyCue(start=5, end=26, key=None, half_steps=2)
        assert text[: cue.start] + text[cue.end :] == "lorem ipsum"


class TestKeyMoved:
    """Tests for :func:`songsheets.importers.key_cues.key_moved`."""

    @pytest.mark.parametrize(
        ("key", "half_steps", "moved"),
        [("C", 2, "D"), ("B", 1, "C"), ("D", -2, "C"), ("F", 1, "F#"), ("C", 14, "D")],
    )
    def test_the_key_that_far_away_is_the_first_of_its_pitch(
        self, key: str, half_steps: int, moved: str
    ) -> None:
        """When a key moves by half steps, key_moved should give the first key of that pitch.

        Function under test: :func:`songsheets.importers.key_cues.key_moved`
        """
        # Act / Assert
        assert key_moved(key, half_steps) == moved

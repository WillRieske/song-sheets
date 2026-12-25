"""Unit tests for :mod:`songsheets.importers.syllables` (spec section 1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.importers.syllables import Fix, corrected, word_bounds

CURLY = "\u2019"


class TestCorrected:
    """Tests of :func:`songsheets.importers.syllables.corrected`."""

    @pytest.mark.parametrize(
        ("text", "index"),
        [
            ("amen", 1),
            ("lorem", 2),
            ("ipsum", 2),
            ("couldn't", 5),
            ("heav'n", 3),
            ("prism", 3),
            ("couldn\u2019t", 5),
            ("heav\u2019n", 3),
            ("Lo.y", 3),
        ],
    )
    def test_a_possible_syllable_start_is_left_alone(self, text: str, index: int) -> None:
        """When a syllable can start at the chord, corrected should leave the chord there.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) is None

    @pytest.mark.parametrize("text", ["Lo.y", "lo'y", "lo\u2019y", "lo\u2014y", "lo...y,"])
    def test_a_mark_before_a_last_y_is_left_alone(self, text: str) -> None:
        """When a mark parts a last y from the vowel before it, corrected should leave the chord.

        The y is a syllable of its own there, unlike the y of ``day``. A chord on the mark was
        sent on to the y, a later place than its own.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, 2) is None

    @pytest.mark.parametrize(("text", "index"), [("lorem", 1), ("strorem", 3), ("you", 1)])
    def test_no_vowel_before_goes_to_the_first_letter(self, text: str, index: int) -> None:
        """When the piece before the chord has no vowel, corrected should name the word start.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) == Fix(0, False)

    @pytest.mark.parametrize(
        ("text", "index"),
        [("\u201clorem", 1), ("(lorem)", 1), ("'tis", 1), ("...lorem", 3), ("(lorem", 0)],
    )
    def test_the_first_letter_after_punctuation_is_left_alone(self, text: str, index: int) -> None:
        """When the chord is on a word's first letter or before it, corrected should leave it.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) is None

    def test_a_chord_inside_a_quoted_word_goes_to_its_first_letter(self) -> None:
        """When no vowel precedes the chord after a quote, corrected should name the first letter.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected("\u201clorem", 2) == Fix(1, False)

    @pytest.mark.parametrize(
        ("text", "index", "fix"),
        [
            ("lorum", 4, Fix(2, True)),
            ("lorem,", 5, Fix(2, True)),
            ("sit", 2, Fix(0, True)),
            ("day", 2, Fix(0, True)),
            ("come", 3, Fix(0, True)),
            ("it's", 3, Fix(0, True)),
            ("it\u2019s", 3, Fix(0, True)),
            ("mothen", 5, Fix(2, True)),
            ("4x", 1, Fix(0, True)),
        ],
    )
    def test_a_piece_that_cannot_be_sung_goes_to_the_last_syllable(
        self, text: str, index: int, fix: Fix
    ) -> None:
        """When the piece after the chord cannot be a syllable, corrected should name the options.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) == fix

    @pytest.mark.parametrize(
        ("text", "index", "fix"), [("lo-rem", 2, Fix(3, False)), ("lo - rem", 6, Fix(5, False))]
    )
    def test_a_chord_on_a_hyphen_goes_to_the_next_letter(
        self, text: str, index: int, fix: Fix
    ) -> None:
        """When the chord stands on a hyphen, corrected should name the letter after it.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected(text, index) == fix

    def test_an_accented_first_letter_is_left_alone(self) -> None:
        """When the chord is on an accented first letter, corrected should leave it.

        Function under test: :func:`songsheets.importers.syllables.corrected`
        """
        assert corrected("\u00e9lan", 1) is None


class TestWordBounds:
    """Tests of :func:`songsheets.importers.syllables.word_bounds`."""

    def test_a_word_ends_at_a_space_or_hyphen(self) -> None:
        """When the index is inside a word, word_bounds should stop at spaces and hyphens.

        Function under test: :func:`songsheets.importers.syllables.word_bounds`
        """
        assert word_bounds("lo-rem ipsum", 4) == (3, 6)


@given(
    word=st.text(alphabet="abcdeilmoprstuyLMS'\u2019\u00e9\u00cb\"(),.&", min_size=1, max_size=9),
    data=st.data(),
)
def test_a_fix_names_a_syllable_start(word: str, data: st.DataObject) -> None:
    """When any Lorem-letter word has a chord, a fix should name an earlier place that stays.

    Function under test: :func:`songsheets.importers.syllables.corrected`
    """
    index = data.draw(st.integers(0, len(word) - 1))
    fix = corrected(word, index)
    if fix is None:
        return
    assert fix.last <= index
    place = corrected(word, fix.last)
    first = next((i for i, char in enumerate(word) if char.isalnum()), 0)
    assert place is None or fix.last == first

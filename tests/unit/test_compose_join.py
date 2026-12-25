"""Unit tests for :mod:`songsheets.compose.join` (spec decision S8)."""

import pytest

from songsheets.chordpro import Song
from songsheets.compose.join import join_notes, joined_by, joined_for_lyrics, joined_sections
from songsheets.compose.sections import rest_of, sections
from tests.compose_helpers import CHORUS_AFTER, JOIN_NOTE, THIRD_PART, split_verse


def labels(song: Song) -> list[str]:
    """Return the labels of the sections of ``song``, in order."""
    return [found.label for found in sections(song)]


class TestJoinedSections:
    """Tests for :func:`songsheets.compose.join.joined_sections`."""

    def test_the_rest_of_a_verse_follows_its_first_part(self) -> None:
        """When a verse has a second part, joined_sections should make one section of both.

        Function under test: :func:`songsheets.compose.join.joined_sections`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        joined = joined_sections(song)

        # Assert
        found = sections(joined)
        assert [part.label for part in found] == ["Verse 3", "Chorus"]
        assert [line.lyric for line in found[0].lines] == ["Lorem ipsum", "Dolor sit"]
        assert found[0].key is None

    def test_a_chorus_written_again_is_left_as_it_is(self) -> None:
        """When a second section shares a line with the first, joined_sections should keep both.

        Function under test: :func:`songsheets.compose.join.joined_sections`
        """
        # Arrange
        song = split_verse(second=("[D]Lorem ipsum", "[D]Dolor sit"))

        # Act
        joined = joined_sections(song)

        # Assert
        assert len(sections(joined)) == 2


class TestJoinedBy:
    """Tests for :func:`songsheets.compose.join.joined_by`."""

    def test_the_parents_given_decide_what_is_joined(self) -> None:
        """When given the rest_of parents of a song, joined_by should join as joined_sections does.

        Function under test: :func:`songsheets.compose.join.joined_by`
        """
        # Arrange
        song = split_verse()

        # Act
        joined = joined_by(song, rest_of(song))

        # Assert
        assert joined == joined_sections(song)
        assert len(sections(joined)) == 1


class TestJoinedForLyrics:
    """Tests for :func:`songsheets.compose.join.joined_for_lyrics`."""

    def test_a_skipped_section_after_a_joined_part_keeps_its_place(self) -> None:
        """When a section after a joined part is skipped, its position should shift one down.

        Function under test: :func:`songsheets.compose.join.joined_for_lyrics`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        joined, skipped = joined_for_lyrics(song, frozenset({2}))

        # Assert
        assert labels(joined) == ["Verse 3", "Chorus"]
        assert skipped == {1}

    def test_a_part_skipped_alone_leaves_the_first_part_and_no_position(self) -> None:
        """When only the second part is skipped, its lines should not be joined.

        Function under test: :func:`songsheets.compose.join.joined_for_lyrics`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        joined, skipped = joined_for_lyrics(song, frozenset({1}))

        # Assert
        assert [line.lyric for line in sections(joined)[0].lines] == ["Lorem ipsum"]
        assert skipped == frozenset()


class TestJoinNotes:
    """Tests for :func:`songsheets.compose.join.join_notes`."""

    @pytest.mark.parametrize(
        ("song", "skipped", "expected"),
        [
            pytest.param(split_verse(), set(), [JOIN_NOTE], id="two parts"),
            pytest.param(split_verse(after=THIRD_PART), set(), [JOIN_NOTE], id="three parts"),
            pytest.param(split_verse(after=THIRD_PART), {2}, [JOIN_NOTE], id="one part skipped"),
            pytest.param(split_verse(after=THIRD_PART), {1, 2}, [], id="both rests skipped"),
            pytest.param(split_verse(), {0, 1}, [], id="the verse skipped"),
            pytest.param(split_verse(key=None), set(), [], id="no join"),
        ],
    )
    def test_each_joined_verse_is_noted_once(
        self, song: Song, skipped: set[int], expected: list[str]
    ) -> None:
        """When parts are joined, join_notes should note each verse once, and none skipped.

        Function under test: :func:`songsheets.compose.join.join_notes`
        """
        # Arrange & Act
        notes = join_notes(song, frozenset(skipped))

        # Assert
        assert notes == tuple(expected)

    def test_a_verse_the_road_map_does_not_name_is_left_out_when_named_groups_are_given(
        self,
    ) -> None:
        """When ``named`` leaves out the verse's group, join_notes should make no note for it.

        Function under test: :func:`songsheets.compose.join.join_notes`
        """
        # Arrange
        song = split_verse(roadmap="C", after=CHORUS_AFTER)

        # Act & Assert
        assert join_notes(song, named=frozenset({2})) == ()
        assert join_notes(song, named=frozenset({0})) == (JOIN_NOTE,)
        assert join_notes(song) == (JOIN_NOTE,)

"""Unit tests for :mod:`songsheets.compose.sections` (spec 4.1, 4.3, D27)."""

from collections.abc import Sequence

import pytest

from songsheets import compose
from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError
from songsheets.compose.sections import (
    check_repeated_labels,
    dropped_notes,
    groups,
    has_chords,
    has_words,
    lyric_words,
    removed_groups,
    rest_of,
    section_keys,
    section_names,
    skipped_sections,
    source_keys,
    word_lines,
    words_key,
)
from songsheets.compose.sections import sections as sections_of
from tests.compose_helpers import CHORUS_AFTER, song_of, split_verse, verse

KEY_CHANGE = song_of(
    "{title: Lorem}",
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{start_of_bridge}",
    "[Em]Excepteur sint",
    "{end_of_bridge}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor, sit [E]Amet!",
    "{end_of_chorus}",
)
"""Verse 1, Chorus, Bridge, then Chorus again in A with the same words."""


class TestSectionNames:
    """Tests of :func:`songsheets.compose.sections.section_names`."""

    def test_a_repeated_label_is_counted(self) -> None:
        """When a label comes twice, section_names should name the second Chorus#2.

        Function under test: :func:`songsheets.compose.sections.section_names`
        """
        # Arrange & Act
        names = section_names(KEY_CHANGE)

        # Assert
        assert names == ("Verse 1", "Chorus", "Bridge", "Chorus#2")

    def test_a_label_that_looks_like_a_counted_name_is_refused(self) -> None:
        """When a label is written Chorus#2 beside two Choruses, section_names should refuse.

        Function under test: :func:`songsheets.compose.sections.section_names`
        """
        # Arrange
        song = song_of(
            "{start_of_chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
            "{start_of_chorus}",
            "Dolor sit",
            "{end_of_chorus}",
            "{start_of_chorus: Chorus#2}",
            "Amet lorem",
            "{end_of_chorus}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="Chorus#2") as caught:
            section_names(song)
        assert "--skip" not in str(caught.value)


class TestSkippedSections:
    """Tests of :func:`songsheets.compose.sections.skipped_sections`."""

    @pytest.mark.parametrize(
        ("skip", "expected"),
        [
            pytest.param(("Chorus",), {1}, id="a bare name is the first"),
            pytest.param(("Chorus", "Chorus#2"), {1, 3}, id="both copies"),
            pytest.param(("Bridge",), {2}, id="bridge"),
            pytest.param((), set(), id="nothing"),
        ],
    )
    def test_names_choose_positions(self, skip: tuple[str, ...], expected: set[int]) -> None:
        """When sections are named, skipped_sections should give their positions.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act
        found = skipped_sections(KEY_CHANGE, skip)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("name", ["bridge", "Tag", "Chorus#3"])
    def test_a_name_that_matches_nothing_lists_the_sections(self, name: str) -> None:
        """When a name matches no section, skipped_sections should name it and list them all.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="Verse 1, Chorus, Bridge, Chorus#2") as caught:
            skipped_sections(KEY_CHANGE, (name,))
        assert f"--skip {name}" in str(caught.value)

    def test_a_refusal_starts_with_the_option_as_the_caller_writes_it(self) -> None:
        """When a name matches nothing, skipped_sections should start with the option it is given.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=r"^skip Tag: the song has no section"):
            skipped_sections(KEY_CHANGE, ("Tag",), "skip")

    def test_skipping_every_section_leaves_nothing_to_build(self) -> None:
        """When every section is named, skipped_sections should refuse.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange
        every = ("Verse 1", "Chorus", "Bridge", "Chorus#2")

        # Act & Assert
        with pytest.raises(ComposeError, match="nothing left to build"):
            skipped_sections(KEY_CHANGE, every)

    def test_a_song_with_no_sections_says_so(self) -> None:
        """When the song has no sections, skipped_sections should say that, not list nothing.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange
        song = song_of("{title: Lorem}")

        # Act & Assert
        with pytest.raises(ComposeError, match="the song has no sections") as caught:
            skipped_sections(song, ("Chorus",))
        assert not str(caught.value).endswith(" ")

    def test_a_name_given_twice_is_refused(self) -> None:
        """When a name comes twice, skipped_sections should refuse and name it.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="--skip Bridge is given twice"):
            skipped_sections(KEY_CHANGE, ("Bridge", "Bridge"))

    @pytest.mark.parametrize(
        ("skip", "expected"),
        [
            pytest.param(("Verse 3",), {0, 1}, id="the first name takes its rest too"),
            pytest.param(("Verse 3#2",), {1}, id="the second name is the rest alone"),
        ],
    )
    def test_skipping_a_verse_skips_its_parts(
        self, skip: tuple[str, ...], expected: set[int]
    ) -> None:
        """When a verse has a second part, skipped_sections should add the parts it skips.

        Function under test: :func:`songsheets.compose.sections.skipped_sections`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        found = skipped_sections(song, skip)

        # Assert
        assert found == expected


class TestDroppedNotes:
    """Tests of :func:`songsheets.compose.sections.dropped_notes`."""

    def test_each_dropped_section_is_named_with_two_words(self) -> None:
        """When sections are dropped, dropped_notes should name each with its first two words.

        Function under test: :func:`songsheets.compose.sections.dropped_notes`
        """
        # Arrange & Act
        notes = dropped_notes(KEY_CHANGE, frozenset({2, 3}))

        # Assert
        assert notes == ["dropped Bridge: Excepteur sint", "dropped Chorus#2: Dolor, sit ..."]

    def test_a_section_with_no_words_is_named_alone(self) -> None:
        """When a section with no words is dropped, dropped_notes should name only it.

        Function under test: :func:`songsheets.compose.sections.dropped_notes`
        """
        # Arrange
        song = song_of("{start_of_verse: Interlude}", "[G] [C] | [D]", "{end_of_verse}")

        # Act
        notes = dropped_notes(song, frozenset({0}))

        # Assert
        assert notes == ["dropped Interlude"]

    def test_one_dropped_note_is_made_for_each_part(self) -> None:
        """When both parts of a verse are skipped, dropped_notes should name each part.

        Function under test: :func:`songsheets.compose.sections.dropped_notes`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        notes = dropped_notes(song, skipped_sections(song, ("Verse 3",)))

        # Assert
        assert notes == ["dropped Verse 3: Lorem ipsum", "dropped Verse 3#2: Dolor sit"]


class TestLyricWords:
    """Tests of :func:`songsheets.compose.sections.lyric_words`."""

    def test_bars_and_extra_spaces_go(self) -> None:
        """When a lyric holds bars and runs of spaces, lyric_words should keep single words.

        Function under test: :func:`songsheets.compose.sections.lyric_words`
        """
        # Arrange
        line = sections_of(
            song_of("{start_of_verse: V}", "[G]Lorem  ipsum [A] | [D]", "{end_of_verse}")
        )[0].lines[0]

        # Act
        words = lyric_words(line)

        # Assert
        assert words == "Lorem ipsum"

    @pytest.mark.parametrize(
        ("chords", "expected"),
        [
            pytest.param("[C] | [G] x2", "", id="chords, a bar and a count"),
            pytest.param("[C] [G] (x2)", "", id="chords and a count in brackets"),
            pytest.param("[C] [G] X2", "", id="a capital X"),
            pytest.param("x2", "x2", id="a count with no chords"),
            pytest.param("[C]lorem x2", "lorem x2", id="a count after a word"),
            pytest.param("[*cresc.](x2)", "(x2)", id="an annotation alone is no chord"),
            pytest.param("[C] (x2)", "", id="a lead-in chord alone"),
            pytest.param("[C](x2)", "", id="a chord alone, with no lead-in"),
        ],
    )
    def test_a_repeat_count_on_a_chord_line_is_no_word(self, chords: str, expected: str) -> None:
        """When a chord line's only words are a repeat count, lyric_words should find none.

        Function under test: :func:`songsheets.compose.sections.lyric_words`
        """
        # Arrange
        line = sections_of(song_of("{start_of_verse: V}", chords, "{end_of_verse}"))[0].lines[0]

        # Act
        words = lyric_words(line)

        # Assert
        assert words == expected


class TestWordLines:
    """Tests of :func:`songsheets.compose.sections.word_lines`."""

    def test_a_line_with_no_words_is_left_out(self) -> None:
        """When a section has a bars-only line, word_lines should not keep it.

        Function under test: :func:`songsheets.compose.sections.word_lines`
        """
        # Arrange
        song = song_of(
            "{start_of_verse: V}", "[G]Lorem ipsum", "[A] | [D]", "Dolor sit", "{end_of_verse}"
        )

        # Act
        lines = word_lines(sections_of(song)[0])

        # Assert
        assert lines == ("Lorem ipsum", "Dolor sit")


class TestWordsKey:
    """Tests of :func:`songsheets.compose.sections.words_key`."""

    def test_chords_capitals_and_punctuation_are_ignored(self) -> None:
        """When two choruses differ only in chords, capitals and commas, words_key should match.

        Function under test: :func:`songsheets.compose.sections.words_key`
        """
        # Arrange
        found = sections_of(KEY_CHANGE)

        # Act & Assert
        assert words_key(found[1]) == words_key(found[3]) == "dolor sit amet"

    def test_a_hyphen_separates_words(self) -> None:
        """When a hyphen joins two words, words_key should treat it as a space.

        Function under test: :func:`songsheets.compose.sections.words_key`
        """
        # Arrange
        joined = sections_of(song_of("{start_of_verse: V}", "Lorem-ipsum dolor", "{end_of_verse}"))[
            0
        ]
        spaced = sections_of(song_of("{start_of_verse: V}", "Lorem ipsum dolor", "{end_of_verse}"))[
            0
        ]

        # Act & Assert
        assert words_key(joined) == words_key(spaced) == "lorem ipsum dolor"


def two_sections(first: Sequence[str], second: Sequence[str], *, key: str = "D") -> Song:
    """Read a Lorem song in C of two sections written one after the other, with a ``{key}``.

    ``first`` and ``second`` are the section lines, the directives included.
    """
    return song_of("{title: Lorem}", "{key: C}", *first, f"{{key: {key}}}", *second)


class TestRestOf:
    """Tests of :func:`songsheets.compose.sections.rest_of`."""

    @pytest.mark.parametrize(
        ("song", "expected"),
        [
            pytest.param(split_verse(), (None, 0), id="same label, a new key, other words"),
            pytest.param(
                split_verse(label="Verse 4"), (None, None), id="another label is another verse"
            ),
            pytest.param(split_verse(key=None), (None, None), id="no key between them"),
            pytest.param(
                split_verse(key="C"), (None, None), id="a key that is the key in force"
            ),
            pytest.param(
                split_verse(second=("[D]Lorem ipsum, [A]sit",)),
                (None, 0),
                id="a word line that only starts the same is another line",
            ),
            pytest.param(
                split_verse(second=("[D]LOREM, ipsum!", "[D]Dolor sit")),
                (None, None),
                id="a line shared, capitals and punctuation ignored",
            ),
            pytest.param(
                split_verse(between=("Loose words",)),
                (None, None),
                id="a line of words between them",
            ),
            pytest.param(
                split_verse(between=CHORUS_AFTER),
                (None, None, None),
                id="another section between them",
            ),
            pytest.param(
                split_verse(after=("{key: E}", "{start_of_verse: Verse 3}", "[E]Amet minim",
                                   "{end_of_verse}")),
                (None, 0, 0),
                id="a third part gives the first part's position",
            ),
            pytest.param(
                split_verse(after=("{key: E}", "{start_of_verse: Verse 3}", "[E]Dolor sit",
                                   "{end_of_verse}")),
                (None, 0, None),
                id="a third part that repeats a second part's line is not the rest",
            ),
            pytest.param(
                split_verse(
                    after=("{key: E}", "{start_of_verse: Verse 3}", "[E]Lorem ipsum",
                           "[E]Amet minim", "{end_of_verse}")
                ),
                (None, 0, None),
                id="a third part that repeats a line of the first part is not the rest",
            ),
            pytest.param(
                two_sections(verse("Interlude", "[C] [G]"), verse("Interlude", "[D] [A]")),
                (None, None),
                id="two sections of chords alone",
            ),
            pytest.param(
                two_sections(verse("Verse 3", "[C]Lorem ipsum"), verse("Verse 3", "[D] [A]")),
                (None, None),
                id="a second part of chords alone",
            ),
            pytest.param(
                two_sections(verse("Verse 3", "[C] [G]"), verse("Verse 3", "[D]Dolor sit")),
                (None, None),
                id="a first part of chords alone",
            ),
            pytest.param(
                two_sections(
                    verse("Verse 3", "[C] | [G] x2"), verse("Verse 3", "[D]Dolor sit")
                ),
                (None, None),
                id="a first part whose only words are a repeat count",
            ),
            pytest.param(
                two_sections(
                    verse("Verse 3", "[C]Lorem ipsum"),
                    ("{start_of_chorus: Verse 3}", "[D]Dolor sit", "{end_of_chorus}"),
                ),
                (None, None),
                id="a verse and a chorus given one label",
            ),
            pytest.param(
                two_sections(verse("", "[C]Lorem ipsum"), verse("", "[D]Dolor sit")),
                (None, None),
                id="two verses with no label",
            ),
            pytest.param(
                two_sections(
                    ("{start_of_chorus}", "[C]Lorem ipsum", "{end_of_chorus}"),
                    ("{start_of_chorus}", "[D]Dolor sit", "{end_of_chorus}"),
                ),
                (None, None),
                id="two choruses with no label",
            ),
            pytest.param(
                two_sections(
                    ("{start_of_chorus: Chorus 2}", "[C]Lorem ipsum", "{end_of_chorus}"),
                    ("{start_of_chorus: Chorus 2}", "[D]Dolor sit", "{end_of_chorus}"),
                ),
                (None, 0),
                id="two choruses with one label",
            ),
            pytest.param(
                two_sections(verse("Chorus", "[C]Lorem ipsum"), verse("Chorus", "[D]Dolor sit")),
                (None, 0),
                id="two verses labeled Chorus are not bare choruses",
            ),
            pytest.param(
                song_of(
                    "{title: Lorem}",
                    "{key: C}",
                    "{key: D}",
                    *verse("Verse 1", "[D]Lorem ipsum"),
                    "{key: E}",
                    *verse("Verse 1", "[E]Dolor sit"),
                ),
                (None, 0),
                id="the first section is the rest of no section",
            ),
        ],
    )  # fmt: skip
    def test_a_section_is_the_rest_of_the_one_before_it_by_the_rule(
        self, song: Song, expected: tuple[int | None, ...]
    ) -> None:
        """When a section follows another, rest_of should apply the rule of decision S8.

        Function under test: :func:`songsheets.compose.sections.rest_of`
        """
        # Arrange & Act
        found = rest_of(song)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("key", "expected"),
        [("Bm", (None, None)), ("D", (None, 0))],
        ids=["a key that cannot be read changes no key", "a key that can be read"],
    )
    def test_a_key_that_cannot_be_read_makes_no_rest_of(
        self, key: str, expected: tuple[int | None, ...]
    ) -> None:
        """When a {key} between two parts cannot be read, rest_of should not join the parts.

        Function under test: :func:`songsheets.compose.sections.rest_of`
        """
        # Arrange
        song = two_sections(
            verse("Verse 1", "[C]Lorem ipsum"), verse("Verse 1", "[D]Dolor sit"), key=key
        )

        # Act
        found = rest_of(song)

        # Assert
        assert found == expected


class TestGroups:
    """Tests of :func:`songsheets.compose.sections.groups`."""

    def test_a_chorus_written_again_in_a_new_key_is_one_section(self) -> None:
        """When the chorus is written twice with the same words, groups should join them.

        Function under test: :func:`songsheets.compose.sections.groups`
        """
        # Arrange & Act
        found = groups(KEY_CHANGE)

        # Assert
        assert found == (0, 1, 2, 1)

    def test_the_rest_of_a_verse_is_in_its_first_part_group(self) -> None:
        """When a verse goes on in a new key, groups should give both parts one group.

        Function under test: :func:`songsheets.compose.sections.groups`
        """
        # Arrange & Act
        found = groups(split_verse(after=CHORUS_AFTER))

        # Assert
        assert found == (0, 0, 2)

    def test_a_chorus_written_again_with_a_changed_line_is_not_a_part(self) -> None:
        """When a chorus returns in a new key sharing a line, groups should keep it apart.

        Function under test: :func:`songsheets.compose.sections.groups`
        """
        # Arrange
        song = split_verse(second=("[D]Lorem ipsum", "[D]Dolor sit"))

        # Act
        found = groups(song)

        # Assert
        assert found == (0, 1)


class TestRemovedGroups:
    """Tests of :func:`songsheets.compose.sections.removed_groups`."""

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param({1}, set(), id="one copy skipped: the chorus stays"),
            pytest.param({1, 3}, {1}, id="both copies skipped: the chorus goes"),
            pytest.param({2}, {2}, id="the bridge"),
        ],
    )
    def test_a_group_goes_only_when_every_copy_is_skipped(
        self, skipped: set[int], expected: set[int]
    ) -> None:
        """When copies are skipped, removed_groups should remove a group only when all are.

        Function under test: :func:`songsheets.compose.sections.removed_groups`
        """
        # Arrange & Act
        found = removed_groups(KEY_CHANGE, frozenset(skipped))

        # Assert
        assert found == expected


DIFFERENT_CHORUSES = song_of(
    "{start_of_chorus}",
    "Dolor sit amet",
    "{end_of_chorus}",
    "{start_of_chorus}",
    "Dolor sit lorem",
    "{end_of_chorus}",
)
"""Two sections labeled Chorus whose words differ."""


class TestCheckRepeatedLabels:
    """Tests of :func:`songsheets.compose.sections.check_repeated_labels`."""

    def test_one_label_with_different_words_is_refused(self) -> None:
        """When two choruses differ in words, check_repeated_labels should ask for Chorus 2.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="label the second one Chorus 2"):
            check_repeated_labels(DIFFERENT_CHORUSES, frozenset())

    def test_skipping_one_of_them_ends_the_conflict(self) -> None:
        """When one of the two is skipped, check_repeated_labels should accept the song.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        check_repeated_labels(DIFFERENT_CHORUSES, frozenset({1}))

    def test_the_same_words_are_accepted(self) -> None:
        """When the copies have the same words, check_repeated_labels should accept them.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        check_repeated_labels(KEY_CHANGE, frozenset())

    def test_labels_that_differ_only_in_capitals_are_one_label(self) -> None:
        """When Chorus and chorus differ in words, check_repeated_labels should refuse.

        Function under test: :func:`songsheets.compose.sections.check_repeated_labels`
        """
        # Arrange
        song = song_of(
            "{start_of_chorus: Chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
            "{start_of_chorus: chorus}",
            "Dolor sit",
            "{end_of_chorus}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="labeled chorus"):
            check_repeated_labels(song, frozenset())


class TestSectionKeys:
    """Tests of :func:`songsheets.compose.sections.section_keys`."""

    def test_a_key_change_holds_until_the_end(self) -> None:
        """When the key changes before a section, section_keys should give it the new key.

        Function under test: :func:`songsheets.compose.sections.section_keys`
        """
        # Arrange & Act
        keys = section_keys(KEY_CHANGE)

        # Assert
        assert keys == ("G", "G", "G", "A")


class TestHasChords:
    """Tests of :func:`songsheets.compose.sections.has_chords`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("[G]Lorem ipsum", True, id="a chord over words"),
            pytest.param("[G] Lorem ipsum", True, id="a lead-in chord"),
            pytest.param("[G] [C] | [D]", True, id="a chord-only line"),
            pytest.param("Lorem [*cresc.]ipsum", False, id="an annotation only"),
            pytest.param("Lorem ipsum", False, id="words only"),
            pytest.param("|", False, id="a lone bar"),
            pytest.param("| |", False, id="two bars"),
        ],
    )
    def test_chords_are_found(self, text: str, expected: bool) -> None:
        """When a section holds a line, has_chords should say whether it carries a chord.

        Function under test: :func:`songsheets.compose.sections.has_chords`
        """
        # Arrange
        song = song_of("{start_of_verse: Verse 1}", text, "{end_of_verse}")

        # Act & Assert
        assert has_chords(song) is expected


class TestHasWords:
    """Tests of :func:`songsheets.compose.sections.has_words`."""

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}"), True),
            (("{start_of_verse: Reading 1}", "Lorem ipsum dolor", "{end_of_verse}"), True),
            (("Lorem ipsum",), True),
            (("{start_of_verse: Intro}", "[G] [C] | [D]", "{end_of_verse}"), False),
            (("{comment_italic: intro: [G] [C]}",), False),
            (
                ("{start_of_verse: Verse 1}", "[C] | [G] x2", "[C] [G] (x2)", "{end_of_verse}"),
                False,
            ),
        ],
        ids=[
            "lyric",
            "reading",
            "loose lyric line",
            "chord-only",
            "note only",
            "repeat counts only",
        ],
    )
    def test_words_are_lyric_lines_with_text(self, body: tuple[str, ...], expected: bool) -> None:
        """When a source has a lyric line with words, in a section or loose, has_words says so.

        Function under test: :func:`songsheets.compose.sections.has_words`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", *body)

        # Act & Assert
        assert has_words(song) is expected


class TestSourceKeys:
    """Tests of :func:`songsheets.compose.sections.source_keys`."""

    VERSE = ("{start_of_verse: Verse 1}", "[D]Lorem ipsum", "{end_of_verse}")
    CHORUS = ("{start_of_chorus}", "[E]Dolor sit", "{end_of_chorus}")

    def test_one_key_and_a_key_change(self) -> None:
        """When a source has a later {key}, source_keys should give both in order.

        Function under test: :func:`songsheets.compose.sections.source_keys`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: D}", *self.VERSE, "{key: E}", *self.CHORUS)

        # Act
        keys = source_keys(song)

        # Assert
        assert keys == ("D", "E")

    @pytest.mark.parametrize(
        ("lines", "match"),
        [
            (("{title: Lorem}", *VERSE), r"no \{key\}"),
            (("{title: Lorem}", "{key: Bm}", *VERSE), "minor key"),
            (
                ("{title: Lorem}", "{key: F#}", *VERSE, "{key: Gb}", *CHORUS),
                "already in force",
            ),
        ],
        ids=["no key", "minor key", "same pitch again"],
    )
    def test_a_source_with_no_usable_key_is_refused(
        self, lines: tuple[str, ...], match: str
    ) -> None:
        """When a source has no {key}, a minor one or a repeat, source_keys should say which.

        Function under test: :func:`songsheets.compose.sections.source_keys`
        """
        # Arrange
        song = song_of(*lines)

        # Act & Assert
        with pytest.raises(ComposeError, match=match):
            source_keys(song)


class TestPackageExports:
    """Tests of the names :mod:`songsheets.compose` exports."""

    def test_what_a_source_can_build_is_public(self) -> None:
        """When a command asks what a source can build, compose should offer all four names.

        Function under test: :mod:`songsheets.compose`
        """
        # Arrange
        names = ("chart_keys", "has_chords", "has_words", "source_keys")

        # Act & Assert
        assert all(callable(getattr(compose, name)) for name in names)

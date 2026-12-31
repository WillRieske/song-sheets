"""Unit tests for :mod:`songsheets.compose.roadmap` (spec section 4.1, rows of 12.3)."""

import pytest

from songsheets.chordpro import Song
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.compose.roadmap import (
    Block,
    Marker,
    Resolver,
    RoadmapDrop,
    Token,
    congregation_order,
    doubled_note,
    kept_roadmap,
    named_groups,
    parse_roadmap,
    resolved_tokens,
    slide_order,
    split_blocks,
    unnamed_sections,
    words_drop,
)
from tests.compose_helpers import CHORUS_AFTER, section, song_of, split_verse

NONE: frozenset[int] = frozenset()


def song(roadmap: str | None, *parts: list[str]) -> Song:
    """Return a Lorem song with ``roadmap`` and the given sections."""
    head = ["{title: Lorem}"] + ([f"{{x_roadmap: {roadmap}}}"] if roadmap else [])
    return song_of(*head, *(line for part in parts for line in part))


VERSE_1 = section("verse", "Verse 1", "Lorem ipsum", "Dolor sit")
VERSE_2 = section("verse", "Verse 2", "Amet lorem", "Ipsum dolor")
CHORUS = section("chorus", "", "Dolor sit amet", "Lorem ipsum")
BRIDGE = section("bridge", "", "Excepteur sint")
VERSE_3 = section("verse", "Verse 3", "Lorem sit", "Amet ipsum")
VERSE_4 = section("verse", "Verse 4", "Sit lorem", "Dolor amet")
VERSE_5 = section("verse", "Verse 5", "Ipsum amet", "Sit dolor")

CHORUS_IN_TWO_KEYS = song_of(
    "{title: Lorem}",
    "{key: G}",
    "{x_roadmap: V1-C-V2-C}",
    *VERSE_1,
    *CHORUS,
    *VERSE_2,
    "{key: A}",
    *section("chorus", "", "Dolor sit amet", "Lorem ipsum"),
)
"""Verse 1, Chorus, Verse 2, then the same Chorus written again after a key change."""

THREE_SECTIONS = song(None, VERSE_1, VERSE_2, CHORUS)
"""Verse 1, Verse 2 and a Chorus, with no road map of its own."""

TWO_READINGS = song(
    None,
    section("verse", "Reading", "Lorem ipsum dolor"),
    VERSE_1,
    section("verse", "Reading", "Amet sit lorem"),
)
"""A Reading, Verse 1, and a second Reading with other words."""

TWO_CHORUSES = song(
    None,
    VERSE_1,
    section("chorus", "", "Dolor sit amet"),
    section("chorus", "", "Amet dolor sit"),
)
"""Verse 1, then two Choruses with different words (named Chorus and Chorus#2)."""


class TestParseRoadmap:
    """Tests of :func:`songsheets.compose.roadmap.parse_roadmap`."""

    def test_tokens_and_their_repeats(self) -> None:
        """When a road map is read, parse_roadmap should count each repeated letter.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("I-V1-CC-BBB-BBBB-PC-Int- V2 ")

        # Assert
        assert tokens == (
            Token("I", "I", 1),
            Token("V1", "V1", 1),
            Token("CC", "C", 2),
            Token("BBB", "B", 3),
            Token("BBBB", "B", 4),
            Token("PC", "PC", 1),
            Token("Int", "Int", 1),
            Token("V2", "V2", 1),
        )

    def test_a_mixed_starred_token_is_two_tokens(self) -> None:
        """When a token mixes plain and starred letters, parse_roadmap should split it.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("V1-CC*")

        # Assert
        assert [token.base for token in tokens] == ["V1", "C", "C*"]
        assert tokens[1:] == (Token("C", "C", 1, "CC*"), Token("C*", "C*", 1, "CC*"))

    def test_a_star_before_a_plain_letter_splits_too(self) -> None:
        """When a starred letter comes first, parse_roadmap should split it from the plain one.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("C*C")

        # Assert
        assert [token.base for token in tokens] == ["C*", "C"]
        assert {token.whole for token in tokens} == {"C*C"}

    def test_a_starred_letter_repeated_is_one_token_with_a_count(self) -> None:
        """When one starred letter is written twice, parse_roadmap should count it, not split it.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("C*C*-C*")

        # Assert
        assert tokens == (Token("C*C*", "C*", 2), Token("C*", "C*", 1))

    def test_a_starred_pre_chorus_stays_one_token(self) -> None:
        """When letters differ, parse_roadmap should keep ``PC*`` as one starred token.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap("PC*")

        # Assert
        assert tokens == (Token("PC*", "PC*", 1),)

    @pytest.mark.parametrize("text", ["C2C*", "CC*x", "C**C"])
    def test_a_starred_part_that_is_not_letters_and_stars_stays_one_token(self, text: str) -> None:
        """When a starred part is not only letters and stars, parse_roadmap should not split it.

        Function under test: :func:`songsheets.compose.roadmap.parse_roadmap`
        """
        # Arrange & Act
        tokens = parse_roadmap(text)

        # Assert
        assert tokens == (Token(text, text, 1),)


class TestResolverResolve:
    """Tests of :meth:`songsheets.compose.roadmap.Resolver.resolve`."""

    @pytest.mark.parametrize(
        ("labels", "token", "expected"),
        [
            pytest.param(["Chorus 2", "Ending", "Verse 3"], "C2", 0, id="C2 is Chorus 2"),
            pytest.param(["Chorus 2", "Ending", "Verse 3"], "E", 1, id="E is Ending"),
            pytest.param(["Verse", "Prechorus"], "P", 1, id="P is Prechorus too"),
            pytest.param(["Pre-Chorus 2", "Chorus 1"], "P2", 0, id="P2 is Pre-Chorus 2"),
            pytest.param(["Chorus 1", "Outro"], "O", 1, id="O is Outro"),
            pytest.param(["Verse", "Instrumental"], "I", 1, id="I is Instrumental too"),
            pytest.param(["Bridge 2", "Ending 2"], "B2", 0, id="B2 is Bridge 2"),
            pytest.param(["Verse 1", "Refrain"], "C", 1, id="C is the refrain with no chorus"),
            pytest.param(["Refrain", "Chorus"], "C", 1, id="C is the chorus when there is one"),
        ],
    )
    def test_table_tokens_find_their_label(
        self, labels: list[str], token: str, expected: int
    ) -> None:
        """When a token is in the table, resolve should find its labeled section, no guess.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", label, "Lorem ipsum") for label in labels]
        resolver = Resolver(song(None, *parts))

        # Act
        found = resolver.resolve(parse_roadmap(token)[0])

        # Assert
        assert found is not None and found.section == expected
        assert resolver.notes == []

    @pytest.mark.parametrize("token", ["I", "E", "O"])
    def test_intro_ending_or_outro_need_no_section(self, token: str) -> None:
        """When I, E or O has no section, resolve should give None and say so.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1))

        # Act
        found = resolver.resolve(Token(token, token, 1))

        # Assert
        assert found is None
        assert resolver.notes == [f"road map token {token} has no section, so it makes no slide"]

    @pytest.mark.parametrize("token", ["V2", "C", "B", "P"])
    def test_a_missing_sung_section_stops(self, token: str) -> None:
        """When a sung section is missing, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1))

        # Act & Assert
        with pytest.raises(ComposeError, match=f"road map token {token} names no section"):
            resolver.resolve(Token(token, token, 1))

    def test_initials_and_starts_are_matched_and_reported(self) -> None:
        """When PC, T and Int are not in the table, resolve should match labels and say so.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [
            section("verse", label, "Lorem ipsum") for label in ("Pre-Chorus", "Tag", "Interlude")
        ]
        resolver = Resolver(song(None, *parts))

        # Act
        found = [resolver.resolve(Token(text, text, 1)) for text in ("PC", "T", "Int")]

        # Assert
        assert [item.section if item else None for item in found] == [0, 1, 2]
        assert resolver.notes == [
            "road map token PC is taken to mean Pre-Chorus",
            "road map token T is taken to mean Tag",
            "road map token Int is taken to mean Interlude",
        ]

    def test_a_label_found_only_in_a_folder_chart_names_the_chart(self) -> None:
        """When only a folder chart has the section, resolve should name token, label, chart.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        charts = (FolderChart("Lorem - G.docx", ("Verse 1", "Tag")),)
        resolver = Resolver(song(None, VERSE_1), charts)

        # Act & Assert
        with pytest.raises(
            ComposeError, match=r"token T: .* no Tag section, but the chart Lorem - G.docx"
        ):
            resolver.resolve(Token("T", "T", 1))

    @pytest.mark.parametrize(
        ("labels", "message"),
        [
            pytest.param(["Verse 1"], "matches no section", id="no match anywhere"),
            pytest.param(["Turn", "Tag"], "matches more than one section", id="two matches"),
        ],
    )
    def test_no_match_or_two_matches_stop(self, labels: list[str], message: str) -> None:
        """When a token matches nothing, or two sections, resolve should stop and name it.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", label, "Lorem ipsum") for label in labels]
        resolver = Resolver(song(None, *parts))

        # Act & Assert
        with pytest.raises(ComposeError, match=f"road map token T {message}"):
            resolver.resolve(Token("T", "T", 1))

    def test_each_r_takes_the_next_reading(self) -> None:
        """When R comes twice, resolve should give the first reading, then the second.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        first = section("verse", "Reading", "Lorem ipsum")
        second = section("verse", "Reading", "Dolor sit")
        resolver = Resolver(song(None, VERSE_1, first, second))

        # Act
        found = [resolver.resolve(Token("R", "R", 1)) for _ in range(2)]

        # Assert
        assert [item.section if item else None for item in found] == [1, 2]

    @pytest.mark.parametrize(
        ("tokens", "message"),
        [
            pytest.param(["RR"], "a reading is not repeated", id="RR"),
            pytest.param(["R", "R"], "no Reading section is left", id="two R, one reading"),
        ],
    )
    def test_a_reading_is_not_repeated(self, tokens: list[str], message: str) -> None:
        """When R repeats or runs out of readings, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1, section("verse", "Reading", "Lorem")))
        parsed = [parse_roadmap(text)[0] for text in tokens]

        # Act & Assert
        with pytest.raises(ComposeError, match=message):
            for token in parsed:
                resolver.resolve(token)

    def test_a_numbered_r_names_the_reading_with_that_number(self) -> None:
        """When R2 is resolved, resolve should give Reading 2 and leave plain R the others.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", f"Reading {number}", "Lorem ipsum") for number in (1, 2, 3)]
        resolver = Resolver(song(None, *parts))

        # Act
        found = [resolver.resolve(parse_roadmap(text)[0]) for text in ("R2", "R", "R")]

        # Assert
        assert [item.section if item else None for item in found] == [1, 0, 2]
        assert resolver.notes == []

    @pytest.mark.parametrize(
        ("token", "message"),
        [
            pytest.param("R4", "road map token R4 names no section", id="no such number"),
            pytest.param("R2R2", "a reading is not repeated", id="repeated"),
        ],
    )
    def test_a_numbered_r_with_no_reading_or_repeated_stops(self, token: str, message: str) -> None:
        """When R<n> has no Reading <n>, or repeats, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", f"Reading {number}", "Lorem ipsum") for number in (1, 2)]
        resolver = Resolver(song(None, *parts))

        # Act & Assert
        with pytest.raises(ComposeError, match=message):
            resolver.resolve(parse_roadmap(token)[0])

    def test_a_star_names_the_label_with_a_star(self) -> None:
        """When C* is resolved, resolve should give Chorus*, and C the plain Chorus.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("chorus", label, "Dolor sit") for label in ("Chorus*", "Chorus")]
        resolver = Resolver(song(None, *parts))

        # Act
        found = [resolver.resolve(parse_roadmap(text)[0]) for text in ("C*", "C")]

        # Assert
        assert [item.section if item else None for item in found] == [0, 1]
        assert parse_roadmap("C*-C*C*") == (Token("C*", "C*", 1), Token("C*C*", "C*", 2))
        assert resolver.notes == []

    def test_a_star_with_no_such_label_stops(self) -> None:
        """When C* has no Chorus* or Chorus section, resolve should stop and name the token.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1))

        # Act & Assert
        with pytest.raises(ComposeError, match=r"road map token C\* names no section"):
            resolver.resolve(Token("C*", "C*", 1))

    def test_a_table_letter_takes_the_first_kept_section_with_its_label(self) -> None:
        """When the first of two choruses is skipped, resolve should give the second.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        again = section("chorus", "", "Dolor, sit amet")
        source = song(None, VERSE_1, CHORUS, again)
        resolver = Resolver(source, skipped=frozenset({1}))

        # Act
        found = resolver.resolve(Token("C", "C", 1))

        # Assert
        assert found is not None and found.section == 2

    def test_a_table_letter_with_every_copy_skipped_still_names_one(self) -> None:
        """When every chorus is skipped, resolve should still name the first, to be dropped.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1, CHORUS), skipped=frozenset({1}))

        # Act
        found = resolver.resolve(Token("C", "C", 1))

        # Assert
        assert found is not None and found.section == 1

    def test_a_guess_ignores_a_skipped_section(self) -> None:
        """When T fits Tag and a skipped Turn, resolve should take Tag without stopping.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", label, "Lorem ipsum") for label in ("Turn", "Tag")]
        resolver = Resolver(song(None, *parts), skipped=frozenset({0}))

        # Act
        found = resolver.resolve(Token("T", "T", 1))

        # Assert
        assert found is not None and found.section == 1
        assert resolver.notes == ["road map token T is taken to mean Tag"]

    def test_a_guess_among_only_skipped_sections_names_the_skipped_one(self) -> None:
        """When the only match for T is skipped, resolve should name it so it is dropped.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        source = song(None, VERSE_1, section("verse", "Tag", "Lorem"))
        resolver = Resolver(source, skipped=frozenset({1}))

        # Act
        found = resolver.resolve(Token("T", "T", 1))

        # Assert
        assert found is not None and found.section == 1

    def test_the_same_note_is_given_once(self) -> None:
        """When I, E and a guess repeat, resolve should report each note once.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, VERSE_1, section("verse", "Tag", "Lorem")))

        # Act
        for text in ("I", "I", "E", "E", "T", "T"):
            resolver.resolve(Token(text, text, 1))

        # Assert
        assert resolver.notes == [
            "road map token I has no section, so it makes no slide",
            "road map token E has no section, so it makes no slide",
            "road map token T is taken to mean Tag",
        ]

    def test_a_starred_token_finds_the_starred_section(self) -> None:
        """When the song has a starred chorus, resolve should find it for ``C*``, with no note.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(
            song(
                None,
                section("chorus", "Chorus", "Lorem ipsum"),
                section("chorus", "Chorus*", "Amet"),
            )
        )

        # Act
        found = resolver.resolve(Token("C*", "C*", 1))

        # Assert
        assert found is not None and found.section == 1
        assert resolver.notes == []

    @pytest.mark.parametrize(
        ("token", "label", "name"),
        [
            pytest.param("C*", "Chorus", "Chorus", id="a starred chorus token, a plain chorus"),
            pytest.param("PC*", "Pre-Chorus", "Pre-Chorus", id="a starred pre-chorus token"),
        ],
    )
    def test_a_starred_token_with_no_starred_section_means_the_plain_one(
        self, token: str, label: str, name: str
    ) -> None:
        """When no section is starred, resolve should take the plain section and say so.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(song(None, section("verse", label, "Lorem ipsum")))

        # Act
        found = resolver.resolve(Token(token, token, 1))

        # Assert
        assert found is not None and found.section == 0
        assert resolver.notes == [f"road map token {token} is taken to mean {name}"]

    def test_a_starred_abbreviation_names_the_starred_label_only(self) -> None:
        """When a plain and a starred label share initials, resolve should give PC* the starred.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        resolver = Resolver(
            song(
                None,
                section("verse", "Pre-Chorus", "Lorem ipsum"),
                section("verse", "Pre-Chorus*", "Dolor sit"),
            )
        )

        # Act
        found = resolver.resolve(Token("PC*", "PC*", 1))

        # Assert
        assert found is not None and found.section == 1
        assert resolver.notes == ["road map token PC* is taken to mean Pre-Chorus*"]

    @pytest.mark.parametrize(
        ("tokens", "expected"),
        [(["R2", "R2"], [1, 1]), (["R", "R", "R2"], [0, 1, 1])],
        ids=["named twice", "named after plain R took it"],
    )
    def test_a_reading_already_taken_is_not_taken_again(
        self, tokens: list[str], expected: list[int]
    ) -> None:
        """When R2 names a reading already taken, resolve should still give its section.

        Function under test: :meth:`songsheets.compose.roadmap.Resolver.resolve`
        """
        # Arrange
        parts = [section("verse", f"Reading {number}", "Lorem ipsum") for number in (1, 2)]
        resolver = Resolver(song(None, *parts))

        # Act
        found = [resolver.resolve(Token(text, text, 1)) for text in tokens]

        # Assert
        assert [item.section if item else None for item in found] == expected


class TestResolvedTokens:
    """Tests of :func:`songsheets.compose.roadmap.resolved_tokens`."""

    def test_each_token_comes_with_its_section(self) -> None:
        """When every token names a section, resolved_tokens should pair each with its section.

        Function under test: :func:`songsheets.compose.roadmap.resolved_tokens`
        """
        # Arrange
        source = song("V1-C", VERSE_1, CHORUS)

        # Act
        found = list(resolved_tokens(Resolver(source), "V1-C"))

        # Assert
        assert [(token.text, item.section) for token, item in found if item] == [
            ("V1", 0),
            ("C", 1),
        ]

    def test_a_token_that_names_nothing_raises_unless_lenient(self) -> None:
        """When a token names no section, resolved_tokens should raise, or give None if lenient.

        Function under test: :func:`songsheets.compose.roadmap.resolved_tokens`
        """
        # Arrange
        source = song("V1-B", VERSE_1, CHORUS)

        # Act
        lenient = [item for _, item in resolved_tokens(Resolver(source), "V1-B", lenient=True)]

        # Assert
        assert [item is None for item in lenient] == [False, True]
        with pytest.raises(ComposeError, match="road map token B"):
            list(resolved_tokens(Resolver(source), "V1-B"))


class TestNamedGroups:
    """Tests of :func:`songsheets.compose.roadmap.named_groups`."""

    def test_the_groups_the_road_map_names(self) -> None:
        """When the road map names two sections of three, named_groups should give their groups.

        Function under test: :func:`songsheets.compose.roadmap.named_groups`
        """
        # Arrange
        source = song("V1-C", VERSE_1, VERSE_2, CHORUS)

        # Act & Assert
        assert named_groups(source, NONE) == frozenset({0, 2})

    @pytest.mark.parametrize(
        "roadmap", [None, "V1-B"], ids=["no road map", "a token naming nothing"]
    )
    def test_a_missing_or_unreadable_road_map_gives_none(self, roadmap: str | None) -> None:
        """When there is no road map or one that cannot be read, named_groups should give None.

        Function under test: :func:`songsheets.compose.roadmap.named_groups`
        """
        # Arrange
        source = song(roadmap, VERSE_1, CHORUS)

        # Act & Assert
        assert named_groups(source, NONE) is None


class TestKeptRoadmap:
    """Tests of :func:`songsheets.compose.roadmap.kept_roadmap`."""

    def test_a_skipped_section_loses_its_tokens(self) -> None:
        """When the bridge is skipped, kept_roadmap should drop its letters.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-C-B-C-BB", VERSE_1, CHORUS, BRIDGE)

        # Act
        kept = kept_roadmap(source, frozenset({2}))

        # Assert
        assert kept == "V1-C-C"

    def test_a_token_with_no_section_is_kept_on_a_chart(self) -> None:
        """When a token names nothing, kept_roadmap should keep it: charts still build.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-V2-X", VERSE_1)

        # Act
        kept = kept_roadmap(source, NONE)

        # Assert
        assert kept == "V1-V2-X"

    def test_a_token_names_the_kept_copy_of_a_section_written_twice(self) -> None:
        """When the first of two choruses is skipped, kept_roadmap should keep both C tokens.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        again = section("chorus", "", "Dolor sit lorem")
        source = song("V1-C-V2-C", VERSE_1, CHORUS, VERSE_2, again)

        # Act
        kept = kept_roadmap(source, frozenset({1}))

        # Assert
        assert kept == "V1-C-V2-C"

    def test_a_road_map_with_every_token_removed_is_none(self) -> None:
        """When every token is skipped, kept_roadmap should give None, not an empty text.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("B", VERSE_1, BRIDGE)

        # Act
        kept = kept_roadmap(source, frozenset({1}))

        # Assert
        assert kept is None

    def test_a_mixed_starred_token_prints_as_written_when_all_is_kept(self) -> None:
        """When no section of a mixed token is skipped, kept_roadmap should print it as written.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-CC*", VERSE_1, CHORUS, section("chorus", "Chorus*", "Amet"))

        # Act
        kept = kept_roadmap(source, NONE)

        # Assert
        assert kept == "V1-CC*"

    def test_a_mixed_starred_token_loses_only_its_skipped_part(self) -> None:
        """When the starred chorus is skipped, kept_roadmap should keep the plain part only.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = song("V1-CC*", VERSE_1, CHORUS, section("chorus", "Chorus*", "Amet"))

        # Act
        kept = kept_roadmap(source, frozenset({2}))

        # Assert
        assert kept == "V1-C"

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param({0, 1}, "C", id="both parts skipped: V3 goes"),
            pytest.param({1}, "V3-C", id="the second part alone: V3 stays"),
        ],
    )
    def test_one_token_stands_for_both_parts(self, skipped: set[int], expected: str) -> None:
        """When a verse has two parts, kept_roadmap should drop V3 only when both are skipped.

        Function under test: :func:`songsheets.compose.roadmap.kept_roadmap`
        """
        # Arrange
        source = split_verse(roadmap="V3-C", after=CHORUS_AFTER)

        # Act
        kept = kept_roadmap(source, frozenset(skipped))

        # Assert
        assert kept == expected


class TestSplitBlocks:
    """Tests of :func:`songsheets.compose.roadmap.split_blocks`."""

    @pytest.mark.parametrize(
        ("count", "expected"),
        [
            (0, []),
            (1, [1]),
            (3, [3]),
            (4, [4]),
            (5, [5]),
            (6, [6]),
            (7, [4, 3]),
            (8, [4, 4]),
            (9, [4, 5]),
        ],
    )
    def test_block_sizes(self, count: int, expected: list[int]) -> None:
        """When a section of some length is cut, split_blocks should give spec 12.4's sizes.

        Function under test: :func:`songsheets.compose.roadmap.split_blocks`
        """
        # Arrange
        lines = tuple(f"lorem {number}" for number in range(count))

        # Act
        blocks = split_blocks(lines)

        # Assert
        assert [len(block) for block in blocks] == expected


def shape(items: tuple[Block | Marker, ...]) -> list[str]:
    """Return slide items as short text: a block's first line (bold marked *), or a marker."""
    return [
        item.text if isinstance(item, Marker) else ("*" if item.bold else "") + item.lines[0]
        for item in items
    ]


class TestSlideOrder:
    """Tests of :func:`songsheets.compose.roadmap.slide_order`."""

    @pytest.mark.parametrize(
        ("roadmap", "expected"),
        [
            pytest.param(
                "I-V1-C-V2-CC-B-C",
                [
                    "Lorem ipsum",
                    "*Dolor sit amet",
                    "Amet lorem",
                    "(Chorus x2)",
                    "Excepteur sint",
                    "(Chorus)",
                ],
                id="first time words, later markers",
            ),
            pytest.param(
                "V1-CC-V2-C",
                ["Lorem ipsum", "*Dolor sit amet", "(x2)", "Amet lorem", "(Chorus)"],
                id="doubled the first time: x2 under the words",
            ),
            pytest.param(
                "V1-C-V1",
                ["Lorem ipsum", "*Dolor sit amet", "(Verse 1)"],
                id="any section gets a marker",
            ),
            pytest.param(
                "V1-C-B-C-BB",
                ["Lorem ipsum", "*Dolor sit amet", "Excepteur sint", "(Chorus)", "(Bridge x2)"],
                id="doubled bridge after its words",
            ),
            pytest.param(
                "V1-C-BBB-C-BBB",
                [
                    "Lorem ipsum",
                    "*Dolor sit amet",
                    "Excepteur sint",
                    "(x3)",
                    "(Chorus)",
                    "(Bridge x3)",
                ],
                id="three times",
            ),
        ],
    )
    def test_road_map_order(self, roadmap: str, expected: list[str]) -> None:
        """When a road map is walked, slide_order should print words once and markers after.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(roadmap, VERSE_1, VERSE_2, CHORUS, BRIDGE)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == expected

    def test_a_long_doubled_section_gets_x2_under_its_last_block(self) -> None:
        """When an eight-line chorus is doubled, slide_order should put (x2) after block two.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        eight = section("chorus", "", *(f"Dolor sit {number}" for number in range(8)))
        source = song("V1-CC", VERSE_1, eight)

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert [type(item).__name__ for item in items] == ["Block", "Block", "Block", "Marker"]
        assert items[-1] == Marker("(x2)")

    def test_a_section_with_no_words_makes_nothing(self) -> None:
        """When the road map names an instrumental with chords only, slide_order should skip it.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        intro = section("verse", "Interlude", "[G] [C] | [D]")
        source = song("V1-Int-V1", VERSE_1, intro)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "(Verse 1)"]

    def test_no_road_map_prints_each_section_once_in_order(self) -> None:
        """When the source has no road map, slide_order should print each section in order.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(None, VERSE_1, CHORUS, VERSE_2)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem"]
        assert notes == [
            "the song source has no road map: each section is printed once, in the order written"
        ]

    def test_a_refrain_is_the_chorus_and_bold(self) -> None:
        """When C names a Refrain, slide_order should print it bold with no guess reported.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        refrain = section("chorus", "Refrain", "Dolor sit amet")
        source = song("V1-C-V2", VERSE_1, refrain, VERSE_2)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem"]
        assert notes == []

    def test_a_reading_prints_whole_on_one_slide_each_time(self) -> None:
        """When R names a nine-line reading, slide_order should print it as one regular block.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        nine = section("verse", "Reading", *(f"Lorem ipsum {number}" for number in range(9)))
        other = section("verse", "Reading", "Dolor sit")
        source = song("V1-R-C-R", VERSE_1, nine, CHORUS, other)

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert [len(item.lines) for item in items if isinstance(item, Block)] == [2, 9, 2, 1]
        assert not any(isinstance(item, Marker) for item in items)
        assert not items[1].bold  # type: ignore[union-attr]

    def test_a_skipped_bridge_makes_no_slide_and_no_error(self) -> None:
        """When the bridge is skipped, slide_order should drop its tokens without an error.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-C-B-C", VERSE_1, CHORUS, BRIDGE)

        # Act
        items = slide_order(source, frozenset({2}), (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "(Chorus)"]

    def test_a_chorus_written_twice_is_printed_once(self) -> None:
        """When a key change writes the chorus twice, slide_order should print it once.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = CHORUS_IN_TWO_KEYS

        # Act
        items = slide_order(source, NONE, (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit amet", "Amet lorem", "(Chorus)"]

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param(
                {1},
                ["Lorem ipsum", "*Dolor sit amet", "Amet lorem", "(Chorus)"],
                id="one copy left",
            ),
            pytest.param({1, 3}, ["Lorem ipsum", "Amet lorem"], id="both copies skipped"),
        ],
    )
    def test_the_chorus_goes_only_when_every_copy_is_skipped(
        self, skipped: set[int], expected: list[str]
    ) -> None:
        """When copies of a twice-written chorus are skipped, slide_order should follow D27.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = CHORUS_IN_TWO_KEYS

        # Act
        items = slide_order(source, frozenset(skipped), (), [])

        # Assert
        assert shape(items) == expected

    def test_a_skipped_first_chorus_leaves_the_second_on_the_sheet(self) -> None:
        """When the first of two different choruses is skipped, slide_order prints the second.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        again = section("chorus", "", "Dolor sit lorem")
        source = song("V1-C-V2-C", VERSE_1, CHORUS, VERSE_2, again)

        # Act
        items = slide_order(source, frozenset({1}), (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*Dolor sit lorem", "Amet lorem", "(Chorus)"]

    def test_a_skipped_first_copy_prints_the_kept_copys_words(self) -> None:
        """When the first copy of a chorus is skipped, slide_order should print the kept copy.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        again = section("chorus", "", "DOLOR, sit amet!", "Lorem ipsum")
        source = song("V1-C", VERSE_1, CHORUS, again)

        # Act
        items = slide_order(source, frozenset({1}), (), [])

        # Assert
        assert shape(items) == ["Lorem ipsum", "*DOLOR, sit amet!"]

    def test_a_numbered_reading_and_a_starred_chorus_are_named(self) -> None:
        """When the road map has R2 and C*, slide_order should print those sections.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        parts = [
            section("verse", "Reading 1", "Lorem one"),
            section("verse", "Reading 2", "Lorem two"),
            section("chorus", "Chorus*", "Dolor starred"),
        ]
        source = song("R2-C*-R", *parts)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == ["Lorem two", "*Dolor starred", "Lorem one"]
        assert notes == []

    def test_a_guessed_token_is_reported_in_the_notes(self) -> None:
        """When T is matched to Tag by a guess, slide_order should pass the note on.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-T", VERSE_1, section("verse", "Tag", "Dolor sit"))
        notes: list[str] = []

        # Act
        slide_order(source, NONE, (), notes)

        # Assert
        assert notes == ["road map token T is taken to mean Tag"]

    def test_two_choruses_with_different_words_stop(self) -> None:
        """When two kept choruses differ in words, slide_order should stop and name the label.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        other = section("chorus", "", "Dolor sit lorem")
        source = song("V1-C", VERSE_1, CHORUS, other)

        # Act & Assert
        with pytest.raises(ComposeError, match="labeled Chorus"):
            slide_order(source, NONE, (), [])

    def test_a_road_map_naming_only_sections_with_no_words_stops(self) -> None:
        """When the road map names only a chords-only section, slide_order should say so.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        interlude = section("verse", "Interlude", "[G] [C] | [D]")
        source = song("Int", VERSE_1, interlude)

        # Act & Assert
        with pytest.raises(ComposeError, match="no section the road map names has words"):
            slide_order(source, NONE, (), [])

    def test_a_song_with_no_words_and_no_road_map_stops(self) -> None:
        """When no section has words and there is no road map, slide_order should stop.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(None, section("verse", "Interlude", "[G] [C] | [D]"))

        # Act & Assert
        with pytest.raises(ComposeError, match="no section of the song source has words"):
            slide_order(source, NONE, (), [])

    def test_a_section_the_road_map_never_names_gets_a_note(self) -> None:
        """When the bridge is not in the road map, slide_order should note it by its label.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-C", VERSE_1, CHORUS, BRIDGE)
        notes: list[str] = []

        # Act
        slide_order(source, NONE, (), notes)

        # Assert
        assert notes == ["Bridge is not in the road map, so it has no slide"]

    def test_only_a_kept_section_with_words_that_is_not_named_gets_a_note(self) -> None:
        """When unnamed sections are skipped or have no words, slide_order should not note them.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        interlude = section("verse", "Interlude", "[G] [C]")
        source = song("V1", VERSE_1, VERSE_2, BRIDGE, interlude)
        notes: list[str] = []

        # Act
        slide_order(source, frozenset({1}), (), notes)

        # Assert
        assert notes == ["Bridge is not in the road map, so it has no slide"]

    def test_a_road_map_naming_every_section_needs_no_note(self) -> None:
        """When every section is named, slide_order should add no note.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-V2", VERSE_1, VERSE_2)
        notes: list[str] = []

        # Act
        slide_order(source, NONE, (), notes)

        # Assert
        assert notes == []

    def test_a_chorus_written_twice_and_named_needs_no_note(self) -> None:
        """When a chorus is written twice and named, slide_order should not call it unnamed.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        again = section("chorus", "", "DOLOR sit amet", "Lorem ipsum")
        source = song("V1-C", VERSE_1, CHORUS, again)
        notes: list[str] = []

        # Act
        slide_order(source, NONE, (), notes)

        # Assert
        assert notes == []

    def test_a_mixed_starred_token_prints_both_sections(self) -> None:
        """When the song has both choruses, slide_order should print each for ``CC*``.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song(
            "V1-C-V2-CC*",
            VERSE_1,
            CHORUS,
            VERSE_2,
            section("chorus", "Chorus*", "Amet dolor"),
        )
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == [
            "Lorem ipsum",
            "*Dolor sit amet",
            "Amet lorem",
            "(Chorus)",
            "*Amet dolor",
        ]
        assert notes == []

    def test_a_mixed_starred_token_with_no_starred_section_builds_with_a_note(self) -> None:
        """When no chorus is starred, slide_order should still build and say what ``C*`` meant.

        Function under test: :func:`songsheets.compose.roadmap.slide_order`
        """
        # Arrange
        source = song("V1-C-V2-CC*", VERSE_1, CHORUS, VERSE_2)
        notes: list[str] = []

        # Act
        items = slide_order(source, NONE, (), notes)

        # Assert
        assert shape(items) == [
            "Lorem ipsum",
            "*Dolor sit amet",
            "Amet lorem",
            "(Chorus)",
            "(Chorus)",
        ]
        assert notes == ["road map token C* is taken to mean Chorus"]


class TestCongregationOrder:
    """Tests of :func:`songsheets.compose.roadmap.congregation_order`."""

    def test_first_sung_order_then_unnamed_sections(self) -> None:
        """When the road map never names the bridge, congregation_order should put it last.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song("V1-C-V2-C", VERSE_1, VERSE_2, CHORUS, BRIDGE)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == [
            "Lorem ipsum",
            "Dolor sit amet",
            "Amet lorem",
            "Excepteur sint",
        ]
        assert [block.bold for block in blocks] == [False, False, False, False]

    def test_an_eight_line_verse_stays_one_block(self) -> None:
        """When a verse has eight lines, congregation_order should keep it one block.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        eight = section("verse", "Verse 1", *(f"Lorem {number}" for number in range(8)))
        source = song("V1", eight)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [len(block.lines) for block in blocks] == [8]

    def test_a_reading_not_in_the_road_map_stays_in_its_place(self) -> None:
        """When a reading sits between the verses unnamed, congregation_order should keep it there.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        reading = section("verse", "Reading", "Dolor amet")
        source = song("V1-V2", VERSE_1, reading, VERSE_2)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Lorem ipsum", "Dolor amet", "Amet lorem"]

    def test_no_road_map_is_the_order_written(self) -> None:
        """When there is no road map, congregation_order should use the order written.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song(None, CHORUS, VERSE_1)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Dolor sit amet", "Lorem ipsum"]

    def test_two_choruses_with_different_words_stop(self) -> None:
        """When two choruses differ in words, congregation_order should stop and name it.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        other = section("chorus", "", "Dolor sit lorem")
        source = song("V1-C", VERSE_1, CHORUS, other)

        # Act & Assert
        with pytest.raises(ComposeError, match="labeled Chorus"):
            congregation_order(source, NONE, (), [])

    def test_a_skipped_unnamed_section_is_left_out(self) -> None:
        """When an unnamed section is skipped, congregation_order should leave it out.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song("V1", VERSE_1, VERSE_2, BRIDGE)

        # Act
        blocks = congregation_order(source, frozenset({1}), (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Lorem ipsum", "Excepteur sint"]

    def test_an_unnamed_section_written_twice_prints_the_kept_copy(self) -> None:
        """When the first copy of an unnamed chorus is skipped, the kept copy is printed.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        again = section("chorus", "", "DOLOR, sit amet!", "Lorem ipsum")
        source = song("V1", VERSE_1, CHORUS, again)

        # Act
        blocks = congregation_order(source, frozenset({1}), (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Lorem ipsum", "DOLOR, sit amet!"]

    def test_a_named_section_written_twice_prints_the_kept_copy(self) -> None:
        """When the first copy of a named chorus is skipped, the kept copy is printed.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        again = section("chorus", "", "DOLOR, sit amet!", "Lorem ipsum")
        source = song("V1-C", VERSE_1, CHORUS, again)

        # Act
        blocks = congregation_order(source, frozenset({1}), (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == ["Lorem ipsum", "DOLOR, sit amet!"]

    def test_two_unnamed_readings_after_one_section_keep_their_order(self) -> None:
        """When two readings follow a verse unnamed, congregation_order keeps them in order.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        first = section("verse", "Reading 1", "Dolor one")
        second = section("verse", "Reading 2", "Dolor two")
        source = song("V1-V2", VERSE_1, first, second, VERSE_2)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == [
            "Lorem ipsum",
            "Dolor one",
            "Dolor two",
            "Amet lorem",
        ]

    def test_a_reading_written_before_every_named_section_stays_first(self) -> None:
        """When readings come before the first named section, congregation_order keeps them first.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        first = section("verse", "Reading 1", "Dolor one")
        second = section("verse", "Reading 2", "Dolor two")
        source = song("V1-V2", first, second, VERSE_1, VERSE_2)

        # Act
        blocks = congregation_order(source, NONE, (), [])

        # Assert
        assert [block.lines[0] for block in blocks] == [
            "Dolor one",
            "Dolor two",
            "Lorem ipsum",
            "Amet lorem",
        ]

    def test_a_song_with_no_words_stops(self) -> None:
        """When no section has words, congregation_order should stop.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song("Int", section("verse", "Interlude", "[G] [C] | [D]"))

        # Act & Assert
        with pytest.raises(ComposeError, match="no section of the song source has words"):
            congregation_order(source, NONE, (), [])

    def test_road_map_notes_are_passed_on(self) -> None:
        """When a token is guessed, congregation_order should pass the note on.

        Function under test: :func:`songsheets.compose.roadmap.congregation_order`
        """
        # Arrange
        source = song("V1-T", VERSE_1, section("verse", "Tag", "Dolor sit"))
        notes: list[str] = []

        # Act
        congregation_order(source, NONE, (), notes)

        # Assert
        assert notes == ["road map token T is taken to mean Tag"]


class TestUnnamedSections:
    """Tests of :func:`songsheets.compose.roadmap.unnamed_sections`."""

    @pytest.mark.parametrize(
        ("source", "roadmap", "skip", "names"),
        [
            pytest.param(THREE_SECTIONS, "V1-V1-C", (), ("Verse 2",), id="a verse twice"),
            pytest.param(THREE_SECTIONS, "V1-C-V2-C", (), (), id="every section"),
            pytest.param(CHORUS_IN_TWO_KEYS, "V1-C-V2-C", (), (), id="chorus in two keys"),
            pytest.param(CHORUS_IN_TWO_KEYS, "V1-C", (), ("Verse 2",), id="the group stays"),
            pytest.param(THREE_SECTIONS, "V1-C-V2-C", ("Chorus",), (), id="skipped and named"),
            pytest.param(THREE_SECTIONS, "V1-V2", ("Chorus",), ("Chorus",), id="in both"),
            pytest.param(TWO_CHORUSES, "V1-C", ("Chorus",), ("Chorus",), id="skip picks the copy"),
            pytest.param(TWO_READINGS, "R-V1", ("Reading",), ("Reading",), id="R takes a kept one"),
            pytest.param(
                THREE_SECTIONS, "V2", (), ("Verse 1", "Chorus"), id="two dropped, in written order"
            ),
        ],
    )
    def test_names_the_sections_no_token_names(
        self, source: Song, roadmap: str, skip: tuple[str, ...], names: tuple[str, ...]
    ) -> None:
        """When a road map leaves sections out, unnamed_sections should name them by group.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(source, roadmap, skip)

        # Assert
        assert drop == RoadmapDrop(names, ())

    @pytest.mark.parametrize(
        ("skip", "names"),
        [
            pytest.param((), (), id="both choruses named"),
            pytest.param(("Chorus*",), (), id="the starred chorus skipped, still named"),
        ],
    )
    def test_a_mixed_starred_token_names_both_sections(
        self, skip: tuple[str, ...], names: tuple[str, ...]
    ) -> None:
        """When a road map has ``CC*``, unnamed_sections should count both choruses as named.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange
        source = song(None, VERSE_1, CHORUS, section("chorus", "Chorus*", "Amet dolor"))

        # Act
        drop = unnamed_sections(source, "V1-CC*", skip)

        # Assert
        assert drop == RoadmapDrop(names, ())

    @pytest.mark.parametrize(
        ("roadmap", "note"),
        [
            ("V1-V2-Chor", "road map token Chor is taken to mean Chorus"),
            ("V1-V2-C-I", "road map token I has no section, so it makes no slide"),
        ],
    )
    def test_a_guess_or_a_missing_instrumental_is_a_note(self, roadmap: str, note: str) -> None:
        """When a token is guessed or names no instrumental, unnamed_sections should note it.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(THREE_SECTIONS, roadmap)

        # Assert
        assert drop.notes == (note,)

    def test_a_token_that_is_a_label_in_full_is_no_guess(self) -> None:
        """When every token is a section's full label, unnamed_sections should note no guess.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(THREE_SECTIONS, "Verse 1-Chorus-Verse 2")

        # Assert
        assert drop == RoadmapDrop((), ())

    def test_a_drop_and_a_note_come_together(self) -> None:
        """When a road map drops a section and guesses a token, unnamed_sections should give both.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act
        drop = unnamed_sections(THREE_SECTIONS, "V1-Chor")

        # Assert
        assert drop == RoadmapDrop(("Verse 2",), ("road map token Chor is taken to mean Chorus",))

    def test_a_token_that_names_no_section_is_an_error(self) -> None:
        """When a token names no section, unnamed_sections should raise, naming the token.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="road map token V5 names no section"):
            unnamed_sections(THREE_SECTIONS, "V1-V5-C")

    @pytest.mark.parametrize(
        ("roadmap", "skip"),
        [("V1", ("Verse 1",)), ("V1-V2-C", ("Verse 1", "Verse 2", "Chorus"))],
    )
    def test_nothing_left_is_an_error(self, roadmap: str, skip: tuple[str, ...]) -> None:
        """When the road map and skip leave no section, unnamed_sections should raise.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="the road map and skip leave no section"):
            unnamed_sections(THREE_SECTIONS, roadmap, skip)

    def test_a_skip_name_that_matches_nothing_is_an_error(self) -> None:
        """When skip names no section, unnamed_sections should raise, naming the skip name.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="--skip Nope: the song has no section"):
            unnamed_sections(THREE_SECTIONS, "V1", ("Nope",))

    @pytest.mark.parametrize(
        ("roadmap", "names"),
        [
            pytest.param("V3-C", (), id="V3 names both parts"),
            pytest.param("C", ("Verse 3", "Verse 3#2"), id="left out, both parts"),
        ],
    )
    def test_a_service_road_map_names_or_leaves_out_both_parts(
        self, roadmap: str, names: tuple[str, ...]
    ) -> None:
        """When a service line gives a road map, unnamed_sections should treat parts as one.

        Function under test: :func:`songsheets.compose.roadmap.unnamed_sections`
        """
        # Arrange
        source = split_verse(roadmap="V3-C", after=CHORUS_AFTER)

        # Act
        dropped = unnamed_sections(source, roadmap)

        # Assert
        assert dropped.names == names


class TestWordsDrop:
    """Tests of :func:`songsheets.compose.roadmap.words_drop`."""

    def test_names_the_sections_the_words_leave_out(self) -> None:
        """When the words name some sections, words_drop should drop the rest.

        Function under test: :func:`songsheets.compose.roadmap.words_drop`
        """
        # Arrange & Act
        drop = words_drop(THREE_SECTIONS, "V2-C")

        # Assert
        assert drop == RoadmapDrop(("Verse 1",), ())

    def test_a_token_matched_by_a_guess_gives_its_note(self) -> None:
        """When a token is a guess, words_drop should return the note it makes.

        Function under test: :func:`songsheets.compose.roadmap.words_drop`
        """
        # Arrange & Act
        drop = words_drop(THREE_SECTIONS, "V1-V2-Chor")

        # Assert
        assert drop.notes == ("road map token Chor is taken to mean Chorus",)

    def test_a_token_that_names_no_section_raises(self) -> None:
        """When a token names no section, words_drop should raise.

        Function under test: :func:`songsheets.compose.roadmap.words_drop`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError):
            words_drop(THREE_SECTIONS, "V5")

    def test_a_token_naming_a_skipped_section_raises(self) -> None:
        """When a token names a section that skip leaves out, words_drop should raise.

        Function under test: :func:`songsheets.compose.roadmap.words_drop`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="V2 names Verse 2, which skip leaves out"):
            words_drop(THREE_SECTIONS, "V1-V2", ("Verse 2",))

    def test_a_token_picks_the_chorus_skip_leaves_in(self) -> None:
        """When one of two choruses is skipped, a C token should pick the other without error.

        Function under test: :func:`songsheets.compose.roadmap.words_drop`
        """
        # Arrange & Act
        drop = words_drop(TWO_CHORUSES, "V1-C", ("Chorus",))

        # Assert
        assert drop == RoadmapDrop(("Chorus",), ())


class TestDoubledNote:
    """Tests of :func:`songsheets.compose.roadmap.doubled_note`."""

    def test_a_skip_that_doubles_the_chorus_is_noted(self) -> None:
        """When skipping a verse leaves the chorus twice running, doubled_note should say so.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song("V3-C-V4-C-V5", VERSE_3, CHORUS, VERSE_4, VERSE_5)

        # Act
        note = doubled_note(source, frozenset({2}))

        # Assert
        assert note == (
            "skipping Verse 4 leaves C twice running in the road map (V3-C-C-V5); to change it, "
            "give the whole road map (roadmap ... on the service line)"
        )

    @pytest.mark.parametrize(
        ("roadmap", "skipped"),
        [
            pytest.param("V3-CC-V4-V5", {2}, id="the source doubles it as CC"),
            pytest.param("V3-C-C-V4-V5", {2}, id="the source doubles it as C-C"),
            pytest.param("V3-C-V4-C-V5", {3}, id="the skip is another section"),
            pytest.param("V3-C-V4-V5", {3}, id="the skip leaves no repeat"),
            pytest.param("V3-CC*-V4-V5", {2}, id="the source doubles a mixed token"),
        ],
    )
    def test_a_skip_that_doubles_nothing_gives_no_note(
        self, roadmap: str, skipped: set[int]
    ) -> None:
        """When no new repeat appears, doubled_note should give None.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song(roadmap, VERSE_3, CHORUS, VERSE_4, VERSE_5)

        # Act & Assert
        assert doubled_note(source, frozenset(skipped)) is None

    def test_a_mixed_token_is_read_by_its_tokens(self) -> None:
        """When a skip puts the chorus before a mixed CC* token, doubled_note should note it.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song("V3-C-V4-CC*-V5", VERSE_3, CHORUS, VERSE_4, VERSE_5)

        # Act
        note = doubled_note(source, frozenset({2}))

        # Assert
        assert note is not None
        assert "leaves C twice running in the road map (V3-C-CC*-V5)" in note

    def test_a_song_with_no_road_map_gives_no_note(self) -> None:
        """When the source has no road map, doubled_note should give None.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song(None, VERSE_3, CHORUS, VERSE_4)

        # Act & Assert
        assert doubled_note(source, frozenset({2})) is None

    def test_only_a_chorus_is_noted(self) -> None:
        """When skipping the chorus leaves a verse twice running, doubled_note should give None.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song("V3-C-V3-C-V3", VERSE_3, CHORUS)

        # Act & Assert
        assert doubled_note(source, frozenset({1})) is None

    def test_a_run_of_three_is_counted(self) -> None:
        """When a skip leaves the chorus three times running, doubled_note should say 3 times.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song("V3-C-V4-CC-V5", VERSE_3, CHORUS, VERSE_4, VERSE_5)

        # Act
        note = doubled_note(source, frozenset({2}))

        # Assert
        assert note is not None
        assert note.startswith("skipping Verse 4 leaves C 3 times running in the road map (")

    def test_several_places_are_counted(self) -> None:
        """When a skip doubles the chorus in two places, doubled_note should say how many.

        Function under test: :func:`songsheets.compose.roadmap.doubled_note`
        """
        # Arrange
        source = song("V3-C-V4-C-V5-C-V4-C", VERSE_3, CHORUS, VERSE_4, VERSE_5)

        # Act
        note = doubled_note(source, frozenset({2}))

        # Assert
        assert note is not None
        assert "leaves C twice running in the road map, in 2 places (V3-C-C-V5-C-C);" in note

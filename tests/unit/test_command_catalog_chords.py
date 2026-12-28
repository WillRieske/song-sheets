"""Tests of :mod:`songsheets.commands.catalog_chords`."""

from __future__ import annotations

import unicodedata

import pytest

from songsheets import chordpro
from songsheets.chordpro import Song
from songsheets.chords import ChordError, parse_letters, to_numbers
from songsheets.commands.catalog_chords import (
    Comparison,
    Outcome,
    arrangement_note,
    compare,
    section_chords,
    unique_name,
)
from songsheets.compose.sections import sections
from songsheets.importers.names import read_chart_name


def song(*body: str, key: str | None = "G") -> Song:
    """Return a Lorem song in ``key`` (no ``{key}`` line for ``None``) holding ``body`` lines."""
    head = ["{title: Lorem}"] + ([f"{{key: {key}}}"] if key is not None else [])
    return chordpro.read("\n".join([*head, *body]) + "\n")


VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum [C]dolor", "[D]sit amet", "{end_of_verse}")


def chorus(*lines: str) -> tuple[str, ...]:
    """Return a chorus section holding ``lines``."""
    return ("{start_of_chorus}", *lines, "{end_of_chorus}")


def chords_of(*lines: str, key: str | None = "G") -> tuple[str, ...]:
    """Return the chords of the one chorus made of ``lines``."""
    return section_chords(song(*chorus(*lines), key=key))["Chorus"]


class TestSectionChords:
    """Tests of :func:`songsheets.commands.catalog_chords.section_chords`."""

    def test_a_verse_in_g_is_written_in_numbers(self) -> None:
        """When a verse is in G, section_chords should return its chords as numbers.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert section_chords(song(*VERSE)) == {"Verse 1": ("1", "4", "5")}

    def test_a_label_seen_before_gets_a_count(self) -> None:
        """When two sections share a label, section_chords should name the second ``#2``.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        # Arrange
        text = song(*chorus("[G]Lorem"), *chorus("[C]ipsum"))

        # Act
        found = section_chords(text)

        # Assert
        assert found == {"Chorus": ("1",), "Chorus#2": ("4",)}

    def test_a_chord_only_line_leaves_out_bars_and_annotations(self) -> None:
        """When a chord-only line holds bars and an annotation, section_chords should skip them.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[G] | [C] [*lorem]") == ("1", "4")

    def test_a_chord_only_line_leaves_out_a_repeat_count(self) -> None:
        """When a chord-only line ends in a repeat count, section_chords should skip it.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[G] [x2]") == ("1",)

    def test_a_lead_in_chord_counts_before_the_marks(self) -> None:
        """When a lyric line has a lead-in chord, section_chords should list it first.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[G] Lorem [C]ipsum") == ("1", "4")

    def test_an_annotation_over_a_word_is_left_out(self) -> None:
        """When a lyric line has an annotation mark, section_chords should skip it.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[G]Lorem [*lorem]ipsum") == ("1",)

    def test_a_section_after_a_key_change_uses_the_new_key(self) -> None:
        """When a later section follows ``{key: A}``, section_chords should count from A.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        # Arrange
        text = song(*VERSE, "{key: A}", *chorus("[A]Lorem"))

        # Act
        found = section_chords(text)

        # Assert
        assert found["Chorus"] == ("1",)

    def test_a_chord_line_before_the_first_section_is_not_looked_at(self) -> None:
        """When a chord line stands before any section, section_chords should leave it out.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        # Arrange
        text = song("[D] [E]", *VERSE)

        # Act
        found = section_chords(text)

        # Assert
        assert found == {"Verse 1": ("1", "4", "5")}

    def test_a_chord_parse_letters_refuses_is_kept_as_written(self) -> None:
        """When a mark reads ``H7``, section_chords should keep it as written.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[H7]Lorem [G]ipsum") == ("H7", "1")

    def test_a_chord_to_numbers_refuses_is_kept_as_written(self) -> None:
        """When a chord needs a double flat in the key, section_chords should keep it as written.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        # Arrange
        with pytest.raises(ChordError):
            to_numbers(parse_letters("Cb"), "D")

        # Act
        found = chords_of("[Cb]Lorem [D]ipsum", key="D")

        # Assert
        assert found == ("Cb", "1")

    def test_a_song_with_no_key_keeps_its_chords_as_written(self) -> None:
        """When a song has no ``{key}``, section_chords should keep the chords as written.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        assert chords_of("[G]Lorem [C]ipsum", key=None) == ("G", "C")

    def test_a_given_key_replaces_the_songs_key(self) -> None:
        """When key ``A`` is given for a song in G, section_chords should count from A.

        Function under test: :func:`songsheets.commands.catalog_chords.section_chords`
        """
        # Arrange
        text = song(*VERSE)

        # Act
        found = section_chords(text, "A")

        # Assert
        assert found == {"Verse 1": ("b7", "b3", "4")}


class TestCompare:
    """Tests of :func:`songsheets.commands.catalog_chords.compare`."""

    def test_same_chords_in_another_key_compare_equal(self) -> None:
        """When a variant holds the same chords a whole step up, compare should say the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE)
        variant = song(
            "{start_of_verse: Verse 1}",
            "[A]Lorem ipsum [D]dolor",
            "[E]sit amet",
            "{end_of_verse}",
            key="A",
        )

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.SAME)

    def test_the_same_chords_on_lines_cut_differently_compare_equal(self) -> None:
        """When one line in the file read is two in the variant, compare should say the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE)
        variant = song(
            "{start_of_verse: Verse 1}", "[G]Lorem", "[C]ipsum", "[D]sit", "{end_of_verse}"
        )

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.SAME)

    def test_a_replaced_chord_is_one_difference_in_its_section(self) -> None:
        """When one chorus chord is replaced, compare should count one and name the section.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE, *chorus("[G]Lorem [C]ipsum"))
        variant = song(*VERSE, *chorus("[G]Lorem [D]ipsum"))

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.DIFFERENT, 1, (("Chorus", 2),))

    @pytest.mark.parametrize("variant_line", ["[G]Lorem [C]ipsum [D]dolor", "[G]Lorem"])
    def test_an_added_or_removed_chord_is_one_difference(self, variant_line: str) -> None:
        """When a chord is added or removed at the end, compare should count one difference.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[G]Lorem [C]ipsum"))
        variant = song(*chorus(variant_line))

        # Act
        found = compare(main, variant)

        # Assert
        assert found.outcome is Outcome.DIFFERENT
        assert found.differing == 1

    def test_two_differing_sections_are_listed_in_order_and_summed(self) -> None:
        """When two sections differ, compare should list both and add their counts.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE, *chorus("[G]Lorem [C]ipsum"))
        variant = song(
            "{start_of_verse: Verse 1}",
            "[G]Lorem",
            "{end_of_verse}",
            *chorus("[G]Lorem [D]ipsum"),
        )

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.DIFFERENT, 3, (("Verse 1", 1), ("Chorus", 2)))

    def test_a_variant_without_the_bridge_can_be_the_same(self) -> None:
        """When the variant lacks a section and the rest is equal, compare should say the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE, "{start_of_bridge}", "[C]Lorem", "{end_of_bridge}")
        variant = song(*VERSE)

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.SAME)

    def test_no_label_in_common_is_reported(self) -> None:
        """When no section label is shared, compare should say there is none in common.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE)
        variant = song(*chorus("[G]Lorem"))

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.NO_COMMON)

    def test_a_variant_with_sections_but_no_chord_is_reported(self) -> None:
        """When the variant has sections but no chord, compare should say no chords.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*VERSE)
        variant = song("{start_of_verse: Verse 1}", "Lorem ipsum dolor", "{end_of_verse}")

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.NO_CHORDS)

    def test_the_spelling_of_a_chord_counts(self) -> None:
        """When one song has ``A#`` where the other has ``Bb``, compare should say different.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[A#]Lorem"), key="C")
        variant = song(*chorus("[Bb]Lorem"), key="C")

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.DIFFERENT, 1, (("Chorus", 1),))

    def test_a_capo_variant_matches_in_another_key(self) -> None:
        """When the variant is in G shapes under a Bb key, other keys should make it the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[Bb]Lorem [Eb]ipsum", "[F]dolor"), key="Bb")
        variant = song(*chorus("[G]Lorem [C]ipsum", "[D]dolor"), key="Bb")

        # Act
        alone = compare(main, variant)
        found = compare(main, variant, other_keys=("Bb", "G"))

        # Assert
        assert alone.outcome is Outcome.DIFFERENT
        assert found == Comparison(Outcome.SAME)

    def test_a_key_change_in_the_variant_stays_different(self) -> None:
        """When the variant has a ``{key}`` change, other keys should not be tried.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[Bb]Lorem [Eb]ipsum", "[F]dolor"), key="Bb")
        variant = song(
            *chorus("[G]Lorem [C]ipsum", "[D]dolor"),
            "{key: C}",
            "{start_of_bridge}",
            "[C]Lorem",
            "{end_of_bridge}",
            key="Bb",
        )
        assert [item.key for item in sections(variant)] == [None, "C"]

        # Act
        found = compare(main, variant, other_keys=("Bb", "G"))

        # Assert
        assert found.outcome is Outcome.DIFFERENT

    def test_a_repeated_label_in_the_file_read_only_leaves_the_second_unmatched(self) -> None:
        """When the file read has two choruses and the variant one, compare should say the same.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[G]Lorem [C]ipsum"), *chorus("[D]dolor"))
        variant = song(*chorus("[G]Lorem [C]ipsum"))

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.SAME)

    def test_only_the_second_of_two_choruses_differing_is_named_with_a_count(self) -> None:
        """When only the second of two choruses differs, compare should name ``Chorus#2``.

        Function under test: :func:`songsheets.commands.catalog_chords.compare`
        """
        # Arrange
        main = song(*chorus("[G]Lorem"), *chorus("[C]ipsum"))
        variant = song(*chorus("[G]Lorem"), *chorus("[D]ipsum"))

        # Act
        found = compare(main, variant)

        # Assert
        assert found == Comparison(Outcome.DIFFERENT, 1, (("Chorus#2", 2),))


class TestArrangementNote:
    """Tests of :func:`songsheets.commands.catalog_chords.arrangement_note`."""

    def test_the_variants_own_note_wins(self) -> None:
        """When a variant note is given, arrangement_note should return it.

        Function under test: :func:`songsheets.commands.catalog_chords.arrangement_note`
        """
        # Arrange
        name = read_chart_name("Lorem (blues) - G.docx")
        assert name is not None

        # Act
        note = arrangement_note(name, "blues")

        # Assert
        assert note == "blues"

    @pytest.mark.parametrize(
        ("file_name", "expected"),
        [
            ("Lorem - C alt. 2.docx", "alt. 2"),
            ("Lorem - G.docx", "G"),
            ("Lorem - D,E.docx", "D,E"),
            ("Lorem - #.docx", "numbers"),
        ],
    )
    def test_the_name_gives_the_note(self, file_name: str, expected: str) -> None:
        """When no variant note is given, arrangement_note should read the chart name.

        Function under test: :func:`songsheets.commands.catalog_chords.arrangement_note`
        """
        # Arrange
        name = read_chart_name(file_name)
        assert name is not None

        # Act
        note = arrangement_note(name, None)

        # Assert
        assert note == expected


class TestUniqueName:
    """Tests of :func:`songsheets.commands.catalog_chords.unique_name`."""

    @pytest.mark.parametrize(
        ("taken", "expected"),
        [
            ([], "blues"),
            (["Blues"], "blues 2"),
            (["blues", "BLUES 2"], "blues 3"),
        ],
    )
    def test_a_taken_name_gets_the_first_free_count(self, taken: list[str], expected: str) -> None:
        """When names are taken, unique_name should return the first free one.

        Function under test: :func:`songsheets.commands.catalog_chords.unique_name`
        """
        assert unique_name("blues", taken) == expected

    def test_a_composed_and_a_decomposed_accent_are_the_same_name(self) -> None:
        """When a taken name differs only in accent form, unique_name should count it taken.

        Function under test: :func:`songsheets.commands.catalog_chords.unique_name`
        """
        # Arrange
        composed = unicodedata.normalize("NFC", "caf\u00e9")
        decomposed = unicodedata.normalize("NFD", "caf\u00e9")

        # Act
        found = unique_name(composed, [decomposed])

        # Assert
        assert found == f"{composed} 2"

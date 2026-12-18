"""Tests for a hymnal's index: reading a saved listing, the index file, matching a title."""

from __future__ import annotations

from pathlib import Path

import pytest

from songsheets.service.hymnal_index import (
    Hymn,
    Match,
    find,
    index_path,
    opening,
    parse_listing,
    read_index,
    write_text,
)
from tests.hymnal_pages import LOREM_ROWS, listing_page

HYMNS = tuple(Hymn(*row) for row in LOREM_ROWS)


class TestParseListing:
    def test_reads_each_hymn_row_and_skips_the_rest(self) -> None:
        """When a saved listing page is read, parse_listing should return its hymn rows only.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page(LOREM_ROWS)

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 0

    def test_a_page_with_no_hymn_table_gives_nothing(self) -> None:
        """When the page has no listing, parse_listing should return no hymns.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange & Act
        listing = parse_listing("<html><body><p>Lorem</p></body></html>")

        # Assert
        assert listing.hymns == ()
        assert listing.skipped == 0

    def test_a_number_with_a_letter_is_skipped_and_counted(self) -> None:
        """When a row's number is not all digits, parse_listing should skip it and count it.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page([*LOREM_ROWS, ("133a", "Dolor sit amet elit", "AMET")])

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 1

    def test_a_row_with_no_first_line_is_skipped_and_counted(self) -> None:
        """When a numbered row has an empty first-line cell, parse_listing should skip it.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = listing_page([("4", "", "AMET"), *LOREM_ROWS])

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == HYMNS
        assert listing.skipped == 1

    def test_the_number_may_be_plain_text_with_no_link(self) -> None:
        """When a number cell holds no link, parse_listing should still read the row.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = "<table><tr><td>7</td><td>Lorem ipsum dolor</td><td>AMET</td></tr></table>"

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == (Hymn("7", "Lorem ipsum dolor", "AMET"),)

    def test_a_row_with_no_tune_gives_an_empty_tune(self) -> None:
        """When a row has no tune cell, parse_listing should leave the tune empty.

        Function under test: :func:`songsheets.service.hymnal_index.parse_listing`
        """
        # Arrange
        html = "<table><tr><td>7</td><td>Lorem ipsum dolor</td></tr></table>"

        # Act
        listing = parse_listing(html)

        # Assert
        assert listing.hymns == (Hymn("7", "Lorem ipsum dolor", ""),)


class TestIndexFile:
    def test_what_is_written_is_read_back(self, tmp_path: Path) -> None:
        """When an index is written and read, read_index should return the same hymns.

        Function under test: :func:`songsheets.service.hymnal_index.read_index`
        """
        # Arrange
        path = tmp_path / "LOR.tsv"
        path.write_text(write_text(HYMNS), encoding="utf-8")

        # Act
        hymns = read_index(path)

        # Assert
        assert hymns == HYMNS

    def test_a_line_with_one_field_is_skipped(self, tmp_path: Path) -> None:
        """When a line of the index has fewer than two fields, read_index should skip it.

        Function under test: :func:`songsheets.service.hymnal_index.read_index`
        """
        # Arrange
        path = tmp_path / "LOR.tsv"
        path.write_text("lorem\n1\tLorem ipsum\tAMET\n", encoding="utf-8")

        # Act
        hymns = read_index(path)

        # Assert
        assert hymns == (Hymn("1", "Lorem ipsum", "AMET"),)

    def test_the_index_lives_beside_the_template_folder(self, tmp_path: Path) -> None:
        """When asked where a hymnal's index is, index_path should name the Hymnals folder.

        Function under test: :func:`songsheets.service.hymnal_index.index_path`
        """
        # Arrange & Act
        path = index_path(tmp_path, "twc")

        # Assert
        assert path == tmp_path / "__About, Other" / "Hymnals" / "TWC.tsv"


class TestFind:
    @pytest.mark.parametrize(
        ("title", "number"),
        [
            ("Lorem Ipsum Dolor Sit Amet", "1"),  # the same words, other capitals
            ("lorem ipsum, dolor sit amet!", "1"),  # punctuation does not count
            ("Consectetur adipiscing elit! Sed do", "2"),  # a whole first line
        ],
    )
    def test_finds_the_hymn_a_title_names(self, title: str, number: str) -> None:
        """When a title matches one first line exactly, find should return that number.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find(title, HYMNS)

        # Assert
        assert match.number == number
        assert match.note is None

    def test_a_title_that_only_starts_a_first_line_gives_a_guess_and_no_number(self) -> None:
        """When a title only starts one first line, find should give no number, only a guess.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Consectetur Adipiscing Elit", HYMNS)

        # Assert
        assert match.number is None
        assert match.guess == HYMNS[1]

    def test_a_title_that_starts_two_first_lines_gives_no_number(self) -> None:
        """When a title starts two first lines, find should give no number and list both.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Lorem Ipsum Dolor Sit", HYMNS)

        # Assert
        assert match.number is None
        assert match.guess is None
        assert match.note is not None and "1" in match.note and "3" in match.note

    @pytest.mark.parametrize("title", ["Lorem", "Nullus Cantus Est", "", "  !  "])
    def test_a_short_unknown_or_empty_title_gives_nothing(self, title: str) -> None:
        """When a title is under 8 letters, empty, or matches nothing, find should say nothing.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find(title, HYMNS)

        # Assert
        assert match == Match(None)

    def test_a_note_quotes_no_more_than_two_words_of_a_first_line(self) -> None:
        """When find lists several hymns, its note should quote only their first two words.

        Function under test: :func:`songsheets.service.hymnal_index.find`
        """
        # Arrange & Act
        match = find("Lorem Ipsum Dolor Sit", HYMNS)

        # Assert
        assert match.note is not None
        assert "dolor" not in match.note.lower()


class TestOpening:
    def test_keeps_the_first_two_words(self) -> None:
        """When a first line is long, opening should return its first two words.

        Function under test: :func:`songsheets.service.hymnal_index.opening`
        """
        # Arrange & Act
        words = opening("Consectetur adipiscing elit! Sed do")

        # Assert
        assert words == "Consectetur adipiscing"

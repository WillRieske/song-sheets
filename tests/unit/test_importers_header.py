"""Unit tests for :mod:`songsheets.importers.header` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.importers.header import HeaderLine, authors_in, leftover, read_header_line

EN = chr(0x2013)


class TestReadHeaderLine:
    """Tests of :func:`songsheets.importers.header.read_header_line`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                "V1-C-V2-C  72 bpm  Key: G",
                HeaderLine("V1-C-V2-C", "72", "G", has_key_field=True, unread=()),
                id="all three",
            ),
            pytest.param(
                "V1-C-V2-C-V3-CC    64 bpm       Key: ",
                HeaderLine("V1-C-V2-C-V3-CC", "64", None, has_key_field=True, unread=()),
                id="empty Key: field",
            ),
            pytest.param(
                "I-V1-PC-C-Tu-Int    88-95 bpm",
                HeaderLine("I-V1-PC-C-Tu-Int", "88-95", None, has_key_field=False, unread=()),
                id="tempo range, no key",
            ),
            pytest.param(
                "V1-C-V2-C",
                HeaderLine("V1-C-V2-C", None, None, has_key_field=False, unread=()),
                id="road map only",
            ),
            pytest.param(
                "Key: Bm",
                HeaderLine(None, None, "Bm", has_key_field=True, unread=()),
                id="key only",
            ),
            pytest.param(
                "V1-C-V2-C  lento bpm  Key: G",
                HeaderLine("V1-C-V2-C", None, "G", has_key_field=True, unread=("tempo",)),
                id="unreadable tempo",
            ),
            pytest.param(
                "V1 - C - V2 - C  72 bpm",
                HeaderLine("V1-C-V2-C", "72", None, has_key_field=False, unread=()),
                id="a road map with spaced hyphens",
            ),
            pytest.param(
                f"V1{EN}C{EN}V2",
                HeaderLine("V1-C-V2", None, None, has_key_field=False, unread=()),
                id="a road map with en dashes",
            ),
            pytest.param(
                "72 bpm  V1-C-V2-C",
                HeaderLine("V1-C-V2-C", "72", None, has_key_field=False, unread=()),
                id="a road map after the tempo",
            ),
            pytest.param(
                "Key: G  V1-C",
                HeaderLine("V1-C", None, "G", has_key_field=True, unread=()),
                id="a road map after the key",
            ),
            pytest.param(
                "V1-C  88 - 95 bpm",
                HeaderLine("V1-C", "88-95", None, has_key_field=False, unread=()),
                id="spaces in a tempo range are dropped",
            ),
            pytest.param(
                "V1-C  key: g",
                HeaderLine("V1-C", None, None, has_key_field=True, unread=("text",)),
                id="a lowercase key is not read",
            ),
            pytest.param(
                "V1-C  KEY: BB",
                HeaderLine("V1-C", None, None, has_key_field=True, unread=("text",)),
                id="a doubled letter is not a key",
            ),
            pytest.param(
                "V1-C  KEY: Bm",
                HeaderLine("V1-C", None, "Bm", has_key_field=True, unread=()),
                id="the Key: label in capitals",
            ),
            pytest.param(
                "V1-C-V2-C*  72 bpm",
                HeaderLine("V1-C-V2-C*", "72", None, has_key_field=False, unread=()),
                id="a starred token at the end",
            ),
            pytest.param(
                "V1-C-CC*  Key: ",
                HeaderLine("V1-C-CC*", None, None, has_key_field=True, unread=()),
                id="a mixed starred token before an empty Key:",
            ),
            pytest.param(
                "V1-C*-V2-C*  72 bpm",
                HeaderLine("V1-C*-V2-C*", "72", None, has_key_field=False, unread=()),
                id="starred tokens in the middle",
            ),
            pytest.param(
                "V1-C*C-V2",
                HeaderLine("V1-C*C-V2", None, None, has_key_field=False, unread=()),
                id="a star inside a mixed token",
            ),
            pytest.param(
                "V1-C  lorem ipsum",
                HeaderLine("V1-C", None, None, has_key_field=False, unread=("text",)),
                id="unreadable text",
            ),
        ],
    )
    def test_reads_the_parts(self, text: str, expected: HeaderLine) -> None:
        """When a road map line is read, read_header_line should give each part it can read.

        Function under test: :func:`songsheets.importers.header.read_header_line`
        """
        # Arrange & Act
        found = read_header_line(text)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor", "Lorem-Ipsum", "Verse 1", "V1"])
    def test_a_line_with_none_of_the_parts_gives_none(self, text: str) -> None:
        """When a line holds no road map, tempo or key, read_header_line should return None.

        Function under test: :func:`songsheets.importers.header.read_header_line`
        """
        # Arrange & Act
        found = read_header_line(text)

        # Assert
        assert found is None

    def test_the_text_left_over_is_kept_in_rest(self) -> None:
        """When parts are taken out of a line, read_header_line should keep the rest, trimmed.

        Function under test: :func:`songsheets.importers.header.read_header_line`
        """
        # Arrange & Act
        found = read_header_line("A. Lorem, B. Ipsum    72 bpm   Key: G")

        # Assert
        assert found is not None and found.rest == "A. Lorem, B. Ipsum"


class TestAuthorsIn:
    """Tests of :func:`songsheets.importers.header.authors_in`."""

    @pytest.mark.parametrize(
        ("rest", "expected"),
        [
            pytest.param("A. Lorem, B. Ipsum", "A. Lorem, B. Ipsum", id="whole"),
            pytest.param("A. Lorem  Capo 3", "A. Lorem", id="a capo is taken out"),
            pytest.param("A. Lorem  3/4", "A. Lorem", id="a time signature is taken out"),
            pytest.param("A. Lorem (dolor)", "A. Lorem", id="parentheses are taken out"),
            pytest.param("; A. Lorem ~", "A. Lorem", id="edge punctuation is trimmed"),
            pytest.param("Tune: Lorem", None, id="a tune line is not authors"),
            pytest.param("vv. 1-3 Lorem", None, id="a verse range is not authors"),
            pytest.param("~", None, id="a tilde alone holds no word"),
            pytest.param("", None, id="nothing"),
            pytest.param("Capo 3", None, id="only a capo"),
        ],
    )
    def test_reads_the_authors(self, rest: str, expected: str | None) -> None:
        """When the text beside a tempo is read, authors_in should give the authors.

        Function under test: :func:`songsheets.importers.header.authors_in`
        """
        # Arrange & Act
        found = authors_in(rest)

        # Assert
        assert found == expected


class TestLeftover:
    """Tests of :func:`songsheets.importers.header.leftover`."""

    def test_gives_the_text_with_the_road_map_tempo_and_key_taken_out(self) -> None:
        """When text holds parts and words, leftover should give the words alone.

        Function under test: :func:`songsheets.importers.header.leftover`
        """
        # Arrange & Act
        left = leftover("lorem  V1-C  72 bpm   Key: G  ipsum")

        # Assert
        assert left == "lorem ipsum"

    def test_a_text_with_no_part_comes_back_trimmed(self) -> None:
        """When text holds none of the parts, leftover should give it trimmed.

        Function under test: :func:`songsheets.importers.header.leftover`
        """
        # Arrange & Act
        left = leftover("  Bb, C ")

        # Assert
        assert left == "Bb, C"

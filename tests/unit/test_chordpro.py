"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import re

import pytest

from songsheets.chordpro import ChordProError, Extra, read


def _cho(*lines: str) -> str:
    """Join lines into ChordPro text that ends with a newline."""
    return "\n".join(lines) + "\n"


class TestRead:
    """Tests for reading the header and the loose parts of a source."""

    def test_header_directives(self) -> None:
        """When a source has the header directives, read should fill the Song fields.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem Ipsum Dolor Sit}",
            "{composer: Consectetur Adipiscing, Tempor Incididunt}",
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "{time: 4/4}",
            "{x_roadmap: I-V1-C-V1-C}",
            "{x_arrangement: blues}",
        )

        # Act
        song = read(text)

        # Assert
        assert (
            song.title,
            song.composer,
            song.copyright,
            song.ccli,
            song.key,
            song.tempo,
            song.time,
            song.roadmap,
            song.arrangement,
        ) == (
            "Lorem Ipsum Dolor Sit",
            "Consectetur Adipiscing, Tempor Incididunt",
            "0000 Lorem Ipsum Publishing",
            "0000000",
            "G",
            "60",
            "4/4",
            "I-V1-C-V1-C",
            "blues",
        )

    @pytest.mark.parametrize(
        "directive",
        ["{title: Lorem}", "{t: Lorem}", "{title Lorem}", "{ Title :  Lorem }", "{TITLE:Lorem}"],
    )
    def test_title_spellings(self, directive: str) -> None:
        """When the title is written in any accepted spelling, read should give the same title.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the directive comes from the parametrize table)

        # Act
        song = read(directive)

        # Assert
        assert song.title == "Lorem"

    def test_ccli_directive_alias(self) -> None:
        """When the number is written as ``{ccli: N}``, read should give the same ccli.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "{ccli: 0000000}"

        # Act
        song = read(text)

        # Assert
        assert song.ccli == "0000000"

    def test_missing_header_directives_are_none(self) -> None:
        """When a source has no header directives, read should leave every field None.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = ""

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.ccli, song.key, song.roadmap, song.body) == (
            None,
            None,
            None,
            None,
            (),
        )

    def test_unknown_directives_are_kept_in_order_with_their_position(self) -> None:
        """When a source has unknown directives, read should keep each with its position.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem}",
            "{capo: 2}",
            "{album: Ipsum Dolor}",
            "{comment_italic: lorem solum}",
            "{x_other: 1}",
        )

        # Act
        song = read(text)

        # Assert
        assert song.extras == (
            Extra(text="{capo: 2}", position=0),
            Extra(text="{album: Ipsum Dolor}", position=0),
            Extra(text="{x_other: 1}", position=1),
        )

    def test_other_meta_names_are_unknown_directives(self) -> None:
        """When ``{meta}`` names something other than ccli, read should keep it as unknown.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "{meta: album Lorem}"

        # Act
        song = read(text)

        # Assert
        assert (song.ccli, song.extras) == (None, (Extra(text="{meta: album Lorem}", position=0),))

    def test_hash_lines_and_blank_lines_are_ignored(self) -> None:
        """When a source has ``#`` lines and blank lines, read should ignore them.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("# lorem ipsum", "{title: Lorem}", "", "   ", "#{chord: G}", "{key: G}")

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.key, song.body, song.extras) == ("Lorem", "G", (), ())

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("{title: Lorem", "line 1: directive has no closing brace"),
            (_cho("{title: Lorem}", "{title: Ipsum}"), "line 2"),
            (_cho("{key: G}", "", "{tempo: 60}", "{tempo: 70}"), "line 4"),
            ("{capo: 2} # lorem", "line 1: text after the closing brace"),
            ("{title: Lorem}{key: G}", "line 1: text after the closing brace"),
        ],
    )
    def test_bad_header_names_the_line(self, text: str, message: str) -> None:
        """When a directive is unclosed, has text after it or repeats, read should name the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text and the expected message come from the parametrize table)

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search(message, str(caught.value))

"""Unit tests for :mod:`songsheets.compose.lyrics` (rules section 3; spec 4.1, D24)."""

import pytest

from songsheets.compose.lyrics import congregation_lyrics, slide_lyrics
from songsheets.compose.model import ComposeError, FolderChart
from songsheets.docx_io import Line, Run
from tests.compose_helpers import LICENSE, all_lines, lorem_license, song_of, texts  # noqa: F401

pytestmark = pytest.mark.usefixtures("lorem_license")

SOURCE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{meta: ccli 0000000}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{key: G}",
    "{x_roadmap: I-V1-C-V2-CC}",
    "{comment_italic: intro: [G] [C] x2}",
    "{start_of_verse: Intro}",
    "[G] [C] | [D]",
    "{end_of_verse}",
    "{start_of_verse: Verse 1}",
    "{comment_italic: lorem solum}",
    "[A7/C#] Lorem [D]ipsum [*cresc.]",
    "[Am7]Lo[Dsus4]rem dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor [D]sit amet",
    "{end_of_chorus}",
    "{start_of_verse: Verse 2}",
    "[G]Amet [*cresc.]lorem",
    "{end_of_verse}",
)
"""Chords, a lead-in, a spaced-hyphen word, annotations, a chord-only intro and a note."""


class TestSlideLyrics:
    """Tests of :func:`songsheets.compose.lyrics.slide_lyrics`."""

    def test_words_only_in_road_map_order(self) -> None:
        """When a source with chords and cues is built, slide_lyrics should print words only.

        No chord, annotation, chord-only line, cue, note or indent; the word a chart would
        hyphenate is whole (D24).

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*SOURCE))

        # Assert
        assert texts(built.document) == [
            "Lorem Ipsum",
            "Dolor Sit",
            "",
            "Lorem ipsum",
            "Lorem dolor",
            "",
            "Dolor sit amet",
            "",
            "Amet lorem",
            "(Chorus x2)",
            "",
            f"CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
            "",
        ]
        assert built.notes == ()

    def test_the_house_format(self) -> None:
        """When a slide sheet is built, its lines should carry rules 3.1's formats.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        document = slide_lyrics(song_of(*SOURCE)).document

        # Assert
        lines = all_lines(document)
        assert lines[0] == Line((Run("Lorem Ipsum", 14, bold=True),), 14, True, False)
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 10, False, True)
        assert lines[3] == Line((Run("Lorem ipsum", 14),), 14)
        assert lines[6] == Line((Run("Dolor sit amet", 14, bold=True),), 14, True, False)
        assert lines[9] == Line((Run("(Chorus x2)", 12, bold=True),), 7)
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (0, 240)
        assert document.default_size == 12

    def test_skip_names_and_a_missing_section(self) -> None:
        """When --skip drops the chorus, its tokens should go with no error.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*SOURCE), skip=("Chorus",))

        # Assert
        assert "Dolor sit amet" not in texts(built.document)
        assert "dropped Chorus: Dolor sit ..." in built.notes

    def test_a_token_found_only_in_a_folder_chart_stops(self) -> None:
        """When the road map names a Tag only a folder chart has, slide_lyrics should stop.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        source = [
            line if not line.startswith("{x_roadmap") else "{x_roadmap: V1-T}" for line in SOURCE
        ]
        charts = (FolderChart("Lorem Ipsum - G.docx", ("Verse 1", "Tag")),)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"Lorem Ipsum - G\.docx"):
            slide_lyrics(song_of(*source), folder_charts=charts)

    def test_a_words_only_source_builds(self) -> None:
        """When the source has words and no key, slide_lyrics should still build.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act
        built = slide_lyrics(song)

        # Assert
        assert texts(built.document) == ["Lorem", "", "Lorem ipsum", ""]


class TestCongregationLyrics:
    """Tests of :func:`songsheets.compose.lyrics.congregation_lyrics`."""

    def test_each_section_once_choruses_bold_no_markers(self) -> None:
        """When a source is built for the congregation, each section should print once.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange & Act
        document = congregation_lyrics(song_of(*SOURCE)).document

        # Assert
        assert texts(document)[3:9] == [
            "Lorem ipsum",
            "Lorem dolor",
            "",
            "Dolor sit amet",
            "",
            "Amet lorem",
        ]
        lines = all_lines(document)
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 12)
        assert lines[6].runs[0].bold
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (160, 259)
        assert document.default_size == 11

    def test_two_choruses_with_different_words_stop(self) -> None:
        """When two Chorus sections differ in words, congregation_lyrics should stop.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        source = [*SOURCE, "{start_of_chorus}", "Dolor sit lorem", "{end_of_chorus}"]

        # Act & Assert
        with pytest.raises(ComposeError, match="label the second one Chorus 2"):
            congregation_lyrics(song_of(*source))

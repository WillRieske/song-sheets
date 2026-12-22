"""Unit tests for :mod:`songsheets.compose.lyrics` (rules section 3; spec 4.1, D24)."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from songsheets.compose.lyrics import _add_marker, congregation_lyrics, slide_lyrics
from songsheets.compose.model import Built, ComposeError, FolderChart
from songsheets.compose.roadmap import Marker
from songsheets.docx_io import Line, Run
from songsheets.profile import SLIDE_LYRICS
from tests.compose_helpers import LICENSE, all_lines, license_words_in, song_of, texts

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

    def test_the_license_number_can_be_left_out(self) -> None:
        """When with_license is False, slide_lyrics should print the CCLI line without it.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(*SOURCE)
        control = texts(slide_lyrics(song).document)

        # Act
        printed = texts(slide_lyrics(song, with_license=False).document)

        # Assert
        assert license_words_in(control)
        assert not license_words_in(printed)
        assert printed[:-2] == control[:-2]
        assert printed[-2] == "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing"


class TestCongregationLyrics:
    """Tests of :func:`songsheets.compose.lyrics.congregation_lyrics`."""

    def test_each_section_once_no_bold_chorus_no_markers(self) -> None:
        """When built for the congregation, each section should print once, with no bold chorus.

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
        assert not any(run.bold for line in lines[3:] for run in line.runs)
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


class TestLyricsText:
    """Tests of what the lyrics sheets refuse, report and pass on."""

    @pytest.mark.parametrize("builder", [slide_lyrics, congregation_lyrics])
    def test_a_control_character_names_its_line_and_code_point(
        self, builder: Callable[..., Built]
    ) -> None:
        """When a lyric holds a control character, a lyrics sheet should name the line and code.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{start_of_verse: Verse 1}",
            "Lorem ipsum",
            "Dolor\x01sit",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 2: .*U\+0001") as caught:
            builder(song)
        assert "Dolor" not in str(caught.value)

    def test_a_missing_repeat_marker_size_is_a_compose_error(self) -> None:
        """When a sheet has no repeat marker size, adding a marker should raise ComposeError.

        Function under test: :func:`songsheets.compose.lyrics._add_marker`
        """
        # Arrange
        sheet = replace(SLIDE_LYRICS, repeat_marker_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="no repeat marker sizes"):
            _add_marker([], Marker("(x2)"), sheet)

    def test_the_congregation_sheet_passes_on_the_road_map_notes(self) -> None:
        """When a road map token is guessed, congregation_lyrics should report it.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{x_roadmap: V1-T}",
            "{start_of_verse: Verse 1}",
            "Lorem ipsum",
            "{end_of_verse}",
            "{start_of_verse: Tag}",
            "Dolor sit",
            "{end_of_verse}",
        )

        # Act
        built = congregation_lyrics(song)

        # Assert
        assert "road map token T is taken to mean Tag" in built.notes

    def test_the_slide_sheet_notes_a_section_the_road_map_never_names(self) -> None:
        """When the road map leaves a section out, slide_lyrics should note it by label.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{x_roadmap: V1}",
            "{start_of_verse: Verse 1}",
            "Lorem ipsum",
            "{end_of_verse}",
            "{start_of_bridge}",
            "Dolor sit",
            "{end_of_bridge}",
        )

        # Act
        built = slide_lyrics(song)

        # Assert
        assert "Bridge is not in the road map, so it has no slide" in built.notes


class TestDoubledChorusNote:
    """Tests of the note for a skip that doubles the chorus in a lyrics sheet."""

    SOURCE = (
        "{title: Lorem Ipsum}",
        "{x_roadmap: V3-C-V4-C-V5}",
        "{start_of_verse: Verse 3}",
        "Lorem sit",
        "{end_of_verse}",
        "{start_of_chorus}",
        "Dolor sit amet",
        "{end_of_chorus}",
        "{start_of_verse: Verse 4}",
        "Sit lorem",
        "{end_of_verse}",
        "{start_of_verse: Verse 5}",
        "Ipsum amet",
        "{end_of_verse}",
    )

    def test_the_slide_sheet_carries_the_note(self) -> None:
        """When skipping a verse doubles the chorus, slide_lyrics should say so.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*self.SOURCE), skip=("Verse 4",))

        # Assert
        assert any("skipping Verse 4 leaves C twice running" in note for note in built.notes)

    def test_the_congregation_sheet_has_no_such_note(self) -> None:
        """When skipping a verse doubles the chorus, congregation_lyrics should not mention it.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange & Act
        built = congregation_lyrics(song_of(*self.SOURCE), skip=("Verse 4",))

        # Assert
        assert not any("twice running" in note for note in built.notes)

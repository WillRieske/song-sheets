"""Unit tests for :mod:`songsheets.compose.lyrics` (rules section 3; spec 4.1, D24)."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from songsheets.chordpro import Song
from songsheets.compose.lyrics import _add_marker, congregation_lyrics, slide_lyrics
from songsheets.compose.model import Built, ComposeError, FolderChart
from songsheets.compose.roadmap import Marker
from songsheets.docx_io import Line, Run
from songsheets.profile import SLIDE_LYRICS
from tests.compose_helpers import (
    CHORUS_AFTER,
    JOIN_NOTE,
    LICENSE,
    all_lines,
    license_words_in,
    song_of,
    split_verse,
    texts,
)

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


DOUBLED_CHORUS_SOURCE = (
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
"""Verses 3 to 5 around a chorus, with a road map that sings the chorus twice."""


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

    def test_the_rest_of_a_verse_is_joined_on_the_lyrics_sheet(self) -> None:
        """When a verse changes key half way, the lyrics sheet should print it as one verse.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = split_verse()

        # Act
        printed = texts(slide_lyrics(song, with_license=False).document)

        # Assert
        assert printed.index("Dolor sit") == printed.index("Lorem ipsum") + 1

    def test_the_verse_prints_once_when_the_road_map_names_it_twice(self) -> None:
        """When V3 comes twice in the road map, the slide sheet should print a marker second.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="V3-C-V3", after=CHORUS_AFTER)

        # Act
        printed = texts(slide_lyrics(song, with_license=False).document)

        # Assert
        assert printed.count("Dolor sit") == 1
        assert "(Verse 3)" in printed

    def test_skipping_the_verse_drops_both_parts_with_a_note_for_each(self) -> None:
        """When Verse 3 is skipped, the sheets should drop both parts and say so for each.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="V3-C", after=CHORUS_AFTER)

        # Act
        built = slide_lyrics(song, skip=("Verse 3",), with_license=False)

        # Assert
        printed = texts(built.document)
        assert "Lorem ipsum" not in printed and "Dolor sit" not in printed
        assert "Amet minim" in printed
        assert dropped(built) == ["dropped Verse 3: Lorem ipsum", "dropped Verse 3#2: Dolor sit"]

    @pytest.mark.parametrize(
        "song",
        [
            split_verse(second=("[D]Lorem ipsum", "[D]Dolor sit")),
            split_verse(between=("Loose words",)),
            split_verse(key=None),
            split_verse(between=("{start_of_chorus}", "[C]Amet minim", "{end_of_chorus}")),
        ],
        ids=["a line shared", "words between them", "no key", "another section between them"],
    )
    def test_a_second_section_that_is_not_the_rest_stops_the_sheet_as_today(
        self, song: Song
    ) -> None:
        """When two Verse 3 sections are not one verse, slide_lyrics should refuse as before.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="two sections are labeled Verse 3"):
            slide_lyrics(song)

    def test_a_chorus_written_again_in_a_new_key_with_a_changed_line_is_refused(self) -> None:
        """When a last chorus is written again with a changed line, slide_lyrics should refuse.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: C}",
            "{start_of_chorus}", "[C]Dolor sit", "[C]Amet minim", "{end_of_chorus}",
            "{key: D}",
            "{start_of_chorus}", "[D]Dolor sit", "[D]Amet lorem", "{end_of_chorus}",
        )  # fmt: skip

        # Act & Assert
        with pytest.raises(ComposeError, match="two sections are labeled Chorus"):
            slide_lyrics(song)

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

    def test_the_slide_sheet_carries_the_note(self) -> None:
        """When skipping a verse doubles the chorus, slide_lyrics should say so.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange & Act
        built = slide_lyrics(song_of(*DOUBLED_CHORUS_SOURCE), skip=("Verse 4",))

        # Assert
        assert any("skipping Verse 4 leaves C twice running" in note for note in built.notes)

    def test_a_joined_verse_the_road_map_never_names_is_noted_only_as_having_no_slide(self) -> None:
        """When a split verse is not in the road map, slide_lyrics should not say it is joined.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="C", after=CHORUS_AFTER)

        # Act
        built = slide_lyrics(song, with_license=False)

        # Assert
        assert "Verse 3 is not in the road map, so it has no slide" in built.notes
        assert not any("printed as one" in note for note in built.notes)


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

    def test_the_congregation_sheet_joins_it_too(self) -> None:
        """When a verse changes key half way, the congregation sheet should print one verse.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        printed = texts(congregation_lyrics(song).document)

        # Assert
        assert printed.index("Dolor sit") == printed.index("Lorem ipsum") + 1
        assert "Amet minim" in printed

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

    def test_the_congregation_sheet_has_no_such_note(self) -> None:
        """When skipping a verse doubles the chorus, congregation_lyrics should not mention it.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange & Act
        built = congregation_lyrics(song_of(*DOUBLED_CHORUS_SOURCE), skip=("Verse 4",))

        # Assert
        assert not any("twice running" in note for note in built.notes)

    def test_a_joined_verse_the_road_map_never_names_is_still_noted_as_joined(self) -> None:
        """When a split verse is not in the road map, congregation_lyrics should still note it.

        The congregation sheet prints every section, so the verse is printed as one there.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="C", after=CHORUS_AFTER)

        # Act
        built = congregation_lyrics(song)

        # Assert
        assert JOIN_NOTE in built.notes


class TestAddMarker:
    """Tests of :func:`songsheets.compose.lyrics._add_marker`."""

    def test_a_missing_repeat_marker_size_is_a_compose_error(self) -> None:
        """When a sheet has no repeat marker size, adding a marker should raise ComposeError.

        Function under test: :func:`songsheets.compose.lyrics._add_marker`
        """
        # Arrange
        sheet = replace(SLIDE_LYRICS, repeat_marker_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="no repeat marker sizes"):
            _add_marker([], Marker("(x2)"), sheet)


def dropped(built: Built) -> list[str]:
    """Return the notes of ``built`` that say a section was dropped."""
    return [note for note in built.notes if note.startswith("dropped")]


class TestBothLyricsSheets:
    """Tests of what the slide sheet and the congregation sheet do alike."""

    @pytest.mark.parametrize("build", [slide_lyrics, congregation_lyrics])
    def test_the_join_is_noted_once_per_verse(self, build: Callable[..., Built]) -> None:
        """When a verse of three parts is joined, each lyrics sheet should note it once.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        third = ("{key: E}", "{start_of_verse: Verse 3}", "[E]Amet minim", "{end_of_verse}")
        song = split_verse(roadmap="V3-C", after=(*third, *CHORUS_AFTER))

        # Act
        built = build(song)

        # Assert
        assert built.notes.count("Verse 3 is printed as one: it changes key half way") == 1

    @pytest.mark.parametrize("build", [slide_lyrics, congregation_lyrics])
    def test_a_skipped_verse_is_not_noted_as_joined(self, build: Callable[..., Built]) -> None:
        """When the joined verse is skipped, the lyrics sheets should not note a join.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="V3-C", after=CHORUS_AFTER)

        # Act
        built = build(song, skip=("Verse 3",))

        # Assert
        assert not any("printed as one" in note for note in built.notes)

    @pytest.mark.parametrize("build", [slide_lyrics, congregation_lyrics])
    def test_a_chord_line_with_only_a_repeat_count_prints_nothing(
        self, build: Callable[..., Built]
    ) -> None:
        """When a chord line's only words are a count, the lyrics sheets should print no x2.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: C}",
            "{start_of_verse: Verse 1}", "[C]Lorem ipsum", "[C] | [G] x2", "[C] [G] (x2)", "x2",
            "lorem x2", "{end_of_verse}",
        )  # fmt: skip

        # Act
        printed = texts(build(song).document)

        # Assert
        assert [text for text in printed if "x2" in text] == ["x2", "lorem x2"]

    @pytest.mark.parametrize("build", [slide_lyrics, congregation_lyrics])
    def test_skipping_the_second_part_alone_keeps_the_first(
        self, build: Callable[..., Built]
    ) -> None:
        """When Verse 3#2 is skipped, the sheets should keep the first part only.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        song = split_verse(roadmap="V3-C", after=CHORUS_AFTER)

        # Act
        built = build(song, skip=("Verse 3#2",))

        # Assert
        printed = texts(built.document)
        assert "Lorem ipsum" in printed and "Dolor sit" not in printed
        assert dropped(built) == ["dropped Verse 3#2: Dolor sit"]

    @pytest.mark.parametrize("builder", [slide_lyrics, congregation_lyrics])
    def test_a_control_character_names_its_line_and_code_point(
        self, builder: Callable[..., Built]
    ) -> None:
        """When a lyric holds a control character, a lyrics sheet should name the line and code.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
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

    @pytest.mark.parametrize("build", [slide_lyrics, congregation_lyrics])
    def test_skipping_the_third_part_alone_keeps_the_first_two(
        self, build: Callable[..., Built]
    ) -> None:
        """When Verse 3#3 is skipped, the sheets should keep the first two parts, joined.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics` and
        :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        third = ("{key: E}", "{start_of_verse: Verse 3}", "[E]Sed ut", "{end_of_verse}")
        song = split_verse(roadmap="V3-C", after=(*third, *CHORUS_AFTER))

        # Act
        built = build(song, skip=("Verse 3#3",))

        # Assert
        printed = texts(built.document)
        assert printed.index("Dolor sit") == printed.index("Lorem ipsum") + 1
        assert "Sed ut" not in printed
        assert dropped(built) == ["dropped Verse 3#3: Sed ut"]
        assert built.notes.count(JOIN_NOTE) == 1

"""Tests for a song's chart as it prints inside a combined chords file."""

import pytest

from songsheets.compose import ComposeError, keyed_chart
from songsheets.compose.header import page_setup
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Line
from songsheets.metrics import Face, text_width
from songsheets.profile import CHART, PACKET
from tests.compose_helpers import (
    all_lines,
    license_words_in,
    song_of,
    text_of,
    texts,
    with_format,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

BODY = (
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
)
KEY_CHANGE = (
    "{title: Lorem Ipsum}",
    "{key: G}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor sit [E]amet",
    "{end_of_chorus}",
)
TITLE_THAT_FITS_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet"
TITLE_TOO_WIDE_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet Elit"
LONG_TITLE = "Lorem Ipsum Dolor Sit Amet Consectetur"


def source_of(
    *,
    title: str = "Lorem Ipsum",
    composer: str | None = "Dolor Sit",
    roadmap: str | None = "V1",
    tempo: str | None = None,
) -> tuple[str, ...]:
    """Return a Lorem song source with the given header directives, then ``BODY``."""
    header = [f"{{title: {title}}}"]
    if composer is not None:
        header.append(f"{{composer: {composer}}}")
    if roadmap is not None:
        header.append(f"{{x_roadmap: {roadmap}}}")
    if tempo is not None:
        header.append(f"{{tempo: {tempo}}}")
    return (*header, *BODY)


def lines_of(
    source: tuple[str, ...] | None = None,
    *,
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
) -> list[Line]:
    """Return the lines of the packet chart of ``source`` (the Lorem source by default) in G."""
    song = song_of(*(source or source_of()))
    return all_lines(packet_chart(song, ("G",), hymnal=hymnal, cues=cues).document)


class TestPacketChart:
    """Tests of :func:`songsheets.compose.packet.packet_chart`."""

    def test_uses_the_packet_sizes_and_page(self) -> None:
        """When a chart is built for a combined file, packet_chart should use the packet's.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*source_of()), ("G",))

        # Assert
        first = all_lines(built.document)[0].runs[0]
        assert (first.size, first.bold) == (16, True)
        assert built.document.page == page_setup(PACKET)
        assert (built.document.page.margin_right, built.document.page.margin_bottom) == (720, 720)

    def test_the_ccli_line_has_no_license_number(self) -> None:
        """When a chart is built for a combined file, packet_chart should leave the license out.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())
        control = texts(keyed_chart(song, ("G",)).document)

        # Act
        printed = texts(packet_chart(song, ("G",)).document)

        # Assert
        assert license_words_in(control)
        assert "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing" in printed
        assert not license_words_in(printed)

    def test_a_hymnal_number_follows_the_title_two_spaces_on(self) -> None:
        """When the song has a hymnal number, packet_chart should print it after the title.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        title = lines_of(hymnal="140")[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in title.runs] == [
            ("Lorem Ipsum", 16, True),
            ("  (140)", 12, False),
        ]

    def test_a_number_that_fits_stays_on_the_title_line(self) -> None:
        """When title and number fit the column together, packet_chart should keep them there.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_THAT_FITS_WITH_A_NUMBER
        assert text_width(title, 16, Face.BOLD) + text_width("  (130)", 12) <= PACKET.column_width

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert text_of(lines[0]) == f"{title}  (130)"
        assert text_of(lines[1]) == "Dolor Sit"

    def test_a_number_that_does_not_fit_moves_to_the_authors_line(self) -> None:
        """When title and number are wider than the column, packet_chart should move the number.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_TOO_WIDE_WITH_A_NUMBER
        alone = text_width(title, 16, Face.BOLD)
        assert alone <= PACKET.column_width < alone + text_width("  (130)", 12)

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert (text_of(lines[0]), lines[0].runs[0].size) == (title, 16)
        assert [(run.text, run.size, run.italic) for run in lines[1].runs] == [
            ("(130) ", 12, False),
            ("Dolor Sit", 10, True),
        ]

    def test_a_number_that_does_not_fit_and_has_no_authors_line_gets_one(self) -> None:
        """When a wide title has no composer, packet_chart should put the number on its own line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        source = source_of(title=TITLE_TOO_WIDE_WITH_A_NUMBER, composer=None)

        # Act
        lines = lines_of(source, hymnal="130")

        # Assert
        assert text_of(lines[0]) == TITLE_TOO_WIDE_WITH_A_NUMBER
        assert [(run.text, run.size) for run in lines[1].runs] == [("(130)", 12)]

    def test_a_title_too_wide_alone_is_set_at_fourteen_points(self) -> None:
        """When the title alone is wider than the column, packet_chart should set it at 14 pt.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        assert text_width(LONG_TITLE, 16, Face.BOLD) > PACKET.column_width

        # Act
        lines = lines_of(source_of(title=LONG_TITLE), hymnal="130")

        # Assert
        assert (lines[0].runs[0].text, lines[0].runs[0].size) == (LONG_TITLE, 14)
        assert lines[1].runs[0].text == "(130) "

    def test_no_hymnal_number_leaves_the_title_alone(self) -> None:
        """When the hymnal number is None, packet_chart should print the title as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(hymnal=None) == lines_of()
        assert text_of(lines_of()[0]) == "Lorem Ipsum"

    @pytest.mark.parametrize("hymnal", ["14o", "\u0663", "", " 3", "-3", "1.5"])
    def test_a_hymnal_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a number, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="hymnal"):
            lines_of(hymnal=hymnal)

    def test_cues_follow_the_road_map_in_bold_italic(self) -> None:
        """When the song line has a capo or a note, packet_chart should print each as a cue.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(cues=("capo 3 (Bb)", "lorem"))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1  ", True, False),
            ("capo 3 (Bb); lorem", True, True),
        ]

    def test_a_cue_after_a_tempo_has_a_gap_run_of_its_own(self) -> None:
        """When the road map line ends in the tempo, packet_chart should add the gap in bold.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(tempo="90"), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1", True, False),
            ("    90 bpm", False, False),
            ("  ", True, False),
            ("capo 3 (Bb)", True, True),
        ]

    def test_a_cue_with_no_road_map_is_a_line_of_its_own(self) -> None:
        """When the song has no road map, packet_chart should print the cues alone on that line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(roadmap=None), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("capo 3 (Bb)", True, True)
        ]

    def test_no_cues_leave_the_road_map_alone(self) -> None:
        """When the cues are an empty tuple, packet_chart should print the road map as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(cues=()) == lines_of()
        assert text_of(lines_of()[2]) == "V1"

    def test_a_cue_a_word_file_cannot_hold_is_refused(self) -> None:
        """When a cue holds a control character, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="a cue"):
            lines_of(cues=("lorem\x0bipsum",))

    @pytest.mark.parametrize("keys", [(), ("G", "A", "B")])
    def test_one_or_two_keys_only(self, keys: tuple[str, ...]) -> None:
        """When no key or three keys are given, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())

        # Act & Assert
        with pytest.raises(ComposeError, match="give one key"):
            packet_chart(song, keys)

    def test_a_song_that_changes_key_is_one_paragraph(self) -> None:
        """When a song changes key, packet_chart should print it as one paragraph, no break.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), ("G", "A"))

        # Assert
        assert len(built.document.paragraphs) == 1
        assert not built.document.paragraphs[0].column_break_before
        assert "Chorus  modulate to A" in texts(built.document)

    def test_the_chart_is_otherwise_the_keyed_chart(self) -> None:
        """When no option is given, packet_chart should print the keyed chart's lines.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of(tempo="90"))
        keyed = keyed_chart(song, ("G",))

        # Act
        packet = packet_chart(song, ("G",), sheet=CHART)

        # Assert
        assert with_format(packet.document)[:-2] == with_format(keyed.document)[:-2]
        assert packet.notes == keyed.notes

"""Unit tests for :mod:`songsheets.compose.header` (rules 1.5, 2.1, 2.2; spec D10)."""

import pytest

from songsheets.compose.header import (
    ccli_line,
    closing_lines,
    missing_notes,
    page_setup,
    roadmap_line,
    title_lines,
    with_cues,
    with_hymnal,
)
from songsheets.compose.model import ComposeError
from songsheets.docx_io import Line, PageSetup, Run
from songsheets.profile import CCLI_LICENSE_ENV, CHART, PACKET, SLIDE_LYRICS
from tests.compose_helpers import LICENSE, song_of

pytestmark = pytest.mark.usefixtures("lorem_license")

COPYRIGHT_SIGN = chr(0xA9)


class TestCcliLine:
    """Tests of :func:`songsheets.compose.header.ccli_line`."""

    @pytest.mark.parametrize(
        ("directives", "expected"),
        [
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: 0000 Lorem Ipsum Publishing}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing "
                f"CCLI License # {LICENSE}",
                id="both parts",
            ),
            pytest.param(
                ["{meta: ccli 0000000}"],
                f"CCLI Song # 0000000 CCLI License # {LICENSE}",
                id="number only",
            ),
            pytest.param(
                ["{copyright: 0000 Lorem Ipsum Publishing}"],
                f"{COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
                id="copyright only",
            ),
            pytest.param([], None, id="neither: no line"),
            pytest.param(["{copyright: }"], None, id="blank copyright: no line"),
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright:   }"],
                f"CCLI Song # 0000000 CCLI License # {LICENSE}",
                id="blank copyright is left out",
            ),
        ],
    )
    def test_the_parts_present_are_printed(
        self, directives: list[str], expected: str | None
    ) -> None:
        """When the source has some CCLI details, ccli_line should print only those.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{title: Lorem}", *directives)

        # Act
        line = ccli_line(song)

        # Assert
        assert line == expected

    def test_a_combined_file_stops_before_the_license(self) -> None:
        """When the license is left to the footer, ccli_line should stop before it.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")

        # Act
        line = ccli_line(song, with_license=False)

        # Assert
        assert line == "CCLI Song # 0000000"

    def test_an_unset_license_is_a_compose_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license number is not set, ccli_line should say how to set it.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV)
        song = song_of("{meta: ccli 0000000}")

        # Act & Assert
        with pytest.raises(ComposeError, match=CCLI_LICENSE_ENV):
            ccli_line(song)


class TestMissingNotes:
    """Tests of :func:`songsheets.compose.header.missing_notes`."""

    @pytest.mark.parametrize(
        ("directives", "expected"),
        [
            pytest.param(
                ["{composer: Lorem}", "{meta: ccli 0000000}", "{copyright: 0000 Lorem}"],
                [],
                id="nothing missing",
            ),
            pytest.param(
                ["{meta: ccli 0000000}"],
                [
                    "no {composer}: the authors line is left out",
                    "no {copyright}: the CCLI line has no copyright",
                ],
                id="composer and copyright",
            ),
            pytest.param(
                ["{composer: Lorem}", "{copyright: 0000 Lorem}"],
                ["no {meta: ccli}: the CCLI line has no song number"],
                id="ccli number",
            ),
            pytest.param(
                ["{composer: Lorem}"],
                ["no {meta: ccli} and no {copyright}: the CCLI line is left out"],
                id="both CCLI parts",
            ),
            pytest.param(
                ["{composer: }", "{meta: ccli 0000000}", "{copyright: }"],
                [
                    "no {composer}: the authors line is left out",
                    "no {copyright}: the CCLI line has no copyright",
                ],
                id="blank composer and copyright",
            ),
        ],
    )
    def test_each_missing_part_is_named(self, directives: list[str], expected: list[str]) -> None:
        """When the source lacks header details, missing_notes should name each (D10).

        Function under test: :func:`songsheets.compose.header.missing_notes`
        """
        # Arrange
        song = song_of("{title: Lorem}", *directives)

        # Act
        notes = missing_notes(song)

        # Assert
        assert notes == expected


class TestTitleLines:
    """Tests of :func:`songsheets.compose.header.title_lines`."""

    def test_title_and_authors_on_a_chart(self) -> None:
        """When a chart's header is made, title_lines should follow rules 2.1.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange
        song = song_of("{title: Lorem Ipsum}", "{composer: Dolor Sit, Amet Lorem}")

        # Act
        lines = title_lines(song, CHART, authors_break_italic=False)

        # Assert
        assert lines == [
            Line((Run("Lorem Ipsum", 16, bold=True),), 14, True, False),
            Line((Run("Dolor Sit, Amet Lorem", 10, italic=True),), 12, False, False),
        ]

    def test_a_slide_sheet_has_an_italic_authors_break(self) -> None:
        """When a slide sheet's header is made, title_lines should end authors in italic 10 pt.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange
        song = song_of("{title: Lorem Ipsum}", "{composer: Dolor Sit}")

        # Act
        lines = title_lines(song, SLIDE_LYRICS, authors_break_italic=True)

        # Assert
        assert lines[1] == Line((Run("Dolor Sit", 10, italic=True),), 10, False, True)

    def test_a_blank_composer_has_no_authors_line(self) -> None:
        """When the composer is blank, title_lines should leave the authors line out.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act
        lines = title_lines(
            song_of("{title: Lorem}", "{composer: }"), CHART, authors_break_italic=False
        )

        # Assert
        assert len(lines) == 1

    def test_a_blank_title_is_an_error(self) -> None:
        """When the title is blank, title_lines should refuse as it does for none.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=r"no \{title\}"):
            title_lines(song_of("{title: }"), CHART, authors_break_italic=False)

    def test_no_composer_no_authors_line(self) -> None:
        """When there is no composer, title_lines should leave the authors line out.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act
        lines = title_lines(song_of("{title: Lorem}"), CHART, authors_break_italic=False)

        # Assert
        assert len(lines) == 1

    def test_no_title_is_an_error(self) -> None:
        """When the source has no title, title_lines should refuse.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="no \\{title\\}"):
            title_lines(song_of("{composer: Lorem}"), CHART, authors_break_italic=False)


class TestRoadmapLine:
    """Tests of :func:`songsheets.compose.header.roadmap_line`."""

    @pytest.mark.parametrize(
        ("roadmap", "tempo", "numbers", "expected"),
        [
            pytest.param(
                "V1-C",
                "64",
                False,
                (Run("V1-C", 12, bold=True), Run("    64 bpm", 12)),
                id="keyed",
            ),
            pytest.param(
                "V1-C",
                "88-95 bpm",
                True,
                (
                    Run("V1-C", 12, bold=True),
                    Run("    88-95 bpm       ", 12),
                    Run("Key: ", 12, bold=True),
                ),
                id="numbers, tempo already with bpm",
            ),
            pytest.param(None, "64", False, (Run("64 bpm", 12),), id="no road map"),
            pytest.param("V1-C", "   ", False, (Run("V1-C", 12, bold=True),), id="blank tempo"),
            pytest.param(None, "  64 ", False, (Run("64 bpm", 12),), id="tempo is stripped"),
            pytest.param(None, "120 BPM", False, (Run("120 BPM", 12),), id="BPM in capitals"),
            pytest.param(
                None, "60 bpm (half time)", False, (Run("60 bpm (half time)", 12),), id="bpm inside"
            ),
            pytest.param("V1-C", None, False, (Run("V1-C", 12, bold=True),), id="no tempo"),
            pytest.param(None, None, True, (Run("Key: ", 12, bold=True),), id="numbers, only Key"),
        ],
    )
    def test_parts(
        self, roadmap: str | None, tempo: str | None, numbers: bool, expected: tuple[Run, ...]
    ) -> None:
        """When a road map line is made, roadmap_line should follow rules 2.2.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        # Arrange & Act
        line = roadmap_line(roadmap, tempo, CHART, numbers=numbers)

        # Assert
        assert line == Line(expected, 7)

    def test_a_blank_road_map_is_left_out(self) -> None:
        """When the road map is blank, roadmap_line should print the tempo alone.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        # Arrange & Act
        line = roadmap_line("  ", "64", CHART, numbers=False)

        # Assert
        assert line == Line((Run("64 bpm", 12),), 7)

    def test_nothing_to_print_gives_none(self) -> None:
        """When a keyed chart has neither road map nor tempo, roadmap_line should give None.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        assert roadmap_line(None, None, CHART, numbers=False) is None


class TestClosingLines:
    """Tests of :func:`songsheets.compose.header.closing_lines`."""

    def test_spacer_ccli_line_and_mark(self) -> None:
        """When a sheet is closed, closing_lines should add one spacer, the CCLI line, the mark.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")
        body = [Line((Run("Lorem", 12),), 12)]

        # Act
        lines = closing_lines(body, song, CHART)

        # Assert
        assert lines[1:] == [
            Line((), 7),
            Line((Run(f"CCLI Song # 0000000 CCLI License # {LICENSE}", 6),), 6),
            Line((), 7),
        ]

    def test_an_ending_spacer_is_not_doubled_and_no_ccli_ends_there(self) -> None:
        """When the body ends in a spacer and there is no CCLI line, closing_lines adds nothing.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        body = [Line((Run("Lorem", 12),), 12), Line((), 7)]

        # Act
        lines = closing_lines(body, song_of("{title: Lorem}"), CHART)

        # Assert
        assert lines == body

    def test_a_combined_file_stops_the_ccli_line_before_the_license(self) -> None:
        """When with_license is False, closing_lines should print the CCLI line without it.

        Function under test: :func:`songsheets.compose.header.closing_lines`
        """
        # Arrange
        song = song_of("{meta: ccli 0000000}")
        body = [Line((Run("Lorem", 12),), 12)]

        # Act
        lines = closing_lines(body, song, CHART, with_license=False)

        # Assert
        assert lines[2] == Line((Run("CCLI Song # 0000000", 6),), 6)


class TestWithHymnal:
    """Tests of :func:`songsheets.compose.header.with_hymnal`."""

    def test_adds_the_number_to_the_title_when_it_fits(self) -> None:
        """When title and number fit, with_hymnal should end the title line with the number.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(
            song_of("{title: Lorem}", "{composer: Dolor Sit}"), PACKET, authors_break_italic=False
        )

        # Act
        result = with_hymnal(header, "7", PACKET)

        # Assert
        assert [(run.text, run.size) for run in result[0].runs] == [("Lorem", 16), ("  (7)", 12)]
        assert result[1:] == header[1:]

    @pytest.mark.parametrize("hymnal", ["14o", "\u0663", "", " 3", "-3", "1.5"])
    def test_a_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a whole number, with_hymnal should raise ComposeError.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(song_of("{title: Lorem}"), PACKET, authors_break_italic=False)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"hymnal .*whole number"):
            with_hymnal(header, hymnal, PACKET)


class TestWithCues:
    """Tests of :func:`songsheets.compose.header.with_cues`."""

    def test_adds_one_cue_after_the_road_map(self) -> None:
        """When there is a road map and one cue, with_cues should add the cue in bold italic.

        Function under test: :func:`songsheets.compose.header.with_cues`
        """
        # Arrange
        roadmap = roadmap_line("V1", None, PACKET, numbers=False)

        # Act
        line = with_cues(roadmap, ("capo 3 (Bb)",), PACKET)

        # Assert
        assert [(run.text, run.size, run.bold, run.italic) for run in line.runs] == [
            ("V1  ", 12, True, False),
            ("capo 3 (Bb)", 11, True, True),
        ]

    def test_a_cue_with_a_control_character_is_refused(self) -> None:
        """When a cue holds a character a Word file cannot hold, with_cues should refuse it.

        Function under test: :func:`songsheets.compose.header.with_cues`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="a cue"):
            with_cues(None, ("lorem\x0b",), PACKET)


class TestPageSetup:
    """Tests of :func:`songsheets.compose.header.page_setup`."""

    def test_the_chart_page(self) -> None:
        """When a chart's page is set up, page_setup should give rules 1.1's values.

        Function under test: :func:`songsheets.compose.header.page_setup`
        """
        # Arrange & Act
        page = page_setup(CHART)

        # Assert
        assert page == PageSetup(12240, 15840, 432, 288, 288, 288, 2, 144)


class TestHeaderText:
    """Tests of the header's refusal of text a Word file cannot hold."""

    @pytest.mark.parametrize(
        ("directives", "place"),
        [
            pytest.param(["{title: Lorem\x01Ipsum}"], r"\{title\}", id="title"),
            pytest.param(
                ["{title: Lorem}", "{composer: Lorem\x01Ipsum}"], r"\{composer\}", id="composer"
            ),
        ],
    )
    def test_the_title_lines_refuse_a_control_character(
        self, directives: list[str], place: str
    ) -> None:
        """When the title or composer holds a control character, title_lines should name it.

        Function under test: :func:`songsheets.compose.header.title_lines`
        """
        # Arrange
        song = song_of(*directives)

        # Act & Assert
        with pytest.raises(ComposeError, match=rf"^{place}: .*U\+0001"):
            title_lines(song, CHART, authors_break_italic=False)

    def test_the_ccli_line_refuses_a_control_character(self) -> None:
        """When the copyright holds a control character, ccli_line should name it.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{copyright: 0000 Lorem\x01}")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^\{copyright\}: .*U\+0001"):
            ccli_line(song)

    @pytest.mark.parametrize(
        ("roadmap", "tempo", "place"),
        [("V1\x01", None, r"\{x_roadmap\}"), (None, "64\x01", r"\{tempo\}")],
    )
    def test_the_road_map_line_refuses_a_control_character(
        self, roadmap: str | None, tempo: str | None, place: str
    ) -> None:
        """When the road map or tempo holds a control character, roadmap_line should name it.

        Function under test: :func:`songsheets.compose.header.roadmap_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=rf"^{place}: .*U\+0001"):
            roadmap_line(roadmap, tempo, CHART, numbers=False)

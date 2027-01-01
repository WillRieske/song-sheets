"""Unit tests for :mod:`songsheets.compose.header` (rules 1.5, 2.1, 2.2; spec D10)."""

from dataclasses import replace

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
from songsheets.metrics import Face, text_width
from songsheets.profile import (
    CCLI_LICENSE_ENV,
    CHART,
    PACKET,
    SLIDE_LYRICS,
)
from tests.compose_helpers import LICENSE, sheet_with_column_width, song_of

pytestmark = pytest.mark.usefixtures("lorem_license")

COPYRIGHT_SIGN = chr(0xA9)
PUBLISHER = "Lorem Ipsum Publishing (w. by Dolor Sit)"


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
            pytest.param(
                ["{copyright: Lorem/Ipsum: Public Domain}"],
                f"{COPYRIGHT_SIGN} Lorem/Ipsum: Public Domain",
                id="public domain: no license",
            ),
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: Lorem/Ipsum: Public Domain}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} Lorem/Ipsum: Public Domain "
                f"CCLI License # {LICENSE}",
                id="public domain with a number keeps the license",
            ),
            pytest.param(
                ["{copyright: Lorem: Public Domain Ipsum: 0000 Dolor}"],
                f"{COPYRIGHT_SIGN} Lorem: Public Domain Ipsum: 0000 Dolor CCLI License # {LICENSE}",
                id="half in the public domain keeps the license",
            ),
            pytest.param([], None, id="neither: no line"),
            pytest.param(["{copyright: }"], None, id="blank copyright: no line"),
            pytest.param(["{copyright: " + COPYRIGHT_SIGN + "}"], None, id="only a sign: no line"),
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: " + COPYRIGHT_SIGN + "}"],
                f"CCLI Song # 0000000 CCLI License # {LICENSE}",
                id="only a sign is left out",
            ),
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

    PASTED = (
        "{copyright: CCLI Song # 0000000 " + COPYRIGHT_SIGN + " Lorem Ipsum Publishing "
        "(w. by Dolor Sit) CCLI License # 99999}"
    )

    @pytest.mark.parametrize(
        ("directives", "expected"),
        [
            pytest.param(
                [PASTED, "{year: 2001}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 2001 {PUBLISHER}",
                id="a whole CCLI line in the copyright, the year in its own directive",
            ),
            pytest.param(
                [PASTED],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} {PUBLISHER}",
                id="a whole CCLI line in the copyright, no year",
            ),
            pytest.param(
                ["{meta: ccli 1111111}", PASTED, "{year: 2001}"],
                f"CCLI Song # 1111111 {COPYRIGHT_SIGN} 2001 {PUBLISHER}",
                id="the song number of the meta line wins",
            ),
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: (c) 2001 Lorem Ipsum Publishing}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 2001 Lorem Ipsum Publishing",
                id="a copyright sign of its own is not doubled",
            ),
            pytest.param(
                ["{copyright: " + COPYRIGHT_SIGN + " 2001 Lorem}", "{year: 2001}"],
                f"{COPYRIGHT_SIGN} 2001 Lorem",
                id="a year already in the copyright is not added again",
            ),
            pytest.param(
                ["{meta: ccli 0000000}", "{copyright: Lorem Ipsum Publishing}", "{year: 2001}"],
                f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 2001 Lorem Ipsum Publishing",
                id="a year directive is put before the copyright",
            ),
            pytest.param(
                ["{meta: ccli 0000000}", "{year: 2001}"],
                "CCLI Song # 0000000",
                id="a year with no copyright prints nothing",
            ),
            pytest.param(
                ["{copyright: 0000 CCLI License Lorem}"],
                f"{COPYRIGHT_SIGN} 0000 CCLI License Lorem",
                id="a copyright that only mentions the license is kept whole",
            ),
        ],
    )
    def test_a_ccli_line_pasted_into_the_copyright_is_not_printed_twice(
        self, directives: list[str], expected: str
    ) -> None:
        """When the copyright holds a CCLI line, ccli_line should print one clean line.

        The number, the sign and the license number of a pasted line are read out of the
        copyright, so the line has the number once, one sign and no license number.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{title: Lorem}", *directives)

        # Act
        line = ccli_line(song, with_license=False)

        # Assert
        assert line == expected

    def test_a_pasted_line_gets_the_footer_license_once(self) -> None:
        """When the license is wanted, ccli_line should end a pasted line with the set license.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        song = song_of("{title: Lorem}", self.PASTED, "{year: 2001}")

        # Act
        line = ccli_line(song)

        # Assert
        assert line is not None
        assert line.endswith(f"(w. by Dolor Sit) CCLI License # {LICENSE}")
        assert line.count("CCLI License") == 1

    def test_a_pasted_line_has_no_missing_note_for_the_number_it_holds(self) -> None:
        """When the copyright holds the song number, missing_notes should not say it is missing.

        Function under test: :func:`songsheets.compose.header.missing_notes`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{composer: Dolor Sit}", self.PASTED)

        # Act
        notes = missing_notes(song)

        # Assert
        assert notes == []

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

    def test_a_public_domain_line_needs_no_license_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a public domain song has no number, ccli_line should not read the license.

        Function under test: :func:`songsheets.compose.header.ccli_line`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV)
        song = song_of("{copyright: Lorem/Ipsum: Public Domain}")

        # Act
        line = ccli_line(song)

        # Assert
        assert line == f"{COPYRIGHT_SIGN} Lorem/Ipsum: Public Domain"


class TestMissingNotes:
    """Tests of :func:`songsheets.compose.header.missing_notes`."""

    @pytest.mark.parametrize(
        "credit", ["Public Domain", "Lorem/Ipsum: Public Domain", "Lorem & Ipsum: public domain"]
    )
    def test_a_public_domain_song_needs_no_ccli_number(self, credit: str) -> None:
        """When the copyright is a public domain credit, missing_notes should not ask for ccli.

        Function under test: :func:`songsheets.compose.header.missing_notes`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{composer: Lorem}", f"{{copyright: {credit}}}")

        # Act
        notes = missing_notes(song)

        # Assert
        assert notes == []

    def test_a_copyright_that_is_not_public_domain_still_asks_for_ccli(self) -> None:
        """When the copyright is a publisher's, missing_notes should still note no ccli.

        Function under test: :func:`songsheets.compose.header.missing_notes`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{composer: Lorem}", "{copyright: 0000 Lorem}")

        # Act & Assert
        assert missing_notes(song) == ["no {meta: ccli}: the CCLI line has no song number"]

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

    def test_adds_the_acronym_and_number_to_the_title_when_they_fit(self) -> None:
        """When title and acronym with number fit, with_hymnal should end the title with them.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(
            song_of("{title: Lorem}", "{composer: Dolor Sit}"), PACKET, authors_break_italic=False
        )

        # Act
        result = with_hymnal(header, "GS 517", PACKET)

        # Assert
        assert [(run.text, run.size, run.bold) for run in result[0].runs] == [
            ("Lorem", 16, True),
            ("  (GS 517)", 12, False),
        ]
        assert result[1:] == header[1:]

    @staticmethod
    def title_filling_the_column(fits_with: str | None, overflows_with: str) -> str:
        """Return the shortest Lorem title that ``overflows_with`` makes too wide for the column.

        When ``fits_with`` is given, the title must also fit the column with that ending.
        """
        room = PACKET.column_width
        words = ["Lorem"]
        while True:
            title = " ".join(words)
            width = text_width(title, PACKET.title_pt, Face.BOLD)
            fits = fits_with is None or width + text_width(fits_with, PACKET.body_pt) <= room
            if fits and (width + text_width(overflows_with, PACKET.body_pt) > room):
                return title
            assert width <= room
            words.append("Lorem")

    def test_an_acronym_that_does_not_fit_starts_the_authors_line(self) -> None:
        """When only the acronym makes the line too wide, with_hymnal should move both.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = self.title_filling_the_column("  (130)", "  (TWC 130)")
        header = title_lines(
            song_of(f"{{title: {title}}}", "{composer: Dolor Sit}"),
            PACKET,
            authors_break_italic=True,
        )

        # Act
        result = with_hymnal(header, "TWC 130", PACKET)

        # Assert
        assert result[0] == header[0]
        assert [run.text for run in result[1].runs] == ["(TWC 130) ", "Dolor Sit"]

    def test_an_acronym_that_does_not_fit_and_no_authors_gets_a_line_of_its_own(self) -> None:
        """When the song has no composer, with_hymnal should give the acronym a line of its own.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = self.title_filling_the_column(None, "  (TWC 130)")
        header = title_lines(song_of(f"{{title: {title}}}"), PACKET, authors_break_italic=False)

        # Act
        result = with_hymnal(header, "TWC 130", PACKET)

        # Assert
        assert len(result) == 2
        assert [run.text for run in result[1].runs] == ["(TWC 130)"]

    @pytest.mark.parametrize(
        "hymnal",
        ["14o", "\u0663", "", " 3", "-3", "1.5", "gs 517", "GS517x", "GS  517", "1GS 517", "GS"],
    )
    def test_a_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a whole number, with_hymnal should raise ComposeError.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = title_lines(song_of("{title: Lorem}"), PACKET, authors_break_italic=False)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"hymnal .*whole number"):
            with_hymnal(header, hymnal, PACKET)

    @staticmethod
    def title_nearly_filling_the_column() -> str:
        """Return a Lorem title that fits the PACKET column alone but not with ``  (7)``."""
        room = PACKET.column_width
        number = text_width("  (7)", PACKET.body_pt)
        words: list[str] = []
        while True:
            words.append("Lorem")
            title = " ".join(words)
            width = text_width(title, PACKET.title_pt, Face.BOLD)
            if width + number > room:
                assert width <= room
                return title

    def test_a_number_that_does_not_fit_starts_the_authors_line(self) -> None:
        """When title and number are too wide, with_hymnal should move the number to the authors.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = self.title_nearly_filling_the_column()
        header = title_lines(
            song_of(f"{{title: {title}}}", "{composer: Dolor Sit}"),
            PACKET,
            authors_break_italic=True,
        )
        header[1] = replace(header[1], break_bold=True)

        # Act
        result = with_hymnal(header, "7", PACKET)

        # Assert
        assert result[0] == header[0]
        moved = result[1]
        assert [(run.text, run.size, run.italic) for run in moved.runs] == [
            ("(7) ", PACKET.body_pt, False),
            ("Dolor Sit", PACKET.authors_pt, True),
        ]
        assert (moved.break_size, moved.break_italic, moved.break_bold) == (
            header[1].break_size,
            True,
            True,
        )

    def test_a_number_that_does_not_fit_and_no_authors_gets_a_line_of_its_own(self) -> None:
        """When the song has no composer, with_hymnal should put a too wide number on its own line.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = self.title_nearly_filling_the_column()
        header = title_lines(song_of(f"{{title: {title}}}"), PACKET, authors_break_italic=False)

        # Act
        result = with_hymnal(header, "7", PACKET)

        # Assert
        assert result[0] == header[0]
        assert len(result) == 2
        assert [(run.text, run.size) for run in result[1].runs] == [("(7)", PACKET.body_pt)]
        assert result[1].break_size == PACKET.authors_break_pt

    def test_a_title_wider_than_the_column_is_set_at_14_point(self) -> None:
        """When the title alone is wider than the column, with_hymnal should set it at 14 pt.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = " ".join(["Lorem"] * 40)
        header = title_lines(song_of(f"{{title: {title}}}"), PACKET, authors_break_italic=False)

        # Act
        result = with_hymnal(header, "7", PACKET)

        # Assert
        assert [(run.text, run.size, run.bold) for run in result[0].runs] == [(title, 14.0, True)]
        assert (result[0].break_size, result[0].break_bold) == (header[0].break_size, True)

    def test_a_title_and_number_that_just_fill_the_column_stay_on_one_line(self) -> None:
        """When title and number exactly fill the column, with_hymnal should keep them together.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = "Lorem ipsum"
        exact = text_width(title, PACKET.title_pt, Face.BOLD) + text_width("  (7)", PACKET.body_pt)
        sheet = sheet_with_column_width(PACKET, exact)
        header = title_lines(song_of(f"{{title: {title}}}"), sheet, authors_break_italic=False)

        # Act
        result = with_hymnal(header, "7", sheet)

        # Assert
        assert [(run.text, run.size) for run in result[0].runs] == [
            (title, 16),
            ("  (7)", 12),
        ]
        assert len(result) == 1

    def test_a_title_as_wide_as_the_column_keeps_its_size(self) -> None:
        """When the title exactly fills the column, with_hymnal should not set it at 14 pt.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        title = "Amet"
        sheet = sheet_with_column_width(PACKET, text_width(title, PACKET.title_pt, Face.BOLD))
        header = title_lines(song_of(f"{{title: {title}}}"), sheet, authors_break_italic=False)

        # Act
        result = with_hymnal(header, "7", sheet)

        # Assert
        assert [(run.text, run.size, run.bold) for run in result[0].runs] == [(title, 16, True)]
        assert [(run.text, run.size) for run in result[1].runs] == [("(7)", 12)]

    def test_a_title_with_a_character_outside_the_fonts_is_a_compose_error(self) -> None:
        """When the title holds a character no font has, with_hymnal should raise ComposeError.

        Function under test: :func:`songsheets.compose.header.with_hymnal`
        """
        # Arrange
        header = [
            Line((Run("Lorem \U0001f600", PACKET.title_pt, bold=True),), PACKET.title_break_pt)
        ]

        # Act & Assert
        with pytest.raises(ComposeError, match="the title"):
            with_hymnal(header, "7", PACKET)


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

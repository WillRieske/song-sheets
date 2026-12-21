"""Tests of :mod:`songsheets.commands.round_trip`: a chart imported, built again, compared."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro
from songsheets.commands.build import LEGEND
from songsheets.commands.round_trip import RoundTrip, not_run, round_trip
from songsheets.docx_io import Footer, Run, read_docx, to_bytes
from songsheets.importers import import_file
from songsheets.render import RenderError
from tests.build_tree import SAMPLE_SOURCE, font_width_draw
from tests.compare_helpers import CHORD_LINE, last_chord_moved
from tests.import_helpers import OPTIONS, write_built

pytestmark = pytest.mark.usefixtures("lorem_license")

KEYED_HEADING = "round trip: built again as a keyed chart and compared with Lorem Ipsum - G.docx"


def keyed_round_trip(tmp_path: Path) -> RoundTrip:
    """Build, import and round trip the keyed Lorem chart; return the result."""
    chart = write_built(tmp_path, numbers=False)
    return round_trip(import_file(chart, OPTIONS), chart, draw=font_width_draw)


class TestRoundTrip:
    """Tests of :func:`songsheets.commands.round_trip.round_trip`."""

    def test_a_chart_the_toolkit_built_comes_back_the_same(self, tmp_path: Path) -> None:
        """When a toolkit-built chart is imported, round_trip should find no chord moved.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading == KEYED_HEADING
        assert result.lines == ("the same", "largest move: 0.00 pt")
        assert result.comparison is not None and result.comparison.same

    def test_a_numbers_chart_comes_back_the_same(self, tmp_path: Path) -> None:
        """When a numbers chart is imported, round_trip should build it as a numbers chart.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=True)
        imported = import_file(chart, OPTIONS)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading == (
            "round trip: built again as a numbers chart and compared with Lorem Ipsum - #.docx"
        )
        assert result.lines == ("the same", "largest move: 0.00 pt")

    def test_a_chord_that_moved_is_listed_with_the_largest_move(self, tmp_path: Path) -> None:
        """When a chord stands one space further right, round_trip should list it.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.lines == (
            "1 chord moved",
            "line 7 (Lorem ipsum): C moved 3.34 pt right",
            "largest move: 3.34 pt",
        )
        assert result.comparison is not None
        assert result.comparison.moved[0].place == "line 7 (Lorem ipsum)"

    def test_a_move_under_the_allowance_does_not_mention_all(self, tmp_path: Path) -> None:
        """When a chord moved less than the allowance, round_trip should not print --all.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart, fine=True)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.lines == ("the same", "largest move: 0.56 pt")
        assert not any(line.endswith("--all lists them") for line in result.lines)
        assert result.comparison is not None
        assert any(line.endswith("--all lists them") for line in result.comparison.notes())

    def test_a_line_the_build_lacks_comes_with_the_legend(self, tmp_path: Path) -> None:
        """When the original has a line the build lacks, round_trip should give the legend.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        document = read_docx(chart)
        paragraph = document.paragraphs[0]
        last = paragraph.lines[CHORD_LINE + 1]
        extra = replace(last, runs=(replace(last.runs[0], text="Lorem additum"),))
        longer = replace(paragraph, lines=(*paragraph.lines, extra))
        chart.write_bytes(to_bytes(replace(document, paragraphs=(longer,))))

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.lines[0].endswith("added")
        assert result.lines[1] == LEGEND

    def test_more_than_twelve_detail_lines_end_with_how_many_more(self, tmp_path: Path) -> None:
        """When more than 12 lines differ, round_trip should print 12 and count the rest.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        other = chordpro.read(
            SAMPLE_SOURCE.read_text(encoding="utf-8")
            .replace("dolor", "tempor")
            .replace("sit", "quis")
            .replace("Dolor", "Tempor")
            .replace("lorem", "nulla")
            .replace("amet", "elit")
            .replace("adipiscing", "labore")
            .replace("Consectetur", "Magna")
        )
        imported = replace(import_file(chart, OPTIONS), song=other)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert len(result.lines) == 1 + 12 + 1
        assert result.lines[-1].startswith("and ") and result.lines[-1].endswith(" more")

    def test_a_song_the_build_refuses_is_not_run(self, tmp_path: Path) -> None:
        """When the song has chords but no key, round_trip should say it was not run.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        keyless = replace(imported, song=replace(imported.song, key=None))

        # Act
        result = round_trip(keyless, chart, draw=font_width_draw)

        # Assert
        assert result.heading.startswith("round trip: not run:")
        assert result.lines == ()
        assert result.comparison is None

    def test_a_chart_with_a_footer_is_not_run(self, tmp_path: Path) -> None:
        """When the original has a page footer, round_trip should say it was not run.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        footer = Footer(center=(Run("Lorem", 8),), page_number_size=None)
        chart.write_bytes(to_bytes(replace(read_docx(chart), footer=footer)))

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading.startswith("round trip: not run: ")
        assert "page footer cannot be compared" in result.heading
        assert result.comparison is None

    def test_a_drawing_that_fails_is_not_run(self, tmp_path: Path) -> None:
        """When the drawing fails, round_trip should say it was not run, with the error.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        def stopped(path: Path) -> list[object]:
            raise RenderError("stopped")

        # Act
        result = round_trip(imported, chart, draw=stopped)  # type: ignore[arg-type]

        # Assert
        assert result == not_run("stopped")

    def test_a_disk_that_fails_is_not_run(self, tmp_path: Path) -> None:
        """When the disk fails, round_trip should say it was not run, with the reason.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        def failing(path: Path) -> list[object]:
            raise OSError("disk")

        # Act
        result = round_trip(imported, chart, draw=failing)  # type: ignore[arg-type]

        # Assert
        assert result == not_run("disk")

    def test_nothing_is_written_beside_the_original(self, tmp_path: Path) -> None:
        """When the round trip runs, round_trip should leave the original's folder as it was.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        before = sorted(path.name for path in tmp_path.iterdir())

        # Act
        round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert sorted(path.name for path in tmp_path.iterdir()) == before


class TestNotRun:
    """Tests of :func:`songsheets.commands.round_trip.not_run`."""

    def test_the_reason_follows_not_run(self) -> None:
        """When given a reason, not_run should head the result with it.

        Function under test: :func:`songsheets.commands.round_trip.not_run`
        """
        assert not_run("a text file has no drawn chart to compare with").heading == (
            "round trip: not run: a text file has no drawn chart to compare with"
        )

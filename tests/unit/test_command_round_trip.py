"""Tests of :mod:`songsheets.commands.round_trip`: a chart imported, built again, compared."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro
from songsheets.commands.build import LEGEND
from songsheets.commands.round_trip import _lines, not_run, round_trip
from songsheets.compare import Comparison, Moved
from songsheets.importers import import_file
from songsheets.render import Page, RenderError
from tests.build_tree import SAMPLE_SOURCE, font_width_draw
from tests.compare_helpers import last_chord_moved
from tests.import_helpers import OPTIONS, add_footer, add_line_the_build_lacks, write_built

pytestmark = pytest.mark.usefixtures("lorem_license")

SAMPLE_MOVES = (
    "line 27 (Dolor sit): G moved 2.78 pt right",
    "line 29 (Ut enim): G/B moved 10.01 pt right",
    "line 35 (Duis aute): G/B moved 2.23 pt right",
    "line 65 (Accusantium doloremque): Am moved 2.23 pt right",
)
"""The four chords of the Lorem sample the import puts on a syllable start (spec section 1)."""
NUMBERS_MOVES = (
    "line 27 (Dolor sit): 1 moved 2.78 pt right",
    "line 29 (Ut enim): 1/3 moved 10.01 pt right",
    "line 35 (Duis aute): 1/3 moved 2.23 pt right",
    "line 65 (Accusantium doloremque): 2m moved 3.34 pt right",
)
KEYED_HEADING = "round trip: built again as a keyed chart and compared with Lorem Ipsum - G.docx"


class TestRoundTrip:
    """Tests of :func:`songsheets.commands.round_trip.round_trip`."""

    def test_a_chart_the_toolkit_built_comes_back_with_only_the_four_corrected_chords_moved(
        self, tmp_path: Path
    ) -> None:
        """When a toolkit-built chart is imported, round_trip should list only the four corrected.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading == KEYED_HEADING
        assert result.lines == ("4 chords moved", "largest move: 10.01 pt", *SAMPLE_MOVES)
        assert result.comparison is not None and not result.comparison.same

    def test_a_numbers_chart_comes_back_with_only_the_four_corrected_chords_moved(
        self, tmp_path: Path
    ) -> None:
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
        assert result.lines == ("4 chords moved", "largest move: 10.01 pt", *NUMBERS_MOVES)

    def test_a_chord_that_moved_is_listed_with_the_largest_move(self, tmp_path: Path) -> None:
        """When a chord stands one space further right, round_trip should list it.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False, corrected=True)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.lines == (
            "1 chord moved",
            "largest move: 3.34 pt",
            "line 7 (Lorem ipsum): C moved 3.34 pt right",
        )
        assert result.comparison is not None
        assert result.comparison.moved[0].place == "line 7 (Lorem ipsum)"

    def test_a_cue_that_moved_is_listed_but_is_not_the_largest_move(self) -> None:
        """When only a cue's word moved, _lines should say 0.00 pt largest and list the cue word.

        Function under test: :func:`songsheets.commands.round_trip._lines`
        """
        # Arrange
        place = "line 7 (Lorem ipsum)"
        comparison = Comparison(moved=(Moved(place, "2nd", 7940, chord=False),))

        # Act
        lines = _lines(comparison)

        # Assert
        assert lines == (
            "1 cue word moved",
            "largest move: 0.00 pt",
            f"{place}: cue word 2nd moved 7.94 pt right",
        )

    def test_a_move_under_the_allowance_does_not_mention_all(self, tmp_path: Path) -> None:
        """When a chord moved less than the allowance, round_trip should not print --all.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False, corrected=True)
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
        add_line_the_build_lacks(chart)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.lines[0].endswith("added")
        assert result.lines[2] == LEGEND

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
        assert result.comparison is not None
        changed = len(result.comparison.lines_changed)
        assert len(result.lines) == 1 + 1 + 12 + 1
        assert result.lines[1] == "largest move: 0.00 pt"
        assert LEGEND not in result.lines
        assert result.lines[-1] == f"and {changed - 12} more"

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
        add_footer(chart)

        # Act
        result = round_trip(imported, chart, draw=font_width_draw)

        # Assert
        assert result.heading.startswith("round trip: not run: ")
        assert "page footer cannot be compared" in result.heading
        assert chart.name in result.heading
        assert str(tmp_path) not in result.heading
        assert result.lines == ()
        assert result.comparison is None

    def test_a_drawing_that_fails_is_not_run(self, tmp_path: Path) -> None:
        """When the drawing fails, round_trip should say it was not run, with the error.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        def stopped(path: Path) -> Sequence[Page]:
            raise RenderError("stopped")

        # Act
        result = round_trip(imported, chart, draw=stopped)

        # Assert
        assert result == not_run("stopped")

    def test_a_build_that_cannot_be_drawn_is_not_run_and_hides_the_temporary_path(
        self, tmp_path: Path
    ) -> None:
        """When the rebuilt chart is refused, round_trip should name it, not its temporary path.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)
        calls: list[Path] = []

        def build_drawn_empty(path: Path) -> Sequence[Page]:
            calls.append(path)
            return () if len(calls) == 1 else font_width_draw(path)

        # Act
        result = round_trip(imported, chart, draw=build_drawn_empty)

        # Assert
        assert result.heading.startswith("round trip: not run: ")
        assert "the rebuilt chart" in result.heading
        assert "songsheets-render-" not in result.heading

    def test_a_disk_that_fails_is_not_run(self, tmp_path: Path) -> None:
        """When the disk fails, round_trip should say it was not run, with the reason.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        chart = write_built(tmp_path, numbers=False)
        imported = import_file(chart, OPTIONS)
        last_chord_moved(chart, chart)

        def failing(path: Path) -> Sequence[Page]:
            raise OSError("disk")

        # Act
        result = round_trip(imported, chart, draw=failing)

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

"""Unit tests of the large print chart: the flag, the sizes, the ordinals and the 12 pt note."""

from pathlib import Path

import pytest

from songsheets.chordpro import Song, read_file
from songsheets.compose import is_large_print, keyed_chart, numbers_chart
from songsheets.compose.header import page_setup
from songsheets.compose.model import Built
from songsheets.docx_io import Line, Run, to_bytes
from songsheets.metrics import Face, text_width
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    PACKET,
    PACKET_LARGE_PRINT,
    SLIDE_LYRICS,
)
from tests.compose_helpers import all_lines, chord_starts, song_of, text_of

pytestmark = pytest.mark.usefixtures("lorem_license")

SOURCE = Path(__file__).resolve().parents[1] / "fixtures" / "lorem_sample_source.cho"
FITS_AT_12 = "instrumental: lorem ipsum dolor sit amet elit sed do"
"""A note wider than a 4 in column at 14 pt and narrower at 12 pt."""
TOO_WIDE_AT_12 = FITS_AT_12 + " lorem ipsum dolor sit amet elit sed do"
"""A note wider than the column even at 12 pt."""


def _runs(built: Built) -> list[Run]:
    """Return every run of every line of a built chart."""
    return [run for line in all_lines(built.document) for run in line.runs]


def _line_with(built: Built, text: str) -> Line:
    """Return the first line of a built chart whose text holds ``text``."""
    return next(line for line in all_lines(built.document) if text in text_of(line))


def _one_line_song(*lines: str) -> Song:
    """Read a Lorem song of one verse holding ``lines``, after any text written before it."""
    return song_of("{title: Lorem}", "{key: G}", *lines)


def _note_song(note: str, chord: str = "") -> Song:
    """Read a Lorem song with ``note`` as a comment outside every section."""
    return _one_line_song(
        f"{{comment_italic: {note}{chord}}}",
        "{start_of_verse: Verse 1}",
        "[G]Lorem ipsum",
        "{end_of_verse}",
    )


class TestIsLargePrint:
    """Tests of :func:`songsheets.compose.text.is_large_print`."""

    @pytest.mark.parametrize("sheet", [CHART_LARGE_PRINT, PACKET_LARGE_PRINT])
    def test_the_large_print_profiles_are_large_print(self, sheet: object) -> None:
        """When given a large print profile, is_large_print should return True.

        Function under test: is_large_print
        """
        # Arrange / Act
        result = is_large_print(sheet)  # type: ignore[arg-type]

        # Assert
        assert result is True

    @pytest.mark.parametrize("sheet", [CHART, PACKET, SLIDE_LYRICS])
    def test_the_other_profiles_are_not(self, sheet: object) -> None:
        """When given any other profile, is_large_print should return False.

        Function under test: is_large_print
        """
        # Arrange / Act
        result = is_large_print(sheet)  # type: ignore[arg-type]

        # Assert
        assert result is False


class TestKeyedChartLargePrint:
    """Tests of :func:`songsheets.compose.chart.keyed_chart` with ``large_print``."""

    def test_the_sizes_are_the_large_print_ones(self) -> None:
        """When large_print is True, keyed_chart should set every part at its large size.

        Function under test: keyed_chart
        """
        # Arrange
        song = read_file(SOURCE)

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        lines = all_lines(built.document)
        title = next(run for run in lines[0].runs if run.text.strip())
        assert (title.size, title.bold) == (18, True)
        assert any(run.size == 14 and not run.bold for run in _runs(built))
        assert any(run.size == 14 and run.bold for run in _runs(built))
        assert any(run.size == 12 and run.bold and run.italic for run in _runs(built))
        assert any(line.break_size == 8 and not line.runs for line in lines)
        assert {run.size for run in _line_with(built, "CCLI Song").runs} == {7}
        assert built.document.page == page_setup(CHART_LARGE_PRINT)

    def test_a_small_chord_word_is_11_pt(self) -> None:
        """When a chord has a small word, keyed_chart should set the word at 11 pt.

        Function under test: keyed_chart
        """
        # Arrange
        song = _one_line_song("{start_of_verse: Verse 1}", "[Gsus]Lorem ipsum", "{end_of_verse}")

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        word = next(run for run in _runs(built) if run.text == "sus")
        assert word.size == 11

    def test_chords_sit_over_their_syllables(self) -> None:
        """When a line fits at 14 pt, keyed_chart should put each chord over its syllable.

        Function under test: keyed_chart
        """
        # Arrange
        song = _one_line_song(
            "{start_of_verse: Verse 1}", "[G]Lorem [C]ipsum do[D]lor", "{end_of_verse}"
        )

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        starts = chord_starts(_line_with(built, "G"))
        lyric = "Lorem ipsum dolor"
        for (_, start), at in zip(starts, (0, 6, 14), strict=True):
            assert abs(start - text_width(lyric[:at], 14, Face.REGULAR)) <= 800


class TestNumbersChartLargePrint:
    """Tests of :func:`songsheets.compose.chart.numbers_chart` with ``large_print``."""

    def test_the_body_is_14_pt(self) -> None:
        """When large_print is True, numbers_chart should set the body at 14 pt.

        Function under test: numbers_chart
        """
        # Arrange
        song = read_file(SOURCE)

        # Act
        built = numbers_chart(song, large_print=True)

        # Assert
        assert any(run.size == 14 for run in _runs(built))
        assert not any(run.size == 12 and not run.bold for run in _runs(built))


class TestRegularChartIsUnchanged:
    """Tests that the default of ``large_print`` is the regular chart."""

    def test_the_default_is_the_regular_chart(self) -> None:
        """When large_print is False or left out, the chart should be the regular one.

        Function under test: keyed_chart
        """
        # Arrange
        song = read_file(SOURCE)

        # Act
        left_out = keyed_chart(song, ("G",))
        stated = keyed_chart(song, ("G",), large_print=False)
        numbers_out = numbers_chart(song)
        numbers_stated = numbers_chart(song, large_print=False)

        # Assert
        assert to_bytes(left_out.document) == to_bytes(stated.document)
        assert to_bytes(numbers_out.document) == to_bytes(numbers_stated.document)
        assert not any(run.size == 14 for run in _runs(left_out))
        assert not any(run.size == 14 for run in _runs(numbers_out))


class TestOrdinals:
    """Tests of the superscript ordinal ending of a cue on a large print chart."""

    SOURCE_LINES = (
        "{start_of_verse: Verse 1}",
        "{comment_italic: 1st time}",
        "{comment_italic: 2nd time}",
        "[G]Lorem [*2nd]ipsum",
        "[G] [C] [*3rd]",
        "[G]Lorem ipsum  [*4th time]",
        "{end_of_verse}",
    )

    def test_each_cue_has_a_superscript_ending(self) -> None:
        """When a chart is large print, a cue's ordinal ending should be its own superscript run.

        Function under test: keyed_chart
        """
        # Arrange
        song = _one_line_song(*self.SOURCE_LINES)

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        endings = [run for run in _runs(built) if run.superscript and run.italic]
        assert [run.text for run in endings] == ["st", "nd", "nd", "rd", "th"]
        assert all(run.size == 12 and run.bold for run in endings)

    def test_a_regular_chart_keeps_them_on_the_line(self) -> None:
        """When a chart is regular, keyed_chart should superscript no cue ending.

        Function under test: keyed_chart
        """
        # Arrange
        song = _one_line_song(*self.SOURCE_LINES)

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert not any(run.superscript and run.italic for run in _runs(built))


class TestNoteLine:
    """Tests of :func:`songsheets.compose.chordline.note_line` through a chart."""

    def test_a_note_too_wide_is_set_at_12_pt(self) -> None:
        """When a note is too wide at 14 pt but fits at 12, it should be set at 12 pt, with a note.

        Function under test: note_line
        """
        # Arrange
        song = _note_song(FITS_AT_12)

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        runs = _line_with(built, "lorem ipsum dolor").runs
        assert {run.size for run in runs} == {12}
        assert "Intro: note set at 12 pt to stay on one line" not in built.notes
        assert any(note.endswith("note set at 12 pt to stay on one line") for note in built.notes)

    def test_a_small_chord_word_in_it_is_10_pt(self) -> None:
        """When a note is set at 12 pt, a small chord word in it should be 10 pt.

        Function under test: note_line
        """
        # Arrange
        song = _note_song(FITS_AT_12 + " [Gsus]")

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        word = next(run for run in _runs(built) if run.text == "sus")
        assert word.size == 10

    def test_a_short_note_stays_at_14_pt(self) -> None:
        """When a note fits at 14 pt, it should stay 14 pt with no note.

        Function under test: note_line
        """
        # Arrange
        song = _note_song("instrumental: lorem")

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        assert {run.size for run in _line_with(built, "instrumental").runs} == {14}
        assert not any("note set at 12 pt" in note for note in built.notes)

    def test_a_note_too_wide_at_12_pt_is_reported(self) -> None:
        """When a note is wider than the column at 12 pt, both notes should be given.

        Function under test: note_line
        """
        # Arrange
        song = _note_song(TOO_WIDE_AT_12)

        # Act
        built = keyed_chart(song, ("G",), large_print=True)

        # Assert
        assert any(note.endswith("note set at 12 pt to stay on one line") for note in built.notes)
        assert any(note.endswith("wider than the column and is not cut") for note in built.notes)

    def test_a_regular_chart_gives_no_note(self) -> None:
        """When a chart is regular, a long note should give no note and stay at 12 pt.

        Function under test: note_line
        """
        # Arrange
        song = _note_song(TOO_WIDE_AT_12)

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert {run.size for run in _line_with(built, "lorem ipsum dolor").runs} == {12}
        assert not any("note" in note and "12 pt" in note for note in built.notes)
        assert not any(
            note.endswith("wider than the column and is not cut") for note in built.notes
        )

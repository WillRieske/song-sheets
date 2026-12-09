"""The four Lorem Ipsum samples rebuilt from one song source (spec 12.4; section 11 "Done").

The lyrics sheets are compared run for run. The charts are compared by measured chord
positions, from ``metrics`` widths: within 2.5 pt of the sample, and no chord reported off its
syllable by more than 0.8 pt. The rendered comparison in LibreOffice comes with ``render``.

The two chart copies share one road map and name the same chords.
A built chart matches its copy in every line except the chord lines; those are compared
by chord names and positions. The numbers sample does not agree on the lines of
``NUMBERS_FIXTURE_OFF_SYLLABLE`` (hand-placed chords off their syllables) and
``NUMBERS_CHORD_AFTER_THE_WORDS`` (rule 8 distance); each set has its own bound. The chart
copies were made before decision 12, so their cue ordinal endings are put on the line first
(:func:`ordinals_on_the_line`).
"""

from dataclasses import replace
from pathlib import Path

import pytest

from songsheets.chordpro import read_file
from songsheets.compose import congregation_lyrics, keyed_chart, numbers_chart, slide_lyrics
from songsheets.docx_io import Document, Line, from_bytes, read_docx, to_bytes
from tests.compose_helpers import (
    all_lines,
    chord_starts,
    text_of,
    with_format,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SOURCE = FIXTURES / "lorem_sample_source.cho"
SAMPLE_ALLOWANCE = 2500
"""How far a rebuilt chord may sit from a hand-made sample's chord (spec section 5, rule 7)."""

NUMBERS_FIXTURE_OFF_SYLLABLE = frozenset({25, 27, 33, 63})
"""The numbers sample's chord lines whose hand-placed chords sit off their syllables.

On these lines a chord of the numbers sample starts 2.6 to 4.0 pt from the syllable it belongs
to, while the rebuilt chord is within 0.7 pt of the syllable
(``test_no_chord_is_off_its_syllable``); the keyed sample agrees with the rebuilt chart. So
the rebuilt chord is up to 4.448 pt (4,448 mp) from the numbers sample's. The sample is not
changed.
"""

NUMBERS_FIXTURE_LARGEST_MOVE = 4448
"""The farthest, in millipoints, a rebuilt chord may start from the sample's on the lines of
``NUMBERS_FIXTURE_OFF_SYLLABLE``: 4.448 pt."""

NUMBERS_CHORD_AFTER_THE_WORDS = frozenset({29, 65})
"""The numbers sample's chord lines whose last chord sits after the last word.

That chord has no syllable. Spec section 5, rule 8 places it a fixed number of spaces after the
last letter, a distance measured on letter chords; number chords are narrower, so the rebuilt
chord starts up to 2.780 pt (2,780 mp) from the sample's. The rest of line 29 is within 0.6 pt
of the sample since the sample source writes its run with single spaces (rule 3).
"""

NUMBERS_CHORD_AFTER_THE_WORDS_LARGEST_MOVE = 2780
"""The farthest, in millipoints, a rebuilt chord may start from the sample's on the lines of
``NUMBERS_CHORD_AFTER_THE_WORDS``: 2.780 pt."""


def ordinals_on_the_line(document: Document) -> Document:
    """Return ``document`` with a cue's superscript ordinal ending put on the line.

    The chart fixtures were made before the user's answer of 2026-12-08 that a regular chart
    keeps the ``st`` of ``1st`` on the line (decision 12). The rule checker plan rewrites the
    two chart fixtures to match; doing it here too keeps this test right whichever plan lands
    first. Only bold italic superscript runs (a cue's ordinal ending) change.
    """

    def flat(line: Line) -> Line:
        runs = tuple(
            replace(run, superscript=False) if run.superscript and run.italic else run
            for run in line.runs
        )
        return replace(line, runs=runs)

    return replace(
        document,
        paragraphs=tuple(
            replace(paragraph, lines=tuple(flat(line) for line in paragraph.lines))
            for paragraph in document.paragraphs
        ),
    )


def bold_break_lines(fixture: Document) -> set[int]:
    """Return the numbers of the fixture's lines after the header with a 12 pt bold break.

    They are the chord lines and the section labels after the first.
    """
    return {
        number
        for number, line in enumerate(all_lines(fixture))
        if line.break_bold and line.break_size == 12 and number > 4
    }


def lines_that_differ(built: Document, fixture: Document) -> set[int]:
    """Return the numbers of the lines unlike the fixture's, run for run, chord lines left out.

    The lines of :func:`bold_break_lines` are left out; :func:`chord_lines_compared` checks
    their chords instead.
    """
    rebuilt = with_format(built)
    sample = with_format(ordinals_on_the_line(fixture))
    differ = {
        number for number, (one, two) in enumerate(zip(rebuilt, sample, strict=True)) if one != two
    }
    return differ - bold_break_lines(fixture)


def chord_lines_compared(
    built: Document, fixture: Document
) -> list[tuple[int, list[str], list[str], int]]:
    """Return each chord line's number, its chord names built and in the fixture, and its move.

    The move is the farthest, in millipoints, that a built chord starts from the fixture's
    chord in the same place. Section labels are left out.
    """
    compared: list[tuple[int, list[str], list[str], int]] = []
    chord_lines = bold_break_lines(fixture)
    pairs = zip(all_lines(built), all_lines(fixture), strict=True)
    for number, (ours, theirs) in enumerate(pairs):
        if number not in chord_lines or text_of(theirs).startswith(("Verse", "Chorus")):
            continue
        mine, hand = chord_starts(ours), chord_starts(theirs)
        moves = [abs(x - y) for (_, x), (_, y) in zip(mine, hand, strict=False)]
        names = ([name for name, _ in mine], [name for name, _ in hand])
        compared.append((number, *names, max(moves, default=0)))
    return compared


class TestSlideLyrics:
    """The slide lyrics sample rebuilt with :func:`songsheets.compose.slide_lyrics`."""

    def test_the_sample_is_rebuilt_run_for_run(self) -> None:
        """When the sample source is built as a slide sheet, it should match the sample.

        Function under test: :func:`songsheets.compose.lyrics.slide_lyrics`
        """
        # Arrange
        sample = read_docx(FIXTURES / "lorem-sample-lyrics.docx")

        # Act
        built = slide_lyrics(read_file(SOURCE))

        # Assert
        rebuilt = from_bytes(to_bytes(built.document))
        assert with_format(rebuilt) == with_format(sample)
        assert rebuilt.page == sample.page
        assert built.notes == ()


class TestCongregationLyrics:
    """The congregation sample rebuilt with :func:`songsheets.compose.congregation_lyrics`."""

    def test_the_sample_is_rebuilt_run_for_run(self) -> None:
        """When the sample source is built for the congregation, it should match the sample.

        Function under test: :func:`songsheets.compose.lyrics.congregation_lyrics`
        """
        # Arrange
        sample = read_docx(FIXTURES / "lorem-sample-congregation.docx")

        # Act
        built = congregation_lyrics(read_file(SOURCE))

        # Assert
        rebuilt = from_bytes(to_bytes(built.document))
        assert with_format(rebuilt) == with_format(sample)
        assert (rebuilt.paragraphs[0].spacing_after, rebuilt.paragraphs[0].line_spacing) == (
            sample.paragraphs[0].spacing_after,
            sample.paragraphs[0].line_spacing,
        )


class TestKeyedChart:
    """The keyed sample rebuilt with :func:`songsheets.compose.keyed_chart`."""

    def test_every_line_but_the_chord_lines_matches(self) -> None:
        """When built in G, keyed_chart should match the sample but in chord lines.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        built = keyed_chart(read_file(SOURCE), ("G",))

        # Assert
        assert lines_that_differ(built.document, fixture) == set()

    def test_chords_are_within_the_sample_allowance(self) -> None:
        """When the sample source is built in G, each chord should be within 2.5 pt of the sample.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-keyed.docx")

        # Act
        built = keyed_chart(read_file(SOURCE), ("G",))

        # Assert
        compared = chord_lines_compared(built.document, fixture)
        assert [(number, ours) for number, ours, _, _ in compared] == [
            (number, theirs) for number, _, theirs, _ in compared
        ]
        assert max(move for _, _, _, move in compared) <= SAMPLE_ALLOWANCE
        assert built.notes == ()


class TestNumbersChart:
    """The numbers sample rebuilt with :func:`songsheets.compose.numbers_chart`."""

    def test_no_chord_is_off_its_syllable(self) -> None:
        """When the sample source is built in numbers, no chord should be reported.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        assert built.notes == ()
        assert len(all_lines(built.document)) == len(
            all_lines(read_docx(FIXTURES / "lorem-sample-numbers.docx"))
        )

    def test_every_line_but_the_chord_lines_matches(self) -> None:
        """When built in numbers, numbers_chart should match the sample but in chord lines.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-numbers.docx")

        # Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        assert lines_that_differ(built.document, fixture) == set()

    def test_chords_are_within_the_sample_allowance(self) -> None:
        """When built in numbers, chords should be within 2.5 pt of the sample but on known lines.

        The lines of ``NUMBERS_FIXTURE_OFF_SYLLABLE`` and ``NUMBERS_CHORD_AFTER_THE_WORDS`` are
        the only lines over the allowance, so a new difference or a corrected sample both fail
        here. Each set is bounded by its own largest move.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        fixture = read_docx(FIXTURES / "lorem-sample-numbers.docx")

        # Act
        built = numbers_chart(read_file(SOURCE))

        # Assert
        compared = chord_lines_compared(built.document, fixture)
        assert [(number, ours) for number, ours, _, _ in compared] == [
            (number, theirs) for number, _, theirs, _ in compared
        ]
        over = {number for number, _, _, move in compared if move > SAMPLE_ALLOWANCE}
        assert over == NUMBERS_FIXTURE_OFF_SYLLABLE | NUMBERS_CHORD_AFTER_THE_WORDS
        moves = {number: move for number, _, _, move in compared}
        assert max(moves[n] for n in NUMBERS_FIXTURE_OFF_SYLLABLE) <= NUMBERS_FIXTURE_LARGEST_MOVE
        assert (
            max(moves[n] for n in NUMBERS_CHORD_AFTER_THE_WORDS)
            <= NUMBERS_CHORD_AFTER_THE_WORDS_LARGEST_MOVE
        )

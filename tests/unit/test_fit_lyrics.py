"""Tests of fitting the combined lyrics file: the first pass, then spreading the page."""

from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from songsheets.compose.model import Outline
from songsheets.docx_io import Document
from songsheets.fit import FitError
from songsheets.fit import passes as passes_module
from songsheets.fit.landing import Measured
from songsheets.fit.passes import _starts, breaks_a_limit, crossings_by_block, fit_lyrics
from songsheets.fit.steps import blank_before
from songsheets.profile import PACKET
from tests.fit_helpers import (
    SimMeasure,
    hymn_block,
    lyrics_song_block,
    number_and_words_block,
    outline_of,
    reading_block,
)

_SPREAD = "added {count} blank lines to spread the page"
_NO_SAVE = "no column layout saves a page: the page count stayed at {pages}"


def _is_blank_paragraph(document: Document, number: int) -> bool:
    """Whether paragraph ``number`` is one empty line at the body size, with no space after."""
    paragraph = document.paragraphs[number]
    return (
        len(paragraph.lines) == 1
        and not paragraph.lines[0].runs
        and paragraph.lines[0].break_size == PACKET.body_pt
        and paragraph.spacing_after == 0
    )


def _blank_paragraphs(document: Document) -> list[int]:
    """Return the indexes of the paragraphs that are blank lines of their own."""
    return [n for n in range(len(document.paragraphs)) if _is_blank_paragraph(document, n)]


class TestFitLyrics:
    """Tests of fit_lyrics."""

    def test_a_file_with_room_gets_a_blank_line_before_every_candidate(self) -> None:
        """When every candidate fits, fit_lyrics should add all blanks with one spread render.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 10. Column 0: reading A 2 rows (top, not a candidate), hymn 1, reading B 3 = 6
        # rows; with two blanks 8, so both fit. The song has a break and 9 rows: column 1.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 2:2", 2),
                lyrics_song_block("Lorem One", [2, 1]),
            ]
        )
        measure = SimMeasure(rows=10)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == (_SPREAD.format(count=2),)
        assert fitted.renders == 2
        assert measure.calls == 2
        # Paragraphs: A 2, [blank] hymn, [blank] B 2, song: so the blanks are 2 and 4.
        assert _blank_paragraphs(fitted.document) == [2, 4]
        assert fitted.document.paragraphs[3].lines[0].runs[0].text == "Lorem Hymn"

    def test_only_the_largest_k_that_passes_is_kept_and_found_by_halving(self) -> None:
        """When four blanks do not fit, fit_lyrics should keep the largest k that does.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 8. Column 0: reading A 2 rows, four hymns 4 rows = 6; k blanks make 6 + k, so
        # k = 2 is the most that fits. The song (6 rows, with a break) is in column 1.
        # n = 4: k = 4 fails, k = 2 passes, k = 3 fails: 3 spread renders.
        hymns = [hymn_block(f"Lorem Hymn {n}", str(n)) for n in range(4)]
        outline = outline_of(
            [reading_block("Lorem 1:1", 1), *hymns, lyrics_song_block("Lorem One", [1])]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == (_SPREAD.format(count=2),)
        assert measure.calls == 1 + 3
        assert measure.calls - 1 <= math.ceil(math.log2(4)) + 1
        # Paragraphs: A 2, then [blank] hymn 0, [blank] hymn 1, hymn 2, hymn 3, song.
        assert _blank_paragraphs(fitted.document) == [2, 4]

    def test_one_blank_line_gets_the_singular_note(self) -> None:
        """When one blank line is added, fit_lyrics should say 1 blank line, not lines.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 6. Column 0: reading A 2 rows, hymn 1 = 3, one blank makes 4. Reading B has a
        # column break, so it is the top of column 1 and not a candidate.
        second = reading_block("Lorem 2:2", 1)
        first_paragraph = replace(second.paragraphs[0], column_break_before=True)
        second = replace(second, paragraphs=(first_paragraph, *second.paragraphs[1:]))
        outline = outline_of(
            [reading_block("Lorem 1:1", 1), hymn_block("Lorem Hymn", "100"), second]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=6))

        # Assert
        assert fitted.notes == ("added 1 blank line to spread the page",)
        assert _blank_paragraphs(fitted.document) == [2]

    def test_a_blank_that_moves_a_block_is_not_added_and_leaves_no_note(self) -> None:
        """When even one blank line moves a block, fit_lyrics should add none and say nothing.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 3: reading A 2 rows + hymn 1 row fill column 0. One blank would push the hymn
        # into column 1, so its start changes.
        outline = outline_of([reading_block("Lorem 1:1", 1), hymn_block("Lorem Hymn", "100")])
        measure = SimMeasure(rows=3)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 2

    def test_a_file_with_no_candidates_makes_no_spread_render(self) -> None:
        """When no block can take a blank line, fit_lyrics should draw only for the first pass.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        outline = outline_of([reading_block("Lorem 1:1", 1), lyrics_song_block("Lorem One", [1])])
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.renders == 1
        assert fitted.document == outline.document()

    def test_a_song_one_line_too_long_loses_its_edge_blanks_but_not_its_stanza_blank(
        self,
    ) -> None:
        """When a lyrics song is a line too long, fit_lyrics should trim only its edge blanks.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Song lines: title, subtitle, header blank, stanza of 2, blank, stanza of 1, blank,
        # CCLI = 9. Rows 8: the CCLI line spills. Fix b removes the header blank and the
        # blank above the CCLI line: 7 lines, with the blank between stanzas kept.
        outline = outline_of([lyrics_song_block("Lorem One", [2, 1])])

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=8))

        # Assert
        assert fitted.notes == ("removed the blank lines at the edges of Lorem One",)
        lines = fitted.document.paragraphs[0].lines
        assert len(lines) == 7
        assert [not line.runs for line in lines] == [False, False, False, False, True, False, False]

    def test_a_song_longer_than_a_column_is_left_whole_and_reported(self) -> None:
        """When a lyrics song is longer than its column, fit_lyrics should not divide it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Lines: 0-2 header, 3-5 stanza, 6 blank, 7-9 stanza, 10 blank, 11 CCLI = 12. Rows 8:
        # four rows run past the column (too many for fix b), and the song starts its group.
        # The file is two pages, so the planner runs: it plans the song at the top of the
        # file, one page, but the simulated rows are all one height and the three checking
        # drawings do not show the plan, so the song stays as it was.
        outline = outline_of([lyrics_song_block("Lorem One", [3, 3])])
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem One is too long for one column; check the layout",
            _NO_SAVE.format(pages=2),
        )
        assert fitted.document == outline.document()
        assert len(fitted.document.paragraphs) == 1
        assert measure.calls == 1 + 3

    def test_a_number_and_its_words_stay_in_one_column_with_no_blank_between(self) -> None:
        """When a numbered song has words, fit_lyrics should keep both paragraphs together.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Number line 1 + words (header 3, stanza 2, blank, CCLI) = 8 rows in a column of 10.
        outline = outline_of(
            [reading_block("Lorem 1:1", 1), number_and_words_block("Lorem One", "133", [2])]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=10))

        # Assert
        assert fitted.notes == ()
        kinds = [(p.column_break_before, len(p.lines)) for p in fitted.document.paragraphs]
        assert kinds[-2:] == [(True, 1), (False, 7)]
        assert _blank_paragraphs(fitted.document) == []

    def test_a_number_and_words_one_line_too_long_is_reported(self) -> None:
        """When a numbered song's words overflow a column, fit_lyrics should report it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # 1 number line + 12 words lines = 13 rows in a column of 8: too long for fix b.
        outline = outline_of([number_and_words_block("Lorem One", "133", [3, 3])])

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=8))

        # Assert
        assert fitted.notes[0] == "Lorem One is too long for one column; check the layout"

    def test_after_a_song_is_given_up_the_spread_still_adds_blanks_that_move_nothing(
        self,
    ) -> None:
        """When a long song is given up, fit_lyrics should still spread the other blocks.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 8. Column 0: reading A 2 rows, hymn 1, reading B 3 = 6; two blanks make 8 and
        # fit. The song (12 lines, with a break) fills column 1 and runs into page 2, as it
        # did before, so no block starts elsewhere and the song has no more crossings. The
        # file is two pages, so the planner draws its three checks before the spread (it
        # saves no page in the simulated rows).
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 2:2", 2),
                lyrics_song_block("Lorem One", [3, 3]),
            ]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == (
            "Lorem One is too long for one column; check the layout",
            _NO_SAVE.format(pages=2),
            _SPREAD.format(count=2),
        )
        assert measure.calls == 1 + 3 + 1
        assert len(fitted.document.paragraphs) == 8  # A 2, hymn, B 2, two blanks, song
        assert len(fitted.document.paragraphs[-1].lines) == 12

    def test_the_page_count_alone_can_make_a_k_fail(self) -> None:
        """When a blank pushes the last reading onto a new page, fit_lyrics should not add it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 4. Column 0: reading A, ref and 3 text lines = 4 rows. Column 1: the hymn at
        # row 0 (it has a column break, so each group fits its column), reading B (ref and
        # 2 text lines) at rows 1 to 3. The one candidate is reading B. With a blank in
        # front of it, its last line goes to page 2 column 0, while every block still
        # starts where it did.
        hymn = hymn_block("Lorem Hymn", "100")
        broken = replace(hymn.paragraphs[0], column_break_before=True)
        hymn = replace(hymn, paragraphs=(broken,))
        outline = outline_of([reading_block("Lorem 1:1", 3), hymn, reading_block("Lorem 2:2", 2)])
        measure = SimMeasure(rows=4)
        trial = replace(
            outline,
            blocks=(*outline.blocks[:2], blank_before(outline.blocks[2], outline.sheet.body_pt)),
        )
        before = measure(outline.document())
        after = measure(trial.document())
        assert _starts(trial, after) == _starts(outline, before)
        assert after.page_count == before.page_count + 1
        assert not breaks_a_limit(
            trial, after, crossings_by_block(outline, before, stanzas=True), stanzas=True
        )
        measure.calls = 0

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 2

    def test_the_limit_of_a_block_alone_can_make_a_k_fail(self) -> None:
        """When a blank gives a song one more crossing, fit_lyrics should not add it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 9. Column 0: the hymn 1 row, reading 2 rows, the song (no break) 6 rows = 9.
        # The candidates are the reading and the song, which does not start a column. With
        # a blank, the song's CCLI line goes to column 1 of the same page: the page count
        # and every start are the same, but the song has one crossing where it had none.
        # Both k = 2 and k = 1 add that crossing, so the spread draws twice.
        outline = outline_of(
            [
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 1:1", 1),
                lyrics_song_block("Lorem One", [1], column_break=False),
            ]
        )
        measure = SimMeasure(rows=9)
        trial = replace(
            outline,
            blocks=(
                outline.blocks[0],
                blank_before(outline.blocks[1], outline.sheet.body_pt),
                outline.blocks[2],
            ),
        )
        before = measure(outline.document())
        after = measure(trial.document())
        base = crossings_by_block(outline, before, stanzas=True)
        assert after.page_count == before.page_count
        assert _starts(trial, after) == _starts(outline, before)
        assert breaks_a_limit(trial, after, base, stanzas=True)
        measure.calls = 0

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == ()
        assert fitted.document == outline.document()
        assert measure.calls == 3

    @pytest.mark.parametrize(
        ("count", "largest"), [(1, 0), (3, 2), (5, 0), (8, 5)], ids=["1-0", "3-2", "5-0", "8-5"]
    )
    def test_halving_finds_the_largest_k_in_few_renders(self, count: int, largest: int) -> None:
        """When only some k pass, fit_lyrics should find the largest by halving.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows = 2 + count + largest. Column 0: reading A 2 rows, then ``count`` hymns of one
        # row each, every one a candidate; k blanks make 2 + count + k rows, which fit only
        # while k <= largest, and then the last hymn starts in column 1.
        # (1, 0): k=1 fails. (3, 2): 3 fails, 1 passes, 2 passes. (5, 0): 5, 2, 1 fail.
        # (8, 5): 8 fails, 4 passes, 6 fails, 5 passes.
        hymns = [hymn_block(f"Lorem Hymn {n}", str(n)) for n in range(count)]
        outline = outline_of([reading_block("Lorem 1:1", 1), *hymns])
        measure = SimMeasure(rows=2 + count + largest)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert measure.calls - 1 <= 1 + math.ceil(math.log2(count))
        expected = [2 + 2 * n for n in range(largest)]
        assert _blank_paragraphs(fitted.document) == expected
        assert fitted.notes == ((_SPREAD.format(count=largest),) if largest > 1 else ())

    def test_forty_candidates_stop_after_the_bound_and_keep_the_best_k(self) -> None:
        """When the search runs out of renders, fit_lyrics should keep the best k it found.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows = 2 + 40 + 14: k passes while k <= 14. Spread renders: 40 fails, 20 fails,
        # 10 passes, 15 fails, 12 passes, 13 passes: that is SPREAD_RENDERS = 6. The next,
        # 14, would be the seventh, so the search stops with k = 13.
        hymns = [hymn_block(f"Lorem Hymn {n}", str(n)) for n in range(40)]
        outline = outline_of([reading_block("Lorem 1:1", 1), *hymns])
        measure = SimMeasure(rows=56)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert measure.calls == 1 + passes_module.SPREAD_RENDERS
        assert fitted.notes == (_SPREAD.format(count=13),)
        assert _blank_paragraphs(fitted.document) == [2 + 2 * n for n in range(13)]

    def test_a_reading_with_a_heading_gets_its_blank_before_the_heading_paragraph(self) -> None:
        """When a reading has a heading, fit_lyrics should put the blank before the heading.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        outline = outline_of(
            [
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 1:1", 1, heading="Lorem Heading"),
            ]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=10))

        # Assert
        document = fitted.document
        assert _blank_paragraphs(document) == [1]
        heading = document.paragraphs[2]
        assert [len(p.lines) for p in document.paragraphs] == [1, 1, 1, 1, 1]
        assert heading.lines[0].runs[0].text == "Lorem Heading"

    def test_a_stopped_first_pass_skips_the_spreading(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the bound stops the first pass, fit_lyrics should not spread the page.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # The song has 9 lines in 8 rows: fix b would need a second render, which is refused.
        monkeypatch.setattr(passes_module, "FIRST_PASS_RENDERS", 1)
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                lyrics_song_block("Lorem One", [2, 1]),
            ]
        )
        measure = SimMeasure(rows=8)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == ("column fitting stopped after 1 renders; check the layout",)
        assert measure.calls == 1
        assert fitted.document == outline.document()

    def test_a_blank_that_trades_one_songs_crossing_for_anothers_is_not_added(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a spread moves a crossing from one song to another, fit_lyrics should refuse it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # The blank would fit (the file is the one of the first test, with songs of nine
        # rows so that no layout saves a page), but the per-block counts say song 1 loses its
        # one crossing while song 2 gains one: the sum is the same.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                lyrics_song_block("Lorem One", [2, 1]),
                lyrics_song_block("Lorem Two", [2, 1]),
            ]
        )
        answers = iter([{2: (0, 1), 3: (0, 0)}])
        original = passes_module.crossings_by_block

        def swapped(
            outline: Outline, measured: Measured, *, stanzas: bool
        ) -> dict[int, tuple[int, int]]:
            first = next(answers, None)
            if first is not None:
                return first
            return {
                index: (0, 0) if index == 2 else (0, 1) if index == 3 else counts
                for index, counts in original(outline, measured, stanzas=stanzas).items()
            }

        monkeypatch.setattr(passes_module, "crossings_by_block", swapped)
        measure = SimMeasure(rows=10)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes == (_NO_SAVE.format(pages=2),)
        assert fitted.document == outline.document()

    def test_a_file_with_no_text_is_refused_before_any_render(self) -> None:
        """When the outline holds no paragraph, fit_lyrics should raise FitError, not render.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        measure = SimMeasure(rows=10)

        # Act & Assert
        with pytest.raises(FitError, match="the file holds no text"):
            fit_lyrics(outline_of([]), measure)
        assert measure.calls == 0


def _columns_of(measure: SimMeasure, document: Document, number: int) -> set[int]:
    """Return the columns (slots) that paragraph ``number`` is drawn in."""
    drawn = measure(document)
    found = {
        drawn.slot(row)
        for (paragraph, _), landing in drawn.landings.items()
        if paragraph == number
        for row in landing.rows
    }
    return found


def _first_lines(document: Document) -> list[str]:
    """Return the text of the first line of each paragraph, ``""`` for a blank paragraph."""
    return [
        "".join(run.text for run in paragraph.lines[0].runs) for paragraph in document.paragraphs
    ]


class TestFitLyricsCompaction:
    """Tests of fit_lyrics running the column planner with whole songs."""

    def test_two_short_songs_share_a_column_when_that_saves_a_page(self) -> None:
        """When two songs fit one column and a page is saved, fit_lyrics should join them.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Each song is about 91 pt with its space after, so two fit a 200 pt column. Roomy:
        # reading, then one song at the top of each of the next two columns: two pages.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                lyrics_song_block("Lorem One", [2]),
                lyrics_song_block("Lorem Two", [2]),
            ]
        )
        measure = SimMeasure(points=200)
        assert measure(outline.document()).page_count == 2

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert "compacted the columns: 2 pages to 1" in fitted.notes
        assert measure(fitted.document).page_count == 1
        songs = [p.column_break_before for p in fitted.document.paragraphs if len(p.lines) > 5]
        assert songs == [False, True]

    def test_a_number_and_its_words_move_together_under_the_item_before(self) -> None:
        """When a numbered song with words joins a column, fit_lyrics should keep the two together.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                number_and_words_block("Lorem One", "133", [2]),
                lyrics_song_block("Lorem Two", [2]),
            ]
        )
        measure = SimMeasure(points=200)
        assert measure(outline.document()).page_count == 2

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert measure(fitted.document).page_count == 1
        numbered = _first_lines(fitted.document).index("Lorem One  #133")
        number, words = fitted.document.paragraphs[numbered : numbered + 2]
        assert (number.column_break_before, words.column_break_before) == (False, False)
        assert words.lines[0].runs[0].text == "Lorem One"

    def test_the_songs_are_not_joined_when_no_page_is_saved(self) -> None:
        """When no layout saves a page, fit_lyrics should keep every song at a column's top.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # 120 pt columns hold one song each, so three songs need two pages either way.
        outline = outline_of(
            [
                lyrics_song_block("Lorem One", [2]),
                lyrics_song_block("Lorem Two", [2]),
                lyrics_song_block("Lorem Three", [2]),
            ]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(points=120))

        # Assert
        assert fitted.notes == ("no column layout saves a page: the page count stayed at 2",)
        assert fitted.document == outline.document()

    def test_no_note_comes_when_the_file_is_one_page(self) -> None:
        """When the file is one page, fit_lyrics should not say that no layout saves a page.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        outline = outline_of([lyrics_song_block("Lorem One", [1])])

        # Act
        fitted = fit_lyrics(outline, SimMeasure(points=200))

        # Assert
        assert fitted.notes == ()

    @pytest.mark.parametrize("seed", range(8))
    def test_no_song_that_fits_a_column_is_split(self, seed: int) -> None:
        """When songs are shorter than a column, fit_lyrics should never divide one.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        rng = random.Random(seed)
        blocks = [reading_block("Lorem 1:1", rng.randint(1, 4))]
        for number in range(rng.randint(3, 7)):
            kind = rng.random()
            if kind < 0.2:
                blocks.append(hymn_block(f"Lorem Hymn {number}", "100"))
            elif kind < 0.4:
                blocks.append(reading_block(f"Lorem {number}:1", rng.randint(1, 5)))
            else:
                stanzas = [rng.randint(1, 2) for _ in range(rng.randint(1, 2))]
                blocks.append(lyrics_song_block(f"Lorem Song {number}", stanzas))
        measure = SimMeasure(points=rng.choice([150, 200, 250]))

        # Act
        fitted = fit_lyrics(outline_of(blocks), measure)

        # Assert
        songs = [
            number
            for number, paragraph in enumerate(fitted.document.paragraphs)
            if len(paragraph.lines) > 5
        ]
        assert songs
        for number in songs:
            assert len(_columns_of(measure, fitted.document, number)) == 1

    def test_a_song_longer_than_a_column_starts_at_the_top_of_one(self) -> None:
        """When a song is longer than a column, fit_lyrics should still start it at a column top.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # The last song is about 300 pt in 200 pt columns. Roomy: three pages; the planner
        # packs the two short songs and starts the long one at the top of a column.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                lyrics_song_block("Lorem Two", [1]),
                lyrics_song_block("Lorem Three", [1]),
                lyrics_song_block("Lorem One", [6, 6]),
            ]
        )
        measure = SimMeasure(points=200)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert "Lorem One is too long for one column; check the layout" in fitted.notes
        assert "compacted the columns: 3 pages to 2" in fitted.notes
        last = len(fitted.document.paragraphs) - 1
        assert fitted.document.paragraphs[last].column_break_before
        assert len(_columns_of(measure, fitted.document, last)) == 2

    def test_a_song_that_starts_under_a_reading_gets_a_blank_line_when_there_is_room(self) -> None:
        """When a song starts under a reading, fit_lyrics should spread a blank line before it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # At 150 pt the song fits under the reading with 40 pt to spare, and one more song
        # needs a column of its own.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                lyrics_song_block("Lorem One", [2]),
                lyrics_song_block("Lorem Two", [2]),
            ]
        )
        measure = SimMeasure(points=150)

        # Act
        fitted = fit_lyrics(outline, measure)

        # Assert
        assert fitted.notes[-1] == "added 1 blank line to spread the page"
        assert _first_lines(fitted.document) == [
            "Lorem 1:1 ESV",
            "lorem ipsum dolor",
            "",
            "Lorem One",
            "Lorem Two",
        ]
        assert _blank_paragraphs(fitted.document) == [2]

    def test_a_reading_that_would_split_moves_to_the_next_column(self) -> None:
        """When a later reading splits across two columns, fit_lyrics should break before it.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 7: reading A 2 rows and the hymn 1 row leave 4 rows, and reading B is 5. The
        # song has a break, so the file is two pages either way and the move adds none.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 2:2", 4),
                lyrics_song_block("Lorem One", [1]),
            ]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=7))

        # Assert
        assert fitted.notes[0] == "moved Lorem 2:2 to the next column"
        moved = fitted.document.paragraphs[_first_lines(fitted.document).index("Lorem 2:2 ESV")]
        assert moved.column_break_before

    def test_a_move_that_adds_a_page_is_not_kept(self) -> None:
        """When breaking before a split reading adds a page, fit_lyrics should leave it split.

        Function under test: :func:`songsheets.fit.passes.fit_lyrics`
        """
        # Arrange
        # Rows 7. Unmoved: reading B runs one row into column 1, and reading C follows it
        # there (one page). Moved: B (5 rows) and C (6 rows) need 11 rows in column 1.
        outline = outline_of(
            [
                reading_block("Lorem 1:1", 1),
                hymn_block("Lorem Hymn", "100"),
                reading_block("Lorem 2:2", 4),
                reading_block("Lorem 3:3", 5),
            ]
        )

        # Act
        fitted = fit_lyrics(outline, SimMeasure(rows=7))

        # Assert
        assert fitted.notes == ("Lorem 2:2 runs on into the next column; check the layout",)
        assert fitted.document == outline.document()

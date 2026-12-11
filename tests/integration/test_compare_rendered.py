"""Tests of the chart comparison on files LibreOffice and Ghostscript really render.

These pin the two facts :mod:`songsheets.compare` rests on: Ghostscript reports a chart's
characters in the order of the file's own text, and a chord's distance from its letter can be
read from the page, whichever column the line is in.
"""

from __future__ import annotations

import itertools
import re
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro, cli, compose
from songsheets.check import numbered_lines
from songsheets.compare import Comparison, Row, chart_rows, compare_rows
from songsheets.docx_io import Document, Line, Run, read_docx, to_bytes
from songsheets.profile import ALLOWANCE, CCLI_LICENSE_ENV
from songsheets.render import LibreOfficeProfile, Page, characters, convert, libreoffice_profile
from tests.chart_helpers import chart, chord_line, label, lyric
from tests.compare_helpers import drawn, last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES, copy_sample

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
SAMPLE_ALLOWANCE = 2500
"""How far a rebuilt chord may sit from the hand-made sample's, in millipoints (spec section
5 rule 7): 2.5 pt."""

NUMBERS_CHORDS_AFTER_THE_WORDS = {
    ("line 31 (Dolor sit)", "4"): 3200,
    ("line 67 (Totam rem)", "1/3"): 2900,
}
"""The numbers sample's two chords after a line's last word, which the build places by the
rule 8 distance measured on letter chords (the compose plan's Task 8 pins the same two), each
with the most it may sit from the sample's, in millipoints. This is the rendered distance
from the nearest letter, which is why it differs from the 2780 in
``tests/unit/test_compose_samples.py``, measured from the sample's chord."""


@pytest.fixture(scope="module")
def profile() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as shared:
        yield shared


def drawn_pages(
    document: Document, folder: Path, name: str, profile: LibreOfficeProfile
) -> tuple[Page, ...]:
    """Write ``document`` into ``folder`` as ``name``, render it and return its characters."""
    docx = folder / name
    docx.write_bytes(to_bytes(document))
    return characters(convert(docx, folder, "pdf", profile=profile))


def rendered_rows(
    document: Document, folder: Path, name: str, profile: LibreOfficeProfile
) -> tuple[Row, ...]:
    """Return ``document``'s chart rows as LibreOffice draws it."""
    return chart_rows(document, drawn_pages(document, folder, name, profile), name)


def column_starts(document: Document, pages: tuple[Page, ...]) -> list[int]:
    """Return the index of each line drawn higher on the page than the line before it.

    Such a line starts a new column: the line before it ended the last one. Indexes count
    from 0 over the lines of ``document``. The characters are walked in the file's order,
    white space left out, so this is for a document with no empty line (an empty line has no
    character to find).
    """
    drawn_chars = [char for page in pages for char in page.chars if not char.text.isspace()]
    tops: list[int] = []
    at = 0
    for numbered in numbered_lines(document):
        count = sum(1 for run in numbered.line.runs for c in run.text if not c.isspace())
        tops.append(drawn_chars[at].baseline)
        at += count
    return [
        index
        for index, (before, after) in enumerate(itertools.pairwise(tops), start=1)
        if after < before
    ]


def column_ends_on_a_chord_line(starts: list[int], lead: int) -> bool:
    """Say whether the one column break of ``lorem_pairs(lead)`` follows a chord line.

    After the ``lead`` lyric lines the lines alternate chord line, lyric line, so a column
    that starts on a lyric line (an odd distance past ``lead``) began right after its chord.
    """
    (start,) = starts
    return start >= lead and (start - lead) % 2 == 1


def lorem_pairs(lead: int) -> Document:
    """Return ``lead`` lyric lines, then 40 chord lines each over a lyric line."""
    lines: list[Line] = [lyric("Lorem ipsum")] * lead
    for _ in range(40):
        lines += [chord_line("G      C"), lyric("Lorem ipsum dolor sit amet")]
    return chart(*lines)


class TestChartRowsRendered:
    """Tests of :func:`songsheets.compare.chart_rows` on rendered pages."""

    def test_a_flat_a_superscript_and_a_fine_space_are_read_where_the_metrics_put_them(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When a chord line has a flat, a superscript and a fine space, each mark should be right.

        Each mark starts within 0.8 pt of where the font metrics put it.

        Function under test: :func:`songsheets.compare.chart_rows`
        """
        # Arrange
        flat = chr(0x266D)
        chords = Line(
            runs=(
                Run("A", 12.0, bold=True),
                Run("7", 12.0, bold=True, superscript=True),
                Run("  B", 12.0, bold=True),
                Run(flat, 12.0, bold=True, font="Segoe UI Symbol"),
                Run(" ", 2.0, bold=True),
                Run("   C", 12.0, bold=True),
            ),
            break_size=12.0,
            break_bold=True,
        )
        document = chart(label("Verse 1"), chords, lyric("Lorem ipsum dolor sit amet"))
        expected = chart_rows(document, drawn(document), "expected.docx")

        # Act
        rows = rendered_rows(document, tmp_path, "flat.docx", profile)

        # Assert
        assert [(row.kind, row.key) for row in rows] == [(row.kind, row.key) for row in expected]
        marks = [(mark.name, mark.left) for row in rows for mark in row.marks]
        wanted = [(mark.name, mark.left) for row in expected for mark in row.marks]
        assert [name for name, _ in marks] == [name for name, _ in wanted]
        assert all(
            abs(left - at) <= ALLOWANCE for (_, left), (_, at) in zip(marks, wanted, strict=True)
        )


class TestCompareRowsRendered:
    """The Lorem samples against the charts built from their source (spec section 12.4)."""

    def test_the_keyed_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the keyed sample is rebuilt, every chord should be within 2.5 pt of the sample's.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        fixture = FIXTURES / "lorem-sample-keyed.docx"
        sample = chart_rows(
            read_docx(fixture),
            characters(convert(fixture, tmp_path, "pdf", profile=profile)),
            "sample.docx",
        )
        built = compose.keyed_chart(chordpro.read_file(SOURCE), ("G",)).document

        # Act
        result = compare_rows(sample, rendered_rows(built, tmp_path, "built.docx", profile))

        # Assert
        assert replace(result, moved=()) == Comparison()
        assert result.over()
        assert result.largest <= SAMPLE_ALLOWANCE

    def test_the_numbers_chart_is_within_the_sample_allowance(
        self, tmp_path: Path, profile: LibreOfficeProfile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the numbers sample is rebuilt, only the two pinned chords should pass 2.5 pt.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)
        fixture = FIXTURES / "lorem-sample-numbers.docx"
        sample = chart_rows(
            read_docx(fixture),
            characters(convert(fixture, tmp_path, "pdf", profile=profile)),
            "sample.docx",
        )
        built = compose.numbers_chart(chordpro.read_file(SOURCE)).document

        # Act
        result = compare_rows(sample, rendered_rows(built, tmp_path, "built.docx", profile))

        # Assert
        assert replace(result, moved=()) == Comparison()
        assert result.over()
        far = {
            (move.place, move.name): abs(move.millipoints) for move in result.over(SAMPLE_ALLOWANCE)
        }
        assert far.keys() == NUMBERS_CHORDS_AFTER_THE_WORDS.keys()
        assert all(far[key] <= bound for key, bound in NUMBERS_CHORDS_AFTER_THE_WORDS.items())

    def test_a_pair_split_by_the_column_break_shows_no_move(
        self, tmp_path: Path, profile: LibreOfficeProfile
    ) -> None:
        """When the column ends between a chord line and its lyric, no chord should have moved.

        One more line at the top moves every pair down a line, so in exactly one of the two
        charts the column ends on a chord line.

        Function under test: :func:`songsheets.compare.compare_rows`
        """
        # Arrange
        plain, shifted = lorem_pairs(0), lorem_pairs(1)
        plain_pages = drawn_pages(plain, tmp_path, "plain.docx", profile)
        shifted_pages = drawn_pages(shifted, tmp_path, "shifted.docx", profile)

        # Act
        result = compare_rows(
            chart_rows(plain, plain_pages, "plain.docx"),
            chart_rows(shifted, shifted_pages, "shifted.docx"),
        )

        # Assert
        plain_starts = column_starts(plain, plain_pages)
        shifted_starts = column_starts(shifted, shifted_pages)
        assert (len(plain_starts), len(shifted_starts)) == (1, 1)
        assert [
            column_ends_on_a_chord_line(plain_starts, 0),
            column_ends_on_a_chord_line(shifted_starts, 1),
        ].count(True) == 1
        assert replace(result, lines_added=(), moved=()) == Comparison()
        # Positions are in steps of 0.01 pt, so a move of a step between two columns is not
        # a real move.
        assert result.over() == ()
        assert len(result.lines_added) == 1


class TestRunRendered:
    """``sheets check --against --pages`` with the real renderer."""

    def test_one_moved_chord_and_the_page_images(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one chord of the other file sits a space further right, only it is reported.

        Both files' pages are written as images into a new temporary folder.

        Function under test: :func:`songsheets.commands.check._run`
        """
        # Arrange
        temp = tmp_path / "temp"
        temp.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        songs = tmp_path / "song"
        old = tmp_path / "old"
        songs.mkdir()
        old.mkdir()
        path = copy_sample(songs, "Lorem Ipsum - G.docx")
        other = last_chord_moved(path, old / "Lorem Ipsum - G.docx")

        # Act
        code = cli.main(["check", str(path), "--against", str(other), "--pages"])

        # Assert
        out = capsys.readouterr().out.splitlines()
        folder = Path(out[-1].removeprefix("page images: "))
        images = list(folder.rglob("*.png"))
        assert code == 1
        assert re.fullmatch(r"  line 7 \(Lorem ipsum\): C moved 3\.3\d pt left", out[-4])
        assert out[-2] == "1 chord moved"
        assert folder.parent == temp
        assert {str(image.relative_to(folder)) for image in images} == {
            "Lorem Ipsum - G-1.png",
            str(Path("against") / "Lorem Ipsum - G-1.png"),
        }
        assert all(image.read_bytes().startswith(b"\x89PNG") for image in images)
        assert list(songs.iterdir()) == [path]
        assert list(old.iterdir()) == [other]

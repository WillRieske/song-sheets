"""`sheets import` on files LibreOffice really draws (design of 2026-12-21, section 9)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.check import numbered_lines
from songsheets.commands.drawings import Drawings
from songsheets.commands.import_song import Request, run_import
from songsheets.commands.round_trip import round_trip
from songsheets.docx_io import read_docx, to_bytes
from songsheets.importers import ImportOptions, import_file
from songsheets.profile import CCLI_LICENSE_ENV
from songsheets.render import convert
from tests.build_tree import SONG, songs_with_sample
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES
from tests.import_helpers import OPTIONS, write_built

pytestmark = pytest.mark.xdist_group(name="render")

SAMPLE_ALLOWANCE = 2500
"""How far an imported chart may sit from the hand-made sample, in millipoints (design
section 9): 2.5 pt."""

KEY_CHANGE = """{title: Lorem Mutatio}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1-C-C}

{start_of_verse: Verse 1}
[G]Lorem ipsum dolor [C]sit amet
[D]Consectetur [G]adipiscing elit
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
[C]Ut enim [D]ad minim [G]veniam
{end_of_chorus}

{key: A}
{start_of_chorus}
[D]Dolor [E]sit amet [F#m]lorem
[D]Ut enim [E]ad minim [A]veniam
{end_of_chorus}
"""
"""A song that changes key; the header lines keep the import free of notes."""

KEY_CHANGE_CHART = f"{SONG} - G,A.docx"


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


@pytest.fixture(scope="module")
def drawings() -> Iterator[Drawings]:
    """One LibreOffice profile for the module, closed at teardown."""
    found = Drawings()
    try:
        yield found
    finally:
        found.close()


def to_docx(source: Path, folder: Path) -> Path:
    """Convert an old ``.doc`` to a ``.docx`` copy in ``folder`` with LibreOffice."""
    return convert(source, folder, "docx")


def run(request: Request, songs: Path, drawings: Drawings) -> tuple[int, list[str]]:
    """Run the import with real drawings; return the status and the lines printed."""
    said: list[str] = []
    code = run_import(
        request,
        songs,
        license_number=LICENSE,
        echo=said.append,
        draw=lambda path: drawings.draw(path).pages,
        to_docx=to_docx,
    )
    return code, said


def song_folder(tmp_path: Path) -> tuple[Path, Path]:
    """Return a Lorem Songs tree and its ``Lorem Ipsum`` folder, with no source in it."""
    songs = songs_with_sample(tmp_path)
    folder = songs / SONG
    return songs, folder


def drop_source(folder: Path) -> None:
    """Remove the folder's song source, once the charts are built from it."""
    (folder / f"{SONG}.cho").unlink()


class TestToolkitBuiltChartsComeBack:
    """``run_import`` on charts the toolkit built, as LibreOffice draws them."""

    @pytest.mark.parametrize("kind", ["keyed", "numbers", "key change"])
    def test_a_toolkit_built_chart_comes_back_with_no_chord_moved(
        self, tmp_path: Path, drawings: Drawings, kind: str
    ) -> None:
        """When a toolkit-built chart is imported, no chord should be drawn moved.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        if kind == "key change":
            song = chordpro.read(KEY_CHANGE)
            built = compose.keyed_chart(song, compose.chart_keys(song, None))
            chart = folder / KEY_CHANGE_CHART
            chart.write_bytes(to_bytes(built.document))
        else:
            if kind == "numbers":
                write_built(folder, numbers=False)
            chart = write_built(folder, numbers=kind == "numbers")
        drop_source(folder)

        # Act
        code, printed = run(Request(chart), songs, drawings)

        # Assert
        assert code == 0
        assert any("largest move: 0.00 pt" in line for line in printed)
        assert any("the same" in line for line in printed)
        assert not any("moved" in line for line in printed)

    def test_one_moved_chord_is_the_only_one_listed(
        self, tmp_path: Path, drawings: Drawings
    ) -> None:
        """When one chord is moved by hand, it should be the only chord the import lists.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        chart = write_built(folder, numbers=False)
        drop_source(folder)
        last_chord_moved(chart, chart)

        # Act
        code, printed = run(Request(chart), songs, drawings)

        # Assert
        listed = [line for line in printed if "pt right" in line or "pt left" in line]
        assert code == 0
        assert len(listed) == 1
        assert "G/B" in listed[0] or "C" in listed[0]


class TestHandMadeSamplesComeBack:
    """``round_trip`` on the hand-made Lorem samples, as LibreOffice draws them."""

    @pytest.mark.parametrize("sample", ["numbers", "keyed"])
    def test_the_hand_made_samples_come_back_within_the_sample_allowance(
        self, tmp_path: Path, drawings: Drawings, sample: str
    ) -> None:
        """When a hand-made sample is imported, it should come back within 2.5 pt.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        drop_source(folder)
        if sample == "numbers":
            shutil.copy(FIXTURES / "lorem-sample-keyed.docx", folder / f"{SONG} - G.docx")
            chart = folder / f"{SONG} - #.docx"
            shutil.copy(FIXTURES / "lorem-sample-numbers.docx", chart)
            options = OPTIONS
        else:
            chart = folder / f"{SONG} - G.docx"
            shutil.copy(FIXTURES / "lorem-sample-keyed.docx", chart)
            options = ImportOptions(ccli_license=LICENSE)

        # Act
        trip = round_trip(
            import_file(chart, options), chart, draw=lambda path: drawings.draw(path).pages
        )
        code, _ = run(Request(chart), songs, drawings)

        # Assert
        comparison = trip.comparison
        assert comparison is not None
        assert comparison.largest <= SAMPLE_ALLOWANCE
        assert comparison.lines_added == ()
        assert comparison.lines_removed == ()
        ccli_line = [
            n
            for n in numbered_lines(read_docx(chart))
            if "".join(r.text for r in n.line.runs).strip()
        ][-1]
        assert all(
            note.place.startswith(f"line {ccli_line.number} ")
            or note.place == f"line {ccli_line.number}"
            for note in comparison.lines_changed
        )
        assert code == 0


class TestOldDocChart:
    """``run_import`` on a ``.doc`` chart."""

    def test_an_old_doc_chart_is_converted_and_imported(
        self, tmp_path: Path, drawings: Drawings
    ) -> None:
        """When the chart is an old .doc, it should be converted, imported and left unchanged.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        drop_source(folder)
        built = write_built(tmp_path, numbers=False)
        old = convert(built, folder, "doc")
        old = old.rename(folder / f"{SONG} - G.doc") if old.name != f"{SONG} - G.doc" else old
        before = old.read_bytes()

        # Act
        code, printed = run(Request(old), songs, drawings)

        # Assert
        assert code == 0
        read_lines = [line for line in printed if line.strip().startswith("read:")]
        assert len(read_lines) == 1
        assert read_lines[0].endswith("converted from .doc by LibreOffice)")
        assert old.read_bytes() == before
        assert sorted(path.name for path in folder.iterdir()) == [f"{SONG} - G.doc", f"{SONG}.cho"]

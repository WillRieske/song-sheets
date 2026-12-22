"""`sheets import` on files LibreOffice really draws (design of 2026-12-21, section 9)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.commands.drawings import Drawings
from songsheets.commands.import_song import Request, run_import
from songsheets.commands.round_trip import round_trip
from songsheets.docx_io import to_bytes
from songsheets.importers import ImportOptions, import_file
from songsheets.profile import CCLI_LICENSE_ENV
from songsheets.render import convert
from tests.build_tree import SONG, songs_with_sample
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES
from tests.import_helpers import KEY_CHANGE, OPTIONS, write_built

pytestmark = pytest.mark.xdist_group(name="render")

SAMPLE_ALLOWANCE = 2500
"""How far an imported chart may sit from the hand-made sample, in millipoints (design
section 9): 2.5 pt."""


SAMPLE_MOVES = (
    "line 27 (Dolor sit)",
    "line 29 (Ut enim)",
    "line 35 (Duis aute)",
    "line 65 (Accusantium doloremque)",
)
"""The four lines of the Lorem sample with a chord the import puts on a syllable start."""

LEFT_OUT = {
    "keyed": {
        ("line 27 (Dolor sit)", "G"),
        ("line 29 (Ut enim)", "G/B"),
        ("line 35 (Duis aute)", "G/B"),
        ("line 65 (Accusantium doloremque)", "Am"),
    },
    "numbers": {
        ("line 27 (Dolor sit)", "1"),
        ("line 29 (Ut enim)", "1/3"),
        ("line 35 (Duis aute)", "1/3"),
        ("line 65 (Accusantium doloremque)", "2m"),
        ("line 17 (Aliqua enim)", "6m"),
    },
}
"""The chords of each hand-made sample the import moves to a syllable start (spec section 1),
by place and chord: the four of the sample source, and in the numbers chart the Em of line 17,
which that chart holds over the last letter of its word."""

LEFT_OUT_LIMIT = 12000
"""The most a corrected chord may sit from the hand-made sample, in millipoints: 12 pt, about
one short word at 12 pt (the largest seen is 10.96 pt)."""

AFTER_CORRECTED = {
    "keyed": {("line 35 (Duis aute)", "C")},
    "numbers": {("line 29 (Ut enim)", "4"), ("line 35 (Duis aute)", "4")},
}
"""The only marks, by place and chord, that may move straight after a corrected chord of their
line: the builder spaces a chord from the one before it, so each follows by a hair."""

AFTER_CORRECTED_LIMIT = 600
"""The most such a mark may move, in millipoints: 0.6 pt (the largest seen is 0.46 pt)."""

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

    @pytest.mark.parametrize("numbers", [False, True])
    def test_a_toolkit_built_chart_comes_back_with_only_the_four_corrected_chords_moved(
        self, tmp_path: Path, drawings: Drawings, *, numbers: bool
    ) -> None:
        """When a toolkit-built chart is imported, the run should list the four corrected chords.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        if numbers:
            write_built(folder, numbers=False)  # the plain keyed chart a numbers chart reads
        chart = write_built(folder, numbers=numbers)
        drop_source(folder)

        # Act
        code, printed = run(Request(chart), songs, drawings)

        # Assert
        assert code == 0
        assert any(line.strip() == "4 chords moved" for line in printed)
        listed = [line for line in printed if "pt right" in line or "pt left" in line]
        assert [line.split(":")[0].strip() for line in listed] == list(SAMPLE_MOVES)

    def test_a_toolkit_built_key_change_chart_comes_back_with_no_chord_moved(
        self, tmp_path: Path, drawings: Drawings
    ) -> None:
        """When a toolkit-built key change chart is imported, no chord should move at all.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        song = chordpro.read(KEY_CHANGE)
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
        chart = folder / KEY_CHANGE_CHART
        chart.write_bytes(to_bytes(built.document))
        drop_source(folder)

        # Act
        code, printed = run(Request(chart), songs, drawings)

        # Assert
        assert code == 0
        assert any("largest move: 0.00 pt" in line for line in printed)
        assert any("the same" in line for line in printed)
        assert not any("moved" in line for line in printed)

    @pytest.mark.parametrize("numbers", [False, True])
    def test_every_other_chord_comes_back_exactly(
        self, tmp_path: Path, drawings: Drawings, *, numbers: bool
    ) -> None:
        """When a toolkit-built chart is imported, only the corrected chords and a few marks move.

        A corrected chord may sit up to ``LEFT_OUT_LIMIT`` from its place. Of the other marks,
        only those of ``AFTER_CORRECTED`` may move, each by at most ``AFTER_CORRECTED_LIMIT``
        and only straight after a corrected chord on its line, since the builder spaces a chord
        from the one before it. Nothing is added or removed.

        Function under test: :func:`songsheets.commands.round_trip.round_trip`
        """
        # Arrange
        kind = "numbers" if numbers else "keyed"
        _, folder = song_folder(tmp_path)
        chart = write_built(folder, numbers=numbers)
        # The 6m of line 17 is taken out: only the hand-made numbers sample moves it, where its
        # chord stands over a word's last letter; a toolkit-built chart has it on a syllable.
        corrected = LEFT_OUT[kind] - {("line 17 (Aliqua enim)", "6m")}

        # Act
        trip = round_trip(
            import_file(chart, OPTIONS), chart, draw=lambda path: drawings.draw(path).pages
        )

        # Assert
        comparison = trip.comparison
        assert comparison is not None
        moved = [(move.place, move.name) for move in comparison.moved]
        # Each corrected chord is listed once: a second chord of the same name does not hide.
        assert sorted(mark for mark in moved if mark in corrected) == sorted(corrected)
        for number, move in enumerate(comparison.moved):
            mark = (move.place, move.name)
            if mark in corrected:
                assert abs(move.millipoints) <= LEFT_OUT_LIMIT
                continue
            before = comparison.moved[number - 1]
            assert mark in AFTER_CORRECTED[kind]
            assert number > 0
            assert (before.place, before.name) in corrected
            assert before.place == move.place
            assert abs(move.millipoints) <= AFTER_CORRECTED_LIMIT
        assert comparison.added == ()
        assert comparison.removed == ()
        assert comparison.lines_added == ()
        assert comparison.lines_removed == ()
        assert comparison.lines_changed == ()

    def test_one_moved_chord_is_the_only_one_listed(
        self, tmp_path: Path, drawings: Drawings
    ) -> None:
        """When one chord is moved by hand, it should be the only chord the import lists.

        Function under test: :func:`songsheets.commands.import_song.run_import`
        """
        # Arrange
        songs, folder = song_folder(tmp_path)
        chart = write_built(folder, numbers=False, corrected=True)
        drop_source(folder)
        last_chord_moved(chart, chart)

        # Act
        code, printed = run(Request(chart), songs, drawings)

        # Assert
        listed = [line for line in printed if "pt right" in line or "pt left" in line]
        assert code == 0
        assert len(listed) == 1
        assert "C" in listed[0]
        assert " moved 3.3" in listed[0]
        assert "pt right" in listed[0]


class TestHandMadeSamplesComeBack:
    """``round_trip`` on the hand-made Lorem samples, as LibreOffice draws them."""

    @pytest.mark.parametrize("sample", ["numbers", "keyed"])
    def test_the_hand_made_samples_come_back_within_the_sample_allowance(
        self, tmp_path: Path, drawings: Drawings, sample: str
    ) -> None:
        """When a hand-made sample is imported, it should come back within 2.5 pt bar four chords.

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
        left_out = LEFT_OUT[sample]
        kept = [move for move in comparison.moved if (move.place, move.name) not in left_out]
        assert max((abs(move.millipoints) for move in kept), default=0) <= SAMPLE_ALLOWANCE
        corrected = [move for move in comparison.moved if (move.place, move.name) in left_out]
        assert {(move.place, move.name) for move in corrected} == left_out
        assert all(abs(move.millipoints) <= LEFT_OUT_LIMIT for move in corrected)
        assert comparison.lines_added == ()
        assert comparison.lines_removed == ()
        assert comparison.lines_changed == ()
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

"""`sheets build` on files LibreOffice really draws (spec of 2026-12-20, sections 2 and 6)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.check import check_file
from songsheets.chordpro import LineKind, Section, Song
from songsheets.commands.build import Request, run_build
from songsheets.commands.drawings import Drawings
from songsheets.compare import RowKind, chart_rows
from songsheets.docx_io import Document, from_bytes, read_docx, to_bytes
from songsheets.profile import ALLOWANCE, CCLI_LICENSE_ENV
from songsheets.render import (
    LibreOfficeProfile,
    Page,
    characters,
    convert,
    libreoffice_profile,
    onlyoffice_to_pdf,
)
from tests.build_tree import SONG, songs_with_sample
from tests.compare_helpers import last_chord_moved
from tests.compose_helpers import LICENSE
from tests.docx_helpers import FIXTURES

pytestmark = pytest.mark.xdist_group(name="render")

SOURCE = FIXTURES / "lorem_sample_source.cho"
KEYED = f"{SONG} - G.docx"
_REPEAT = re.compile(r"[xX][0-9]+")

LIBREOFFICE_BOUND: int = 1000
"""How far LibreOffice may draw a sample chord from its own syllable, in millipoints (1.0 pt).

The promise is ``ALLOWANCE`` (0.8 pt) in OnlyOffice, the program the sheets are read and
printed in (``TestOwnSyllableInOnlyOffice``). LibreOffice draws each chord-line space 11 to 16
millipoints narrower than the font's advance, so a chord after many spaces drifts left: measured
2026-12-26, the sample charts' worst chord is 0.97 pt off in LibreOffice and 0.70 pt off in
OnlyOffice (parent spec 12.4, samples row)."""

LIBREOFFICE_OVER_ALLOWANCE: dict[str, int] = {"keyed": 10, "numbers": 2}
"""How many chords of each sample chart LibreOffice draws more than ``ALLOWANCE`` off, measured
2026-12-26. A cap, with no chord named: more than this many is a new miss."""

SAMPLE_COMPARED = 91
"""The chords over words in each chart of the sample source."""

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
"""A song that changes key; the header lines keep the build free of notes."""

REPEAT_CHORUS = """{title: Lorem Repetitio}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1-C-V2-V3-C}

{start_of_verse: Verse 1}
[G]Lorem ipsum dolor [C]sit amet
[D]Consectetur [G]adipiscing elit
{end_of_verse}

{start_of_verse: Verse 2}
[G]Sed do [C]eiusmod tempor
[D]Incididunt [G]ut labore
{end_of_verse}

{start_of_verse: Verse 3}
[G]Ut enim [C]ad minim veniam
[D]Quis nostrud [G]exercitation
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
[C]Ut enim [D]ad minim [G]veniam
{end_of_chorus}
"""
"""A song with its chorus written once and sung after every verse; the header lines keep the
build free of notes."""

EXPECTED_COMPARED = 16
"""The chords of ``KEY_CHANGE`` over words: 4 in the verse, 6 in each of the two choruses."""

EXPECTED_REPEAT_COMPARED = 24
"""The chords of ``REPEAT_CHORUS`` over words once repeated: 4 in each of three verses, and
6 in each of two printings of the chorus."""


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


@pytest.fixture(scope="module")
def shared() -> Iterator[LibreOfficeProfile]:
    """One warm LibreOffice profile for the module."""
    with libreoffice_profile() as found:
        yield found


def in_libreoffice(profile: LibreOfficeProfile) -> Callable[[Path, Path], Path]:
    """Return a function that draws a Word file as a PDF with LibreOffice and ``profile``."""
    return lambda path, out_dir: convert(path, out_dir, "pdf", profile=profile)


def draw_document(
    document: Document, folder: Path, to_pdf: Callable[[Path, Path], Path]
) -> tuple[Document, tuple[Page, ...]]:
    """Write ``document``, read it back as a file is read, and draw it.

    ``to_pdf`` takes the Word file and an empty folder and returns the PDF it wrote there:
    ``in_libreoffice(profile)`` or ``onlyoffice_to_pdf``.
    """
    data = to_bytes(document)
    path = folder / "built.docx"
    path.write_bytes(data)
    out_dir = folder / "drawn"
    out_dir.mkdir()
    pages = characters(to_pdf(path, out_dir))
    return from_bytes(data, "built.docx", tab_text=" "), pages


def letters_of(text: str) -> str:
    """Return ``text`` without its spaces: the letters a chart row is keyed by."""
    return "".join(text.split())


def own_syllable_misses(
    song: Song,
    document: Document,
    pages: tuple[Page, ...],
    names: list[str] | None = None,
) -> tuple[list[tuple[str, str, int, int]], int]:
    """Return each chord drawn more than ``ALLOWANCE`` from its own syllable, and the count.

    The first result is a list of ``(row place, chord, chord's place on the line from 0,
    offset)``, the offset in millipoints; the second is how many chords were compared, so a
    check that compares none can be seen. Every source lyric line with words is paired, in
    order and one to one, with a drawn row of the same letters; the first source line with no
    such row fails the test, naming it. Chord ``k``'s syllable is letter ``n``, the count of
    non-space characters before the chord in the lyric (from 0).

    Source side: the line's trailing ``|`` and spaces are dropped first, as ``compose`` does,
    so a chord after the last word is not counted, and annotation marks are left out. Drawn
    side: ``|``, repeat counts and ``word n`` marks are left out. When ``names`` is a list, the
    drawn name of every chord compared is appended to it, in order. A cue over the words
    (``[*cresc.]`` inside a lyric) would be counted on the drawn side only and fail the count
    of a row, not pass silently; none of the tested sources has one.
    """
    rows = [row for row in chart_rows(document, pages, "built") if row.kind is RowKind.WORDS]
    misses: list[tuple[str, str, int, int]] = []
    compared = 0
    position = 0
    lines = [line for item in song.body if isinstance(item, Section) for line in item.lines]
    for line in lines:
        if line.kind is not LineKind.LYRIC:
            continue
        lyric = line.lyric.rstrip(" |")
        letters = letters_of(lyric)
        if not letters:
            continue
        assert position < len(rows), f"no drawn row for the source line {letters[:12]}..."
        row = rows[position]
        assert row.key == letters, f"{row.place}: drawn {row.key[:12]}..., source {letters[:12]}..."
        position += 1
        wanted = [
            (mark.text, len(letters_of(lyric[: mark.index])))
            for mark in line.chords
            if not mark.annotation and len(letters_of(lyric[: mark.index])) < len(letters)
        ]
        if not wanted:
            continue
        first, last = row.letters[0] - ALLOWANCE, row.letters[-1] + ALLOWANCE
        marks = [
            mark
            for mark in row.marks
            if mark.name != "|"
            and not _REPEAT.fullmatch(mark.name)
            and not mark.name.startswith("word ")
            and first <= mark.left <= last
        ]
        found = f"{row.place}: {len(marks)} chords drawn, {len(wanted)} in the source"
        assert len(marks) == len(wanted), found
        compared += len(wanted)
        if names is not None:
            names.extend(mark.name for mark in marks)
        for number, ((name, letter), mark) in enumerate(zip(wanted, marks, strict=True)):
            off = mark.left - row.letters[letter]
            if abs(off) > ALLOWANCE:
                misses.append((row.place, name, number, off))
    return misses, compared


def sample_chart(song: Song, chart: str) -> compose.Built:
    """Build the ``keyed`` (in G) or ``numbers`` chart of ``song``, which must build no note.

    A build note reports a crowded chord; spec section 6 of 2026-12-20-sheets-build-design.md
    says to assert none, so no chord is left out of the comparison.
    """
    built = compose.keyed_chart(song, ("G",)) if chart == "keyed" else compose.numbers_chart(song)
    assert built.notes == (), "a build note means a crowded chord left out of the comparison"
    return built


class TestOwnSyllable:
    """Tests of the chords' places in built charts, as LibreOffice draws them.

    Every chord of a built chart within 0.8 pt of its own syllable, except that the sample
    charts are held to ``LIBREOFFICE_BOUND`` here and to 0.8 pt in OnlyOffice (parent 12.4,
    samples row).
    """

    @pytest.mark.parametrize("chart", ["keyed", "numbers"])
    def test_the_sample_charts(
        self, tmp_path: Path, shared: LibreOfficeProfile, chart: str
    ) -> None:
        """When the sample source is built and drawn, each chord should sit on its syllable.

        Within ``LIBREOFFICE_BOUND``, and no more chords than ``LIBREOFFICE_OVER_ALLOWANCE``
        past 0.8 pt: LibreOffice draws a space narrower than the font does.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: parent spec 12.4, "Rendered positions", and the samples row.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        built = sample_chart(song, chart)

        # Act
        document, pages = draw_document(built.document, tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages)

        # Assert
        assert [miss for miss in misses if abs(miss[3]) > LIBREOFFICE_BOUND] == []
        assert len(misses) <= LIBREOFFICE_OVER_ALLOWANCE[chart], misses
        assert compared == SAMPLE_COMPARED

    def test_the_key_change_chart(self, tmp_path: Path, shared: LibreOfficeProfile) -> None:
        """When a song changes key, both columns' chords should sit on their syllables.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: parent spec 12.4, the `build --key G,A` key-change row (D12).
        """
        # Arrange
        song = chordpro.read(KEY_CHANGE)
        built = compose.keyed_chart(song, ("G", "A"))
        assert built.notes == ()

        # Act
        document, pages = draw_document(built.document, tmp_path, in_libreoffice(shared))

        # Assert
        assert len(pages) == 1
        misses, compared = own_syllable_misses(song, document, pages)
        assert misses == []
        assert compared == EXPECTED_COMPARED


@pytest.mark.local
class TestOwnSyllableInOnlyOffice:
    """Tests of the chords' places in the sample charts, as OnlyOffice draws them.

    OnlyOffice is where the sheets are read and printed, so the 0.8 pt promise is checked
    there, with no exception (parent 12.4, samples row). Local: OnlyOffice must be installed.
    """

    @pytest.mark.parametrize("chart", ["keyed", "numbers"])
    def test_the_sample_charts(self, tmp_path: Path, chart: str) -> None:
        """When the sample source is built and drawn, each chord should be within 0.8 pt.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: parent spec 12.4, the samples row.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        built = sample_chart(song, chart)

        # Act
        document, pages = draw_document(built.document, tmp_path, onlyoffice_to_pdf)
        misses, compared = own_syllable_misses(song, document, pages)

        # Assert
        assert misses == []
        assert compared == SAMPLE_COMPARED


ONE_KEY = KEY_CHANGE.replace("[G]Lorem ipsum dolor [C]sit amet", "[G]Lorem [C]ipsum dolor sit")
"""``KEY_CHANGE`` with its first chord line shortened. A chord after two spaces is drawn 0.84 to
0.92 pt from its syllable in a chart in A, as in any other (see ``TestArrangedCharts``)."""
assert ONE_KEY != KEY_CHANGE, "the line to shorten is no longer in KEY_CHANGE"

ONE_KEY_NAMES = [
    *("A", "D", "E", "A"),
    *("D", "E", "F#m", "D", "E", "A"),
    *("D", "E", "F#m", "D", "E", "A"),
]
"""The chords of ``ONE_KEY`` drawn in A, whole song: the choruses that are written in G and
in A are all in A."""

REPEAT_NAMES = [
    *("G", "C", "D", "G"),
    *("C", "D", "Em", "C", "D", "G"),
    *("G", "C", "D", "G"),
    *("G", "C", "D", "G"),
    *("C", "D", "Em", "C", "D", "G"),
]
"""The chords of ``REPEAT_CHORUS`` as the road map ``V1-C-V2-V3-C`` prints it: the chorus
twice."""


def build_chart(
    tmp_path: Path,
    source: str,
    *,
    keys: tuple[str, ...],
    no_key_change: bool = False,
    repeat_chorus: bool = False,
) -> tuple[Path, list[str]]:
    """Build one keyed chart of ``source`` with ``run_build`` and its real options.

    Returns the chart written and the lines printed. The song is a Lorem folder under
    ``tmp_path``; the chart is the one new Word file in it.
    """
    songs = songs_with_sample(tmp_path)
    folder = songs / SONG
    (folder / f"{SONG}.cho").write_text(source, encoding="utf-8")
    before = set(folder.glob("*.docx"))
    said: list[str] = []
    drawings = Drawings()
    try:
        code = run_build(
            Request(song=SONG, keys=keys, no_key_change=no_key_change, repeat_chorus=repeat_chorus),
            songs,
            echo=said.append,
            draw=lambda path: drawings.draw(path).pages,
        )
    finally:
        drawings.close()
    assert code == 0, said
    (chart,) = set(folder.glob("*.docx")) - before
    return chart, said


class TestArrangedCharts:
    """Charts built with ``--no-key-change`` and ``--repeat-chorus``, as LibreOffice draws them.

    ``run_build`` gets the real options, so the wiring from the option to the chart is drawn.
    A chord after two spaces in a chart in A (a plain chart too, on ``main``) is drawn about
    0.9 pt from its syllable: LibreOffice draws a space narrower than the metrics, the cause
    recorded for ``LIBREOFFICE_BOUND``. Checked 2026-12-21: the code of ``main`` draws the same
    0.92 pt miss for a plain one-key chart of ``[G]Lorem ipsum dolor [C]sit amet`` built in A,
    so it is not new. The sources here keep a chord within one space of the line's
    start or of the one before it, so that known miss does not hide a new one.
    """

    def test_a_chart_in_one_key(self, tmp_path: Path, shared: LibreOfficeProfile) -> None:
        """When a key change is built in one key, every chord should be in A, on its syllable.

        Asserted: the build prints no note, the chart passes ``check``, it is one page, and
        its chords are, in order, the names of the whole song in A (the part written in A
        and the part written in G alike), each within 0.8 pt of its syllable.

        Function under test: :func:`songsheets.commands.build.run_build`

        Rule under test: design of 2026-12-21, section 5, "One key throughout".
        """
        # Arrange
        chart, said = build_chart(tmp_path, ONE_KEY, keys=("A",), no_key_change=True)
        song = compose.one_key_for_chart(chordpro.read(ONE_KEY), ()).song
        names: list[str] = []

        # Act
        document, pages = draw_document(read_docx(chart), tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages, names)

        # Assert
        assert chart.name.endswith("(no key change).docx")
        assert said == [f"{SONG}/", f"  {chart.name}: written"]
        assert check_file(chart).findings == ()
        assert len(pages) == 1
        assert names == ONE_KEY_NAMES
        assert misses == []
        assert compared == EXPECTED_COMPARED

    def test_a_chart_with_the_chorus_repeated(
        self, tmp_path: Path, shared: LibreOfficeProfile
    ) -> None:
        """When the chorus is repeated, the chart should print it twice, on its syllables.

        Asserted: the chart passes ``check``, and its chords are, in order, those of the road
        map ``V1-C-V2-V3-C`` (the chorus printed at both its turns), each within 0.8 pt of
        its syllable.

        Function under test: :func:`songsheets.commands.build.run_build`

        Rule under test: design of 2026-12-21, section 5, "The chorus each time the road map
        comes to it".
        """
        # Arrange
        chart, said = build_chart(tmp_path, REPEAT_CHORUS, keys=("G",), repeat_chorus=True)
        song = compose.repeated_for_chart(chordpro.read(REPEAT_CHORUS)).song
        names: list[str] = []

        # Act
        document, pages = draw_document(read_docx(chart), tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages, names)

        # Assert
        assert chart.name.endswith("(chorus repeated).docx")
        assert said == [f"{SONG}/", f"  {chart.name}: written"]
        assert check_file(chart).findings == ()
        assert names == REPEAT_NAMES
        assert misses == []
        assert compared == EXPECTED_REPEAT_COMPARED


class TestBuildAgainstDrawnFiles:
    """``run_build`` comparing charts as LibreOffice draws them."""

    def run(
        self,
        songs: Path,
        *,
        keys: tuple[str, ...] | None = None,
        as_name: str | None = None,
    ) -> tuple[int, list[str]]:
        """Run the build with real drawings; return the status and the lines printed."""
        said: list[str] = []
        drawings = Drawings()
        try:
            code = run_build(
                Request(song=SONG, keys=keys, as_name=as_name),
                songs,
                echo=said.append,
                draw=lambda path: drawings.draw(path).pages,
            )
        finally:
            drawings.close()
        return code, said

    def test_same_moved_and_as(self, sample_songs: Path) -> None:
        """When rebuilt, a chart is the same; moved 3 pt, it differs; --as writes beside it.

        Function under test: :func:`songsheets.commands.build.run_build`

        Rule under test: parent spec 12.4 rows for "the same", "one chord moved 3 pt by
        hand" and "the same build again with --as".
        """
        # Arrange
        assert self.run(sample_songs, keys=("G",))[0] == 0
        target = sample_songs / SONG / KEYED

        # Act
        same = self.run(sample_songs, keys=("G",))
        last_chord_moved(target, target)
        moved_bytes = target.read_bytes()
        moved = self.run(sample_songs, keys=("G",))
        bytes_after_moved = target.read_bytes()
        beside = self.run(sample_songs, keys=("G",), as_name=f"{SONG} - G (new).docx")

        # Assert
        assert same[0] == 0
        assert f"  {KEYED}: the same as the existing file; left alone" in same[1]
        assert moved[0] == 1 and any("1 chord moved" in line for line in moved[1])
        assert bytes_after_moved == moved_bytes
        assert beside[0] == 0 and (sample_songs / SONG / f"{SONG} - G (new).docx").is_file()
        assert target.read_bytes() == moved_bytes

    def test_a_template_sample_is_compared_without_error(self, sample_songs: Path) -> None:
        """When the existing chart is the hand-made sample, the comparison should work.

        Function under test: :func:`songsheets.commands.build.run_build`

        Rule under test: parent spec 12.4, "the existing chart was made before the toolkit".
        The rebuild differs from the sample (the existing integration test pins that).
        """
        # Arrange
        target = sample_songs / SONG / KEYED
        target.write_bytes((FIXTURES / "lorem-sample-keyed.docx").read_bytes())
        before = target.read_bytes()

        # Act
        code, said = self.run(sample_songs, keys=("G",))

        # Assert
        assert code == 1
        assert any(
            line.startswith(f"  {KEYED}: the existing file differs from this build")
            for line in said
        )
        assert target.read_bytes() == before

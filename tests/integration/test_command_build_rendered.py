"""`sheets build` on files LibreOffice really draws (spec of 2026-12-20, sections 2 and 6)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.check import check_file
from songsheets.chordpro import LineKind, Section, Song
from songsheets.cli import main
from songsheets.commands.build import Request, run_build
from songsheets.commands.drawings import Drawings
from songsheets.compare import Mark, Row, RowKind, chart_rows
from songsheets.docx_io import Document, from_bytes, read_docx, to_bytes
from songsheets.profile import ALLOWANCE, CCLI_LICENSE_ENV, SONGS_ENV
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

LARGE_PRINT_LIBREOFFICE_BOUND: int = 1200
"""How far LibreOffice may draw a large print chord from its own syllable, in millipoints.

Measured 2026-12-27: the worst miss is 1.14 pt (keyed) and 1.09 pt (numbers). By the font's own
widths every large print chord is placed within 0.8 pt (the unit tests hold that); a renderer's
small error per space grows with the type size, so this is ``LIBREOFFICE_BOUND`` scaled by it
(1000 x 14 / 12 = 1167), rounded up. ``LIBREOFFICE_BOUND`` itself is for the regular charts."""

LARGE_PRINT_OVER_ALLOWANCE: dict[str, int] = {"keyed": 10, "numbers": 6}
"""How many chords of each large print sample LibreOffice draws more than ``ALLOWANCE`` off,
measured 2026-12-27 (worst 1.14 pt keyed, 1.09 pt numbers). A cap, with no chord named."""

WIDE_LINE_OVER_ALLOWANCE = 1
"""How many chords of the ``WIDE_LINE`` chart LibreOffice draws more than ``ALLOWANCE`` off,
measured 2026-12-27 (worst 0.92 pt)."""

LARGE_PRINT_ONLYOFFICE_BOUND: int = 850
"""How far OnlyOffice may draw a large print chord from its own syllable, in millipoints.

Design decision L10 of the large print design spec (2026-12-26), decided by the user on
2026-12-27.
The counts of chords over ``ALLOWANCE`` and the dates they were measured are in
``LARGE_PRINT_ONLYOFFICE_OVER_ALLOWANCE``; the worst miss is 0.84 pt. The regular worst of
0.70 pt scales with the type size to 0.82 pt at 14 pt; 0.8 pt scaled is 0.93 pt, and 850 is
the measured worst rounded up to the next 50. The user chose this over placing large print to
a tighter target, which would keep every drawn chord within 0.8 pt and change the spacing of
many lines."""

LARGE_PRINT_ONLYOFFICE_OVER_ALLOWANCE: dict[str, int] = {"keyed": 7, "numbers": 1}
"""How many chords of each large print sample OnlyOffice draws more than ``ALLOWANCE`` off.

Both samples measured again 2027-01-01, after the chord sizes changed: keyed, seven chords,
worst 0.84 pt (inside the bound); numbers, none, so none is over 0.8 pt. The numbers cap stays
at 1 from 2026-12-27. A cap, with no chord named (decision L10)."""

LARGE_PRINT_COMPARED = 91
"""The chords over words in each large print chart of the sample source (no line is cut)."""

WIDE_LINE = """{title: Lorem Latus}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1}

{start_of_verse: Verse 1}
[G]Lorem ipsum [D]dolor sit amet
Lorem ip[G]sum dolor sit amet, consec[D]tetur adi[C]piscing
[G]Lorem ipsum dolor sit amet, consectetur [E] | [A] | [E] | [A] | [E]
{end_of_verse}
"""
"""A song of one section of three lines, for a large print chart: a line that fits at 14 pt; one
about 307 pt wide at 14 pt (the column is 288 pt) with a comma near its middle and three
chords; and one whose words fit but whose trailing run does not."""

WIDE_LINE_COMPARED = 6
"""The chords of ``WIDE_LINE`` over words: 2, 3 and 1."""

MOVED_RUN = ["E", "|", "A", "|", "E", "|", "A", "|", "E"]
"""The trailing run of the last line of ``WIDE_LINE``, as its moved row draws it."""

CLOSED_TAIL = """{title: Lorem Clausus}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1}

{start_of_verse: Verse 1}
[G]Lorem ipsum [D]dolor sit amet, [Bm]consectet     [A]     | [A]
{end_of_verse}
"""
"""A song of one line whose words fit at 14 pt and whose chords after the last word do not, as
typed, but fit when closed up."""

CLOSED_TAIL_COMPARED = 3
"""The chords of ``CLOSED_TAIL`` over words: G, D and Bm."""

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


def _is_cut_into(first: Row, following: list[Row], letters: str) -> bool:
    """Whether ``first`` and the row after it are the two halves of a source line of ``letters``.

    The first row's letters are a proper prefix of ``letters``, and the two rows' letters joined
    equal them, the first letter of the second row compared without its letter case.
    """
    if not following or not letters.startswith(first.key) or first.key == letters:
        return False
    joined = first.key + following[0].key
    at = len(first.key)
    return (
        len(joined) == len(letters)
        and joined[:at] == letters[:at]
        and joined[at].lower() == letters[at].lower()
        and joined[at + 1 :] == letters[at + 1 :]
    )


def _chords_drawn(row: Row) -> list[Mark]:
    """Return the chord marks drawn over the words of ``row``: no bars, repeat counts or words."""
    first, last = row.letters[0] - ALLOWANCE, row.letters[-1] + ALLOWANCE
    return [
        mark
        for mark in row.marks
        if mark.name != "|"
        and not _REPEAT.fullmatch(mark.name)
        and not mark.name.startswith("word ")
        and first <= mark.left <= last
    ]


def _misses_of_row(
    row: Row, wanted: list[tuple[str, int]], names: list[str] | None
) -> tuple[list[tuple[str, str, int, int]], int]:
    """Return the chords of ``row`` drawn over ``ALLOWANCE`` from their syllables, and the count.

    ``wanted`` is the source's chords over the row, each with its name and the count of letters
    before it in the row; the row must draw as many chords, in that order.
    """
    marks = _chords_drawn(row)
    if not wanted:
        return [], 0
    found = f"{row.place}: {len(marks)} chords drawn, {len(wanted)} in the source"
    assert len(marks) == len(wanted), found
    if names is not None:
        names.extend(mark.name for mark in marks)
    misses: list[tuple[str, str, int, int]] = []
    for number, ((name, letter), mark) in enumerate(zip(wanted, marks, strict=True)):
        off = mark.left - row.letters[letter]
        if abs(off) > ALLOWANCE:
            misses.append((row.place, name, number, off))
    return misses, len(wanted)


def own_syllable_misses(
    song: Song,
    document: Document,
    pages: tuple[Page, ...],
    names: list[str] | None = None,
    *,
    large_print: bool = False,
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

    With ``large_print``, a source line may be drawn as two rows because the chart cut it
    (``_is_cut_into``): each of its chords is then measured against its syllable in the row it
    is drawn in, and a half with no chord of the source draws none. Without it a line too wide is
    left whole, so a line drawn as two rows is not paired and fails. A row of a moved trailing
    run has no words and is not a words row.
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
        position += 1
        wanted = [
            (mark.text, len(letters_of(lyric[: mark.index])))
            for mark in line.chords
            if not mark.annotation and len(letters_of(lyric[: mark.index])) < len(letters)
        ]
        halves = [(row, wanted)]
        if (
            large_print
            and row.key != letters
            and _is_cut_into(row, rows[position : position + 1], letters)
        ):
            # A cut line: the first row holds the first letters of the source line and the next
            # row the rest. A chord with fewer letters before it than the first row has belongs
            # to the first row; any other, one written in the gap too, to the second.
            second = rows[position]
            position += 1
            halves = [
                (row, [(name, at) for name, at in wanted if at < len(row.key)]),
                (second, [(name, at - len(row.key)) for name, at in wanted if at >= len(row.key)]),
            ]
        else:
            assert row.key == letters, (
                f"{row.place}: drawn {row.key[:12]}..., source {letters[:12]}..."
            )
        for half, chords in halves:
            if not chords and len(halves) == 2:
                drawn = [mark.name for mark in _chords_drawn(half)]
                assert drawn == [], f"{half.place}: {drawn} drawn, none in the source"
            found, count = _misses_of_row(half, chords, names)
            misses.extend(found)
            compared += count
    return misses, compared


def sample_chart(song: Song, chart: str, *, large_print: bool = False) -> compose.Built:
    """Build the ``keyed`` (in G) or ``numbers`` chart of ``song``, which must build no note.

    A build note reports a crowded chord; spec section 6 of 2026-12-20-sheets-build-design.md
    says to assert none, so no chord is left out of the comparison.
    """
    built = (
        compose.keyed_chart(song, ("G",), large_print=large_print)
        if chart == "keyed"
        else compose.numbers_chart(song, large_print=large_print)
    )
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


class TestLargePrintOwnSyllable:
    """Tests of the chords' places in large print charts, as LibreOffice draws them."""

    @pytest.mark.parametrize("chart", ["keyed", "numbers"])
    def test_the_sample_charts(
        self, tmp_path: Path, shared: LibreOfficeProfile, chart: str
    ) -> None:
        """When the sample source is built at large print and drawn, chords should sit on syllables.

        Within ``LARGE_PRINT_LIBREOFFICE_BOUND``, and no more chords than
        ``LARGE_PRINT_OVER_ALLOWANCE`` past 0.8 pt.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: spec 2026-12-26-build-large-print-design.md, section 6.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        built = sample_chart(song, chart, large_print=True)

        # Act
        document, pages = draw_document(built.document, tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages, large_print=True)

        # Assert
        print(f"large print {chart}: compared {compared}, past 0.8 pt {len(misses)}, {misses}")
        assert [m for m in misses if abs(m[3]) > LARGE_PRINT_LIBREOFFICE_BOUND] == []
        assert len(misses) <= LARGE_PRINT_OVER_ALLOWANCE[chart], misses
        assert compared == LARGE_PRINT_COMPARED

    def test_a_cut_line_and_a_moved_run(self, tmp_path: Path, shared: LibreOfficeProfile) -> None:
        """When a line is cut and another has its run moved, each chord should sit on its syllable.

        Asserted: the build notes say so, the run's own row follows its words row and holds the
        run's chords in order, and every chord of both halves is within
        ``LARGE_PRINT_LIBREOFFICE_BOUND``.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: spec 2026-12-26-build-large-print-design.md, sections 2.1 and 2.2.
        """
        # Arrange
        song = chordpro.read(WIDE_LINE)
        built = compose.keyed_chart(song, ("G",), large_print=True)

        # Act
        document, pages = draw_document(built.document, tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages, large_print=True)

        # Assert
        print(f"wide line: compared {compared}, past 0.8 pt {len(misses)}, {misses}")
        assert built.notes == (
            "Verse 1, line 2: cut in two for the column",
            "Verse 1, line 3: chords after the last word moved under the line",
        )
        rows = chart_rows(document, pages, "built")
        words = [row.key for row in rows].index("Loremipsumdolorsitamet,consectetur")
        run = rows[words + 1]
        assert run.kind is RowKind.CHORDS
        assert [mark.name for mark in run.marks] == MOVED_RUN
        assert [m for m in misses if abs(m[3]) > LARGE_PRINT_LIBREOFFICE_BOUND] == []
        assert len(misses) <= WIDE_LINE_OVER_ALLOWANCE, misses
        assert compared == WIDE_LINE_COMPARED

    def test_a_closed_up_tail(self, tmp_path: Path, shared: LibreOfficeProfile) -> None:
        """When the chords after the last word are closed up, each chord should sit on its syllable.

        Asserted: the build says so, the chord line is the only row over the words, and every
        chord over a word is within ``LARGE_PRINT_LIBREOFFICE_BOUND`` and no more than
        ``WIDE_LINE_OVER_ALLOWANCE`` are past 0.8 pt.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: spec 2026-12-26-build-large-print-design.md, section 2.1.
        """
        # Arrange
        song = chordpro.read(CLOSED_TAIL)
        built = compose.keyed_chart(song, ("G",), large_print=True)

        # Act
        document, pages = draw_document(built.document, tmp_path, in_libreoffice(shared))
        misses, compared = own_syllable_misses(song, document, pages, large_print=True)

        # Assert
        print(f"closed tail: compared {compared}, past 0.8 pt {len(misses)}, {misses}")
        assert built.notes == ("Verse 1, line 1: chords after the last word closed up",)
        assert [m for m in misses if abs(m[3]) > LARGE_PRINT_LIBREOFFICE_BOUND] == []
        assert len(misses) <= WIDE_LINE_OVER_ALLOWANCE, misses
        assert compared == CLOSED_TAIL_COMPARED


class TestLargePrintCommand:
    """Tests of ``sheets build --large-print`` from the command line.

    Nothing is drawn: the target does not exist, so the build compares nothing.
    """

    def test_the_written_chart_passes_check(
        self, tmp_path: Path, sample_songs: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When built with --large-print, the chart should be written and pass ``check``.

        Function under test: :func:`songsheets.cli.main`
        """
        # Arrange
        monkeypatch.setenv(SONGS_ENV, str(sample_songs))
        out = tmp_path / "out"
        out.mkdir()

        # Act
        code = main(["build", SONG, "--key", "G", "--large-print", "--out", str(out)])

        # Assert
        assert code == 0
        (written,) = out.glob("*.docx")
        assert written.name.endswith(" - G (large print).docx")
        assert check_file(written).findings == ()


@pytest.mark.local
class TestLargePrintOwnSyllableInOnlyOffice:
    """Tests of the chords' places in the large print sample charts, as OnlyOffice draws them."""

    @pytest.mark.parametrize("chart", ["keyed", "numbers"])
    def test_the_sample_charts(self, tmp_path: Path, chart: str) -> None:
        """When the sample is built at large print and drawn, chords should stay in the bound.

        Function under test: :func:`songsheets.compose.keyed_chart`

        Rule under test: spec 2026-12-26-build-large-print-design.md, section 6.
        """
        # Arrange
        song = chordpro.read_file(SOURCE)
        built = sample_chart(song, chart, large_print=True)

        # Act
        document, pages = draw_document(built.document, tmp_path, onlyoffice_to_pdf)
        misses, compared = own_syllable_misses(song, document, pages, large_print=True)

        # Assert
        print(f"large print {chart} in OnlyOffice: compared {compared}, misses {misses}")
        assert [m for m in misses if abs(m[3]) > LARGE_PRINT_ONLYOFFICE_BOUND] == []
        assert len(misses) <= LARGE_PRINT_ONLYOFFICE_OVER_ALLOWANCE[chart], misses
        assert compared == LARGE_PRINT_COMPARED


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

"""Build a chart, import it and build it again: the two builds are the same (spec section 6).

Drawn with the font widths; `tests/integration/test_command_import_rendered.py` holds the
same promise as LibreOffice draws it.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from songsheets import chordpro, compose
from songsheets.chordpro import LineKind, Section, Song
from songsheets.docx_io import from_bytes, to_bytes
from songsheets.importers import ImportOptions, import_word
from songsheets.importers.lines import TAB_MARKER
from songsheets.profile import CCLI_LICENSE_ENV
from tests.compose_helpers import LICENSE, with_format
from tests.docx_helpers import FIXTURES

SOURCE = FIXTURES / "lorem_sample_source.cho"
HEADER = (
    "{title: Lorem Ipsum}",
    "{composer: Consectetur Adipiscing}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{tempo: 60}",
    "{x_roadmap: V1}",
)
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


@pytest.fixture(autouse=True)
def license_number(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


def build(song: Song, *, numbers: bool) -> compose.Built:
    """Build the song's numbers chart, or its keyed chart in its own keys."""
    if numbers:
        return compose.numbers_chart(song)
    return compose.keyed_chart(song, compose.chart_keys(song, None))


def imported(built: compose.Built, *, numbers: bool) -> Song:
    """Write the build, read it back as a file is read, and import it."""
    name = "Lorem Ipsum - #.docx" if numbers else "Lorem Ipsum - G.docx"
    document = from_bytes(to_bytes(built.document), name, tab_text=TAB_MARKER)
    options = ImportOptions(numbers_key="G", ccli_license=LICENSE)
    return import_word(document, name, options).song


def lyric_lines(song: Song) -> list[chordpro.Line]:
    """Return the song's lyric lines in order."""
    return [
        line
        for item in song.body
        if isinstance(item, Section)
        for line in item.lines
        if line.kind is LineKind.LYRIC
    ]


def check_round_trip(source: Song, *, numbers: bool) -> None:
    """Assert the three promises of a build, an import and a second build of ``source``."""
    first = build(source, numbers=numbers)
    song = imported(first, numbers=numbers)
    second = build(song, numbers=numbers)

    assert with_format(second.document) == with_format(first.document)
    assert lyric_lines(song) == lyric_lines(source)
    assert imported(second, numbers=numbers) == song


class TestSampleSource:
    """Round trips of the Lorem sample source."""

    @pytest.mark.parametrize("numbers", [False, True])
    def test_the_sample_comes_back_the_same(self, numbers: bool) -> None:
        """When the sample is built, imported and built again, the builds should be the same.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        source = chordpro.read(SOURCE.read_text(encoding="utf-8"))

        # Act & Assert
        check_round_trip(source, numbers=numbers)


class TestKeyChangeSource:
    """Round trip of a source that changes key."""

    def test_the_key_change_comes_back_the_same(self) -> None:
        """When a key-change song is built, imported and built again, the builds should match.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        source = chordpro.read(KEY_CHANGE)

        # Act & Assert
        check_round_trip(source, numbers=False)


WORDS = ("Lorem", "ipsum", "dolor", "sit", "amet")
CHORDS = ("A", "Em", "G/B", "Am7", "F#m", "D", "Cmaj7")
tail_item = st.tuples(st.sampled_from((*CHORDS, "|")), st.integers(min_value=0, max_value=12))


@st.composite
def source_lines(draw: st.DrawFn) -> str:
    """Draw one lyric line of a source with one to four marks past its words."""
    count = draw(st.integers(min_value=1, max_value=4))
    over_last = draw(st.sampled_from(("", "[G]", "[Cmaj7]", "[F#m7]")))
    lead_in = draw(st.booleans())
    first_chord = draw(st.sampled_from(("[C]", ""))) if lead_in else "[C]"
    words = [f"{first_chord}{WORDS[0]}", *WORDS[1:count], over_last + WORDS[count]]
    text = " ".join(words)
    for name, gap in draw(st.lists(tail_item, min_size=1, max_size=4)):
        spaces = max(gap, 1) if name == "|" else gap
        text += " " * spaces + (name if name == "|" else f"[{name}]")
    if draw(st.booleans()):
        text += " " * draw(st.integers(min_value=1, max_value=4)) + "[*^unus ictus]"
    if lead_in:
        text = f"[{draw(st.sampled_from(CHORDS))}] {text}"
    return text


class TestRandomLines:
    """Round trips of random lines with marks past their words."""

    @settings(max_examples=300, deadline=None)
    @given(line=source_lines(), numbers=st.booleans())
    def test_a_built_line_comes_back_the_same(self, line: str, numbers: bool) -> None:
        """When a built chart is imported and built again, the two builds should be the same.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        text = "\n".join((*HEADER, "{start_of_verse: Verse 1}", line, "{end_of_verse}"))
        first = build(chordpro.read(text), numbers=numbers)

        # Act
        second = build(imported(first, numbers=numbers), numbers=numbers)

        # Assert
        assert with_format(second.document) == with_format(first.document)

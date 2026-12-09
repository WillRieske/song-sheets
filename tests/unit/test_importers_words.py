"""Unit tests for :mod:`songsheets.importers.words` (spec sections 4.3 and 12.3)."""

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.importers.result import SongImportError
from songsheets.importers.words import lines_divided_by, merge_words


def lyric(text: str, *marks: tuple[int, str]) -> Line:
    """Return a lyric line with chords at the given indexes."""
    return Line(LineKind.LYRIC, text, tuple(ChordMark(i, name) for i, name in marks))


def song(*lines: Line, key: str | None = None, label: str = "Verse 1") -> Song:
    """Return a song with one section holding ``lines``."""
    return Song(title="Lorem", key=key, body=(Section(SectionKind.VERSE, label, lines),))


class TestMergeWords:
    """Tests of :func:`songsheets.importers.words.merge_words`."""

    def test_fragments_are_matched_to_longer_lines_by_letters(self) -> None:
        """When short fragments spell a longer line, each chord should keep its letter.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            lyric("Lorem ip", (0, "C"), (6, "F")),
            lyric("sum, dolor", (5, "G")),
            key="C",
        )
        words = song(lyric("Lorem ipsum, dolor"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.key == "C"
        assert merged.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (lyric("Lorem ipsum, dolor", (0, "C"), (6, "F"), (13, "G")),),
            ),
        )

    def test_a_chord_past_a_fragment_end_goes_to_the_next_fragment(self) -> None:
        """When a chord is typed past a fragment's end, it should land on the next first letter.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            Line(LineKind.LYRIC, "Lorem  ", (ChordMark(0, "C"), ChordMark(7, "G"))),
            lyric("ipsum"),
            key="C",
        )
        words = song(lyric("Lorem ipsum"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (lyric("Lorem ipsum", (0, "C"), (6, "G")),)  # type: ignore[union-attr]

    def test_a_chord_past_the_last_fragment_stays_after_the_words(self) -> None:
        """When a chord is past the end of a line's last fragment, it should follow the words.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(Line(LineKind.LYRIC, "Lorem   ", (ChordMark(8, "A7/C#"),)), key="C")
        words = song(lyric("Lorem"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (  # type: ignore[union-attr]
            Line(LineKind.LYRIC, "Lorem   ", (ChordMark(8, "A7/C#"),)),
        )

    def test_words_that_differ_are_rejected_naming_the_line(self) -> None:
        """When the words do not match, merge_words should raise naming section and line.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), lyric("Ipsum"), key="C")
        words = song(lyric("Lorem"), lyric("Dolor"), label="Chorus")

        # Act & Assert
        with pytest.raises(SongImportError, match="Chorus, line 2") as caught:
            merge_words(chords, words)
        assert "Dolor" not in str(caught.value)

    def test_lines_left_over_are_rejected(self) -> None:
        """When the chords file has more lines than the words, merge_words should raise.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), lyric("Ipsum"), key="C")
        words = song(lyric("Lorem"))

        # Act & Assert
        with pytest.raises(SongImportError, match="left over"):
            merge_words(chords, words)


class TestLinesDividedBy:
    """Tests of :func:`songsheets.importers.words.lines_divided_by`."""

    def test_a_packed_line_the_sheet_divides_is_named(self) -> None:
        """When the lyrics sheet has a chart line as two lines, it should be named by place.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"), lyric("Dolor sit, amet lorem"), label="Chorus")
        sheet = song(lyric("Lorem ipsum"), lyric("Dolor sit,"), lyric("amet lorem"))

        # Act
        found = lines_divided_by(chart, sheet)

        # Assert
        assert found == ("Chorus, line 2: the lyrics sheet divides this line in two",)

    def test_lines_the_sheet_keeps_whole_are_not_named(self) -> None:
        """When every chart line is a line of the sheet, nothing should be named.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"), lyric("Dolor sit"))

        # Act
        found = lines_divided_by(chart, chart)

        # Assert
        assert found == ()

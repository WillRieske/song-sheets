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

    def test_a_fragment_with_no_words_but_a_chord_is_rejected_naming_the_place(self) -> None:
        """When a fragment has chords but no letters, merge_words should raise naming the place.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), Line(LineKind.LYRIC, "  ", (ChordMark(0, "C"),)), key="C")
        words = song(lyric("Lorem"))

        # Act & Assert
        with pytest.raises(SongImportError, match="Verse 1, line 2"):
            merge_words(chords, words)

    def test_a_trailing_bar_is_kept_when_no_chord_is_past_the_words(self) -> None:
        """When a last fragment ends in a bar and no chord is past the words, the bar should stay.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(Line(LineKind.LYRIC, "Lorem ipsum  |", (ChordMark(0, "C"),)), key="C")
        words = song(lyric("Lorem ipsum"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (  # type: ignore[union-attr]
            Line(LineKind.LYRIC, "Lorem ipsum  |", (ChordMark(0, "C"),)),
        )

    def test_a_chord_on_trailing_punctuation_goes_after_the_word(self) -> None:
        """When a chord is on a comma the sheet lacks, it should follow the last word.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem,", (5, "G")), key="C")
        words = song(lyric("Lorem"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines == (lyric("Lorem", (5, "G")),)  # type: ignore[union-attr]

    def test_a_lead_in_annotation_keeps_its_flag(self) -> None:
        """When a lead-in is an annotation, the merged mark should still be an annotation.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        lead_in = ChordMark(0, "Lorem", annotation=True)
        chords = song(
            Line(LineKind.LYRIC, "Lorem", (), lead_in=lead_in),
            key="C",
        )
        words = song(lyric("Lorem"))

        # Act
        merged = merge_words(chords, words)

        # Assert
        assert merged.body[0].lines[0].chords == (  # type: ignore[union-attr]
            ChordMark(0, "Lorem", annotation=True),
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

    def test_an_error_in_a_section_with_an_unknown_label_never_prints_the_label(self) -> None:
        """When the words differ in a section with an unknown label, the error should not print it.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem"), lyric("Ipsum"), key="C")
        words = song(lyric("Lorem"), lyric("Dolor"), label="Sit amet consectetur")

        # Act & Assert
        with pytest.raises(SongImportError) as caught:
            merge_words(chords, words)
        assert "section 1, line 2" in str(caught.value)
        assert "consectetur" not in str(caught.value)

    def test_a_chords_only_fragment_with_an_unknown_label_never_prints_the_label(self) -> None:
        """When a fragment has chords and no words, the error should not print the label.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            lyric("Lorem"),
            Line(LineKind.LYRIC, "  ", (ChordMark(0, "C"),)),
            key="C",
            label="Sit amet consectetur",
        )
        words = song(lyric("Lorem"))

        # Act & Assert
        with pytest.raises(SongImportError) as caught:
            merge_words(chords, words)
        assert "section 1, line 2" in str(caught.value)
        assert "consectetur" not in str(caught.value)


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

    def test_a_section_with_an_unknown_label_is_named_by_number_not_label(self) -> None:
        """When the divided line is in a section with an unknown label, the label should not print.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"), lyric("Dolor sit, amet"), label="Sit amet consectetur")
        sheet = song(lyric("Lorem ipsum"), lyric("Dolor sit,"), lyric("amet"))

        # Act
        found = lines_divided_by(chart, sheet)

        # Assert
        assert found == ("section 1, line 2: the lyrics sheet divides this line in two",)

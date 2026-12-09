"""Unit tests for :mod:`songsheets.importers.words` (spec sections 4.3 and 12.3)."""

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song
from songsheets.importers.result import Imported, NoteKind, SongImportError, SourceKind
from songsheets.importers.words import lines_divided_by, merge_words


def lyric(text: str, *marks: tuple[int, str]) -> Line:
    """Return a lyric line with chords at the given indexes."""
    return Line(LineKind.LYRIC, text, tuple(ChordMark(i, name) for i, name in marks))


def song(*lines: Line, key: str | None = None, label: str = "Verse 1") -> Song:
    """Return a song with one section holding ``lines``."""
    return Song(title="Lorem", key=key, body=(Section(SectionKind.VERSE, label, lines),))


def verse(label: str, *lines: Line, key: str | None = None) -> Section:
    """Return a verse section; ``key`` is the key change written before it."""
    return Section(SectionKind.VERSE, label, lines, key)


def chord_line(*tokens: str) -> Line:
    """Return a chord-only line."""
    return Line(LineKind.CHORDS_ONLY, tokens=tokens)


def comment(text: str) -> Line:
    """Return a comment line."""
    return Line(LineKind.COMMENT, text=text)


def sections(*items: Section | Line, key: str | None = "C") -> Song:
    """Return a song whose body is ``items``."""
    return Song(title="Lorem", key=key, body=items)


def texts(result: Imported, kind: NoteKind) -> list[str]:
    """Return the text of each note of ``kind``."""
    return [note.text for note in result.notes if note.kind is kind]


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
        merged = merge_words(chords, words).song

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
        merged = merge_words(chords, words).song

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
        merged = merge_words(chords, words).song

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
        merged = merge_words(chords, words).song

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
        merged = merge_words(chords, words).song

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
        merged = merge_words(chords, words).song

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

    def test_it_gives_the_song_with_its_notes_as_a_text_chart(self) -> None:
        """When two files merge, merge_words should return the song and its notes together.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem", (0, "C")), key="C")
        words = song(lyric("Lorem"))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert isinstance(result, Imported)
        assert result.kind is SourceKind.TEXT_CHART
        assert result.notes == ()
        assert result.song.key == "C"

    def test_a_chord_only_section_of_the_chords_file_is_carried_before_the_next_section(
        self,
    ) -> None:
        """When the chords file has an intro of chords, it should come across with a note.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        intro = Section(SectionKind.VERSE, "Intro", (chord_line("G", "C"),))
        chords = sections(intro, verse("Verse 1", lyric("Lorem", (0, "C"))))
        words = sections(verse("Verse 1", lyric("Lorem")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body == (intro, verse("Verse 1", lyric("Lorem", (0, "C"))))
        assert texts(result, NoteKind.GUESSED) == [
            "chords file section 1: carried whole, placed before section 1 here by section order"
        ]

    def test_a_section_key_is_carried_to_the_section_matched_by_order(self) -> None:
        """When a chords file section has a key change, the matching words section should get it.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = sections(
            verse("Verse 1", lyric("Lorem", (0, "C"))),
            verse("Chorus", lyric("Ipsum", (0, "A")), key="A"),
        )
        words = sections(verse("Verse 1", lyric("Lorem")), verse("Chorus", lyric("Ipsum")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert [item.key for item in result.song.body] == [None, "A"]  # type: ignore[union-attr]
        assert texts(result, NoteKind.GUESSED) == [
            "section 2: the key change to A was carried from the chords file, matched by order"
        ]

    def test_comments_and_chord_lines_between_lyric_lines_are_carried_in_place(self) -> None:
        """When the chords file has a cue and a turnaround in a section, they should come across.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = sections(
            verse(
                "Verse 1",
                comment("play softly"),
                lyric("Lorem", (0, "C")),
                chord_line("G", "C"),
                lyric("Ipsum", (0, "F")),
            )
        )
        words = sections(verse("Verse 1", lyric("Lorem"), lyric("Ipsum")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body[0].lines == (  # type: ignore[union-attr]
            comment("play softly"),
            lyric("Lorem", (0, "C")),
            chord_line("G", "C"),
            lyric("Ipsum", (0, "F")),
        )
        assert texts(result, NoteKind.GUESSED) == [
            "Verse 1, line 1: carried 1 line(s) of the chords file that hold no words",
            "Verse 1, line 2: carried 1 line(s) of the chords file that hold no words",
        ]

    def test_a_song_level_line_of_the_chords_file_is_carried_before_its_section(self) -> None:
        """When the chords file has a comment before its first section, it should come across.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = sections(comment("capo 2"), verse("Verse 1", lyric("Lorem", (0, "C"))))
        words = sections(verse("Verse 1", lyric("Lorem")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body[0] == comment("capo 2")
        assert texts(result, NoteKind.GUESSED) == [
            "section 1: carried 1 line(s) of the chords file that stand before it"
        ]

    def test_chord_lines_after_the_last_section_are_carried_at_the_end(self) -> None:
        """When the chords file ends with a chord-only section, it should be kept at the end.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        outro = Section(SectionKind.VERSE, "Outro", (chord_line("C", "G"),))
        chords = sections(verse("Verse 1", lyric("Lorem", (0, "C"))), outro)
        words = sections(verse("Verse 1", lyric("Lorem")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body[-1] == outro
        assert texts(result, NoteKind.GUESSED) == [
            "chords file section 2: carried whole, placed after the last section here"
        ]

    def test_a_key_that_falls_inside_a_words_section_is_left_out_and_noted(self) -> None:
        """When a key change cannot start a words section, merge_words should say it was left out.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = sections(
            verse("Verse 1", lyric("Lorem", (0, "C"))),
            verse("Chorus", lyric("Ipsum", (0, "A")), key="A"),
        )
        words = sections(verse("Verse 1", lyric("Lorem"), lyric("Ipsum")))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body[0].key is None  # type: ignore[union-attr]
        assert texts(result, NoteKind.LEFT_OUT) == [
            "Verse 1, line 2: the chords file's key change to A falls inside a section here "
            "and was not carried"
        ]

    def test_a_lead_in_on_the_first_fragment_stays_a_lead_in(self) -> None:
        """When the first fragment of a line has a lead-in chord, the merged line should too.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        first = Line(LineKind.LYRIC, "Lorem", (ChordMark(2, "C"),), lead_in=ChordMark(0, "G"))
        chords = song(first, lyric("ipsum"), key="C")
        words = song(lyric("Lorem ipsum"))

        # Act
        merged = merge_words(chords, words).song

        # Assert
        line = merged.body[0].lines[0]  # type: ignore[union-attr]
        assert line.lead_in == ChordMark(0, "G")
        assert line.chords == (ChordMark(2, "C"),)

    def test_a_lead_in_on_a_later_fragment_goes_to_its_first_letter_and_is_noted(self) -> None:
        """When a later fragment has a lead-in chord, it should sit on that fragment's first letter.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        later = Line(LineKind.LYRIC, "ipsum", (), lead_in=ChordMark(0, "G"))
        chords = song(lyric("Lorem", (0, "C")), later, key="C")
        words = song(lyric("Lorem ipsum"))

        # Act
        result = merge_words(chords, words)

        # Assert
        line = result.song.body[0].lines[0]  # type: ignore[union-attr]
        assert line.lead_in is None
        assert line.chords == (ChordMark(0, "C"), ChordMark(6, "G"))
        assert texts(result, NoteKind.GUESSED) == [
            "Verse 1, line 1: a lead-in in the middle of a line was placed on its first letter"
        ]

    def test_a_bar_at_the_end_of_a_middle_fragment_becomes_an_annotation_and_is_noted(self) -> None:
        """When a fragment other than the last ends in a bar, the bar should not be lost.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(
            Line(LineKind.LYRIC, "Lorem  |", (ChordMark(0, "C"),)),
            Line(LineKind.LYRIC, "ipsum  |"),
            key="C",
        )
        words = song(lyric("Lorem ipsum"))

        # Act
        result = merge_words(chords, words)

        # Assert
        assert result.song.body[0].lines == (  # type: ignore[union-attr]
            Line(
                LineKind.LYRIC,
                "Lorem ipsum  |",
                (ChordMark(0, "C"), ChordMark(6, "|", annotation=True)),
            ),
        )
        assert texts(result, NoteKind.GUESSED) == [
            "Verse 1, line 1: a bar at the end of a fragment was kept as an annotation on the "
            "next fragment's first letter"
        ]

    def test_a_sheet_line_with_no_letters_passes_through_unchanged(self) -> None:
        """When a sheet line has no letters, merge_words should keep it and not fail.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem", (0, "C")), key="C")
        words = song(lyric("Lorem"), lyric("..."))

        # Act
        merged = merge_words(chords, words).song

        # Assert
        assert merged.body[0].lines == (lyric("Lorem", (0, "C")), lyric("..."))  # type: ignore[union-attr]

    def test_letters_that_change_length_when_folded_are_compared_letter_by_letter(self) -> None:
        """When a letter folds to two (a sharp s), merge_words should refuse, not crash.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem ss", (0, "C")), key="C")
        words = song(lyric("Lorem " + chr(0xDF)))

        # Act & Assert
        with pytest.raises(SongImportError, match="Verse 1, line 1: the words do not match"):
            merge_words(chords, words)

    def test_the_words_are_compared_without_regard_to_case(self) -> None:
        """When the files differ only in capital letters, merge_words should still match them.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("LOREM ipsum", (0, "C")), key="C")
        words = song(lyric("Lorem Ipsum"))

        # Act
        merged = merge_words(chords, words).song

        # Assert
        assert merged.body[0].lines == (lyric("Lorem Ipsum", (0, "C")),)  # type: ignore[union-attr]

    def test_a_chords_line_the_sheet_divides_is_said_to_be_divided(self) -> None:
        """When the sheet has two lines where the chords file has one, the error should say so.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem ipsum", (0, "C")), key="C")
        words = song(lyric("Lorem"), lyric("ipsum"))

        # Act & Assert
        with pytest.raises(SongImportError) as caught:
            merge_words(chords, words)
        assert str(caught.value) == (
            "Verse 1, line 1: the lyrics sheet divides a line of the chords file"
        )

    def test_a_chord_over_a_space_keeps_its_exact_offset(self) -> None:
        """When a chord sits on a space that the sheet keeps, it should stay on that space.

        Function under test: :func:`songsheets.importers.words.merge_words`
        """
        # Arrange
        chords = song(lyric("Lorem ipsum", (0, "C"), (5, "G")), key="C")
        words = song(lyric("Lorem ipsum"))

        # Act
        merged = merge_words(chords, words).song

        # Assert
        assert merged.body[0].lines == (lyric("Lorem ipsum", (0, "C"), (5, "G")),)  # type: ignore[union-attr]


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

    def test_a_line_the_sheet_also_keeps_whole_is_not_named(self) -> None:
        """When the sheet has the chart line whole and also as two lines, it should not be named.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"))
        sheet = song(lyric("Lorem ipsum"), lyric("Lorem"), lyric("ipsum"))

        # Act
        found = lines_divided_by(chart, sheet)

        # Assert
        assert found == ()

    def test_two_lines_in_different_sections_of_the_sheet_are_not_a_divided_line(self) -> None:
        """When the sheet's last line of one section and first of the next spell a chart line.

        Function under test: :func:`songsheets.importers.words.lines_divided_by`
        """
        # Arrange
        chart = song(lyric("Lorem ipsum"))
        sheet = sections(verse("Verse 1", lyric("Lorem")), verse("Verse 2", lyric("ipsum")))

        # Act
        found = lines_divided_by(chart, sheet)

        # Assert
        assert found == ()

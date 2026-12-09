"""Unit tests for :mod:`songsheets.importers.marks` (spec section 5 rules 8 and 11, and 12.3).

Most lines here come from :func:`text_lines`, where a position is a character column, so
a chord's place can be read straight off the test. The Word cases build a line with known
positions in millipoints.
"""

import pytest

from songsheets.chordpro import ChordMark, Line, LineKind, Song, write
from songsheets.importers.lines import PLAIN, SourceLine, Style, text_lines
from songsheets.importers.marks import (
    Spelling,
    chord_only_line,
    chord_tokens,
    is_chord,
    is_chord_line_word,
    note_text,
    pair_line,
)
from songsheets.importers.result import NoteKind, NoteList, SongImportError

LETTERS = Spelling(numbers=False, key="G")
NUMBERS_IN_G = Spelling(numbers=True, key="G")
BOLD = Style(bold=True)
BOLD_ITALIC = Style(bold=True, italic=True)
DEGREE_SIGN = chr(0xB0)


def pair(chords: str, lyric: str, spelling: Spelling = LETTERS) -> Line:
    """Return the line ``pair_line`` makes from a chord line and a lyric line of a text file."""
    chord_line, lyric_line = text_lines(f"{chords}\n{lyric}")
    return pair_line(chord_line, lyric_line, spelling, NoteList(), "Verse 1, line 1")


def styled(text: str, styles: list[Style], number: int = 1) -> SourceLine:
    """Return a line of one column per character with the given style per character."""
    return SourceLine(
        number=number,
        text=text,
        xs=tuple(range(len(text) + 1)),
        styles=tuple(styles),
        space=1,
        allowance=0,
    )


class TestIsChord:
    """Tests of :func:`songsheets.importers.marks.is_chord`."""

    @pytest.mark.parametrize(
        "word", ["G", "A7/C#", "Bbmaj7", "6m", "b7add9", "N.C.", "C" + DEGREE_SIGN]
    )
    def test_chords(self, word: str) -> None:
        """When given a chord in letters or numbers, is_chord should say so.

        Function under test: :func:`songsheets.importers.marks.is_chord`
        """
        assert is_chord(word)

    @pytest.mark.parametrize("word", ["Chorus", "Bridge", "Lorem", "Ending", "CM", "x2"])
    def test_not_chords(self, word: str) -> None:
        """When given a word that is not a chord, is_chord should say no.

        Function under test: :func:`songsheets.importers.marks.is_chord`
        """
        assert not is_chord(word)


class TestIsChordLineWord:
    """Tests of :func:`songsheets.importers.marks.is_chord_line_word`."""

    @pytest.mark.parametrize("word", ["|", "x2", "(x3)", "2x"])
    def test_bars_and_repeat_marks_stand_on_a_chord_line(self, word: str) -> None:
        """When given a bar or repeat mark, is_chord_line_word should accept it.

        Function under test: :func:`songsheets.importers.marks.is_chord_line_word`
        """
        assert is_chord_line_word(word)

    @pytest.mark.parametrize("word", ["Lorem", "Verse", "x"])
    def test_words_do_not_stand_on_a_chord_line(self, word: str) -> None:
        """When given a word that is no chord, bar or repeat mark, it should be refused.

        Function under test: :func:`songsheets.importers.marks.is_chord_line_word`
        """
        assert not is_chord_line_word(word)


class TestSpellingName:
    """Tests of :meth:`songsheets.importers.marks.Spelling.name`."""

    @pytest.mark.parametrize(
        ("spelling", "word", "expected"),
        [
            (LETTERS, "A7/C#", "A7/C#"),
            (LETTERS, "C" + DEGREE_SIGN, "Cdim"),
            (LETTERS, "Co7", "Cdim7"),
            (NUMBERS_IN_G, "1", "G"),
            (NUMBERS_IN_G, "6m", "Em"),
            (NUMBERS_IN_G, "1/3", "G/B"),
            (NUMBERS_IN_G, "2m7", "Am7"),
            (NUMBERS_IN_G, chr(0x266D) + "7", "F"),
        ],
    )
    def test_gives_the_letter_name(self, spelling: Spelling, word: str, expected: str) -> None:
        """When a chart's chord is named, name should give it in letters in the source's key.

        Function under test: :meth:`songsheets.importers.marks.Spelling.name`
        """
        # Arrange & Act
        name = spelling.name(word, 4)

        # Assert
        assert name == expected

    def test_an_unreadable_chord_names_the_line(self) -> None:
        """When a chord cannot be read, name should raise naming the line and the chord.

        Function under test: :meth:`songsheets.importers.marks.Spelling.name`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError, match=r"line 4: .*'CM'"):
            LETTERS.name("CM", 4)


class TestChordTokens:
    """Tests of :func:`songsheets.importers.marks.chord_tokens`."""

    def test_chords_bars_and_an_italic_cue(self) -> None:
        """When a chord line holds chords, a bar and an italic cue, each should be one token.

        Function under test: :func:`songsheets.importers.marks.chord_tokens`
        """
        # Arrange
        text = "G  Am | C  cresc. lorem"
        styles = [BOLD] * 11 + [BOLD_ITALIC] * 12
        line = styled(text, styles)

        # Act
        tokens = chord_tokens(line)

        # Assert
        assert [(t.text, t.start, t.kind) for t in tokens] == [
            ("G", 0, "chord"),
            ("Am", 3, "chord"),
            ("|", 6, "bar"),
            ("C", 8, "chord"),
            ("cresc. lorem", 11, "cue"),
        ]


class TestPairLine:
    """Tests of :func:`songsheets.importers.marks.pair_line`."""

    def test_each_chord_goes_to_the_letter_under_it(self) -> None:
        """When chords sit over letters, pair_line should put each on that letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G      C    D", "Lorem ipsum dolor")

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor",
            chords=(ChordMark(0, "G"), ChordMark(7, "C"), ChordMark(12, "D")),
        )

    def test_a_cue_on_the_chord_line_is_an_annotation_at_its_letter(self) -> None:
        """When an italic cue sits on the chord line, it should be an annotation at its letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G     cresc.", [BOLD] * 6 + [BOLD_ITALIC] * 6)
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "cresc.", annotation=True))

    def test_numbers_become_letters_in_the_reference_key(self) -> None:
        """When the chart is in numbers, pair_line should write letters in the reference key.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("1     6m", "Lorem ipsum", NUMBERS_IN_G)

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "Em"))

    def test_spaced_hyphens_are_joined_and_chords_keep_their_syllables(self) -> None:
        """When a word is broken with spaced hyphens, pair_line should join it, chords kept.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G    C        D\nlo - rem ip - sum")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric == "lorem ipsum"
        assert line.chords == (ChordMark(0, "G"), ChordMark(2, "C"), ChordMark(8, "D"))
        assert [note.kind for note in notes.all()] == [NoteKind.CHANGED]
        assert "joined 2 word(s)" in notes.all()[0].text

    def test_a_spread_lyric_is_collapsed(self) -> None:
        """When the lyric was spread with spaces, pair_line should collapse them, chords kept.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G         C", "Lorem,     ipsum")

        # Assert
        assert line.lyric == "Lorem, ipsum"
        assert line.chords == (ChordMark(0, "G"), ChordMark(7, "C"))

    def test_a_chord_over_the_indent_is_a_lead_in(self) -> None:
        """When a chord starts over the indent, pair_line should make it a lead-in.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("A7/C#   D", "      Lorem ipsum")

        # Assert
        assert line.lead_in == ChordMark(0, "A7/C#")
        assert line.lyric == "Lorem ipsum"
        assert line.chords == (ChordMark(2, "D"),)

    def test_chords_past_the_words_keep_their_distance(self) -> None:
        """When chords follow the last word, pair_line should keep their distances in spaces.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G            A E | D", "Lorem ipsum")

        # Assert
        assert line.lyric == "Lorem ipsum    | "
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(13, "A"),
            ChordMark(14, "E"),
            ChordMark(17, "D"),
        )
        assert write(Song(body=(line,))) == "[G]Lorem ipsum  [A] [E] | [D]\n"

    def test_a_bar_over_the_words_is_a_noted_annotation(self) -> None:
        """When a bar sits over the words, pair_line should write ``[*|]`` there and note it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G   |   C\nLorem ipsum dolor")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem ipsum dolor"
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(4, "|", annotation=True),
            ChordMark(8, "C"),
        )
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]
        assert write(Song(body=(line,))) == "[G]Lore[*|]m ip[C]sum dolor\n"

    def test_a_cue_after_the_words_is_an_annotation(self) -> None:
        """When an italic cue ends a lyric line, it should become an annotation after the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        text = "Lorem ipsum   cresc."
        lyric = styled(text, [PLAIN] * 14 + [BOLD_ITALIC] * 6)

        # Act
        line = pair_line(None, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem ipsum   "
        assert line.chords == (ChordMark(14, "cresc.", annotation=True),)

    def test_a_pointing_cue_goes_to_the_letter_under_its_caret(self) -> None:
        """When a ``^`` cue sits under a point of the line, it should go to that letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G     C", [BOLD] * 7, number=1)
        text = "Lorem ipsum ^unus"
        lyric = styled(text, [PLAIN] * 12 + [BOLD_ITALIC] * 5, number=2)
        lyric = SourceLine(2, "Lorem ipsum", lyric.xs[:12], lyric.styles[:11], 1, 0)
        cue_line = styled("Lorem ipsum   ^unus ictus", [PLAIN] * 14 + [BOLD_ITALIC] * 11, 2)

        # Act
        plain = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")
        with_cue = pair_line(chord_line, cue_line, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert plain.chords == (ChordMark(0, "G"), ChordMark(6, "C"))
        assert with_cue.chords[-1] == ChordMark(14, "unus ictus", annotation=True)

    def test_a_repeat_brace_is_an_annotation_at_the_end(self) -> None:
        """When a lyric line ends with a brace and words, they should be one annotation.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G", "Lorem ipsum  } last time x3")

        # Assert
        assert line.lyric == "Lorem ipsum  "
        assert line.chords == (ChordMark(0, "G"), ChordMark(13, "} last time x3", True))

    def test_a_hyphen_with_no_spaces_is_kept(self) -> None:
        """When a word holds a hyphen with no spaces, pair_line should keep it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        both = pair("G     C", "lorem-ipsum")
        first_only = pair("G", "lorem-ipsum")

        # Assert
        assert both == Line(LineKind.LYRIC, "lorem-ipsum", (ChordMark(0, "G"), ChordMark(6, "C")))
        assert first_only.lyric == "lorem-ipsum"

    def test_a_chord_midway_goes_to_the_earlier_letter(self) -> None:
        """When a chord sits exactly between two letters, it should go to the earlier one.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = SourceLine(1, "G", (5000, 6000), (BOLD,), 3336, 800)
        lyric = SourceLine(2, "Lorem", (0, 2000, 4000, 6000, 8000, 10000), (PLAIN,) * 5, 3336, 800)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(2, "G"),)

    def test_a_chord_2_pt_right_of_a_letter_stays_on_it(self) -> None:
        """When a chord starts 2 pt right of a wide letter's left edge, it should stay on it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: "m" is 9996 millipoints wide at 12 pt
        lyric = SourceLine(2, "mo", (0, 9996, 16668), (PLAIN,) * 2, 3336, 800)
        chord_line = SourceLine(1, "G", (2000, 11336), (BOLD,), 3336, 800)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"),)

    def test_an_end_hyphen_is_noted(self) -> None:
        """When a lyric line ends in a hyphen, pair_line should leave it and note it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G\nlorem ip -")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 2")

        # Assert
        assert line.lyric == "lorem ip -"
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]

    def test_a_lyric_line_with_no_words_is_an_error(self) -> None:
        """When a lyric line holds only a cue, pair_line should raise naming the line.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric = styled("   ^unus", [PLAIN] * 3 + [BOLD_ITALIC] * 5, number=7)

        # Act & Assert
        with pytest.raises(SongImportError, match="line 7"):
            pair_line(None, lyric, LETTERS, NoteList(), "Verse 1, line 1")


class TestChordOnlyLine:
    """Tests of :func:`songsheets.importers.marks.chord_only_line`."""

    def test_chords_bars_and_cues(self) -> None:
        """When a chord line has no lyric, it should be one chord-only line.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("1   4 | 5   x2")

        # Act
        result = chord_only_line(line, NUMBERS_IN_G)

        # Assert
        assert result == Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "C", "|", "D", "*x2"))


class TestNoteText:
    """Tests of :func:`songsheets.importers.marks.note_text`."""

    def test_bold_chords_go_in_brackets(self) -> None:
        """When a note holds bold chords, note_text should write them in square brackets.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "intro:  1 4 5  x2"
        line = styled(text, [BOLD_ITALIC] * 6 + [BOLD] * 9 + [Style(italic=True)] * 2)

        # Act
        result = note_text(line, NUMBERS_IN_G)

        # Assert
        assert result == "intro: [G] [C] [D] x2"

    def test_italic_words_are_kept(self) -> None:
        """When a note is all italic, note_text should keep its words, spaces collapsed.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "instrumental:  lorem, Chorus"
        line = styled(text, [BOLD_ITALIC] * 13 + [Style(italic=True)] * 15)

        # Act
        result = note_text(line, LETTERS)

        # Assert
        assert result == "instrumental: lorem, Chorus"

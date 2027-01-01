"""Unit tests for :mod:`songsheets.importers.marks` (spec section 5 rules 8 and 11, and 12.3).

Most lines here come from :func:`text_lines`, where a position is a character column, so
a chord's place can be read straight off the test. The Word cases build a line with known
positions in millipoints.
"""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from songsheets.chordpro import ChordMark, Line, LineKind, Song, write
from songsheets.importers.lines import PLAIN, SourceLine, Style, text_lines
from songsheets.importers.marks import (
    Spelling,
    _has_bass,
    chord_only_line,
    chord_tokens,
    chord_word,
    is_chord,
    is_chord_line_word,
    note_text,
    pair_line,
)
from songsheets.importers.result import NoteKind, NoteList, SongImportError
from songsheets.importers.syllables import corrected, word_bounds

LETTERS = Spelling(numbers=False, key="G")
NUMBERS_IN_G = Spelling(numbers=True, key="G")
BOLD = Style(bold=True)
BOLD_ITALIC = Style(bold=True, italic=True)
BOLD_ITALIC_SUPER = Style(bold=True, italic=True, superscript=True)
ITALIC_SUPER = Style(italic=True, superscript=True)
ITALIC = Style(italic=True)
BOLD_SUPER = Style(bold=True, superscript=True)
SUPERSCRIPT_NOTE = "Verse 1, line 1: a superscript in a cue was put on the line"
DEGREE_SIGN = chr(0xB0)
ELLIPSIS = chr(0x2026)
WORDS = (
    "lorem",
    "ipsum",
    "dolor",
    "sit",
    "amet",
    "strength",
    "come",
    "day",
    "Lorem",
    "(ipsum",
    "dolor)",
    '"sit',
    "amet,",
    "don't",
    "caf\u00e9",
    "\u201cipsum",
    "lo-rem",
    "\u2014",
    "&",
    "\u2014\u2014",
)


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


def measured(text: str, *, step: int = 1000, start: int = 0, allowance: int = 800) -> SourceLine:
    """Return a plain line whose characters are ``step`` millipoints wide, starting at ``start``."""
    return SourceLine(
        number=1,
        text=text,
        xs=tuple(start + step * i for i in range(len(text) + 1)),
        styles=(PLAIN,) * len(text),
        space=step,
        allowance=allowance,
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
        """When given a word that is not a chord line item, is_chord_line_word should refuse it.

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
        name = spelling.name(word, 4, 1)

        # Assert
        assert name == expected

    @pytest.mark.parametrize(
        ("position", "ordinal"), [(1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th")]
    )
    def test_an_unreadable_chord_names_its_position_and_never_the_token(
        self, position: int, ordinal: str
    ) -> None:
        """When a chord cannot be read, name should raise naming the line and the item's place.

        Function under test: :meth:`songsheets.importers.marks.Spelling.name`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError) as caught:
            LETTERS.name("lorem", 4, position)
        assert str(caught.value) == f"line 4: the {ordinal} item on the chord line is not a chord"


class TestSpellingReads:
    """Tests of :meth:`songsheets.importers.marks.Spelling.reads`."""

    @pytest.mark.parametrize(
        ("spelling", "word", "expected"),
        [
            (LETTERS, "A", True),
            (LETTERS, "2", False),
            (LETTERS, "lorem", False),
            (NUMBERS_IN_G, "2", True),
            (NUMBERS_IN_G, "A", False),
        ],
    )
    def test_says_whether_the_word_is_a_chord_in_the_charts_spelling(
        self, spelling: Spelling, word: str, expected: bool
    ) -> None:
        """When asked about a word, reads should say whether it is a chord of the chart's kind.

        Function under test: :meth:`songsheets.importers.marks.Spelling.reads`
        """
        # Act & Assert
        assert spelling.reads(word) is expected


class TestChordTokens:
    """Tests of :func:`songsheets.importers.marks.chord_tokens`."""

    def test_chords_bars_and_an_italic_cue(self) -> None:
        """When a chord line holds chords, a bar and a cue, chord_tokens should make each a token.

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
        """When an italic cue sits on the chord line, pair_line should annotate its letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G     cresc.", [BOLD] * 6 + [BOLD_ITALIC] * 6)
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "cresc.", annotation=True))

    def test_an_end_of_line_cue_typed_flush_stands_one_character_past_the_last_mark(self) -> None:
        """When an end cue has no space after the words, it should not share the last mark's index.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G    D", [BOLD] * 6)
        lyric = styled("Loremunus", [PLAIN] * 5 + [BOLD_ITALIC] * 4, number=2)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert [mark.index for mark in line.chords] == [0, 5, 6]
        assert line.chords[2].annotation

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
            ChordMark(6, "|", annotation=True),
            ChordMark(8, "C"),
        )
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]
        assert write(Song(body=(line,))) == "[G]Lorem [*|]ip[C]sum dolor\n"

    def test_a_cue_after_the_words_is_an_annotation(self) -> None:
        """When an italic cue ends a lyric line, pair_line should annotate it after the words.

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

    def test_an_end_of_line_cue_keeps_its_caret_and_its_spaces(self) -> None:
        """When a ``^`` cue ends a lyric line, pair_line should keep its caret and its spaces.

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
        assert with_cue.chords[-1] == ChordMark(14, "^unus ictus", annotation=True)

    def test_a_repeat_brace_is_an_annotation_at_the_end(self) -> None:
        """When a lyric line ends with a brace and words, pair_line should make one annotation.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G", "Lorem ipsum  } last time x3")

        # Assert
        assert line.lyric == "Lorem ipsum  "
        assert line.chords == (ChordMark(0, "G"), ChordMark(13, "} last time x3", True))

    def test_a_repeat_brace_after_the_last_chord_comes_after_it(self) -> None:
        """When a brace cue follows the last chord, pair_line should place it after that chord.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G    D", "Lorem   } last time x3")

        # Assert
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(5, "D"),
            ChordMark(8, "} last time x3", True),
        )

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
        """When a chord sits exactly between two letters, pair_line should go to the earlier one.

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
        """When a chord starts 2 pt past a wide letter's left edge, pair_line should keep it there.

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

    def test_an_unreadable_item_on_the_chord_line_is_named_by_place_not_by_word(self) -> None:
        """When a chord line holds a word that is no chord, pair_line should name its place only.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(SongImportError) as caught:
            pair("G Lorem C", "Lorem ipsum dolor")
        assert str(caught.value) == "line 1: the 2nd item on the chord line is not a chord"

    def test_a_lyric_line_with_no_words_is_an_error(self) -> None:
        """When a lyric line holds only a cue, pair_line should raise naming the line.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric = styled("   ^unus", [PLAIN] * 3 + [BOLD_ITALIC] * 5, number=7)

        # Act & Assert
        with pytest.raises(SongImportError, match="line 7"):
            pair_line(None, lyric, LETTERS, NoteList(), "Verse 1, line 1")

    @pytest.mark.parametrize(("start", "is_lead_in"), [(2199, True), (2200, False)])
    def test_a_chord_is_a_lead_in_only_when_it_starts_more_than_the_allowance_left(
        self, start: int, is_lead_in: bool
    ) -> None:
        """When a chord starts left of the first letter, pair_line should use the 0.8 pt allowance.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric_line = measured("   Lorem")
        chord_line = SourceLine(1, "G", (start, start + 700), (BOLD,), 1000, 800)

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert (line.lead_in == ChordMark(0, "G")) is is_lead_in
        assert (line.chords == ()) is is_lead_in

    @pytest.mark.parametrize(
        ("distance", "spaces"), [(400, 0), (500, 0), (501, 1), (1500, 1), (1501, 2)]
    )
    def test_a_chord_past_the_words_rounds_to_whole_spaces_with_a_half_rounded_down(
        self, distance: int, spaces: int
    ) -> None:
        """When a chord follows the words, pair_line should round its distance to whole spaces.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric_line = measured("Lorem")
        start = 5000 + distance
        chord_line = SourceLine(1, "G", (start, start + 700), (BOLD,), 1000, 800)

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem" + " " * spaces
        assert line.chords == (ChordMark(5 + spaces, "G"),)

    def test_a_chord_over_a_space_goes_to_the_earlier_neighbor_letter(self) -> None:
        """When a chord sits over a space, pair_line should pick the nearest letter, not the space.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G    C", "Lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(4, "C"))

    def test_a_bar_at_the_end_of_the_words_follows_a_space(self) -> None:
        """When a bar sits right at the end of the words, pair_line should put a space before it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G    |", "Lorem")

        # Assert
        assert line.lyric == "Lorem |"

    def test_a_lead_in_is_found_even_after_a_bar_over_the_indent(self) -> None:
        """When a bar precedes the first chord over the indent, pair_line should make it a lead-in.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("| G C", "   Lorem")

        # Assert
        assert line.lead_in == ChordMark(0, "G")

    def test_one_note_is_made_for_all_the_bars_over_the_words_of_a_line(self) -> None:
        """When several bars sit over the words, pair_line should note the line once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G | C | D\nLorem ipsum dolor sit")

        # Act
        pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert [note.kind for note in notes.all()] == [NoteKind.GUESSED]
        assert notes.all()[0].text.endswith("a bar line over the words is kept as an annotation")

    def test_a_pointing_cue_on_the_chord_line_goes_to_the_letter_under_its_caret(self) -> None:
        """When a caret cue sits over a point of the words, pair_line should go to that letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("      ^one beat", [PLAIN] * 6 + [BOLD_ITALIC] * 9)
        lyric_line = styled("Lorem ipsum dolor", [PLAIN] * 17, number=2)

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(6, "one beat", annotation=True),)

    def test_later_marks_past_the_words_are_measured_from_the_last_letter(self) -> None:
        """When two chords stand past the words, pair_line should measure both from the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: Am starts at column 5, the last letter's right edge; D starts 6
        # columns past the last letter.
        chord_line = styled("G    Am    D", [BOLD] * 12)
        lyric = styled("Lorem", [PLAIN] * 5, number=2)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem      "
        assert line.chords == (ChordMark(0, "G"), ChordMark(5, "Am"), ChordMark(11, "D"))

    def test_marks_a_space_apart_past_the_words_are_written_as_a_run(self) -> None:
        """When marks past the words stand a space apart, pair_line should write a run.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G    A E | D", "Lorem")

        # Assert
        assert line.lyric == "Lorem  | "
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(5, "A"),
            ChordMark(6, "E"),
            ChordMark(9, "D"),
        )
        assert write(Song(body=(line,))) == "[G]Lorem[A] [E] | [D]\n"

    def test_a_first_mark_at_the_minimum_gap_takes_the_count_that_stays_left(self) -> None:
        """When the first mark past the words is two spaces after a chord, it should not round up.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: D is two spaces after G ends and 1.6 spaces past the last letter.
        lyric = SourceLine(2, "Lorem", tuple(range(0, 6000, 1000)), (PLAIN,) * 5, 1000, 800)
        chord_line = SourceLine(1, "G D", (0, 4600, 6600, 7300), (BOLD,) * 3, 1000, 800)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "D"))

    def test_a_first_mark_at_the_minimum_gap_after_a_lead_in_takes_the_count_that_stays_left(
        self,
    ) -> None:
        """When the first mark past the words is two spaces after a lead-in, it should not round up.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange: D is two spaces after the lead-in and 1.70 spaces past the last letter.
        offsets = (0, 3336, 6672, 11172, 15672, 20172, 24672)
        lyric = SourceLine(2, "  nisi", offsets, (PLAIN,) * 6, 3336, 800)
        chord_line = SourceLine(
            1, "Am7 D", (0, 8000, 16000, 23669, 30341, 31000), (BOLD,) * 5, 3336, 800
        )

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.lead_in == ChordMark(0, "Am7")
        assert line.chords == (ChordMark(5, "D"),)

    def test_a_mark_not_at_the_minimum_gap_keeps_the_nearest_count(self) -> None:
        """When a mark past the words stands far from the chord before it, it keeps its count.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G          D", "Lorem")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(5 + 6, "D"))

    def test_a_double_bar_past_the_words_is_rebuilt_as_two_bars_with_a_note(self) -> None:
        """When a ``||`` stands past the words, pair_line should write it and note the rebuild.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G     ||\nLorem")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric == "Lorem ||"
        assert [(note.kind, note.text) for note in notes.all()] == [
            (
                NoteKind.CHANGED,
                "Verse 1, line 1: a double bar is rebuilt as two bars a space apart",
            )
        ]

    def test_an_italic_cue_past_the_last_chord_is_placed_by_its_distance_and_noted(self) -> None:
        """When an italic cue follows the last chord past the words, it should be placed and noted.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line = styled("G    D x2", [BOLD] * 7 + [BOLD_ITALIC] * 2)
        lyric = styled("Lorem", [PLAIN] * 5, number=2)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(5, "D"),
            ChordMark(6, "x2", annotation=True),
        )
        assert [(note.kind, note.text) for note in notes.all()] == [
            (
                NoteKind.GUESSED,
                "Verse 1, line 1: a cue after the last chord moves to the end of the lyric line",
            )
        ]

    def test_an_end_of_line_cue_comes_after_the_chords_past_the_words(self) -> None:
        """When chords stand past the words, an end-of-line cue should come after the last one.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G    Am    D", [BOLD] * 12)
        lyric = styled("Lorem   ^unus ictus", [PLAIN] * 8 + [BOLD_ITALIC] * 11, 2)

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords[-2:] == (
            ChordMark(11, "D"),
            ChordMark(11 + 3, "^unus ictus", annotation=True),
        )

    def test_an_end_of_line_cue_with_no_chord_past_the_words_counts_from_the_words(self) -> None:
        """When no chord stands past the words, an end-of-line cue should count from the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G", "Lorem ipsum   ^unus ictus")

        # Assert
        assert line.chords == (
            ChordMark(0, "G"),
            ChordMark(14, "^unus ictus", annotation=True),
        )

    def test_an_end_of_line_cue_after_a_bar_counts_from_one_past_the_bar(self) -> None:
        """When a bar stands past the words, an end-of-line cue should count from one past it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G     |", "Lorem  ^unus")

        # Assert
        bar_index = 5 + 1
        assert line.lyric.index("|") == bar_index
        assert line.chords[-1] == ChordMark(bar_index + 1 + 2, "^unus", annotation=True)

    def test_brackets_and_braces_in_the_words_become_parentheses_with_one_note(self) -> None:
        """When the words hold brackets and braces, pair_line should change them and note once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("G      C\nLorem [ipsum] {dolor}")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Chorus, line 6")

        # Assert
        assert line.lyric == "Lorem (ipsum) (dolor)"
        assert line.chords == (ChordMark(0, "G"), ChordMark(7, "C"))
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, "Chorus, line 6: brackets or braces were changed to parentheses")
        ]
        assert write(Song(body=(line,))) == "[G]Lorem ([C]ipsum) (dolor)\n"

    def test_brackets_in_a_cue_become_parentheses_with_one_note_for_the_line(self) -> None:
        """When a cue and the words both hold brackets, pair_line should note the line once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        text = "Lorem [ipsum]  [cresc.]"
        lyric_line = styled(text, [PLAIN] * 15 + [BOLD_ITALIC] * 8)

        # Act
        line = pair_line(None, lyric_line, LETTERS, notes, "line 6")

        # Assert
        assert line.lyric == "Lorem (ipsum)  "
        assert line.chords == (ChordMark(15, "(cresc.)", annotation=True),)
        assert [note.kind for note in notes.all()] == [NoteKind.CHANGED]


def hand_made(chord_text: str, chord_xs: tuple[int, ...], lyric_text: str) -> Line:
    """Return the line ``pair_line`` makes when each chord of the chord line starts at ``chord_xs``.

    ``chord_xs`` has one x per character and one for the end; a column a letter, so two chords
    can start a column apart, which a text line cannot show.
    """
    chord_line = SourceLine(
        number=1,
        text=chord_text,
        xs=chord_xs,
        styles=(BOLD,) * len(chord_text),
        space=1,
        allowance=0,
    )
    (lyric_line,) = text_lines(lyric_text)
    return pair_line(chord_line, lyric_line, LETTERS, NoteList(), "Verse 1, line 1")


class TestPairLineSyllables:
    """Tests of :func:`songsheets.importers.marks.pair_line` that put marks on syllables."""

    def test_a_chord_after_a_vowelless_piece_goes_to_the_start_of_the_word(self) -> None:
        """When no vowel stands before a chord, pair_line should put it on the word's first letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(" G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(0, "G"),)

    def test_a_chord_over_the_end_of_a_word_goes_to_the_next_word_when_it_is_nearer(self) -> None:
        """When a chord is nearer the next word than the last syllable, pair_line should use it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("     G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(6, "G"),)

    def test_a_tie_goes_to_the_last_syllable(self) -> None:
        """When a chord is as near the last syllable as the next word, pair_line should pick it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("    G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(2, "G"),)

    def test_a_chord_drawn_past_the_last_letters_right_edge_goes_past_the_words(self) -> None:
        """When a chord starts past the last letter, pair_line should put it past the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("     G", "lorem")

        # Assert
        assert line.lyric == "lorem"
        assert line.chords == (ChordMark(5, "G"),)

    def test_a_chord_over_the_end_of_the_last_word_goes_to_its_last_syllable(self) -> None:
        """When a chord over the last word's end has no next word, it should never leave the line.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("    G", "lorem")

        # Assert
        assert line.lyric == "lorem"
        assert line.chords == (ChordMark(2, "G"),)

    def test_a_chord_over_the_end_of_a_one_syllable_last_word_goes_to_its_start(self) -> None:
        """When a one-syllable last word has a chord over its end, it should go to the word's start.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G" + " " * 12 + "D", "lorem strength")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "D"))

    def test_a_chord_in_the_middle_of_a_word_is_left_alone(self) -> None:
        """When a syllable can start at a chord inside a word, pair_line should not move it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("   G\nlorem ipsum")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(3, "G"),)
        assert notes.all() == ()

    def test_a_blocked_nearer_place_makes_the_chord_use_the_other(self) -> None:
        """When another mark stands on the nearer place, pair_line should use the other one.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("     G C", "lorem  ipsum")

        # Assert
        assert line.lyric == "lorem ipsum"
        assert line.chords == (ChordMark(2, "G"), ChordMark(6, "C"))

    def test_a_chord_with_both_places_blocked_stays(self) -> None:
        """When both places are blocked by neighbors, pair_line should leave the chord where it is.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("  D G C", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(2, "D"), ChordMark(4, "G"), ChordMark(6, "C"))

    def test_the_second_chord_in_a_vowelless_start_stays_when_the_first_takes_the_word_start(
        self,
    ) -> None:
        """When two chords both belong at a word start, pair_line should move only the first.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = hand_made(" G D", (0, 1, 2, 2, 3), "strem")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(2, "D"))

    def test_a_chord_on_a_hyphen_goes_to_the_letter_after_it(self) -> None:
        """When a chord stands on a hyphen inside a word, pair_line should use the next letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("  G", "lo-rem")

        # Assert
        assert line.chords == (ChordMark(3, "G"),)

    def test_a_chord_on_a_spaced_hyphen_goes_to_the_next_syllable_of_the_joined_word(self) -> None:
        """When a chord stands on a spaced hyphen, pair_line should use the next letter, joined.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("   G", "lo - rem")

        # Assert
        assert line.lyric == "lorem"
        assert line.chords == (ChordMark(2, "G"),)

    def test_a_cue_inside_a_word_stays(self) -> None:
        """When a cue stands inside a word, pair_line should not move it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G   cresc.", [BOLD] * 4 + [BOLD_ITALIC] * 6)
        (lyric,) = text_lines("lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(4, "cresc.", annotation=True))

    def test_a_bar_goes_with_the_chord_after_it_inside_the_word(self) -> None:
        """When a bar precedes a chord in the same word, pair_line should put both on its letter.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(" | G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(3, "|", annotation=True), ChordMark(3, "G"))

    def test_a_bar_goes_with_a_chord_at_the_start_of_the_next_word(self) -> None:
        """When a bar precedes a chord at the next word's start, pair_line should join them there.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("  |   G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(6, "|", annotation=True), ChordMark(6, "G"))

    def test_a_bar_goes_with_a_chord_that_moves(self) -> None:
        """When the chord after a bar moves, pair_line should move the bar with it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(" |  G", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(2, "|", annotation=True), ChordMark(2, "G"))

    def test_a_bar_goes_past_the_words_with_a_chord_that_does(self) -> None:
        """When a chord moves past the words, pair_line should write the bar before it, plain.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("        |   G\nlorem ipsum")

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.lyric.startswith("lorem ipsum |")
        assert [mark.text for mark in line.chords] == ["G"]
        assert not line.chords[0].annotation
        assert not notes.all()

    def test_a_lone_bar_goes_to_the_next_word(self) -> None:
        """When a bar inside a word has no chord after it, pair_line should put it on the next word.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("  |", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(6, "|", annotation=True),)

    @pytest.mark.parametrize(
        ("chords_text", "text", "expected"),
        [
            (" |", "(lorem ipsum)", ChordMark(1, "|", annotation=True)),
            ("       |", "lorem (ipsum)", ChordMark(7, "|", annotation=True)),
            (" |", '"lorem ipsum"', ChordMark(1, "|", annotation=True)),
        ],
    )
    def test_a_bar_on_the_first_letter_after_a_quote_or_parenthesis_stays(
        self, chords_text: str, text: str, expected: ChordMark
    ) -> None:
        """When a bar is on the first letter after an opening mark, pair_line should leave it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(chords_text, text)

        # Assert
        assert line.chords == (expected,)

    @pytest.mark.parametrize("dash", ["\u2014", "&"])
    def test_a_lone_bar_skips_a_punctuation_token_to_the_next_word(self, dash: str) -> None:
        """When a bar inside a word is followed by a standalone mark, pair_line should skip it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("  |", f"lorem {dash} ipsum")

        # Assert
        assert line.chords == (ChordMark(len(f"lorem {dash} "), "|", annotation=True),)

    def test_a_chord_skips_a_punctuation_token_to_the_next_word(self) -> None:
        """When a chord ends a word and a dash follows, pair_line should go to the next word.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("       G", "strength \u2014 ipsum")

        # Assert
        assert line.chords == (ChordMark(11, "G"),)

    @pytest.mark.parametrize(
        ("chords_text", "text", "expected"),
        [
            ("G     D A", "dolorisstt", ((0, "G"), (6, "D"), (8, "A"))),
            ("G D", "sed", ((0, "G"), (2, "D"))),
            ("Gsus  D", "dolorist", ((0, "Gsus"), (6, "D"))),
            ("C  G", "lore", ((0, "C"), (3, "G"))),
            ("G   D", "dolor", ((0, "G"), (4, "D"))),
            ("       G     D", "strength dolor", ((9, "G"), (13, "D"))),
            ("   G D", "lo-rem", ((3, "G"), (5, "D"))),
        ],
        ids=[
            "three chords",
            "held vowel",
            "a longer first chord name",
            "silent e",
            "end consonant",
            "earlier chord moved to the start of this word",
            "hyphenated word",
        ],
    )
    def test_a_later_chord_on_a_word_an_earlier_chord_started_stays_where_it_is(
        self, chords_text: str, text: str, expected: tuple[tuple[int, str], ...]
    ) -> None:
        """When a word starts on one chord and changes chord, pair_line should keep the later one.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(chords_text, text)

        # Assert
        assert tuple((mark.index, mark.text) for mark in line.chords) == expected

    @pytest.mark.parametrize(
        ("chords_text", "text", "index"),
        [
            ("G    D", "dolor, ipsum", 7),
            ("G         D", "lorem dolor", 8),
            ("       D", "strength dolor", 9),
            ("     D", "lo-rem", 3),
        ],
        ids=[
            "over the punctuation after the word",
            "earlier chord on the word before",
            "first chord of its word",
            "earlier chord on the other piece of a hyphenated word",
        ],
    )
    def test_a_chord_that_is_not_held_still_moves(
        self, chords_text: str, text: str, index: int
    ) -> None:
        """When the chord is the first of its word or past it, pair_line should still move it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair(chords_text, text)

        # Assert
        (placed,) = [mark for mark in line.chords if mark.text == "D"]
        assert placed.index == index

    def test_a_bar_before_a_held_chord_stays_where_it_has_room(self) -> None:
        """When a bar has room before a chord that holds the word, pair_line should leave it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G     | D", "dolorisstt")

        # Assert
        assert [(mark.index, mark.text) for mark in line.chords] == [
            (0, "G"),
            (6, "|"),
            (8, "D"),
        ]

    def test_a_bar_with_no_room_before_a_held_chord_goes_with_it(self) -> None:
        """When a bar stands on the held chord's own letter, pair_line should go with the chord.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        xs = (0, 1, 2, 3, 4, 5, 8, 8, 8, 9)
        text = "G     | D"

        # Act
        line = hand_made(text, xs[: len(text) + 1], "dolorisstt")

        # Assert
        assert [(mark.index, mark.text) for mark in line.chords] == [
            (0, "G"),
            (8, "|"),
            (8, "D"),
        ]

    def test_a_cue_between_two_chords_of_a_word_is_not_a_chord(self) -> None:
        """When a cue stands between the chords of a word, pair_line should still hold the later.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("G  cue D", [BOLD] * 3 + [ITALIC] * 3 + [BOLD] * 2)
        (lyric,) = text_lines("dolorisstt")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert (7, "D") in [(mark.index, mark.text) for mark in line.chords]

    def test_a_lone_bar_stays_when_a_cue_is_in_the_way(self) -> None:
        """When the next mark is a cue on the next word, pair_line should leave the bar.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("  |   cue", [BOLD] * 6 + [BOLD_ITALIC] * 3)
        (lyric,) = text_lines("lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, NoteList(), "Verse 1, line 1")

        # Assert
        assert line.chords == (
            ChordMark(2, "|", annotation=True),
            ChordMark(6, "cue", annotation=True),
        )

    @pytest.mark.parametrize(
        ("chords_text", "text"),
        [(" G     D", "lorem dolor"), (" G", "lorem ipsum")],
    )
    def test_one_note_counts_the_chords_moved(self, chords_text: str, text: str) -> None:
        """When chords move on a line, pair_line should make one note that counts them.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines(f"{chords_text}\n{text}")
        count = len(chords_text.split())

        # Act
        pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        noun = "chords" if count > 1 else "chord"
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, f"Verse 1, line 1: {count} {noun} moved to the nearest syllable")
        ]

    def test_a_bar_that_moves_past_the_words_makes_no_bar_note(self) -> None:
        """When a bar ends up past the words, pair_line should not note a bar over the words.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line, lyric_line = text_lines("  |\nlorem")

        # Act
        pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert not any("bar line" in note.text for note in notes.all())

    @settings(max_examples=300, deadline=None)
    @given(
        words=st.lists(st.sampled_from(WORDS), min_size=1, max_size=4),
        marks=st.lists(
            st.tuples(st.sampled_from(("G", "Am", "D7", "|")), st.integers(0, 6)),
            min_size=1,
            max_size=5,
        ),
    )
    def test_every_line_it_makes_can_be_written(
        self, words: list[str], marks: list[tuple[str, int]]
    ) -> None:
        """When any chord line meets any lyric, pair_line should give a writable ordered line.

        A chord over a letter of a word that an earlier chord stands on never moves.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        lyric = " ".join(words)
        places = [index for index, char in enumerate(lyric) if char != " "]
        chord_text = ""
        stays: list[ChordMark] = []
        for name, gap in marks:
            chord_text += " " * (gap + (1 if chord_text else 0))
            column = len(chord_text)
            chord_text += name
            nearest = min([*places, len(lyric)], key=lambda i: (abs(i - column), i))
            if name != "|" and nearest < len(lyric):
                start, end = word_bounds(lyric, nearest)
                over_letter = any(char.isalnum() for char in lyric[nearest:end])
                held = any(start <= mark.index < end for mark in stays) and over_letter
                if corrected(lyric, nearest) is None or held:
                    stays.append(ChordMark(nearest, name))
        if not chord_text.strip():
            return

        # Act
        line = pair(chord_text, lyric)

        # Assert
        indexes = [mark.index for mark in line.chords]
        assert indexes == sorted(indexes)
        past = [index >= len(lyric) for index in indexes]
        assert past == sorted(past)
        assert all(mark in line.chords for mark in stays)
        assert write(Song(body=(line,)))


class TestSuperscriptInACue:
    """Tests of the note for a superscript in a cue, in pair_line and chord_only_line."""

    def test_a_superscript_in_a_chord_line_cue_is_noted_once(self) -> None:
        """When a chord-line cue holds a superscript, pair_line should note the line once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line = styled(
            "G     2nd time: 3rd",
            [BOLD] * 6
            + [BOLD_ITALIC, BOLD_ITALIC_SUPER, BOLD_ITALIC_SUPER]
            + [BOLD_ITALIC] * 7
            + [BOLD_ITALIC, BOLD_ITALIC_SUPER, BOLD_ITALIC_SUPER],
        )
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        pair_line(chord_line, lyric, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, SUPERSCRIPT_NOTE)
        ]

    def test_a_cue_with_no_superscript_gets_no_note(self) -> None:
        """When a chord-line cue has no superscript, pair_line should make no such note.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line = styled("G     2nd time:", [BOLD] * 6 + [BOLD_ITALIC] * 9)
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        pair_line(chord_line, lyric, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert not notes.all()

    def test_a_superscript_in_an_end_of_line_cue_is_noted(self) -> None:
        """When an end-of-line cue holds a superscript, pair_line should note the line.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        lyric = styled("Lorem 2nd", [PLAIN] * 6 + [ITALIC, ITALIC_SUPER, ITALIC_SUPER])

        # Act
        pair_line(None, lyric, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, SUPERSCRIPT_NOTE)
        ]

    def test_a_superscript_in_a_chord_is_not_a_cue_and_gets_no_note(self) -> None:
        """When a chord's 7 is a superscript, pair_line should make no note.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()
        chord_line = styled("A7", [BOLD, BOLD_SUPER])
        (lyric,) = text_lines("Lorem ipsum")

        # Act
        line = pair_line(chord_line, lyric, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "A7"),)
        assert not notes.all()

    def test_a_6_9_chord_is_named_69_and_noted_once(self) -> None:
        """When a chord line holds C6-9, chord_only_line should name it C69 and note it once.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        line = styled("C6-9 G C6-9", [BOLD] * 12)
        notes = NoteList()

        # Act
        result = chord_only_line(line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert result.tokens == ("C69", "G", "C69")
        assert [note.text for note in notes.all()] == ["Verse 1, line 1: 6-9 was written 69"]
        assert [note.kind for note in notes.all()] == [NoteKind.CHANGED]

    def test_a_69_chord_is_not_noted(self) -> None:
        """When a chord line holds C69, chord_only_line should name it C69 and note nothing.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        line = styled("C69 G", [BOLD] * 5)
        notes = NoteList()

        # Act
        result = chord_only_line(line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert result.tokens == ("C69", "G")
        assert notes.all() == ()

    def test_a_6_9_chord_over_words_is_noted(self) -> None:
        """When a chord line over words holds C6-9, pair_line should name it C69 and note it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line = styled("C6-9", [BOLD] * 4)
        lyric_line = styled("Lorem ipsum", [PLAIN] * 11, number=2)
        notes = NoteList()

        # Act
        line = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert line.chords == (ChordMark(0, "C69"),)
        assert [note.text for note in notes.all()] == ["Verse 1, line 1: 6-9 was written 69"]

    def test_a_superscript_in_a_chord_only_line_cue_is_noted(self) -> None:
        """When a chord-only line's cue holds a superscript, chord_only_line should note it.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        notes = NoteList()
        line = styled("G 2nd", [BOLD] * 2 + [BOLD_ITALIC, BOLD_ITALIC_SUPER, BOLD_ITALIC_SUPER])

        # Act
        chord_only_line(line, LETTERS, notes, "Verse 1, line 1")

        # Assert
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, SUPERSCRIPT_NOTE)
        ]


class TestChordOnlyLine:
    """Tests of :func:`songsheets.importers.marks.chord_only_line`."""

    def test_chords_bars_and_cues(self) -> None:
        """When a chord line has no lyric, chord_only_line should make one chord-only line.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("1   4 | 5   x2")

        # Act
        result = chord_only_line(line, NUMBERS_IN_G, NoteList(), "line 1")

        # Assert
        assert result == Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "C", "|", "D", "*x2"))

    def test_a_cue_on_a_chord_only_line_with_brackets_is_noted_once(self) -> None:
        """When a chord-only line's cue holds brackets, chord_only_line should change and note.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        notes = NoteList()
        line = styled("G [one] [two]", [BOLD] * 2 + [BOLD_ITALIC] * 11)

        # Act
        result = chord_only_line(line, LETTERS, notes, "line 9")

        # Assert
        assert result.tokens == ("G", "*(one) (two)")
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, "line 9: brackets or braces were changed to parentheses")
        ]

    def test_an_unreadable_item_is_named_by_place_not_by_word(self) -> None:
        """When a chord-only line holds a non-chord word, chord_only_line should name its place.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("G C Lorem")

        # Act & Assert
        with pytest.raises(SongImportError) as caught:
            chord_only_line(line, LETTERS, NoteList(), "line 1")
        assert str(caught.value) == "line 1: the 3rd item on the chord line is not a chord"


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
        result = note_text(line, NUMBERS_IN_G, NoteList(), "line 1")

        # Assert
        assert result == "intro: [G] [C] [D] x2"

    def test_a_6_9_chord_is_written_69_and_noted_once(self) -> None:
        """When a note holds two C6-9 chords, note_text should write C69 and note the line once.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "intro:  C6-9 G C6-9"
        line = styled(text, [BOLD_ITALIC] * 8 + [BOLD] * 11)
        notes = NoteList()

        # Act
        result = note_text(line, LETTERS, notes, "line 1")

        # Assert
        assert result == "intro: [C69] [G] [C69]"
        assert [note.text for note in notes.all()] == ["line 1: 6-9 was written 69"]

    def test_italic_words_are_kept(self) -> None:
        """When a note is all italic, note_text should keep its words, spaces collapsed.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        text = "instrumental:  lorem, Chorus"
        line = styled(text, [BOLD_ITALIC] * 13 + [Style(italic=True)] * 15)

        # Act
        result = note_text(line, LETTERS, NoteList(), "line 1")

        # Assert
        assert result == "instrumental: lorem, Chorus"

    def test_a_bold_word_that_is_no_chord_of_the_charts_spelling_is_kept_as_a_word(self) -> None:
        """When a bold word is only a chord in the other spelling, note_text should keep it a word.

        Function under test: :func:`songsheets.importers.marks.note_text`
        """
        # Arrange
        letters = styled("A 2 lorem", [BOLD] * 9)
        numbers = styled("A 2 lorem", [BOLD] * 9)

        # Act
        in_letters = note_text(letters, LETTERS, NoteList(), "line 1")
        in_numbers = note_text(numbers, NUMBERS_IN_G, NoteList(), "line 1")

        # Assert
        assert in_letters == "[A] 2 lorem"
        assert in_numbers == "A [A] lorem"


class TestChordWord:
    """Tests of :func:`songsheets.importers.marks.chord_word`."""

    @pytest.mark.parametrize(
        ("word", "expected"),
        [
            ("5^7", "57"),
            ("6^7/#1", "67/#1"),
            ("G...", "G"),
            ("G" + ELLIPSIS, "G"),
            ("^7", "^7"),
            ("lorem", "lorem"),
            ("^one", "^one"),
            ("lorem...", "lorem..."),
        ],
    )
    def test_when_given_a_word_should_drop_a_caret_or_dots_only_from_a_chord(
        self, word: str, expected: str
    ) -> None:
        """When given a word, chord_word should drop a ^ and dots only when a chord is left.

        Function under test: :func:`songsheets.importers.marks.chord_word`
        """
        assert chord_word(word) == expected

    @pytest.mark.parametrize("word", ["5^7", "6^7/#1", "G...", "G" + ELLIPSIS])
    def test_when_a_word_reads_as_a_chord_should_be_a_chord_and_a_chord_line_word(
        self, word: str
    ) -> None:
        """When chord_word turns a word into a chord, is_chord and is_chord_line_word accept it.

        Function under test: :func:`songsheets.importers.marks.chord_word`
        """
        assert is_chord(word)
        assert is_chord_line_word(word)

    def test_when_given_a_numbers_chord_with_a_caret_should_name_it_without_the_caret(self) -> None:
        """When a chord is written 5^7, Spelling.name should give the letter chord of 57.

        Function under test: :func:`songsheets.importers.marks.Spelling.name`
        """
        assert NUMBERS_IN_G.name("5^7", 1, 1) == NUMBERS_IN_G.name("57", 1, 1)
        assert NUMBERS_IN_G.reads("5^7")

    def test_when_given_a_chord_with_dots_should_name_it_without_the_dots(self) -> None:
        """When a chord is written G..., Spelling.name should give G.

        Function under test: :func:`songsheets.importers.marks.Spelling.name`
        """
        assert LETTERS.name("G...", 1, 1) == "G"

    def test_when_an_italic_word_starts_with_a_caret_should_stay_a_cue(self) -> None:
        """When an italic ^one beat stands on a chord line, chord_tokens should keep it a cue.

        Function under test: :func:`songsheets.importers.marks.chord_tokens`
        """
        # Arrange
        line = styled("G  ^one beat", [BOLD] * 3 + [ITALIC] * 9)

        # Act
        tokens = chord_tokens(line)

        # Assert
        assert [(t.text, t.kind) for t in tokens] == [("G", "chord"), ("^one beat", "cue")]

    def test_when_chord_tokens_read_dotted_and_caret_chords_should_give_the_chord_text(
        self,
    ) -> None:
        """When a chord line holds G... and 5^7, chord_tokens should give G and 57.

        Function under test: :func:`songsheets.importers.marks.chord_tokens`
        """
        # Arrange
        (line,) = text_lines("G...   5^7")

        # Act
        tokens = chord_tokens(line)

        # Assert
        assert [(t.text, t.start, t.kind) for t in tokens] == [
            ("G", 0, "chord"),
            ("57", 7, "chord"),
        ]


class TestTrailingDotsNote:
    """Tests of the note on dots left out of a chord line (:func:`pair_line`, chord-only)."""

    def test_when_two_chords_have_dots_should_note_the_line_once(self) -> None:
        """When a chord line has two chords with dots, pair_line should note it once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        chord_line, lyric_line = text_lines("G...   C...\nlorem ipsum")
        notes = NoteList()

        # Act
        result = pair_line(chord_line, lyric_line, LETTERS, notes, "Verse 1, line 2")

        # Assert
        assert [mark.text for mark in result.chords] == ["G", "C"]
        assert [note.text for note in notes.all()] == [
            "Verse 1, line 2: trailing dots were left out"
        ]

    def test_when_a_chord_only_line_has_dots_should_note_it(self) -> None:
        """When a chord-only line has a dotted chord, chord_only_line should note it.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("G   C...")
        notes = NoteList()

        # Act
        result = chord_only_line(line, LETTERS, notes, "line 1")

        # Assert
        assert result == Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "C"))
        assert [note.text for note in notes.all()] == ["line 1: trailing dots were left out"]

    def test_when_a_chord_line_has_no_dots_should_note_nothing(self) -> None:
        """When no chord has dots, chord_only_line should add no note.

        Function under test: :func:`songsheets.importers.marks.chord_only_line`
        """
        # Arrange
        (line,) = text_lines("G   C")
        notes = NoteList()

        # Act
        chord_only_line(line, LETTERS, notes, "line 1")

        # Assert
        assert notes.all() == ()


def drawn_chords(*chords: tuple[str, int]) -> SourceLine:
    """Return a chord line whose chords start at the given x (millipoints), each 500 wide."""
    text = " ".join(name for name, _ in chords)
    xs: list[int] = []
    for position, (name, x) in enumerate(chords):
        xs += [
            x,
            *([x + 400] * (len(name) - 1)),
            x + 450 if position + 1 < len(chords) else x + 500,
        ]
    return SourceLine(
        number=1,
        text=text,
        xs=tuple(xs),
        styles=(BOLD,) * len(text),
        space=1000,
        allowance=800,
    )


class TestPairLineChordsAreWide:
    """Tests of :func:`songsheets.importers.marks.pair_line` for a chord drawn near a word's end.

    Each letter of the lyric is 1000 wide, so the last letter of ``lorem`` is drawn from 4000.
    """

    @staticmethod
    def placed(
        lyric_text: str, *chords: tuple[str, int], notes: NoteList | None = None
    ) -> list[tuple[int, str]]:
        """Return (index, name) of every mark pair_line makes."""
        line = pair_line(
            drawn_chords(*chords),
            measured(lyric_text),
            LETTERS,
            notes if notes is not None else NoteList(),
            "Verse 1, line 1",
        )
        return [(mark.index, mark.text) for mark in line.chords]

    @pytest.mark.parametrize(
        ("lyric_text", "chords", "expected"),
        [
            *[
                ("lorem ipsum", (("G", 0), ("D/F#", 4000 + share)), [(0, "G"), (6, "D/F#")])
                for share in (0, 310, 390, 450, 470, 500, 560, 700)
            ],
            (
                "lorem ipsum",
                (("G", 0), ("D/F#", 4700), ("A", 6000)),
                [(0, "G"), (4, "D/F#"), (6, "A")],
            ),
            ("lorem ipsum", (("G", 6000), ("D/F#", 10450)), [(6, "G"), (10, "D/F#")]),
            ("dolorisstt", (("G", 0), ("D/F#", 7000)), [(0, "G"), (7, "D/F#")]),
            ("lorem, ipsum", (("G", 0), ("D/F#", 4450)), [(0, "G"), (4, "D/F#")]),
            ("lorem \u2014 ipsum", (("G", 0), ("D/F#", 4450)), [(0, "G"), (4, "D/F#")]),
            ("lorem (ipsum", (("G", 0), ("D/F#", 4450)), [(0, "G"), (7, "D/F#")]),
        ],
        ids=[
            *[
                f"slash at {share / 1000:.2f} goes to the next word"
                for share in (0, 310, 390, 450, 470, 500, 560, 700)
            ],
            "slash with the next word taken stays",
            "slash at the end of the line stays",
            "slash over an earlier letter stays",
            "slash with a comma after the word stays",
            "slash with a dash after the word stays",
            "slash before an opening parenthesis goes to the next word",
        ],
    )
    def test_a_slash_chord_near_the_end_of_a_word_may_be_the_next_words(
        self, lyric_text: str, chords: tuple[tuple[str, int], ...], expected: list[tuple[int, str]]
    ) -> None:
        """When a later slash chord is on a last letter, it goes to a free next word with no breath.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed(lyric_text, *chords)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("x", "index", "noted"),
        [(3500, 3, False), (4000, 4, False), (4340, 4, False), (4410, 4, True), (4620, 4, True)],
        ids=["-0.5", "0.0", "0.34", "0.41", "0.62"],
    )
    def test_a_later_plain_chord_stays_and_is_noted_from_0_4_on(
        self, x: int, index: int, noted: bool
    ) -> None:
        """When a later plain chord is drawn on a last letter, it stays, noted from 0.4 of it on.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()

        # Act
        found = self.placed("lorem ipsum", ("G", 0), ("D", x), notes=notes)

        # Assert
        assert found == [(0, "G"), (index, "D")]
        assert [(note.kind, note.text) for note in notes.all()] == (
            [
                (
                    NoteKind.GUESSED,
                    "Verse 1, line 1: a chord drawn at the end of a word was left there; "
                    "it may belong to the next word",
                )
            ]
            if noted
            else []
        )

    def test_a_plain_chord_before_a_comma_stays_with_no_note(self) -> None:
        """When a later plain chord is at the end of a word that a comma follows, it is not noted.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()

        # Act
        found = self.placed("lorem, ipsum", ("G", 0), ("D", 4450), notes=notes)

        # Assert
        assert found == [(0, "G"), (4, "D")]
        assert not notes.all()

    def test_several_plain_chords_at_the_end_of_words_are_noted_once(self) -> None:
        """When two later chords sit at the end of words, pair_line should note the line once.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()

        # Act
        self.placed(
            "lorem ipsum dolor sit",
            ("G", 0),
            ("D", 4500),
            ("A", 12000),
            ("E", 16500),
            notes=notes,
        )

        # Assert
        assert [note.text for note in notes.all()] == [
            "Verse 1, line 1: chords drawn at the end of a word were left there; "
            "they may belong to the next word"
        ]

    def test_a_slash_chord_in_a_text_file_goes_to_the_next_word(self) -> None:
        """When a text file's slash chord is on a last letter, pair_line should move it on.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("G   D/F#", "lorem ipsum")

        # Assert
        assert line.chords == (ChordMark(0, "G"), ChordMark(6, "D/F#"))

    @pytest.mark.parametrize(
        ("word", "expected"),
        [
            ("D/F#", True),
            ("4/2", True),
            ("6/#1", True),
            ("D", False),
            ("6/9", False),
        ],
    )
    def test_a_bass_note_after_a_slash_makes_a_slash_chord(self, word: str, expected: bool) -> None:
        """When given a chord name, _has_bass should say whether it has a bass note.

        Function under test: :func:`songsheets.importers.marks._has_bass`
        """
        assert _has_bass(word) is expected

    def test_a_held_chord_nearer_the_comma_stands_over_the_last_letter(self) -> None:
        """When a held chord is drawn over a last letter nearer the comma, it should stay on it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed("lorem, ipsum", ("G", 0), ("D", 4800))

        # Assert
        assert found == [(0, "G"), (4, "D")]

    def test_a_held_chord_starting_at_the_commas_left_edge_follows_the_present_rule(self) -> None:
        """When a held chord starts at the comma's own left edge, it should move on as before.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed("lorem, ipsum", ("G", 0), ("D", 5000))

        # Assert
        assert found == [(0, "G"), (7, "D")]

    def test_a_plain_chord_whose_next_word_has_a_chord_gets_no_note(self) -> None:
        """When the next word has a chord of its own, a later plain chord is left with no note.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()

        # Act
        found = self.placed("lorem ipsum", ("G", 0), ("D", 4450), ("A", 6000), notes=notes)

        # Assert
        assert found == [(0, "G"), (4, "D"), (6, "A")]
        assert not notes.all()

    def test_a_slash_move_is_counted_among_the_chords_moved(self) -> None:
        """When a slash chord goes to the next word, the line's note should count it.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        notes = NoteList()

        # Act
        self.placed("lorem ipsum", ("G", 0), ("D/F#", 4450), notes=notes)

        # Assert
        assert [(note.kind, note.text) for note in notes.all()] == [
            (NoteKind.CHANGED, "Verse 1, line 1: 1 chord moved to the nearest syllable")
        ]

    def test_a_slash_chord_stays_when_a_cue_stands_on_the_next_words_first_letter(self) -> None:
        """When a cue stands where a slash chord would go, pair_line should leave the chord.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange
        text = "G D/F# cue"
        xs = (0, 450, 4400, 4500, 4600, 4700, 4900, 6000, 6300, 6600, 6900)
        chord_line = SourceLine(
            number=1,
            text=text,
            xs=xs,
            styles=(BOLD,) * 6 + (BOLD,) + (ITALIC,) * 3,
            space=1000,
            allowance=800,
        )

        # Act
        line = pair_line(
            chord_line, measured("lorem ipsum"), LETTERS, NoteList(), "Verse 1, line 1"
        )

        # Assert
        assert [(mark.index, mark.text) for mark in line.chords] == [
            (0, "G"),
            (4, "D/F#"),
            (6, "cue"),
        ]

    @pytest.mark.parametrize(
        ("lyric_text", "x"), [("holy dolor", 3450), ("magna dolor", 4450)], ids=["holy", "magna"]
    )
    def test_a_slash_chord_on_a_place_where_a_syllable_can_start_never_moves(
        self, lyric_text: str, x: int
    ) -> None:
        """When the last letter can start a syllable, a slash chord over it should stay.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed(lyric_text, ("G", 0), ("D/F#", x))

        # Assert
        assert found == [(0, "G"), (int(x / 1000), "D/F#")]

    @pytest.mark.parametrize(
        ("lyric_text", "x", "expected"),
        [
            ("the lorem", 2500, 4),
            ("the lorem", 2000, 0),
            ("the lorem", 1000, 0),
            ("the, lorem", 2500, 0),
            ("lorem the", 8500, 6),
        ],
        ids=[
            "nearer the next word",
            "a tie goes to its own word",
            "nearer its own start",
            "punctuation between the words",
            "no next word",
        ],
    )
    def test_the_first_chord_before_a_words_first_vowel_goes_to_the_nearer_word_start(
        self, lyric_text: str, x: int, expected: int
    ) -> None:
        """When a first chord is before a word's first vowel, it goes to the nearer word start.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed(lyric_text, ("D", x))

        # Assert
        assert found == [(expected, "D")]

    def test_the_first_chord_before_a_first_vowel_stays_off_a_next_word_that_has_a_chord(
        self,
    ) -> None:
        """When the next word has a chord, a first chord before a first vowel keeps its own word.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        found = self.placed("the lorem", ("D", 2500), ("A", 4000))

        # Assert
        assert found == [(0, "D"), (4, "A")]

    def test_in_a_text_file_distance_is_counted_in_characters(self) -> None:
        """When a text file's chord is nearer the next word, pair_line should put it there.

        Function under test: :func:`songsheets.importers.marks.pair_line`
        """
        # Arrange & Act
        line = pair("   D", "brrr lorem")

        # Assert
        assert line.chords == (ChordMark(5, "D"),)

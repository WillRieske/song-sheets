"""Unit tests for :mod:`songsheets.chords`."""

from __future__ import annotations

import dataclasses

import pytest
from hypothesis import given
from hypothesis import strategies as st

from songsheets.chords import (
    KEYS,
    LETTERS,
    NO_CHORD,
    QUALITIES,
    Chord,
    ChordError,
    Piece,
    Role,
    _is_set_apart,
    check_key,
    format_chord,
    key_pitch,
    parse_letters,
    parse_numbers,
    piece_look,
    read_chord,
    to_letters,
    to_numbers,
    transpose,
    typeset,
)
from songsheets.profile import LARGE_PRINT_CHORDS, REGULAR_CHORDS

FLAT_SIGN = chr(0x266D)
SHARP_SIGN = chr(0x266F)
DEGREE_SIGN = chr(0xB0)
NOTE_NAMES = tuple(letter + accidental for letter in LETTERS for accidental in ("", "#", "b"))
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
NEW_QUALITIES = (
    "5",
    "69",
    "6#4",
    "add2",
    "add4",
    "add11",
    "madd9",
    "m13",
    "maj13",
    "7b9",
    "7#9",
    "9sus4",
)


def _pitch(note: str) -> int:
    """Return the semitones above C of a letter note such as ``C#``, worked out independently."""
    return (NATURAL[note[0]] + {"": 0, "#": 1, "b": -1}[note[1:]]) % 12


def _spellable(note: str, key: str) -> bool:
    """Whether ``note`` is at most one sharp or flat from its letter's scale note in ``key``."""
    step = (LETTERS.index(note[0]) - LETTERS.index(key[0])) % 7
    return (_pitch(note) - _pitch(key) - MAJOR_STEPS[step]) % 12 in (0, 1, 11)


SPELLABLE_PAIRS = [(key, note) for key in KEYS for note in NOTE_NAMES if _spellable(note, key)]


@st.composite
def _letter_chords_in_a_key(draw: st.DrawFn) -> tuple[Chord, str]:
    """Draw a key and a letter chord whose root and bass that key can number."""
    key = draw(st.sampled_from(KEYS))
    notes = [note for note in NOTE_NAMES if _spellable(note, key)]
    root = draw(st.sampled_from(notes))
    quality = draw(st.sampled_from(QUALITIES))
    bass = draw(st.none() | st.sampled_from(notes))
    return Chord(root, quality, bass), key


class TestChord:
    """Tests for :class:`songsheets.chords.Chord`."""

    @pytest.mark.parametrize(
        ("root", "quality", "bass", "message"),
        [
            ("H", "", None, "'H' is not a chord root"),
            ("", "", None, "'' is not a chord root"),
            ("C", "xyz", None, "'xyz' is not a chord quality"),
            ("C", "", "3", "'3' is not a bass for the root 'C'"),
            ("6", "", "E", "'E' is not a bass for the root '6'"),
            ("8", "", None, "'8' is not a chord root"),
            ("N.C.", "m", None, "N.C. takes no quality or bass"),
            ("N.C.", "", "C", "N.C. takes no quality or bass"),
        ],
    )
    def test_rejects_parts_no_chord_name_gives(
        self, root: str, quality: str, bass: str | None, message: str
    ) -> None:
        """When a part is not a root, quality or matching bass, Chord should raise ChordError.

        Function under test: :class:`songsheets.chords.Chord`
        """
        # Arrange
        # (the parts to build the chord from come from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            Chord(root, quality, bass)

        # Assert
        assert message in str(caught.value)

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [(Chord("A", "7", "C#"), False), (Chord("b7", "add9"), True), (NO_CHORD, False)],
    )
    def test_tells_numbers_from_letters(self, chord: Chord, expected: bool) -> None:
        """When asked, Chord.is_numbers should say whether the chord is written in numbers.

        Function under test: :meth:`songsheets.chords.Chord.is_numbers`
        """
        # Arrange
        # (the chord comes from the parametrize table)

        # Act
        result = chord.is_numbers

        # Assert
        assert result is expected

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [(NO_CHORD, True), (Chord("A", "7", "C#"), False), (Chord("6", "m"), False)],
    )
    def test_tells_no_chord_from_a_chord(self, chord: Chord, expected: bool) -> None:
        """When asked, Chord.is_no_chord should say whether the chord is N.C.

        Function under test: :meth:`songsheets.chords.Chord.is_no_chord`
        """
        # Arrange
        # (the chord comes from the parametrize table)

        # Act
        result = chord.is_no_chord

        # Assert
        assert result is expected

    def test_chord_is_immutable(self) -> None:
        """When a field of a chord is assigned, Chord should raise.

        Function under test: :class:`songsheets.chords.Chord`
        """
        # Arrange
        chord = Chord("A", "7", "C#")

        # Act & Assert
        with pytest.raises(dataclasses.FrozenInstanceError, match="root"):
            chord.root = "B"  # type: ignore[misc]


class TestParseLetters:
    """Tests for :func:`songsheets.chords.parse_letters`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("C", Chord("C")),
            ("A7/C#", Chord("A", "7", "C#")),
            ("Bbmaj7", Chord("Bb", "maj7")),
            ("F#m7", Chord("F#", "m7")),
            ("B" + FLAT_SIGN, Chord("Bb")),
            ("Dsus4", Chord("D", "sus4")),
            ("Dsus", Chord("D", "sus")),
            ("Asus", Chord("A", "sus")),
            ("C7/E", Chord("C", "7", "E")),
            ("Em7b5", Chord("E", "m7b5")),
            ("Bm7b5", Chord("B", "m7b5")),
            ("Cadd9", Chord("C", "add9")),
            ("Cmaj9", Chord("C", "maj9")),
            ("A2", Chord("A", "2")),
            ("Bbsus2", Chord("Bb", "sus2")),
            ("E7sus4", Chord("E", "7sus4")),
            ("Cdim", Chord("C", "dim")),
            ("Caug", Chord("C", "aug")),
            ("Fm6", Chord("F", "m6")),
            ("Am2", Chord("A", "m2")),
            ("C13", Chord("C", "13")),
            ("Cb", Chord("Cb")),
            ("E#", Chord("E#")),
            ("F" + SHARP_SIGN + "m7", Chord("F#", "m7")),
            ("A/C" + SHARP_SIGN, Chord("A", "", "C#")),
            ("C69", Chord("C", "69")),
            ("C6-9", Chord("C", "69")),
            ("F6#4", Chord("F", "6#4")),
            ("D6#4", Chord("D", "6#4")),
            ("Cmadd9", Chord("C", "madd9")),
            ("Cadd2", Chord("C", "add2")),
            ("Cadd4", Chord("C", "add4")),
            ("Cadd11", Chord("C", "add11")),
            ("Cm13", Chord("C", "m13")),
            ("Cmaj13", Chord("C", "maj13")),
            ("C7b9", Chord("C", "7b9")),
            ("C7#9", Chord("C", "7#9")),
            ("C9sus4", Chord("C", "9sus4")),
            ("C5", Chord("C", "5")),
        ],
    )
    def test_reads_root_quality_and_bass(self, name: str, expected: Chord) -> None:
        """When given a supported letter chord, parse_letters should split it into its parts.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        result = parse_letters(name)

        # Assert
        assert result == expected

    def test_rejects_a_slash_before_the_nine(self) -> None:
        """When the name is C6/9, parse_letters should raise, as the 9 is no bass note.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        name = "C6/9"

        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)

    def test_reads_no_chord(self) -> None:
        """When given N.C., parse_letters should return the no-chord value.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        name = "N.C."

        # Act
        result = parse_letters(name)

        # Assert
        assert result == NO_CHORD

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("C" + DEGREE_SIGN, "Cdim"),
            ("C" + DEGREE_SIGN + "7", "Cdim7"),
            ("Co", "Cdim"),
            ("Co7", "Cdim7"),
            ("C+", "Caug"),
        ],
    )
    def test_normalizes_other_ways_of_writing_a_quality(self, name: str, expected: str) -> None:
        """When given a degree sign, o or +, parse_letters should store dim, dim7 or aug.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        result = format_chord(parse_letters(name))

        # Assert
        assert result == expected

    @pytest.mark.parametrize("name", ["CM", "C#M"])
    def test_rejects_a_capital_m_alone(self, name: str) -> None:
        """When the quality is a capital M alone, parse_letters should reject the chord.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)
        assert "capital M" in str(caught.value)

    @pytest.mark.parametrize(("name", "hint"), [("CM7", "write maj7"), ("C#M9", "write maj9")])
    def test_hints_maj_for_a_capital_m_before_a_number(self, name: str, hint: str) -> None:
        """When the quality is a capital M and a number, parse_letters should say to write maj.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)
        assert hint in str(caught.value)

    @pytest.mark.parametrize("name", ["H", "", "A/", "Cxyz", "CM7", "A/H", "6m", "C/E/G"])
    def test_rejects_a_name_that_is_not_a_letter_chord(self, name: str) -> None:
        """When the name is not a supported letter chord, parse_letters should name it.

        Function under test: :func:`songsheets.chords.parse_letters`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            parse_letters(name)

        # Assert
        assert repr(name) in str(caught.value)


class TestParseNumbers:
    """Tests for :func:`songsheets.chords.parse_numbers`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("1", Chord("1")),
            ("6m7", Chord("6", "m7")),
            ("1/3", Chord("1", "", "3")),
            ("2/#4", Chord("2", "", "#4")),
            ("b7add9", Chord("b7", "add9")),
            (FLAT_SIGN + "7add9", Chord("b7", "add9")),
            ("5/" + FLAT_SIGN + "7", Chord("5", "", "b7")),
            ("#4m7b5", Chord("#4", "m7b5")),
            ("5sus4", Chord("5", "sus4")),
            ("111", Chord("1", "11")),
            ("1" + DEGREE_SIGN, Chord("1", "dim")),
            (SHARP_SIGN + "4m7b5", Chord("#4", "m7b5")),
            ("15", Chord("1", "5")),
            ("b77b9", Chord("b7", "7b9")),
            ("169", Chord("1", "69")),
            ("16-9", Chord("1", "69")),
            ("46#4", Chord("4", "6#4")),
        ],
    )
    def test_reads_root_quality_and_bass(self, name: str, expected: Chord) -> None:
        """When given a supported numbers chord, parse_numbers should split it into its parts.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        result = parse_numbers(name)

        # Assert
        assert result == expected

    def test_reads_no_chord(self) -> None:
        """When given N.C., parse_numbers should return the no-chord value.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        # Arrange
        name = "N.C."

        # Act
        result = parse_numbers(name)

        # Assert
        assert result == NO_CHORD

    @pytest.mark.parametrize("name", ["8", "0", "6M", "C", "1/8", "#", "x1"])
    def test_rejects_a_name_that_is_not_a_numbers_chord(self, name: str) -> None:
        """When the name is not a supported numbers chord, parse_numbers should name it.

        Function under test: :func:`songsheets.chords.parse_numbers`
        """
        # Arrange
        # (the name comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            parse_numbers(name)

        # Assert
        assert repr(name) in str(caught.value)


class TestReadChord:
    """Tests for :func:`songsheets.chords.read_chord`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Am7", parse_letters("Am7")),
            ("C6-9", parse_letters("C69")),
            ("6m7", parse_numbers("6m7")),
            ("16-9", parse_numbers("169")),
            ("N.C.", NO_CHORD),
            ("A", parse_letters("A")),
        ],
    )
    def test_reads_letters_first_then_numbers(self, text: str, expected: Chord) -> None:
        """When text is a chord in either spelling, read_chord should return that chord.

        Function under test: :func:`songsheets.chords.read_chord`
        """
        # Arrange
        # (the parametrized text)

        # Act
        chord = read_chord(text)

        # Assert
        assert chord == expected

    @pytest.mark.parametrize("text", ["", "Hello", "G(hold)", "x2", "|"])
    def test_gives_none_for_text_that_is_no_chord(self, text: str) -> None:
        """When text is no chord in either spelling, read_chord should return None.

        Function under test: :func:`songsheets.chords.read_chord`
        """
        # Arrange
        # (the parametrized text)

        # Act
        chord = read_chord(text)

        # Assert
        assert chord is None


class TestFormatChord:
    """Tests for :func:`songsheets.chords.format_chord`."""

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            (Chord("A", "7", "C#"), "A7/C#"),
            (Chord("6", "m7"), "6m7"),
            (Chord("b7", "add9"), "b7add9"),
            (Chord("2", "", "#4"), "2/#4"),
            (NO_CHORD, "N.C."),
        ],
    )
    def test_writes_the_plain_name(self, chord: Chord, expected: str) -> None:
        """When given a chord, format_chord should write its one-line ChordPro name.

        Function under test: :func:`songsheets.chords.format_chord`
        """
        # Arrange
        # (the chord comes from the parametrize table)

        # Act
        result = format_chord(chord)

        # Assert
        assert result == expected

    def test_writes_a_6_9_chord_as_69(self) -> None:
        """When a chord was read as C6-9, format_chord should write it as C69.

        Function under test: :func:`songsheets.chords.format_chord`
        """
        # Arrange
        chord = parse_letters("C6-9")

        # Act
        result = format_chord(chord)

        # Assert
        assert result == "C69"

    @given(_letter_chords_in_a_key())
    def test_reads_back_as_the_same_chord(self, chord_and_key: tuple[Chord, str]) -> None:
        """When a written chord is read again, format_chord should have kept every part.

        Function under test: :func:`songsheets.chords.format_chord`
        """
        # Arrange
        chord, key = chord_and_key
        numbers = to_numbers(chord, key)

        # Act
        letters_name = format_chord(chord)
        numbers_name = format_chord(numbers)

        # Assert
        assert parse_letters(letters_name) == chord
        assert parse_numbers(numbers_name) == numbers


class TestCheckKey:
    """Tests for :func:`songsheets.chords.check_key`."""

    @pytest.mark.parametrize("key", KEYS)
    def test_accepts_every_major_key(self, key: str) -> None:
        """When given one of the 13 accepted major key names, check_key should return it unchanged.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Arrange
        # (the key comes from the parametrize table)

        # Act
        result = check_key(key)

        # Assert
        assert result == key

    @pytest.mark.parametrize(
        ("key", "major"),
        [
            ("Bm", "D"),
            ("F#m", "A"),
            ("Bbm", "Db"),
            ("Em", "G"),
            ("D#m", "F#"),
            ("Ebm", "Gb"),
            ("A#m", "Db"),
            ("Abm", "B"),
        ],
    )
    def test_rejects_a_minor_key_naming_its_relative_major(self, key: str, major: str) -> None:
        """When given a minor key, check_key should name the relative major to write instead.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Arrange
        # (the key comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            check_key(key)

        # Assert
        assert repr(key) in str(caught.value)
        assert f"relative major {major} instead" in str(caught.value)

    @pytest.mark.parametrize(
        ("key", "spelled"),
        [("C#", "Db"), ("D#", "Eb"), ("G#", "Ab"), ("A#", "Bb"), ("Cb", "B"), ("E#", "F")],
    )
    def test_rejects_a_major_key_spelled_another_way_naming_the_spelling(
        self, key: str, spelled: str
    ) -> None:
        """When given a key whose pitch is in KEYS under another spelling, check_key says which.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Arrange
        # (the key comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            check_key(key)

        # Assert
        assert repr(key) in str(caught.value)
        assert f"is spelled {spelled} here" in str(caught.value)

    @pytest.mark.parametrize("key", ["H", "", "c", "Hm", "D/F#"])
    def test_rejects_a_name_that_is_not_a_key(self, key: str) -> None:
        """When given a name that is not an accepted key, check_key should name it.

        Function under test: :func:`songsheets.chords.check_key`
        """
        # Arrange
        # (the key comes from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            check_key(key)

        # Assert
        assert repr(key) in str(caught.value)
        assert "not a major key" in str(caught.value)


class TestKeyPitch:
    """Tests for :func:`songsheets.chords.key_pitch`."""

    @pytest.mark.parametrize(
        ("key", "expected"),
        [
            pytest.param("C", 0, id="C"),
            pytest.param("Db", 1, id="Db"),
            pytest.param("D", 2, id="D"),
            pytest.param("Eb", 3, id="Eb"),
            pytest.param("E", 4, id="E"),
            pytest.param("F", 5, id="F"),
            pytest.param("F#", 6, id="F#"),
            pytest.param("Gb", 6, id="Gb, the same pitch as F#"),
            pytest.param("G", 7, id="G"),
            pytest.param("Ab", 8, id="Ab"),
            pytest.param("A", 9, id="A"),
            pytest.param("Bb", 10, id="Bb"),
            pytest.param("B", 11, id="B"),
        ],
    )
    def test_gives_the_half_steps_above_c(self, key: str, expected: int) -> None:
        """When given an accepted key, key_pitch should give its half steps above C.

        Function under test: :func:`songsheets.chords.key_pitch`
        """
        # Arrange & Act
        pitch = key_pitch(key)

        # Assert
        assert pitch == expected

    @pytest.mark.parametrize("key", ["Am", "C#", "H", ""])
    def test_refuses_what_is_not_a_key(self, key: str) -> None:
        """When given something that is not one of the keys, key_pitch should raise ChordError.

        Function under test: :func:`songsheets.chords.key_pitch`
        """
        # Arrange & Act & Assert
        with pytest.raises(ChordError):
            key_pitch(key)


class TestToNumbers:
    """Tests for :func:`songsheets.chords.to_numbers`."""

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            ("C#m", "E", Chord("6", "m")),
            ("A/C#", "D", Chord("5", "", "7")),
            ("A#", "D", Chord("#5")),
            ("Bb", "D", Chord("b6")),
            ("A7/C#", "C", Chord("6", "7", "#1")),
            ("Bm", "D", Chord("6", "m")),
            ("Em7b5", "C", Chord("3", "m7b5")),
            ("Bdim", "C", Chord("7", "dim")),
            ("Caug", "C", Chord("1", "aug")),
            ("F6", "C", Chord("4", "6")),
            ("Dsus", "F", Chord("6", "sus")),
            ("Am7", "F", Chord("3", "m7")),
            ("C9", "C", Chord("1", "9")),
            ("C11", "C", Chord("1", "11")),
            ("C13", "C", Chord("1", "13")),
            ("Cmaj9", "C", Chord("1", "maj9")),
            ("C#", "C", Chord("#1")),
            ("Db", "C", Chord("b2")),
            ("F", "D", Chord("b3")),
            ("Cb", "Gb", Chord("4")),
            ("E#", "F#", Chord("7")),
            ("Gm7", "Bb", Chord("6", "m7")),
            ("Ab/C", "Eb", Chord("4", "", "6")),
        ],
    )
    def test_numbers_from_the_written_spelling(self, name: str, key: str, expected: Chord) -> None:
        """When given a letter chord and key, to_numbers should keep the written spelling.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        result = to_numbers(chord, key)

        # Assert
        assert result == expected

    def test_keeps_no_chord(self) -> None:
        """When given N.C., to_numbers should return it unchanged.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        key = "G"

        # Act
        result = to_numbers(NO_CHORD, key)

        # Assert
        assert result == NO_CHORD

    @pytest.mark.parametrize("key", KEYS)
    @pytest.mark.parametrize("pitch", range(12))
    def test_numbers_every_pitch_in_some_spelling(self, key: str, pitch: int) -> None:
        """When a pitch is spelled every way, to_numbers should accept at least one spelling.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        spellings = [note for note in NOTE_NAMES if _pitch(note) == pitch]
        numbered = []

        # Act
        for note in spellings:
            try:
                numbered.append(to_numbers(Chord(note), key))
            except ChordError:
                continue

        # Assert
        assert numbered

    @pytest.mark.parametrize(("name", "key"), [("D#", "Gb"), ("Fb", "D"), ("B#", "Gb")])
    def test_rejects_a_note_that_needs_a_double_accidental(self, name: str, key: str) -> None:
        """When a note is two half steps from its scale note, to_numbers should name it.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        with pytest.raises(ChordError) as caught:
            to_numbers(chord, key)

        # Assert
        assert f"{name} in {key}" in str(caught.value)

    def test_rejects_a_numbers_chord(self) -> None:
        """When the chord is already in numbers, to_numbers should raise ChordError.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        chord = Chord("6", "m")

        # Act
        with pytest.raises(ChordError) as caught:
            to_numbers(chord, "C")

        # Assert
        assert "already in numbers" in str(caught.value)

    @pytest.mark.parametrize(("key", "message"), [("Bm", "relative major D"), ("H", "'H'")])
    def test_rejects_a_key_that_is_not_accepted(self, key: str, message: str) -> None:
        """When the key is minor or not a key, to_numbers should raise ChordError.

        Function under test: :func:`songsheets.chords.to_numbers`
        """
        # Arrange
        chord = parse_letters("Bm")

        # Act
        with pytest.raises(ChordError) as caught:
            to_numbers(chord, key)

        # Assert
        assert message in str(caught.value)


class TestToLetters:
    """Tests for :func:`songsheets.chords.to_letters`."""

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            ("1/3", "A", "A/C#"),
            ("2/#4", "G", "A/C#"),
            ("67", "A", "F#7"),
            ("b7add9", "C", "Bbadd9"),
            ("2m7", "G", "Am7"),
            ("5", "Bb", "F"),
            ("5", "Eb", "Bb"),
            ("#4", "G", "C#"),
            ("b7", "C", "Bb"),
            ("67/#1", "C", "A7/C#"),
            ("3m7b5", "C", "Em7b5"),
            ("7dim", "C", "Bdim"),
            ("1aug", "C", "Caug"),
            ("46", "C", "F6"),
            ("19", "C", "C9"),
            ("111", "C", "C11"),
            ("113", "C", "C13"),
            ("1maj9", "C", "Cmaj9"),
            ("4", "Gb", "Cb"),
            ("7", "F#", "E#"),
            ("b2", "F#", "G"),
            ("6m", "D", "Bm"),
        ],
    )
    def test_writes_letters_in_the_key(self, name: str, key: str, expected: str) -> None:
        """When given a numbers chord and key, to_letters should write the letter chord.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = parse_numbers(name)

        # Act
        result = format_chord(to_letters(chord, key))

        # Assert
        assert result == expected

    @pytest.mark.parametrize("key", KEYS)
    def test_never_transposes_the_digits_or_sharp_of_a_6_sharp_4(self, key: str) -> None:
        """When a 6#4 chord is put in a key, to_letters should keep 6#4 as written.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = parse_numbers("46#4")

        # Act
        result = to_letters(chord, key)

        # Assert
        assert result.quality == "6#4"
        assert result.root == to_letters(parse_numbers("4"), key).root

    @pytest.mark.parametrize("key", KEYS)
    def test_never_transposes_digits_in_the_quality(self, key: str) -> None:
        """When a quality holds digits, to_letters should leave them alone (the 7 stays a 7).

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        second_note = LETTERS[(LETTERS.index(key[0]) + 1) % 7]
        chord = parse_numbers("2m7")

        # Act
        name = format_chord(to_letters(chord, key))

        # Assert
        assert name.startswith(second_note)
        assert name.endswith("m7")

    def test_keeps_no_chord(self) -> None:
        """When given N.C., to_letters should return it unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        key = "G"

        # Act
        result = to_letters(NO_CHORD, key)

        # Assert
        assert result == NO_CHORD

    @pytest.mark.parametrize(("name", "key"), [("#7", "F#"), ("b4", "Gb")])
    def test_rejects_a_degree_that_needs_a_double_accidental(self, name: str, key: str) -> None:
        """When a degree would need a double sharp or flat, to_letters should name it.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = parse_numbers(name)

        # Act
        with pytest.raises(ChordError) as caught:
            to_letters(chord, key)

        # Assert
        assert f"{name} in {key}" in str(caught.value)

    def test_rejects_a_letter_chord(self) -> None:
        """When the chord is already in letters, to_letters should raise ChordError.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = Chord("A", "m")

        # Act
        with pytest.raises(ChordError) as caught:
            to_letters(chord, "C")

        # Assert
        assert "already in letters" in str(caught.value)

    def test_rejects_a_key_that_is_not_a_key(self) -> None:
        """When the key is not a key, to_letters should raise ChordError naming it.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = Chord("5")

        # Act
        with pytest.raises(ChordError) as caught:
            to_letters(chord, "H")

        # Assert
        assert "'H'" in str(caught.value)

    @pytest.mark.parametrize(("key", "note"), SPELLABLE_PAIRS)
    def test_gives_back_every_spellable_note_in_every_key(self, key: str, note: str) -> None:
        """When a spellable note is numbered and written back in its key, it should be unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = Chord(note, "m7", note)

        # Act
        result = to_letters(to_numbers(chord, key), key)

        # Assert
        assert result == chord

    @pytest.mark.parametrize("quality", NEW_QUALITIES)
    def test_gives_back_each_added_quality(self, quality: str) -> None:
        """When a chord with an added quality is numbered and written back, it is unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord = Chord("Bb", quality, "D")

        # Act
        result = to_letters(to_numbers(chord, "Eb"), "Eb")

        # Assert
        assert result == chord

    @given(_letter_chords_in_a_key())
    def test_gives_back_the_letter_chord_numbered_in_the_same_key(
        self, chord_and_key: tuple[Chord, str]
    ) -> None:
        """When a letter chord is numbered and written back in its key, it should be unchanged.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        chord, key = chord_and_key

        # Act
        result = to_letters(to_numbers(chord, key), key)

        # Assert
        assert result == chord

    def test_a_69_slash_chord_comes_back_from_numbers_the_same(self) -> None:
        """When C69/E in C is numbered, to_letters should bring it back as C69/E.

        Function under test: :func:`songsheets.chords.to_letters`
        """
        # Arrange
        numbered = to_numbers(parse_letters("C69/E"), "C")

        # Act
        result = format_chord(to_letters(numbered, "C"))

        # Assert
        assert result == "C69/E"


class TestTranspose:
    """Tests for :func:`songsheets.chords.transpose`."""

    @pytest.mark.parametrize(
        ("name", "from_key", "to_key", "expected"),
        [
            ("A7/C#", "C", "D", "B7/D#"),
            ("C#", "C", "A", "A#"),
            ("Db", "C", "D", "Eb"),
            ("Ab", "C", "Bb", "Gb"),
            ("F#m7", "D", "Eb", "Gm7"),
            ("Bm", "D", "F#", "D#m"),
            ("Bm", "D", "Gb", "Ebm"),
            ("N.C.", "C", "G", "N.C."),
        ],
    )
    def test_moves_the_chord_through_its_numbers(
        self, name: str, from_key: str, to_key: str, expected: str
    ) -> None:
        """When given two keys, transpose should keep the degree and accidental direction.

        Function under test: :func:`songsheets.chords.transpose`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        result = format_chord(transpose(chord, from_key, to_key))

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("chord", "from_key", "to_key", "message"),
        [
            (Chord("C"), "H", "G", "'H'"),
            (Chord("C"), "C", "H", "'H'"),
            (Chord("C"), "Bm", "G", "relative major D"),
            (Chord("C"), "C", "F#m", "relative major A"),
            (Chord("6"), "C", "G", "already in numbers"),
            (Chord("B#"), "C", "F#", "#7 in F#"),
        ],
    )
    def test_rejects_a_key_a_numbers_chord_or_a_double_accidental(
        self, chord: Chord, from_key: str, to_key: str, message: str
    ) -> None:
        """When a key or chord cannot be converted, transpose should raise ChordError naming it.

        Function under test: :func:`songsheets.chords.transpose`
        """
        # Arrange
        # (the chord and keys come from the parametrize table)

        # Act
        with pytest.raises(ChordError) as caught:
            transpose(chord, from_key, to_key)

        # Assert
        assert message in str(caught.value)


ROOT, ACC, MINOR, WORD, NUM = (
    Role.ROOT,
    Role.ROOT_ACCIDENTAL,
    Role.MINOR,
    Role.ALTERATION_WORD,
    Role.ALTERATION_NUMBER,
)
SLASH, BASS, BASS_ACC, NO_CHORD_ROLE = Role.SLASH, Role.BASS, Role.BASS_ACCIDENTAL, Role.NO_CHORD
FLAT_ROOT = Piece(FLAT_SIGN, ACC, symbol_font=True)
"""A numbers chord's flat before a root number (rules 2.4, item 0a)."""
FLAT_BASS = Piece(FLAT_SIGN, BASS_ACC, symbol_font=True)
"""A numbers chord's flat before a bass number."""
FLAT_NUMBER = Piece(FLAT_SIGN, NUM, symbol_font=True)
"""A numbers chord's flat inside an extension, as in 7-flat-9."""


class TestPiece:
    """Tests for :class:`songsheets.chords.Piece`."""

    def test_piece_is_immutable(self) -> None:
        """When a field of a piece is assigned, Piece should raise.

        Function under test: :class:`songsheets.chords.Piece`
        """
        # Arrange
        piece = Piece("m", MINOR)

        # Act & Assert
        with pytest.raises(dataclasses.FrozenInstanceError, match="text"):
            piece.text = "7"  # type: ignore[misc]

    def test_a_piece_is_not_symbol_font_or_set_apart_unless_told(self) -> None:
        """When a piece is made with a text and a role, Piece should have both flags off.

        Function under test: :class:`songsheets.chords.Piece`
        """
        # Arrange & Act
        piece = Piece("A", ROOT)

        # Assert
        assert (piece.symbol_font, piece.set_apart) == (False, False)


class TestTypeset:
    """Tests for :func:`songsheets.chords.typeset`."""

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            # Major chord
            (Chord("1"), (Piece("1", ROOT),)),
            (Chord("G"), (Piece("G", ROOT),)),
            # Minor chord
            (Chord("6", "m"), (Piece("6", ROOT), Piece("m", MINOR))),
            (Chord("E", "m"), (Piece("E", ROOT), Piece("m", MINOR))),
            # Slash chord (bass note)
            (Chord("1", "", "3"), (Piece("1", ROOT), Piece("/", SLASH), Piece("3", BASS))),
            (Chord("5", "", "7"), (Piece("5", ROOT), Piece("/", SLASH), Piece("7", BASS))),
            (Chord("G", "", "B"), (Piece("G", ROOT), Piece("/", SLASH), Piece("B", BASS))),
            (
                Chord("D", "", "F#"),
                (
                    Piece("D", ROOT),
                    Piece("/", SLASH),
                    Piece("F", BASS),
                    Piece("#", BASS_ACC),
                ),
            ),
            # Extension number
            (Chord("2", "m7"), (Piece("2", ROOT), Piece("m", MINOR), Piece("7", NUM))),
            (Chord("A", "m7"), (Piece("A", ROOT), Piece("m", MINOR), Piece("7", NUM))),
            # sus, maj, add with no number
            (Chord("5", "sus"), (Piece("5", ROOT), Piece("sus", WORD))),
            (Chord("D", "sus"), (Piece("D", ROOT), Piece("sus", WORD))),
            (Chord("4", "maj"), (Piece("4", ROOT), Piece("maj", WORD))),
            (Chord("A", "add"), (Piece("A", ROOT), Piece("add", WORD))),
            # sus4, add9, maj7 and the like
            (Chord("5", "sus4"), (Piece("5", ROOT), Piece("sus", WORD), Piece("4", NUM))),
            (Chord("4", "add9"), (Piece("4", ROOT), Piece("add", WORD), Piece("9", NUM))),
            (Chord("4", "maj7"), (Piece("4", ROOT), Piece("maj", WORD), Piece("7", NUM))),
            (Chord("D", "sus4"), (Piece("D", ROOT), Piece("sus", WORD), Piece("4", NUM))),
            (Chord("A", "add9"), (Piece("A", ROOT), Piece("add", WORD), Piece("9", NUM))),
            (Chord("F", "maj7"), (Piece("F", ROOT), Piece("maj", WORD), Piece("7", NUM))),
            # A bare added number
            (Chord("6", "m2"), (Piece("6", ROOT), Piece("m", MINOR), Piece("2", NUM))),
            (Chord("A", "m2"), (Piece("A", ROOT), Piece("m", MINOR), Piece("2", NUM))),
            # Sharp or flat
            (Chord("F#"), (Piece("F", ROOT), Piece("#", ACC))),
            (Chord("Bb"), (Piece("B", ROOT), Piece("b", ACC))),
            # Raised or lowered scale number
            (
                Chord("2", "", "#4"),
                (Piece("2", ROOT), Piece("/", SLASH), Piece("#", BASS_ACC), Piece("4", BASS)),
            ),
            (Chord("b7"), (FLAT_ROOT, Piece("7", ROOT))),
        ],
    )
    def test_names_each_part_by_its_role(self, chord: Chord, expected: tuple[Piece, ...]) -> None:
        """When given a chord from the rules' 2.4 table, typeset should give one piece per part.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        # (the chord and expected pieces come from the parametrize table)

        # Act
        result = typeset(chord)

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            (
                "A7/C#",
                "C",
                (
                    Piece("6", ROOT),
                    Piece("7", NUM),
                    Piece("/", SLASH),
                    Piece("#", BASS_ACC),
                    Piece("1", BASS),
                ),
            ),
            ("Bdim", "C", (Piece("7", ROOT), Piece("dim", WORD))),
            ("Caug", "C", (Piece("1", ROOT), Piece("aug", WORD))),
            ("F6", "C", (Piece("4", ROOT), Piece("6", NUM))),
            (
                "Em7b5",
                "C",
                (
                    Piece("3", ROOT),
                    Piece("m", MINOR),
                    Piece("7", NUM),
                    FLAT_NUMBER,
                    Piece("5", NUM),
                ),
            ),
            ("Dsus", "F", (Piece("6", ROOT), Piece("sus", WORD))),
            ("Am7", "F", (Piece("3", ROOT), Piece("m", MINOR), Piece("7", NUM))),
            ("C9", "C", (Piece("1", ROOT), Piece("9", NUM))),
            ("C11", "C", (Piece("1", ROOT), Piece("11", NUM))),
            ("C13", "C", (Piece("1", ROOT), Piece("13", NUM))),
            ("Cmaj9", "C", (Piece("1", ROOT), Piece("maj", WORD), Piece("9", NUM))),
        ],
    )
    def test_names_the_parts_of_letters_read_as_numbers(
        self, name: str, key: str, expected: tuple[Piece, ...]
    ) -> None:
        """When a letter chord is read in a key, typeset should name the parts of its numbers.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        letters = parse_letters(name)

        # Act
        result = typeset(to_numbers(letters, key))

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("name", "key", "expected"),
        [
            (
                "1/3",
                "A",
                (
                    Piece("A", ROOT),
                    Piece("/", SLASH),
                    Piece("C", BASS),
                    Piece("#", BASS_ACC),
                ),
            ),
            (
                "2/#4",
                "G",
                (
                    Piece("A", ROOT),
                    Piece("/", SLASH),
                    Piece("C", BASS),
                    Piece("#", BASS_ACC),
                ),
            ),
            ("67", "A", (Piece("F", ROOT), Piece("#", ACC), Piece("7", NUM))),
            (
                "b7add9",
                "C",
                (
                    Piece("B", ROOT),
                    Piece("b", ACC, set_apart=True),
                    Piece("add", WORD),
                    Piece("9", NUM),
                ),
            ),
            ("2m7", "G", (Piece("A", ROOT), Piece("m", MINOR), Piece("7", NUM))),
            ("5", "Bb", (Piece("F", ROOT),)),
            ("5", "Eb", (Piece("B", ROOT), Piece("b", ACC))),
        ],
    )
    def test_names_the_parts_of_numbers_written_in_letters(
        self, name: str, key: str, expected: tuple[Piece, ...]
    ) -> None:
        """When a numbers chord is written in a key, typeset should name the parts of its letters.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        numbers = parse_numbers(name)

        # Act
        result = typeset(to_letters(numbers, key))

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("chord", "expected"),
        [
            (NO_CHORD, (Piece("N.C.", NO_CHORD_ROLE),)),
            (
                Chord("E", "m7b5"),
                (
                    Piece("E", ROOT),
                    Piece("m", MINOR),
                    Piece("7", NUM),
                    Piece("b", NUM),
                    Piece("5", NUM),
                ),
            ),
            (Chord("C", "dim7"), (Piece("C", ROOT), Piece("dim", WORD), Piece("7", NUM))),
            (
                Chord("E", "7sus4"),
                (
                    Piece("E", ROOT),
                    Piece("7", NUM),
                    Piece("sus", WORD),
                    Piece("4", NUM),
                ),
            ),
            (
                Chord("C", "7#9"),
                (Piece("C", ROOT), Piece("7", NUM), Piece("#", NUM), Piece("9", NUM)),
            ),
            (
                Chord("1", "7b9"),
                (Piece("1", ROOT), Piece("7", NUM), FLAT_NUMBER, Piece("9", NUM)),
            ),
            (
                Chord("A", "madd9"),
                (Piece("A", ROOT), Piece("m", MINOR), Piece("add", WORD), Piece("9", NUM)),
            ),
            (Chord("C", "5"), (Piece("C", ROOT), Piece("5", NUM))),
            (Chord("C", "69"), (Piece("C", ROOT), Piece("69", NUM))),
            (Chord("F", "6#4"), (Piece("F", ROOT), Piece("6#4", NUM))),
            (Chord("D", "6#4"), (Piece("D", ROOT), Piece("6#4", NUM))),
            (Chord("4", "6#4"), (Piece("4", ROOT), Piece("6#4", NUM))),
            (
                Chord("F#", "6#4"),
                (Piece("F", ROOT), Piece("#", ACC), Piece("6#4", NUM)),
            ),
            (
                Chord("b7", "", "b6"),
                (
                    FLAT_ROOT,
                    Piece("7", ROOT),
                    Piece("/", SLASH),
                    FLAT_BASS,
                    Piece("6", BASS),
                ),
            ),
            (
                Chord("Bb", "", "Ab"),
                (
                    Piece("B", ROOT),
                    Piece("b", ACC),
                    Piece("/", SLASH),
                    Piece("A", BASS),
                    Piece("b", BASS_ACC),
                ),
            ),
        ],
    )
    def test_names_the_parts_the_table_leaves_out(
        self, chord: Chord, expected: tuple[Piece, ...]
    ) -> None:
        """When given a quality or bass the table omits, typeset should name each part.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        # (the chord and expected pieces come from the parametrize table)

        # Act
        result = typeset(chord)

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("name", "roles"),
        [
            ("Abmaj7", [ROOT, ACC, WORD, NUM]),
            ("Am7", [ROOT, MINOR, NUM]),
            ("G/B", [ROOT, SLASH, BASS]),
            ("D/F#", [ROOT, SLASH, BASS, BASS_ACC]),
            ("N.C.", [NO_CHORD_ROLE]),
        ],
    )
    def test_gives_letter_chords_the_roles_of_the_design(
        self, name: str, roles: list[Role]
    ) -> None:
        """When a letter chord is typeset, typeset should give the roles of the design's 2.1.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        found = [piece.role for piece in typeset(chord)]

        # Assert
        assert found == roles

    def test_a_flat_root_accidental_before_an_alteration_is_set_apart(self) -> None:
        """When Abmaj7 is typeset, typeset should set the flat apart and nothing else.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_letters("Abmaj7")

        # Act
        pieces = typeset(chord)

        # Assert
        assert [piece.set_apart for piece in pieces] == [False, True, False, False]

    def test_keyed_seven_flat_nine_has_three_pieces_and_no_symbol_font(self) -> None:
        """When C7b9 is typeset in letters, typeset should give 7, b and 9 as three numbers.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_letters("C7b9")

        # Act
        pieces = typeset(chord)[1:]

        # Assert
        assert [(piece.text, piece.role, piece.symbol_font) for piece in pieces] == [
            ("7", NUM, False),
            ("b", NUM, False),
            ("9", NUM, False),
        ]

    def test_a_numbers_flat_before_the_root_is_the_symbol_font_and_not_set_apart(self) -> None:
        """When b7maj7 is typeset in numbers, typeset should give a flat sign, 7, maj and 7.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_numbers("b7maj7")

        # Act
        pieces = typeset(chord)

        # Assert
        assert pieces == (FLAT_ROOT, Piece("7", ROOT), Piece("maj", WORD), Piece("7", NUM))

    def test_a_numbers_bass_flat_is_a_symbol_font_bass_accidental(self) -> None:
        """When 5/b7 is typeset in numbers, typeset should give the flat sign before the bass.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_numbers("5/b7")

        # Act
        pieces = typeset(chord)

        # Assert
        assert pieces == (Piece("5", ROOT), Piece("/", SLASH), FLAT_BASS, Piece("7", BASS))

    def test_a_numbers_flat_among_the_extensions_is_a_symbol_font_number(self) -> None:
        """When 17b9 is typeset in numbers, typeset should give the middle piece as a flat sign.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_numbers("17b9")

        # Act
        pieces = typeset(chord)

        # Assert
        assert pieces[2] == FLAT_NUMBER

    @pytest.mark.parametrize(
        "name",
        ["Ab7", "Absus", "Abmaj7", "Abadd9", "Ab69", "Abdim", "Ab2", "Abaug", "F#9", "F#9sus4"],
    )
    def test_sets_the_accidental_apart_in_the_cases_of_design_2_4(self, name: str) -> None:
        """When a flat before an alteration or a sharp before a 9 is typeset, it is set apart.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        apart = [piece.text for piece in typeset(chord) if piece.set_apart]

        # Assert
        assert apart == [name[1]]

    @pytest.mark.parametrize(
        "name",
        [
            "Ab",
            "Abm",
            "Abm7",
            "Abm7b5",
            "Ab/C",
            "F#7",
            "F#sus4",
            "F#11",
            "F#13",
            "F#m9",
            "C/Bb",
        ],
    )
    def test_leaves_the_accidental_in_every_other_letter_chord(self, name: str) -> None:
        """When any other letter chord is typeset, typeset should set no piece apart.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_letters(name)

        # Act
        apart = [piece.set_apart for piece in typeset(chord)]

        # Assert
        assert not any(apart)

    @pytest.mark.parametrize("name", ["b7maj7", "#49"])
    def test_never_sets_a_numbers_accidental_apart(self, name: str) -> None:
        """When a numbers chord is typeset, typeset should set no piece apart.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord = parse_numbers(name)

        # Act
        apart = [piece.set_apart for piece in typeset(chord)]

        # Assert
        assert not any(apart)

    @given(_letter_chords_in_a_key())
    def test_keeps_every_character_of_the_name(self, chord_and_key: tuple[Chord, str]) -> None:
        """When the pieces are put back together, typeset should have kept the chord's name.

        Function under test: :func:`songsheets.chords.typeset`
        """
        # Arrange
        chord, key = chord_and_key
        numbers = to_numbers(chord, key)

        # Act
        letter_text = "".join(piece.text for piece in typeset(chord))
        numbers_text = "".join(piece.text for piece in typeset(numbers))

        # Assert
        assert letter_text == format_chord(chord)
        assert numbers_text.replace(FLAT_SIGN, "b") == format_chord(numbers)


class TestIsSetApart:
    """Tests for :func:`songsheets.chords._is_set_apart`."""

    @pytest.mark.parametrize(
        ("accidental", "following", "expected"),
        [
            ("#", Piece("4", NUM), True),
            ("#", Piece("9", NUM), True),
            ("#", Piece("11", NUM), False),
            ("#", Piece("sus", WORD), False),
            ("b", Piece("sus", WORD), True),
            ("b", Piece("7", NUM), True),
            ("b", Piece("m", MINOR), False),
            ("b", None, False),
            ("#", None, False),
        ],
    )
    def test_reads_the_accidental_with_what_follows(
        self, accidental: str, following: Piece | None, expected: bool
    ) -> None:
        """When an accidental and the piece after it are given, _is_set_apart should judge them.

        Function under test: :func:`songsheets.chords._is_set_apart`
        """
        # Arrange
        # (the accidental and the piece after it come from the parametrize table)

        # Act
        result = _is_set_apart(accidental, following)

        # Assert
        assert result is expected


class TestPieceLook:
    """Tests for :func:`songsheets.chords.piece_look`."""

    @pytest.mark.parametrize(
        ("piece", "expected"),
        [
            (Piece("A", ROOT), (14, False)),
            (Piece("b", ACC), (15, True)),
            (Piece("b", ACC, set_apart=True), (16, True)),
            (Piece("m", MINOR), (13, False)),
            (Piece("maj", WORD), (15, True)),
            (Piece("7", NUM), (15, True)),
            (Piece("6#4", NUM), (15, True)),
            (Piece("/", SLASH), (14, False)),
            (Piece("B", BASS), (13, False)),
            (Piece("#", BASS_ACC), (14, True)),
            (Piece("N.C.", NO_CHORD_ROLE), (14, False)),
            (FLAT_ROOT, (14, False)),
            (FLAT_BASS, (13, False)),
            (FLAT_NUMBER, (15, True)),
            (typeset(parse_numbers("#4"))[0], (15, True)),
        ],
    )
    def test_gives_a_large_print_piece_its_size(
        self, piece: Piece, expected: tuple[float, bool]
    ) -> None:
        """When a piece is looked up in the large print style, piece_look should give its look.

        Function under test: :func:`songsheets.chords.piece_look`
        """
        # Arrange
        style = LARGE_PRINT_CHORDS

        # Act
        result = piece_look(piece, style)

        # Assert
        assert result == expected

    @pytest.mark.parametrize(
        ("piece", "expected"),
        [
            (Piece("b", ACC, set_apart=True), (12, True)),
            (Piece("maj", WORD), (10, False)),
            (Piece("A", ROOT), (12, False)),
            (Piece("7", NUM), (12, True)),
            (Piece("6#4", NUM), (12, True)),
            (FLAT_ROOT, (12, False)),
            (FLAT_BASS, (12, False)),
            (FLAT_NUMBER, (12, True)),
        ],
    )
    def test_gives_a_regular_piece_its_size(
        self, piece: Piece, expected: tuple[float, bool]
    ) -> None:
        """When a piece is looked up in the regular style, piece_look should give its look.

        Function under test: :func:`songsheets.chords.piece_look`
        """
        # Arrange
        style = REGULAR_CHORDS

        # Act
        result = piece_look(piece, style)

        # Assert
        assert result == expected

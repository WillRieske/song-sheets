"""Unit tests for :mod:`songsheets.importers.chart` (spec sections 4.1, 4.5 and 12.3).

Every chart is built in code from Lorem Ipsum lines (``tests/chart_helpers.py``).
"""

from dataclasses import replace

import pytest

from songsheets import compose
from songsheets.chordpro import ChordMark, Line, LineKind, Section, SectionKind, Song, write
from songsheets.docx_io import Document, Run
from songsheets.docx_io import Line as DocxLine
from songsheets.importers.chart import read_chart
from songsheets.importers.lines import text_lines, word_lines
from songsheets.importers.result import (
    Imported,
    ImportOptions,
    NoteKind,
    SongImportError,
    SourceKind,
)
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    chords,
    label,
    lyric,
    note,
    roadmap,
    section,
    sections_of,
    spacer,
    title,
)

HOUSE = SourceKind.HOUSE_CHART
DEGREE_SIGN = chr(0xB0)
FLAT_SIGN = chr(0x266D)
SHARP_SIGN = chr(0x266F)


def imported(
    document: Document,
    file_name: str = "Lorem Ipsum - G.docx",
    *,
    numbers_key: str | None = None,
    ccli_license: str | None = None,
) -> Imported:
    """Return what read_chart gives for a house chart."""
    return read_chart(
        word_lines(document),
        house=True,
        kind=HOUSE,
        file_name=file_name,
        options=ImportOptions(numbers_key=numbers_key, ccli_license=ccli_license),
    )


def lyric_line(text: str, *marks: tuple[int, str]) -> Line:
    """Return a song source lyric line with chords at the given indexes."""
    return Line(LineKind.LYRIC, text, tuple(ChordMark(i, name) for i, name in marks))


def notes_of(result: Imported) -> list[tuple[NoteKind, str]]:
    """Return each note as (kind, text)."""
    return [(found.kind, found.text) for found in result.notes]


def verse(*lines: DocxLine) -> tuple[DocxLine, ...]:
    """Return a header (title, authors, road map, spacer) followed by ``lines``."""
    return (title("Lorem Ipsum"), authors("Dolor Sit"), roadmap("V1-C"), spacer(), *lines)


def read_text(
    text: str,
    file_name: str = "Lorem Ipsum - G.txt",
    *,
    song_name: str | None = None,
    ccli_license: str | None = None,
) -> Imported:
    """Return what read_chart gives for a chords-over-words text file."""
    return read_chart(
        text_lines(text),
        house=False,
        kind=SourceKind.TEXT_CHART,
        file_name=file_name,
        options=ImportOptions(song_name=song_name, ccli_license=ccli_license),
    )


def read_loose(document: Document) -> Imported:
    """Return what read_chart gives for a Word chart with no house formatting."""

    def regular(line: DocxLine) -> DocxLine:
        runs = tuple(replace(run, bold=False, italic=False) for run in line.runs)
        return replace(line, runs=runs)

    return read_chart(
        word_lines(
            replace(
                document,
                paragraphs=tuple(
                    replace(paragraph, lines=tuple(regular(line) for line in paragraph.lines))
                    for paragraph in document.paragraphs
                ),
            )
        ),
        house=False,
        kind=SourceKind.LOOSE_CHART,
        file_name="Lorem Ipsum.docx",
        options=ImportOptions(),
    )


class TestChordsOnSyllables:
    """Tests of :func:`songsheets.importers.chart.read_chart` that put chords on syllables."""

    @staticmethod
    def two_chords() -> Document:
        """Return a chart whose first chord is a letter inside a word, and second on a syllable."""
        return chart(
            title("Lorem Ipsum"),
            roadmap("Key: G"),
            spacer(),
            label("VERSE 1:"),
            chords("Lorem ipsum dolor", {1: "G", 15: "C"}),
            lyric("Lorem ipsum dolor"),
        )

    def test_a_word_chart_chord_a_letter_inside_a_word_goes_to_its_start(self) -> None:
        """When a measured chord stands on a word's second letter, read_chart should move it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = imported(self.two_chords())

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem ipsum dolor", (0, "G"), (15, "C")),)
        assert notes_of(result)[-1] == (
            NoteKind.CHANGED,
            "Verse 1, line 6: 1 chord moved to the nearest syllable",
        )

    def test_a_loose_chart_chord_a_letter_inside_a_word_goes_to_its_start(self) -> None:
        """When a loose chart's chord stands on a word's second letter, read_chart should move it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = read_loose(self.two_chords())

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem ipsum dolor", (0, "G"), (15, "C")),)
        assert (NoteKind.CHANGED, "Verse 1, line 6: 1 chord moved to the nearest syllable") in (
            notes_of(result)
        )


class TestReadChart:
    """Tests of :func:`songsheets.importers.chart.read_chart`."""

    def test_a_numbers_chart_becomes_letters_in_the_reference_key(self) -> None:
        """When a numbers chart is read with key G, read_chart should hold letters in G.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem Ipsum"),
            authors("Dolor Sit, Amet Consectetur"),
            roadmap("V1-C-V1", tempo="64", key=""),
            spacer(),
            label("Verse 1", "lorem solum"),
            chords("Lorem ipsum dolor", {0: "1", 6: "4", 12: "5"}),
            lyric("Lorem ipsum dolor"),
            chords("Sit amet", {0: "6m", 5: "2m7"}),
            lyric("Sit amet", "cresc."),
            spacer(),
            label("Chorus"),
            chords("Dolor sit amet", {0: "4", 6: "1/3"}),
            lyric("Dolor sit amet"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem Ipsum - #.docx", numbers_key="G")

        # Assert
        verse_one = Section(
            SectionKind.VERSE,
            "Verse 1",
            (
                Line(LineKind.COMMENT, text="lorem solum"),
                lyric_line("Lorem ipsum dolor", (0, "G"), (6, "C"), (12, "D")),
                Line(
                    LineKind.LYRIC,
                    "Sit amet  ",
                    (ChordMark(0, "Em"), ChordMark(5, "Am7"), ChordMark(10, "cresc.", True)),
                ),
            ),
        )
        chorus = Section(
            SectionKind.CHORUS,
            "Chorus",
            (lyric_line("Dolor sit amet", (0, "C"), (6, "G/B")),),
        )
        assert result.song == Song(
            title="Lorem Ipsum",
            composer="Dolor Sit, Amet Consectetur",
            copyright="0000 Lorem Ipsum Publishing",
            ccli="0000000",
            key="G",
            tempo="64",
            roadmap="V1-C-V1",
            body=(verse_one, chorus),
        )
        assert (result.kind, result.numbers) == (HOUSE, True)
        assert result.key_origin == "G, from the keyed chart given"
        assert result.notes == ()

    def test_a_loose_word_chart_is_read_by_content(self) -> None:
        """When a Word chart has no house formatting, read_chart should read it by content.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """

        # Arrange
        def regular(line: DocxLine) -> DocxLine:
            runs = tuple(replace(run, bold=False, italic=False) for run in line.runs)
            return replace(line, runs=runs)

        document = chart(
            *(
                regular(line)
                for line in (
                    title("Lorem Ipsum"),
                    roadmap("Key: G"),
                    spacer(),
                    label("VERSE 1:"),
                    chords("Lorem ipsum dolor", {0: "G", 6: "C"}),
                    lyric("Lorem ipsum dolor"),
                )
            )
        )

        # Act
        result = read_chart(
            word_lines(document),
            house=False,
            kind=SourceKind.LOOSE_CHART,
            file_name="Lorem Ipsum.docx",
            options=ImportOptions(),
        )

        # Assert
        assert result.song.key == "G"
        assert result.song.body == (
            Section(
                SectionKind.VERSE,
                "Verse 1",
                (lyric_line("Lorem ipsum dolor", (0, "G"), (6, "C")),),
            ),
        )

    def test_a_text_chart_splits_its_title_and_reads_its_key_line(self) -> None:
        """When a chords-over-words file is read, read_chart should read its by and Key: lines.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem Ipsum by Dolor Sit\nKey: C\n\nVerse\nC     G\nLorem ipsum\n"

        # Act
        result = read_chart(
            text_lines(text),
            house=False,
            kind=SourceKind.TEXT_CHART,
            file_name="Lorem Ipsum chords.txt",
            options=ImportOptions(),
        )

        # Assert
        assert (result.song.title, result.song.composer, result.song.key) == (
            "Lorem Ipsum",
            "Dolor Sit",
            "C",
        )
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse", (lyric_line("Lorem ipsum", (0, "C"), (6, "G")),)),
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED, NoteKind.LEFT_OUT]

    @pytest.mark.parametrize(
        ("file_name", "key", "origin", "note_kinds"),
        [
            ("Lorem - G.docx", "G", "G, from the file name", []),
            ("Lorem - Bm.docx", "D", "D, from Bm in the file name", [NoteKind.CHANGED]),
            ("Lorem - Eb (C capo 3).docx", "Eb", "Eb, from the file name", [NoteKind.GUESSED]),
        ],
    )
    def test_a_keyed_chart_takes_its_key_from_its_name(
        self, file_name: str, key: str, origin: str, note_kinds: list[NoteKind]
    ) -> None:
        """When a keyed chart has no ``Key:`` line, read_chart should take its key from the name.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), chords("Lorem", {0: "D"}), lyric("Lorem")))

        # Act
        result = imported(document, file_name)

        # Assert
        assert (result.song.key, result.key_origin) == (key, origin)
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT, *note_kinds]

    def test_a_key_line_wins_over_the_name(self) -> None:
        """When a keyed chart has a ``Key:`` line, read_chart should use it and note any clash.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key="A"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "A"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - G.docx")

        # Assert
        assert (result.song.key, result.key_origin) == ("A", "A, from the Key: line")
        assert notes_of(result) == [(NoteKind.GUESSED, "the Key: line says A and the file name G")]

    @pytest.mark.parametrize(
        ("key_line", "file_name", "chord"),
        [("F#", "Lorem - Gb.docx", "F#"), ("Bm", "Lorem - D.docx", "D")],
        ids=["the same pitch spelled another way", "a minor key and its relative major"],
    )
    def test_a_key_line_naming_the_same_key_as_the_name_is_not_a_clash(
        self, key_line: str, file_name: str, chord: str
    ) -> None:
        """When the ``Key:`` line and file name agree, read_chart should note no clash.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key=key_line),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: chord}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, file_name)

        # Assert
        assert [found for found in result.notes if "file name" in found.text] == []

    def test_a_sharp_major_key_in_the_name_is_respelled_and_noted(self) -> None:
        """When the file name gives a key spelled another way, read_chart should respell it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "Ab"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - G#.docx")

        # Assert
        assert result.song.key == "Ab"
        assert (NoteKind.CHANGED, "reference key Ab, from G#") in notes_of(result)

    def test_a_c_sharp_key_in_the_name_is_respelled_and_noted(self) -> None:
        """When the file name gives the key C#, read_chart should respell it as Db.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "Db"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - C#.docx")

        # Assert
        assert result.song.key == "Db"
        assert (NoteKind.CHANGED, "reference key Db, from C#") in notes_of(result)

    def test_a_lowercase_key_line_falls_back_to_the_file_name(self) -> None:
        """When the ``Key:`` line holds a lowercase letter, read_chart should use the name's key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key="g"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "G"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - G.docx")

        # Assert
        assert (result.song.key, result.key_origin) == ("G", "G, from the file name")

    def test_a_numbers_chart_ignores_a_filled_in_key(self) -> None:
        """When a numbers chart says ``Key: G``, read_chart should use the caller's key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            roadmap("V1", key="G"),
            spacer(),
            label("Verse 1"),
            chords("Lorem", {0: "1"}),
            lyric("Lorem"),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="D")

        # Assert
        assert result.song.key == "D"
        assert result.song.body[0] == Section(
            SectionKind.VERSE, "Verse 1", (lyric_line("Lorem", (0, "D")),)
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert "Key: G" in result.notes[0].text

    def test_a_numbers_chart_with_no_key_given_is_in_c(self) -> None:
        """When a numbers chart has no keyed chart given, read_chart should use reference key C.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), chords("Lorem", {0: "5"}), lyric("Lorem")), ccli()
        )

        # Act
        result = imported(document, "Lorem - #.docx")

        # Assert
        assert (result.song.key, result.key_origin) == ("C", "C, no keyed chart given")
        assert section(result.song).lines == (lyric_line("Lorem", (0, "G")),)
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_a_keyed_chart_with_no_key_anywhere_is_an_error(self) -> None:
        """When a keyed chart has no ``Key:`` line or key in its name, read_chart should raise.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        with pytest.raises(SongImportError, match="no key"):
            imported(document, "Lorem Ipsum.docx")

    def test_labels_are_spelled_the_house_way_and_noted(self) -> None:
        """When labels are spelled another way or unknown, read_chart should write and note them.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("verse 1"),
                lyric("Lorem"),
                spacer(),
                label("Prechorus"),
                lyric("Ipsum"),
                spacer(),
                label("Turn"),
                lyric("Dolor"),
            ),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert [item.label for item in sections_of(result.song)] == [
            "Verse 1",
            "Pre-Chorus",
            "Turn",
        ]
        assert [kind for kind, _ in notes_of(result)] == [
            NoteKind.CHANGED,
            NoteKind.CHANGED,
            NoteKind.GUESSED,
        ]

    def test_an_unknown_label_is_never_printed_in_a_note(self) -> None:
        """When a bold line is read as a label, read_chart should never print its words in a note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Lorem ipsum dolor sit"), lyric("lo - rem")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).label == "Lorem ipsum dolor sit"
        assert notes_of(result) == [
            (NoteKind.GUESSED, "the label on line 5 is unknown; kept as written"),
            (NoteKind.CHANGED, "line 6: joined 1 word(s) split by spaced hyphens"),
        ]

    def test_a_house_label_is_printed_in_full_as_a_place(self) -> None:
        """When a house-label section has a note, read_chart should name label and line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Chorus"), lyric("lo - rem")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert notes_of(result) == [
            (NoteKind.CHANGED, "Chorus, line 6: joined 1 word(s) split by spaced hyphens")
        ]

    def test_a_reading_section_holds_its_text(self) -> None:
        """When a chart has a ``Reading`` section, read_chart should keep it with no notes.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Reading"), lyric("Lorem ipsum dolor sit amet")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Section(SectionKind.READING, "Reading", (lyric_line("Lorem ipsum dolor sit amet"),)),
        )
        assert result.notes == ()

    def test_a_chord_in_a_reading_section_is_an_error(self) -> None:
        """When a ``Reading`` section has a chord line, read_chart should raise naming it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Reading"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        with pytest.raises(SongImportError, match="line 6: a Reading section carries no chords"):
            imported(document)

    def test_an_intro_section_and_an_intro_note(self) -> None:
        """When an intro is a labeled chord line or a note, read_chart should keep each form.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                note("intro:", bold_chords="G C D", after="x2"),
                label("Intro"),
                chord_line("G   C | D"),
                spacer(),
                label("Verse 1"),
                lyric("Lorem"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Line(LineKind.COMMENT, text="intro: [G] [C] [D] x2"),
            Section(
                SectionKind.VERSE,
                "Intro",
                (Line(LineKind.CHORDS_ONLY, tokens=("G", "C", "|", "D")),),
            ),
            Section(SectionKind.VERSE, "Verse 1", (lyric_line("Lorem"),)),
        )

    def test_words_before_any_label_go_in_a_verse(self) -> None:
        """When words come before any label, read_chart should put them in a Verse and note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(chords("Lorem", {0: "G"}), lyric("Lorem")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (
            Section(SectionKind.VERSE, "Verse", (lyric_line("Lorem", (0, "G")),)),
        )
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_a_chord_over_the_indent_of_a_word_chart_is_a_lead_in(self) -> None:
        """When a Word line starts with a chord over its indent, read_chart should make a lead-in.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        words = "    Lorem ipsum"
        document = chart(
            *verse(label("Verse 1"), chords(words, {0: "D", 10: "G"}), lyric(words)), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines == (
            Line(LineKind.LYRIC, "Lorem ipsum", (ChordMark(6, "G"),), lead_in=ChordMark(0, "D")),
        )

    def test_old_diminished_spellings_become_dim(self) -> None:
        """When a chart writes a degree sign or ``Co7``, read_chart should write ``dim``.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        marks = {0: "C" + DEGREE_SIGN, 6: "Co7"}
        document = chart(
            *verse(label("Verse 1"), chords("Lorem ipsum", marks), lyric("Lorem ipsum")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem ipsum", (0, "Cdim"), (6, "Cdim7")),)

    def test_a_modulate_cue_sets_the_section_key(self) -> None:
        """When a second chorus says ``modulate to A``, read_chart should set its key to A.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        lines = (
            *verse(
                label("Verse 1"),
                chords("Lorem", {0: "G"}),
                lyric("Lorem"),
                spacer(),
                label("Chorus"),
                chords("Dolor", {0: "C"}),
                lyric("Dolor"),
                spacer(),
            ),
            label("Chorus", "modulate to A"),
            chords("Dolor", {0: "D"}),
            lyric("Dolor"),
            spacer(),
            ccli(),
        )
        document = chart(*lines, column_break_at=12)

        # Act
        result = imported(document, "Lorem - G,A.docx")

        # Assert
        assert result.song.key == "G"
        assert result.song.body[2] == Section(
            SectionKind.CHORUS, "Chorus", (lyric_line("Dolor", (0, "D")),), key="A"
        )
        assert result.notes == ()

    def test_a_modulate_note_before_a_section_sets_its_key(self) -> None:
        """When a ``modulate to`` note stands before a section, read_chart should change its key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem"), spacer(), note("modulate to Bm")),
            label("Chorus"),
            chords("Dolor", {0: "D"}),
            lyric("Dolor"),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song, 1).key == "D"
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.CHANGED]

    def test_two_keys_in_the_name_and_no_cue_is_noted(self) -> None:
        """When the name gives two keys and no cue is found, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), ccli())

        # Act
        result = imported(document, "Lorem - G,A.docx")

        # Assert
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "the file name gives two keys but no key change cue was found")
        ]

    def test_a_numbers_chart_does_not_carry_a_key_change(self) -> None:
        """When a numbers chart has a ``modulate to`` cue, read_chart should note it as a comment.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus", "modulate to A"), chords("Dolor", {0: "1"}), lyric("Dolor")),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="G")

        # Assert
        assert section(result.song).key is None
        assert section(result.song).lines[0] == Line(LineKind.COMMENT, text="modulate to A")
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]

    def test_a_numbers_chart_takes_a_distance_cue_as_a_key_change(self) -> None:
        """When a numbers chart says ``modulate up a step``, the next section should be a step up.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem ipsum", {0: "1"}), lyric("Lorem ipsum"),
                note("modulate up a step"), spacer(),
                label("Verse 2"), chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        second = section(result.song, 1)
        assert second.key == "D"
        assert second.lines[0] == lyric_line("Dolor sit", (0, "D"))

    def test_a_note_that_is_only_a_cue_in_parentheses_leaves_no_comment(self) -> None:
        """When a note is a key cue in parentheses, read_chart should drop the empty pair.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem ipsum", {0: "1"}), lyric("Lorem ipsum"),
                note("(modulate up a step)"), spacer(),
                label("Verse 2"), chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        assert section(result.song, 1).key == "D"
        comments = [
            line.text for item in sections_of(result.song) for line in item.lines
            if line.kind is LineKind.COMMENT
        ]  # fmt: skip
        assert comments == []

    def test_a_label_cue_in_parentheses_leaves_no_comment(self) -> None:
        """When a label's cue is a key cue in parentheses, read_chart should keep no comment.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem ipsum", {0: "1"}), lyric("Lorem ipsum"), spacer(),
                label("Verse 2", "(mod up 2 steps)"),
                chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        assert section(result.song, 1).key == "E"
        assert all(line.kind is not LineKind.COMMENT for line in section(result.song, 1).lines)

    def test_a_distance_cue_on_a_label_applies_to_its_own_section(self) -> None:
        """When a label's cue is a distance, read_chart should read that section in the new key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem ipsum", {0: "1"}), lyric("Lorem ipsum"), spacer(),
                label("Chorus", "modulate up a half step"),
                chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        chorus = section(result.song, 1)
        assert chorus.key == "Db"
        assert chorus.lines == (lyric_line("Dolor sit", (0, "Db")),)

    def test_what_is_left_of_a_distance_cue_stays_a_comment(self) -> None:
        """When a distance cue has words after it, read_chart should keep the words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), note("modulate up a step; lorem"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines[-1] == Line(LineKind.COMMENT, text="lorem")
        assert section(result.song, 1).key == "A"

    def test_the_second_key_of_the_name_is_the_first_distance_change(self) -> None:
        """When the name is ``C,D`` and a cue goes up a step, read_chart should take D.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Chorus", "modulate up a step"), chords("Dolor", {0: "D"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - C,D.docx")

        # Assert
        assert section(result.song, 1).key == "D"
        assert result.notes == ()

    def test_the_name_wins_when_the_distance_gives_another_key(self) -> None:
        """When the name is ``C,Eb`` and a cue goes up a step, read_chart should take Eb.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Chorus", "modulate up a step"), chords("Dolor", {0: "Eb"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - C,Eb.docx")

        # Assert
        assert section(result.song, 1).key == "Eb"
        assert notes_of(result) == [
            (
                NoteKind.GUESSED,
                "line 8: the cue gives D and the file name Eb; the file name's key was used",
            )
        ]

    def test_a_name_key_that_is_the_key_in_force_gives_one_note_that_agrees(self) -> None:
        """When the name's second key is the first and the cue says another, one note should say so.

        The name's key is taken, which is the key in force, so no key change is applied; the
        notes must not also say that the name's key was used.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Chorus", "modulate up a step"), chords("Dolor", {0: "C"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - C,C.docx")

        # Assert
        assert section(result.song, 1).key is None
        assert notes_of(result) == [
            (
                NoteKind.LEFT_OUT,
                "line 8: the cue gives D and the file name C, the key already in force; "
                "no key change was applied",
            )
        ]

    def test_a_capo_name_has_no_second_key_for_a_distance(self) -> None:
        """When the name has a capo, read_chart should move the key by the distance.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Chorus", "modulate up a step"), chords("Dolor", {0: "D"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - Bb (C capo 3).docx")

        # Assert
        assert result.song.key == "Bb"
        assert section(result.song, 1).key == "C"

    def test_a_cue_naming_nothing_is_kept_and_noted(self) -> None:
        """When a cue names no key and no distance, read_chart should keep it and say so.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), note("modulate & repeat"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines[-1] == Line(LineKind.COMMENT, text="modulate & repeat")
        assert section(result.song, 1).key is None
        assert notes_of(result) == [
            (
                NoteKind.LEFT_OUT,
                "line 7: a key change that names no key or distance was not applied; "
                "add {key: ...} before the section that changes",
            )
        ]

    def test_a_bare_cue_on_a_two_key_name_leaves_out_the_two_keys_note(self) -> None:
        """When a ``C,D`` chart has only a bare cue, read_chart should give the bare cue's note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem"), note("key change"), ccli()),
        )

        # Act
        result = imported(document, "Lorem - C,D.docx")

        # Assert
        assert [text for _, text in notes_of(result)] == [
            "line 7: a key change that names no key or distance was not applied; "
            "add {key: ...} before the section that changes"
        ]

    def test_a_cue_inside_a_line_of_words_is_noted_and_kept(self) -> None:
        """When a cue is an annotation on a lyric line, read_chart should note it and keep it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem", {0: "G"}),
                lyric("Lorem", "modulate up a step"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song, 1).key is None
        assert any(mark.annotation for mark in section(result.song).lines[0].chords)
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert "Verse 1" in notes_of(result)[0][1]

    def test_the_note_for_a_cue_inside_a_line_says_how_to_write_the_change(self) -> None:
        """When a cue sits inside a line of words, read_chart should say how to write it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem", {0: "G"}),
                lyric("Lorem", "modulate up a step"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert notes_of(result)[0][1].endswith(
            "it stays an annotation; to write it, end the section there, add {key: ...}, "
            "and give the rest the same label"
        )

    def test_chords_after_a_cue_in_its_section_are_read_in_the_old_key(self) -> None:
        """When chords follow a distance cue in the same section, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem", {0: "1"}), lyric("Lorem"),
                note("modulate up a step"), chords("Dolor", {0: "1"}), lyric("Dolor"), spacer(),
                label("Verse 2"), lyric("Amet"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        assert section(result.song).lines[-1] == lyric_line("Dolor", (0, "C"))
        assert section(result.song, 1).key == "D"
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_two_distance_cues_add_up(self) -> None:
        """When a chart goes up a step twice, read_chart should put the third section a key higher.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Verse 2", "modulate up a step"), lyric("Dolor"), spacer(),
                label("Verse 3", "modulate up a step"), lyric("Amet"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert [item.key for item in sections_of(result.song)] == [None, "A", "B"]

    def test_a_chord_only_line_after_a_cue_in_its_section_is_noted(self) -> None:
        """When a chord-only line follows a distance cue in its section, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), note("modulate up a step"),
                chord_line("G"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.GUESSED]

    def test_the_old_key_note_does_not_promise_a_next_section(self) -> None:
        """When chords follow a cue and no section follows, the notes should not contradict.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), note("modulate up a step"),
                chords("Dolor", {0: "G"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert notes_of(result) == [
            (
                NoteKind.GUESSED,
                "line 8: chords after a key change in the same section were read in the old key",
            ),
            (NoteKind.LEFT_OUT, "a key change to A with no section after it"),
        ]

    def test_a_cue_in_the_middle_of_a_comment_leaves_one_space(self) -> None:
        """When a cue stands inside a comment, read_chart should join the two sides with one space.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"),
                note("lorem, modulate up a step, ipsum"), spacer(),
                label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines[-1] == Line(LineKind.COMMENT, text="lorem ipsum")

    @pytest.mark.parametrize(
        "cue", ["modulate to G", "modulate up 12 half steps", "modulate to Em"]
    )
    def test_a_cue_landing_on_the_key_in_force_is_not_applied(self, cue: str) -> None:
        """When a cue lands on the key already in force, read_chart should keep it and note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                label("Chorus", cue), chords("Dolor", {0: "G"}), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song, 1).key is None
        assert section(result.song, 1).lines[0] == Line(LineKind.COMMENT, text=cue)
        assert notes_of(result) == [
            (
                NoteKind.LEFT_OUT,
                "line 8: a key change to G, the key already in force, was not applied",
            )
        ]

    def test_a_cue_in_a_note_between_sections_changes_the_next_section(self) -> None:
        """When a distance cue is a note between sections, read_chart should change the next one.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), lyric("Lorem"), spacer(),
                note("modulate down a whole step"), label("Verse 2"), lyric("Dolor"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document)

        # Assert
        assert section(result.song, 1).key == "F"
        assert notes_of(result) == []

    def test_two_cues_on_a_numbers_chart_add_up(self) -> None:
        """When a numbers chart goes up a step twice, read_chart should read each in its key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem", {0: "1"}), lyric("Lorem"), spacer(),
                label("Verse 2", "modulate up a step"), chords("Dolor", {0: "1"}), lyric("Dolor"),
                spacer(),
                label("Verse 3", "modulate up a step"), chords("Amet", {0: "1"}), lyric("Amet"),
            ),
            ccli(),
        )  # fmt: skip

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="C")

        # Assert
        assert [item.key for item in sections_of(result.song)] == [None, "D", "E"]
        assert section(result.song, 2).lines[0] == lyric_line("Amet", (0, "E"))

    def test_a_bare_cue_with_no_section_after_it_is_noted_once(self) -> None:
        """When a bare cue ends the chart, read_chart should give only the not-applied note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem"), spacer(), note("key change")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert "names no key or distance" in notes_of(result)[0][1]

    def test_a_named_key_on_a_numbers_chart_is_kept_and_noted(self) -> None:
        """When a numbers chart says ``modulate to E``, read_chart should keep the cue and note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus", "modulate to E"), chords("Dolor", {0: "1"}), lyric("Dolor")),
            ccli(),
        )

        # Act
        result = imported(document, "Lorem - #.docx", numbers_key="G")

        # Assert
        assert section(result.song).key is None
        assert section(result.song).lines[0] == Line(LineKind.COMMENT, text="modulate to E")
        assert notes_of(result) == [
            (
                NoteKind.LEFT_OUT,
                "line 5: the key change on a numbers chart is not carried into the source",
            )
        ]

    @pytest.mark.usefixtures("lorem_license")
    def test_a_numbers_chart_with_a_distance_cue_builds_again_with_the_same_numbers(self) -> None:
        """When a numbers chart with a distance cue is built, it should print the cue and numbers.

        Function under test: :func:`songsheets.compose.numbers_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"), chords("Lorem ipsum", {0: "1"}), lyric("Lorem ipsum"), spacer(),
                label("Verse 2", "modulate up a step"),
                chords("Dolor sit", {0: "1"}), lyric("Dolor sit"),
            ),
            ccli(),
        )  # fmt: skip
        song = imported(document, "Lorem - #.docx", numbers_key="C").song

        # Act
        built = compose.numbers_chart(song)

        # Assert
        printed = [
            "".join(run.text for run in line.runs)
            for paragraph in built.document.paragraphs
            for line in paragraph.lines
        ]
        assert any("modulate up a whole step" in text for text in printed)
        assert [text for text in printed if text.strip() == "1"] == ["1", "1"]

    @pytest.mark.parametrize(
        ("cue", "key"),
        [
            ("modulate to F#", "F#"),
            ("Modulate to F#;", "F#"),
            ("modulate to C#m", "E"),
            ("modulate to Bb", "Bb"),
            ("modulate to E" + FLAT_SIGN, "Eb"),
            ("modulate to F" + SHARP_SIGN, "F#"),
            ("modulate to B" + FLAT_SIGN + "m", "Db"),
        ],
    )
    def test_a_sharp_or_flat_key_is_read_whole(self, cue: str, key: str) -> None:
        """When a ``modulate to`` cue names a sharp or flat key, read_chart should read it whole.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus", cue), chords("Dolor", {0: "D"}), lyric("Dolor")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).key == key
        assert all(line.kind is not LineKind.COMMENT for line in section(result.song).lines)

    @pytest.mark.parametrize("cue", ["modulate to a higher key", "modulate to e flat"])
    def test_a_lowercase_word_after_modulate_to_is_not_a_key(self, cue: str) -> None:
        """When the word after ``modulate to`` is lowercase, read_chart should not read a key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus", cue), chords("Dolor", {0: "D"}), lyric("Dolor")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).key is None

    def test_a_no_chord_mark_does_not_decide_the_spelling(self) -> None:
        """When a letters chart starts with ``N.C.``, read_chart should still read letters.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem Ipsum\nKey: G\n\nVerse\nN.C.   G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.numbers is False
        assert section(result.song).lines == (lyric_line("Lorem ipsum", (0, "N.C."), (7, "G")),)

    def test_a_line_after_the_ccli_line_is_noted_by_line(self) -> None:
        """When a line follows the CCLI line, read_chart should note it was not placed.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), ccli(), spacer(), lyric("Dolor"))

        # Act
        result = imported(document)

        # Assert
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "line 9: a line after the CCLI line that was not placed")
        ]

    def test_an_earlier_ccli_line_in_the_body_is_noted_by_line(self) -> None:
        """When the body holds a CCLI line before the last one, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem")),
            ccli(),
            spacer(),
            label("Verse 2"),
            lyric("Dolor"),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse 1", "Verse 2"]
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "line 7: an earlier CCLI line was not kept")
        ]

    def test_a_key_change_with_no_section_after_it_is_noted(self) -> None:
        """When a chart ends with a ``modulate to`` note, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Chorus"), lyric("Lorem")), spacer(), note("modulate to A"), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "a key change to A with no section after it")
        ]

    def test_an_authors_line_wins_over_the_ccli_authors(self) -> None:
        """When a chart has authors and a CCLI ``w. by``, read_chart should keep the authors line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = f"CCLI Song # 0000000 w. by Amet Lorem {chr(0xA9)} 0000 Lorem CCLI License # 00000"
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), ccli(line))

        # Act
        result = imported(document)

        # Assert
        assert result.song.composer == "Dolor Sit"

    def test_a_blank_line_closes_the_section(self) -> None:
        """When words follow a blank line with no new label, read_chart should not join them.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Chorus"), lyric("Lorem"), spacer(), lyric("Ipsum")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Chorus", "Verse"]
        assert notes_of(result) == [
            (NoteKind.GUESSED, "line 8: words outside any section put in a Verse")
        ]

    def test_a_file_that_starts_with_a_label_has_no_title(self) -> None:
        """When the first line is a section label, read_chart should not take it as the title.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Verse\nG     C\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.title is None
        assert [item.label for item in sections_of(result.song)] == ["Verse"]
        assert (NoteKind.GUESSED, "line 1: the file starts with a section label, not a title") in (
            notes_of(result)
        )

    def test_a_title_that_starts_with_a_section_word_is_still_the_title(self) -> None:
        """When a house chart title starts with a section word, read_chart should keep the header.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Bridge Lorem Ipsum"),
            authors("Dolor Sit"),
            roadmap("V1-C", tempo="64", key="G"),
            spacer(),
            label("Verse 1"),
            lyric("Lorem ipsum"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.title == "Bridge Lorem Ipsum"
        assert result.song.composer == "Dolor Sit"
        assert result.song.roadmap == "V1-C"
        assert result.song.key == "G"

    def test_a_header_line_that_starts_with_a_section_word_does_not_end_the_header(self) -> None:
        """When a bold header line starts with a section word, read_chart should read on.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem Ipsum"),
            authors("Dolor Sit"),
            label("Bridge Lorem"),
            roadmap("V1-C", tempo="64", key="G"),
            spacer(),
            label("Verse 1"),
            lyric("Lorem ipsum"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.roadmap == "V1-C"
        assert result.song.key == "G"
        assert [item.label for item in sections_of(result.song)] == ["Verse 1"]
        assert (NoteKind.LEFT_OUT, "line 3: a header line that was not placed") in notes_of(result)

    def test_a_label_line_ends_the_header(self) -> None:
        """When a real label line follows the title, read_chart should start the body there.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem Ipsum"),
            label("Verse 1"),
            lyric("Lorem ipsum"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.title == "Lorem Ipsum"
        assert [item.label for item in sections_of(result.song)] == ["Verse 1"]

    def test_a_file_that_starts_with_a_chord_line_has_no_title(self) -> None:
        """When the first line is a chord line, read_chart should not take it as the title.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "G     C\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.title is None
        assert (NoteKind.GUESSED, "line 1: the file starts with a chord line, not a title") in (
            notes_of(result)
        )

    def test_a_title_and_authors_line_with_brackets_are_changed_and_noted_by_field(self) -> None:
        """When the title and authors hold brackets or braces, read_chart should use parentheses.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem [Ipsum]"),
            authors("Dolor {Sit}"),
            roadmap("V1-C"),
            spacer(),
            label("Verse 1"),
            lyric("Lorem"),
            spacer(),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert (result.song.title, result.song.composer) == ("Lorem (Ipsum)", "Dolor (Sit)")
        assert notes_of(result) == [
            (NoteKind.CHANGED, "the title line held brackets or braces; changed to parentheses"),
            (NoteKind.CHANGED, "the composer line held brackets or braces; changed to parentheses"),
        ]

    def test_a_lyric_line_with_brackets_is_changed_and_noted_by_place(self) -> None:
        """When a lyric line holds brackets or braces, read_chart should go on and note the place.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), lyric("Lorem [ipsum] {dolor}")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem (ipsum) (dolor)"),)
        assert notes_of(result) == [
            (NoteKind.CHANGED, "Verse 1, line 6: brackets or braces were changed to parentheses")
        ]

    def test_a_label_and_its_cue_and_a_note_with_brackets_are_changed_without_printing_words(
        self,
    ) -> None:
        """When a label, cue or note holds brackets or braces, read_chart should use parentheses.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Chorus", "lorem [ipsum]"),
                lyric("Lorem"),
                note("intro:", "dolor {sit}"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        first = section(result.song)
        assert first.lines[0] == Line(LineKind.COMMENT, text="lorem (ipsum)")
        assert first.lines[2] == Line(LineKind.COMMENT, text="intro: dolor (sit)")
        assert [text for _, text in notes_of(result)] == [
            "line 5: brackets or braces were changed to parentheses",
            "Chorus, line 7: brackets or braces were changed to parentheses",
        ]

    def test_a_label_with_brackets_is_changed_and_never_printed(self) -> None:
        """When an unknown label has brackets, read_chart should change them and note the line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Lorem [ipsum] dolor"), lyric("Sit")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).label == "Lorem (ipsum) dolor"
        assert [text for _, text in notes_of(result)] == [
            "line 5: brackets or braces were changed to parentheses",
            "the label on line 5 is unknown; kept as written",
        ]

    def test_no_ccli_line_and_an_extra_header_line(self) -> None:
        """When the CCLI line is missing or a header line is extra, read_chart should note both.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem"),
            authors("Dolor Sit"),
            lyric("Lorem ipsum"),
            roadmap("V1-C"),
            spacer(),
            label("Verse 1"),
            lyric("Lorem"),
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.body == (Section(SectionKind.VERSE, "Verse 1", (lyric_line("Lorem"),)),)
        assert result.song.roadmap == "V1-C"
        assert notes_of(result) == [
            (NoteKind.LEFT_OUT, "line 3: a header line that was not placed"),
            (NoteKind.LEFT_OUT, "CCLI line not read: the file has none"),
        ]

    def test_a_ccli_line_in_an_unknown_shape_is_left_out_whole(self) -> None:
        """When the CCLI line cannot be read, read_chart should keep nothing from it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(label("Verse 1"), lyric("Lorem")), spacer(), ccli("CCLI Lorem 0000")
        )

        # Act
        result = imported(document)

        # Assert
        assert (result.song.ccli, result.song.copyright) == (None, None)
        assert notes_of(result) == [(NoteKind.LEFT_OUT, "line 8: CCLI line not read")]

    def test_a_different_license_is_noted_without_its_number(self) -> None:
        """When the CCLI line has another license number, read_chart should note it, not print it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = f"CCLI Song # 0000000 {chr(0xA9)} 0000 Lorem Ipsum CCLI License: #99999"
        document = chart(*verse(label("Verse 1"), lyric("Lorem")), spacer(), ccli(line))

        # Act
        result = imported(document, ccli_license="00000")

        # Assert
        assert (result.song.ccli, result.song.copyright) == ("0000000", "0000 Lorem Ipsum")
        assert [kind for kind, _ in notes_of(result)] == [NoteKind.LEFT_OUT]
        assert all("99999" not in found.text for found in result.notes)

    def test_a_kept_field_holding_the_church_license_is_dropped_and_noted(self) -> None:
        """When a kept header field holds the church's license number, read_chart should drop it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("Lorem 0012345"), roadmap("V1"), spacer(), label("Verse 1"), lyric("Lorem")
        )

        # Act
        result = imported(document, ccli_license="0012345")

        # Assert
        assert result.song.title is None
        assert [kind for kind, _ in notes_of(result)][-1] is NoteKind.LEFT_OUT
        assert all("0012345" not in found.text for found in result.notes)
        assert any("title" in found.text for found in result.notes)

    def test_authors_from_the_ccli_line_when_there_is_no_authors_line(self) -> None:
        """When the chart has no authors line, read_chart should take authors from CCLI ``w. by``.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = f"CCLI Song # 0000000 w. by Dolor Sit {chr(0xA9)} 0000 Lorem CCLI License # 00000"
        document = chart(
            title("Lorem"), roadmap("V1"), spacer(), label("Verse 1"), lyric("Lorem"), ccli(line)
        )

        # Act
        result = imported(document)

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert result.song.copyright == "0000 Lorem"


def authors_with(text: str, *, bold: bool = False, parts: str = "    72 bpm") -> DocxLine:
    """Return an italic authors line with a tempo (or other parts) on the same line."""
    return DocxLine(
        runs=(Run(text, 10, bold=bold, italic=True), Run(parts, 12)),
        break_size=12,
    )


def chorus_label(*runs: Run) -> DocxLine:
    """Return a label line made of the given runs."""
    return DocxLine(runs=runs, break_size=12.0, break_bold=True)


class TestAuthorsWithTheTempo:
    """Tests of :func:`songsheets.importers.chart.read_chart` on header lines (spec section 3)."""

    @staticmethod
    def read(*header: DocxLine, loose: bool = False) -> Imported:
        """Return what read_chart gives for a title, ``header`` lines and one verse."""
        document = chart(
            title("Lorem Ipsum"), *header, spacer(), label("Verse 1"), lyric("Lorem"), ccli()
        )
        return read_loose(document) if loose else imported(document)

    def test_authors_tempo_and_a_road_map_line_are_all_kept(self) -> None:
        """When authors share a line with the tempo, read_chart should keep all three parts.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit, Amet"), roadmap("V1-C-V2-CC*"))

        # Assert
        song = result.song
        assert (song.composer, song.tempo, song.roadmap) == ("Dolor Sit, Amet", "72", "V1-C-V2-CC*")
        assert (NoteKind.LEFT_OUT, "line 3: a header line that was not placed") not in (
            notes_of(result)
        )

    def test_authors_with_a_key_field_give_the_key(self) -> None:
        """When authors share a line with ``Key: G``, read_chart should keep both.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit", parts="    Key: G"), roadmap("V1-C"))

        # Assert
        assert (result.song.composer, result.song.key, result.song.roadmap) == (
            "Dolor Sit",
            "G",
            "V1-C",
        )

    def test_a_bold_italic_line_is_not_authors_on_a_house_chart(self) -> None:
        """When a bold italic line holds a tempo, read_chart should read the tempo, not authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit", bold=True), roadmap("V1-C"))

        # Assert
        assert (result.song.composer, result.song.tempo) == (None, "72")
        assert (NoteKind.LEFT_OUT, "line 2: the text in the road map line was not read") in (
            notes_of(result)
        )

    def test_a_loose_chart_line_in_any_style_may_be_authors(self) -> None:
        """When a loose chart's line holds text and a tempo, read_chart should guess authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit"), roadmap("V1-C", key="G"), loose=True)

        # Assert
        assert (result.song.composer, result.song.tempo) == ("Dolor Sit", "72")
        assert (NoteKind.GUESSED, "line 2: read as the authors line") in notes_of(result)

    def test_a_second_authors_line_is_noted(self) -> None:
        """When authors were read with the tempo, read_chart should note a second authors line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit"), authors("Amet Consectetur"))

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert (NoteKind.LEFT_OUT, "line 3: a header line that was not placed") in (
            notes_of(result)
        )

    def test_each_thing_taken_out_of_the_authors_is_noted(self) -> None:
        """When the authors hold a capo, 3/4 and parentheses, read_chart should note each.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(authors_with("Dolor Sit capo 3 3/4 (amet)"), roadmap("V1-C"))

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert [text for kind, text in notes_of(result) if kind is NoteKind.LEFT_OUT][:3] == [
            "line 2: the capo in the authors line was not kept",
            "line 2: the time signature in the authors line was not kept",
            "line 2: the parentheses in the authors line were not kept",
        ]

    def test_authors_stop_at_the_first_bold_character_of_a_house_chart(self) -> None:
        """When a bold cue and ``Key:`` follow the authors, read_chart should keep the authors only.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = DocxLine(
            runs=(
                Run("Dolor Sit", 10, italic=True),
                Run("    72 bpm", 12),
                Run("  lorem throughout", 11, bold=True, italic=True),
                Run("  Key: G", 12, bold=True),
            ),
            break_size=12,
        )

        # Act
        result = self.read(line, roadmap("V1-C"))

        # Assert
        song = result.song
        assert (song.composer, song.tempo, song.key) == ("Dolor Sit", "72", "G")
        assert [text for _, text in notes_of(result)][:1] == [
            "line 2: bold text after the authors was not kept"
        ]
        assert not any("lorem" in text for _, text in notes_of(result))

    def test_bold_keys_after_a_key_field_are_not_authors(self) -> None:
        """When bold keys follow ``Key:``, read_chart should note them as left out, not as authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = DocxLine(
            runs=(
                Run("Dolor Sit", 10, italic=True),
                Run("    Key: ", 12),
                Run("Bb, C", 12, bold=True),
            ),
            break_size=12,
        )

        # Act
        result = self.read(line, roadmap("V1-C"))

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert (NoteKind.LEFT_OUT, "line 2: bold text after the authors was not kept") in (
            notes_of(result)
        )

    def test_a_loose_chart_has_no_bold_rule(self) -> None:
        """When a loose chart's authors line has bold text, read_chart should keep all of it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = DocxLine(
            runs=(
                Run("Dolor Sit ", 10, italic=True),
                Run("Amet", 10, bold=True),
                Run("  72 bpm", 12),
            ),
            break_size=12,
        )

        # Act
        result = self.read(line, roadmap("V1-C", key="G"), loose=True)

        # Assert
        assert result.song.composer == "Dolor Sit Amet"

    def test_each_part_comes_from_the_first_line_that_has_it(self) -> None:
        """When two header lines hold a tempo, read_chart should keep the first and note the second.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange & Act
        result = self.read(
            authors_with("Dolor Sit"),
            roadmap("V1-C", tempo="90", key="G"),
            roadmap("V1-V2"),
        )

        # Assert
        assert (result.song.tempo, result.song.roadmap, result.song.key) == ("72", "V1-C", "G")
        assert [text for _, text in notes_of(result)][:2] == [
            "line 3: the tempo was already read from an earlier line",
            "line 4: the road map was already read from an earlier line",
        ]


class TestStarredLabels:
    """Tests of :func:`songsheets.importers.chart.read_chart` on a ``*`` after a label word."""

    @staticmethod
    def read(line: DocxLine) -> Imported:
        """Return what read_chart gives for a chart with one section opened by ``line``."""
        return imported(chart(*verse(line, lyric("Lorem")), ccli()))

    def test_an_italic_star_after_a_label_belongs_to_the_label(self) -> None:
        """When a bold label is followed by an italic ``*``, read_chart should label it ``Chorus*``.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = chorus_label(Run("Chorus", 12, bold=True), Run("*", 12, italic=True))

        # Act
        result = self.read(line)

        # Assert
        assert section(result.song).label == "Chorus*"
        assert section(result.song).lines == (lyric_line("Lorem"),)

    def test_a_cue_straight_after_the_star_is_kept(self) -> None:
        """When an italic ``*2x`` follows a label, read_chart should split the star from the cue.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = chorus_label(Run("Chorus", 12, bold=True), Run("*2x", 12, italic=True))

        # Act
        result = self.read(line)

        # Assert
        assert section(result.song).label == "Chorus*"
        assert section(result.song).lines[0] == Line(LineKind.COMMENT, text="2x")

    def test_a_cue_after_the_star_is_kept(self) -> None:
        """When an italic cue follows the star, read_chart should keep the cue as a comment.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        line = chorus_label(Run("Chorus", 12, bold=True), Run("* cresc.", 12, italic=True))

        # Act
        result = self.read(line)

        # Assert
        assert section(result.song).label == "Chorus*"
        assert section(result.song).lines[0] == Line(LineKind.COMMENT, text="cresc.")


NUMBERED = "numbered line"
LOOKS_LIKE_CHORDS = (
    "looks like a chord line but was read as words; an item on it is not a chord this tool knows"
)


def numbered_notes(result: Imported) -> list[str]:
    """Return the text of each note that speaks of a numbered line."""
    return [found.text for found in result.notes if NUMBERED in found.text]


def bold_numbered(text: str, *, italic: bool = False) -> DocxLine:
    """Return a numbered verse line in bold (and italic when ``italic``), as a user's chart has."""
    return DocxLine(runs=(Run(text, 12.0, bold=True, italic=italic),), break_size=12.0)


class TestNumberedVerseLines:
    """Tests of :func:`songsheets.importers.chart.read_chart` on numbered verse lines."""

    def test_a_numbered_line_under_a_chord_line_starts_its_verse(self) -> None:
        """When a numbered line is under a chord line, read_chart should start that verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G     C\n3. Lorem ipsum dolor\n"

        # Act
        result = read_text(text)

        # Assert
        verse = section(result.song)
        assert verse.label == "Verse 3"
        assert verse.kind is SectionKind.VERSE
        assert verse.lines == (lyric_line("Lorem ipsum dolor", (0, "G"), (6, "C")),)

    def test_a_numbered_line_under_a_blank_line_starts_its_verse(self) -> None:
        """When a numbered line is under a blank line, read_chart should start that verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\n3. Lorem ipsum\n\n4. Dolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse 3", "Verse 4"]
        assert section(result.song, 1).lines[0].lyric == "Dolor sit"

    def test_a_number_with_two_digits_is_read(self) -> None:
        """When a verse is numbered 10, read_chart should label it Verse 10.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n    G\n10. Lorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert section(result.song).label == "Verse 10"
        assert section(result.song).lines[0].lyric == "Lorem ipsum"

    @pytest.mark.parametrize(
        ("bold", "italic"),
        [(False, False), (True, False), (True, True)],
        ids=["regular", "bold", "bold italic"],
    )
    def test_a_numbered_line_in_any_type_is_words_under_a_chord_line(
        self, *, bold: bool, italic: bool
    ) -> None:
        """When a numbered line under a chord line is regular, bold or bold italic, it is words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        numbered = DocxLine(
            runs=(Run("3. Lorem ipsum dolor", 12.0, bold=bold, italic=italic),), break_size=12.0
        )
        document = chart(*verse(chords("3. Lorem ipsum dolor", {3: "G", 9: "C"}), numbered), ccli())

        # Act
        result = imported(document)

        # Assert
        verse_read = section(result.song)
        assert verse_read.label == "Verse 3"
        assert verse_read.lines[0].lyric == "Lorem ipsum dolor"
        assert [(mark.index, mark.text) for mark in verse_read.lines[0].chords] == [
            (0, "G"),
            (6, "C"),
        ]
        assert verse_read.lines[0].lead_in is None
        assert len(numbered_notes(result)) == 1

    @pytest.mark.parametrize("italic", [False, True], ids=["bold", "bold italic"])
    def test_a_numbered_line_under_a_blank_line_on_a_house_chart_starts_its_verse(
        self, *, italic: bool
    ) -> None:
        """When a bold numbered line follows a blank on a house chart, it starts its verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                chord_line("G"),
                lyric("Lorem ipsum"),
                spacer(),
                bold_numbered("4. Dolor sit", italic=italic),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse", "Verse 4"]
        assert section(result.song, 1).lines[0].lyric == "Dolor sit"

    def test_a_chord_over_the_number_goes_to_the_first_letter_and_is_not_a_lead_in(self) -> None:
        """When a chord stands over the number, read_chart should put it on the first letter.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(chords("3. Lorem ipsum", {0: "G", 9: "C"}), bold_numbered("3. Lorem ipsum")),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        line = section(result.song).lines[0]
        assert line.lead_in is None
        assert [(mark.index, mark.text) for mark in line.chords] == [(0, "G"), (6, "C")]

    def test_a_note_above_the_numbered_line_becomes_the_first_comment(self) -> None:
        """When a bold italic cue is above a numbered line, it should be the verse's first comment.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        cue = DocxLine(runs=(Run("softly", 12.0, italic=True),), break_size=12.0)
        document = chart(
            *verse(
                chord_line("G"),
                lyric("Lorem ipsum"),
                spacer(),
                cue,
                bold_numbered("4. Dolor sit", italic=True),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        opened = section(result.song, 1)
        assert opened.label == "Verse 4"
        assert opened.lines[0] == Line(kind=LineKind.COMMENT, text="softly")
        assert opened.lines[1].lyric == "Dolor sit"
        assert [item for item in result.song.body if isinstance(item, Line)] == []

    def test_a_chord_note_above_a_numbered_line_on_a_house_chart_is_kept_with_it(self) -> None:
        """When a note line is above a numbered line, it should be inside that verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                note("intro:", "softly"),
                bold_numbered("2. Lorem ipsum"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        opened = section(result.song)
        assert opened.label == "Verse 2"
        assert opened.lines[0].kind is LineKind.COMMENT

    def test_one_note_per_file_says_the_numbers_were_left_out(self) -> None:
        """When several lines are numbered, read_chart should say so in one note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\n1. Lorem ipsum\n\n   C\n2. Dolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert len(numbered_notes(result)) == 1
        (note_text,) = numbered_notes(result)
        assert note_text.startswith("line 4: ")

    def test_a_ccli_line_with_a_number_is_not_a_verse_line(self) -> None:
        """When a line is numbered but is a CCLI line, read_chart should not start a verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nChorus\n   G\nLorem ipsum\n\n1. CCLI Song # 0000000\n"

        # Act
        result = read_text(text)

        # Assert
        assert numbered_notes(result) == []
        assert [item.label for item in sections_of(result.song)] == ["Chorus", "Verse"]

    def test_a_numbered_line_under_a_lyric_line_stays_words(self) -> None:
        """When a numbered line is directly under a lyric line, read_chart should keep it as words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n3. Dolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        verse_read = section(result.song)
        assert verse_read.label == "Verse"
        assert [line.lyric for line in verse_read.lines] == ["Lorem ipsum", "3. Dolor sit"]
        assert numbered_notes(result) == []

    def test_a_bold_numbered_line_under_a_lyric_line_on_a_house_chart_stays_as_it_was(self) -> None:
        """When a bold numbered line follows a lyric line, read_chart should not start a verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(chord_line("G"), lyric("Lorem ipsum"), bold_numbered("3. Dolor sit")), ccli()
        )

        # Act
        result = imported(document)

        # Assert
        assert numbered_notes(result) == []
        assert "Verse 3" not in [item.label for item in sections_of(result.song)]

    def test_a_key_change_cue_above_a_numbered_line_applies_to_its_verse(self) -> None:
        """When a key cue is above a numbered line, the verse should open in the new key.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        cue = DocxLine(runs=(Run("modulate to A", 12.0, italic=True),), break_size=12.0)
        document = chart(
            *verse(
                chord_line("G"),
                lyric("Lorem ipsum"),
                spacer(),
                cue,
                bold_numbered("4. Dolor sit"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song, 1).key == "A"


class TestUnlabeledVerses:
    """Tests of :func:`songsheets.importers.chart.read_chart` on charts with no label."""

    def test_two_blocks_with_no_label_are_numbered_and_noted_as_a_guess(self) -> None:
        """When no label is written and two blocks have words, read_chart should number them.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n\n   C\nDolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse 1", "Verse 2"]
        guesses = [found for found in result.notes if found.kind is NoteKind.GUESSED]
        assert [found.text for found in guesses] == [
            "lines 4 and 7: words with no label were named Verse 1 to Verse 2 in file order; "
            "this is a guess"
        ]

    def test_one_block_with_no_label_stays_a_verse(self) -> None:
        """When no label is written and one block has words, read_chart should call it Verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse"]
        assert (
            NoteKind.GUESSED,
            "line 4: words outside any section put in a Verse",
        ) in notes_of(result)

    def test_a_block_beside_a_label_stays_a_verse(self) -> None:
        """When a chart has a label, read_chart should leave an unlabeled block named Verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nChorus\n   G\nLorem ipsum\n\n   C\nDolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Chorus", "Verse"]

    def test_numbered_verses_beside_an_unlabeled_block_leave_it_a_verse(self) -> None:
        """When a numbered verse is a label, read_chart should leave an unlabeled block a Verse.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n\n   C\n2. Dolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse", "Verse 2"]


class TestLooksLikeChords:
    """Tests of the note on a line of words that looks like a chord line."""

    def test_a_line_with_an_item_that_is_no_known_chord_is_noted(self) -> None:
        """When most of a words line is chords but one item is not, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n5(sus7) 1 4\n"

        # Act
        result = read_text(text)

        # Assert
        assert (NoteKind.GUESSED, f"line 5: {LOOKS_LIKE_CHORDS}") in notes_of(result)

    @pytest.mark.parametrize(
        "words",
        ["Lorem", "A lorem ipsum dolor sit", "Lorem ipsum dolor"],
        ids=["one word", "one chord word in five", "no chord word"],
    )
    def test_ordinary_words_are_not_noted(self, words: str) -> None:
        """When a words line is short or mostly words, read_chart should not note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"Lorem\n\n   G\nLorem ipsum\n{words}\n"

        # Act
        result = read_text(text)

        # Assert
        assert all(LOOKS_LIKE_CHORDS not in found.text for found in result.notes)

    def test_a_key_line_in_the_header_is_not_noted(self) -> None:
        """When the header holds Key: G, read_chart should not note it as a chord line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\nKey: G\n\n   G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert all(LOOKS_LIKE_CHORDS not in found.text for found in result.notes)

    def test_a_line_on_a_house_chart_is_not_noted(self) -> None:
        """When a house chart's words line looks like chords, read_chart should not note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(*verse(label("Verse 1"), lyric("5(sus7) 1 4")), ccli())

        # Act
        result = imported(document)

        # Assert
        assert all(LOOKS_LIKE_CHORDS not in found.text for found in result.notes)


class TestChordLinesWithDotsAndCarets:
    """Tests of :func:`songsheets.importers.chart.read_chart` on dotted and ^ chords."""

    def test_a_loose_chord_line_ending_in_dots_is_read_and_noted_once(self) -> None:
        """When a plain chord line has dotted chords, read_chart should drop and note the dots.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nG...  C...\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem ipsum", (0, "G"), (6, "C")),)
        dots = [found.text for found in result.notes if "trailing dots" in found.text]
        assert dots == ["Verse, line 4: trailing dots were left out"]

    def test_a_house_chord_line_ending_in_dots_is_read_and_noted_once(self) -> None:
        """When a bold chord line ends in dots, read_chart should drop and note the dots.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            *verse(
                label("Verse 1"),
                chords("Lorem ipsum", {0: "G", 6: "C..."}),
                lyric("Lorem ipsum"),
            ),
            ccli(),
        )

        # Act
        result = imported(document)

        # Assert
        assert section(result.song).lines == (lyric_line("Lorem ipsum", (0, "G"), (6, "C")),)
        assert sum("trailing dots" in found.text for found in result.notes) == 1

    def test_a_numbers_chart_reads_a_caret_chord(self) -> None:
        """When a numbers chart writes 5^7, read_chart should read the chord 57.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n1   5^7\nLorem ipsum\n"

        # Act
        result = read_text(text, "Lorem Ipsum - #.txt")

        # Assert
        assert [mark.text for mark in section(result.song).lines[0].chords] == ["C", "G7"]


class TestUnlabeledBlocksKeepTheirNamesInNotes:
    """Tests of the place a note names inside a renamed unlabeled block."""

    def test_a_note_inside_the_second_block_names_verse_2(self) -> None:
        """When blocks are numbered, read_chart should name the number in a note made inside one.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\n\n    C\nDolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        moved = [found.text for found in result.notes if "moved to the nearest" in found.text]
        assert moved == ["Verse 2, line 7: 1 chord moved to the nearest syllable"]
        assert all("Verse, line" not in found.text for found in result.notes)


class TestNumberedLineContinuesItsLabel:
    """Tests of a numbered line under a label that already says the same number."""

    @pytest.mark.parametrize("cue", [True, False], ids=["with a cue", "without a cue"])
    @pytest.mark.parametrize("over", [True, False], ids=["chord line above", "no chord line"])
    def test_a_numbered_line_continues_a_section_labeled_with_its_number(
        self, *, cue: bool, over: bool
    ) -> None:
        """When a Verse 3 section holds no words yet, a 3. line should continue it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        cue_line = DocxLine(runs=(Run("softly", 12.0, italic=True),), break_size=12.0)
        body = [label("Verse 3")]
        if cue:
            body.append(cue_line)
        if over:
            body.append(chords("3. Lorem ipsum", {3: "G"}))
        body.append(bold_numbered("3. Lorem ipsum"))
        document = chart(*verse(*body), ccli())

        # Act
        result = imported(document)

        # Assert
        (only,) = sections_of(result.song)
        assert only.label == "Verse 3"
        words = [line for line in only.lines if line.kind is LineKind.LYRIC]
        assert [line.lyric for line in words] == ["Lorem ipsum"]
        assert (only.lines[0].kind is LineKind.COMMENT) is cue

    def test_a_numbered_line_after_words_starts_a_new_section(self) -> None:
        """When a Verse 3 section already holds words, a 3. line should open another.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nVerse 3\n   G\nLorem ipsum\n\n3. Dolor sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse 3", "Verse 3"]


class TestBarsAloneAreNotChords:
    """Tests of the looks-like-chords note on lines with no real chord."""

    def test_a_line_of_bars_is_not_noted(self) -> None:
        """When a words line holds only bars, read_chart should not note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n   G\nLorem ipsum\nLorem | |\n"

        # Act
        result = read_text(text)

        # Assert
        assert all(LOOKS_LIKE_CHORDS not in found.text for found in result.notes)


FOLDER = "Lorem Ipsum"
REMARK_NOTE = "lines 1 and 2: a remark in parentheses was left out"


def kinds(result: Imported, kind: NoteKind) -> list[str]:
    """Return the text of each note of one kind."""
    return [found.text for found in result.notes if found.kind is kind]


class TestCreditsOnSeveralLines:
    """Tests of the credits at the end of a chart, read together."""

    def test_credits_on_three_lines_are_read_together(self) -> None:
        """When the CCLI number, authors and copyright stand on three lines, all should be read.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        sign = chr(0xA9)
        text = f"Lorem\n\nG\nLorem ipsum\n\nCCLI Song # 0000000\nDolor Sit\n{sign} 0000 Amet\n"

        # Act
        song = read_text(text).song

        # Assert
        assert (song.ccli, song.composer, song.copyright) == ("0000000", "Dolor Sit", "0000 Amet")

    def test_credits_stay_out_of_the_body(self) -> None:
        """When the credits follow the words, read_chart should keep them out of every section.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n  G\nLorem ipsum\n\nCCLI Song # 0000000\nDolor Sit\n(c) 0000 Amet"

        # Act
        song = read_text(text).song

        # Assert
        (only,) = sections_of(song)
        assert [line.lyric for line in only.lines] == ["Lorem ipsum"]

    def test_credits_on_one_line_are_read_as_before(self) -> None:
        """When the CCLI number and copyright stand on one line, both should be read.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"Lorem\n\n  G\nLorem ipsum\n\nCCLI Song # 0000000 {chr(0xA9)} 0000 Amet\n"

        # Act
        song = read_text(text).song

        # Assert
        assert (song.ccli, song.composer, song.copyright) == ("0000000", None, "0000 Amet")

    def test_an_earlier_ccli_line_is_noted_and_the_last_credits_are_read(self) -> None:
        """When a CCLI line has chords after it, read_chart should note it and read the later one.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = (
            "Lorem\nCCLI Song # 1111111\n\n  G\nLorem ipsum\n\n"
            f"CCLI Song # 0000000\n{chr(0xA9)} 0000 Amet\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert (result.song.ccli, result.song.copyright) == ("0000000", "0000 Amet")
        assert "line 2: an earlier CCLI line was not kept" in kinds(result, NoteKind.LEFT_OUT)

    @pytest.mark.parametrize(
        ("later", "note"),
        [
            (f"{chr(0xA9)} 2010 Ipsum Press", "line 8: a second copyright was not kept"),
            (
                f"CCLI Song # 7654321 {chr(0xA9)} 2010 Ipsum Press",
                "line 8: a second song number and copyright was not kept",
            ),
            ("CCLI Song # 7654321", "line 8: a second song number was not kept"),
        ],
    )
    def test_a_later_credits_line_that_differs_from_what_is_kept_is_noted(
        self, later: str, note: str
    ) -> None:
        """When a later credits line holds another number or copyright, read_chart should note it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        sign = chr(0xA9)
        text = (
            f"Lorem\n\n  G\nLorem ipsum\n\nCCLI Song # 1234567\n{sign} 2000 Lorem Music\n{later}\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert (result.song.ccli, result.song.copyright) == ("1234567", "2000 Lorem Music")
        assert kinds(result, NoteKind.LEFT_OUT) == [note]

    def test_a_later_credits_line_that_repeats_what_is_kept_prints_nothing(self) -> None:
        """When a later credits line repeats the kept number and copyright, read_chart is silent.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        sign = chr(0xA9)
        text = (
            "Lorem\n\n  G\nLorem ipsum\n\nCCLI Song # 1234567\n"
            f"{sign} 2000 Lorem Music\nCCLI Song # 1234567 {sign} 2000 Lorem Music\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert kinds(result, NoteKind.LEFT_OUT) == []

    def test_a_line_about_permission_is_not_taken_as_authors(self) -> None:
        """When the line after the CCLI line speaks of permission, it should not be the authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\n  G\nLorem ipsum\n\nCCLI Song # 0000000\nUsed by permission\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        assert "line 7: a line after the CCLI line that was not placed" in kinds(
            result, NoteKind.LEFT_OUT
        )

    def test_two_possible_authors_lines_are_both_noted_and_neither_taken(self) -> None:
        """When two lines could be the authors, read_chart should take neither and note both.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nCCLI Song # 0000000\nDolor Sit\nAmet Elit\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        not_placed = kinds(result, NoteKind.LEFT_OUT)
        assert "line 8: a line after the CCLI line that was not placed" in not_placed
        assert "line 9: a line after the CCLI line that was not placed" in not_placed

    def test_authors_in_the_header_win_over_the_credits(self) -> None:
        """When the header gave authors, the line after the CCLI line should only be noted.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\nAmet Elit\n\n  G\nLorem ipsum\n\nCCLI Song # 0000000\nDolor Sit\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer == "Amet Elit"
        assert "line 8: a line after the CCLI line that was not placed" in kinds(
            result, NoteKind.LEFT_OUT
        )

    @pytest.mark.parametrize(
        "credits",
        [
            "CCLI Song # 0000000\nCCLI License # 99999\n",
            "CCLI Song # 0000000\nLicense # 99999\n",
            f"CCLI Song # 0000000\n{chr(0xA9)} 0000 Amet CCLI License # 99999\n",
        ],
        ids=["own line", "as authors", "after the copyright"],
    )
    def test_the_license_number_never_reaches_the_source_or_a_note(self, credits: str) -> None:
        """When the credits hold the church's license number, it should appear nowhere.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"Lorem\n\n  G\nLorem ipsum\n\n{credits}"

        # Act
        result = read_text(text, ccli_license="99999")

        # Assert
        assert "99999" not in write(result.song)
        assert all("99999" not in str(found) for found in result.notes)


class TestRemarkAtTheTopOfATextFile:
    """Tests of a parenthesized remark where a text file's title would be."""

    @pytest.mark.parametrize(
        ("top", "note"),
        [
            ("(Lorem ipsum)\n", "line 1: a remark in parentheses was left out"),
            ("(Lorem\nipsum)\n", REMARK_NOTE),
        ],
        ids=["closed on line 1", "closed on line 2"],
    )
    def test_a_closed_remark_is_left_out_and_the_folders_name_is_the_title(
        self, top: str, note: str
    ) -> None:
        """When the first lines are a closed remark, the title should be the folder's name.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"{top}\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text, song_name=FOLDER)

        # Assert
        assert result.song.title == FOLDER
        assert [text for text in kinds(result, NoteKind.LEFT_OUT) if "remark" in text] == [note]

    def test_the_header_is_read_from_the_line_after_the_remark(self) -> None:
        """When a remark is closed, the next header line should be read as usual.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "(Lorem ipsum)\nV1-C   72 bpm   Key: G\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        song = read_text(text, song_name=FOLDER).song

        # Assert
        assert (song.tempo, song.roadmap, song.key) == ("72", "V1-C", "G")

    def test_a_remark_followed_at_once_by_a_label_leaves_every_verse_read(self) -> None:
        """When a label follows the remark at once, read_chart should still read every section.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "(Lorem ipsum)\nVerse 3\n  G\nLorem ipsum\n\nVerse 4\n  C\nDolor sit\n"

        # Act
        result = read_text(text, song_name=FOLDER)

        # Assert
        assert [item.label for item in sections_of(result.song)] == ["Verse 3", "Verse 4"]
        assert result.song.title == FOLDER

    @pytest.mark.parametrize(
        "rest",
        ["\n  G\nLorem ipsum\n", "  G\nLorem ipsum\n", "Chorus\n  G\nLorem ipsum\n"],
        ids=["blank line", "chord line", "label"],
    )
    def test_a_remark_never_closed_stops_at_the_first_line_that_ends_it(self, rest: str) -> None:
        """When the parenthesis is never closed, the remark should end before the first stop.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"(Lorem ipsum\ndolor sit\n{rest}"

        # Act
        result = read_text(text, song_name=FOLDER)

        # Assert
        assert result.song.title == FOLDER
        assert REMARK_NOTE in kinds(result, NoteKind.LEFT_OUT)
        assert [line.lyric for item in sections_of(result.song) for line in item.lines] == [
            "Lorem ipsum"
        ]

    def test_a_remark_never_closed_stops_at_a_ccli_line(self) -> None:
        """When the parenthesis is never closed, the remark should end before a CCLI line.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "(Lorem ipsum\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text, song_name=FOLDER)

        # Assert
        assert "line 1: a remark in parentheses was left out" in kinds(result, NoteKind.LEFT_OUT)
        assert result.song.title == FOLDER

    def test_a_remark_stays_a_title_when_the_folders_name_is_not_given(self) -> None:
        """When no song name is given, read_chart should read the first line as the title.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "(Lorem ipsum)\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.title == "(Lorem ipsum)"

    def test_a_word_chart_whose_title_is_in_parentheses_keeps_it(self) -> None:
        """When a Word chart's title is in parentheses, read_chart should keep it as the title.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        document = chart(
            title("(Lorem Ipsum)"),
            authors("Dolor Sit"),
            roadmap("V1-C"),
            spacer(),
            label("Verse 1"),
            chords("Lorem ipsum", {0: "G"}),
            lyric("Lorem ipsum"),
            ccli(),
        )

        # Act
        result = read_chart(
            word_lines(document),
            house=True,
            kind=HOUSE,
            file_name="Lorem Ipsum - G.docx",
            options=ImportOptions(song_name="Lorem Dolor"),
        )

        # Assert
        assert result.song.title == "(Lorem Ipsum)"
        assert result.song.composer == "Dolor Sit"
        assert all("remark" not in found.text for found in result.notes)


class TestTitleTakesTheFoldersSpelling:
    """Tests of the title's spelling and capitals."""

    def test_a_title_the_folder_spells_better_takes_the_folders_spelling_and_is_noted(
        self,
    ) -> None:
        """When the folder has fewer capital small words, its spelling should be used.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem Of Ipsum\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text, song_name="Lorem of Ipsum")

        # Assert
        assert result.song.title == "Lorem of Ipsum"
        assert kinds(result, NoteKind.CHANGED) == ["the title takes the song folder's spelling"]

    def test_a_title_spelled_the_same_is_not_noted(self) -> None:
        """When the title is spelled as the folder is, read_chart should make no note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem Ipsum\n\nVerse 1\n  G\nLorem ipsum\n\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text, song_name=FOLDER)

        # Assert
        assert result.notes == ()

    def test_no_song_name_changes_nothing(self) -> None:
        """When no song name is given, read_chart should keep the title and make no note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "LOREM, IPSUM\n\nVerse 1\n  G\nLorem ipsum\n\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.title == "LOREM, IPSUM"
        assert result.notes == ()

    def test_a_capital_small_word_in_the_title_is_noted_once(self) -> None:
        """When a small word in the final title has a capital, read_chart should note it once.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem To The Ipsum\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text, song_name="Lorem To The Ipsum")

        # Assert
        assert kinds(result, NoteKind.GUESSED) == [
            'the title capitals "To"; tidy {title} if that is not wanted'
        ]

    def test_the_capitals_note_follows_the_title_finally_kept(self) -> None:
        """When the folder's spelling has no capital small word, read_chart should make no note.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem To The Ipsum\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text, song_name="Lorem to the Ipsum")

        # Assert
        assert kinds(result, NoteKind.GUESSED) == []


class TestLabelAboveANumberedLineWithACue:
    """Tests of a house label with a cue one space after it, above a numbered line."""

    def test_a_label_with_a_close_cue_is_read_above_a_numbered_line(self) -> None:
        """When Verse 3 has an italic cue one space after it, a 3. line should continue it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        close_cue = DocxLine(
            runs=(Run("Verse 3 ", 12.0, bold=True), Run("softly", 12.0, bold=True, italic=True)),
            break_size=12.0,
            break_bold=True,
        )
        document = chart(*verse(close_cue, bold_numbered("3. Lorem ipsum")), ccli())

        # Act
        result = imported(document)

        # Assert
        (only,) = sections_of(result.song)
        assert only.label == "Verse 3"
        words = [line for line in only.lines if line.kind is LineKind.LYRIC]
        assert [line.lyric for line in words] == ["Lorem ipsum"]


class TestAuthorsAboveTheCredits:
    """Tests of a text file's authors standing alone just above the CCLI line."""

    def test_a_one_line_block_above_the_credits_is_the_authors_and_not_a_verse(self) -> None:
        """When one line stands between a blank line and the CCLI line, it should be the authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = (
            "Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nDolor Sit\n"
            f"CCLI Song # 0000000\n{chr(0xA9)} 0000 Amet\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer == "Dolor Sit"
        assert [item.label for item in sections_of(result.song)] == ["Verse 1"]
        assert kinds(result, NoteKind.GUESSED) == [
            "line 7: read as the authors line; the line was taken out of the words"
        ]

    def test_a_two_line_block_above_the_credits_stays_words(self) -> None:
        """When two lines stand above the CCLI line, read_chart should keep them as words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nDolor sit\nAmet elit\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        assert len(sections_of(result.song)) == 2

    @pytest.mark.parametrize(
        "gap",
        ["\n", "\n\n", "\n\n\n"],
        ids=["no blank line", "one blank line", "two blank lines"],
    )
    def test_a_line_after_a_section_label_is_a_lyric_not_the_authors(self, gap: str) -> None:
        """When a label, blank lines and one line stand above the CCLI line, it should be words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nChorus{gap}Dolor Sit\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        words = [
            line.lyric
            for item in sections_of(result.song)
            for line in item.lines
            if line.kind is LineKind.LYRIC
        ]
        assert words == ["Lorem ipsum", "Dolor Sit"]
        assert not any(
            "read as the authors line" in text for text in kinds(result, NoteKind.GUESSED)
        )

    @pytest.mark.parametrize(
        "start",
        ["Words and music by", "Words by", "Music by", "Written by", "Text:", "Tune:"],
    )
    def test_a_credit_after_a_last_section_with_no_words_is_the_authors(self, start: str) -> None:
        """When a label has no words and a credit line follows a blank line, it should be authors.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = (
            "Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nChorus\n\n"
            f"{start} Dolor Sit\nCCLI Song # 0000000\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer == f"{start} Dolor Sit"
        assert [item.label for item in sections_of(result.song)] == ["Verse 1", "Chorus"]
        assert kinds(result, NoteKind.GUESSED) == [
            "line 9: read as the authors line; the line was taken out of the words"
        ]

    def test_a_line_starting_with_by_after_a_last_section_with_no_words_stays_a_lyric(self) -> None:
        """When a lyric line after an empty label starts with ``By``, read_chart should keep it.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = (
            "Lorem\n\nVerse 1\n  G\nLorem ipsum\n\nChorus\n\n"
            "By lorem ipsum dolor\nCCLI Song # 0000000\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        words = [
            line.lyric
            for item in sections_of(result.song)
            for line in item.lines
            if line.kind is LineKind.LYRIC
        ]
        assert words == ["Lorem ipsum", "By lorem ipsum dolor"]

    def test_authors_already_read_stay(self) -> None:
        """When the header gave authors, a line above the CCLI line should stay words.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\nAmet Elit\n\nVerse 1\n  G\nLorem ipsum\n\nDolor Sit\nCCLI Song # 0000000\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer == "Amet Elit"
        assert len(sections_of(result.song)) == 2


class TestTextFileHeader:
    """Tests of a text file's title as a Markdown heading and of a header remark."""

    @pytest.mark.parametrize(
        ("written", "title"), [("# Lorem", "Lorem"), ("##  Lorem Ipsum", "Lorem Ipsum")]
    )
    def test_the_marks_of_a_markdown_heading_are_dropped(self, written: str, title: str) -> None:
        """When the title line is a Markdown heading, read_chart should drop the # marks.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = f"{written}\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.title == title

    def test_a_header_line_in_parentheses_is_not_the_authors(self) -> None:
        """When a header line opens a parenthesis, read_chart should leave it out as not placed.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = "Lorem\n(Dolor sit)\n\nVerse 1\n  G\nLorem ipsum\n"

        # Act
        result = read_text(text)

        # Assert
        assert result.song.composer is None
        assert "line 2: a header line that was not placed" in kinds(result, NoteKind.LEFT_OUT)


class TestCcliLineInTheHeader:
    """Tests of a CCLI line with chord lines or labels after it."""

    def test_the_number_and_copyright_are_read_and_the_body_runs_to_the_end(self) -> None:
        """When the only CCLI line has sections after it, read_chart should keep every section.

        Function under test: :func:`songsheets.importers.chart.read_chart`
        """
        # Arrange
        text = (
            f"Lorem\nCCLI Song # 0000000 {chr(0xA9)} 0000 Amet\n\n"
            "Verse 1\n  G\nLorem ipsum\n\nVerse 2\n  C\nDolor sit\n"
        )

        # Act
        result = read_text(text)

        # Assert
        assert (result.song.ccli, result.song.copyright) == ("0000000", "0000 Amet")
        assert [item.label for item in sections_of(result.song)] == ["Verse 1", "Verse 2"]
        assert all("not placed" not in found.text for found in result.notes)

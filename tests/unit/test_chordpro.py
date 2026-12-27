"""Unit tests for songsheets.chordpro (Lorem Ipsum examples only)."""

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from hypothesis import event, given, reject, settings
from hypothesis import strategies as st

from songsheets.chordpro import (
    ChordMark,
    ChordProError,
    Extra,
    Line,
    LineKind,
    Section,
    SectionKind,
    Song,
    default_label,
    read,
    read_file,
    write,
)


def _cho(*lines: str) -> str:
    """Join lines into ChordPro text that ends with a newline."""
    return "\n".join(lines) + "\n"


class TestRead:
    """Tests for reading the header and the loose parts of a source."""

    def test_header_directives(self) -> None:
        """When a source has the header directives, read should fill the Song fields.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem Ipsum Dolor Sit}",
            "{composer: Consectetur Adipiscing, Tempor Incididunt}",
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "{time: 4/4}",
            "{x_roadmap: I-V1-C-V1-C}",
            "{x_arrangement: blues}",
        )

        # Act
        song = read(text)

        # Assert
        assert (
            song.title,
            song.composer,
            song.copyright,
            song.ccli,
            song.key,
            song.tempo,
            song.time,
            song.roadmap,
            song.arrangement,
        ) == (
            "Lorem Ipsum Dolor Sit",
            "Consectetur Adipiscing, Tempor Incididunt",
            "0000 Lorem Ipsum Publishing",
            "0000000",
            "G",
            "60",
            "4/4",
            "I-V1-C-V1-C",
            "blues",
        )

    @pytest.mark.parametrize(
        "directive",
        ["{title: Lorem}", "{t: Lorem}", "{title Lorem}", "{ Title :  Lorem }", "{TITLE:Lorem}"],
    )
    def test_title_spellings(self, directive: str) -> None:
        """When the title is written in any accepted spelling, read should give the same title.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the directive comes from the parametrize table)

        # Act
        song = read(directive)

        # Assert
        assert song.title == "Lorem"

    def test_ccli_directive_alias(self) -> None:
        """When the number is written as ``{ccli: N}``, read should give the same ccli.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "{ccli: 0000000}"

        # Act
        song = read(text)

        # Assert
        assert song.ccli == "0000000"

    def test_missing_header_directives_are_none(self) -> None:
        """When a source has no header directives, read should leave every field None.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = ""

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.ccli, song.key, song.roadmap, song.body) == (
            None,
            None,
            None,
            None,
            (),
        )

    def test_unknown_directives_are_kept_in_order_with_their_position(self) -> None:
        """When a source has unknown directives, read should keep each with its position.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{title: Lorem}",
            "{capo: 2}",
            "{album: Ipsum Dolor}",
            "{comment_italic: lorem solum}",
            "{x_other: 1}",
        )

        # Act
        song = read(text)

        # Assert
        assert song.extras == (
            Extra(text="{capo: 2}", position=0),
            Extra(text="{album: Ipsum Dolor}", position=0),
            Extra(text="{x_other: 1}", position=1),
        )

    def test_an_end_directive_for_no_section_kind_is_an_unknown_directive(self) -> None:
        """When ``{end_of_...}`` names no section kind, read should keep it as an unknown directive.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "{end_of_lorem}"

        # Act
        song = read(text)

        # Assert
        assert song.extras == (Extra(text="{end_of_lorem}", position=0),)

    def test_a_header_field_given_twice_is_named_by_its_directive(self) -> None:
        """When a title is given twice, read should say ``{title}`` appears twice, on line 2.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{title: Lorem}", "{title: Ipsum}")

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert str(caught.value) == "line 2: {title} appears twice"

    def test_other_meta_names_are_unknown_directives(self) -> None:
        """When a meta directive names other than ccli or mode, read should keep it unknown.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "{meta: album Lorem}"

        # Act
        song = read(text)

        # Assert
        assert (song.ccli, song.extras) == (None, (Extra(text="{meta: album Lorem}", position=0),))

    def test_hash_lines_and_blank_lines_are_ignored(self) -> None:
        """When a source has ``#`` lines and blank lines, read should ignore them.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("# lorem ipsum", "{title: Lorem}", "", "   ", "#{chord: G}", "{key: G}")

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.key, song.body, song.extras) == ("Lorem", "G", (), ())

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("{title: Lorem", "line 1: directive has no closing brace"),
            (_cho("{title: Lorem}", "{title: Ipsum}"), "line 2"),
            (_cho("{key: G}", "", "{tempo: 60}", "{tempo: 70}"), "line 4"),
            ("{capo: 2} # lorem", "line 1: text after the closing brace"),
            ("{title: Lorem}{key: G}", "line 1: text after the closing brace"),
            ("{title: A} # note {x}", "line 1: text after the closing brace"),
            ("{title: A}x{key: G}", "line 1: text after the closing brace"),
            ("{title: A} [x]", "line 1: text after the closing brace"),
            (_cho("{start_of_verse: A}x{y}", "{end_of_verse}"), "line 1: text after the closing"),
            ("{title-x}", "line 1: directive name must be followed by"),
            ("{}", "line 1: directive name must be followed by"),
            (
                _cho("{start_of_verse-x}", "{end_of_verse}"),
                "line 1: directive name must be followed by",
            ),
            (_cho("{title: Lorem}", "{meta: ccli}"), "line 2: .*ccli.* has no number"),
            (
                _cho("{title: Lorem}", "{meta: mode minor}", "{meta: mode major}"),
                r"line 3: \{meta: mode\} appears twice",
            ),
            (
                _cho("{start_of_verse}", "{meta: mode minor}", "{end_of_verse}"),
                r"line 2: \{meta: mode\} is not allowed inside a section",
            ),
            (
                _cho("{title: Lorem}", "{mode: minor}", "{meta: mode major}"),
                r"line 3: \{meta: mode\} appears twice",
            ),
        ],
    )
    def test_bad_header_names_the_line(self, text: str, message: str) -> None:
        """When a directive is unclosed, has text after it or repeats, read should name the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text and the expected message come from the parametrize table)

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search(message, str(caught.value))


def _sections(song: Song) -> list[Section]:
    """Return the sections in the body of a song, leaving out the loose lines."""
    return [item for item in song.body if isinstance(item, Section)]


class TestReadSections:
    """Tests for reading sections, their labels and kinds, and key changes."""

    @pytest.mark.parametrize(
        "start",
        ["{start_of_verse: Verse 1}", '{start_of_verse label="Verse 1"}', "{sov: Verse 1}"],
    )
    def test_label_forms_read_the_same(self, start: str) -> None:
        """When a verse label is written in any accepted form, read should give one section.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(start, "Lorem ipsum dolor sit amet", "{end_of_verse}")

        # Act
        song = read(text)

        # Assert
        assert song.body == (
            Section(
                kind=SectionKind.VERSE,
                label="Verse 1",
                lines=(Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor sit amet"),),
            ),
        )

    @pytest.mark.parametrize(
        ("start", "end", "kind", "label"),
        [
            ("{start_of_chorus}", "{end_of_chorus}", SectionKind.CHORUS, "Chorus"),
            ("{soc}", "{eoc}", SectionKind.CHORUS, "Chorus"),
            ("{start_of_chorus: Chorus 2}", "{end_of_chorus}", SectionKind.CHORUS, "Chorus 2"),
            ("{start_of_chorus: Refrain}", "{end_of_chorus}", SectionKind.CHORUS, "Refrain"),
            ("{start_of_verse: Refrain}", "{end_of_verse}", SectionKind.CHORUS, "Refrain"),
            ("{start_of_bridge}", "{end_of_bridge}", SectionKind.BRIDGE, "Bridge"),
            ("{sob: Bridge 2}", "{eob}", SectionKind.BRIDGE, "Bridge 2"),
            ("{start_of_verse: Reading}", "{end_of_verse}", SectionKind.READING, "Reading"),
            ("{start_of_verse: reading}", "{end_of_verse}", SectionKind.READING, "reading"),
            ("{start_of_verse: Reading 2}", "{end_of_verse}", SectionKind.READING, "Reading 2"),
            (
                "{start_of_verse: Reading (Lorem 2)}",
                "{end_of_verse}",
                SectionKind.READING,
                "Reading (Lorem 2)",
            ),
            ('{start_of_verse label="Reading"}', "{end_of_verse}", SectionKind.READING, "Reading"),
            ('{start_of_verse label="Refrain"}', "{end_of_verse}", SectionKind.CHORUS, "Refrain"),
            ("{start_of_verse: Refrain 2}", "{end_of_verse}", SectionKind.CHORUS, "Refrain 2"),
            ("{start_of_verse: Readings}", "{end_of_verse}", SectionKind.VERSE, "Readings"),
            ("{start_of_chorus: Chorus*}", "{end_of_chorus}", SectionKind.CHORUS, "Chorus*"),
            ("{start_of_verse: Intro}", "{end_of_verse}", SectionKind.VERSE, "Intro"),
            ("{start_of_verse}", "{eov}", SectionKind.VERSE, "Verse"),
        ],
    )
    def test_section_kind_and_label(
        self, start: str, end: str, kind: SectionKind, label: str
    ) -> None:
        """When a section is opened in any form, read should give its kind and its label.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(start, "Lorem ipsum", end)

        # Act
        sections = _sections(read(text))

        # Assert
        assert [(section.kind, section.label) for section in sections] == [(kind, label)]

    def test_second_key_belongs_to_the_next_section(self) -> None:
        """When a second ``{key}`` precedes a section, read should put it on that section.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{key: G}",
            "{start_of_chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
            "{comment_italic: modulate}",
            "{key: A}",
            "{start_of_chorus}",
            "Lorem ipsum",
            "{end_of_chorus}",
        )

        # Act
        song = read(text)

        # Assert
        keys = [section.key for section in _sections(song)]
        assert (song.key, keys, len(song.body)) == ("G", [None, "A"], 3)

    def test_comments_and_notes_between_sections_stay_in_the_body(self) -> None:
        """When a comment sits between sections, read should keep it in file order in the body.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{comment_italic: intro: last line of Chorus}",
            "{start_of_verse: Verse 1}",
            "{end_of_verse}",
            "{c: lorem solum}",
        )

        # Act
        song = read(text)

        # Assert
        assert [type(item).__name__ for item in song.body] == ["Line", "Section", "Line"]
        assert song.body[2] == Line(kind=LineKind.COMMENT, text="lorem solum", style="comment")

    def test_unknown_directive_inside_a_section_is_kept_in_place(self) -> None:
        """When an unknown directive is inside a section, read should keep it as a line there.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho(
            "{start_of_verse: Verse 1}",
            "Lorem ipsum",
            "{new_page}",
            "{ textfont : Arial }",
            "{end_of_verse}",
        )

        # Act
        song = read(text)

        # Assert
        assert [section.lines[1:] for section in _sections(song)] == [
            (
                Line(kind=LineKind.DIRECTIVE, text="{new_page}"),
                Line(kind=LineKind.DIRECTIVE, text="{ textfont : Arial }"),
            )
        ]
        assert song.extras == ()

    def test_known_metadata_inside_a_section_is_an_error(self) -> None:
        """When a known header directive is inside a section, read should raise naming its line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Verse 1}", "{title: Lorem}", "{end_of_verse}")

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search("line 2", str(caught.value))

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            (_cho("{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum"), "line 2"),
            (
                _cho("{start_of_verse: Verse 1}", "{end_of_chorus}"),
                "line 2: .*does not close .*from line 1",
            ),
            (_cho("{end_of_verse}"), "line 1: .*has no matching start"),
            (_cho("{start_of_verse: Verse 1}", "{start_of_chorus}"), "line 2"),
            (_cho("{key: G}", "", "{key: A}"), "line 3"),
            (
                _cho("{key: G}", "{key: A}", "{key: B}", "{start_of_verse}"),
                "line 3: another .*before the same section",
            ),
            (_cho("{start_of_verse}", "{key: A}", "{end_of_verse}"), "line 2"),
        ],
    )
    def test_structure_errors_name_the_line(self, text: str, message: str) -> None:
        """When sections are unclosed, mismatched or a key change is stray, read should name it.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text and the expected message come from the parametrize table)

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search(message, str(caught.value))


def _only_line(*text_lines: str) -> Line:
    """Read the lines inside one verse and return the single line of the section."""
    song = read(_cho("{start_of_verse: Verse 1}", *text_lines, "{end_of_verse}"))
    (section,) = _sections(song)
    (line,) = section.lines
    return line


class TestReadLines:
    """Tests for reading chords, annotations, lead-ins, chord-only lines and comments."""

    def test_chords_sit_at_character_positions(self) -> None:
        """When chords are inside the words, read should place each at its letter.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[G]Lorem ipsum dolor [G/B]sit am[C]et"

        # Act
        line = _only_line(written)

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor sit amet",
            chords=(ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )

    def test_annotation_is_a_mark_with_the_flag(self) -> None:
        """When a bracket starts with a star, read should give an annotation mark.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[C]Dolor [D]sit amet [G]lorem [*cresc.]"

        # Act
        line = _only_line(written)

        # Assert
        assert (line.lyric, line.chords[-1]) == (
            "Dolor sit amet lorem ",
            ChordMark(21, "cresc.", annotation=True),
        )

    def test_repeat_brace_annotation_keeps_its_brace(self) -> None:
        """When an annotation is ``[*} last time x3]``, read should keep the brace in its text.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[C]Lorem ipsum [*} last time x3]"

        # Act
        line = _only_line(written)

        # Assert
        assert line.chords == (ChordMark(0, "C"), ChordMark(12, "} last time x3", annotation=True))

    def test_lead_in_chord_is_split_off(self) -> None:
        """When a chord at the start is followed by a space, read should make it the lead-in.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[A7/C#] Lorem [D]ipsum"

        # Act
        line = _only_line(written)

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum",
            chords=(ChordMark(6, "D"),),
            lead_in=ChordMark(0, "A7/C#"),
        )

    def test_lead_in_then_a_chord_on_the_first_letter(self) -> None:
        """When a lead-in is followed by a chord on the first letter, read should keep both.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[A7/C#] [D]Lorem ipsum"

        # Act
        line = _only_line(written)

        # Assert
        assert line == Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum",
            chords=(ChordMark(0, "D"),),
            lead_in=ChordMark(0, "A7/C#"),
        )

    @pytest.mark.parametrize(
        "written",
        ["[A][B] Lorem", "[*cresc.][C] Lorem", "[C][*cresc.] Lorem", "[C][D]  Lorem"],
    )
    def test_two_marks_at_the_start_before_a_space_are_an_error(self, written: str) -> None:
        """When a chord and another mark share the start before a space, read should name the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the written line comes from the parametrize table)

        # Act
        with pytest.raises(ChordProError) as caught:
            _only_line(written)

        # Assert
        assert re.search("line 2: .*lead-in", str(caught.value))

    def test_two_chords_with_no_space_between_have_no_lead_in(self) -> None:
        """When two chords touch the first word, read should split off no lead-in.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[A][B]Lorem"

        # Act
        line = _only_line(written)

        # Assert
        assert (line.lead_in, line.chords) == (None, (ChordMark(0, "A"), ChordMark(0, "B")))

    @pytest.mark.parametrize("written", ["[A]Lorem ipsum", "[*cresc.] Lorem ipsum"])
    def test_no_lead_in_without_the_space_or_for_an_annotation(self, written: str) -> None:
        """When the start mark has no space after it or is an annotation, read should not split it.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the written line comes from the parametrize table)

        # Act
        line = _only_line(written)

        # Assert
        assert (line.lead_in, line.chords[0].index) == (None, 0)

    @pytest.mark.parametrize(
        ("written", "tokens"),
        [
            ("[A] [E] | [F]", ("A", "E", "|", "F")),
            ("[A][E]|[F]", ("A", "E", "|", "F")),
            ("| [G] [*cresc.] |", ("|", "G", "*cresc.", "|")),
            ("[G]", ("G",)),
        ],
    )
    def test_chord_only_line(self, written: str, tokens: tuple[str, ...]) -> None:
        """When a line holds only chords and bars, read should give a chord-only line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the written line and the expected tokens come from the parametrize table)

        # Act
        line = _only_line(written)

        # Assert
        assert line == Line(kind=LineKind.CHORDS_ONLY, tokens=tokens)

    def test_trailing_spaces_are_not_kept(self) -> None:
        """When a lyric line ends in spaces, read should not keep them in the lyric.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "[G]Lorem ipsum   "

        # Act
        line = _only_line(written)

        # Assert
        assert line.lyric == "Lorem ipsum"

    def test_comment_keeps_bracketed_chords_raw(self) -> None:
        """When a comment holds bracketed chords, read should keep its text raw.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        written = "{ci: intro: [G] [C] [D] x2}"

        # Act
        line = _only_line(written)

        # Assert
        assert line == Line(kind=LineKind.COMMENT, text="intro: [G] [C] [D] x2")

    @pytest.mark.parametrize("written", ["Lorem [G ipsum", "Lorem [] ipsum", "Lorem [G[C]] ipsum"])
    def test_bad_brackets_name_the_line(self, written: str) -> None:
        """When a bracket has no end, is empty or is nested, read should raise naming the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Verse 1}", written, "{end_of_verse}")

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search("line 2: ", str(caught.value))

    def test_chord_in_a_reading_is_an_error(self) -> None:
        """When a Reading section holds a chord, read should raise naming the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Reading}", "Lorem [G]ipsum", "{end_of_verse}")

        # Act
        with pytest.raises(ChordProError) as caught:
            read(text)

        # Assert
        assert re.search("line 2: a Reading section carries no chords", str(caught.value))

    def test_plain_text_in_a_reading_is_kept(self) -> None:
        """When a Reading section holds plain text, read should keep it as lyric lines.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{start_of_verse: Reading}", "Lorem ipsum dolor", "{end_of_verse}")

        # Act
        song = read(text)

        # Assert
        assert [section.lines for section in _sections(song)] == [
            (Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor"),)
        ]

    def test_byte_order_mark_and_line_endings_do_not_reach_a_label_or_chord(self) -> None:
        """When a source has a byte order mark and CRLF or CR endings, read should not keep them.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        plain = _cho("{title: Lorem}", "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}")

        # Act
        with_bom_and_crlf = read(chr(0xFEFF) + plain.replace("\n", "\r\n"))
        with_cr = read(plain.replace("\n", "\r"))

        # Assert
        assert (with_bom_and_crlf, with_cr) == (read(plain), read(plain))


class TestWrite:
    """Tests for writing the header, the body and the unknown directives."""

    @pytest.mark.parametrize(
        "directive",
        [
            pytest.param("{start_of_lorem}", id="section start of no kind"),
            pytest.param("{end_of_lorem}", id="section end of no kind"),
            pytest.param("{x_lorem: ccli 1}", id="a value that starts with ccli"),
            pytest.param("{x_lorem: mode minor}", id="a value that starts with mode"),
        ],
    )
    def test_an_unknown_directive_that_looks_like_a_known_one_is_written_as_it_is(
        self, directive: str
    ) -> None:
        """When an unknown directive only looks like a known one, write should keep it.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(extras=(Extra(directive, 0),))

        # Act
        text = write(song)

        # Assert
        assert text == directive + "\n"
        assert read(text) == song

    def test_header_in_fixed_order(self) -> None:
        """When a song has header fields, write should put them first in the house order.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(
            title="Lorem Ipsum Dolor Sit",
            composer="Consectetur Adipiscing, Tempor Incididunt",
            copyright="0000 Lorem Ipsum Publishing",
            ccli="0000000",
            key="G",
            tempo="60",
            time="4/4",
            roadmap="I-V1-C-V1-C",
            arrangement="blues",
        )

        # Act
        text = write(song)

        # Assert
        assert text == _cho(
            "{title: Lorem Ipsum Dolor Sit}",
            "{composer: Consectetur Adipiscing, Tempor Incididunt}",
            "{copyright: 0000 Lorem Ipsum Publishing}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "{time: 4/4}",
            "{x_roadmap: I-V1-C-V1-C}",
            "{x_arrangement: blues}",
        )

    def test_empty_song_is_empty_text(self) -> None:
        """When a song has nothing in it, write should give empty text.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song()

        # Act
        text = write(song)

        # Assert
        assert text == ""

    def test_sections_comments_and_extras_in_body_order(self) -> None:
        """When the body has comments and sections, write should keep their order and spacing.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(
            title="Lorem",
            key="G",
            body=(
                Line(kind=LineKind.COMMENT, text="intro: last line of Chorus"),
                Section(
                    kind=SectionKind.VERSE,
                    label="Verse 1",
                    lines=(
                        Line(kind=LineKind.COMMENT, text="lorem solum"),
                        Line(kind=LineKind.LYRIC, lyric="Lorem ipsum dolor"),
                    ),
                ),
                Section(kind=SectionKind.CHORUS, label="Chorus", lines=()),
                Section(kind=SectionKind.CHORUS, label="Refrain", lines=(), key="A"),
                Section(kind=SectionKind.BRIDGE, label="Bridge 2", lines=()),
                Section(kind=SectionKind.READING, label="Reading", lines=()),
                Line(kind=LineKind.COMMENT, text="lorem", style="comment"),
            ),
            extras=(
                Extra(text="{capo: 2}", position=0),
                Extra(text="{x_other: 1}", position=2),
                Extra(text="{album: Ipsum}", position=7),
            ),
        )

        # Act
        text = write(song)

        # Assert
        assert text == _cho(
            "{title: Lorem}",
            "{key: G}",
            "{capo: 2}",
            "",
            "{comment_italic: intro: last line of Chorus}",
            "",
            "{start_of_verse: Verse 1}",
            "{comment_italic: lorem solum}",
            "Lorem ipsum dolor",
            "{end_of_verse}",
            "",
            "{x_other: 1}",
            "",
            "{start_of_chorus}",
            "{end_of_chorus}",
            "",
            "{key: A}",
            "{start_of_chorus: Refrain}",
            "{end_of_chorus}",
            "",
            "{start_of_bridge: Bridge 2}",
            "{end_of_bridge}",
            "",
            "{start_of_verse: Reading}",
            "{end_of_verse}",
            "",
            "{comment: lorem}",
            "",
            "{album: Ipsum}",
        )

    def test_section_key_without_song_key_is_an_error(self) -> None:
        """When a section has a key but the song has none, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(Section(kind=SectionKind.VERSE, label="Verse 1", lines=(), key="A"),))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("song's own key", str(caught.value))

    def test_chord_only_line(self) -> None:
        """When a line is chord-only, write should put one space between chords and bars.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.CHORDS_ONLY, tokens=("A", "E", "|", "F", "*cresc."))
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[A] [E] | [F] [*cresc.]\n"

    def test_unknown_directive_line_is_written_as_it_was(self) -> None:
        """When a section holds a directive line, write should give its text back unchanged.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        lines = (Line(kind=LineKind.DIRECTIVE, text="{ textfont : Arial }"),)
        song = Song(body=(Section(kind=SectionKind.VERSE, label="Verse 1", lines=lines),))

        # Act
        text = write(song)

        # Assert
        assert text == _cho("{start_of_verse: Verse 1}", "{ textfont : Arial }", "{end_of_verse}")

    def test_empty_ccli_number_is_an_error(self) -> None:
        """When the CCLI number is empty, write should raise an error (read refuses it).

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(ccli="")

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("ccli value .* is empty", str(caught.value))

    def test_extra_past_the_end_is_written_last(self) -> None:
        """When a directive's position is past the body, write should put it after the last item.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        body = (Line(kind=LineKind.COMMENT, text="lorem"),)
        song = Song(title="Lorem", body=body, extras=(Extra(text="{capo: 2}", position=99),))

        # Act
        text = write(song)

        # Assert
        assert text == _cho("{title: Lorem}", "", "{comment_italic: lorem}", "", "{capo: 2}")

    def test_negative_directive_position_is_an_error(self) -> None:
        """When a directive's position is negative, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(extras=(Extra(text="{capo: 2}", position=-1),))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("negative position", str(caught.value))

    def test_reading_may_hold_bars_and_annotations(self) -> None:
        """When a reading holds only a bar and an annotation, write should accept it.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.CHORDS_ONLY, tokens=("|", "*cresc."))
        song = Song(body=(Section(kind=SectionKind.READING, label="Reading", lines=(line,)),))

        # Act
        text = write(song)

        # Assert
        assert text == _cho("{start_of_verse: Reading}", "| [*cresc.]", "{end_of_verse}")
        assert read(text) == song

    @pytest.mark.parametrize(
        ("section", "message"),
        [
            pytest.param(
                Section(
                    SectionKind.READING,
                    "Reading",
                    (Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(0, "G"),)),),
                ),
                "carries no chords",
                id="chord in a reading",
            ),
            pytest.param(
                Section(
                    SectionKind.READING,
                    "Reading",
                    (Line(kind=LineKind.LYRIC, lyric="Lorem", lead_in=ChordMark(0, "G")),),
                ),
                "carries no chords",
                id="lead-in in a reading",
            ),
            pytest.param(
                Section(
                    SectionKind.READING,
                    "Reading",
                    (Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "|")),),
                ),
                "carries no chords",
                id="chord-only line in a reading",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "Reading", ()),
                "another kind of section",
                id="verse labeled Reading",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "Reading 2", ()),
                "another kind of section",
                id="verse labeled Reading 2",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "refrain", ()),
                "another kind of section",
                id="verse labeled refrain",
            ),
            pytest.param(
                Section(SectionKind.READING, "Lorem", ()),
                "another kind of section",
                id="reading with another label",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "", ()), "plain text on one line", id="empty label"
            ),
            pytest.param(
                Section(SectionKind.VERSE, " Verse 1", ()),
                "plain text on one line",
                id="label with a leading space",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "Verse 1}", ()),
                "plain text on one line",
                id="label with a brace",
            ),
            pytest.param(
                Section(SectionKind.VERSE, "Verse\n1", ()),
                "plain text on one line",
                id="label with a line break",
            ),
        ],
    )
    def test_inconsistent_section_is_an_error(self, section: Section, message: str) -> None:
        """When a section would read back changed or refused, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(section,))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search(message, str(caught.value))


class TestWriteLyricLines:
    """Tests for writing chords, annotations and lead-in chords inside lyric lines."""

    def test_chords_go_back_at_their_letters(self) -> None:
        """When a lyric line has chords, write should put each in brackets at its letter.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor sit amet",
            chords=(ChordMark(0, "G"), ChordMark(18, "G/B"), ChordMark(24, "C")),
        )
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[G]Lorem ipsum dolor [G/B]sit am[C]et\n"

    def test_annotation_and_lead_in(self) -> None:
        """When a line has a lead-in and an annotation, write should give both in brackets.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum ",
            chords=(ChordMark(12, "} last time x3", annotation=True),),
            lead_in=ChordMark(0, "A7/C#"),
        )
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[A7/C#] Lorem ipsum [*} last time x3]\n"

    def test_marks_at_one_place_keep_their_order(self) -> None:
        """When two marks share an index, write should keep them in the order given.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem",
            chords=(ChordMark(0, "C"), ChordMark(0, "cresc.", annotation=True)),
        )
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[C][*cresc.]Lorem\n"

    @pytest.mark.parametrize("index", [-1, 6])
    def test_chord_outside_the_lyric_is_an_error(self, index: int) -> None:
        """When a chord index is outside the lyric, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(index, "G"),))
        song = Song(body=(line,))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("outside the lyric", str(caught.value))

    def test_chords_out_of_index_order_are_an_error(self) -> None:
        """When the chords are given out of index order, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric="Lorem ipsum dolor sit amet",
            chords=(ChordMark(18, "C"), ChordMark(0, "G")),
        )
        song = Song(body=(line,))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("out of order", str(caught.value))

    def test_brace_after_a_chord_is_allowed(self) -> None:
        """When a lyric starts with a brace but a chord comes first, write should accept it.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.LYRIC, lyric="{Lorem", chords=(ChordMark(0, "G"),))
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[G]{Lorem\n"
        assert read(text).body == (line,)

    def test_leading_space_under_an_annotation_is_allowed(self) -> None:
        """When a lyric starts with a space under an annotation, write should accept it.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric=" Lorem",
            chords=(ChordMark(0, "cresc.", annotation=True),),
        )
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[*cresc.] Lorem\n"
        assert read(text) == song

    def test_leading_space_under_a_chord_is_allowed_after_a_lead_in(self) -> None:
        """When a lead-in chord comes first, write should accept a lyric that starts with a space.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(
            kind=LineKind.LYRIC,
            lyric=" Lorem",
            chords=(ChordMark(0, "G"),),
            lead_in=ChordMark(0, "A7/C#"),
        )
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "[A7/C#] [G] Lorem\n"
        assert read(text) == song

    def test_chord_only_line_of_a_single_bar(self) -> None:
        """When a chord-only line is just a bar, write should give it back and read should agree.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        line = Line(kind=LineKind.CHORDS_ONLY, tokens=("|",))
        song = Song(body=(line,))

        # Act
        text = write(song)

        # Assert
        assert text == "|\n"
        assert read(text) == song

    @pytest.mark.parametrize(
        ("line", "message"),
        [
            pytest.param(Line(kind=LineKind.LYRIC, lyric=""), "no words", id="empty lyric"),
            pytest.param(Line(kind=LineKind.LYRIC, lyric="   "), "no words", id="only spaces"),
            pytest.param(Line(kind=LineKind.LYRIC, lyric=" | "), "no words", id="only a bar"),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric="Lorem [G] ipsum"),
                "bracket or a line break",
                id="bracket in the lyric",
            ),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric="Lorem\nipsum"),
                "bracket or a line break",
                id="line break in the lyric",
            ),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric="{Lorem}"),
                "directive or a comment",
                id="lyric that starts with a brace",
            ),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric="# Lorem"),
                "directive or a comment",
                id="lyric that starts with a hash",
            ),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric="Lorem "),
                "ends in a space",
                id="trailing space with no mark after it",
            ),
            pytest.param(
                Line(kind=LineKind.LYRIC, lyric=" Lorem", chords=(ChordMark(0, "G"),)),
                "starts with a space under a chord",
                id="leading space under a chord",
            ),
        ],
    )
    def test_inconsistent_lyric_line_is_an_error(self, line: Line, message: str) -> None:
        """When a lyric line would read back changed or refused, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(line,))

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search(message, str(caught.value))


class TestReadDirectiveBraces:
    """Tests for a closing brace inside square brackets in a directive value."""

    @pytest.mark.parametrize(
        ("text", "value"),
        [
            ("{comment: A [*} last time] B}", "A [*} last time] B"),
            ("{comment: [*} last time]}", "[*} last time]"),
            ("{comment: see [2}", "see [2"),
            ("{comment: A [x] }", "A [x]"),
        ],
    )
    def test_brace_inside_brackets_stays_in_the_value(self, text: str, value: str) -> None:
        """When a comment holds a brace inside brackets, read should keep it in the comment.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text and the value come from the parametrize table)

        # Act
        song = read(text)

        # Assert
        assert song.body == (Line(kind=LineKind.COMMENT, text=value, style="comment"),)


class TestReadFile:
    """Tests for reading a source from a file."""

    def test_utf8_with_byte_order_mark_and_windows_line_endings(self, tmp_path: Path) -> None:
        """When a file has a byte order mark and CRLF endings, read_file should read it cleanly.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        path = tmp_path / "Lorem.cho"
        path.write_bytes(
            b"\xef\xbb\xbf{title: Lorem}\r\n{start_of_verse: Verse 1}\r\n"
            b"[G]Lorem ipsum\r\n{end_of_verse}\r\n"
        )

        # Act
        song = read_file(path)
        section = _sections(song)[0]

        # Assert
        assert song.title == "Lorem"
        assert section.lines[0].lyric == "Lorem ipsum"

    def test_non_ascii_text_is_read_as_utf8(self, tmp_path: Path) -> None:
        """When a file holds non-ASCII text, read_file should read it as UTF-8.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        accented = chr(0xE9)
        path = tmp_path / "Lorem.cho"
        path.write_bytes(f"{{title: Lorem {accented}ipsum}}\n".encode())

        # Act
        song = read_file(path)

        # Assert
        assert song.title == f"Lorem {accented}ipsum"

    def test_text_that_is_not_utf8_is_an_error(self, tmp_path: Path) -> None:
        """When a file is not UTF-8 text, read_file should raise an error naming the file.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        path = tmp_path / "Lorem.cho"
        path.write_bytes("{title: Lorem}".encode("utf-16"))

        # Act
        with pytest.raises(ChordProError) as caught:
            read_file(path)

        # Assert
        assert re.search(r"Lorem\.cho: not UTF-8 text", str(caught.value))


class TestReadFileErrors:
    """Tests for the file name in an error from reading a file."""

    def test_error_from_read_names_the_file_and_the_line(self, tmp_path: Path) -> None:
        """When a file's text is not a song source, read_file should name the file and the line.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        path = tmp_path / "Lorem.cho"
        path.write_text(_cho("{title: Lorem}", "[G Lorem"), encoding="utf-8")

        # Act
        with pytest.raises(ChordProError) as caught:
            read_file(path)

        # Assert
        assert re.fullmatch(r"Lorem\.cho: line 2: .*", str(caught.value))


_FIXTURE = Path(__file__).parent.parent / "fixtures" / "lorem_ipsum_sample.cho"


class TestSampleFile:
    """Tests for the Lorem Ipsum sample source in the fixtures folder."""

    def test_sample_file_reads_as_the_spec_example(self) -> None:
        """When the sample source is read, read_file should give the parts of the spec's example.

        Function under test: :func:`songsheets.chordpro.read_file`
        """
        # Arrange
        path = _FIXTURE

        # Act
        song = read_file(path)
        sections = _sections(song)
        verse = sections[0]

        # Assert
        assert (song.title, song.ccli, song.key, song.roadmap) == (
            "Lorem Ipsum Dolor Sit",
            "0000000",
            "G",
            "I-V1-C-V1-B-C",
        )
        assert song.extras == (Extra(text="{capo: 2}", position=0),)
        assert song.body[0] == Line(kind=LineKind.COMMENT, text="intro: [G] [C] [D] x2")
        assert [(s.kind, s.label, s.key) for s in sections] == [
            (SectionKind.VERSE, "Verse 1", None),
            (SectionKind.CHORUS, "Chorus", None),
            (SectionKind.BRIDGE, "Bridge", None),
            (SectionKind.CHORUS, "Chorus 2", "A"),
        ]
        assert verse.lines[0] == Line(kind=LineKind.COMMENT, text="lorem solum")
        assert len(verse.lines) == 9
        assert verse.lines[2].lead_in == ChordMark(0, "A7/C#")
        assert verse.lines[3].chords[-1] == ChordMark(33, "cresc.", annotation=True)
        assert sections[1].lines[1] == Line(kind=LineKind.CHORDS_ONLY, tokens=("A", "E", "|", "F"))

    def test_sample_file_is_what_write_produces(self) -> None:
        """When the sample source is read and written, write should give the file's text back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        text = _FIXTURE.read_text(encoding="utf-8")
        song = read_file(_FIXTURE)

        # Act
        written = write(song)

        # Assert
        assert written == text


def _titled(*lines: str) -> str:
    """Join lines into a source with a title, a blank line, and then the given body lines."""
    return _cho("{title: Lorem}", "", *lines)


# These rows hold chords but no {key}: chordpro does not enforce the spec rule that a source with
# chords has one, so a later check that does should not be expected to pass them.
_ROWS = {
    "title": _cho("{title: Lorem Ipsum Dolor Sit}"),
    "authors": _cho("{composer: Consectetur Adipiscing, Tempor Incididunt}"),
    "ccli and copyright": _cho("{copyright: 0000 Lorem Ipsum Publishing}", "{meta: ccli 0000000}"),
    "road map": _cho("{x_roadmap: I-V1-C-V1-C}"),
    "tempo and time": _cho("{tempo: 60}", "{time: 4/4}"),
    "capo kept": _cho("{capo: 2}"),
    "unknown directives": _cho("{album: Lorem}", "{x_other: 1}"),
    "arrangement": _cho("{x_arrangement: blues}"),
    "bare chorus": _titled("{start_of_chorus}", "[C]Dolor [D]sit", "{end_of_chorus}"),
    "labeled chorus": _titled("{start_of_chorus: Chorus 2}", "Dolor sit", "{end_of_chorus}"),
    "refrain": _titled("{start_of_chorus: Refrain}", "Dolor sit", "{end_of_chorus}"),
    "bridge": _titled("{start_of_bridge}", "[Am]Dolor sit", "{end_of_bridge}"),
    "reading": _titled("{start_of_verse: Reading}", "Lorem ipsum dolor", "{end_of_verse}"),
    "verse and intro": _titled(
        "{start_of_verse: Verse 1}",
        "[G]Lorem",
        "{end_of_verse}",
        "",
        "{start_of_verse: Intro}",
        "[G] [C] | [D]",
        "{end_of_verse}",
    ),
    "cue after a label": _titled(
        "{start_of_verse: Verse 2}", "{comment_italic: piano only}", "{end_of_verse}"
    ),
    "cue in a chord line": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem [*one beat]ipsum", "{end_of_verse}"
    ),
    "cue at the end of a line": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem ipsum [*cresc.]", "{end_of_verse}"
    ),
    "note with chords": _titled("{comment_italic: intro: [G] [C] [D] x2}"),
    "unknown directive in a verse": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem", "{new_page}", "{textfont: Arial}", "{end_of_verse}"
    ),
    "chord-only line": _titled("{start_of_verse: Verse 1}", "[A] [E] | [F]", "{end_of_verse}"),
    "lead-in chord": _titled(
        "{start_of_verse: Verse 1}", "[A7/C#] Lorem [D]ipsum", "{end_of_verse}"
    ),
    "repeat brace": _titled(
        "{start_of_verse: Verse 1}", "[G]Lorem ipsum [*} last time x3]", "{end_of_verse}"
    ),
    "key change": _cho(
        "{key: G}",
        "",
        "{start_of_chorus}",
        "[C]Dolor",
        "{end_of_chorus}",
        "",
        "{key: A}",
        "{start_of_chorus}",
        "[D]Dolor",
        "{end_of_chorus}",
    ),
}


class TestRoundTrip:
    """Tests that read and write give each other's results back."""

    @pytest.mark.parametrize("text", _ROWS.values(), ids=_ROWS.keys())
    def test_every_row_of_the_format_table(self, text: str) -> None:
        """When a source has a row of the format table, read then write should give it back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = read(text)

        # Act
        written = write(song)

        # Assert
        assert written == text
        assert read(written) == song

    @pytest.mark.parametrize(
        ("typed", "written"),
        [
            pytest.param(
                _cho("{t: Lorem}", "{soc}", "[G]Lorem", "{eoc}"),
                _cho("{title: Lorem}", "", "{start_of_chorus}", "[G]Lorem", "{end_of_chorus}"),
                id="short directive names",
            ),
            pytest.param(
                _cho("{c: lorem}", "{ci: ipsum}"),
                _cho("{comment: lorem}", "", "{comment_italic: ipsum}"),
                id="short comment names",
            ),
            pytest.param(
                _cho('{start_of_verse label="Verse 1"}', "{eov}", "{sov}", "{eov}"),
                _cho(
                    "{start_of_verse: Verse 1}",
                    "{end_of_verse}",
                    "",
                    "{start_of_verse: Verse}",
                    "{end_of_verse}",
                ),
                id="label form and bare verse",
            ),
            pytest.param(_cho("{ccli: 5}"), _cho("{meta: ccli 5}"), id="ccli directive"),
            pytest.param(_cho("{meta: CCLI 5}"), _cho("{meta: ccli 5}"), id="ccli in capitals"),
            pytest.param(
                _cho("{meta: MODE Minor}"), _cho("{meta: mode Minor}"), id="mode in capitals"
            ),
            pytest.param(_cho("{mode: minor}"), _cho("{meta: mode minor}"), id="mode directive"),
            pytest.param(
                _cho("{meta: mode: minor}"), _cho("{meta: mode minor}"), id="mode with a colon"
            ),
            pytest.param(
                _cho("{tempo: 60}", "{key: G}", "{title: Lorem}"),
                _cho("{title: Lorem}", "{key: G}", "{tempo: 60}"),
                id="header order",
            ),
            pytest.param(
                _cho(
                    "{title: Lorem}", "{start_of_verse: Verse 1}", "{end_of_verse}", "{tempo: 60}"
                ),
                _cho(
                    "{title: Lorem}",
                    "{tempo: 60}",
                    "",
                    "{start_of_verse: Verse 1}",
                    "{end_of_verse}",
                ),
                id="header directive after a section",
            ),
            pytest.param(
                _cho("{capo: 2}", "{title: Lorem}"),
                _cho("{title: Lorem}", "{capo: 2}"),
                id="unknown directive above the title",
            ),
            pytest.param(
                _cho(
                    "# lorem",
                    "{title: Lorem}",
                    "{start_of_verse: Verse 1}",
                    "# ipsum",
                    "Dolor",
                    "{end_of_verse}",
                ),
                _cho("{title: Lorem}", "", "{start_of_verse: Verse 1}", "Dolor", "{end_of_verse}"),
                id="hash lines are dropped",
            ),
            pytest.param(
                _cho("{start_of_verse: Verse 1}", "", "Lorem", "", "", "Ipsum", "{end_of_verse}"),
                _cho("{start_of_verse: Verse 1}", "Lorem", "Ipsum", "{end_of_verse}"),
                id="blank lines inside a section",
            ),
            pytest.param(
                _cho("{sov}", "{eov}", "{sov}", "{eov}"),
                _cho(
                    "{start_of_verse: Verse}",
                    "{end_of_verse}",
                    "",
                    "{start_of_verse: Verse}",
                    "{end_of_verse}",
                ),
                id="one blank line between sections",
            ),
            pytest.param(
                _cho("{start_of_verse: Verse 1}", "[A]  [E]|[F]", "{end_of_verse}"),
                _cho("{start_of_verse: Verse 1}", "[A] [E] | [F]", "{end_of_verse}"),
                id="chord-only line spacing",
            ),
            pytest.param(
                "{title: Lorem}  \r\n{key: G}",
                _cho("{title: Lorem}", "{key: G}"),
                id="trailing spaces, CRLF and no final newline",
            ),
        ],
    )
    def test_hand_edited_text_is_rewritten_in_house_form(self, typed: str, written: str) -> None:
        """When hand-edited text is read and written, write should give the house form.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = read(typed)

        # Act
        text = write(song)

        # Assert
        assert text == written

    def test_program_rewritten_form_reads_as_the_original(self) -> None:
        """When the ChordPro program's write-back is read, read should give the original song.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        original = _cho(
            "{title: Lorem}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "{tempo: 60}",
            "",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum [*cresc.]",
            "{end_of_verse}",
        )
        rewritten = _cho(
            "{title: Lorem}",
            "{tempo: 60}",
            "{meta: ccli 0000000}",
            "{key: G}",
            "",
            '{start_of_verse label="Verse 1"}',
            "[G]Lorem ipsum [*cresc.]",
            "{end_of_verse}",
            "",
            "#{chord: G}",
            "#{chord: G}",
        )

        # Act
        song = read(rewritten)

        # Assert
        assert song == read(original)


_WORDS = ("Lorem", "ipsum", "dolor", "sit", "amet", "consectetur", "adipiscing", "elit")
_CHORDS = ("G", "C", "D", "Em", "A7/C#", "Dsus4", "F#m7", "Bbmaj7", "N.C.")
_NOTES = ("cresc.", "} last time x3", "one beat")
_KEYS = ("G", "A", "Bb")
_EXTRAS = ("{capo: 2}", "{album: Lorem}", "{x_other: 1}")
_INSIDE = ("{new_page}", "{column_break}", "{textfont: Arial}", "{ x_other : 1 }")
_SECTIONS = (
    (SectionKind.VERSE, "Verse 1"),
    (SectionKind.VERSE, "Intro"),
    (SectionKind.CHORUS, "Chorus"),
    (SectionKind.CHORUS, "Chorus 2"),
    (SectionKind.CHORUS, "Refrain"),
    (SectionKind.BRIDGE, "Bridge"),
    (SectionKind.READING, "Reading"),
    (SectionKind.READING, "Reading 2"),
    (SectionKind.CHORUS, "Refrain 2"),
    (SectionKind.VERSE, "Readings"),
)
_PHRASES = st.lists(st.sampled_from(_WORDS), min_size=1, max_size=6).map(" ".join)
# Header values and comments may hold braces inside brackets; they never have padding spaces.
_AWKWARD_VALUES = st.sampled_from(
    ["Lorem [*} last time] ipsum", "Lorem {ipsum", "Lorem # ipsum", "a [b] c", "label x", "Lorem:"]
)
_VALUES = st.one_of(_PHRASES, _AWKWARD_VALUES)


@st.composite
def _lyric_lines(draw: st.DrawFn, *, chorded: bool) -> Line:
    """Draw a lyric line, with chords, annotations and maybe a lead-in when ``chorded``."""
    lyric = draw(_PHRASES)
    if not chorded:
        return Line(kind=LineKind.LYRIC, lyric=lyric)
    marks = draw(
        st.lists(
            st.one_of(
                st.builds(ChordMark, st.integers(0, len(lyric)), st.sampled_from(_CHORDS)),
                st.builds(
                    ChordMark, st.integers(0, len(lyric)), st.sampled_from(_NOTES), st.just(True)
                ),
            ),
            max_size=4,
        )
    )
    lead_in = draw(st.none() | st.builds(ChordMark, st.just(0), st.sampled_from(_CHORDS)))
    marks.sort(key=lambda mark: mark.index)
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=tuple(marks), lead_in=lead_in)


_CHORD_ONLY_LINES = st.builds(
    Line,
    st.just(LineKind.CHORDS_ONLY),
    tokens=st.lists(st.sampled_from([*_CHORDS, "|", "*cresc."]), min_size=1, max_size=6).map(tuple),
)
_DIRECTIVES = st.builds(Line, st.just(LineKind.DIRECTIVE), text=st.sampled_from(_INSIDE))
_COMMENTS = st.builds(
    Line,
    st.just(LineKind.COMMENT),
    text=_VALUES,
    style=st.sampled_from(["comment", "comment_italic"]),
)


@st.composite
def _drawn_sections(draw: st.DrawFn) -> Section:
    """Draw a section; a reading carries no chords."""
    kind, label = draw(st.sampled_from(_SECTIONS))
    if kind is SectionKind.READING:
        lines = draw(
            st.lists(st.one_of(_lyric_lines(chorded=False), _COMMENTS, _DIRECTIVES), max_size=3)
        )
    else:
        lines = draw(
            st.lists(
                st.one_of(_lyric_lines(chorded=True), _CHORD_ONLY_LINES, _COMMENTS, _DIRECTIVES),
                max_size=4,
            )
        )
    key = draw(st.none() | st.sampled_from(_KEYS))
    return Section(kind=kind, label=label, lines=tuple(lines), key=key)


@st.composite
def _songs(draw: st.DrawFn) -> Song:
    """Draw a whole song: optional header fields, a body, and unknown directives."""
    body = tuple(draw(st.lists(st.one_of(_drawn_sections(), _COMMENTS), max_size=5)))
    placed = draw(
        st.lists(st.tuples(st.sampled_from(_EXTRAS), st.integers(0, len(body))), max_size=3)
    )
    extras = tuple(Extra(text, position) for text, position in sorted(placed, key=lambda e: e[1]))
    optional = st.none() | _VALUES
    return Song(
        title=draw(optional),
        composer=draw(optional),
        copyright=draw(optional),
        ccli=draw(st.none() | st.sampled_from(["0000000", "1234567"])),
        mode=draw(st.none() | st.sampled_from(["minor", "Minor", "major"])),
        key=draw(st.sampled_from(_KEYS)),
        tempo=draw(st.none() | st.sampled_from(["60", "72"])),
        time=draw(st.none() | st.sampled_from(["4/4", "3/4"])),
        roadmap=draw(st.none() | st.just("I-V1-C-V1-C")),
        arrangement=draw(st.none() | st.just("blues")),
        body=body,
        extras=extras,
    )


class TestRoundTripProperty:
    """Property tests for the round trip."""

    @settings(max_examples=200)
    @given(song=_songs())
    def test_any_song_survives_write_then_read(self, song: Song) -> None:
        """When any song is written and read, read should give back the same song.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        # (the song is the @given parameter, drawn by the strategy)

        # Act
        text = write(song)

        # Assert
        assert read(text) == song
        assert write(read(text)) == text


_AWKWARD_PIECES = " |{#Lm[" + chr(0xFEFF)
_MARK_TEXTS = (*_CHORDS, *_NOTES, "", "*x", "*", "a]b", "a[b", "x y", "a\nb", " ", "C ")


@st.composite
def _awkward_lines(draw: st.DrawFn) -> Line:
    """Draw a lyric line of spaces, bars, braces, hashes and brackets, with odd marks."""
    lyric = draw(st.text(alphabet=_AWKWARD_PIECES, min_size=1, max_size=8))
    marks = draw(
        st.lists(
            st.builds(
                ChordMark,
                st.integers(0, len(lyric)),
                st.sampled_from(_MARK_TEXTS),
                st.booleans(),
            ),
            max_size=3,
        )
    )
    lead_in = draw(
        st.none() | st.builds(ChordMark, st.just(0), st.sampled_from(_MARK_TEXTS), st.booleans())
    )
    marks.sort(key=lambda mark: mark.index)
    return Line(kind=LineKind.LYRIC, lyric=lyric, chords=tuple(marks), lead_in=lead_in)


_BARE_BARS = st.builds(
    Line,
    st.just(LineKind.CHORDS_ONLY),
    tokens=st.lists(
        st.sampled_from(("|", "|", "G", "*cresc.", "", "*", "a]b", "G\n")), min_size=1, max_size=3
    ).map(tuple),
)


class TestRoundTripAwkwardLines:
    """Property tests for lines that hold leading or trailing spaces, bars, braces and hashes."""

    @settings(max_examples=500)
    @given(line=st.one_of(_awkward_lines(), _BARE_BARS))
    def test_any_line_write_accepts_reads_back_the_same(self, line: Line) -> None:
        """When write accepts an awkward line, read should give back the same line.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(line,))

        # Act
        try:
            text = write(song)
        except ChordProError:
            reject()

        # Assert
        assert read(text) == song


_SECTION_LABELS = (
    "Verse 1", "Chorus", "Bridge", "Refrain 2", "Reading 1", "Reading", "Refrain", "Lorem", "",
    " Lorem", "Lorem ", "a}b", "a{b", "label=Lorem", 'label="x"', "a\nb",
)  # fmt: skip


_PLAIN_LINES = (
    Line(kind=LineKind.LYRIC, lyric="Lorem ipsum"),
    Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(0, "C"),)),
    Line(kind=LineKind.LYRIC, lyric="Lorem", lead_in=ChordMark(0, "C")),
    Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "|")),
)


class TestRoundTripAwkwardSections:
    """Property tests for a section with an odd label or key."""

    @settings(max_examples=300)
    @given(
        kind=st.sampled_from(list(SectionKind)),
        label=st.sampled_from(_SECTION_LABELS),
        section_key=st.sampled_from((None, "A", " A")),
        song_key=st.sampled_from((None, "G")),
        lines=st.lists(st.sampled_from(_PLAIN_LINES), max_size=2),
    )
    def test_any_section_write_accepts_reads_back_the_same(
        self,
        kind: SectionKind,
        label: str,
        section_key: str | None,
        song_key: str | None,
        lines: list[Line],
    ) -> None:
        """When write accepts a section with an odd label or key, read should give it back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(key=song_key, body=(Section(kind, label, tuple(lines), section_key),))

        # Act
        try:
            text = write(song)
        except ChordProError:
            return

        # Assert
        assert read(text) == song


_TEXT_PIECES = [
    "[", "]", "{", "}", "*", "|", "#", "\t", chr(0xA0), chr(0xFEFF), " ", " ", "\r", "\n", "\n",
    "Lorem", "[C]", "[*x]", "{title: ", "{comment: ", "{key: G}", "{x_other: 1}", "{meta: ccli ",
    "{start_of_verse: ", "{start_of_verse}", "{end_of_verse}", "{start_of_chorus: Refrain}",
    "{end_of_chorus}", "label=", "{c: ", "{eov}",
]  # fmt: skip
# Whole lines that make a readable section likely within a few draws.
_TEXT_LINES = [
    "{start_of_verse: Lorem}\n", "{start_of_verse}\n", "{start_of_chorus}\n",
    "{start_of_chorus: Refrain 2}\n", "{start_of_verse: Reading 1}\n", "{start_of_bridge}\n",
    '{start_of_verse label="Lorem ipsum"}\n', "\n{end_of_verse}\n", "{end_of_verse}\n",
    "{end_of_chorus}\n", "{end_of_bridge}\n", "{key: A}\n", "{key: G}\n", "{new_page}\n",
    "{comment: Lorem}\n", "{ci: Lorem [*} x]}\n", "[G]Lorem ipsum\n", "[C] Lorem ipsum [D]dolor\n",
    "[G] [D] [*cresc.] |\n", "Lorem ipsum\n", "#Lorem\n", chr(0xFEFF) + "Lorem\n", "\n",
]  # fmt: skip
_SECTION_BODY_LINES = (
    "{comment: Lorem}\n", "{ci: Lorem [*} x]}\n", "{new_page}\n", "[G]Lorem ipsum\n",
    "[C] Lorem ipsum [D]dolor\n", "[G] [D] [*cresc.] |\n", "Lorem ipsum\n", "#Lorem\n",
    chr(0xFEFF) + "Lorem\n", "\n", "[C][D] Lorem\n", "Lorem [C]\n", "{title: x}\n",
)  # fmt: skip
_SECTION_WORDS = ("verse", "chorus", "bridge")
_SECTION_STARTS = (
    "{start_of_%s}", "{start_of_%s: Lorem}", "{start_of_%s: Refrain 2}", "{sov}",
    "{start_of_%s: Reading 1}", '{start_of_%s label="Lorem ipsum"}', "{start_of_%s: label=x}",
)  # fmt: skip


@st.composite
def _section_texts(draw: st.DrawFn) -> str:
    """Draw a section as text: optional key line, start, a few lines, and (mostly) its end."""
    word = draw(st.sampled_from(_SECTION_WORDS))
    start = draw(st.sampled_from(_SECTION_STARTS)).replace("%s", word)
    end_word = word if draw(st.integers(0, 9)) else draw(st.sampled_from(_SECTION_WORDS))
    body = draw(st.lists(st.sampled_from(_SECTION_BODY_LINES), max_size=4))
    key = draw(st.sampled_from(("", "", "{key: A}\n")))
    return f"{key}{start}\n{''.join(body)}{{end_of_{end_word}}}\n"


_PIECE_TEXTS = st.lists(st.sampled_from(_TEXT_PIECES), max_size=14).map("".join)
_LINE_TEXTS = st.lists(
    st.one_of(st.sampled_from(_TEXT_LINES), _section_texts(), _section_texts(), _PIECE_TEXTS),
    max_size=6,
).map("".join)
_TEXTS = st.one_of(_PIECE_TEXTS, _LINE_TEXTS, _LINE_TEXTS)


class TestReadWriteTextProperty:
    """Property tests that start from text, so read sees input a person might type.

    This test checks only that read and write agree. A guard that is broken on both sides, or a
    write guard for a value read never produces, is pinned by the example rows and by the
    song-level property tests.
    """

    @settings(max_examples=400)
    @given(text=_TEXTS)
    def test_read_then_write_then_read_gives_the_same_song(self, text: str) -> None:
        """When read accepts any text and write accepts the song, read should give it back.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text is the @given parameter, drawn from awkward pieces and whole lines)

        # Act
        try:
            song = read(text)
        except ChordProError:
            return
        event("read accepted")
        if any(isinstance(item, Section) for item in song.body):
            event("song has a section")
        try:
            written = write(song)
        except ChordProError:
            return
        event("write accepted")

        # Assert
        assert read(written) == song


class _Picker:
    """Draws values from a pool of good ones, or now and then from a pool of awkward ones."""

    def __init__(self, draw: st.DrawFn, rate: int) -> None:
        """Remember ``draw`` and how many draws in ten should be awkward."""
        self._draw = draw
        self._rate = rate

    def pick(self, good: tuple[Any, ...], awkward: tuple[Any, ...]) -> Any:
        """Return one value, awkward in ``rate`` of ten draws."""
        use_awkward = self._draw(st.integers(0, 9)) < self._rate
        return self._draw(st.sampled_from(awkward if use_awkward else good))


_GOOD_TEXT = ("Lorem", "ipsum dolor", "Lorem [*} x]", "Lorem ipsum")
_BAD_TEXT = (
    " Lorem", "Lorem ", "Lo}rem", "Lo{rem", "Lo[rem", "a\nb", "a\rb", "", "#Lorem", "{Lorem}",
    "label=Lorem", chr(0xFEFF),
)  # fmt: skip
_GOOD_MARKS = ("C", "Em", "A7/C#", "D", "G")
_BAD_MARKS = ("", "*x", "*", "a]b", "a[b", "x y", "a\nb", " ", "C ")
_GOOD_LYRICS = ("Lorem ipsum", "Lorem", "dolor sit amet", "| Lorem |")
_BAD_LYRICS = (" Lorem", "Lorem ", "|", " | ", "", "{Lorem", "#Lorem", "Lo[rem", chr(0xFEFF) + "x")
_GOOD_TOKENS = ("G", "|", "Em", "*cresc.")
_BAD_TOKENS = ("", "*", "a]b", "G\n", "[G")
_GOOD_DIRECTIVE_LINES = ("{new_page}", "{ x_other : 1 }", "{column_break}")
_BAD_DIRECTIVE_LINES = (
    "{title: Lorem}", "{meta: ccli 1}", "{meta: mode minor}", "{mode: minor}", "{capo: 2} x",
    " {new_page}",
    "new_page", "{start_of_verse}", "{c: Lorem}", "{new_page}\n",
)  # fmt: skip
_GOOD_EXTRAS = ("{capo: 2}", "{x_other: 1}", "{album: Lorem}")
_BAD_EXTRAS = (
    "{title: Lorem}", "{meta: ccli 1}", "{meta: mode minor}", "{mode: minor}", "{c: x}",
    "{capo: 2} x",
    " {capo: 2}", "capo", "{key: G}", "{start_of_verse}",
)  # fmt: skip
_GOOD_LABELS = ("Verse 1", "Verse", "Chorus", "Bridge", "Refrain 2", "Reading 1", "Lorem")
_BAD_LABELS = (
    "", " Lorem", "Lorem ", "a}b", "label=Lorem", 'label="x"', "Reading", "Refrain", "a\nb",
)  # fmt: skip
_BAD_STYLES = ("title", "start_of_chorus")
_UNUSED_FIELDS: tuple[dict[str, Any], ...] = (
    {"tokens": ("G",)},
    {"text": "Lorem"},
    {"style": "comment"},
    {"lyric": "Lorem"},
    {"chords": (ChordMark(0, "C"),)},
    {"lead_in": ChordMark(0, "C")},
)


def _draw_marks(
    draw: st.DrawFn, picker: _Picker, lyric: str, *, chords: bool
) -> tuple[ChordMark, ...]:
    """Draw marks over a lyric: good ones in index order, or awkward ones."""
    count = draw(st.integers(0, 3))
    marks = []
    for _ in range(count):
        in_range = picker.pick((0, len(lyric)), (-1, len(lyric) + 1))
        index = draw(st.integers(0, len(lyric))) if in_range in (0, len(lyric)) else in_range
        annotation = (not chords) or draw(st.booleans())
        marks.append(ChordMark(index, picker.pick(_GOOD_MARKS, _BAD_MARKS), annotation))
    if picker.pick((True,), (False,)):
        marks.sort(key=lambda mark: mark.index)
    return tuple(marks)


def _draw_line(draw: st.DrawFn, picker: _Picker, *, reading: bool) -> Line:
    """Draw a line of any kind, with awkward values and unused fields now and then."""
    kind = draw(st.sampled_from(list(LineKind)))
    if kind is LineKind.LYRIC:
        lyric = picker.pick(_GOOD_LYRICS, _BAD_LYRICS)
        lead = None
        if draw(st.booleans()) and not reading:
            lead = ChordMark(picker.pick((0,), (2,)), picker.pick(_GOOD_MARKS, _BAD_MARKS))
        marks = _draw_marks(draw, picker, lyric, chords=not reading)
        line = Line(kind, lyric=lyric, chords=marks, lead_in=lead)
    elif kind is LineKind.CHORDS_ONLY:
        tokens = draw(st.lists(st.just(0), max_size=3))
        line = Line(kind, tokens=tuple(picker.pick(_GOOD_TOKENS, _BAD_TOKENS) for _ in tokens))
    elif kind is LineKind.COMMENT:
        style = picker.pick(("comment", "comment_italic"), _BAD_STYLES)
        line = Line(kind, text=picker.pick(_GOOD_TEXT, _BAD_TEXT), style=style)
    else:
        line = Line(kind, text=picker.pick(_GOOD_DIRECTIVE_LINES, _BAD_DIRECTIVE_LINES))
    if picker.pick((False,), (True,)):
        line = replace(line, **draw(st.sampled_from(_UNUSED_FIELDS)))
    return line


@st.composite
def _awkward_songs(draw: st.DrawFn) -> Song:
    """Draw a song whose values are often, but not always, ones read cannot give back."""
    picker = _Picker(draw, draw(st.sampled_from((0, 1, 1, 2, 3))))
    body: list[Section | Line] = []
    for _ in range(draw(st.integers(0, 3))):
        if draw(st.booleans()):
            body.append(_draw_line(draw, picker, reading=False))
            continue
        kind = draw(st.sampled_from(list(SectionKind)))
        label = picker.pick(_GOOD_LABELS, _BAD_LABELS)
        key = (
            draw(st.none() | st.just("A"))
            if picker.pick((True,), (False,))
            else picker.pick((None,), _BAD_TEXT)
        )
        lines = tuple(
            _draw_line(draw, picker, reading=kind is SectionKind.READING)
            for _ in range(draw(st.integers(0, 3)))
        )
        body.append(Section(kind, label, lines, key))
    extras = tuple(
        Extra(
            picker.pick(_GOOD_EXTRAS, _BAD_EXTRAS), picker.pick((0, len(body)), (-1, len(body) + 1))
        )
        for _ in range(draw(st.integers(0, 2)))
    )
    values = [picker.pick((None, "Lorem"), _BAD_TEXT) for _ in range(7)]
    return Song(
        title=values[0],
        composer=values[1],
        copyright=values[2],
        ccli=picker.pick((None, "1"), ("", " 1", "1 ", "1\n")),
        mode=picker.pick((None, "minor", "Major"), ("", "dorian", " minor", "minor ", "mi\nnor")),
        key=picker.pick(("G", None), (" G", "G}")),
        tempo=values[3],
        time=values[4],
        roadmap=values[5],
        arrangement=values[6],
        body=tuple(body),
        extras=extras,
    )


class TestWriteAwkwardSongProperty:
    """Property tests that start from a song whose values read may not be able to give back."""

    @settings(max_examples=400)
    @given(song=_awkward_songs())
    def test_any_song_write_accepts_reads_back_the_same(self, song: Song) -> None:
        """When write accepts a song with awkward values, read should give back the same song.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        # (the song is the @given parameter, drawn from good and awkward values)

        # Act
        try:
            text = write(song)
        except ChordProError:
            return
        event("write accepted")
        if any(isinstance(item, Section) for item in song.body):
            event("song has a section")
        if any(isinstance(item, Section) and item.lines for item in song.body):
            event("section has lines")

        # Assert
        ordered = sorted(
            (Extra(extra.text, min(extra.position, len(song.body))) for extra in song.extras),
            key=lambda extra: extra.position,
        )
        assert read(text) == replace(song, extras=tuple(ordered))
        assert write(read(text)) == text


_VALID_LINES = ("", "Lorem ipsum", "[G]Lorem ipsum", "{comment: Lorem}", "#Lorem", "[G] [D] |")
_TRAILING_JUNK = (" x", "}", " {c: y}", "x", " [G]")


class TestReadRefusesProperty:
    """Property tests for text that read must refuse, whatever valid lines surround it."""

    @settings(max_examples=100)
    @given(
        before=st.lists(st.sampled_from(_VALID_LINES), max_size=3),
        directive=st.sampled_from(("{title: Lorem}", "{comment: Lorem}", "{new_page}", "{key: G}")),
        junk=st.sampled_from(_TRAILING_JUNK),
        after=st.lists(st.sampled_from(_VALID_LINES), max_size=3),
    )
    def test_text_after_a_closing_brace_is_an_error(
        self, before: list[str], directive: str, junk: str, after: list[str]
    ) -> None:
        """When a directive line has text after its closing brace, read should raise an error.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "\n".join([*before, directive + junk, *after]) + "\n"

        # Act
        with pytest.raises(ChordProError, match="text after the closing brace"):
            read(text)

        # Assert
        # (the error is the whole check)

    @settings(max_examples=100)
    @given(
        before=st.lists(st.sampled_from(_VALID_LINES), max_size=3),
        marks=st.tuples(st.sampled_from(_CHORDS), st.sampled_from([*_CHORDS, "*cresc."])),
        after=st.lists(st.sampled_from(_VALID_LINES), max_size=3),
    )
    def test_two_marks_at_the_start_before_a_space_are_an_error(
        self, before: list[str], marks: tuple[str, str], after: list[str]
    ) -> None:
        """When two marks start a line that goes on with a space, read should raise an error.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        line = f"[{marks[0]}][{marks[1]}] Lorem ipsum"
        text = "\n".join([*before, line, *after]) + "\n"

        # Act
        with pytest.raises(ChordProError, match="lead-in chord"):
            read(text)

        # Assert
        # (the error is the whole check)


class TestReadByteOrderMarks:
    """Tests for byte order marks (U+FEFF) at the start of a line."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(chr(0xFEFF) * 2 + "Lorem\n", "Lorem", id="two at the start of the text"),
            pytest.param("{title: Lorem}\n" + chr(0xFEFF) + "Ipsum\n", "Ipsum", id="later line"),
            pytest.param("\n" + chr(0xFEFF) + chr(0xFEFF) + "Ipsum\n", "Ipsum", id="after a blank"),
            pytest.param(
                "\r" + chr(0xFEFF) + "Ipsum\r", "Ipsum", id="after a lone carriage return"
            ),
        ],
    )
    def test_marks_at_the_start_of_a_line_are_dropped(self, text: str, expected: str) -> None:
        """When a line starts with byte order marks, read should drop them from the lyric.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        # (the text comes from the parametrize table)

        # Act
        song = read(text)

        # Assert
        lyrics = [item.lyric for item in song.body if isinstance(item, Line)]
        assert lyrics == [expected]

    def test_mark_before_a_directive_is_dropped(self) -> None:
        """When a directive line starts with a byte order mark, read should still read it.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = "\n" + chr(0xFEFF) + "{title: Lorem}\n"

        # Act
        song = read(text)

        # Assert
        assert (song.title, song.body) == ("Lorem", ())


class TestWriteLineBreaks:
    """Tests for the line-break checks on header values, directives, comments and tokens."""

    @pytest.mark.parametrize(
        "song",
        [
            pytest.param(Song(title="Lorem" + chr(10) + "ipsum"), id="title"),
            pytest.param(Song(composer="Lorem" + chr(13) + "ipsum"), id="composer"),
            pytest.param(Song(copyright="Lorem" + chr(10)), id="copyright"),
            pytest.param(Song(ccli="0" + chr(10) + "1"), id="ccli"),
            pytest.param(Song(key="G" + chr(10)), id="key"),
            pytest.param(Song(tempo="6" + chr(10) + "0"), id="tempo"),
            pytest.param(Song(time="4/4" + chr(10)), id="time"),
            pytest.param(Song(roadmap="I-V1" + chr(10) + "C"), id="road map"),
            pytest.param(Song(arrangement="blues" + chr(10)), id="arrangement"),
            pytest.param(
                Song(
                    key="G",
                    body=(Section(SectionKind.VERSE, "Verse 1", (), key="A" + chr(10)),),
                ),
                id="section key",
            ),
            pytest.param(
                Song(extras=(Extra(text="{capo: 2}" + chr(10) + "{x_other: 1}", position=0),)),
                id="unknown directive",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.DIRECTIVE, text="{new_page}" + chr(10)),)),
                id="directive line",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="lorem" + chr(10) + "ipsum"),)),
                id="comment",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("G" + chr(10), "|")),)),
                id="chord-only token",
            ),
        ],
    )
    def test_line_break_is_an_error(self, song: Song) -> None:
        """When a value that must stay on one line holds a line break, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        # (the song comes from the parametrize table)

        # Act
        with pytest.raises(ChordProError) as caught:
            write(song)

        # Assert
        assert re.search("holds a line break", str(caught.value))


class TestWriteUnreadableSongs:
    """Tests for songs that read would change or refuse: write should raise an error."""

    @pytest.mark.parametrize(
        "song",
        [
            pytest.param(Song(title=" Lorem"), id="title with leading space"),
            pytest.param(Song(title="Lorem "), id="title with trailing space"),
            pytest.param(Song(title="Lorem} {ipsum"), id="title with brace pair"),
            pytest.param(Song(composer="Lorem}"), id="composer with brace"),
            pytest.param(Song(ccli=" 1"), id="ccli with leading space"),
            pytest.param(Song(key="G", body=(Section(SectionKind.VERSE, "a}", ()),)), id="brace"),
            pytest.param(Song(body=(Section(SectionKind.VERSE, "label=x", ()),)), id="label="),
            pytest.param(
                Song(key="G", body=(Section(SectionKind.VERSE, "Verse", (), key=" A"),)),
                id="padded section key",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem} {ipsum"),)), id="comment"
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text=" Lorem"),)), id="padded comment"
            ),
            pytest.param(
                Song(
                    body=(Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(0, "a]b"),)),)
                ),
                id="chord with bracket",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(0, ""),)),)),
                id="empty chord",
            ),
            pytest.param(
                Song(
                    body=(Line(kind=LineKind.LYRIC, lyric="Lorem", chords=(ChordMark(0, "*x"),)),)
                ),
                id="chord with star",
            ),
            pytest.param(
                Song(
                    body=(
                        Line(
                            kind=LineKind.LYRIC,
                            lyric="Lorem",
                            lead_in=ChordMark(0, "x", annotation=True),
                        ),
                    )
                ),
                id="annotation lead-in",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("G", "")),)), id="empty token"
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("a]",)),)), id="token bracket"
            ),
            pytest.param(Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=()),)), id="no tokens"),
            pytest.param(
                Song(body=(Line(kind=LineKind.DIRECTIVE, text="{new_page}"),)),
                id="directive line outside a section",
            ),
            pytest.param(Song(extras=(Extra("{title: Lorem}", 0),)), id="known extra"),
            pytest.param(Song(extras=(Extra("{capo: 2} x", 0),)), id="extra with trailing text"),
            pytest.param(Song(extras=(Extra("capo", 0),)), id="extra that is not a directive"),
            pytest.param(Song(extras=(Extra("{meta: ccli 1}", 0),)), id="ccli extra"),
            pytest.param(Song(extras=(Extra("{start_of_verse}", 0),)), id="section start extra"),
            pytest.param(Song(extras=(Extra("{end_of_chorus}", 0),)), id="section end extra"),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (Line(LineKind.DIRECTIVE, text="{meta: ccli 1}"),),
                        ),
                    )
                ),
                id="ccli directive line in a section",
            ),
            pytest.param(Song(extras=(Extra("{meta: mode minor}", 0),)), id="mode extra"),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (Line(LineKind.DIRECTIVE, text="{meta: mode minor}"),),
                        ),
                    ),
                ),
                id="mode directive line in a section",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric="Lorem", lead_in=ChordMark(5, "C")),)),
                id="lead-in with an index",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem", style="title"),)),  # type: ignore[arg-type]
                id="comment style that is another directive",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem", style="start_of_chorus"),)),  # type: ignore[arg-type]
                id="comment style that is a section start",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric="Lorem", tokens=("G",)),)),
                id="lyric line with tokens",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric="Lorem", text="Ipsum"),)),
                id="lyric line with text",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric="Lorem", style="comment"),)),
                id="lyric line with a style",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("G",), lyric="Lorem"),)),
                id="chord-only line with a lyric",
            ),
            pytest.param(
                Song(
                    body=(
                        Line(kind=LineKind.CHORDS_ONLY, tokens=("G",), chords=(ChordMark(0, "C"),)),
                    )
                ),
                id="chord-only line with chords",
            ),
            pytest.param(
                Song(
                    body=(
                        Line(kind=LineKind.CHORDS_ONLY, tokens=("G",), lead_in=ChordMark(0, "C")),
                    )
                ),
                id="chord-only line with a lead-in",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("G",), text="Lorem"),)),
                id="chord-only line with text",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.CHORDS_ONLY, tokens=("G",), style="comment"),)),
                id="chord-only line with a style",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem", lyric="Ipsum"),)),
                id="comment with a lyric",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem", tokens=("G",)),)),
                id="comment with tokens",
            ),
            pytest.param(
                Song(
                    body=(Line(kind=LineKind.COMMENT, text="Lorem", chords=(ChordMark(0, "C"),)),)
                ),
                id="comment with chords",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.COMMENT, text="Lorem", lead_in=ChordMark(0, "C")),)),
                id="comment with a lead-in",
            ),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (Line(LineKind.DIRECTIVE, text="{new_page}", style="comment"),),
                        ),
                    )
                ),
                id="directive line with a style",
            ),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (Line(LineKind.DIRECTIVE, text="{new_page}", lyric="Lorem"),),
                        ),
                    )
                ),
                id="directive line with a lyric",
            ),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (Line(LineKind.DIRECTIVE, text="{new_page}", tokens=("G",)),),
                        ),
                    )
                ),
                id="directive line with tokens",
            ),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (
                                Line(
                                    LineKind.DIRECTIVE,
                                    text="{new_page}",
                                    chords=(ChordMark(0, "C"),),
                                ),
                            ),
                        ),
                    )
                ),
                id="directive line with chords",
            ),
            pytest.param(
                Song(
                    body=(
                        Section(
                            SectionKind.VERSE,
                            "Verse",
                            (
                                Line(
                                    LineKind.DIRECTIVE, text="{new_page}", lead_in=ChordMark(0, "C")
                                ),
                            ),
                        ),
                    )
                ),
                id="directive line with a lead-in",
            ),
            pytest.param(
                Song(body=(Line(kind=LineKind.LYRIC, lyric=chr(0xFEFF) + "Lorem"),)),
                id="lyric starting with a byte order mark",
            ),
        ],
    )
    def test_song_that_would_read_back_differently_is_an_error(self, song: Song) -> None:
        """When a song would read back changed or be refused, write should raise an error.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        # (the song comes from the parametrize table)

        # Act
        with pytest.raises(ChordProError):
            write(song)

        # Assert
        # (the error is the whole check)

    def test_brace_inside_brackets_in_a_comment_is_written(self) -> None:
        """When a comment holds a brace inside brackets, write should accept it and read it back.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(body=(Line(kind=LineKind.COMMENT, text="Lorem [*} last time]"),))

        # Act
        text = write(song)

        # Assert
        assert read(text) == song


class TestDefaultLabel:
    """Tests of :func:`songsheets.chordpro.default_label`."""

    @pytest.mark.parametrize(
        ("kind", "label"),
        [
            (SectionKind.VERSE, "Verse"),
            (SectionKind.CHORUS, "Chorus"),
            (SectionKind.BRIDGE, "Bridge"),
            (SectionKind.READING, None),
        ],
        ids=["verse", "chorus", "bridge", "reading"],
    )
    def test_each_kind_has_its_label_or_none(self, kind: SectionKind, label: str | None) -> None:
        """When a section kind is given, default_label should return its label, or None.

        A reading has no default label.

        Function under test: :func:`songsheets.chordpro.default_label`
        """
        # Act
        result = default_label(kind)

        # Assert
        assert result == label


class TestReadModeMarker:
    """Tests of the mode marker in :func:`songsheets.chordpro.read`."""

    @pytest.mark.parametrize(
        ("value", "is_minor"), [("minor", True), ("Minor", True), ("major", False)]
    )
    def test_read_keeps_the_mode(self, value: str, is_minor: bool) -> None:
        """When a source has a mode marker, read should keep its value and no unknown directive.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{title: Lorem}", f"{{meta: mode {value}}}", "{key: G}")

        # Act
        song = read(text)

        # Assert
        assert (song.mode, song.is_minor, song.extras) == (value, is_minor, ())

    def test_no_marker_is_not_minor(self) -> None:
        """When a source has no mode marker, read should give no mode.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange & Act
        song = read(_cho("{title: Lorem}", "{key: G}"))

        # Assert
        assert (song.mode, song.is_minor) == (None, False)

    @pytest.mark.parametrize(
        ("line", "shown"),
        [
            ("{meta: mode dorian}", "dorian"),
            ("{meta: mode}", ""),
            ("{mode: dorian}", "dorian"),
        ],
    )
    def test_another_mode_is_refused(self, line: str, shown: str) -> None:
        """When a mode marker is neither minor nor major, read should name the line.

        Function under test: :func:`songsheets.chordpro.read`
        """
        # Arrange
        text = _cho("{title: Lorem}", line)

        # Act & Assert
        with pytest.raises(ChordProError) as caught:
            read(text)
        assert str(caught.value) == f"line 2: {{meta: mode}} takes minor or major, not {shown!r}"


class TestWriteModeMarker:
    """Tests of the mode marker in :func:`songsheets.chordpro.write`."""

    def test_write_puts_the_marker_after_the_ccli_line(self) -> None:
        """When a song has a mode, write should put its marker right after the ccli line.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = read(
            _cho("{title: Lorem}", "{key: G}", "{meta: mode minor}", "{meta: ccli 0000000}")
        )

        # Act
        written = write(song)

        # Assert
        assert written.splitlines()[:4] == [
            "{title: Lorem}",
            "{meta: ccli 0000000}",
            "{meta: mode minor}",
            "{key: G}",
        ]
        assert read(written) == song

    @pytest.mark.parametrize("value", ["minor", "Minor", "major"])
    def test_write_gives_the_mode_back(self, value: str) -> None:
        """When a song has a mode, write then read should give the same mode.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(title="Lorem", mode=value)

        # Act
        written = write(song)

        # Assert
        assert written == f"{{title: Lorem}}\n{{meta: mode {value}}}\n"
        assert read(written) == song

    @pytest.mark.parametrize("mode", ["dorian", "", " minor", "minor "])
    def test_write_refuses_another_mode(self, mode: str) -> None:
        """When a song's mode is neither minor nor major, write should raise.

        Function under test: :func:`songsheets.chordpro.write`
        """
        # Arrange
        song = Song(title="Lorem", mode=mode)

        # Act & Assert
        with pytest.raises(ChordProError, match=r"the mode value .* is not minor or major"):
            write(song)


class TestIsFast:
    def test_a_high_tempo_is_fast(self) -> None:
        """When the tempo is 300, is_fast should say yes.

        Function under test: :func:`songsheets.chordpro.is_fast`
        """
        # Arrange
        from songsheets.chordpro import is_fast

        # Act
        fast = is_fast(300)

        # Assert
        assert fast is True

    def test_a_low_tempo_is_not_fast(self) -> None:
        """When the tempo is 100, is_fast should say no.

        Function under test: :func:`songsheets.chordpro.is_fast`
        """
        # Arrange
        from songsheets.chordpro import is_fast

        # Act
        fast = is_fast(100)

        # Assert
        assert fast is False

    def test_the_limit_itself_is_not_fast(self) -> None:
        """When the tempo is 200, is_fast should say no.

        Function under test: :func:`songsheets.chordpro.is_fast`
        """
        # Arrange
        from songsheets.chordpro import is_fast

        # Act
        fast = is_fast(200)

        # Assert
        assert fast is False

    def test_one_past_the_limit_is_fast(self) -> None:
        """When the tempo is 201, is_fast should say yes.

        Function under test: :func:`songsheets.chordpro.is_fast`
        """
        # Arrange
        from songsheets.chordpro import is_fast

        # Act
        fast = is_fast(201)

        # Assert
        assert fast is True


class TestCountdown:
    def test_a_count_from_three_ends_at_zero(self) -> None:
        """When the count starts at 3, countdown should return 0.

        Function under test: :func:`songsheets.chordpro.countdown`
        """
        # Arrange
        from songsheets.chordpro import countdown

        # Act
        result = countdown(3)

        # Assert
        assert result == 0

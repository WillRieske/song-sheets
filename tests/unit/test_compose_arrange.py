"""Unit tests for :mod:`songsheets.compose.arrange` (spec section 5, decisions S5 and S6)."""

from dataclasses import replace

import pytest

from songsheets.chordpro import Line, LineKind, Section, SectionKind, Song
from songsheets.compose.arrange import (
    _in_one_key,
    _in_source_names,
    _names_in_one_key,
    _with_repeated_chorus,
    chart_notes,
    one_key_for_chart,
    repeated_for_chart,
)
from songsheets.compose.chart import keyed_chart, numbers_chart
from songsheets.compose.header import missing_notes
from songsheets.compose.model import TOO_WIDE, ComposeError
from songsheets.compose.packet import packet_chart
from songsheets.compose.sections import section_names, sections
from tests.compose_helpers import (
    CHORUS_AFTER,
    JOIN_NOTE,
    THIRD_PART,
    bridge,
    chorus,
    song_of,
    split_verse,
    texts,
    verse,
)

pytestmark = pytest.mark.usefixtures("lorem_license")


def road(roadmap: str | None, *parts: list[str], key: str | None = "G") -> Song:
    """Return a Lorem song in ``key`` with ``roadmap`` and the given sections."""
    head = ["{title: Lorem}"]
    head += [f"{{key: {key}}}"] if key else []
    head += [f"{{x_roadmap: {roadmap}}}"] if roadmap else []
    return song_of(*head, *(line for part in parts for line in part))


def labels(song: Song) -> list[str]:
    """Return the labels of the sections of ``song``, in order."""
    return [found.label for found in sections(song)]


def chords_of(section: Section) -> list[str]:
    """Return every chord on the lyric lines of ``section``, lead-ins first."""
    names: list[str] = []
    for line in section.lines:
        if line.lead_in is not None:
            names.append(line.lead_in.text)
        names.extend(mark.text for mark in line.chords)
    return names


TWO_KEYS = song_of(
    "{title: Lorem}",
    "{key: D}",
    "[A]Loose [D]words",
    *verse("Verse 1", "[D]Lorem [A/C#]ipsum"),
    "{key: E}",
    *chorus(
        "[E]Dolor [E/G#]sit",
        "[B7] Amet dolor",
        "[E] [B#/E] | [*cresc.]",
        "{comment: Play [E] then [B] twice}",
        label="Chorus",
    ),
    "{comment: Outro: [E] [B]}",
    "[B]Last [E]words",
)
"""D, then E from the chorus on; loose lines before and after the change."""


class TestInOneKey:
    """Tests for :func:`songsheets.compose.arrange._in_one_key`."""

    def test_chords_after_the_change_move_to_the_first_key(self) -> None:
        """When the source goes from D to E, the E chords should be written in D.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        moved = _in_one_key(TWO_KEYS)

        # Assert
        first, second = sections(moved)
        assert chords_of(first) == ["D", "A/C#"]
        assert chords_of(second) == ["D", "D/F#", "A7"]

    def test_a_directive_line_in_a_section_after_the_change_is_kept_as_it_is(self) -> None:
        """When a section after the change holds an unknown directive, _in_one_key should keep it.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}",
            "{key: D}",
            *verse("Verse 1", "[D]Lorem"),
            "{key: E}",
            *chorus("[E]Dolor", "{x_lorem: ipsum}", label="Chorus"),
        )

        # Act
        moved = _in_one_key(song)

        # Assert
        lines = sections(moved)[1].lines
        assert [line.kind for line in lines] == [LineKind.LYRIC, LineKind.DIRECTIVE]
        assert lines[1].text == "{x_lorem: ipsum}"

    def test_chord_only_lines_keep_bars_and_annotations(self) -> None:
        """When a chord-only line is moved, its chords should change and its marks not.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        moved = _in_one_key(TWO_KEYS)

        # Assert
        line = sections(moved)[1].lines[2]
        assert line.tokens == ("D", "A#/D", "|", "*cresc.")

    def test_comments_after_the_change_move_their_chords(self) -> None:
        """When a note holds chords after the change, they should be in the first key.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        moved = _in_one_key(TWO_KEYS)

        # Assert
        assert sections(moved)[1].lines[3].text == "Play [D] then [A] twice"
        outside = [item for item in moved.body if isinstance(item, Line)]
        assert [item.text for item in outside if item.kind is LineKind.COMMENT] == [
            "Outro: [D] [A]"
        ]

    def test_lines_outside_sections_follow_the_key_in_force_at_their_place(self) -> None:
        """When loose lines stand before and after the change, each should follow its place.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        moved = _in_one_key(TWO_KEYS)

        # Assert
        loose = [item for item in moved.body if isinstance(item, Line)]
        assert [mark.text for mark in loose[0].chords] == ["A", "D"]
        assert [mark.text for mark in loose[-1].chords] == ["A", "D"]

    def test_lines_before_the_change_are_not_moved(self) -> None:
        """When a note stands before the section that changes key, it should stay as written.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", "{comment: Intro: [A]}",
            *verse("Verse 1", "[D]Lorem"), "{key: E}",
            *chorus("[E]Ipsum"),
        )  # fmt: skip

        # Act
        moved = _in_one_key(song)

        # Assert
        first = moved.body[0]
        assert isinstance(first, Line)
        assert first.text == "Intro: [A]"

    def test_no_section_keeps_a_key(self) -> None:
        """When the arranged song is read, no section should hold a key change.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        moved = _in_one_key(TWO_KEYS)

        # Assert
        assert all(found.key is None for found in sections(moved))
        assert moved.key == "D"

    def test_the_chart_has_no_cue_and_one_column(self) -> None:
        """When the arranged song is built in A, it should have no cue and one paragraph.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Act
        built = keyed_chart(_in_one_key(TWO_KEYS), ("A",))

        # Assert
        assert len(built.document.paragraphs) == 1
        assert not any("modulate" in line for line in texts(built.document))

    def test_a_source_with_one_key_is_refused(self) -> None:
        """When the source has no key change, it should be refused.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = road(None, verse("Verse 1", "[G]Lorem"))

        # Act / Assert
        with pytest.raises(ComposeError, match="the song source has no key change"):
            _in_one_key(song)

    @pytest.mark.parametrize(
        ("key", "message"),
        [(None, "no {key}"), ("H", r"\{key: H\}")],
    )
    def test_a_missing_or_bad_key_gives_the_key_message(
        self, key: str | None, message: str
    ) -> None:
        """When the song has no key or a bad one, the message should say so.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = road(None, verse("Verse 1", "[G]Lorem"), key=key)

        # Act / Assert
        with pytest.raises(ComposeError, match=message):
            _in_one_key(song)

    def test_a_chord_that_cannot_be_moved_names_its_section(self) -> None:
        """When a chord cannot be read, the error should name the section.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", *verse("Verse 1", "[D]Lorem"), "{key: E}",
            *chorus("[Q9]Ipsum", label="Refrain"),
        )  # fmt: skip

        # Act / Assert
        with pytest.raises(ComposeError, match="Refrain"):
            _in_one_key(song)

    def test_one_section_with_the_second_parts_chords_in_the_first_key(self) -> None:
        """When a verse goes on in D, _in_one_key should give one Verse 3 written in C.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = split_verse(second=("{comment_italic: soft}", "[D]Dolor [A]sit"))

        # Act
        moved = _in_one_key(song)

        # Assert
        (only,) = sections(moved)
        assert only.label == "Verse 3"
        assert chords_of(only) == ["C", "C", "G"]
        assert [line.text for line in only.lines if line.kind is LineKind.COMMENT] == ["soft"]
        assert [line.lyric for line in only.lines if line.kind is LineKind.LYRIC] == [
            "Lorem ipsum",
            "Dolor sit",
        ]

    def test_the_road_map_token_still_finds_the_joined_section(self) -> None:
        """When the road map has V3, the chart of the joined song should keep it once.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange & Act
        moved = _in_one_key(split_verse(roadmap="V3-C", after=CHORUS_AFTER))

        # Assert
        assert moved.roadmap == "V3-C"
        assert labels(moved) == ["Verse 3", "Chorus"]

    def test_a_chart_with_it_prints_the_label_once(self) -> None:
        """When a joined verse is charted, the label should print once and no cue should.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        printed = texts(keyed_chart(_in_one_key(song), ("C",)).document)

        # Assert
        assert printed.count("Verse 3") == 1
        assert not any("modulate" in text for text in printed)

    def test_a_source_with_one_key_is_told_to_leave_the_option_out(self) -> None:
        """When the source has no key change, the refusal should say which option to leave out.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = road(None, verse("Verse 1", "[G]Lorem"))

        # Act & Assert
        with pytest.raises(ComposeError, match=r"leave no-key-change out$"):
            _in_one_key(song, "no-key-change")

    def test_a_chord_in_a_note_after_the_change_that_is_a_cue_is_refused_as_the_chart_does(
        self,
    ) -> None:
        """When a note holds ``[*cresc.]``, the arranging should refuse it as the chart does.

        Function under test: :func:`songsheets.compose.arrange._in_one_key`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", *verse("Verse 1", "[D]Lorem"), "{key: E}",
            *chorus("[E]Ipsum", "{comment: Play [*cresc.]}", label="Refrain"),
        )  # fmt: skip

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Refrain: "):
            _in_one_key(song)
        with pytest.raises(ComposeError, match=r"^Refrain, line 2: "):
            numbers_chart(song)


class TestWithRepeatedChorus:
    """Tests for :func:`songsheets.compose.arrange._with_repeated_chorus`."""

    V1 = verse("Verse 1", "[G]Lorem")
    V2 = verse("Verse 2", "[G]Dolor")
    V3 = verse("Verse 3", "[G]Amet")
    C = chorus("[C]Ipsum")
    B = bridge("[D]Sit")

    def test_the_chorus_follows_every_verse(self) -> None:
        """When the road map sings the chorus after each verse, each printing should be there.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: G}", "{x_roadmap: V1-C-V2-C}",
            "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}",
            "{start_of_chorus}", "[C]Ipsum", "{end_of_chorus}",
            "{start_of_verse: Verse 2}", "[G]Dolor", "{end_of_verse}",
        )  # fmt: skip

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Verse 2", "Chorus"]

    def test_a_double_chorus_at_the_end_is_printed_once(self) -> None:
        """When the road map ends V3-CC, the chorus should follow each verse once.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == [
            "Verse 1", "Chorus", "Verse 2", "Chorus", "Verse 3", "Chorus",
        ]  # fmt: skip
        assert arranged.song.roadmap == "V1-C-V2-C-V3-CC"

    def test_a_chorus_is_not_printed_twice_running(self) -> None:
        """When the bridge is not printed again, the chorus should not be printed twice running.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-B-C-B-C", self.V1, self.C, self.B)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Bridge", "Chorus"]

    def test_a_skipped_verse_is_gone_and_the_chorus_stays_at_each_turn(self) -> None:
        """When a verse is skipped, its tokens should go and the other turns should stay.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        arranged = _with_repeated_chorus(song, skip=("Verse 2",))

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Verse 3", "Chorus"]
        assert arranged.song.roadmap == "V1-C-C-V3-CC"
        assert arranged.notes[0].startswith("dropped Verse 2")

    def test_a_skipped_second_copy_leaves_the_first_for_every_turn(self) -> None:
        """When Chorus#2 is skipped, the first copy should be printed at each turn.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, self.V2, self.C)

        # Act
        arranged = _with_repeated_chorus(song, skip=("Chorus#2",))

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Verse 2", "Chorus"]
        assert arranged.notes[0].startswith("dropped Chorus#2")

    def test_copies_with_different_chords_are_each_printed_at_their_turn(self) -> None:
        """When two written copies differ in chords, each should come at its turn, then the last.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        second = chorus("[D]Ipsum")
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, second, self.V3)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        found = sections(arranged.song)
        assert [chords_of(item) for item in found if item.kind is SectionKind.CHORUS] == [
            ["C"],
            ["D"],
            ["D"],
        ]

    def test_an_unnamed_section_stays_after_the_one_written_before_it(self) -> None:
        """When the road map never names a section, it should follow the section before it.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, self.B, self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Bridge", "Verse 2", "Chorus"]

    def test_a_note_after_the_chorus_is_printed_once(self) -> None:
        """When a note follows the chorus, it should follow its first printing only.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, ["{comment: Hold}"], self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        body = arranged.song.body
        kinds = [item.label if isinstance(item, Section) else item.text for item in body]
        assert kinds == ["Verse 1", "Chorus", "Hold", "Verse 2", "Chorus"]

    def test_a_note_after_a_skipped_section_follows_the_one_before(self) -> None:
        """When the section a note follows is skipped, it should follow the nearest printed.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, self.V3, ["{comment: Hold}"], self.V2)

        # Act
        arranged = _with_repeated_chorus(song, skip=("Verse 3",))

        # Assert
        body = arranged.song.body
        kinds = [item.label if isinstance(item, Section) else item.text for item in body]
        assert kinds == ["Verse 1", "Chorus", "Hold", "Verse 2", "Chorus"]

    def test_a_note_before_every_section_stays_first(self) -> None:
        """When a note is written before any section, it should stay first.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C", ["{comment: Intro}"], self.V1, self.C)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        first = arranged.song.body[0]
        assert isinstance(first, Line)
        assert first.text == "Intro"

    def test_a_pre_chorus_is_printed_once(self) -> None:
        """When the road map names a pre-chorus twice, it should be printed once.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        pre = verse("Prechorus", "[G]Sed")
        song = road("V1-P-C-V2-P-C", self.V1, pre, self.C, self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == [
            "Verse 1", "Prechorus", "Chorus", "Verse 2", "Chorus",
        ]  # fmt: skip

    def test_a_token_with_no_section_makes_nothing_and_a_note(self) -> None:
        """When the road map has an I with no section, it should print nothing and note it.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("I-V1-C", self.V1, self.C)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus"]
        assert any("road map token I" in note for note in arranged.notes)

    def test_the_chart_builds_without_an_error_about_names(self) -> None:
        """When a chorus is printed three times, the chart should still build.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        built = keyed_chart(_with_repeated_chorus(song).song, ("G",))

        # Assert
        assert texts(built.document).count("Chorus") == 3

    def test_a_song_with_the_chorus_written_out_keeps_its_order(self) -> None:
        """When the chorus is written after each verse, the body order should not change.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, self.V2, self.C)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert arranged.song.body == song.body

    def test_a_source_with_no_road_map_is_refused(self) -> None:
        """When the source has no road map, it should be refused.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road(None, self.V1, self.C)

        # Act / Assert
        with pytest.raises(ComposeError, match="no road map"):
            _with_repeated_chorus(song)

    def test_a_token_naming_no_section_is_refused(self) -> None:
        """When a token names no section, it should be refused naming the token.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-B", self.V1, self.C)

        # Act / Assert
        with pytest.raises(ComposeError, match="road map token B"):
            _with_repeated_chorus(song)

    def test_a_source_that_changes_key_is_refused(self) -> None:
        """When the source changes key, it should be refused and name the other option.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", "{x_roadmap: V1-C}", *self.V1, "{key: E}", *self.C,
        )  # fmt: skip

        # Act / Assert
        with pytest.raises(ComposeError, match="no-key-change"):
            _with_repeated_chorus(song)

    def test_every_written_copy_is_printed_at_its_turn(self) -> None:
        """When each section is written twice and the road map names each twice, none is lost.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road(
            "V1-V1-C-V2-V2-CC",
            verse("Verse 1", "[G]Lorem"), verse("Verse 1", "[G]Lorem"),
            chorus("[C]Ipsum"), chorus("[C]Ipsum"),
            verse("Verse 2", "[G]Dolor"), verse("Verse 2", "[G]Dolor"),
        )  # fmt: skip

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == [
            "Verse 1", "Verse 1", "Chorus", "Verse 2", "Verse 2", "Chorus",
        ]  # fmt: skip

    def test_a_written_copy_with_no_turn_is_kept_after_the_section_before_it(self) -> None:
        """When two choruses differ and the road map sings one, the other should be kept.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2", self.V1, self.C, chorus("[D]Ipsum"), self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Chorus", "Verse 2"]

    def test_a_copy_that_repeats_a_printed_one_is_left_out(self) -> None:
        """When a written copy is the same as a printed one, it should not be printed again.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2", self.V1, self.C, self.C, self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus", "Verse 2"]

    def test_two_turns_in_a_row_with_different_chords_both_print(self) -> None:
        """When consecutive turns take copies with different chords, both should print.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-CC", self.V1, self.C, chorus("[D]Ipsum"))

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        found = sections(arranged.song)
        assert [chords_of(item) for item in found[1:]] == [["C"], ["D"]]

    def test_a_reading_in_the_road_map_is_printed_at_its_place(self) -> None:
        """When the road map names a reading, it should be printed once at its place.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        reading = verse("Reading", "Lorem ipsum dolor")
        song = road("V1-R-C-V2-C", self.V1, reading, self.C, self.V2)

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Reading", "Chorus", "Verse 2", "Chorus"]

    def test_a_token_naming_a_skipped_section_prints_nothing(self) -> None:
        """When a token names a skipped section, nothing should be printed for it.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-B-C", self.V1, self.B, self.C)

        # Act
        arranged = _with_repeated_chorus(song, skip=("Bridge",))

        # Assert
        assert labels(arranged.song) == ["Verse 1", "Chorus"]

    def test_the_numbers_chart_and_packet_chart_build_the_result(self) -> None:
        """When the arranged song is built as numbers or packet chart, each should print it.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road("V1-C-V2-C", self.V1, self.C, self.V2)
        arranged = _with_repeated_chorus(song).song

        # Act
        numbers = numbers_chart(arranged)
        packet = packet_chart(arranged, ("G",))

        # Assert
        assert texts(numbers.document).count("Chorus") == 2
        assert texts(packet.document).count("Chorus") == 2

    def test_each_printed_section_knows_its_name_in_the_source(self) -> None:
        """When the chorus is printed after each verse, printed_names should name the source.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road(
            "V1-C-V2-C",
            verse("Verse 1", "[G]Lorem"),
            chorus("[C]Dolor"),
            verse("Verse 2", "[G]Amet"),
        )

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert arranged.printed_names == ("Verse 1", "Chorus", "Verse 2", "Chorus")

    def test_the_chorus_follows_the_one_verse_and_names_stay_the_source_names(self) -> None:
        """When a joined verse is arranged, _with_repeated_chorus should print it once.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = split_verse(roadmap="V3-C-V3", after=CHORUS_AFTER)

        # Act
        arranged = _with_repeated_chorus(_in_one_key(song))

        # Assert
        assert labels(arranged.song) == ["Verse 3", "Chorus"]
        assert arranged.printed_names == ("Verse 3", "Chorus")

    def test_a_skip_taken_as_the_joined_names_drops_the_whole_verse(self) -> None:
        """When Verse 3 is skipped, _with_repeated_chorus should drop it and note it once.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = split_verse(roadmap="V3-C", after=CHORUS_AFTER)
        skip = _names_in_one_key(song, ("Verse 3",))

        # Act
        arranged = _with_repeated_chorus(_in_one_key(song), skip)

        # Assert
        assert labels(arranged.song) == ["Chorus"]
        assert arranged.notes == ("dropped Verse 3: Lorem ipsum ...",)

    def test_a_source_with_no_road_map_is_told_what_to_write(self) -> None:
        """When the source has no road map, the refusal should say how to give one.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road(None, self.V1, self.C)

        # Act & Assert
        with pytest.raises(ComposeError) as build:
            _with_repeated_chorus(song)
        with pytest.raises(ComposeError) as service:
            _with_repeated_chorus(song, option="repeat-chorus")
        assert str(build.value).endswith("; write {x_roadmap: ...} in the song source")
        assert str(service.value).endswith(
            "; give roadmap ... on the service line, or write {x_roadmap: ...} in the song source"
        )

    @pytest.mark.parametrize(
        ("option", "other"),
        [("--repeat-chorus", "--no-key-change"), ("repeat-chorus", "no-key-change")],
    )
    def test_a_source_that_changes_key_is_told_to_give_the_other_option_as_written(
        self, option: str, other: str
    ) -> None:
        """When the source changes key, the refusal should spell the other option as written.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", "{x_roadmap: V1-C}", *self.V1, "{key: E}", *self.C,
        )  # fmt: skip

        # Act & Assert
        with pytest.raises(ComposeError, match=f"^{option}: .*; give {other} too, since"):
            _with_repeated_chorus(song, option=option, no_key_change=other)

    def test_each_line_outside_the_sections_knows_its_number_in_the_source(self) -> None:
        """When the road map reorders sections, loose lines should keep their source numbers.

        Function under test: :func:`songsheets.compose.arrange._with_repeated_chorus`
        """
        # Arrange
        song = road(
            "V2-V1", verse("Verse 1", "[G]Lorem"), ["[G]Dolor"],
            verse("Verse 2", "[G]Amet"), ["[G]Sit"],
        )  # fmt: skip

        # Act
        arranged = _with_repeated_chorus(song)

        # Assert
        assert [item.lyric for item in arranged.song.body if isinstance(item, Line)] == [
            "Sit",
            "Dolor",
        ]
        assert arranged.loose == (2, 1)


class TestRepeatedForChart:
    """Tests for :func:`songsheets.compose.arrange.repeated_for_chart`."""

    V1 = verse("Verse 1", "[G]Lorem")
    V2 = verse("Verse 2", "[G]Dolor")
    V3 = verse("Verse 3", "[G]Amet")
    C = chorus("[C]Ipsum")

    def test_with_no_skip_it_is_the_repeated_chorus_as_it_is(self) -> None:
        """When nothing is skipped, repeated_for_chart should give what _with_repeated_chorus does.

        Function under test: :func:`songsheets.compose.arrange.repeated_for_chart`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        arranged = repeated_for_chart(song)

        # Assert
        assert arranged == _with_repeated_chorus(song)

    def test_a_skip_that_doubles_a_chorus_adds_the_note_after_the_others(self) -> None:
        """When a skip leaves the chorus twice running, the doubled-chorus note should come last.

        The arranged song is built with the skip's section gone, so only the source can say
        that the chorus now runs twice.

        Function under test: :func:`songsheets.compose.arrange.repeated_for_chart`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        arranged = repeated_for_chart(song, skip=("Verse 2",))

        # Assert
        plain = _with_repeated_chorus(song, skip=("Verse 2",))
        assert arranged.notes[:-1] == plain.notes
        assert arranged.notes[-1].startswith("skipping Verse 2 leaves C twice running")
        assert arranged.song == plain.song

    def test_a_skip_that_doubles_nothing_adds_no_note(self) -> None:
        """When a skip leaves no chorus twice running, repeated_for_chart should add no note.

        Function under test: :func:`songsheets.compose.arrange.repeated_for_chart`
        """
        # Arrange
        song = road("V1-C-V2-C-V3-CC", self.V1, self.C, self.V2, self.V3)

        # Act
        arranged = repeated_for_chart(song, skip=("Verse 1",))

        # Assert
        assert arranged.notes == _with_repeated_chorus(song, skip=("Verse 1",)).notes

    def test_a_refusal_starts_with_the_option_as_the_caller_writes_it(self) -> None:
        """When the source has no road map, the refusal should start with the given option.

        Function under test: :func:`songsheets.compose.arrange.repeated_for_chart`
        """
        # Arrange
        song = road(None, self.V1, self.C)

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^repeat-chorus: the song source has no road map"):
            repeated_for_chart(song, option="repeat-chorus")

    def test_a_refusal_for_a_service_line_spells_both_options_as_it_does(self) -> None:
        """When a service line gives repeat-chorus, the refusal should say no-key-change, not --.

        Function under test: :func:`songsheets.compose.arrange.repeated_for_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: D}", "{x_roadmap: V1-C}", *self.V1, "{key: E}", *self.C,
        )  # fmt: skip

        # Act & Assert
        with pytest.raises(ComposeError, match=r"give no-key-change too"):
            repeated_for_chart(song, (), "repeat-chorus", "no-key-change")
        with pytest.raises(ComposeError, match=r"give --no-key-change too"):
            repeated_for_chart(song)


class TestInSourceNames:
    """Tests for :func:`songsheets.compose.arrange._in_source_names`."""

    def test_a_note_about_a_printing_is_turned_back_and_repeats_are_dropped(self) -> None:
        """When one chorus line is noted at each printing, the source name should come once.

        Function under test: :func:`songsheets.compose.arrange._in_source_names`
        """
        # Arrange
        song = road(
            "V1-C-V2-C",
            verse("Verse 1", "[G]Lorem"),
            chorus("[C]Dolor"),
            verse("Verse 2", "[G]Amet"),
        )
        arranged = _with_repeated_chorus(song)
        notes = (
            "Chorus, line 1: the line is wider than the column and is not cut",
            "Chorus#2, line 1: the line is wider than the column and is not cut",
            "Verse 2, line 1: other",
            "no {tempo}: the tempo is left out",
        )

        # Act
        turned = _in_source_names(arranged, notes)

        # Assert
        assert turned == (
            "Chorus, line 1: the line is wider than the column and is not cut",
            "Verse 2, line 1: other",
            "no {tempo}: the tempo is left out",
        )

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            (
                "words between Verse 2 and Chorus#2 are printed with no label",
                "words between Verse 2 and Chorus are printed with no label",
            ),
            (
                "words between Chorus#2 and Verse 2 are printed with no label",
                "words between Chorus and Verse 2 are printed with no label",
            ),
            (
                "words after Chorus#2 are printed with no label",
                "words after Chorus are printed with no label",
            ),
        ],
    )
    def test_a_note_about_words_between_or_after_sections_is_turned_back(
        self, note: str, expected: str
    ) -> None:
        """When a note names a repeated chorus by its printing, it should name the source.

        Function under test: :func:`songsheets.compose.arrange._in_source_names`
        """
        # Arrange
        song = road(
            "V1-C-V2-C",
            verse("Verse 1", "[G]Lorem"),
            chorus("[C]Dolor"),
            verse("Verse 2", "[G]Amet"),
        )
        arranged = _with_repeated_chorus(song)

        # Act
        turned = _in_source_names(arranged, (note,))

        # Assert
        assert turned == (expected,)

    def test_a_note_about_a_line_outside_the_sections_is_turned_back_to_its_source_number(
        self,
    ) -> None:
        """When the road map moves a loose line, a note about it should name its source line.

        Function under test: :func:`songsheets.compose.arrange._in_source_names`
        """
        # Arrange
        song = road(
            "V2-V1", verse("Verse 1", "[G]Lorem"), ["[G]Dolor"],
            verse("Verse 2", "[G]Amet"), ["[G]Sit"],
        )  # fmt: skip
        arranged = _with_repeated_chorus(song)
        notes = (
            "item 1 outside the sections: the line is wider than the column and is not cut",
            "item 3 outside the sections: other",
            "no {tempo}: the tempo is left out",
        )

        # Act
        turned = _in_source_names(arranged, notes)

        # Assert
        assert turned == (
            "item 2 outside the sections: the line is wider than the column and is not cut",
            "item 3 outside the sections: other",
            "no {tempo}: the tempo is left out",
        )

    def test_a_name_clash_in_the_arranged_song_leaves_the_notes_as_given(self) -> None:
        """When the arranged song has two sections of one name, _in_source_names should keep notes.

        Function under test: :func:`songsheets.compose.arrange._in_source_names`
        """
        # Arrange
        song = road(
            "V1-C-V2-C",
            chorus("[C]Dolor", label="Chorus"),
            verse("Verse 1", "[C]Amet"),
            verse("Verse 2", "[C]Sit"),
            chorus("[C]Elit", label="Chorus#2"),
        )
        section_names(song)
        arranged = repeated_for_chart(song)
        with pytest.raises(ComposeError):
            section_names(arranged.song)
        notes = ("Chorus#2, line 1: other", "Chorus#2, line 1: other")

        # Act
        turned = _in_source_names(arranged, notes)

        # Assert
        assert turned == notes


class TestChartNotes:
    """Tests for :func:`songsheets.compose.arrange.chart_notes`."""

    WIDE = "[G]" + " ".join(["Lorem ipsum dolor sit amet"] * 8)

    def test_the_arrangements_notes_stand_after_the_missing_header_notes(self) -> None:
        """When a chart notes a missing header and more, the arrangement's notes should follow it.

        Function under test: :func:`songsheets.compose.arrange.chart_notes`
        """
        # Arrange
        song = road(
            "V1-C-V2",
            verse("Verse 1", "[G]Lorem"), chorus("[C]Dolor"), verse("Verse 2", "[G]Amet"),
        )  # fmt: skip
        arranged = replace(_with_repeated_chorus(song), notes=("an arranging note",))
        header = tuple(missing_notes(arranged.song))
        assert header

        # Act
        notes = chart_notes(arranged, (*header, "later"))

        # Assert
        assert notes == (*header, "an arranging note", "later")

    def test_a_note_about_a_wide_loose_line_names_the_line_the_source_has(self) -> None:
        """When the road map moves a wide loose line, the chart's note should give its source line.

        Function under test: :func:`songsheets.compose.arrange.chart_notes`
        """
        # Arrange
        song = road(
            "V2-V1", verse("Verse 1", "[G]Lorem"), ["[G]Dolor"],
            verse("Verse 2", "[G]Amet"), [self.WIDE],
        )  # fmt: skip
        arranged = _with_repeated_chorus(song)
        plain = numbers_chart(song).notes
        built = numbers_chart(arranged.song).notes

        # Act
        notes = chart_notes(arranged, built)

        # Assert
        assert "item 2 outside the sections: the line is " + TOO_WIDE in plain
        assert "item 1 outside the sections: the line is " + TOO_WIDE in built
        assert "item 2 outside the sections: the line is " + TOO_WIDE in notes
        assert "item 1 outside the sections: the line is " + TOO_WIDE not in notes


class TestNamesInOneKey:
    """Tests for :func:`songsheets.compose.arrange._names_in_one_key`."""

    def test_a_later_section_with_the_label_is_counted_without_the_part(self) -> None:
        """When a label comes again after a joined part, its name should be one sooner.

        Function under test: :func:`songsheets.compose.arrange._names_in_one_key`
        """
        # Arrange
        again = ("{key: E}", "{start_of_verse: Verse 3}", "[E]Lorem ipsum", "{end_of_verse}")
        song = split_verse(after=(*again, *CHORUS_AFTER))

        # Act
        names = _names_in_one_key(song, ("Verse 3#3", "Verse 3"))

        # Assert
        assert section_names(song) == ("Verse 3", "Verse 3#2", "Verse 3#3", "Chorus")
        assert names == ("Verse 3", "Verse 3#2")

    def test_the_second_part_alone_cannot_be_skipped_in_one_section(self) -> None:
        """When only the second part is named, _names_in_one_key should refuse and say why.

        Function under test: :func:`songsheets.compose.arrange._names_in_one_key`
        """
        # Arrange
        song = split_verse()

        # Act & Assert
        with pytest.raises(ComposeError, match=r"Verse 3#2 is the rest of Verse 3"):
            _names_in_one_key(song, ("Verse 3#2",))

    def test_a_name_that_matches_nothing_is_refused_as_skip_refuses_it(self) -> None:
        """When a name matches no section, _names_in_one_key should list the sections.

        Function under test: :func:`songsheets.compose.arrange._names_in_one_key`
        """
        # Arrange
        song = split_verse()

        # Act & Assert
        with pytest.raises(ComposeError, match=r"--skip Verse 9: the song has no section"):
            _names_in_one_key(song, ("Verse 9",))


class TestOneKeyForChart:
    """Tests for :func:`songsheets.compose.arrange.one_key_for_chart`."""

    def test_the_song_is_joined_the_skip_follows_and_the_join_is_noted(self) -> None:
        """When a verse has two parts, one_key_for_chart should give the joined song and a note.

        Function under test: :func:`songsheets.compose.arrange.one_key_for_chart`
        """
        # Arrange
        song = split_verse(after=(*THIRD_PART, *CHORUS_AFTER))

        # Act
        found = one_key_for_chart(song, ("Chorus",))

        # Assert
        assert labels(found.song) == ["Verse 3", "Chorus"]
        assert found.skip == ("Chorus",)
        assert found.notes == (JOIN_NOTE,)

    def test_a_skipped_verse_is_not_noted(self) -> None:
        """When the joined verse is skipped, one_key_for_chart should make no note.

        Function under test: :func:`songsheets.compose.arrange.one_key_for_chart`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act
        found = one_key_for_chart(song, ("Verse 3",))

        # Assert
        assert found.notes == ()

    def test_a_source_with_no_key_change_is_refused_with_the_option_first(self) -> None:
        """When the source has one key, one_key_for_chart should name the option it was given.

        Function under test: :func:`songsheets.compose.arrange.one_key_for_chart`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: C}", *verse("Verse 1", "[C]Lorem"))

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^no-key-change: the song source has no key"):
            one_key_for_chart(song, (), "no-key-change")

    @pytest.mark.parametrize(
        ("option", "write"),
        [("--no-key-change", '--skip "Verse 3"'), ("no-key-change", "skip Verse 3")],
    )
    def test_the_second_part_alone_is_refused_and_the_message_says_what_to_write(
        self, option: str, write: str
    ) -> None:
        """When only the second part is skipped, the refusal should say how to skip the verse.

        Function under test: :func:`songsheets.compose.arrange.one_key_for_chart`
        """
        # Arrange
        song = split_verse(after=CHORUS_AFTER)

        # Act & Assert
        with pytest.raises(ComposeError) as caught:
            one_key_for_chart(song, ("Verse 3#2",), option)
        assert str(caught.value).startswith(f"{option}: ")
        assert str(caught.value).endswith(f"write {write}")

"""Unit tests for :mod:`songsheets.compose.chart` (rules section 2; spec 4.1, D12, D27)."""

import re

import pytest

from songsheets.chordpro import Song
from songsheets.compose.chart import _cue_keys, chart_keys, keyed_chart, numbers_chart
from songsheets.compose.model import ComposeError, is_layout_note
from songsheets.compose.text import run_width
from songsheets.docx_io import Document, Line, Run, from_bytes, to_bytes
from songsheets.profile import ALLOWANCE
from tests.compose_helpers import (
    CHORUS_AFTER,
    LICENSE,
    all_lines,
    chord_starts,
    song_of,
    split_verse,
    text_of,
    texts,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

FLAT_SIGN = chr(0x266D)

LOREM_VERSE = ("{start_of_verse: Verse 1}", "[G]Lorem ipsum", "{end_of_verse}")
"""A verse; where the keys are all a test is about, any verse will do."""

LOREM_CHORUS = ("{start_of_chorus}", "[G]Dolor sit", "{end_of_chorus}")
"""A chorus, the section a later ``{key}`` comes before."""

KEY_CHANGE_SOURCE = (
    "{title: Lorem}",
    "{key: D}",
    "{start_of_verse: Verse 1}",
    "[D]Lorem ipsum",
    "{end_of_verse}",
    "{key: E}",
    "{start_of_chorus}",
    "[E]Dolor sit",
    "{end_of_chorus}",
)
"""A source in D that changes to E before its chorus."""

LOREM = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit, Amet Lorem}",
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{tempo: 64}",
    "{x_roadmap: I-V1-C-B-C}",
    "{comment_italic: intro: [G] [C] [D] x2}",
    "{start_of_verse: Verse 1}",
    "{comment_italic: lorem solum}",
    "[G]Lorem ipsum dolor [G/B]sit am[C]et",
    "[Em]Ut enim ad [C]minim [*cresc.]",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor [D]sit amet [Em]lorem",
    "[A] [E] | [F]",
    "{end_of_chorus}",
    "{start_of_bridge}",
    "[Am]Excepteur sint [F]occaecat",
    "{end_of_bridge}",
)
"""A Lorem source with an intro note, a cue after a label, an annotation and a chord-only line."""

KEY_CHANGE = (
    "{title: Lorem Ipsum}",
    "{composer: Dolor Sit}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{x_roadmap: V1-C-C}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor sit [E]amet",
    "{end_of_chorus}",
)
"""Only the last chorus follows the key change, written again in A (D12)."""

SAME_KEY = "Chorus: {key: G} names the key already in force, so there is no key change"
"""The error for a second {key} that names the key already in force (decision 6)."""


SPLIT_VERSE = split_verse(roadmap="V3-C", after=CHORUS_AFTER)
"""A verse written as two sections, the second after a ``{key}``, then a chorus."""


class TestNumbersChart:
    """Tests of :func:`songsheets.compose.chart.numbers_chart`."""

    def test_the_house_layout(self) -> None:
        """When a Lorem source is built in numbers, numbers_chart should follow rules 2.1 to 2.7.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(*LOREM)

        # Act
        built = numbers_chart(song)

        # Assert
        lines = texts(built.document)
        assert lines[:4] == [
            "Lorem Ipsum",
            "Dolor Sit, Amet Lorem",
            "I-V1-C-B-C    64 bpm       Key: ",
            "",
        ]
        assert lines[4] == "intro: 1 4 5 x2"
        assert lines[5] == "Verse 1  lorem solum"
        assert lines[6].startswith("1") and lines[7] == "Lorem ipsum dolor sit amet"
        assert lines[9] == "Ut enim ad minim  cresc."
        assert lines[10] == ""
        assert "2 6 | " + FLAT_SIGN + "7" in lines
        assert lines[-3:] == [
            "",
            f"CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # {LICENSE}",
            "",
        ]
        assert built.notes == ()

    def test_one_paragraph_with_house_spacing_and_page(self) -> None:
        """When a single-key chart is built, it should be one paragraph, single spaced.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        document = numbers_chart(song_of(*LOREM)).document

        # Assert
        assert len(document.paragraphs) == 1
        paragraph = document.paragraphs[0]
        assert (paragraph.spacing_after, paragraph.line_spacing) == (0, 240)
        assert paragraph.lines[-1] == Line((), 7)
        assert document.page.columns == 2 and document.page.margin_bottom == 288
        assert from_bytes(to_bytes(document)) == document

    def test_numbers_restart_from_one_after_a_key_change(self) -> None:
        """When the key changes, numbers_chart should count from the new key: D in A... is 4.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        lines = texts(numbers_chart(song_of(*KEY_CHANGE)).document)

        # Assert
        second = lines.index("Chorus  modulate up a whole step")
        assert lines[second + 1].split() == ["4", "5"]

    @pytest.mark.parametrize(
        ("second", "cue"),
        [
            pytest.param("A", "modulate up a whole step", id="G to A"),
            pytest.param("Ab", "modulate up a half step", id="G to Ab"),
            pytest.param("C", "modulate up 5 half steps", id="G to C"),
            pytest.param("Db", "modulate up 6 half steps", id="G to Db"),
            pytest.param("D", "modulate down 5 half steps", id="G to D"),
            pytest.param("F", "modulate down a whole step", id="G to F"),
            pytest.param("F#", "modulate down a half step", id="G to F#"),
        ],
    )
    def test_a_key_change_cue_names_the_distance(self, second: str, cue: str) -> None:
        """When the key changes, numbers_chart should name the distance in the cue, not a key.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else f"{{key: {second}}}" for line in KEY_CHANGE]

        # Act
        printed = texts(numbers_chart(song_of(*lines)).document)

        # Assert
        assert f"Chorus  {cue}" in printed
        assert not any("modulate to" in line for line in printed)

    def test_a_second_key_the_same_as_the_first_is_refused(self) -> None:
        """When the second {key} names the key in force, numbers_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else "{key: G}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=re.escape(SAME_KEY)):
            numbers_chart(song_of(*lines))

    def test_a_words_only_source_has_no_chart(self) -> None:
        """When the source has no chords, numbers_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{start_of_verse: Verse 1}", "Lorem ipsum", "{end_of_verse}"
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="no chords"):
            numbers_chart(song)

    def test_a_minor_key_names_the_relative_major(self) -> None:
        """When the source says {key: Bm}, numbers_chart should stop and name D.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}",
            "{key: Bm}",
            "{start_of_verse: Verse 1}",
            "[Bm]Lorem",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match="relative major D"):
            numbers_chart(song)

    @pytest.mark.parametrize(("second", "major"), [("F#m", "A"), ("Bbm", "Db")])
    def test_a_minor_second_key_names_its_relative_major(self, second: str, major: str) -> None:
        """When the second key is minor, numbers_chart should stop and name its relative major.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else f"{{key: {second}}}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=f"relative major {major}"):
            numbers_chart(song_of(*lines))

    def test_missing_details_are_left_out_and_named(self) -> None:
        """When the source has no CCLI details, road map or tempo, they should be left out.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}", "{key: G}", "{start_of_verse: Verse 1}", "[G]Lorem", "{end_of_verse}"
        )

        # Act
        built = numbers_chart(song)

        # Assert
        assert texts(built.document) == ["Lorem", "Key: ", "", "Verse 1", "1", "Lorem", ""]
        assert built.notes == (
            "no {composer}: the authors line is left out",
            "no {meta: ccli} and no {copyright}: the CCLI line is left out",
            "no {x_roadmap}: the road map is left out",
            "no {tempo}: the tempo is left out",
        )

    def test_a_cue_in_a_section_prints_numbers_on_a_numbers_chart(self) -> None:
        """When a section's comment holds chords, numbers_chart should print them as numbers.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = one_section_song("[G]Lorem ipsum", "{comment_italic: interlude: [C] | [D]}")

        # Act
        printed = texts(numbers_chart(song).document)

        # Assert
        assert "interlude: 4 | 5" in printed

    def test_a_numbers_chart_prints_its_label_again_with_the_cue(self) -> None:
        """When a verse goes on in a new key, a numbers chart should print as before.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        built = numbers_chart(SPLIT_VERSE)

        # Assert
        assert texts(built.document) == [
            "Lorem", "V3-C       Key: ", "",
            "Verse 3", "1", "Lorem ipsum", "", "", "", "",
            "Verse 3  modulate up a whole step", "1", "Dolor sit", "",
            "Chorus", "1", "Amet minim", "",
        ]  # fmt: skip

    def test_skipping_the_verse_drops_both_parts_with_a_note_for_each(self) -> None:
        """When Verse 3 is skipped on a chart, both parts should go, each with a note.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        built = numbers_chart(SPLIT_VERSE, skip=("Verse 3",))

        # Assert
        assert texts(built.document) == [
            "Lorem",
            "C       Key: ",
            "",
            "Chorus",
            "1",
            "Amet minim",
            "",
        ]
        assert [note for note in built.notes if note.startswith("dropped")] == [
            "dropped Verse 3: Lorem ipsum",
            "dropped Verse 3#2: Dolor sit",
        ]


class TestKeyedChart:
    """Tests of :func:`songsheets.compose.chart.keyed_chart`."""

    @pytest.mark.parametrize("key", ["Bb", "F#", "E"])
    def test_every_chord_over_a_word_is_within_the_allowance(self, key: str) -> None:
        """When the source is built in Bb, F# and E, no chord should be reported off its syllable.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*LOREM), (key,))

        # Assert
        assert built.notes == ()

    def test_the_first_chord_line_in_a_new_key(self) -> None:
        """When the source in G is built in A, keyed_chart should respace the moved chords.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = all_lines(keyed_chart(song_of(*LOREM), ("A",)).document)

        # Assert
        chords = lines[6]
        lyric = text_of(lines[7])
        assert [name for name, _ in chord_starts(chords)] == ["A", "A/C#", "D"]
        sit = chord_starts(chords)[1][1]
        assert abs(sit - _x(lyric, lyric.index("sit"))) <= ALLOWANCE
        assert lines[3] == Line((), 7)
        assert texts(keyed_chart(song_of(*LOREM), ("A",)).document)[2] == "I-V1-C-B-C    64 bpm"

    def test_skipping_the_bridge_drops_it_and_its_road_map_letters(self) -> None:
        """When the bridge is skipped, keyed_chart should drop it and say what it dropped.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*LOREM), ("G",), skip=("Bridge",))

        # Assert
        lines = texts(built.document)
        assert lines[2] == "I-V1-C-C    64 bpm"
        assert "Bridge" not in lines
        assert built.notes == (
            "dropped Bridge: Excepteur sint ...",
            "skipping Bridge leaves C twice running in the road map (I-V1-C-C); to change it, "
            "give the whole road map (roadmap ... on the service line)",
        )

    @pytest.mark.parametrize(
        ("keys", "message"),
        [
            pytest.param(("G", "A", "B"), "give one key, or two", id="three keys"),
            pytest.param((), "give one key, or two", id="no key"),
            pytest.param(
                ("G", "A"), "two keys need a song source with two", id="two keys, one {key}"
            ),
            pytest.param(("H",), "not a major key", id="not a key"),
        ],
    )
    def test_bad_keys_are_refused(self, keys: tuple[str, ...], message: str) -> None:
        """When the keys asked for do not fit the source, keyed_chart should refuse.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=message):
            keyed_chart(song_of(*LOREM), keys)

    def test_a_key_change_puts_the_new_key_in_column_two(self) -> None:
        """When only the last chorus follows {key: A}, it should sit alone in column two.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*KEY_CHANGE), ("G", "A"))

        # Assert
        first, second = built.document.paragraphs
        assert not first.column_break_before and second.column_break_before
        one = [text_of(line) for line in first.lines]
        two = [text_of(line) for line in second.lines]
        assert "Chorus" in one and "Chorus  modulate to A" not in one
        assert two[:5] == ["", "", "", "", "Chorus  modulate to A"]
        assert [line.break_size for line in second.lines[:4]] == [16, 10, 12, 7]
        assert two[5].split() == ["D", "E"]
        assert built.notes == (
            "no {copyright}: the CCLI line has no copyright",
            "no {tempo}: the tempo is left out",
        )

    def test_one_key_moves_both_keys_by_the_same_distance(self) -> None:
        """When a source in G then A is built in A, keyed_chart should write A then B.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = texts(keyed_chart(song_of(*KEY_CHANGE), ("A",)).document)

        # Assert
        second = lines.index("Chorus  modulate to B")
        assert lines[second + 1].split() == ["E", "F#"]

    def test_a_second_key_the_same_as_the_first_is_refused(self) -> None:
        """When the second {key} names the key in force, keyed_chart should stop and say so.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        lines = [line if line != "{key: A}" else "{key: G}" for line in KEY_CHANGE]

        # Act & Assert
        with pytest.raises(ComposeError, match=re.escape(SAME_KEY)):
            keyed_chart(song_of(*lines), ("A",))

    def test_straight_down_has_the_cue_and_no_column_break(self) -> None:
        """When asked not to use columns, keyed_chart should run the song straight down.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(song_of(*KEY_CHANGE), ("G", "A"), key_change_columns=False)

        # Assert
        assert len(built.document.paragraphs) == 1
        assert "Chorus  modulate to A" in texts(built.document)

    @pytest.mark.parametrize(
        ("skip", "choruses"),
        [
            pytest.param(("Chorus",), ["Chorus  modulate to A"], id="drops only the G chorus"),
            pytest.param(("Chorus", "Chorus#2"), [], id="drops both"),
        ],
    )
    def test_skip_names_one_copy_or_both(self, skip: tuple[str, ...], choruses: list[str]) -> None:
        """When --skip names Chorus or both copies, keyed_chart should follow D27.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        lines = texts(keyed_chart(song_of(*KEY_CHANGE), ("G", "A"), skip=skip).document)

        # Assert
        assert [line for line in lines if line.startswith("Chorus")] == choruses

    def test_a_reading_prints_its_text_with_no_chord_line(self) -> None:
        """When a Reading section is built, the chart should print label and text in regular type.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_verse: Reading}",
            "Dolor sit amet",
            "{end_of_verse}",
        )

        # Act
        lines = all_lines(keyed_chart(song, ("G",)).document)

        # Assert
        at = [text_of(line) for line in lines].index("Reading")
        assert lines[at + 1] == Line((Run("Dolor sit amet", 12),), 12)
        assert lines[at + 2] == Line((), 7)

    def test_words_before_the_first_label_are_printed_and_noted(self) -> None:
        """When words come before the first section, keyed_chart should print and note them.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(*LOREM[:8], "[G]Lorem ipsum dolor", *LOREM[8:])

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert any(text.startswith("Lorem ipsum dolor") for text in texts(built.document))
        assert built.notes == ("words before the first section label, printed with no label",)

    def test_words_between_two_sections_are_noted_once_by_position(self) -> None:
        """When a run of words sits between two sections, keyed_chart should note it once.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(*LOREM[:13], "[G]Lorem ipsum dolor", "Sit amet lorem", *LOREM[13:])

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert built.notes == ("words between Verse 1 and Chorus are printed with no label",)
        assert any(text.startswith("Lorem ipsum dolor") for text in texts(built.document))

    def test_two_runs_of_words_between_sections_get_one_note_each(self) -> None:
        """When words sit before the first label and between sections, each run is noted once.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(
            *LOREM[:8], "Lorem ipsum", "Dolor sit", *LOREM[8:13], "Amet lorem", *LOREM[13:]
        )

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert built.notes == (
            "words before the first section label, printed with no label",
            "words between Verse 1 and Chorus are printed with no label",
        )

    def test_words_after_the_last_section_are_noted(self) -> None:
        """When words follow the last section, keyed_chart should note them by position.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(*LOREM, "[G]Lorem ipsum dolor", "Sit amet lorem")

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert built.notes == ("words after Bridge are printed with no label",)

    def test_a_note_or_chord_line_between_sections_is_not_words(self) -> None:
        """When only a note sits between two sections, keyed_chart should add no words note.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(*LOREM[:13], "{comment_italic: lorem solum}", *LOREM[13:])

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        assert built.notes == ()

    def test_a_capo_directive_changes_nothing(self) -> None:
        """When the source holds {capo: 2}, the chart should be the same as without it.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        with_capo = song_of(*LOREM[:5], "{capo: 2}", *LOREM[5:])

        # Act & Assert
        assert keyed_chart(with_capo, ("G",)) == keyed_chart(song_of(*LOREM), ("G",))

    @pytest.mark.parametrize("first", [False, True], ids=["later", "first"])
    def test_a_cue_in_a_section_prints_its_chords(self, first: bool) -> None:
        """When a section's comment holds chords, they should print as chords, not in brackets.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        cue = "{comment_italic: interlude: [Bb] | [F]}"
        body = (cue, "[C]Lorem ipsum") if first else ("[C]Lorem ipsum", cue)
        song = song_of(
            "{title: Lorem}", "{key: C}", "{start_of_verse: Verse 1}", *body, "{end_of_verse}"
        )

        # Act
        printed = texts(keyed_chart(song, ("D",)).document)

        # Assert
        assert "interlude: C | G" in printed
        assert "Verse 1" in printed
        assert not any("[" in text for text in printed)

    def test_the_chords_of_a_cue_are_bold_and_the_rest_italic(self) -> None:
        """When a section's comment holds chords, keyed_chart should set them bold, not italic.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = one_section_song("[G]Lorem ipsum", "{comment_italic: interlude: [C] lorem}")

        # Act
        built = keyed_chart(song, ("G",))

        # Assert
        line = next(
            line for line in all_lines(built.document) if text_of(line).startswith("interlude")
        )
        flags = [(run.text, run.bold, run.italic) for run in line.runs if run.text.strip()]
        assert flags == [("interlude:", True, True), ("C", True, False), (" lorem", False, True)]

    def test_the_label_line_keeps_a_key_change_cue_above_the_chords(self) -> None:
        """When a section starts a new key with a chord cue, the label line should keep modulate.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = song_of(
            *KEY_CHANGE_SOURCE[:-4],
            "{key: E}",
            "{start_of_chorus}",
            "{comment_italic: interlude: [E] | [A]}",
            "[E]Dolor sit",
            "{end_of_chorus}",
        )

        # Act
        printed = texts(keyed_chart(song, ("D", "E")).document)

        # Assert
        label = next(text for text in printed if text.startswith("Chorus"))
        assert "modulate to E" in label
        assert "[" not in label
        assert "interlude: E | A" in printed

    def test_a_cue_without_brackets_stays_on_the_label_line(self) -> None:
        """When a section's first comment has no brackets, keyed_chart should keep it as a cue.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = one_section_song("{comment_italic: lorem solum}", "[G]Lorem ipsum")

        # Act
        printed = texts(keyed_chart(song, ("G",)).document)

        # Assert
        assert any(text.startswith("Verse 1") and "lorem solum" in text for text in printed)

    def test_a_later_comment_without_brackets_prints_as_a_cue_line(self) -> None:
        """When a later comment has no brackets, keyed_chart should print it as a cue line.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = one_section_song("[G]Lorem ipsum", "{comment: dolor amet}")

        # Act
        printed = texts(keyed_chart(song, ("G",)).document)

        # Assert
        assert "dolor amet" in printed

    @pytest.mark.parametrize(
        ("lines", "place"),
        [
            pytest.param(
                ("[G]Lorem ipsum", "{comment_italic: interlude: [lorem]}"),
                "Verse 1, line 2",
                id="later",
            ),
            pytest.param(
                ("{comment_italic: interlude: [lorem]}", "[G]Lorem ipsum"),
                "Verse 1, line 1",
                id="first",
            ),
        ],
    )
    def test_a_bracket_that_is_no_chord_names_its_section_and_line(
        self, lines: tuple[str, ...], place: str
    ) -> None:
        """When a section's comment holds a bracket that is no chord, it should raise.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange
        song = one_section_song(*lines)

        # Act & Assert
        with pytest.raises(ComposeError, match=rf"^{place}: "):
            keyed_chart(song, ("G",))

    def test_a_keyed_chart_in_two_keys_prints_its_label_again_with_the_cue(self) -> None:
        """When a verse goes on in a new key, a two-key keyed chart should print as before.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(SPLIT_VERSE, ("C", "D"))

        # Assert
        assert texts(built.document) == [
            "Lorem", "V3-C", "",
            "Verse 3", "C", "Lorem ipsum", "", "", "", "",
            "Verse 3  modulate to D", "D", "Dolor sit", "",
            "Chorus", "D", "Amet minim", "",
        ]  # fmt: skip

    def test_a_two_key_chart_makes_no_note_about_a_join(self) -> None:
        """When a verse goes on in a new key, a two-key chart should not note a join.

        Function under test: :func:`songsheets.compose.chart.keyed_chart`
        """
        # Arrange & Act
        built = keyed_chart(SPLIT_VERSE, ("C", "D"))

        # Assert
        assert not any("printed as one" in note for note in built.notes)


def _x(lyric: str, index: int) -> int:
    """Return where character ``index`` of a regular 12 pt lyric starts."""
    return run_width(Run(lyric[:index], 12)) if index else 0


class TestBlankHeaderDirectives:
    """Tests of the notes a chart gives for blank header directives."""

    def test_a_blank_tempo_and_road_map_are_noted_as_missing(self) -> None:
        """When {tempo} and {x_roadmap} are blank, numbers_chart should note both as missing.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        lines = [line for line in KEY_CHANGE if not line.startswith("{x_roadmap")]
        song = song_of(*lines[:4], "{tempo:  }", "{x_roadmap: }", *lines[4:])

        # Act
        notes = numbers_chart(song).notes

        # Assert
        assert "no {x_roadmap}: the road map is left out" in notes
        assert "no {tempo}: the tempo is left out" in notes


def keys_song(*keys: str, intro: bool = False) -> Song:
    """Return a Lorem song whose sections Verse 1, Chorus, Verse 2 are in ``keys``, in order.

    A key after the first is written as a ``{key}`` before its section; the first is the song's.
    With ``intro``, an intro note comes before the first section.
    """
    head = ["{title: Lorem Ipsum}", "{composer: Dolor Sit}", f"{{key: {keys[0]}}}"]
    head += ["{x_roadmap: V1-C-V2}"]
    if intro:
        head += ["{comment_italic: intro: [G] [C]}"]
    names = ["Verse 1", "Chorus", "Verse 2"]
    body: list[str] = []
    for number, (name, key) in enumerate(zip(names, keys, strict=True)):
        if number and key != keys[number - 1]:
            body.append(f"{{key: {key}}}")
        body += [f"{{start_of_verse: {name}}}", "[G]Lorem ipsum [C]dolor", "{end_of_verse}"]
    return song_of(*head, *body)


def label_rows(document: Document) -> list[int]:
    """Return, for each column, the row of its first section label (a label has no chords)."""
    rows: list[int] = []
    for paragraph in document.paragraphs:
        rows.append(
            next(
                row
                for row, line in enumerate(paragraph.lines)
                if text_of(line).startswith(("Verse", "Chorus"))
            )
        )
    return rows


class TestKeyChangeCue:
    """Tests of the key-change cue and column two, against the key last printed."""

    @pytest.mark.parametrize("builder", ["numbers", "keyed"])
    def test_a_skipped_section_in_another_key_makes_no_change(self, builder: str) -> None:
        """When the only section in A is skipped, a chart should show no key change.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "A", "G")

        # Act
        built = (
            numbers_chart(song, skip=("Chorus",))
            if builder == "numbers"
            else keyed_chart(song, ("G",), skip=("Chorus",))
        )

        # Assert
        assert not any("modulate" in line for line in texts(built.document))
        assert len(built.document.paragraphs) == 1

    def test_the_cue_is_the_distance_from_the_key_last_printed(self) -> None:
        """When the section in A is skipped, a G to B change should be 4 half steps up.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "A", "B")

        # Act
        lines = texts(numbers_chart(song, skip=("Chorus",)).document)

        # Assert
        assert "Verse 2  modulate up 4 half steps" in lines

    def test_a_return_to_the_first_key_is_a_change_when_the_other_is_printed(self) -> None:
        """When G, A, G are all printed, the second G should carry a cue down a whole step.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "A", "G")

        # Act
        built = numbers_chart(song)

        # Assert
        first, second = built.document.paragraphs
        assert "Chorus  modulate up a whole step" in [text_of(line) for line in second.lines]
        assert "Verse 2  modulate down a whole step" in [text_of(line) for line in second.lines]
        assert not any("modulate" in text_of(line) for line in first.lines)

    @pytest.mark.parametrize("builder", ["numbers", "keyed"])
    def test_the_first_section_printed_carries_no_cue_when_its_key_is_not_the_songs_first(
        self, builder: str
    ) -> None:
        """When every G section is skipped, the A sections should have no cue and one column.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "A", "A")

        # Act
        built = (
            numbers_chart(song, skip=("Verse 1",))
            if builder == "numbers"
            else keyed_chart(song, ("G",), skip=("Verse 1",))
        )

        # Assert
        assert not any("modulate" in line for line in texts(built.document))
        assert len(built.document.paragraphs) == 1

    @pytest.mark.parametrize("builder", ["numbers", "keyed"])
    def test_a_change_after_the_first_section_printed_is_worked_from_its_key(
        self, builder: str
    ) -> None:
        """When the G section is skipped, A should have no cue and B one, starting column two.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "A", "B")

        # Act
        built = (
            numbers_chart(song, skip=("Verse 1",))
            if builder == "numbers"
            else keyed_chart(song, ("G",), skip=("Verse 1",))
        )

        # Assert
        lines = texts(built.document)
        cues = [line for line in lines if "modulate" in line]
        expected = "Verse 2  modulate up a whole step"
        if builder == "keyed":
            expected = "Verse 2  modulate to B"
        assert cues == [expected]
        first, second = built.document.paragraphs
        assert not any("Verse 2" in text_of(line) for line in first.lines)
        assert any("Verse 2" in text_of(line) for line in second.lines)
        assert any(text_of(line) == "Chorus" for line in first.lines)

    def test_a_later_key_is_a_change_from_the_first_section_printed(self) -> None:
        """When Verse 1 is skipped, the G chorus should carry no cue and the A section should.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "G", "A")

        # Act
        built = numbers_chart(song, skip=("Verse 1",))

        # Assert
        assert len(built.document.paragraphs) == 2
        lines = texts(built.document)
        assert "Chorus" in lines and "Verse 2  modulate up a whole step" in lines

    @pytest.mark.parametrize(
        ("intro", "skip"),
        [
            pytest.param(False, (), id="plain"),
            pytest.param(True, (), id="with an intro note"),
            pytest.param(True, ("Verse 1",), id="first section skipped"),
        ],
    )
    def test_column_two_starts_level_with_column_one(
        self, intro: bool, skip: tuple[str, ...]
    ) -> None:
        """When the key changes, column two's first label should sit level with column one's.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = keys_song("G", "G", "A", intro=intro)

        # Act
        built = numbers_chart(song, skip=skip)

        # Assert
        rows = label_rows(built.document)
        assert len(rows) == 2 and rows[0] == rows[1]

    def test_a_loose_note_after_a_section_in_a_new_key_is_spelled_in_it(self) -> None:
        """When a note follows a section in A, the chart should spell its chords in A.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{key: A}",
            "{start_of_chorus}",
            "[A]Dolor sit",
            "{end_of_chorus}",
            "{comment_italic: outro: [A] [D]}",
        )

        # Act
        lines = texts(numbers_chart(song).document)

        # Assert
        assert "outro: 1 4" in lines


def one_section_song(*lines: str, label: str = "Verse 1", directive: str = "verse") -> Song:
    """Return a Lorem song in G whose one section has ``lines``."""
    return song_of(
        "{title: Lorem Ipsum}",
        "{key: G}",
        f"{{start_of_{directive}: {label}}}",
        *lines,
        f"{{end_of_{directive}}}",
    )


class TestChartText:
    """Tests of how a chart refuses text a Word file cannot hold, and names its places."""

    @pytest.mark.parametrize(
        ("lines", "place"),
        [
            pytest.param(("[G]Lorem ipsum", "Dolor\x0bsit"), "Verse 1, line 2", id="lyric"),
            pytest.param(
                ("[G]Lorem ipsum", "{comment_italic: a\x0bb}"), "Verse 1, line 2", id="cue"
            ),
            pytest.param(
                ("{comment_italic: a\x0bb}", "[G]Lorem ipsum"), "Verse 1, line 1", id="label cue"
            ),
            pytest.param(("[G] [C] [*a\x0bb]",), "Verse 1, line 1", id="chord line cue"),
        ],
    )
    def test_a_control_character_names_its_line_and_code_point(
        self, lines: tuple[str, ...], place: str
    ) -> None:
        """When a section holds a vertical tab, numbers_chart should name the line and the code.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = one_section_song(*lines)

        # Act & Assert
        with pytest.raises(ComposeError, match=rf"^{place}: .*U\+000B") as caught:
            numbers_chart(song)
        assert "Lorem" not in str(caught.value) and "Dolor" not in str(caught.value)

    def test_a_reading_with_a_control_character_names_its_line(self) -> None:
        """When a reading holds a vertical tab, numbers_chart should name the line.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{key: G}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem ipsum",
            "{end_of_verse}",
            "{start_of_verse: Reading}",
            "Lorem ipsum",
            "Dolor\x0bsit",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Reading, line 2: .*U\+000B"):
            numbers_chart(song)

    def test_a_loose_note_is_numbered_in_errors(self) -> None:
        """When the second loose item is a bad note, numbers_chart should say item 2.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{key: G}",
            "{comment_italic: intro: [G]}",
            "{comment_italic: outro: [Hm7]}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^item 2 outside the sections: "):
            numbers_chart(song)

    def test_a_loose_note_with_a_control_character_is_refused(self) -> None:
        """When a note outside the sections holds a vertical tab, numbers_chart should refuse.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = song_of(
            "{title: Lorem Ipsum}",
            "{key: G}",
            "{comment_italic: intro: a\x0bb}",
            "{start_of_verse: Verse 1}",
            "[G]Lorem",
            "{end_of_verse}",
        )

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^item 1 outside the sections: .*U\+000B"):
            numbers_chart(song)

    def test_line_numbers_count_a_cue_that_is_the_first_line(self) -> None:
        """When a section's first line is a cue, a bad chord on line 2 should say line 2.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = one_section_song("{comment_italic: lorem solum}", "[Hm]Lorem ipsum")

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^Verse 1, line 2: "):
            numbers_chart(song)

    def test_a_directive_inside_a_section_is_noted_not_printed(self) -> None:
        """When a section holds a directive the chart does not print, it should be noted.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange
        song = one_section_song("[G]Lorem ipsum", "{x_unknown: lorem}")

        # Act
        built = numbers_chart(song)

        # Assert
        assert "Verse 1, line 2: {x_unknown: lorem} is not printed" in built.notes

    def test_the_chart_default_size_is_eleven_points(self) -> None:
        """When a chart is built, numbers_chart should set the default text size to 11 pt.

        Function under test: :func:`songsheets.compose.chart.numbers_chart`
        """
        # Arrange & Act
        document = numbers_chart(one_section_song("[G]Lorem ipsum")).document

        # Assert
        assert document.default_size == 11


class TestChartKeys:
    """Tests of :func:`songsheets.compose.chart.chart_keys`."""

    @pytest.mark.parametrize(
        ("keys", "expected"),
        [(None, ("D", "E")), (("G",), ("G", "A")), (("G", "B"), ("G", "B"))],
        ids=["source", "one key moves both", "two keys"],
    )
    def test_the_keys_a_chart_is_built_in(
        self, keys: tuple[str, ...] | None, expected: tuple[str, ...]
    ) -> None:
        """When asked for the keys of a keyed chart, chart_keys should give the built keys.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act
        built = chart_keys(song, keys)

        # Assert
        assert built == expected

    @pytest.mark.parametrize("keys", [(), ("G", "A", "B")], ids=["none", "three"])
    def test_other_than_one_or_two_keys_is_refused(self, keys: tuple[str, ...]) -> None:
        """When no key or three are asked, chart_keys should stop as keyed_chart does.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act & Assert
        with pytest.raises(ComposeError, match="give one key, or two"):
            chart_keys(song, keys)

    def test_two_keys_on_a_one_key_source_are_refused(self) -> None:
        """When two keys are asked of a one-key source, chart_keys should stop as keyed_chart does.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of("{title: Lorem}", "{key: G}", *LOREM_VERSE)

        # Act & Assert
        with pytest.raises(ComposeError, match="two keys need"):
            chart_keys(song, ("G", "A"))

    def test_the_keys_named_are_the_keys_built(self) -> None:
        """When a chart is built in one key, chart_keys should name the keys it modulates between.

        Function under test: :func:`songsheets.compose.chart.chart_keys`
        """
        # Arrange
        song = song_of(*KEY_CHANGE_SOURCE)

        # Act
        keys = chart_keys(song, ("G",))
        built = keyed_chart(song, ("G",))

        # Assert
        assert keys == ("G", "A")
        assert any("modulate to A" in text for text in texts(built.document))


class TestCueKeys:
    """Tests of :func:`songsheets.compose.chart._cue_keys`."""

    @pytest.mark.parametrize(
        ("targets", "minor", "expected"),
        [
            (("G", "A"), (), ("G", "A")),
            (("G", "A"), (False,), ("G", "A")),
            (("G", "A"), (True,), ("Em", "F#m")),
            (("G", "A"), (False, True), ("G", "F#m")),
            (("G", "A"), (True, False), ("Em", "A")),
            ((None, "A"), (True, True), (None, "F#m")),
            ((None,), (True,), (None,)),
        ],
        ids=[
            "no flags",
            "one false flag",
            "one flag applies to both",
            "two flags",
            "two flags, first only",
            "no target stays none",
            "single no target",
        ],
    )
    def test_the_key_each_cue_names(
        self,
        targets: tuple[str | None, ...],
        minor: tuple[bool, ...],
        expected: tuple[str | None, ...],
    ) -> None:
        """When given targets and minor flags, _cue_keys should name the key of each cue.

        Function under test: :func:`songsheets.compose.chart._cue_keys`
        """
        # Arrange & Act
        named = _cue_keys(targets, minor)

        # Assert
        assert named == expected


class TestIsLayoutNote:
    """Tests of which notes of a build are layout notes."""

    def test_no_other_note_of_the_lorem_sample_is_a_layout_note(self) -> None:
        """When the Lorem sample is built, none of its notes should be a layout note.

        Function under test: :func:`songsheets.compose.model.is_layout_note`
        """
        # Arrange
        song = song_of(*LOREM[:-1], "{x_unknown: lorem}", LOREM[-1])

        # Act
        built = keyed_chart(song, ("G",), skip=("Bridge",))

        # Assert
        assert built.notes
        assert not any(is_layout_note(note) for note in built.notes)

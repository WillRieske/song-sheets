"""Unit tests for songsheets.service.description (design section 4.4, test table 12.4).

Every description here is Lorem Ipsum. Reading references and hashes are made up, and no
reading text is Scripture.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from songsheets.chords import KEYS, MINOR_KEYS, parse_key
from songsheets.service.description import parse_description, read_description
from songsheets.service.model import (
    Paragraphs,
    Reading,
    ServiceError,
    ServiceSection,
    SongEntry,
)

FIVE_SONGS = """\
date: 2026-01-04
readings-from: 2026-01-03 Lorem.docx

item CTW | reading Psalm 1:1-2 ESV | paragraphs 2 @3f9a
song Lorem Ipsum | key D
reading Psalm 1:3 CSB | paragraphs 5-6 @0C71
song Dolor Sit Amet | key D,E
song Consectetur (Adipiscing Elit) | key E | arrangement blues
song Sed Do Eiusmod | key G,A | note: capo 2
item Prayer
song Tempor Incididunt | key C | chart: alt. 2 | skip Bridge,Chorus#2 | hymnal 140
item Sermon | note: Lorem Ipsum, Romans 8
item Responsive Reading | reading Psalm 2 ESV | text: Lorem ipsum dolor. | lyrics-heading

lyrics-file: skip last 2 songs
"""
"""A Lorem service of five songs that uses every kind of line and option."""


def with_lines(*lines: str) -> str:
    """Return a one-song description, dated, with ``lines`` after its song line."""
    return "\n".join(["date: 2026-01-04", "song Lorem | key G", *lines]) + "\n"


def problems_of(text: str) -> tuple[str, ...]:
    """Return the problems parse_description raises for ``text``."""
    with pytest.raises(ServiceError) as caught:
        parse_description(text)
    return caught.value.problems


class TestParseDescription:
    """Tests of :func:`songsheets.service.description.parse_description`."""

    def test_header_lines(self) -> None:
        """When the Lorem service is read, parse_description should keep its header lines.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert service.date == date(2026, 1, 4)
        assert service.readings_from == "2026-01-03 Lorem.docx"
        assert (service.lyrics_file, service.skip_last) == (True, 2)

    def test_items_in_order(self) -> None:
        """When the Lorem service is read, parse_description should keep the written order.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert [(type(item).__name__, item.line) for item in service.items] == [
            ("ServiceSection", 4),
            ("SongEntry", 5),
            ("ServiceSection", 6),
            ("SongEntry", 7),
            ("SongEntry", 8),
            ("SongEntry", 9),
            ("ServiceSection", 10),
            ("SongEntry", 11),
            ("ServiceSection", 12),
            ("ServiceSection", 13),
        ]
        assert [entry.number for entry in service.songs] == [1, 2, 3, 4, 5]

    def test_songs(self) -> None:
        """When song lines carry options, parse_description should keep each one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        songs = parse_description(FIVE_SONGS).songs

        # Assert
        assert songs[0] == SongEntry(line=5, number=1, name="Lorem Ipsum", keys=(parse_key("D"),))
        assert [key.name for key in songs[1].keys] == ["D", "E"]
        assert songs[2].name == "Consectetur (Adipiscing Elit)"
        assert songs[2].arrangement == "blues"
        assert (songs[3].note, songs[3].capo, songs[3].chart_keys) == ("capo 2", None, ("G", "A"))
        assert songs[4] == SongEntry(
            line=11,
            number=5,
            name="Tempor Incididunt",
            keys=(parse_key("C"),),
            chart="alt. 2",
            skip=("Bridge", "Chorus#2"),
            hymnal="140",
        )

    def test_sections_and_readings(self) -> None:
        """When item and reading lines carry readings, parse_description should keep them.

        A bare reading line is a section headed Reading; a hash is kept in lower case.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        sections = [
            item for item in parse_description(FIVE_SONGS).items if isinstance(item, ServiceSection)
        ]

        # Assert
        assert sections == [
            ServiceSection(
                line=4,
                heading="CTW",
                reading=Reading("Psalm 1:1-2", "ESV", paragraphs=Paragraphs(2, 2, "3f9a")),
            ),
            ServiceSection(
                line=6,
                heading="Reading",
                reading=Reading("Psalm 1:3", "CSB", paragraphs=Paragraphs(5, 6, "0c71")),
            ),
            ServiceSection(line=10, heading="Prayer"),
            ServiceSection(line=12, heading="Sermon", note="Lorem Ipsum, Romans 8"),
            ServiceSection(
                line=13,
                heading="Responsive Reading",
                reading=Reading("Psalm 2", "ESV", text="Lorem ipsum dolor."),
                lyrics_heading=True,
            ),
        ]

    def test_name_with_apostrophe_and_parentheses(self) -> None:
        """When a name holds an apostrophe and parentheses, parse_description should keep it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\nsong Lorem's Ipsum (Dolor) | key D\n"

        # Act
        (entry,) = parse_description(text).songs

        # Assert
        assert (entry.name, entry.keys) == ("Lorem's Ipsum (Dolor)", (parse_key("D"),))

    def test_minor_keys_and_a_road_map(self) -> None:
        """When song lines give minor keys and a road map, parse_description should keep them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(
            "song Lorem | key Em | roadmap V1-V1-C",
            "song Ipsum | key C#m,G",
            "song Dolor | key Bm",
        )

        # Act
        songs = parse_description(text).songs[1:]  # [0] is with_lines's own song

        # Assert
        assert (songs[0].keys, songs[0].roadmap) == ((parse_key("Em"),), "V1-V1-C")
        assert songs[1].keys == (parse_key("C#m"), parse_key("G"))
        assert songs[2].chart_keys == ("D",)

    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            ("song Lorem | key Dbm", "line 3: key: 'Dbm' is spelled C#m here; use one of "),
            ("song Lorem | key em", "line 3: key: 'em' is spelled Em here"),
            ("song Lorem | key E minor", "line 3: key: 'E minor' is spelled Em here; use one of "),
            ("song Lorem | key G | roadmap", "line 3: roadmap has no value"),
        ],
    )
    def test_a_wrong_minor_key_or_an_empty_road_map_is_a_fault(
        self, line: str, expected: str
    ) -> None:
        """When a key is misspelled or a road map is empty, parse_description should say so.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        problems = problems_of(with_lines(line))

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith(expected)

    def test_capo_note_warns(self) -> None:
        """When a note mentions a capo, parse_description should warn and leave the key alone.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        service = parse_description(FIVE_SONGS)

        # Assert
        assert service.warnings == (
            "line 9: Sed Do Eiusmod: the note 'capo 2' is printed as written and leaves the "
            "key alone; the option `capo 2` is what changes the chart",
        )

    def test_plain_note_and_capo_option_do_not_warn(self) -> None:
        """When a note does not mention a capo, parse_description should not warn.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum | key Bb | capo 3 | note: lorem ipsum")

        # Act
        service = parse_description(text)

        # Assert
        assert service.warnings == ()
        assert (service.songs[1].chart_keys, service.songs[1].capo_cue) == (
            ("G",),
            "capo 3 (Bb)",
        )

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param("none", (False, 0), id="none"),
            pytest.param("skip last 1 song", (True, 1), id="one song"),
        ],
    )
    def test_lyrics_file(self, value: str, expected: tuple[bool, int]) -> None:
        """When lyrics-file: is given, parse_description should read none or skip last N.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"lyrics-file: {value}")

        # Act
        service = parse_description(text)

        # Assert
        assert (service.lyrics_file, service.skip_last) == expected

    def test_blank_lines_and_spaces_are_ignored(self) -> None:
        """When there are blank lines and extra spaces, parse_description should ignore them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "\n  date: 2026-01-04  \n\n   song Lorem   |   key G  \n\n"

        # Act
        service = parse_description(text)

        # Assert
        assert service.songs == (SongEntry(line=4, number=1, name="Lorem", keys=(parse_key("G"),)),)

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            pytest.param(
                ["date: 2026-01-05"],
                "line 3: a second date: line; the first is line 1",
                id="two date lines",
            ),
            pytest.param(
                ["lyrics-file: skip last 9 songs"],
                "line 3: lyrics-file: skip last N songs takes N from 1 to 1, the number of "
                "songs; not 9",
                id="skip more songs than there are",
            ),
            pytest.param(
                ["lyrics-file: skip last 0 songs"],
                "line 3: lyrics-file: skip last N songs takes N from 1 to 1, the number of "
                "songs; not 0",
                id="skip none",
            ),
            pytest.param(
                ["lyrics-file: some"],
                "line 3: lyrics-file: takes none or skip last N songs, not 'some'",
                id="lyrics-file: something else",
            ),
            pytest.param(
                ["hymn Lorem | key G"],
                "line 3: 'hymn' is not a kind of line; a line starts with date:, "
                "readings-from:, hymnal:, church:, song, item, reading or lyrics-file:",
                id="unknown kind",
            ),
            pytest.param(
                ["song Ipsum"],
                "line 3: song has no key option (key D, or key D,E for a key change)",
                id="song with no key",
            ),
            pytest.param(
                ["song Ipsum | key H"],
                "line 3: key: 'H' is not a key; use a major key (C, Db, D, Eb, E, F, F#, Gb, "
                "G, Ab, A, Bb, B) or a minor one (Cm, C#m, Dm, D#m, Ebm, Em, Fm, F#m, Gm, "
                "G#m, Am, Bbm, Bm)",
                id="not a key",
            ),
            pytest.param(
                ["song Ipsum | key Hm"],
                f"line 3: key: 'Hm' is not a key; use a major key ({', '.join(KEYS)}) "
                f"or a minor one ({', '.join(MINOR_KEYS)})",
                id="not a minor key",
            ),
            pytest.param(
                ["song Ipsum | key G,A,B"],
                "line 3: key takes one key or two, not 'G,A,B'",
                id="three keys",
            ),
            pytest.param(
                ["song Ipsum | key Em,"],
                "line 3: key 'Em,' has an empty key",
                id="a stray comma in key",
            ),
            pytest.param(
                ["song Ipsum | key Em,G"],
                "line 3: key 'Em,G' names one key twice (Em and G share a chart key); "
                "a key change needs two different keys; "
                "for one key throughout write key Em | no-key-change",
                id="a key change to the same chart key",
            ),
            pytest.param(
                ["song Ipsum | key F#,Gb"],
                "line 3: key 'F#,Gb' names one key twice (F# and Gb share a chart key); "
                "a key change needs two different keys; "
                "for one key throughout write key F# | no-key-change",
                id="two spellings of one chart key",
            ),
            pytest.param(
                ["song Ipsum | key D,D"],
                "line 3: key 'D,D' names one key twice (D and D share a chart key); "
                "a key change needs two different keys; "
                "for one key throughout write key D | no-key-change",
                id="the same key twice",
            ),
            pytest.param(
                ["song Ipsum | key G | capo 0"],
                "line 3: capo takes a fret from 1 to 11, not '0'",
                id="capo 0",
            ),
            pytest.param(
                ["song Ipsum | key G | capo two"],
                "line 3: capo takes a fret from 1 to 11, not 'two'",
                id="capo in words",
            ),
            pytest.param(
                ["song Ipsum | key G | hymnal one"],
                "line 3: hymnal takes a number, or a hymnal and a number, not 'one'",
                id="hymnal in words",
            ),
            pytest.param(
                ["song Ipsum | key G | skip Bridge,"],
                "line 3: skip 'Bridge,' has an empty section name",
                id="skip with an empty name",
            ),
            pytest.param(
                ["song Ipsum | key G | key A"],
                "line 3: key is given twice",
                id="an option twice",
            ),
            pytest.param(
                ["song Ipsum | key G | tempo 120"],
                "line 3: song lines take key, arrangement, capo, note:, chart:, skip, "
                "roadmap, words, hymnal, no-key-change, repeat-chorus; "
                "not 'tempo'",
                id="an option songs do not take",
            ),
            pytest.param(
                ["item Prayer | txt:Lorem ipsum dolor"],
                "line 3: item lines take note:, reading, paragraphs, text:, lyrics-heading, "
                "not-in-lyrics; "
                "not 'txt:'",
                id="an option glued to its value",
            ),
            pytest.param(
                ["song Ipsum | key G | arrangement"],
                "line 3: arrangement has no value",
                id="an option with no value",
            ),
            pytest.param(
                ["song  | key G"],
                "line 3: song has no song name",
                id="song with no name",
            ),
            pytest.param(
                ["item Prayer | lyrics-heading yes"],
                "line 3: lyrics-heading takes no value, not 'yes'",
                id="lyrics-heading with a value",
            ),
            pytest.param(
                ["item Prayer | paragraphs 2 @3f9a"],
                "line 3: paragraphs needs a reading on the same line",
                id="paragraphs with no reading",
            ),
            pytest.param(
                ["item Prayer | key G"],
                "line 3: item lines take note:, reading, paragraphs, text:, lyrics-heading, "
                "not-in-lyrics; "
                "not 'key'",
                id="an option items do not take",
            ),
            pytest.param(
                ["reading Psalm 1 ESV | note: lorem"],
                "line 3: reading lines take paragraphs, text:, lyrics-heading, not-in-lyrics; "
                "not 'note:'",
                id="a note on a bare reading",
            ),
            pytest.param(
                ["song Ipsum | key G | capo " + "\u0663"],
                "line 3: capo takes a fret from 1 to 11, not '\u0663'",
                id="capo in Arabic-Indic digits",
            ),
            pytest.param(
                ["song Ipsum | key G | hymnal 1" + "\u0663"],
                "line 3: hymnal takes a number, or a hymnal and a number, not '1\u0663'",
                id="hymnal in Arabic-Indic digits",
            ),
            pytest.param(
                ["song Ipsum |"],
                "line 3: an empty option after |",
                id="a trailing separator",
            ),
            pytest.param(
                ["song Ipsum | | key G"],
                "line 3: an empty option after |",
                id="an empty option between separators",
            ),
            pytest.param(
                ["item Prayer |"],
                "line 3: an empty option after |",
                id="a trailing separator on an item",
            ),
        ],
    )
    def test_faulty_line(self, lines: list[str], expected: str) -> None:
        """When a line is faulty, parse_description should raise, naming the line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(*lines)

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    @pytest.mark.parametrize(
        ("option", "expected"),
        [
            pytest.param(
                "",
                "line 3: the reading Psalm 1:1 ESV has neither paragraphs nor text:",
                id="neither",
            ),
            pytest.param(
                " | paragraphs 2 @3f9a | text: Lorem ipsum.",
                "line 3: the reading Psalm 1:1 ESV has both paragraphs and text:; give one",
                id="both",
            ),
            pytest.param(
                " | paragraphs 2-3",
                "line 3: the reading Psalm 1:1 ESV: paragraphs 2-3 has no hash; copy it from "
                "`sheets paragraphs`",
                id="no hash",
            ),
            pytest.param(
                " | paragraphs 3-2 @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs 3-2 run backwards",
                id="backwards",
            ),
            pytest.param(
                " | paragraphs 0 @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs are numbered from 1, not '0 @3f9a'",
                id="paragraph 0",
            ),
            pytest.param(
                " | paragraphs 2 @3f9",
                "line 3: the reading Psalm 1:1 ESV: the hash @3f9 is not four hexadecimal digits",
                id="short hash",
            ),
            pytest.param(
                " | paragraphs 2 @3f9g",
                "line 3: the reading Psalm 1:1 ESV: the hash @3f9g is not four hexadecimal digits",
                id="not hexadecimal",
            ),
            pytest.param(
                " | paragraphs two @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs takes 4 or 4-6 and a hash, not "
                "'two @3f9a'",
                id="paragraphs in words",
            ),
            pytest.param(
                " | paragraphs " + chr(0x664) + " @3f9a",
                "line 3: the reading Psalm 1:1 ESV: paragraphs takes 4 or 4-6 and a hash, not "
                "'" + chr(0x664) + " @3f9a'",
                id="a digit of another script",
            ),
        ],
    )
    def test_faulty_reading(self, option: str, expected: str) -> None:
        """When a reading is faulty, parse_description should raise, naming the reading.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"reading Psalm 1:1 ESV{option}", "readings-from: Lorem.docx")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    @pytest.mark.parametrize(
        ("line", "tail"),
        [
            pytest.param("", "has neither paragraphs nor text:", id="neither"),
            pytest.param(
                " | paragraphs 2 @3f9a | text: Lorem ipsum dolor sit",
                "has both paragraphs and text:; give one",
                id="both",
            ),
        ],
    )
    def test_reading_fault_shows_the_whole_reference(self, line: str, tail: str) -> None:
        """When a reading is faulty, parse_description should print its reference in full.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"reading 1  John 4:7-8   ESV{line}", "readings-from: Lorem.docx")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (f"line 3: the reading 1 John 4:7-8 ESV {tail}",)

    def test_reading_fault_with_a_long_text_shows_none_of_it(self) -> None:
        """When a faulty reading has a long text: option, parse_description should not echo it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("reading Psalm 1:1-2 ESV | text: Lorem ipsum dolor sit | note: amet")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: reading lines take paragraphs, text:, lyrics-heading, not-in-lyrics; "
            "not 'note:'",
        )

    def test_reading_fault_clips_an_overlong_reference(self) -> None:
        """When a reference is over 60 characters, parse_description should clip it to 60.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        reference = "Lorem " * 12 + "1:1"
        text = with_lines(f"reading {reference} ESV")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            f"line 3: the reading {reference[:60]}... ESV has neither paragraphs nor text:",
        )

    def test_reading_with_no_translation(self) -> None:
        """When a reading has one word, parse_description should ask for a translation.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Benediction | reading Psalm | text: Lorem.")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: the reading 'Psalm' needs a reference and then a translation "
            "(Psalm 1:1-2 ESV)",
        )

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            pytest.param("esv", "ESV", id="lower case"),
            pytest.param("Nasb1995", "NASB1995", id="mixed case with digits"),
            pytest.param("CSB", "CSB", id="the rules document's example"),
        ],
    )
    def test_reading_with_a_translation_code(self, written: str, expected: str) -> None:
        """When a reading ends with a known code, parse_description should keep it in capitals.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"reading Psalm 1:1-2 {written} | text: Lorem.")

        # Act
        service = parse_description(text)

        # Assert
        assert service.items[1] == ServiceSection(
            line=3,
            heading="Reading",
            reading=Reading("Psalm 1:1-2", expected, text="Lorem."),
        )

    @pytest.mark.parametrize(
        "written, shown",
        [
            pytest.param("Psalm 1:1-2 Lorem", "'Psalm 1:1-2 Lorem'", id="an unknown last word"),
            pytest.param("1  John 4:7-8   EXV", "'1 John 4:7-8 EXV'", id="a long mistyped code"),
            pytest.param("Psalm 1:1-2", "'Psalm 1:1-2'", id="no translation at all"),
        ],
    )
    def test_reading_with_no_translation_code(self, written: str, shown: str) -> None:
        """When a reading does not end with a known code, parse_description should ask for one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"item Benediction | reading {written} | text: Lorem.")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            f"line 3: the reading {shown} must end with a translation code, such as ESV "
            "or CSB (Psalm 1:1-2 ESV)",
        )

    def test_paragraphs_with_no_readings_from(self) -> None:
        """When paragraphs are used with no notes file, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("reading Psalm 1:1 ESV | paragraphs 4 @3f9a")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: the reading Psalm 1:1 ESV uses paragraphs, but there is no readings-from: "
            "line",
        )

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                "song Lorem | key G\n",
                "the description has no date: line (date: 2026-01-04)",
                id="no date",
            ),
            pytest.param(
                "date: 2026-02-30\nsong Lorem | key G\n",
                "line 1: date: takes a date written 2026-01-04, not '2026-02-30'",
                id="no such day",
            ),
            pytest.param(
                "date: 1-4-26\nsong Lorem | key G\n",
                "line 1: date: takes a date written 2026-01-04, not '1-4-26'",
                id="the file-name form",
            ),
            pytest.param(
                "date: 2026-01-04\nitem Prayer\n",
                "the description lists no songs",
                id="no songs",
            ),
            pytest.param(
                "date:\nsong Lorem | key G\n",
                "line 1: date: has no value",
                id="empty date",
            ),
            pytest.param(
                "date: 2026-01-04\nlyrics-file:\nsong Lorem | key G\n",
                "line 2: lyrics-file: has no value",
                id="empty lyrics-file",
            ),
            pytest.param(
                "date: 2026-01-0" + "\u0663" + "\nsong Lorem | key G\n",
                "line 1: date: takes a date written 2026-01-04, not '2026-01-0\u0663'",
                id="a date in Arabic-Indic digits",
            ),
            pytest.param(
                "date: 2026-01-04\nlyrics-file: skip last "
                + "\u0663"
                + " songs\nsong Lorem | key G\n",
                "line 2: lyrics-file: takes none or skip last N songs, not 'skip last ...'",
                id="skip last in Arabic-Indic digits",
            ),
        ],
    )
    def test_faulty_whole(self, text: str, expected: str) -> None:
        """When the whole description is faulty, parse_description should say what is wrong.

        Each fault is reported once: an empty date: line is not also a missing one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    @pytest.mark.parametrize(
        "separator",
        [
            pytest.param("\r\n", id="CRLF"),
            pytest.param("\n", id="LF"),
            pytest.param("\r", id="CR"),
        ],
    )
    def test_line_numbers_follow_the_editor(self, separator: str) -> None:
        """When a line holds a form feed, parse_description should fault it and keep counting.

        The text is tried with each kind of line end.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = separator.join(["date: 2026-01-04", "item Lorem\x0cIpsum", "song Ipsum"])

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 2: holds a control character",
            "line 3: song has no key option (key D, or key D,E for a key change)",
        )

    def test_lone_carriage_return_ends_a_line(self) -> None:
        """When a line ends with a lone carriage return, parse_description should start a new one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\rsong Lorem | key D | note: Ipsum\ritem Prayer\r"

        # Act
        service = parse_description(text)

        # Assert
        assert [type(item) for item in service.items] == [SongEntry, ServiceSection]
        assert service.songs[0].note == "Ipsum"

    def test_mixed_line_ends(self) -> None:
        """When line ends are mixed, parse_description should count each one as one line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\r\nsong Lorem | key D\ritem Prayer\nsong Ipsum\r\n"

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 4: song has no key option (key D, or key D,E for a key change)",)

    def test_carriage_return_in_a_note_does_not_hide_the_next_line(self) -> None:
        """When a note holds a carriage return, parse_description should keep the next line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Prayer | note: Ipsum\ritem Closing")

        # Act
        service = parse_description(text)

        # Assert
        sections = [item for item in service.items if isinstance(item, ServiceSection)]
        assert [section.heading for section in sections] == ["Prayer", "Closing"]
        assert sections[0].note == "Ipsum"

    @pytest.mark.parametrize(
        "character",
        [
            pytest.param("\x0b", id="vertical tab"),
            pytest.param("\x0c", id="form feed"),
            pytest.param("\x00", id="null"),
            pytest.param("\x7f", id="delete"),
            pytest.param("\x85", id="next line"),
        ],
    )
    def test_control_character_is_a_fault(self, character: str) -> None:
        """When a line holds a control character, parse_description should fault it, naming no text.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Prayer | note: Ipsum" + character + "dolor")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: holds a control character",)

    def test_control_character_alone_on_a_line_is_a_fault(self) -> None:
        """When a line is only a control character, parse_description should not skip it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("\x0b")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: holds a control character",)

    def test_tab_is_not_a_control_fault(self) -> None:
        """When a line holds a tab, parse_description should read it as before.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Prayer | note: Lorem\tIpsum")

        # Act
        service = parse_description(text)

        # Assert
        section = service.items[1]
        assert isinstance(section, ServiceSection)
        assert section.note == "Lorem\tIpsum"

    def test_line_separator_is_not_a_line_end(self) -> None:
        """When a line holds U+2028, parse_description should not split it or fault it.

        U+2028 is a separator (category Zl), not a control character.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Lorem\u2028Ipsum")

        # Act
        service = parse_description(text)

        # Assert
        section = service.items[1]
        assert isinstance(section, ServiceSection)
        assert section.heading == "Lorem\u2028Ipsum"

    def test_leading_byte_order_mark_is_dropped(self) -> None:
        """When the text starts with a byte order mark, parse_description should ignore it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "\ufeff" + with_lines()

        # Act
        service = parse_description(text)

        # Assert
        assert service.date == date(2026, 1, 4)

    def test_every_fault_is_reported(self) -> None:
        """When several lines are faulty, parse_description should report each one.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum", "reading Psalm 1 ESV", "song Dolor | key X")

        # Act
        problems = problems_of(text)

        # Assert
        assert [problem.split(":")[0] for problem in problems] == ["line 3", "line 4", "line 5"]

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param(
                with_lines("song Ipsum | key G | text: ALPHA BETA GAMMA DELTA"), id="text"
            ),
            pytest.param(with_lines("song Ipsum | key G | txt: ALPHA BETA GAMMA DELTA"), id="txt"),
            pytest.param(
                with_lines("song Ipsum | key G | bogus ALPHA BETA GAMMA DELTA"), id="bogus"
            ),
            pytest.param(with_lines("song Ipsum | key ALPHA BETA GAMMA DELTA"), id="key"),
            pytest.param(with_lines("song Ipsum | key D,E,F ALPHA BETA GAMMA"), id="three keys"),
            pytest.param(with_lines("song Ipsum | key G | capo ALPHA BETA GAMMA"), id="capo"),
            pytest.param(with_lines("song Ipsum | key G | hymnal ALPHA BETA GAMMA"), id="hymnal"),
            pytest.param(with_lines("song Ipsum | key G | skip a,,b ALPHA BETA GAMMA"), id="skip"),
            pytest.param(
                with_lines("item Ipsum | lyrics-heading ALPHA BETA GAMMA DELTA"),
                id="lyrics-heading",
            ),
            pytest.param(
                with_lines("reading Psalm 1 ESV | paragraphs ALPHA BETA GAMMA DELTA"),
                id="paragraphs",
            ),
            pytest.param("date: ALPHA BETA GAMMA DELTA\nsong Lorem | key G\n", id="date"),
            pytest.param(
                "date: 2026-01-04\nlyrics-file: ALPHA BETA GAMMA DELTA\nsong Lorem | key G\n",
                id="lyrics-file",
            ),
        ],
    )
    def test_faults_show_at_most_two_words_of_a_value(self, text: str) -> None:
        """When a line is faulty, parse_description should not print more than two words of it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange & Act
        problems = problems_of(text)

        # Assert
        assert problems
        assert "GAMMA" not in "\n".join(problems)

    def test_lyrics_heading_fault_shows_no_text(self) -> None:
        """When lyrics-heading is given a value, parse_description should show two words at most.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Ipsum | lyrics-heading ALPHA BETA GAMMA")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: lyrics-heading takes no value, not 'ALPHA BETA ...'",)

    def test_date_fault_shows_two_words_at_most(self) -> None:
        """When the date is not a date, parse_description should show two words of it at most.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: ALPHA BETA GAMMA\nsong Lorem | key G\n"

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 1: date: takes a date written 2026-01-04, not 'ALPHA BETA ...'",)

    def test_misplaced_option_shows_only_its_name(self) -> None:
        """When a line has an option it does not take, parse_description should name it only.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum | key G | text: ALPHA BETA")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            "line 3: song lines take key, arrangement, capo, note:, chart:, skip, "
            "roadmap, words, hymnal, no-key-change, repeat-chorus; "
            "not 'text:'",
        )

    def test_capo_note_warning_shows_two_words_at_most(self) -> None:
        """When a note mentions a capo, parse_description should quote two words of it at most.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum | key G | note: capo ALPHA BETA GAMMA")

        # Act
        warnings = parse_description(text).warnings

        # Assert
        assert len(warnings) == 1
        assert "GAMMA" not in warnings[0]

    @pytest.mark.parametrize(
        "line, expected",
        [
            pytest.param(
                "song | key D", "line 3: song has no song name", id="song with only options"
            ),
            pytest.param(
                "item | note: Ipsum", "line 3: item has no heading", id="item with only options"
            ),
            pytest.param("song |", "line 3: song has no song name", id="song with a bare bar"),
        ],
    )
    def test_line_starting_with_a_separator_has_no_name(self, line: str, expected: str) -> None:
        """When a line's value is missing but options follow, parse_description should say so.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (expected,)

    def test_faults_are_listed_in_line_order(self) -> None:
        """When faults come from different checks, parse_description should list them by line.

        A fault with no line number comes last.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "\n".join(
            [
                "date: 2026-01-04",
                "item Lorem | reading Psalm 1 ESV | paragraphs 2 @3f9a",
                "song Ipsum | key X",
                "lyrics-file: none",
            ]
        )

        # Act
        problems = problems_of(text)

        # Assert
        assert [problem.split(":")[0] for problem in problems] == ["line 2", "line 3"]

    def test_fault_with_no_line_comes_last(self) -> None:
        """When a fault names no line, parse_description should list it after the others.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "item Lorem | reading Psalm 1 ESV | paragraphs 2 @3f9a\n"

        # Act
        problems = problems_of(text)

        # Assert
        assert [problem.split(":")[0] for problem in problems] == [
            "line 1",
            "the description has no date",
            "the description lists no songs",
        ]

    def test_double_space_before_the_translation_is_dropped(self) -> None:
        """When a reading has two spaces before its code, parse_description should drop both.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("reading Psalm 1:1-2  ESV | text: Lorem.")

        # Act
        service = parse_description(text)

        # Assert
        section = service.items[1]
        assert isinstance(section, ServiceSection)
        assert section.reading == Reading("Psalm 1:1-2", "ESV", text="Lorem.")

    @pytest.mark.parametrize(
        ("line", "wanted"), [("hymnal: TWC", "TWC"), ("hymnal: none", "none"), ("", None)]
    )
    def test_reads_the_hymnal_line(self, line: str, wanted: str | None) -> None:
        """When the description has a hymnal line, parse_description should keep its value.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        service = parse_description(text)

        # Assert
        assert service.hymnal == wanted

    def test_two_hymnal_lines_are_an_error(self) -> None:
        """When the description names a hymnal twice, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal: TWC", "hymnal: ABC")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 4: a second hymnal: line; the first is line 3",)

    def test_a_hymnal_line_with_no_value_is_an_error(self) -> None:
        """When the hymnal line has nothing after the colon, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal:")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: hymnal: has no value",)

    def test_reads_the_church_line(self) -> None:
        """When the description has a church line, parse_description should keep its value.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("church: Lorem Ipsum Church")

        # Act
        service = parse_description(text)

        # Assert
        assert service.church == "Lorem Ipsum Church"

    def test_no_church_line_leaves_the_church_none(self) -> None:
        """When the description has no church line, parse_description should leave it None.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Act
        service = parse_description(with_lines())

        # Assert
        assert service.church is None

    def test_two_church_lines_are_an_error_naming_both(self) -> None:
        """When the description gives church twice, parse_description should name both lines.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("church: Lorem", "church: Ipsum")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 4: a second church: line; the first is line 3",)

    def test_a_church_line_with_no_value_is_an_error(self) -> None:
        """When the church line has nothing after the colon, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("church:")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 3: church: has no value",)

    def test_a_hymnal_line_with_two_words_names_its_line(self) -> None:
        """When the hymnal line lists two hymnals with no comma, parse_description should say so.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal: TWC GS")

        # Act
        problems = problems_of(text)

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith("line 3: hymnal: ")
        assert "separate its hymnals with commas" in problems[0]

    @pytest.mark.parametrize("code", ["1TWC", "..\\x", "TWC:x", "ABCDEFGHIJKLM"], ids=repr)
    def test_a_hymnal_line_with_a_bad_code_is_an_error_naming_its_line(self, code: str) -> None:
        """When the hymnal line holds a code that is not a short word, parse_description raises.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"hymnal: {code}")

        # Act
        problems = problems_of(text)

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith("line 3: hymnal: the hymnal code")


class TestParseDescriptionComments:
    """Comment lines of :func:`songsheets.service.description.parse_description`."""

    @pytest.mark.parametrize(
        "comment",
        ["# Lorem ipsum", "   # lorem", "#"],
    )
    def test_comment_line_is_ignored(self, comment: str) -> None:
        """When a line starts with #, parse_description should ignore it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = f"{comment}\ndate: 2026-01-04\nsong Lorem | key G\n"

        # Act
        service = parse_description(text)

        # Assert
        assert [song.name for song in service.songs] == ["Lorem"]

    def test_comment_between_songs_is_ignored(self) -> None:
        """When a comment sits between two song lines, parse_description should read both songs.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\nsong Lorem | key G\n   # lorem\nsong Ipsum | key A\n"

        # Act
        service = parse_description(text)

        # Assert
        assert [song.name for song in service.songs] == ["Lorem", "Ipsum"]

    def test_fault_line_number_counts_comments(self) -> None:
        """When a comment precedes a faulty line, parse_description should count the comment.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "# Lorem\ndate: 2026-01-04\n# ipsum\nsong Lorem | key Zz\n"

        # Act
        problems = problems_of(text)

        # Assert
        assert problems[0].startswith("line 4: key:")

    def test_hash_inside_a_name_is_kept(self) -> None:
        """When # is inside a song's name, parse_description should keep it in the name.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = "date: 2026-01-04\nsong Lorem # Ipsum | key G\n"

        # Act
        service = parse_description(text)

        # Assert
        assert service.songs[0].name == "Lorem # Ipsum"


class TestParseDescriptionFaultMessages:
    """Tests of the exact faults :func:`parse_description` reports for song and reading lines."""

    @pytest.mark.parametrize(
        ("length", "cut"), [(60, False), (61, True)], ids=["60 characters", "61 characters"]
    )
    def test_a_long_reference_is_cut_after_sixty_characters(self, length: int, cut: bool) -> None:
        """When a reference is over 60 characters, parse_description should cut it at 60.

        A reference of exactly 60 characters is shown whole.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        reference = ("lorem " * 11)[: length - 1] + "x"
        assert len(reference) == length
        item = f"item Ipsum | reading {reference} ESV | paragraphs 2 @3f9a"
        text = f"date: 2026-01-04\nsong Lorem | key G\n{item}\n"
        shown = reference[:60] + "..." if cut else reference

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (
            f"line 3: the reading {shown} ESV uses paragraphs, but there is no readings-from: line",
        )

    @pytest.mark.parametrize(
        ("line", "problem"),
        [
            pytest.param("song Lorem | capo 2 | capo 3", "capo is given twice", id="given twice"),
            pytest.param(
                "song Lorem | repeat-chorus yes",
                "repeat-chorus takes no value, not 'yes'",
                id="flag with a value",
            ),
            pytest.param("song Lorem | key", "key has no value", id="option with no value"),
        ],
    )
    def test_a_faulty_option_is_the_only_fault_reported(self, line: str, problem: str) -> None:
        """When an option is faulty, parse_description should report it and no key fault.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (f"line 3: {problem}",)

    @pytest.mark.parametrize(
        ("line", "problem"),
        [
            pytest.param(
                "song Lorem | no-key-change",
                "song has no key option (key D, or key D,E for a key change)",
                id="no key",
            ),
            pytest.param(
                "song Lorem | key D,E,G | no-key-change",
                "key takes one key or two, not 'D,E,G'",
                id="three keys",
            ),
            pytest.param(
                "song Lorem | key D, | no-key-change", "key 'D,' has an empty key", id="empty key"
            ),
            pytest.param(
                "song Lorem | key D,D | no-key-change",
                "key 'D,D' names one key twice (D and D share a chart key); a key change "
                "needs two different keys; for one key throughout write key D | no-key-change",
                id="the same key twice",
            ),
        ],
    )
    def test_no_key_change_adds_no_fault_to_a_faulty_key(self, line: str, problem: str) -> None:
        """When no-key-change goes with a faulty key, parse_description should report the key only.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (f"line 3: {problem}",)

    @pytest.mark.parametrize(
        ("key", "quoted"),
        [
            pytest.param("Lorem  ipsum", "Lorem  ipsum", id="two words, two spaces"),
            pytest.param("Lorem ipsum dolor", "Lorem ipsum ...", id="three words"),
        ],
    )
    def test_a_key_of_words_is_quoted_by_its_first_two_words(self, key: str, quoted: str) -> None:
        """When a key is several words, parse_description should quote at most two of them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"song Ipsum | key {key}")

        # Act
        problems = problems_of(text)

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith(f"line 3: key: '{quoted}' is not a key; use a major key")

    @pytest.mark.parametrize("capo", [1, 11])
    def test_the_lowest_and_highest_capo_frets_are_accepted(self, capo: int) -> None:
        """When a capo is 1 or 11, parse_description should keep it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"song Ipsum | key D | capo {capo}")

        # Act
        service = parse_description(text)

        # Assert
        assert service.songs[1].capo == capo

    @pytest.mark.parametrize("capo", [0, 12])
    def test_a_capo_just_outside_the_frets_is_refused(self, capo: int) -> None:
        """When a capo is 0 or 12, parse_description should report the capo fault.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"song Ipsum | key D | capo {capo}")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == (f"line 3: capo takes a fret from 1 to 11, not '{capo}'",)

    def test_paragraphs_numbered_from_one_are_kept(self) -> None:
        """When paragraphs start at 1, parse_description should keep them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        head = "date: 2026-01-04\nreadings-from: 2026-01-03 Lorem.docx\nsong Lorem | key G\n"
        line = "item Ipsum | reading Psalm 1:1 ESV | paragraphs 1 @3f9a\n"

        # Act
        service = parse_description(head + line)

        # Assert
        item = service.items[1]
        assert isinstance(item, ServiceSection)
        assert item.reading is not None
        assert item.reading.paragraphs == Paragraphs(1, 1, "3f9a")

    def test_paragraphs_numbered_from_zero_are_refused(self) -> None:
        """When paragraphs start at 0, parse_description should refuse them.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        head = "date: 2026-01-04\nreadings-from: 2026-01-03 Lorem.docx\nsong Lorem | key G\n"
        line = "item Ipsum | reading Psalm 1:1 ESV | paragraphs 0 @3f9a\n"

        # Act
        problems = problems_of(head + line)

        # Assert
        assert problems == (
            "line 4: the reading Psalm 1:1 ESV: paragraphs are numbered from 1, not '0 @3f9a'",
        )

    def test_a_description_with_no_lyrics_file_line_makes_the_lyrics_file(self) -> None:
        """When there is no lyrics-file: line, parse_description should make the lyrics file.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines()

        # Act
        service = parse_description(text)

        # Assert
        assert (service.lyrics_file, service.skip_last) == (True, 0)


class TestServiceLineFlags:
    """Tests of the options that take no value: no-key-change, repeat-chorus, not-in-lyrics."""

    def test_the_flags_are_read_from_a_song_line(self) -> None:
        """When a song line gives both chart options, parse_description should set both.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("song Ipsum | key D | no-key-change | repeat-chorus")

        # Act
        (_, entry) = parse_description(text).songs

        # Assert
        assert (entry.no_key_change, entry.repeat_chorus) == (True, True)

    def test_a_song_line_without_them_has_neither(self) -> None:
        """When a song line gives neither option, parse_description should leave both off.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Act
        (entry,) = parse_description(with_lines()).songs

        # Assert
        assert (entry.no_key_change, entry.repeat_chorus) == (False, False)

    @pytest.mark.parametrize(
        "line",
        [
            "item Prayer | reading Psalm 1 ESV | text: Lorem ipsum | not-in-lyrics",
            "reading Psalm 1 ESV | text: Lorem ipsum | not-in-lyrics",
        ],
    )
    def test_not_in_lyrics_is_read_from_an_item_or_a_reading(self, line: str) -> None:
        """When a reading is not-in-lyrics, parse_description should keep it out of the lyrics.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(line)

        # Act
        (section,) = [i for i in parse_description(text).items if isinstance(i, ServiceSection)]

        # Assert
        assert section.in_lyrics is False

    def test_a_reading_is_in_the_lyrics_unless_told_otherwise(self) -> None:
        """When a reading has no not-in-lyrics, parse_description should leave it in.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("item Prayer | reading Psalm 1 ESV | text: Lorem ipsum")

        # Act
        (section,) = [i for i in parse_description(text).items if isinstance(i, ServiceSection)]

        # Assert
        assert section.in_lyrics is True

    @pytest.mark.parametrize(
        ("line", "problem"),
        [
            pytest.param(
                "song Ipsum | key D | no-key-change lorem",
                "line 3: no-key-change takes no value, not 'lorem'",
                id="no-key-change with a value",
            ),
            pytest.param(
                "song Ipsum | key D | repeat-chorus lorem",
                "line 3: repeat-chorus takes no value, not 'lorem'",
                id="repeat-chorus with a value",
            ),
            pytest.param(
                "item Prayer | reading Psalm 1 ESV | text: Lorem | not-in-lyrics lorem",
                "line 3: not-in-lyrics takes no value, not 'lorem'",
                id="not-in-lyrics with a value",
            ),
            pytest.param(
                "song Ipsum | key D | no-key-change | no-key-change",
                "line 3: no-key-change is given twice",
                id="no-key-change twice",
            ),
            pytest.param(
                "song Ipsum | key D | repeat-chorus | repeat-chorus",
                "line 3: repeat-chorus is given twice",
                id="repeat-chorus twice",
            ),
            pytest.param(
                "item Prayer | reading Psalm 1 ESV | text: Lorem | not-in-lyrics | not-in-lyrics",
                "line 3: not-in-lyrics is given twice",
                id="not-in-lyrics twice",
            ),
            pytest.param(
                "song Ipsum | key D,E | no-key-change",
                "line 3: no-key-change takes one key, not 'D,E'; write one key, or leave "
                "no-key-change out",
                id="no-key-change with two keys",
            ),
            pytest.param(
                "song Ipsum | key D | chart: alt | no-key-change",
                "line 3: no-key-change cannot go with chart:, which is pasted as it is; "
                "leave no-key-change out, or leave chart: out to build the chart from the "
                "song source",
                id="no-key-change with chart:",
            ),
            pytest.param(
                "song Ipsum | key D | chart: alt | repeat-chorus",
                "line 3: repeat-chorus cannot go with chart:, which is pasted as it is; "
                "leave repeat-chorus out, or leave chart: out to build the chart from the "
                "song source",
                id="repeat-chorus with chart:",
            ),
            pytest.param(
                "item Prayer | reading Psalm 1 ESV | text: Lorem | lyrics-heading | not-in-lyrics",
                "line 3: not-in-lyrics cannot go with lyrics-heading",
                id="not-in-lyrics with lyrics-heading",
            ),
            pytest.param(
                "item Prayer | not-in-lyrics",
                "line 3: not-in-lyrics needs a reading on the same line",
                id="not-in-lyrics on an item with no reading",
            ),
        ],
    )
    def test_a_fault_in_a_flag_is_named_by_its_line(self, line: str, problem: str) -> None:
        """When a flag is given a value, twice, or with an option it cannot join, it is a fault.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Act
        problems = problems_of(with_lines(line))

        # Assert
        assert problems == (problem,)

    @pytest.mark.parametrize(
        ("line", "option"),
        [
            ("item Prayer | no-key-change", "no-key-change"),
            ("item Prayer | repeat-chorus", "repeat-chorus"),
            ("song Ipsum | key D | not-in-lyrics", "not-in-lyrics"),
        ],
    )
    def test_a_flag_on_the_wrong_kind_of_line_is_a_fault(self, line: str, option: str) -> None:
        """When a flag is on a line that does not take it, parse_description should refuse it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Act
        (problem,) = problems_of(with_lines(line))

        # Assert
        assert problem.startswith("line 3: ")
        assert problem.endswith(f"; not {option!r}")


class TestReadDescription:
    """Tests of :func:`songsheets.service.description.read_description`."""

    def test_reads_a_file_with_a_byte_order_mark(self, tmp_path: Path) -> None:
        """When the file starts with a byte order mark, read_description should read past it.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_bytes(b"\xef\xbb\xbf" + FIVE_SONGS.encode())

        # Act
        service = read_description(path)

        # Assert
        assert len(service.songs) == 5

    def test_names_the_file_in_each_problem(self, tmp_path: Path) -> None:
        """When the file has faults, read_description should start each problem with its name.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_text("date: 2026-01-04\nsong Lorem\n", encoding="utf-8")

        # Act
        with pytest.raises(ServiceError) as caught:
            read_description(path)

        # Assert
        assert caught.value.problems == (
            "service.txt: line 2: song has no key option (key D, or key D,E for a key change)",
        )

    def test_not_utf8(self, tmp_path: Path) -> None:
        """When the file is not UTF-8, read_description should say so, naming the file.

        Function under test: :func:`songsheets.service.description.read_description`
        """
        # Arrange
        path = tmp_path / "service.txt"
        path.write_bytes(b"date: 2026-01-04\nsong L\xf6rem | key G\n")

        # Act & Assert
        with pytest.raises(ServiceError, match=r"^service\.txt: not UTF-8 text$"):
            read_description(path)


class TestSeveralHymnals:
    """Tests of the hymnal header and option in :func:`parse_description`."""

    def test_a_header_with_two_hymnals_is_kept_as_written(self) -> None:
        """When the hymnal header lists two hymnals, parse_description should keep the text.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines("hymnal: TWC, GS")

        # Act
        service = parse_description(text)

        # Assert
        assert service.hymnal == "TWC, GS"

    @pytest.mark.parametrize(
        ("value", "fragment"),
        [("TWC,,GS", "empty place"), ("TWC, 1GS", "hymnal code")],
        ids=["empty place", "bad code"],
    )
    def test_a_faulty_list_in_the_header_names_the_line(self, value: str, fragment: str) -> None:
        """When the hymnal header list is faulty, parse_description should name its line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines(f"hymnal: {value}")

        # Act
        problems = problems_of(text)

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith("line 3: hymnal: ")
        assert fragment in problems[0]

    @pytest.mark.parametrize(
        ("option", "book", "number"),
        [
            ("hymnal 517", None, "517"),
            ("hymnal GS 517", "GS", "517"),
            ("hymnal gsc 517", "GSC", "517"),
        ],
    )
    def test_the_option_gives_a_number_and_maybe_a_hymnal(
        self, option: str, book: str | None, number: str
    ) -> None:
        """When a song line has a hymnal option, parse_description should keep book and number.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = f"date: 2026-01-04\nsong Lorem | key G | {option}\n"

        # Act
        song = parse_description(text).songs[0]

        # Assert
        assert (song.hymnal_book, song.hymnal) == (book, number)

    @pytest.mark.parametrize(
        ("option", "fragment"),
        [
            ("hymnal GS", "takes a number"),
            ("hymnal GS 517 x", "takes a number"),
            ("hymnal Lorem Ipsum 517", "takes a number"),
            ("hymnal 1GS 517", "hymnal code"),
        ],
        ids=["no number", "extra word", "a name of two words", "bad code"],
    )
    def test_a_faulty_option_is_an_error(self, option: str, fragment: str) -> None:
        """When a song line's hymnal option is faulty, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = f"date: 2026-01-04\nsong Lorem | key G | {option}\n"

        # Act
        problems = problems_of(text)

        # Assert
        assert len(problems) == 1
        assert problems[0].startswith("line 2: hymnal")
        assert fragment in problems[0]


class TestWordsOption:
    """Tests of the ``words`` option in :func:`parse_description`."""

    def test_the_road_map_is_kept(self) -> None:
        """When a song line has words V2-C, parse_description should keep it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines()
        text = text.replace("key G", "key G | words V2-C")

        # Act
        song = parse_description(text).songs[0]

        # Assert
        assert song.words == "V2-C"

    def test_words_without_a_value_is_an_error(self) -> None:
        """When words has no value, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = with_lines().replace("key G", "key G | words")

        # Act
        problems = problems_of(text)

        # Assert
        assert problems == ("line 2: words has no value",)

    def test_words_on_a_song_the_lyrics_file_leaves_out_is_an_error(self) -> None:
        """When words is on a song with no lyrics, parse_description should name the line.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        none = "date: 2026-01-04\nlyrics-file: none\nsong Lorem | key G | words V1\n"
        tail = (
            "date: 2026-01-04\nlyrics-file: skip last 1 song\n"
            "song Lorem | key G | words V1\nsong Ipsum | key G | words V1\n"
        )

        # Act
        problems = (problems_of(none), problems_of(tail))

        # Assert
        assert [len(found) for found in problems] == [1, 1]
        assert problems[0][0].startswith("line 3: words asks for this song's words")
        assert problems[1][0].startswith("line 4: words asks for this song's words")

    def test_words_before_the_tail_is_allowed(self) -> None:
        """When words is on a song before the skipped tail, parse_description should accept it.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        text = (
            "date: 2026-01-04\nlyrics-file: skip last 1 song\n"
            "song Lorem | key G | words V1\nsong Ipsum | key G\n"
        )

        # Act
        service = parse_description(text)

        # Assert
        assert service.songs[0].words == "V1"

    def test_roadmap_with_chart_and_words_is_an_error_but_words_alone_is_not(self) -> None:
        """When chart:, words and roadmap are all given, parse_description should raise.

        Function under test: :func:`songsheets.service.description.parse_description`
        """
        # Arrange
        both = with_lines().replace("key G", "key G | chart: x | words V1 | roadmap V1")
        alone = with_lines().replace("key G", "key G | chart: x | words V1")

        # Act
        problems = problems_of(both)
        service = parse_description(alone)

        # Assert
        assert problems == (
            "line 2: roadmap cannot go with chart: and words, because it would order nothing; "
            "leave roadmap out",
        )
        assert service.songs[0].words == "V1"

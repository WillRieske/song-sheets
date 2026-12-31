"""Tests for a song's chart as it prints inside a combined chords file."""

import re
from dataclasses import replace

import pytest

from songsheets.compose import ComposeError, keyed_chart
from songsheets.compose.header import page_setup
from songsheets.compose.packet import packet_chart, pasted_chart
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.metrics import Face, text_width
from songsheets.profile import CHART, PACKET
from tests.compose_helpers import (
    all_lines,
    license_words_in,
    song_of,
    text_of,
    texts,
    with_format,
)

pytestmark = pytest.mark.usefixtures("lorem_license")

BODY = (
    "{copyright: 0000 Lorem Ipsum Publishing}",
    "{meta: ccli 0000000}",
    "{key: G}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum [C]dolor",
    "{end_of_verse}",
)
KEY_CHANGE = (
    "{title: Lorem Ipsum}",
    "{key: G}",
    "{start_of_chorus}",
    "[C]Dolor sit [D]amet",
    "{end_of_chorus}",
    "{key: A}",
    "{start_of_chorus}",
    "[D]Dolor sit [E]amet",
    "{end_of_chorus}",
)
TITLE_THAT_FITS_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet"
TITLE_TOO_WIDE_WITH_A_NUMBER = "Lorem Ipsum Dolor Sit Amet Elit"
LONG_TITLE = "Lorem Ipsum Dolor Sit Amet Consectetur"


def source_of(
    *,
    title: str = "Lorem Ipsum",
    composer: str | None = "Dolor Sit",
    roadmap: str | None = "V1",
    tempo: str | None = None,
) -> tuple[str, ...]:
    """Return a Lorem song source with the given header directives, then ``BODY``."""
    header = [f"{{title: {title}}}"]
    if composer is not None:
        header.append(f"{{composer: {composer}}}")
    if roadmap is not None:
        header.append(f"{{x_roadmap: {roadmap}}}")
    if tempo is not None:
        header.append(f"{{tempo: {tempo}}}")
    return (*header, *BODY)


def lines_of(
    source: tuple[str, ...] | None = None,
    *,
    hymnal: str | None = None,
    cues: tuple[str, ...] = (),
) -> list[Line]:
    """Return the lines of the packet chart of ``source`` (the Lorem source by default) in G."""
    song = song_of(*(source or source_of()))
    return all_lines(packet_chart(song, ("G",), hymnal=hymnal, cues=cues).document)


class TestPacketChart:
    """Tests of :func:`songsheets.compose.packet.packet_chart`."""

    def test_uses_the_packet_sizes_and_page(self) -> None:
        """When a chart is built for a combined file, packet_chart should use the packet's.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*source_of()), ("G",))

        # Assert
        first = all_lines(built.document)[0].runs[0]
        assert (first.size, first.bold) == (16, True)
        assert built.document.page == page_setup(PACKET)
        assert (built.document.page.margin_right, built.document.page.margin_bottom) == (720, 720)

    def test_the_ccli_line_has_no_license_number(self) -> None:
        """When a chart is built for a combined file, packet_chart should leave the license out.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())
        control = texts(keyed_chart(song, ("G",)).document)

        # Act
        printed = texts(packet_chart(song, ("G",)).document)

        # Assert
        assert license_words_in(control)
        assert "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing" in printed
        assert not license_words_in(printed)

    def test_a_hymnal_number_follows_the_title_two_spaces_on(self) -> None:
        """When the song has a hymnal number, packet_chart should print it after the title.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        title = lines_of(hymnal="140")[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in title.runs] == [
            ("Lorem Ipsum", 16, True),
            ("  (140)", 12, False),
        ]

    def test_a_number_that_fits_stays_on_the_title_line(self) -> None:
        """When title and number fit the column together, packet_chart should keep them there.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_THAT_FITS_WITH_A_NUMBER
        assert text_width(title, 16, Face.BOLD) + text_width("  (130)", 12) <= PACKET.column_width

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert text_of(lines[0]) == f"{title}  (130)"
        assert text_of(lines[1]) == "Dolor Sit"

    def test_a_number_that_does_not_fit_moves_to_the_authors_line(self) -> None:
        """When title and number are wider than the column, packet_chart should move the number.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        title = TITLE_TOO_WIDE_WITH_A_NUMBER
        alone = text_width(title, 16, Face.BOLD)
        assert alone <= PACKET.column_width < alone + text_width("  (130)", 12)

        # Act
        lines = lines_of(source_of(title=title), hymnal="130")

        # Assert
        assert (text_of(lines[0]), lines[0].runs[0].size) == (title, 16)
        assert [(run.text, run.size, run.italic) for run in lines[1].runs] == [
            ("(130) ", 12, False),
            ("Dolor Sit", 10, True),
        ]

    def test_a_number_that_does_not_fit_and_has_no_authors_line_gets_one(self) -> None:
        """When a wide title has no composer, packet_chart should put the number on its own line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        source = source_of(title=TITLE_TOO_WIDE_WITH_A_NUMBER, composer=None)

        # Act
        lines = lines_of(source, hymnal="130")

        # Assert
        assert text_of(lines[0]) == TITLE_TOO_WIDE_WITH_A_NUMBER
        assert [(run.text, run.size) for run in lines[1].runs] == [("(130)", 12)]

    def test_a_title_too_wide_alone_is_set_at_fourteen_points(self) -> None:
        """When the title alone is wider than the column, packet_chart should set it at 14 pt.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        assert text_width(LONG_TITLE, 16, Face.BOLD) > PACKET.column_width

        # Act
        lines = lines_of(source_of(title=LONG_TITLE), hymnal="130")

        # Assert
        assert (lines[0].runs[0].text, lines[0].runs[0].size) == (LONG_TITLE, 14)
        assert lines[1].runs[0].text == "(130) "

    def test_a_hymnal_acronym_follows_the_title_in_the_parentheses(self) -> None:
        """When the hymnal has an acronym, packet_chart should print it with the number.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        title = lines_of(hymnal="GS 517")[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in title.runs] == [
            ("Lorem Ipsum", 16, True),
            ("  (GS 517)", 12, False),
        ]

    def test_a_hymnal_acronym_stays_out_of_the_road_map_line(self) -> None:
        """When the hymnal has an acronym and the song a capo cue, the road map line has no acronym.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        lines = lines_of(hymnal="GS 517", cues=("Capo 2",))

        # Assert
        road_map = [text_of(line) for line in lines if "Capo 2" in text_of(line)]
        assert len(road_map) == 1
        assert "V1" in road_map[0]
        assert "GS" not in road_map[0]

    def test_no_hymnal_number_leaves_the_title_alone(self) -> None:
        """When the hymnal number is None, packet_chart should print the title as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(hymnal=None) == lines_of()
        assert text_of(lines_of()[0]) == "Lorem Ipsum"

    @pytest.mark.parametrize("hymnal", ["14o", "\u0663", "", " 3", "-3", "1.5"])
    def test_a_hymnal_number_that_is_not_digits_is_refused(self, hymnal: str) -> None:
        """When the hymnal number is not a number, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="hymnal"):
            lines_of(hymnal=hymnal)

    def test_cues_follow_the_road_map_in_bold_italic(self) -> None:
        """When the song line has a capo or a note, packet_chart should print each as a cue.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(cues=("capo 3 (Bb)", "lorem"))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1  ", True, False),
            ("capo 3 (Bb); lorem", True, True),
        ]

    def test_a_cue_after_a_tempo_has_a_gap_run_of_its_own(self) -> None:
        """When the road map line ends in the tempo, packet_chart should add the gap in bold.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(tempo="90"), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("V1", True, False),
            ("    90 bpm", False, False),
            ("  ", True, False),
            ("capo 3 (Bb)", True, True),
        ]

    def test_a_cue_with_no_road_map_is_a_line_of_its_own(self) -> None:
        """When the song has no road map, packet_chart should print the cues alone on that line.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        roadmap = lines_of(source_of(roadmap=None), cues=("capo 3 (Bb)",))[2]

        # Assert
        assert [(run.text, run.bold, run.italic) for run in roadmap.runs] == [
            ("capo 3 (Bb)", True, True)
        ]

    def test_no_cues_leave_the_road_map_alone(self) -> None:
        """When the cues are an empty tuple, packet_chart should print the road map as it is.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        assert lines_of(cues=()) == lines_of()
        assert text_of(lines_of()[2]) == "V1"

    def test_a_cue_a_word_file_cannot_hold_is_refused(self) -> None:
        """When a cue holds a control character, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="a cue"):
            lines_of(cues=("lorem\x0bipsum",))

    @pytest.mark.parametrize("keys", [(), ("G", "A", "B")])
    def test_one_or_two_keys_only(self, keys: tuple[str, ...]) -> None:
        """When no key or three keys are given, packet_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())

        # Act & Assert
        with pytest.raises(ComposeError, match="give one key"):
            packet_chart(song, keys)

    def test_a_song_that_changes_key_is_one_paragraph(self) -> None:
        """When a song changes key, packet_chart should print it as one paragraph, no break.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), ("G", "A"))

        # Assert
        assert len(built.document.paragraphs) == 1
        assert not built.document.paragraphs[0].column_break_before
        assert "Chorus  modulate to A" in texts(built.document)

    @pytest.mark.parametrize(
        ("keys", "minor", "cue"),
        [
            pytest.param(("G", "A"), (True, True), "Chorus  modulate to F#m", id="both minor"),
            pytest.param(("G",), (True,), "Chorus  modulate to F#m", id="one flag for one key"),
            pytest.param(("F", "G"), (True, True), "Chorus  modulate to Em", id="a lower chart"),
            pytest.param(("G", "A"), (True, False), "Chorus  modulate to A", id="first only"),
            pytest.param(("G", "A"), (False, True), "Chorus  modulate to F#m", id="second only"),
        ],
    )
    def test_the_key_change_cue_names_a_minor_key_when_told(
        self, keys: tuple[str, ...], minor: tuple[bool, ...], cue: str
    ) -> None:
        """When the keys were written minor, packet_chart should cue the relative minor.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), keys, minor=minor)

        # Assert
        assert cue in texts(built.document)

    @pytest.mark.parametrize("minor", [(), (False, False)])
    def test_the_key_change_cue_names_the_chart_key_unless_told(
        self, minor: tuple[bool, ...]
    ) -> None:
        """When no key is written minor, packet_chart should cue the chart key.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act
        built = packet_chart(song_of(*KEY_CHANGE), ("G", "A"), minor=minor)

        # Assert
        assert "Chorus  modulate to A" in texts(built.document)

    def test_a_minor_flag_leaves_the_chord_lines_unchanged(self) -> None:
        """When the keys are flagged minor, packet_chart should change only the key-change cue.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*KEY_CHANGE)
        cue = re.compile(r"modulate to \S+")

        # Act
        major = texts(packet_chart(song, ("G", "A"), minor=()).document)
        minor = texts(packet_chart(song, ("G", "A"), minor=(True, True)).document)

        # Assert
        assert "Chorus  modulate to A" in major
        assert "Chorus  modulate to F#m" in minor
        assert [cue.sub("", line) for line in minor] == [cue.sub("", line) for line in major]

    @pytest.mark.parametrize(("keys", "minor"), [(("G",), (True, True)), (("G", "A"), (True,))])
    def test_a_minor_flag_for_each_key_or_none(
        self, keys: tuple[str, ...], minor: tuple[bool, ...]
    ) -> None:
        """When the minor flags do not match the keys, packet_chart should raise.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="one minor flag per key"):
            packet_chart(song_of(*KEY_CHANGE), keys, minor=minor)

    def test_the_chart_is_otherwise_the_keyed_chart(self) -> None:
        """When no option is given, packet_chart should print the keyed chart's lines.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of(tempo="90"))
        keyed = keyed_chart(song, ("G",))

        # Act
        packet = packet_chart(song, ("G",), sheet=CHART)

        # Assert
        assert with_format(packet.document)[:-2] == with_format(keyed.document)[:-2]
        assert packet.notes == keyed.notes

    def test_a_key_that_does_not_fit_the_source_is_refused_as_a_service_line_writes_it(
        self,
    ) -> None:
        """When two keys are given for a one-key source, packet_chart should write ``key``.

        Function under test: :func:`songsheets.compose.packet.packet_chart`
        """
        # Arrange
        song = song_of(*source_of())

        # Act & Assert
        with pytest.raises(ComposeError, match=r"^key G,A: two keys need .*; give one key instead"):
            packet_chart(song, ("G", "A"))


CCLI = "CCLI Song # 0000000 \u00a9 0000 Lorem Ipsum Publishing"
CHART_NAME = "Lorem Ipsum - C alt. 2.docx"
FOOTER = Footer((Run("CCLI License # 00000", 6),), 12)


def chart_with(*last: Run) -> Document:
    """Return a one-paragraph chart whose last line with text is made of the runs ``last``."""
    lines = (
        Line((Run("Lorem Ipsum", 16, bold=True),), 14, break_bold=True),
        Line((Run("Lorem ipsum dolor", 12),), 12),
        Line((), 7),
        Line(last, 6),
        Line((), 7),
    )
    paragraph = Paragraph(lines, column_break_before=True, spacing_after=160, line_spacing=259)
    return Document((paragraph,), PageSetup(margin_right=720), FOOTER, default_size=12.0)


class TestPastedChart:
    """Tests of :func:`songsheets.compose.packet.pasted_chart`."""

    def test_takes_the_license_number_off_the_ccli_line(self) -> None:
        """When the chart's CCLI line ends in the license, pasted_chart should cut it there.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3] == Line((Run(CCLI, 6),), 6)
        assert texts(built.document)[-2] == CCLI

    def test_takes_off_a_separator_left_before_the_license(self) -> None:
        """When a semicolon stands before the license, pasted_chart should take it off too.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI}; CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == CCLI

    @pytest.mark.parametrize("separator", [" -", " \u2013", " \u2014", " |", ",", ";"], ids=repr)
    def test_takes_off_a_dash_or_bar_left_before_the_license(self, separator: str) -> None:
        """When a dash or bar stands before the license, pasted_chart should take it off too.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI}{separator} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == CCLI

    def test_keeps_a_period_before_the_license(self) -> None:
        """When the copyright ends in an abbreviation's period, pasted_chart should keep it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} Lorem Inc. CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == f"{CCLI} Lorem Inc."

    def test_finds_the_ccli_line_in_a_paragraph_before_an_empty_one(self) -> None:
        """When the CCLI line ends a paragraph and an empty one follows, pasted_chart should cut it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI License # 00000", 6))
        empty = Paragraph((Line((), 7),))
        document = replace(chart, paragraphs=(*chart.paragraphs, empty))

        # Act
        built = pasted_chart(document, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3] == Line((Run(CCLI, 6),), 6)
        assert built.document.paragraphs[1] == empty
        assert built.notes == ()

    @pytest.mark.parametrize("license_text", ["CCLI LICENSE # 00000", "ccli license # 00000"])
    def test_finds_the_license_in_any_capitals(self, license_text: str) -> None:
        """When the license words are in other capitals, pasted_chart should still cut there.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} {license_text}", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert texts(built.document)[-2] == CCLI

    def test_cuts_a_license_split_across_two_runs(self) -> None:
        """When the license words start in a second run, pasted_chart should cut inside it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI", 6), Run(" License # 00000", 6, bold=True))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3].runs == (Run(CCLI, 6),)

    def test_a_cut_on_a_run_boundary_drops_the_empty_run(self) -> None:
        """When the license is a run of its own, pasted_chart should keep only the runs before.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(CCLI, 6), Run(" CCLI License # 00000", 6, bold=True))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3].runs == (Run(CCLI, 6),)

    def test_a_last_line_of_only_the_license_is_dropped(self) -> None:
        """When the last line holds only the license, pasted_chart should drop the line.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run("CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert len(built.document.paragraphs[0].lines) == 4
        assert texts(built.document)[-1] == ""

    def test_keeps_every_other_line_and_the_page_as_they_are(self) -> None:
        """When a chart is pasted, pasted_chart should change only its CCLI line.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(f"{CCLI} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        paragraph = built.document.paragraphs[0]
        assert paragraph.lines[:3] == chart.paragraphs[0].lines[:3]
        assert paragraph.lines[4] == chart.paragraphs[0].lines[4]
        assert paragraph.lines[3].break_size == 6
        assert replace(paragraph, lines=()) == replace(chart.paragraphs[0], lines=())
        assert (built.document.page, built.document.footer) == (chart.page, FOOTER)
        assert built.document.default_size == 12.0
        assert built.notes == ()

    def test_a_public_domain_chart_needs_no_license_number(self) -> None:
        """When the last line is a public domain credit, pasted_chart should not note it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run("\N{COPYRIGHT SIGN} Lorem/Ipsum: Public Domain", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document == chart
        assert built.notes == ()

    def test_a_public_domain_chart_loses_an_old_license_number(self) -> None:
        """When a public domain line still has a license number, pasted_chart should cut it.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        credit = "\N{COPYRIGHT SIGN} Lorem/Ipsum: Public Domain"
        chart = chart_with(Run(f"{credit} CCLI License # 00000", 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert credit in texts(built.document)
        assert built.notes == ()

    @pytest.mark.parametrize(
        "last",
        [
            pytest.param("Public domain", id="no copyright sign"),
            pytest.param(
                "\N{COPYRIGHT SIGN} Lorem: Public Domain Ipsum: 2001 Dolor",
                id="half in the public domain",
            ),
        ],
    )
    def test_a_chart_with_no_license_number_is_noted(self, last: str) -> None:
        """When the chart has no license on its last line, pasted_chart should say so in a note.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run(last, 6))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document == chart
        assert built.notes == (
            "Lorem Ipsum - C alt. 2.docx: no license number on its last line; pasted as it is",
        )

    def test_a_chart_with_no_text_is_refused(self) -> None:
        """When the chart has no line with text, pasted_chart should raise ComposeError.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        empty = Document((Paragraph((Line((), 7),)),), PageSetup())

        # Act & Assert
        with pytest.raises(ComposeError, match="has no text"):
            pasted_chart(empty, CHART_NAME)

    def test_keeps_one_character_of_the_run_the_license_follows(self) -> None:
        """When one character of a second run stays, pasted_chart should keep that character.

        Function under test: :func:`songsheets.compose.packet.pasted_chart`
        """
        # Arrange
        chart = chart_with(Run("Lorem", 6), Run("iCCLI License # 123", 6, bold=True))

        # Act
        built = pasted_chart(chart, CHART_NAME)

        # Assert
        assert built.document.paragraphs[0].lines[3].runs == (
            Run("Lorem", 6),
            Run("i", 6, bold=True),
        )

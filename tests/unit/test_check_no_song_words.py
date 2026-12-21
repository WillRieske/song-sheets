"""Tests of scripts/check_no_song_words.py, on a stand-in song folder of Lorem Ipsum text."""

from __future__ import annotations

import codecs
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

import check_no_song_words as check
from songsheets import chords, profile
from tests.docx_helpers import word_part, write_docx

LOREM_LINE = "Lorem ipsum dolor sit amet"
RIGHT_QUOTE = chr(0x2019)  # a curly apostrophe
LEFT_QUOTE = chr(0x2018)  # the other curly one
BACKSLASH = chr(92)
ZERO_WIDTH_SPACE = chr(0x200B)
COMBINING_ACUTE = chr(0x0301)
FLAT_SIGN = chr(0x266D)
MATH_NAMESPACE = "http://schemas.openxmlformats.org/officeDocument/2006/math"
DRAWING_NAMESPACE = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
CORE_NAMESPACE = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NAMESPACE = "http://purl.org/dc/elements/1.1/"
TERMS_NAMESPACE = "http://purl.org/dc/terms/"
DEGREE_SIGN = chr(0xB0)


def _make_song_folder(root: Path) -> Path:
    """Create a stand-in songs folder and a `.songwords-paths` file naming it; return the file."""
    songs = root / "songs"
    (songs / "Lorem Song").mkdir(parents=True)
    write_docx(
        songs / "Lorem Song" / "Lorem Song.docx",
        ["Lorem Song", "G   D/F#   Em7   C", "Lorem ipsum dolor sit amet", "Sed do eiusmod"],
    )
    (songs / "Lorem Song" / "Lorem Song.cho").write_text(
        "{title: Lorem Song}\n[G]Consectetur adip[C]iscing elit sed\n", encoding="utf-8"
    )
    (songs / "notes.txt").write_text(
        "Ut enim ad minim veniam\nLorem ipsum don't sit amet\nshort line\n", encoding="utf-8"
    )
    paths_file = root / ".songwords-paths"
    paths_file.write_text(f"# the stand-in folder\n\n{songs}\n", encoding="utf-8")
    return paths_file


def _core_properties(fields: str) -> str:
    """Return a `docProps/core.xml` part holding the `fields` markup."""
    return (
        f'<cp:coreProperties xmlns:cp="{CORE_NAMESPACE}" xmlns:dc="{DC_NAMESPACE}" '
        f'xmlns:dcterms="{TERMS_NAMESPACE}">{fields}</cp:coreProperties>'
    )


def _words(text: str) -> set[str]:
    """Return the lower-case words of `text`."""
    return set(re.findall(r"[a-z]+", text.lower()))


class TestNormalizeLine:
    """Tests of normalize_line."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lorem IPSUM", "lorem ipsum"),
            ("Lorem, ipsum; dolor-sit!", "lorem ipsum dolor sit"),
            ("don't", "dont"),
            ("don" + RIGHT_QUOTE + "t", "dont"),
            ("don" + LEFT_QUOTE + "t", "dont"),
            ("don`t", "dont"),
            ("don" + chr(0x02BB) + "t", "dont"),
            ("don" + chr(0x201B) + "t", "dont"),
            ("don" + chr(0xFF07) + "t", "dont"),
            ("don" + chr(0xB4) + "t", "dont"),
            ("don" + BACKSLASH + "u2019t", "dont"),
            ("don" + BACKSLASH + "'t", "dont"),
            ("don" + BACKSLASH + "x27t", "dont"),
            ("don" + BACKSLASH + "047t", "dont"),
            ("don" + BACKSLASH + '"t', "don t"),
            ("don" + BACKSLASH + "'92t", "dont"),
            ("lorem" + BACKSLASH + "par ipsum", "lorem ipsum"),
            ("lorem" + BACKSLASH + "line ipsum", "lorem ipsum"),
            ("a" + BACKSLASH + "paragraph", "a paragraph"),
            ("don&rsquo;t and don&#8217;t", "dont and dont"),
            ("lorem" + BACKSLASH + "nipsum", "lorem ipsum"),
            ("e" + COMBINING_ACUTE + "t", "et"),
            (chr(0xE9) + "t", "et"),
            ("q" + COMBINING_ACUTE + "x", "qx"),
            ("[G]Lorem ip[D]sum dolor [Em]sit amet", "lorem ipsum dolor sit amet"),
            ("[Xq7zz]Lorem [*cresc.]ipsum [two words]dolor", "lorem cresc ipsum two words dolor"),
            ("10  Lorem ipsum", "lorem ipsum"),
            ("1. Lorem 22 ipsum", "lorem ipsum"),
            ("L0: Lorem", "l0 lorem"),
            ("Lorem <em>ipsum</em> dolor", "lorem ipsum dolor"),
            ('<a href="x">Lorem</a>', "lorem"),
            (
                "{"
                + BACKSLASH
                + "rtf1"
                + BACKSLASH
                + "ansi"
                + BACKSLASH
                + "b Lorem"
                + BACKSLASH
                + "b0 ipsum}",
                "lorem ipsum",
            ),
            (
                BACKSLASH
                + "pard"
                + BACKSLASH
                + "li720"
                + BACKSLASH
                + "ri0 Lorem"
                + BACKSLASH
                + "tab ipsum",
                "lorem ipsum",
            ),
            ("Lorem%20ipsum%20dolor", "lorem ipsum dolor"),
            ("100% sure", "sure"),
            ("don" + BACKSLASH + "u{2019}t", "dont"),
            ("lo" + BACKSLASH + "u{72}em", "lorem"),
            ("a" + BACKSLASH + "u{110000}b", "a b"),
            ("a" + BACKSLASH + "U0000006Cb", "alb"),
            ("a" + BACKSLASH + "UFFFFFFFFb", "a b"),
            ("lo" + ZERO_WIDTH_SPACE + "rem", "lorem"),
            ("  spaced   out  ", "spaced out"),
            ("", ""),
        ],
    )
    def test_it_ignores_capitals_punctuation_apostrophes_and_escapes(
        self, text: str, expected: str
    ) -> None:
        """When lines differ only in letter case, punctuation or escapes, they should agree.

        Function under test: :func:`check_no_song_words.normalize_line`
        """
        # Arrange & Act
        result = check.normalize_line(text)

        # Assert
        assert result == expected


class TestIsChordName:
    """Tests of is_chord_name."""

    @pytest.mark.parametrize(
        ("token", "expected"),
        [
            ("G", True),
            ("D/F#", True),
            ("Cmaj7(#11)", True),
            ("4sus", True),
            ("b7", True),
            ("N.C.", True),
            ("E7sus4", True),
            ("D9sus4", True),
            ("A7sus", True),
            ("Gm7add9", True),
            ("Csus4add9", True),
            ("Cm(maj7)", True),
            ("C6/9", True),
            ("Cmaj7sus", True),
            ("E" + FLAT_SIGN, True),
            ("D" + DEGREE_SIGN, True),
            ("B" + FLAT_SIGN + "m7", True),
            ("Banana split", False),
            ("Lorem", False),
            ("H", False),
            ("Go", False),
            ("Do", False),
        ],
    )
    def test_it_tells_a_chord_from_a_word(self, token: str, expected: bool) -> None:
        """When given a token, is_chord_name should say whether it is one chord name.

        Function under test: :func:`check_no_song_words.is_chord_name`
        """
        # Arrange & Act
        result = check.is_chord_name(token)

        # Assert
        assert result is expected

    def test_every_chord_the_package_reads_is_a_chord_name(self) -> None:
        """When songsheets.chords reads a name as a chord, is_chord_name should accept it too.

        Function under test: :func:`check_no_song_words.is_chord_name`
        """
        # Arrange
        letter_names = [
            f"{key}{quality}{bass}"
            for key in (*chords.KEYS, "C#", "A" + FLAT_SIGN)
            for quality in (*chords.QUALITIES, DEGREE_SIGN, DEGREE_SIGN + "7", "o7", "+")
            for bass in ("", "/E", "/F#", "/Bb")
        ]
        number_names = [
            f"{root}{quality}{bass}"
            for root in ("1", "4", "b7", "#4")
            for quality in (*chords.QUALITIES, "+")
            for bass in ("", "/3", "/#4")
        ]
        read: list[str] = []
        for name in [*letter_names, *number_names, chords.NO_CHORD_NAME]:
            parse = (
                chords.parse_letters if name[0] in chords.LETTERS + "N" else chords.parse_numbers
            )
            try:
                parse(name)
            except chords.ChordError:
                continue
            read.append(name)

        # Act
        rejected = [name for name in read if not check.is_chord_name(name)]

        # Assert
        assert len(read) > 500
        assert rejected == []


class TestIsChordLine:
    """Tests of is_chord_line."""

    @pytest.mark.parametrize(
        "text",
        [
            "G  D/F#  Em7  C",
            "1  5/7  6m  4sus",
            "G | C",
            "Am7 Dsus4 | G x2",
            "Cmaj7(#11) F",
            "G  D  Em  C  (2x)",
            "G  D  Em  C  (x2)",
            "G  D  2x",
        ],
    )
    def test_a_line_of_chords_is_a_chord_line(self, text: str) -> None:
        """When every token is a chord, bar or repeat mark, is_chord_line should be True.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize("text", ["Lorem ipsum dolor", "G Lorem", "", "Add Bad Dad"])
    def test_a_line_with_a_word_is_not_a_chord_line(self, text: str) -> None:
        """When a token is an ordinary word or the line is empty, is_chord_line should be False.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange & Act
        result = check.is_chord_line(text)

        # Assert
        assert result is False

    def test_a_long_number_is_decided_quickly(self) -> None:
        """When a token is a long run of digits, is_chord_line should answer within seconds.

        Function under test: :func:`check_no_song_words.is_chord_line`
        """
        # Arrange
        text = "G 1" + "2" * 40 + "x"

        # Act
        started = time.perf_counter()
        result = check.is_chord_line(text)
        elapsed = time.perf_counter() - started

        # Assert
        assert result is False
        assert elapsed < 5.0


class TestIsRoadMapLine:
    """Tests of is_road_map_line."""

    @pytest.mark.parametrize(
        "text", ["V1-C-V2-C  72 bpm  Key: G", "I - V1 - C 60 bpm", "P-C-B2 4", "V-C-E Capo 2"]
    )
    def test_a_road_map_header_is_recognized(self, text: str) -> None:
        """When a line is road map initials, then tempo or key, is_road_map_line should be True.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param('"V1-C-V2-C-V3-CC",', id="quoted, as in code"),
            pytest.param("(V1-C-V2-C)  72 bpm", id="in parentheses"),
            pytest.param(
                f"V1-C-V2-C {chr(0x2013)} Key: Eb (F)", id="en dash and a key in parentheses"
            ),
            pytest.param(f"V1{chr(0x2013)}C{chr(0x2013)}V2", id="joined by en dashes"),
            pytest.param("V1-C-V2-C-V3-CC.", id="a period after it"),
            pytest.param("V1-C-V2   Key: G / Em, C Capo 2", id="two keys split by a slash"),
        ],
    )
    def test_punctuation_around_a_road_map_is_ignored(self, text: str) -> None:
        """When punctuation surrounds a road map header, is_road_map_line should still be True.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is True

    @pytest.mark.parametrize(
        "text",
        [
            "Lorem ipsum dolor sit",
            '"Lorem ipsum" V1-C-V2-C',
            "(V-C) lorem ipsum dolor sit",
            "Come-and-see the Lord",
            "V1",
            "ALL-IN-ONE Lorem ipsum dolor sit amet",
            "I - O - U lorem ipsum dolor sit",
            "V-C lorem ipsum dolor sit",
            "X-C 72 bpm",
            "PC-X-B2 4",
        ],
    )
    def test_a_lyric_line_is_not_a_road_map(self, text: str) -> None:
        """When a line holds other capitals or words after the road map, it should be False.

        Function under test: :func:`check_no_song_words.is_road_map_line`
        """
        # Arrange & Act
        result = check.is_road_map_line(text)

        # Assert
        assert result is False


class TestLineKey:
    """Tests of line_key."""

    def test_four_words_count(self) -> None:
        """When a line has four words, line_key should return its normalized form.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem, ipsum dolor-sit!")

        # Assert
        assert result == "lorem ipsum dolor sit"

    def test_three_words_do_not_count(self) -> None:
        """When a line has three words, line_key should return None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("Lorem ipsum dolor")

        # Assert
        assert result is None

    def test_a_chord_only_line_does_not_count(self) -> None:
        """When a line is only chords, line_key should return None even with four tokens.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("G D Em C")

        # Assert
        assert result is None

    def test_a_road_map_header_does_not_count(self) -> None:
        """When a line is a road map header of more than four words, line_key should be None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("V1-C-V2-C  72 bpm  Key: G")

        # Assert
        assert result is None

    @pytest.mark.parametrize(
        "text",
        [
            "modulate up a half step",
            "(Modulate up a whole step)",
            "Chorus  modulate to Ab",
            "Final chorus: modulate down 2 half steps to F#",
        ],
    )
    def test_a_key_change_cue_does_not_count(self, text: str) -> None:
        """When a line is only a key change cue, line_key should be None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key(text)

        # Assert
        assert result is None

    @pytest.mark.parametrize(
        "text",
        ["modulate lorem ipsum dolor sit", "up a half step lorem", "lorem up a whole step"],
    )
    def test_other_words_beside_a_cue_count(self, text: str) -> None:
        """When a line holds words a cue never uses, or no `modulate`, line_key should count it.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key(text)

        # Assert
        assert result is not None


class TestIsKeyChangeCue:
    """Tests of is_key_change_cue."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("modulate up a whole step", True, id="numbers chart cue"),
            pytest.param("Bridge  Modulate to C#", True, id="label and keyed cue"),
            pytest.param("up a whole step", False, id="no modulate"),
            pytest.param("modulate lorem", False, id="another word"),
        ],
    )
    def test_cue_words_only(self, text: str, expected: bool) -> None:
        """When a line holds only key change cue words, is_key_change_cue should be True.

        Function under test: :func:`check_no_song_words.is_key_change_cue`
        """
        # Arrange & Act
        result = check.is_key_change_cue(text)

        # Assert
        assert result is expected


class TestIsServiceDirective:
    """Tests of is_service_directive."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("lyrics-file: skip last 2 songs", True, id="skip two songs"),
            pytest.param("lyrics-file: skip last 1 song", True, id="skip one song"),
            pytest.param("  lyrics-file: skip last 9 songs  ", True, id="surrounding spaces"),
            pytest.param("lyrics-file: none", True, id="none"),
            pytest.param(
                "lyrics-file: skip last 2 songs lorem ipsum dolor", False, id="extra words"
            ),
            pytest.param("Lorem ipsum dolor sit amet", False, id="ordinary line"),
        ],
    )
    def test_directive_only(self, text: str, expected: bool) -> None:
        """When a line holds only a lyrics-file directive, is_service_directive should be True.

        Function under test: :func:`check_no_song_words.is_service_directive`
        """
        # Arrange & Act
        result = check.is_service_directive(text)

        # Assert
        assert result is expected

    def test_line_key_returns_none_for_a_directive(self) -> None:
        """When a line is a directive, line_key should return None.

        Function under test: :func:`check_no_song_words.line_key`
        """
        # Arrange & Act
        result = check.line_key("lyrics-file: skip last 2 songs")

        # Assert
        assert result is None

    def test_word_windows_ignore_a_directive_line(self) -> None:
        """When a directive sits between short lines, word_windows should give no window.

        Function under test: :func:`check_no_song_words.word_windows`
        """
        # Arrange
        lines = ["Lorem ipsum", "lyrics-file: skip last 2 songs", "dolor sit"]

        # Act
        windows = check.word_windows(lines)

        # Assert
        assert windows == set()


class TestFindMatchesCue:
    """Tests of find_matches with a key change cue line in a song file."""

    def test_find_matches_skips_a_cue_line(self) -> None:
        """When a song file has a cue line, a quoted copy of it should not be a match.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        song = ["modulate up a half step", "Lorem ipsum dolor sit amet"]
        index = check.index_song_lines(
            [key for key in map(check.line_key, song) if key], check.word_windows(song)
        )

        # Act
        hits = check.find_matches(['    cue = "modulate up a half step"'], index)

        # Assert
        assert hits == []


class TestDocxParagraphs:
    """Tests of docx_paragraphs."""

    def test_a_paragraph_split_into_runs_is_one_line(self, tmp_path: Path) -> None:
        """When a paragraph's words are split over runs, docx_paragraphs should join them.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = (
            "<w:body><w:p><w:r><w:t>Lorem ip</w:t></w:r><w:r><w:t>sum dolor</w:t></w:r>"
            "<w:r><w:br/><w:t>sit amet</w:t></w:r></w:p></w:body>"
        )
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Lorem ipsum dolor", "sit amet"]

    @pytest.mark.parametrize(
        ("run", "expected"),
        [
            ("<w:t>Lorem</w:t><w:tab/><w:t>ipsum</w:t>", "Lorem ipsum"),
            ("<w:t>Lorem</w:t><w:ptab/><w:t>ipsum</w:t>", "Lorem ipsum"),
            ("<w:t>Lorem</w:t><w:noBreakHyphen/><w:t>ipsum</w:t>", "Lorem-ipsum"),
            ("<w:t>Lor</w:t><w:softHyphen/><w:t>em</w:t>", "Lorem"),
        ],
    )
    def test_tabs_and_hyphens_are_read(self, tmp_path: Path, run: str, expected: str) -> None:
        """When a run holds a tab or a Word hyphen mark, docx_paragraphs should read it as text.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = f"<w:body><w:p><w:r>{run}</w:r></w:p></w:body>"
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == [expected]

    def test_headers_footers_comments_and_properties_are_read(self, tmp_path: Path) -> None:
        """When words sit outside the body, docx_paragraphs should read them after the body.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        core = (
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
            'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Lorem title</dc:title><dc:creator>Ipsum creator</dc:creator>"
            "</cp:coreProperties>"
        )
        comment = "<w:comment><w:p><w:r><w:t>Lorem comment</w:t></w:r></w:p></w:comment>"
        write_docx(
            path,
            ["Lorem body"],
            parts={
                "word/header1.xml": word_part(
                    "hdr", "<w:p><w:r><w:t>Lorem header</w:t></w:r></w:p>"
                ),
                "word/footer2.xml": word_part(
                    "ftr", "<w:p><w:r><w:t>Lorem footer</w:t></w:r></w:p>"
                ),
                "word/comments.xml": word_part("comments", comment),
                "docProps/core.xml": core,
            },
        )

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == [
            "Lorem body",
            "Lorem comment",
            "Lorem footer",
            "Lorem header",
            "Lorem title",
            "Ipsum creator",
        ]

    @pytest.mark.parametrize(
        "run",
        [
            "<w:del><w:r><w:delText>Lorem ipsum</w:delText></w:r></w:del>",
            "<w:r><w:instrText>Lorem ipsum</w:instrText></w:r>",
            "<w:r><w:delInstrText>Lorem ipsum</w:delInstrText></w:r>",
            f'<m:oMath xmlns:m="{MATH_NAMESPACE}"><m:r><m:t>Lorem ipsum</m:t></m:r></m:oMath>',
            "<w:r><w:drawing><w:txbxContent><w:p><w:r><w:t>Lorem ipsum</w:t></w:r></w:p>"
            "</w:txbxContent></w:drawing></w:r>",
        ],
        ids=["deleted text", "field code", "deleted field code", "equation", "text box"],
    )
    def test_every_kind_of_text_element_is_read(self, tmp_path: Path, run: str) -> None:
        """When words sit in any kind of text element, docx_paragraphs should return them.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = f"<w:body><w:p>{run}</w:p></w:body>"
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert [line for line in lines if line] == ["Lorem ipsum"]

    @pytest.mark.parametrize("element", ["delText", "instrText", "delInstrText"])
    def test_a_word_split_over_a_kept_and_a_deleted_run_is_one_word(
        self, tmp_path: Path, element: str
    ) -> None:
        """When a word is split over runs of text and of another kind, it should read as one word.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = (
            f"<w:body><w:p><w:r><w:t>Lo</w:t></w:r><w:r><w:{element}>re</w:{element}></w:r>"
            "<w:r><w:t>m ipsum</w:t></w:r></w:p></w:body>"
        )
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Lorem ipsum"]

    @pytest.mark.parametrize(
        "element",
        [
            '<w:fldSimple w:instr="Lorem ipsum"/>',
            f'<wp:docPr xmlns:wp="{DRAWING_NAMESPACE}" id="1" name="a" descr="Lorem ipsum"/>',
            f'<wp:docPr xmlns:wp="{DRAWING_NAMESPACE}" id="1" name="a" title="Lorem ipsum"/>',
            '<w:listItem w:displayText="Lorem ipsum" w:value="a"/>',
            '<w:hyperlink w:tooltip="Lorem ipsum"/>',
            '<w:default w:val="Lorem ipsum"/>',
            '<w:helpText w:val="Lorem ipsum"/>',
            '<w:statusText w:val="Lorem ipsum"/>',
        ],
        ids=[
            "field code",
            "picture description",
            "picture title",
            "drop-down entry",
            "link tooltip",
            "form field default",
            "form field help",
            "form field status",
        ],
    )
    def test_text_held_in_an_attribute_is_read(self, tmp_path: Path, element: str) -> None:
        """When words sit in a text attribute, docx_paragraphs should return them as a line.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = f"<w:body><w:p><w:r><w:t>x</w:t></w:r>{element}</w:p></w:body>"
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert sorted(lines) == ["Lorem ipsum", "x"]

    def test_an_attribute_that_holds_no_text_is_not_read(self, tmp_path: Path) -> None:
        """When a `w:val` or a flag sits on a layout element, docx_paragraphs should ignore it.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        body = (
            '<w:body><w:p><w:pPr><w:jc w:val="both"/><w:default w:val="1"/></w:pPr>'
            "<w:r><w:t>x</w:t></w:r></w:p></w:body>"
        )
        write_docx(path, parts={"word/document.xml": word_part("document", body)})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["x"]

    def test_text_after_a_child_element_is_read_after_the_child(self, tmp_path: Path) -> None:
        """When an XML part mixes text and elements, docx_paragraphs should keep document order.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(
            path,
            ["x"],
            parts={
                "customXml/item1.xml": "<root><note>Lorem <b>ipsum</b> dolor sit amet</note></root>"
            },
        )
        index = check.index_song_lines({"lorem ipsum dolor sit amet"})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["x", "Lorem", "ipsum", "dolor sit amet"]
        assert check.find_matches(lines, index) == [2, 3, 4]

    def test_text_between_runs_of_a_nested_paragraph_stays_in_order(self, tmp_path: Path) -> None:
        """When a text box sits inside a paragraph, each paragraph should keep its own words.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        box = "<w:txbxContent><w:p><w:r><w:t>inner words</w:t></w:r></w:p></w:txbxContent>"
        body = f"<w:body><w:p><w:r><w:t>outer</w:t></w:r>{box}<w:r><w:t> text</w:t></w:r></w:p>"
        write_docx(path, parts={"word/document.xml": word_part("document", body + "</w:body>")})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["inner words", "outer text"]

    @pytest.mark.parametrize(
        ("name", "part"),
        [
            (
                "word/glossary/document.xml",
                word_part("glossaryDocument", "<w:p><w:t>Lorem ipsum</w:t></w:p>"),
            ),
            ("customXml/item1.xml", "<root><note>Lorem ipsum</note></root>"),
            (
                "docProps/custom.xml",
                "<Properties><property><lpwstr>Lorem ipsum</lpwstr></property></Properties>",
            ),
            (
                "docProps/core.xml",
                _core_properties("<dc:description>Lorem ipsum</dc:description>"),
            ),
            (
                "docProps/core.xml",
                _core_properties("<cp:category>Lorem ipsum</cp:category>"),
            ),
            ("docProps/app.xml", "<Properties><Company>Lorem ipsum</Company></Properties>"),
        ],
        ids=[
            "building blocks",
            "custom xml",
            "custom properties",
            "comments property",
            "category",
            "company",
        ],
    )
    def test_every_xml_part_of_the_archive_is_read(
        self, tmp_path: Path, name: str, part: str
    ) -> None:
        """When words sit in any XML part under word/, docProps/ or customXml/, they should be read.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Dolor"], parts={name: part})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Dolor", "Lorem ipsum"]

    def test_numbers_dates_and_word_s_own_name_in_properties_are_dropped(
        self, tmp_path: Path
    ) -> None:
        """When docProps hold only machine values, docx_paragraphs should return no line for them.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        app = (
            '<Properties xmlns:vt="urn:vt"><Template>Normal.dotm</Template><Pages>1</Pages>'
            "<Application>Microsoft Office Word</Application><AppVersion>16.0000</AppVersion>"
            "<SharedDoc>false</SharedDoc><vt:lpstr>Title</vt:lpstr></Properties>"
        )
        core = (
            f'<cp:coreProperties xmlns:cp="{CORE_NAMESPACE}" xmlns:dcterms="{TERMS_NAMESPACE}">'
            "<cp:revision>2</cp:revision><dcterms:created>2018-07-14T17:33:00Z</dcterms:created>"
            "</cp:coreProperties>"
        )
        write_docx(path, ["Dolor"], parts={"docProps/app.xml": app, "docProps/core.xml": core})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Dolor"]

    def test_a_document_that_is_not_transitional_raises(self, tmp_path: Path) -> None:
        """When the main part is an ISO Strict `w:document`, docx_paragraphs should raise.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        strict = "http://purl.oclc.org/ooxml/wordprocessingml/main"
        part = (
            f'<w:document xmlns:w="{strict}"><w:body><w:p><w:r><w:t>Lorem ipsum</w:t></w:r>'
            "</w:p></w:body></w:document>"
        )
        write_docx(path, parts={"word/document.xml": part})

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match=r"a\.docx"):
            check.docx_paragraphs(path)

    @pytest.mark.parametrize(
        "name",
        ["word/embeddings/oleObject1.bin", "xl/sheet.xml", "secret.txt"],
        ids=["embedded object", "member outside the known folders", "text member at the top"],
    )
    def test_a_member_it_cannot_read_raises(self, tmp_path: Path, name: str) -> None:
        """When the archive holds an embedded object or an unknown member, docx_paragraphs raises.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem"], parts={name: "Lorem ipsum"})

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match=name):
            check.docx_paragraphs(path)

    @pytest.mark.parametrize("name", ["_rels/.rels", "[Content_Types].xml", "word/media/a.png"])
    def test_package_plumbing_and_pictures_are_not_read(self, tmp_path: Path, name: str) -> None:
        """When the archive holds package plumbing or a picture, docx_paragraphs should skip it.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem"], parts={name: "<x>Not words here</x>"})

        # Act
        lines = check.docx_paragraphs(path)

        # Assert
        assert lines == ["Lorem"]

    def test_a_part_that_unpacks_too_large_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a part unpacks to more than MAX_PART_BYTES, docx_paragraphs should raise.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem ipsum dolor sit amet"])
        monkeypatch.setattr(check, "MAX_PART_BYTES", 50)

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match="too many bytes"):
            check.docx_paragraphs(path)

    def test_an_archive_that_unpacks_too_large_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When all parts together unpack to more than MAX_DOCX_BYTES, docx_paragraphs raises.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem"], parts={"word/header1.xml": word_part("hdr", "<w:p/>")})
        monkeypatch.setattr(check, "MAX_DOCX_BYTES", 300)

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match="too many bytes"):
            check.docx_paragraphs(path)

    def test_a_zip_without_a_document_raises_key_error(self, tmp_path: Path) -> None:
        """When the zip has no word/document.xml, docx_paragraphs should raise KeyError.

        Function under test: :func:`check_no_song_words.docx_paragraphs`
        """
        # Arrange
        path = tmp_path / "a.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("other.xml", "<x/>")

        # Act & Assert
        with pytest.raises(KeyError):
            check.docx_paragraphs(path)


class TestWriteDocx:
    """Tests of the `write_docx` test helper."""

    def test_markup_characters_in_a_paragraph_are_escaped(self, tmp_path: Path) -> None:
        """When a paragraph holds `<` or `&`, write_docx should store it as text.

        Function under test: :func:`tests.conftest.write_docx`
        """
        # Arrange
        path = tmp_path / "a.docx"

        # Act
        write_docx(path, ["Lorem <ipsum> & dolor"])

        # Assert
        assert check.docx_paragraphs(path) == ["Lorem <ipsum> & dolor"]


class TestReadText:
    """Tests of read_text."""

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            ("Lorem ipsum".encode("utf-16"), "Lorem ipsum"),
            ("Lorem ipsum".encode("utf-32"), "Lorem ipsum"),
            (codecs.BOM_UTF32_BE + "Lorem ipsum".encode("utf-32-be"), "Lorem ipsum"),
            (b"don" + bytes((0x92,)) + b"t", "don" + RIGHT_QUOTE + "t"),
            (("don" + RIGHT_QUOTE + "t").encode("utf-8"), "don" + RIGHT_QUOTE + "t"),
            (
                ("don" + RIGHT_QUOTE + "t caf" + chr(0xE9)).encode("utf-8") + bytes((0xFF,)),
                "don" + RIGHT_QUOTE + "t caf" + chr(0xE9) + chr(0xFF),
            ),
            (bytes((0xE9,) * 4 + (0xC3, 0xA9)), chr(0xE9) * 4 + chr(0xC3) + chr(0xA9)),
        ],
        ids=[
            "utf-16",
            "utf-32",
            "utf-32 big endian",
            "windows-1252",
            "utf-8",
            "utf-8 with a stray byte",
            "mostly windows-1252",
        ],
    )
    def test_utf16_utf8_and_windows_text_are_decoded(
        self, tmp_path: Path, data: bytes, expected: str
    ) -> None:
        """When a file is UTF-16 with a byte order mark, UTF-8 or Windows-1252, it should decode.

        Function under test: :func:`check_no_song_words.read_text`
        """
        # Arrange
        path = tmp_path / "a.txt"
        path.write_bytes(data)

        # Act
        text = check.read_text(path)

        # Assert
        assert text == expected

    @pytest.mark.parametrize(
        "data",
        [
            b"Lorem" + bytes(1) + b"ipsum",
            b"PK" + bytes((3, 4)) + b"Lorem ipsum",
            b"%PDF-1.7 Lorem ipsum",
            bytes((0x1F, 0x8B)) + b"Lorem ipsum",
            "Lorem".encode("utf-16-le"),
            codecs.BOM_UTF16_LE + b"L" + bytes(1) + b"o" + bytes(3),
        ],
        ids=["nul bytes", "a zip", "a pdf", "gzip", "utf-16 with no mark", "nul in utf-16 text"],
    )
    def test_a_file_that_is_not_text_raises(self, tmp_path: Path, data: bytes) -> None:
        """When a file holds NUL bytes or is a zip or PDF, read_text should raise.

        Function under test: :func:`check_no_song_words.read_text`
        """
        # Arrange
        path = tmp_path / "a.bin"
        path.write_bytes(data)

        # Act & Assert
        with pytest.raises(check.UncheckableFileError, match=r"a\.bin"):
            check.read_text(path)


class TestReplaceBrackets:
    """Tests of replace_brackets."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Lo[G]rem", "Lorem"),
            ("Lo[Xq7zz]rem", "Lorem"),
            ("Lo[" + "a" * 16 + "]rem", "Lorem"),
            ("Lo[" + "a" * 17 + "]rem", "Lo " + "a" * 17 + " rem"),
            ("Lo[two words]rem", "Lo two words rem"),
            ("Lo[*cresc.]rem", "Lo cresc. rem"),
        ],
        ids=["chord", "unknown chord", "longest chord", "too long", "two words", "annotation"],
    )
    def test_a_chord_is_dropped_and_other_brackets_keep_their_text(
        self, text: str, expected: str
    ) -> None:
        """When a bracket is a chord (or a short word, with any_chord), replace_brackets drops it.

        Function under test: :func:`check_no_song_words.replace_brackets`
        """
        # Arrange & Act
        result = check.replace_brackets(text, any_chord=True)

        # Assert
        assert result == expected


class TestReadLines:
    """Tests of read_lines."""

    def test_docx_paragraphs_are_lines(self, tmp_path: Path) -> None:
        """When given a `.docx`, read_lines should return one line per paragraph.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.docx"
        write_docx(path, ["Lorem ipsum", "dolor sit amet"])

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["Lorem ipsum", "dolor sit amet"]

    def test_cho_lines_keep_their_words_and_lose_their_chords(self, tmp_path: Path) -> None:
        """When given a `.cho`, read_lines should keep every word and drop only the chords.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.cho"
        path.write_text(
            "{title: Lorem ipsum}\n# dolor sit amet\n[G]Lorem ip[C]sum dolor\n"
            "[Sed ut perspiciatis]Lorem [*cresc.]ipsum\n{start_of_verse}\n",
            encoding="utf-8",
        )

        # Act
        lines = check.read_lines(path)

        # Assert
        assert [check.normalize_line(line) for line in lines] == [
            "lorem ipsum",
            "dolor sit amet",
            "lorem ipsum dolor",
            "sed ut perspiciatis lorem cresc ipsum",
            "",
        ]

    def test_a_short_bracket_with_no_space_is_taken_for_a_chord(self, tmp_path: Path) -> None:
        """When a `.cho` holds a bracket that is no known chord, read_lines should drop it.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.cho"
        path.write_text(
            "Lo[Xq7zz]rem ipsum dolor [Qx9] sit amet\n"
            "{comment: Lo[Wq]rem ipsum}\n"
            "[*note here]Lorem [two words]ipsum\n",
            encoding="utf-8",
        )

        # Act
        lines = check.read_lines(path)

        # Assert
        assert [check.normalize_line(line) for line in lines] == [
            "lorem ipsum dolor sit amet",
            "lorem ipsum",
            "note here lorem two words ipsum",
        ]

    def test_an_xml_kind_keeps_its_lines_as_written(self, tmp_path: Path) -> None:
        """When given an `.svg`, read_lines should keep its lines, so a line number is a line.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.svg"
        path.write_text(
            '<svg>\n<text x="1">Lorem ipsum</text><text>dolor</text>\n</svg>', encoding="utf-8"
        )

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["<svg>", '<text x="1">Lorem ipsum</text><text>dolor</text>', "</svg>"]

    def test_a_hymnal_index_gives_each_cell_as_a_line(self, tmp_path: Path) -> None:
        """When given a `.tsv` hymnal index, read_lines should give each cell as its own line.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "TWC.tsv"
        path.write_text("1\tLorem ipsum dolor sit amet\tLOREM\n2\tConsectetur\t\n", "utf-8")

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["1", "Lorem ipsum dolor sit amet", "LOREM", "2", "Consectetur", ""]

    def test_a_file_of_any_other_kind_is_read_as_text(self, tmp_path: Path) -> None:
        """When given a file of a kind not listed anywhere, read_lines should read it as text.

        Function under test: :func:`check_no_song_words.read_lines`
        """
        # Arrange
        path = tmp_path / "a.ps1"
        path.write_text("# Lorem ipsum dolor sit amet\n", encoding="utf-8")

        # Act
        lines = check.read_lines(path)

        # Assert
        assert lines == ["# Lorem ipsum dolor sit amet"]


class TestCollectSongLines:
    """Tests of collect_song_lines."""

    def test_it_collects_only_lines_of_four_or_more_words(self, tmp_path: Path) -> None:
        """When a folder holds three kinds of file, collect_song_lines should gather their lines.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        _make_song_folder(tmp_path)

        # Act
        found = check.collect_song_lines([tmp_path / "songs"])

        # Assert
        assert found.known == {
            "lorem ipsum dolor sit amet",
            "consectetur adipiscing elit sed",
            "ut enim ad minim veniam",
            "lorem ipsum dont sit amet",
        }
        assert (found.unreadable, found.unsupported) == (0, {})
        assert (found.empty_folders, found.bad_folders) == ([], [])
        assert found.windows == check.word_windows(
            [
                "Lorem Song",
                "Lorem ipsum dolor sit amet",
                "Sed do eiusmod",
            ]
        ) | check.word_windows(["Consectetur adipiscing elit sed"]) | check.word_windows(
            ["Ut enim ad minim veniam", "Lorem ipsum don't sit amet", "short line"]
        )

    def test_a_markdown_file_is_read_as_text(self, tmp_path: Path) -> None:
        """When a folder holds a `.md` file, collect_song_lines should read its lines.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "notes.md").write_text("# Ut enim ad minim veniam" + chr(10), encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unsupported) == ({"ut enim ad minim veniam"}, {})

    def test_each_piece_of_text_between_tags_of_an_xml_kind_is_a_line(self, tmp_path: Path) -> None:
        """When an `.svg` holds two texts on one line, collect_song_lines should keep them apart.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        songs = tmp_path / "songs"
        songs.mkdir()
        (songs / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        (songs / "art.svg").write_text(
            "<svg><text>Lorem ipsum dolor sit amet</text><text>Sed do eiusmod tempor</text></svg>",
            encoding="utf-8",
        )

        # Act
        found = check.collect_song_lines([songs])

        # Assert
        assert found.known == {
            "ut enim ad minim veniam",
            "lorem ipsum dolor sit amet",
            "sed do eiusmod tempor",
        }

    def test_a_hymnal_index_is_read_not_counted(self, tmp_path: Path) -> None:
        """When a folder holds a `.tsv` hymnal index, collect_song_lines should read its cells.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        songs = tmp_path / "songs"
        songs.mkdir()
        (songs / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        (songs / "TWC.tsv").write_text("1\tLorem ipsum dolor sit amet\tLOREM\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([songs])

        # Assert
        assert "lorem ipsum dolor sit amet" in found.known
        assert ".tsv" not in found.unsupported

    def test_a_file_that_is_not_a_zip_is_counted_not_fatal(self, tmp_path: Path) -> None:
        """When one `.docx` is not a zip, collect_song_lines should count it and go on.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "bad.docx").write_bytes(b"not a zip")
        (tmp_path / "good.txt").write_text("Lorem ipsum dolor sit\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"lorem ipsum dolor sit"}, 1)

    def test_a_damaged_compressed_part_is_counted_not_fatal(self, tmp_path: Path) -> None:
        """When a `.docx` part's compressed data is damaged, it should be counted, not fatal.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        bad = tmp_path / "bad.docx"
        with zipfile.ZipFile(bad, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "<w:document>" + "Lorem " * 500 + "</w:document>")
        with zipfile.ZipFile(bad) as archive:
            info = archive.getinfo("word/document.xml")
        data = bytearray(bad.read_bytes())
        start = info.header_offset + 30 + len(info.filename)
        data[start : start + 20] = bytes(range(200, 220))
        bad.write_bytes(bytes(data))
        (tmp_path / "good.txt").write_text("Lorem ipsum dolor sit\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"lorem ipsum dolor sit"}, 1)

    def test_files_matching_a_skip_pattern_are_not_read(self, tmp_path: Path) -> None:
        """When a file name matches a skip pattern in other letter case, it should be skipped.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        write_docx(tmp_path / "Lorem Ipsum Sample - G.docx", ["Lorem ipsum dolor sit amet"])
        (tmp_path / "other.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["lorem IPSUM sample*"])

        # Assert
        assert found.known == {"ut enim ad minim veniam"}

    def test_word_lock_files_are_skipped(self, tmp_path: Path) -> None:
        """When a `~$` lock file sits beside a song, collect_song_lines should not read it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "~$lock.docx").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert (found.known, found.unreadable) == ({"ut enim ad minim veniam"}, 0)

    def test_a_file_of_an_unlisted_kind_is_counted_by_its_suffix(self, tmp_path: Path) -> None:
        """When a folder holds files of kinds listed nowhere, collect_song_lines should count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        for name in (
            "a.pub",
            "b.PUB",
            "c.zip",
            "README",
            "d.jpg",
            "e.mp3",
            "f.tmp",
            "g.au",
            "h.db",
        ):
            (tmp_path / name).write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.unsupported == {".pub": 2, ".zip": 1, "(no extension)": 1}

    def test_text_kinds_are_read_but_not_counted_as_song_files(self, tmp_path: Path) -> None:
        """When a folder holds `.ini`, `.url` and `.svg` files, collect_song_lines should read them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "desktop.ini").write_text("[x]\nLorem ipsum dolor sit amet\n", "utf-8")
        (tmp_path / "a.url").write_text("Ut enim ad minim veniam\n", "utf-8")
        (tmp_path / "a.svg").write_text("<svg><text>Sed do eiusmod tempor</text></svg>", "utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.known == {
            "lorem ipsum dolor sit amet",
            "ut enim ad minim veniam",
            "sed do eiusmod tempor",
        }
        assert found.unsupported == {}
        assert found.empty_folders == [tmp_path]

    def test_midi_files_are_counted_as_unreadable_song_kinds(self, tmp_path: Path) -> None:
        """When a folder holds `.mid` and `.midi` files, collect_song_lines should count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "a.mid").write_bytes(b"x")
        (tmp_path / "b.midi").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.unsupported == {".mid": 1, ".midi": 1}

    def test_a_skip_line_acknowledges_a_file_of_an_unlisted_kind(self, tmp_path: Path) -> None:
        """When a skip pattern names an unlisted kind, collect_song_lines should not count it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "a.pub").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["*.pub"])

        # Assert
        assert found.unsupported == {}

    def test_files_it_cannot_read_are_counted_by_kind(self, tmp_path: Path) -> None:
        """When a folder holds `.doc` and `.pdf` songs, collect_song_lines should count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        for name in ("a.doc", "b.DOC", "c.pdf", "d.png"):
            (tmp_path / name).write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path])

        # Assert
        assert found.unsupported == {".doc": 2, ".pdf": 1}

    def test_a_skip_line_acknowledges_files_it_cannot_read(self, tmp_path: Path) -> None:
        """When a skip pattern names the `.doc` files, collect_song_lines should not count them.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        (tmp_path / "a.doc").write_bytes(b"x")
        (tmp_path / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([tmp_path], ["*.doc"])

        # Assert
        assert found.unsupported == {}

    def test_a_folder_with_no_song_file_is_named(self, tmp_path: Path) -> None:
        """When one listed folder holds no song file, collect_song_lines should name it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        full, empty = tmp_path / "full", tmp_path / "empty"
        full.mkdir()
        empty.mkdir()
        (full / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        (empty / "picture.png").write_bytes(b"x")

        # Act
        found = check.collect_song_lines([full, empty])

        # Assert
        assert found.empty_folders == [empty]

    def test_a_folder_it_cannot_list_is_named(self, tmp_path: Path) -> None:
        """When a listed folder cannot be listed, collect_song_lines should name it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        not_a_folder = tmp_path / "song.txt"
        not_a_folder.write_text("Ut enim ad minim veniam\n", encoding="utf-8")

        # Act
        found = check.collect_song_lines([not_a_folder])

        # Assert
        assert found.bad_folders == [not_a_folder]
        assert found.unreadable == 0

    def test_a_symbolic_link_to_a_folder_is_named_unless_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a folder holds a symbolic link to a folder, collect_song_lines should name it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        songs = tmp_path / "songs"
        (songs / "Linked Folder").mkdir(parents=True)
        (songs / "Real Folder").mkdir()
        (songs / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        real_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path, "is_symlink", lambda path: path.name == "Linked Folder" or real_is_symlink(path)
        )

        # Act
        found = check.collect_song_lines([songs])
        acknowledged = check.collect_song_lines([songs], ["Linked*"])

        # Assert
        assert found.bad_folders == [songs / "Linked Folder"]
        assert found.known == {"ut enim ad minim veniam"}
        assert acknowledged.bad_folders == []


class TestCollectSongLinesWithJunctions:
    """Tests of collect_song_lines for a Windows directory junction."""

    def test_a_junction_to_a_folder_is_named_not_entered_unless_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a folder holds a junction, collect_song_lines should name it and not read it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        songs = tmp_path / "songs"
        (songs / "Junction Folder").mkdir(parents=True)
        (songs / "Junction Folder" / "inside.txt").write_text(
            "Sed do eiusmod tempor incididunt\n", encoding="utf-8"
        )
        (songs / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        real_is_junction = Path.is_junction
        monkeypatch.setattr(
            Path,
            "is_junction",
            lambda path: path.name == "Junction Folder" or real_is_junction(path),
        )

        # Act
        found = check.collect_song_lines([songs])
        acknowledged = check.collect_song_lines([songs], ["Junction*"])

        # Assert
        assert found.bad_folders == [songs / "Junction Folder"]
        assert found.known == {"ut enim ad minim veniam"}
        assert acknowledged.bad_folders == []
        assert acknowledged.known == {"ut enim ad minim veniam"}

    @pytest.mark.skipif(sys.platform != "win32", reason="a directory junction is a Windows link")
    def test_a_junction_loop_is_named_and_does_not_hang(self, tmp_path: Path) -> None:
        """When a folder holds a junction back to a parent, collect_song_lines should name it.

        Function under test: :func:`check_no_song_words.collect_song_lines`
        """
        # Arrange
        songs = tmp_path / "songs"
        (songs / "sub").mkdir(parents=True)
        (songs / "song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        loop = songs / "sub" / "loop"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(loop), str(songs)], check=True, capture_output=True
        )

        # Act
        found = check.collect_song_lines([songs])
        acknowledged = check.collect_song_lines([songs], ["loop"])

        # Assert
        assert found.bad_folders == [loop]
        assert found.known == {"ut enim ad minim veniam"}
        assert acknowledged.bad_folders == []


class TestFindMatches:
    """Tests of find_matches (with index_song_lines, which builds its index)."""

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            (["LOREM IPSUM, dolor sit amet!", "Other words here too", LOREM_LINE], [1, 3]),
            ([f'x = "{LOREM_LINE}"'], [1]),
            (['"title": "Lorem ipsum dolor sit amet",'], [1]),
            ([f"1. {LOREM_LINE}"], [1]),
            ([f"Sed {LOREM_LINE} consectetur"], [1]),
            (["Sed ut Lorem ipsum", "dolor sit amet. Ut enim"], [1, 2]),
            (['x = ("Lorem ipsum "', '     "dolor sit amet")'], [1, 2]),
            (["Lorem ipsum dolor sit"], []),
            (["Lorem ipsum dolor", "Sed ut perspiciatis sit amet"], []),
        ],
        ids=[
            "whole lines",
            "inside a string",
            "a json value",
            "after a list number",
            "inside a sentence",
            "wrapped over two lines",
            "split over two string literals",
            "only part of the line",
            "words apart",
        ],
    )
    def test_a_known_line_is_found_anywhere_in_the_text(
        self, lines: list[str], expected: list[int]
    ) -> None:
        """When a known line appears in the text as a run of words, find_matches should find it.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        index = check.index_song_lines({"lorem ipsum dolor sit amet"})

        # Act
        matches = check.find_matches(lines, index)

        # Assert
        assert matches == expected

    @pytest.mark.parametrize(
        ("lines", "expected"),
        [
            (["dolor sit amet consectetur adipiscing elit sed"], [1]),
            (["Lorem ipsum dolor sit amet, consectetur adipiscing", "elit sed do"], [1, 2]),
            (["sit amet consectetur adipiscing elit sed"], []),
            (["Lorem ipsum dolor sit amet consectetur adipiscing elit"], [1]),
            (["lorem ipsum dolor sit amet <b>consectetur</b> adipiscing elit"], [1]),
            (["lorem ipsum dolor sit amet <w:t>consectetur</w:t><w:t> adipiscing elit"], [1]),
            (["{" + BACKSLASH + "rtf1 Lorem ipsum dolor sit amet " + BACKSLASH + "par"], []),
            (
                [
                    "{"
                    + BACKSLASH
                    + "rtf1"
                    + BACKSLASH
                    + "ansi "
                    + BACKSLASH
                    + "b Lorem ipsum "
                    + BACKSLASH
                    + "b0 dolor sit amet consectetur "
                    + BACKSLASH
                    + "par adipiscing}"
                ],
                [1],
            ),
            (
                ["Lorem ipsum", "G   D", "dolor sit amet", "G   D", "consectetur adipiscing"],
                [1, 3, 5],
            ),
            (["Lorem ipsum", "V1-C-V2  72 bpm", "dolor sit amet consectetur adipiscing"], [1, 3]),
            (["10  Lorem ipsum", "11  dolor sit amet", "12  consectetur adipiscing"], [1, 2, 3]),
            (["[G]Lorem ip[D]sum dolor [Em]sit amet [C]consectetur adipiscing"], [1]),
        ],
        ids=[
            "an excerpt",
            "wrapped over lines",
            "one word short",
            "the start of the line",
            "html tags between words",
            "xml tags between words",
            "rtf too short",
            "rtf control words",
            "chord lines between short lines",
            "a road map line between lines",
            "list numbers before short lines",
            "inline chords",
        ],
    )
    def test_an_excerpt_of_a_song_file_is_found(
        self, lines: list[str], expected: list[int]
    ) -> None:
        """When WINDOW_WORDS consecutive words of a song file appear, find_matches should find them.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        song = ["Lorem ipsum dolor sit amet consectetur adipiscing elit sed", "do eiusmod tempor"]
        index = check.index_song_lines((), check.word_windows(song))

        # Act
        matches = check.find_matches(lines, index)

        # Assert
        assert matches == expected

    def test_a_short_line_never_matches(self) -> None:
        """When a known line is shorter than four words, find_matches should ignore it.

        Function under test: :func:`check_no_song_words.find_matches`
        """
        # Arrange
        index = check.index_song_lines({"lorem ipsum dolor"})

        # Act
        matches = check.find_matches(["Lorem ipsum dolor"], index)

        # Assert
        assert matches == []


class TestWordWindows:
    """Tests of word_windows."""

    def test_runs_cross_line_breaks_and_skip_chord_and_road_map_lines(self) -> None:
        """When given lines, word_windows should hash each run of WINDOW_WORDS consecutive words.

        Function under test: :func:`check_no_song_words.word_windows`
        """
        # Arrange
        lines = [
            "Lorem ipsum dolor",
            "G  D/F#  Em7  C",
            "V1-C-V2  72 bpm",
            "sit amet, consectetur adipiscing",
        ]

        # Act
        windows = check.word_windows(lines)

        # Assert
        assert len(windows) == 1
        assert windows == check.word_windows(["lorem ipsum dolor sit amet consectetur adipiscing"])

    def test_fewer_words_than_a_run_give_none(self) -> None:
        """When the lines hold fewer than WINDOW_WORDS words, word_windows should return none.

        Function under test: :func:`check_no_song_words.word_windows`
        """
        # Arrange & Act
        windows = check.word_windows(["Lorem ipsum dolor sit amet"])

        # Assert
        assert windows == set()


class TestRoadMapInitials:
    """Tests that the script's copy of the road map initials follows the package."""

    def test_the_initials_are_those_of_the_profile(self) -> None:
        """When the profile's road map tokens change, ROAD_MAP_INITIALS should have to follow.

        Rule under test: ROAD_MAP_INITIALS equals the keys of songsheets.profile.ROADMAP_TOKENS.
        """
        # Arrange & Act
        initials = set(check.ROAD_MAP_INITIALS)

        # Assert
        assert initials == set(profile.ROADMAP_TOKENS)
        assert len(check.ROAD_MAP_INITIALS) == len(profile.ROADMAP_TOKENS)


class TestReadPathsFile:
    """Tests of read_paths_file."""

    def test_folders_and_skip_patterns_are_separated(self, tmp_path: Path) -> None:
        """When the file lists folders, comments and patterns, read_paths_file should split them.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"# comment\n\n{tmp_path}\n!Lorem Ipsum Sample*\n", encoding="utf-8")

        # Act
        config = check.read_paths_file(paths_file)

        # Assert
        assert config == check.PathsConfig([tmp_path], ["Lorem Ipsum Sample*"])

    @pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
    def test_a_quoted_path_in_a_windows_text_file_is_read(
        self, tmp_path: Path, encoding: str
    ) -> None:
        """When a folder is in quotes in a UTF-16 or UTF-8 file, read_paths_file should read it.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f'"{tmp_path}"\n', encoding=encoding)

        # Act
        config = check.read_paths_file(paths_file)

        # Assert
        assert config.folders == [tmp_path]

    def test_a_missing_file_raises(self, tmp_path: Path) -> None:
        """When the paths file does not exist, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange & Act & Assert
        with pytest.raises(FileNotFoundError):
            check.read_paths_file(tmp_path / ".songwords-paths")

    def test_a_missing_folder_raises_naming_it(self, tmp_path: Path) -> None:
        """When a listed folder does not exist, read_paths_file should raise naming it.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'nowhere'}\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(NotADirectoryError, match="nowhere"):
            check.read_paths_file(paths_file)

    def test_a_file_with_no_folders_raises(self, tmp_path: Path) -> None:
        """When the paths file lists nothing, read_paths_file should raise FileNotFoundError.

        Function under test: :func:`check_no_song_words.read_paths_file`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text("# nothing\n\n", encoding="utf-8")

        # Act & Assert
        with pytest.raises(FileNotFoundError, match="lists no folders"):
            check.read_paths_file(paths_file)


class TestMain:
    """Tests of main, the whole check against a stand-in songs folder."""

    def test_a_tracked_file_with_a_song_line_fails_and_names_the_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a file holds a song line in other capitals and apostrophes, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.md"
        tracked.write_text(
            f"Nothing here\nLOREM IPSUM, dolor sit amet!\nLOREM IPSUM DON{RIGHT_QUOTE}T SIT AMET\n",
            encoding="utf-8",
        )

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        output = capsys.readouterr().out
        assert status == 1
        assert f"{tracked}:1:" not in output
        assert f"{tracked}:2:" in output
        assert f"{tracked}:3:" in output

    def test_the_line_number_of_an_xml_file_is_a_line_number(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When an `.svg` holds a song line on its third line, main should report line 3.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.svg"
        tracked.write_text(
            f"<svg>\n<g><text>x</text>\n<text>{LOREM_LINE}</text><text>y</text>\n</g></svg>\n",
            encoding="utf-8",
        )

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1
        assert f"{tracked}:3:" in capsys.readouterr().out

    def test_a_staged_picture_is_not_read_but_a_staged_pdf_still_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a picture and a PDF are staged, main should pass the picture and fail the PDF.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        picture = tmp_path / "shot.png"
        picture.write_bytes(bytes((0x89,)) + b"PNG" + bytes(8) + b"Lorem")
        document = tmp_path / "book.pdf"
        document.write_bytes(b"%PDF-1.7 Lorem")

        # Act
        picture_status = check.main(["--paths-file", str(paths_file), str(picture)])
        pdf_status = check.main(["--paths-file", str(paths_file), str(document)])

        # Assert
        assert picture_status == 0
        assert pdf_status == 1
        assert "book.pdf: could not be read" in capsys.readouterr().err

    def test_a_linked_folder_stops_with_status_2_naming_it_unless_skipped(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When a song folder holds a linked folder, main should return 2 until a `!` line skips it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "Linked Folder").mkdir()
        real_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path, "is_symlink", lambda path: path.name == "Linked Folder" or real_is_symlink(path)
        )
        tracked = tmp_path / "clean.md"
        tracked.write_text("Nothing to see\n", encoding="utf-8")

        # Act
        stopped = check.main(["--paths-file", str(paths_file), str(tracked)])
        stopped_err = capsys.readouterr().err
        paths_file.write_text(
            paths_file.read_text(encoding="utf-8") + "!Linked*\n", encoding="utf-8"
        )
        skipped = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert stopped == 2
        assert "Linked Folder" in stopped_err
        assert "symbolic link or junction" in stopped_err
        assert skipped == 0

    def test_a_listed_folder_that_cannot_be_listed_stops_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a listed folder cannot be listed, main should return 2 naming that folder.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        denied = tmp_path / "songs" / "Denied Folder"
        denied.mkdir()
        (denied / "hidden.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        real_scandir = os.scandir

        def scandir(path: str | os.PathLike[str] = ".") -> object:
            if Path(path) == denied:
                raise PermissionError(13, "Access is denied", str(path))
            return real_scandir(path)

        monkeypatch.setattr(os, "scandir", scandir)
        tracked = tmp_path / "clean.md"
        tracked.write_text("Nothing to see\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "Denied Folder" in capsys.readouterr().err

    def test_exactly_the_most_unreadable_song_files_are_reported_and_the_check_goes_on(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When exactly MAX_UNREADABLE song files cannot be read, main should warn and return 0.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        for number in range(check.MAX_UNREADABLE):
            (tmp_path / "songs" / f"broken {number}.docx").write_bytes(b"not a zip")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0
        assert f"{check.MAX_UNREADABLE} song file(s) could not be read" in capsys.readouterr().err

    def test_it_never_prints_the_matching_words(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When it fails, main should print the file and line number but no word of the lines.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "tracked.txt"
        song_lines = ["Ut enim ad minim veniam", LOREM_LINE]
        tracked.write_text("\n".join(song_lines) + "\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        captured = capsys.readouterr()
        assert status == 1
        assert _words(captured.out + captured.err) & _words(" ".join(song_lines)) == set()

    def test_a_tracked_docx_with_a_song_line_fails(self, tmp_path: Path) -> None:
        """When a tracked `.docx` holds a song line, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "fixture.docx"
        write_docx(tracked, ["Heading", "lorem ipsum DOLOR sit amet."])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1

    def test_a_commit_message_with_a_song_line_fails(self, tmp_path: Path) -> None:
        """When the commit message file holds a song line, main should fail.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        message = tmp_path / "COMMIT_EDITMSG"
        message.write_text("feat: add a sample\n\nUt enim ad minim veniam\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(message)])

        # Assert
        assert status == 1

    def test_a_tracked_file_that_cannot_be_read_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a file to check is not text, main should fail and say it was not checked.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "data.bin"
        tracked.write_bytes(b"Lorem" + bytes(1))

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 1
        assert f"{tracked}: could not be read" in capsys.readouterr().err

    def test_a_copy_of_a_skipped_sample_file_passes(self, tmp_path: Path) -> None:
        """When the paths file skips the Lorem sample by name, main should accept its copy.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        songs = tmp_path / "songs"
        songs.mkdir()
        write_docx(songs / "Lorem Ipsum Sample.docx", ["Lorem ipsum dolor sit amet"])
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{songs}\n!Lorem Ipsum Sample*\n", encoding="utf-8")
        (songs / "Real Song.txt").write_text("Ut enim ad minim veniam\n", encoding="utf-8")
        copy = tmp_path / "fixture.docx"
        write_docx(copy, ["Lorem ipsum dolor sit amet"])

        # Act
        status = check.main(["--paths-file", str(paths_file), str(copy)])

        # Assert
        assert status == 0

    def test_clean_files_pass(self, tmp_path: Path) -> None:
        """When no tracked file holds a song line, main should return 0.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum dolor\nSed ut perspiciatis unde omnis\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0

    def test_no_files_to_check_pass_once_the_paths_file_is_valid(self, tmp_path: Path) -> None:
        """When no file is named, main should return 0 once the paths file is valid.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path}\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 0

    def test_a_few_unreadable_song_files_are_reported_and_the_check_goes_on(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When up to MAX_UNREADABLE song files cannot be read, main should warn and go on.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "broken.docx").write_bytes(b"not a zip")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0
        assert "1 song file(s) could not be read" in capsys.readouterr().err

    def test_too_many_unreadable_song_files_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When more than MAX_UNREADABLE song files cannot be read, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        for number in range(check.MAX_UNREADABLE + 1):
            (tmp_path / "songs" / f"broken {number}.docx").write_bytes(b"not a zip")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "could not be read (more than" in capsys.readouterr().err

    def test_song_files_of_a_kind_it_cannot_read_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a song folder holds a `.doc` no skip line names, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "old.doc").write_bytes(b"x")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        error = capsys.readouterr().err
        assert status == 2
        assert "(1 .doc)" in error
        assert "`!*.doc`" in error

    def test_a_skip_line_for_a_kind_it_cannot_read_lets_the_check_run(self, tmp_path: Path) -> None:
        """When `!*.doc` acknowledges the `.doc` songs, main should check the files.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "old.doc").write_bytes(b"x")
        paths_file.write_text(f"{tmp_path / 'songs'}\n!*.doc\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 0

    def test_a_song_file_of_an_unlisted_kind_stops_with_status_2_naming_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a song folder holds a `.pub` no skip line names, main should return 2 naming it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "songs" / "chart.pub").write_bytes(b"x")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "(1 .pub (a kind not known here))" in capsys.readouterr().err

    def test_an_argument_that_is_not_a_file_fails_naming_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a named path is not a file, main should return 1 and name it, not skip it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        missing = tmp_path / "missing.md"

        # Act
        status = check.main(["--paths-file", str(paths_file), str(missing)])

        # Assert
        assert status == 1
        assert f"{missing}: is not a file" in capsys.readouterr().err

    def test_a_listed_folder_with_no_song_file_stops_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When one listed folder holds no song file, main should return 2 and name it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = _make_song_folder(tmp_path)
        (tmp_path / "typo").mkdir()
        paths_file.write_text(f"{tmp_path / 'songs'}\n{tmp_path / 'typo'}\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert f"{tmp_path / 'typo'} listed in" in capsys.readouterr().err

    def test_folders_with_no_song_lines_stop_with_status_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the song files hold no line of four words, main should return 2.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        (tmp_path / "songs").mkdir()
        (tmp_path / "songs" / "short.txt").write_text("Lorem ipsum\n", encoding="utf-8")
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'songs'}\n", encoding="utf-8")
        tracked = tmp_path / "clean.md"
        tracked.write_text("Lorem ipsum\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file), str(tracked)])

        # Assert
        assert status == 2
        assert "No song lines found" in capsys.readouterr().err

    def test_a_missing_paths_file_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paths file is missing, main should return 2 and say how to create it.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange & Act
        status = check.main(["--paths-file", str(tmp_path / ".songwords-paths")])

        # Assert
        assert status == 2
        assert "Create .songwords-paths" in capsys.readouterr().err

    def test_a_missing_folder_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When a listed folder is missing, main should return 2 and name the folder.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_text(f"{tmp_path / 'gone'}\n", encoding="utf-8")

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 2
        assert "gone" in capsys.readouterr().err

    def test_a_paths_file_that_is_not_text_stops_with_a_clear_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When the paths file is not text, main should return 2 and say so.

        Function under test: :func:`check_no_song_words.main`
        """
        # Arrange
        paths_file = tmp_path / ".songwords-paths"
        paths_file.write_bytes(b"C:" + bytes(1))

        # Act
        status = check.main(["--paths-file", str(paths_file)])

        # Assert
        assert status == 2
        assert "is not a text file" in capsys.readouterr().err
